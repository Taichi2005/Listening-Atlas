"""Offline synthetic contract tests; no real Spotify exports or user profile access."""
import json
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import zip_import as zi


class ImportTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="atlas-import-tests-")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.out = self.base / "new"
        self.out.mkdir()

    def pack(self, name, entries):
        p = self.base / (name + ".zip")
        with zipfile.ZipFile(p, "x", zipfile.ZIP_DEFLATED) as z:
            for k, v in entries:
                z.writestr(k, v if isinstance(v, bytes) else json.dumps(v))
        return p

    def reject(self, paths):
        with self.assertRaises(zi.ImportZipError) as caught:
            zi.import_zips(paths, self.out)
        self.assertFalse(list(self.out.iterdir()))
        for private in ("private-filename", "private-value", str(self.base)):
            self.assertNotIn(private, str(caught.exception))

    def test_two_renamed_zips_and_preservation(self):
        a = self.pack("renamed-X", [("prefix/YourLibrary.json", {"tracks": []}),
            ("prefix/Playlist3.json", {"playlists": []}),
            ("prefix/StreamingHistory_music_0.json", [{"endTime": "2024-01-02 05:00", "msPlayed": 12000}]),
            ("prefix/StreamingHistory_music_1.json", []), ("prefix/Wrapped2024.json", {"party": {}}),
            ("prefix/Userdata.json", {"private": "private-value"})])
        t = self.pack("renamed-Y", [("tech/RawCoreStream.json", [{"timestamp_utc": "2024-01-02"}]),
            ("tech/RawCoreStream_1.json", []), ("tech/DJTrackServed_2.json", []),
            ("tech/OAuthTokenRefresh.json", b"not opened as JSON"), ("tech/private-filename.json", b"not opened"),
            ("tech/private-filename_1.json", b"not opened"), ("tech/help.pdf", b"ignored")])
        original = [p.read_bytes() for p in (a,t)]
        r = zi.import_zips([t,a], self.out)
        self.assertEqual(original, [p.read_bytes() for p in (a,t)])
        self.assertTrue(r["account"] and r["technical"])
        self.assertEqual({"account": 5, "technical": 3}, r["counts"])
        self.assertTrue(r["warnings"])
        self.assertEqual(6, len(r["technical_inventory"]))
        self.assertEqual(2, sum(n.startswith("OtherFamily00001_") for n in r["technical_inventory"]))
        self.assertNotIn("private-", str(r))
        self.assertFalse((self.out / zi.TECH / "OAuthTokenRefresh.json").exists())
        self.assertFalse((self.out / zi.ACCOUNT / "Userdata.json").exists())
        self.assertEqual(8, len(list(self.out.glob("*/*.json"))))

    def test_combined_decoded_size_and_structure_budgets(self):
        a=self.pack("a", [("StreamingHistory_music_0.json",[]),("StreamingHistory_music_1.json",[])])
        with patch.object(zi,"MAX_TOTAL",3):self.reject([a])
        t=self.pack("t", [("RawCoreStream.json",[]),("DaylistGenerated.json",[])])
        with patch.object(zi,"MAX_STRUCTURAL_TOTAL",1):self.reject([t])

    def test_account_only_missing_technical(self):
        p = self.pack("account", [("playlist3.JSON", {"playlists":[]})])
        r = zi.import_zips([p], self.out)
        self.assertTrue(r["account"]); self.assertFalse(r["technical"])
        self.assertEqual([], list((self.out/zi.TECH).iterdir()))
        self.assertTrue((self.out/zi.ACCOUNT/"Playlist3.json").exists())

    def test_technical_only_and_numeric_parts(self):
        p = self.pack("technical", [(f"{n}_2.json", []) for n in zi.TECH_READ])
        r = zi.import_zips([p], self.out)
        self.assertFalse(r["account"]); self.assertTrue(r["technical"])
        self.assertEqual(len(zi.TECH_READ), r["counts"]["technical"])

    def test_inventory_only_ignores_contents(self):
        p = self.pack("meta", [(zi.TECH+"/OAuthTokenRefresh.json", b"not opened")])
        r = zi.import_zips([p], self.out)
        self.assertTrue(r["technical"]); self.assertEqual(0, r["counts"]["technical"])
        self.assertTrue((self.out/zi.TECH).is_dir())
        self.assertEqual(["OAuthTokenRefresh.json"], r["technical_inventory"])

    def test_both_in_one_and_unclassified_scope(self):
        p = self.pack("combined", [(zi.TECH+"/Download.json", []), (zi.ACCOUNT+"/YourLibrary.json", {}),
            (zi.ACCOUNT+"/private-filename.json", {}), (zi.TECH+"/private-filename.json", {})])
        r = zi.import_zips([p], self.out)
        self.assertTrue(r["account"] and r["technical"])
        self.assertEqual(2,len(r["technical_inventory"]))
        self.assertNotIn("private-", str(r))

    def test_flat_combo_cannot_assign_unknowns(self):
        p = self.pack("combined", [("YourLibrary.json", {}), ("Download.json", []), ("private-filename.json", {})])
        r = zi.import_zips([p], self.out)
        self.assertEqual(["Download.json"],r["technical_inventory"])
        self.assertGreater(len(r["warnings"]), 1)

    def test_unrecognized_source(self):
        self.reject([self.pack("private-filename", [("arbitrary.json", {})])])

    def test_identical_kinds_are_not_merged(self):
        self.reject([self.pack("first", [("StreamingHistory_music_0.json", [])]),
                     self.pack("second", [("YourLibrary.json", {})])])

    def test_two_profiles_in_one_zip_are_not_merged(self):
        self.reject([self.pack("two", [("a/YourLibrary.json", {}), ("b/Playlist1.json", {"playlists":[]})])])

    def test_wrong_wrapper(self):
        self.reject([self.pack("wrong", [(zi.TECH+"/YourLibrary.json", {})])])

    def test_json_missing_or_wrong_structure(self):
        for i, v in enumerate((b"", b"{", b"\xff", {}, [{"private-value": 1}], ["private-value"])):
            self.reject([self.pack("invalid"+str(i), [("YourLibrary.json", {"tracks":[]}), ("RawCoreStream.json", v)])])

    def test_safe_components_only(self):
        # String validators only; do not build traversal archives or touch the host outside the fixture.
        for p in ("", ".", "..", "Q:", "A:B", "CON", "con.txt", "LPT1.txt", "COM\u00b2.log",
                  "\\\\server", "a\\b", "con .json", "trailing.", "trailing ", "a\x00b", "a/b",
                  "a\u202eb", "a\uff0fb"):
            with self.subTest(component=repr(p)), self.assertRaises(zi.ImportZipError):
                zi._clean([p])

    def test_unsupported_metadata(self):
        for mode, flags, attrs in [(stat.S_IFLNK, 0, 0), (stat.S_IFIFO, 0, 0),
                                  (stat.S_IFREG, 1, 0), (stat.S_IFREG, 0, 0x400)]:
            info = zipfile.ZipInfo("sample.json")
            info.external_attr=(mode << 16) | attrs
            info.flag_bits=flags
            with self.assertRaises(zi.ImportZipError): zi._parts(info)

    def test_duplicate_and_colliding_metadata(self):
        for other, directory in [(("A","item"), False), (("a","Item"), False), (("A",),False)]:
            table, explicit = {}, set()
            zi._register(table, explicit, ("A","item"), False)
            with self.assertRaises(zi.ImportZipError):
                zi._register(table, explicit, other, directory)

    def test_part_alias_collision(self):
        self.reject([self.pack("aliases", [("RawCoreStream_1.json",[]), ("RawCoreStream_01.json",[])])])

    def test_metadata_budgets(self):
        p=self.pack("small", [("StreamingHistory_music_0.json", []),("YourLibrary.json",{})])
        for k in ("MAX_ENTRIES","MAX_TOTAL","MAX_ZIP","MAX_CENTRAL","MAX_FILE"):
            with self.subTest(limit=k), patch.object(zi,k,1):
                self.reject([p])
        info = zipfile.ZipInfo("sample.json")
        info.file_size=zi.MIB + 1
        info.compress_size=1
        with self.assertRaises(zi.ImportZipError): zi._budget(info,0)

    def test_json_structure_budget(self):
        p=self.pack("sample", [("YourLibrary.json", {"tracks": []})])
        with patch.object(zi, "MAX_STRUCTURAL", 1):
            self.reject([p])

    def test_bad_zip_and_crc_failure(self):
        # Damaged download and a library-reported CRC failure; never mutate any real ZIP.
        p = self.base/"private-filename.zip"; p.write_bytes(b"incomplete download")
        self.reject([p])
        q = self.pack("valid", [("YourLibrary.json", {})])
        with patch.object(zipfile.ZipExtFile, "_update_crc", side_effect=zipfile.BadZipFile("private-value")):
            self.reject([q])

    def test_cleanup_on_interruption(self):
        p = self.pack("interrupted", [("YourLibrary.json", {})])
        with patch.object(zi, "_validate", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            zi.import_zips([p],self.out)
        self.assertEqual([], list(self.out.iterdir()))

    def test_nonempty_root_preserved(self):
        p = self.pack("src", [("YourLibrary.json", {})])
        marker=self.out/"keep"; marker.write_bytes(b"keep")
        with self.assertRaises(zi.ImportZipError): zi.import_zips([p], self.out)
        self.assertEqual(b"keep", marker.read_bytes())
        self.assertEqual([marker], list(self.out.iterdir()))

    def test_bad_selection(self):
        self.reject([])
        self.reject([self.base/"missing.zip"])
        self.reject([self.base/"1.zip"]*3)


if __name__ == "__main__":
    unittest.main()

