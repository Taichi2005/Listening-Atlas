"""Offline fixture tests only; no private exports, accounts or network."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
import extended_listening as model
from listening import build

A, B = "A"*22, "B"*22
EXT = "Spotify Extended Streaming History"
STD = "Spotify Account Data"

def ext(t="2022-01-01T14:59:32Z", ms=30000, ident=A, artist="Test artist", title="Test song", **fields):
    return dict(ts=t, ms_played=ms, master_metadata_track_name=title,
                master_metadata_album_artist_name=artist,
                spotify_track_uri="spotify:track:"+ident if ident else None, **fields)

def std(t="2022-01-01 14:59", ms=30000, title="Test song"):
    return dict(endTime=t, msPlayed=ms, trackName=title, artistName="Test artist")

class HistoryEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="atlas-history-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.e = self.root/EXT
        self.a = self.root/STD
        self.e.mkdir()
        self.a.mkdir()
    def put(self, p, obj):
        p.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    def audio(self, rows, suffix=""):
        self.put(self.e/f"Streaming_History_Audio_2022{suffix}.json", rows)
    def standard(self, rows):
        self.put(self.a/"StreamingHistory_music_0.json", rows)
    def library(self, saved=((A,"Test song"),)):
        self.put(self.a/"YourLibrary.json", {"tracks":[dict(artist="Test artist",track=title,uri="spotify:track:"+i) for i,title in saved]})
    def totals(self, r):
        return [sum(d[i] for d in r["days"]) for i in range(7)]
    def test_extended_only_no_false_library_and_jst_new_day(self):
        self.audio([ext(), ext("2022-01-01T15:00:00Z",ms=1),ext("2022-01-01T15:00:02Z",ms=0)])
        r=build(self.root)
        self.assertEqual(r["source"]["primary"],"extended")
        self.assertEqual(r["source"]["timezone"],"Asia/Tokyo")
        self.assertFalse(r["libOK"])
        self.assertEqual(r["dates"],["2022-01-01","2022-01-02"])
        self.assertEqual(self.totals(r),[3,2,30001,1,0,0,1])
        self.assertEqual(r["days"][0][-1][23],30000)
        self.assertEqual(r["days"][1][-1][0],1)
        self.assertEqual(r["tracks"][0][5:],[[[0,1,1,30000],[1,1,0,1]],A,"extended"])
    def test_standard_only_matching_links_and_unknown(self):
        self.standard([std(),std("2022-01-01 15:00",ms=1000,title="Unknown Track")])
        self.library()
        r=build(self.root)
        self.assertEqual(r["source"]["primary"],"standard")
        self.assertEqual(r["behavior"]["days"],[])
        self.assertEqual(r["tracks"][0][2:], [True,0,1,[[0,1,1,30000]],A,"library"])
        self.assertEqual(self.totals(r),[2,2,31000,1,1,1000,0])
        self.assertEqual(r["source"]["standard"]["first"],"2022-01-01T23:59:00+09:00")
    def test_disjoint_and_overlap_account_history_does_not_extend_main(self):
        self.audio([ext(),ext("2022-01-02T14:00:05Z",ms=2000)])
        self.standard([std("2021-01-01 00:00",ms=1),std("2022-01-01 14:59",ms=30),
                       std("2022-01-01 15:00",ms=40),std("2022-01-02 14:00",ms=50),
                       std("2022-02-02 01:00",ms=2000)])
        self.library()
        self.put(self.a/"Wrapped2022.json", {"topTracks":{"topTracks":[{"trackUri":"spotify:track:"+A}]}})
        r=build(self.root)
        self.assertEqual(self.totals(r),[2,2,32000,1,0,0,0])
        self.assertEqual(len(r["wrapped"]),1)
        self.assertTrue(r["libOK"])
        s=r["source"]["standard"]
        self.assertEqual((s["raw"],s["rows"],s["ms"]),(5,5,2121))
        self.assertEqual(s["outside"],dict(rows=2,positive=2,ms=2001,first="2021-01-01T09:00:00+09:00",last="2022-02-02T10:00:00+09:00"))
    def test_recording_identity_alias_and_ambiguous_same_name(self):
        self.audio([ext(),ext("2022-01-02T14:00:05Z",ident=A,title="New displayed title"),
                    ext("2022-01-03T14:00:05Z",ident=B),ext("2022-01-04T14:00:05Z",ident=None)])
        self.library()
        self.put(self.a/"Playlist1.json",{"playlists":[{"items":[{"track":{"trackName":"Test song","artistName":"Test artist","trackUri":"spotify:track:"+B}}]}]})
        r=build(self.root)
        tr={t[6]:t for t in r["tracks"]}
        self.assertEqual(set(tr),{"",A,B})
        self.assertEqual(tr[A][1:4],["New displayed title",True,0])
        self.assertEqual(tr[B][1:4],["Test song",False,1])
        self.assertEqual(tr[""][1:4],["Test song",False,0])
        self.assertEqual([t[7] for t in [tr[A],tr[B],tr[""]]],["extended","extended","search"])
        self.assertEqual(len(tr[A][5]),2)
        self.assertEqual(r["saved"],1)
    def test_standard_conflicting_ids_are_not_direct_links(self):
        self.standard([std()]);self.library([(A,"Test song"),(B,"Test song")])
        r=build(self.root)
        self.assertEqual((r["tracks"][0][4],r["tracks"][0][6:]),(2,["","search"]))
    def test_duplicate_file_only_not_same_minute_or_repeated_rows(self):
        a=ext()
        b=ext("2022-01-01T14:59:33Z",ms=50)
        self.audio([a,a,b]);self.audio([a,a,b],"_1")
        self.audio([b,ext("2022-01-01T14:59:34Z",ms=100)],"_2")
        r=build(self.root)
        self.assertEqual(self.totals(r),[5,5,60200,2,0,0,0])
        self.assertEqual(r["quality"]["duplicateFiles"],1)
        self.assertEqual(r["source"]["extended"]["overlappingFiles"],1)
        self.assertEqual((r["source"]["extended"]["selected"],r["source"]["extended"]["files"]),(3,2))
    def test_media_and_indeterminate_are_not_music(self):
        self.audio([ext(),ext(episode_name="episode"),ext(audiobook_chapter_uri="spotify:chapter:x"),
                    ext(ident=None,title=None,artist=None), dict(ts="2022-01-01T15:00:00Z",ms_played=30000,spotify_track_uri="spotify:episode:x")])
        self.put(self.e/"Streaming_History_Video_2022.json",[ext(ms=999999)])
        r=build(self.root)
        self.assertEqual(self.totals(r)[0:4],[1,1,30000,1])
        self.assertEqual((r["quality"]["raw"],r["quality"]["nonMusic"],r["quality"]["unclassified"]),(5,3,1))
    def test_observed_denominators_and_only_safe_reasons(self):
        self.audio([ext(ms=0,skipped=True,shuffle=False,offline=None,incognito_mode=False,reason_end="trackdone",reason_start=""),
                    ext(ms=9,skipped="true",shuffle=True,offline=1,incognito_mode=None,reason_end="private-secret-x",reason_start="UNKNOWN"),
                    ext(ms=4,skipped=False,shuffle=None,offline=True,incognito_mode=False,reason_end=None,
                        ip_addr="private-secret-x",platform="private-secret-y",username="private-secret-z",conn_country="private-secret-loc")])
        r=build(self.root)
        b=r["behavior"]["days"][0]
        self.assertEqual((b["n"],b["skipped"],b["shuffle"],b["offline"],b["incognito"]),(3,[1,2],[1,2],[1,1],[0,2]))
        self.assertEqual(b["end"],{"trackdone":1,"other":1})
        self.assertEqual(b["start"],{})
        self.assertNotIn("private-secret",json.dumps(r))
    def test_corrupt_type_unsafe_duration_and_unusable_stamps_not_zero(self):
        self.audio([None,ext(ms=True),ext(ms=-9),ext(ms=model.MAX_MS+1),
                    ext("2022-02-29T12:00:00Z"),ext("2022-01-03T00:00:01"),ext(ms=0)])
        r=build(self.root)
        self.assertEqual(r["quality"]["invalid"],6)
        self.assertEqual(r["quality"]["overlong"],1)
        self.assertEqual(self.totals(r),[1,0,0,0,0,0,1])
    def test_bad_long_source_never_silently_uses_standard(self):
        self.standard([std()])
        p=self.e/"Streaming_History_Audio_2022.json"
        p.write_text("{", encoding="utf-8")
        r=build(self.root)
        self.assertEqual((r["source"]["primary"],r["dates"]),("extended",[]))
        self.assertEqual(r["source"]["extended"]["invalidFiles"],1)
        self.assertEqual(r["source"]["standard"]["outside"]["rows"],0)
        self.audio([ext()])
        with patch.object(model,"MAX_DOCUMENT",16):
            r=build(self.root)
        self.assertEqual(r["source"]["extended"]["invalidFiles"],1)
        self.assertGreater(len(r["warnings"]),0)
    def test_separate_profiles_do_not_share_library_recording_or_wrapped(self):
        self.audio([ext()]);self.library()
        self.put(self.a/"Wrapped2022.json",{"topGenres":{"topGenres":["Synthetic genre"]}})
        other=self.root/"otherprofile";(other/EXT).mkdir(parents=True)
        self.put(other/EXT/"Streaming_History_Audio_2022.json",[ext(ident=B)])
        first=build(self.root);r=build(other)
        self.assertTrue(first["libOK"]);self.assertFalse(r["libOK"])
        self.assertEqual(r["saved"],0);self.assertEqual(r["wrapped"],[])
        self.assertEqual([t[6] for t in r["tracks"]],[B])
        self.assertFalse(r["tracks"][0][2])
    def test_partial_name_keeps_known_title_and_identity(self):
        self.audio([ext(artist=None, title="Known title")])
        r=build(self.root)
        self.assertEqual(r["tracks"][0][1],"Known title")
        self.assertEqual(r["tracks"][0][6:], [A,"extended"])
        self.assertEqual(r["quality"]["missingNames"],1)
    def test_yearrange_and_old_names_mixed_content_ts_not_filename(self):
        self.put(self.e/"Streaming_History_Audio_2019-2020_2.json",
                 [ext("2021-05-01T14:59:00Z", ms=10),ext("2021-05-01T14:59:51Z", ms=200)])
        self.put(self.e/"Streaming_History_Audio_2022-2023.json",
                 [ext("2020-01-01T15:00:04Z")])
        self.audio([ext("2021-05-01T14:59:51Z", ms=300)])
        r=build(self.root)
        source=r["source"]["extended"]
        self.assertEqual((source["files"],source["aliasFiles"],source["invalidFiles"]),(3,0,0))
        self.assertEqual(source["first"],"2020-01-02T00:00:04+09:00")
        self.assertEqual(source["last"],"2021-05-01T23:59:51+09:00")
        self.assertEqual(self.totals(r)[:4],[4,4,30510,1])
        self.assertEqual(r["tracks"][0][5],[[0,1,1,30000],[1,3,0,510]])
    def test_reversed_or_zero_year_range_rejected_with_warning(self):
        self.put(self.e/"Streaming_History_Audio_2024-2023_0.json",[ext()])
        self.put(self.e/"Streaming_History_Audio_0000-2024_1.json",[ext()])
        self.audio([ext(ms=1)])
        r=build(self.root)
        source=r["source"]["extended"]
        self.assertEqual((source["selected"],source["files"],source["invalidFiles"],source["raw"]),(3,1,2,1))
        self.assertEqual(self.totals(r)[:4],[1,1,1,0])
        self.assertEqual(len(r["warnings"]),2)
    def test_alias_duplicates_rejected_and_remaining_unique_parts_retained(self):
        self.put(self.e/"Streaming_History_Audio_2021-2022.json",[ext(ms=1)])
        self.put(self.e/"Streaming_History_Audio_2021-2022_00.json",[ext(ms=2)])
        self.audio([ext(ms=3)])
        self.put(self.e/"Streaming_History_Audio_2022-2022_0.json",[ext(ms=4)])
        self.put(self.e/"Streaming_History_Audio_2021-2022_01.json",[ext(ms=10)])
        self.put(self.e/"Streaming_History_Audio_2021-2022_1.json",[ext(ms=20)])
        self.put(self.e/"Streaming_History_Audio_2021-2022_2.json",[ext(ms=100)])
        r=build(self.root)
        source=r["source"]["extended"]
        self.assertEqual((source["selected"],source["files"],source["invalidFiles"],source["aliasFiles"]),(7,1,6,6))
        self.assertEqual(self.totals(r)[:4],[1,1,100,0])
        self.assertEqual(len(r["warnings"]),3)
    def test_identical_content_across_different_range_and_year_names(self):
        same=[ext(),ext()]
        self.audio(same)
        self.put(self.e/"Streaming_History_Audio_2021-2022_1.json",same)
        self.put(self.e/"Streaming_History_Audio_2021-2022_2.json",[ext(),ext(ms=50)])
        r=build(self.root)
        source=r["source"]["extended"]
        self.assertEqual((source["files"],source["duplicateFiles"],source["aliasFiles"]),(2,1,0))
        self.assertEqual(self.totals(r)[:4],[4,4,90050,3])
    def test_empty_sources_unavailable(self):
        r=build(self.root)
        self.assertEqual((r["source"]["primary"],r["dates"],r["tracks"]),("none",[],[]))
        self.assertFalse(r["libOK"])

if __name__=="__main__":
    unittest.main()

