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
        self.assertFalse(r["extended"])
        self.assertEqual([], list((self.out/zi.EXTENDED).iterdir()))
        self.assertEqual({"account": 5, "technical": 3, "extended": 0}, r["counts"])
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

    @staticmethod
    def audio():
        return [{
            "ts": "2020-01-01T12:34:56Z", "ms_played": 25000,
            "master_metadata_track_name": "Fixture track",
            "master_metadata_album_artist_name": "Fixture artist",
            "spotify_track_uri": "spotify:track:fixture",
            "ip_addr": "private-value", "username": "private-value",
            "platform": "test-platform",
        }]

    def test_extended_only_split_utf8_and_excluded_video(self):
        root = "wrap/" + zi.EXTENDED + "/"
        data = b"\xef\xbb\xbf" + json.dumps(self.audio()).encode("utf-8")
        stub = zipfile.ZipInfo(root)
        stub.create_system = 0
        stub.external_attr = 0x10
        stub.compress_type = zipfile.ZIP_DEFLATED
        entries = [
            (stub, b"12345678901"),
            (root + "Streaming_History_Audio_2020.json", data),
            (root + "STREAMING_HISTORY_AUDIO_2020_01.JSON", self.audio()),
            (root + "Streaming_History_Audio_2026_0.json", []),
            (root + "Streaming_History_Video_2020.json", b"\xff ignored private-value"),
            (root + "ReadMeFirst.pdf", b"\xff private-value"),
        ]
        p = self.pack("extended-private-filename", entries)
        original = p.read_bytes()
        opened = []
        zopen = zipfile.ZipFile.open

        def only_selected(self, info, *args, **kwargs):
            opened.append(info.filename)
            if not zi._extended(info.filename.rsplit("/", 1)[-1])[0] == "audio":
                raise AssertionError("Opened excluded member")
            return zopen(self, info, *args, **kwargs)

        with patch.object(zipfile.ZipFile, "open", new=only_selected):
            r = zi.import_zips([p], self.out)
        self.assertFalse(r["account"] or r["technical"])
        self.assertTrue(r["extended"])
        self.assertEqual({"account": 0, "technical": 0, "extended": 3}, r["counts"])
        self.assertEqual(1, r["extended_video_files"])
        self.assertEqual([], r["technical_inventory"])
        self.assertEqual(3, len(opened))
        self.assertEqual(data, (self.out/zi.EXTENDED/"Streaming_History_Audio_2020.json").read_bytes())
        self.assertEqual({
            "Streaming_History_Audio_2020.json", "Streaming_History_Audio_2020_1.json",
            "Streaming_History_Audio_2026_0.json",
        }, {f.name for f in (self.out/zi.EXTENDED).iterdir()})
        self.assertEqual(original, p.read_bytes())
        self.assertNotIn("private-", str(r))

    def test_three_zips_separate(self):
        a = self.pack("a", [("StreamingHistory_music_0.json", []), ("YourLibrary.json", {})])
        t = self.pack("t", [("RawCoreStream.json", [])])
        e = self.pack("e", [("Streaming_History_Audio_2020.json", self.audio())])
        r = zi.import_zips([e, t, a], self.out)
        self.assertTrue(r["account"] and r["technical"] and r["extended"])
        self.assertEqual({"account": 2, "technical": 1, "extended": 1}, r["counts"])
        self.assertEqual(["RawCoreStream.json"], r["technical_inventory"])
        self.assertTrue(r["warnings"])  # account identity remains unverified
        self.assertFalse(any((self.out/zi.ACCOUNT).glob("Streaming_History*")))
        self.assertFalse(any((self.out/zi.EXTENDED).glob("StreamingHistory*")))

    def test_flat_bundle_all_three(self):
        p = self.pack("combined", [
            ("StreamingHistory_music_0.json", []), ("RawCoreStream.json", []),
            ("Streaming_History_Audio_2020_1.json", self.audio()),
            ("Streaming_History_Video_2020_1.json", b"ignored"),
            ("private-filename.json", {}),
        ])
        r = zi.import_zips([p], self.out)
        self.assertTrue(all(r[k] for k in zi.FOLDERS))
        self.assertEqual(["RawCoreStream.json"], r["technical_inventory"])
        self.assertEqual(1, r["extended_video_files"])

    def test_extended_duplicate_sources_and_aliases(self):
        e = self.pack("first", [("Streaming_History_Audio_2020.json", [])])
        self.reject([e, self.pack("second", [("Streaming_History_Audio_2021.json", [])])])
        self.reject([self.pack("many", [
            ("a/Streaming_History_Audio_2020.json", []),
            ("b/Streaming_History_Audio_2021.json", []),
        ])])
        self.reject([self.pack("alias", [
            ("Streaming_History_Audio_2020_1.json", []),
            ("Streaming_History_Audio_2020_01.json", []),
        ])])
        self.reject([self.pack("zero", [
            ("Streaming_History_Audio_2020.json", []),
            ("Streaming_History_Audio_2020_0.json", []),
        ])])

    def test_extended_year_range_names(self):
        p = self.pack("range", [
            ("Streaming_History_Audio_2012-2016_007.json", self.audio()),
            ("streaming_history_audio_2012-2016_8.JSON", self.audio()),
            ("Streaming_History_Audio_2019-2019_001.json", []),
            ("Streaming_History_Audio_2026.json", []),
            ("Streaming_History_Video_2012-2016_9.json", b"\xff not opened private-value"),
        ])
        result = zi.import_zips([p], self.out)
        self.assertTrue(result["extended"])
        self.assertEqual(4, result["counts"]["extended"])
        self.assertEqual(1, result["extended_video_files"])
        self.assertEqual({
            "Streaming_History_Audio_2012-2016_7.json",
            "Streaming_History_Audio_2012-2016_8.json",
            "Streaming_History_Audio_2019_1.json",
            "Streaming_History_Audio_2026.json",
        }, {f.name for f in (self.out/zi.EXTENDED).iterdir()})
        self.assertNotIn("private-", str(result))

    def test_extended_invalid_year_range(self):
        for i, name in enumerate((
            "Streaming_History_Audio_2026-2020_0.json",
            "Streaming_History_Video_2026-2020_1.json",
            "Streaming_History_Audio_0000-2020_0.json",
            "Streaming_History_Audio_0000.json",
        )):
            self.reject([self.pack("bad-range"+str(i), [
                ("Streaming_History_Audio_2025_9.json", self.audio()), (name, []),
            ])])

    def test_extended_range_alias_collisions(self):
        pairs = [
            ("Streaming_History_Audio_2012-2016_1.json", "Streaming_History_Audio_2012-2016_01.json"),
            ("Streaming_History_Audio_2012-2016.json", "Streaming_History_Audio_2012-2016_00.json"),
            ("Streaming_History_Audio_2012-2012_1.json", "Streaming_History_Audio_2012_1.json"),
            ("Streaming_History_Audio_2012-2012.json", "Streaming_History_Audio_2012_0.json"),
            ("Streaming_History_Video_2012-2016_1.json", "Streaming_History_Video_2012-2016_01.json"),
            ("Streaming_History_Video_2012-2012.json", "Streaming_History_Video_2012_0.json"),
        ]
        for i, pair in enumerate(pairs):
            self.reject([self.pack("range-alias"+str(i), [
                ("Streaming_History_Audio_2026.json", self.audio()),
                (pair[0], []), (pair[1], []),
            ])])

    def test_extended_wrong_kind_and_video_only(self):
        self.reject([self.pack("wrong-kind", [(zi.TECH+"/Streaming_History_Audio_2020.json", [])])])
        self.reject([self.pack("wrong-kind2", [(zi.EXTENDED+"/YourLibrary.json", {})])])
        self.reject([self.pack("video", [("Streaming_History_Video_2020.json", [])])])

    def test_extended_bad_json_rolls_back_all(self):
        a = self.pack("account", [("YourLibrary.json",{})])
        for i, bad in enumerate((b"\xff", b"[{", {"ts": "bad"}, [{"endTime": "old", "msPlayed": 1}])):
            e = self.pack("bad"+str(i), [
                ("Streaming_History_Audio_2020.json", self.audio()),
                ("Streaming_History_Audio_2021.json", bad),
            ])
            self.reject([a,e])
        e = self.pack("valid", [("Streaming_History_Audio_2020.json", self.audio())])
        r = zi.import_zips([e], self.out)
        self.assertFalse(r["account"])
        self.assertEqual([], list((self.out/zi.ACCOUNT).iterdir()))

    def test_extended_independent_budgets(self):
        entries = [(f"Streaming_History_Audio_{yr}.json", []) for yr in range(2020,2022)]
        p = self.pack("ext", entries)
        with patch.object(zi, "MAX_EXTENDED_TOTAL", 3):
            self.reject([p])
        with patch.object(zi, "MAX_EXTENDED_STRUCTURAL_TOTAL", 1):
            self.reject([p])
        with patch.object(zi, "MAX_TOTAL", 1), patch.object(zi,"MAX_STRUCTURAL_TOTAL",1):
            r=zi.import_zips([p], self.out)
        self.assertEqual(2,r["counts"]["extended"])

    def test_official_stub_metadata_exception_is_narrow(self):
        info = zipfile.ZipInfo(zi.EXTENDED+"/")
        info.create_system = 0
        info.external_attr = 0
        info.file_size = 11
        info.compress_size = 13
        info.compress_type = zipfile.ZIP_DEFLATED
        info.flag_bits = 2056
        self.assertTrue(zi._parts(info)[1])
        for attr, value in [
            ("file_size", 12), ("compress_size", 14), ("compress_type", zipfile.ZIP_STORED),
            ("external_attr", stat.S_IFLNK << 16), ("external_attr", 0x400), ("create_system",3),
            ("flag_bits", 2057), ("orig_filename", "unrelated/"), ("orig_filename", "../"+zi.EXTENDED+"/"),
        ]:
            with self.subTest(attr=attr, value=value), patch.object(info, attr, value):
                with self.assertRaises(zi.ImportZipError):
                    zi._parts(info)

    def test_bad_selection(self):
        self.reject([])
        self.reject([self.base/"missing.zip"])
        self.reject([self.base/"1.zip"]*4)


if __name__ == "__main__":
    unittest.main()

