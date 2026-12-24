"""Offline artificial fixtures for candidate generation and rule-based ranking."""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import discovery as d

T0=datetime(2025,1,1,tzinfo=timezone.utc)
def when(day):return T0+timedelta(days=day)
def stamp(day):return when(day).isoformat().replace("+00:00","Z")
def ident(ch):return ch*22
def uri(ch):return "spotify:track:"+ident(ch)
def ext(ch,day,ms=30000,artist="Unit A",title=None,**kwargs):
    return dict(ts=stamp(day),spotify_track_uri=uri(ch),master_metadata_track_name=title or "Song "+ch,
                master_metadata_album_artist_name=artist,ms_played=ms,**kwargs)
def raw(ch,day,ms=30000,display=None):
    return dict(message_content_uri=uri(ch),timestamp_utc=stamp(day),
                message_ms_played=ms,message_media_type="audio",
                message_displayed_content_uri=uri(display) if display else None)
def daylist(day,*chs,labels=("electronic","study")):
    return dict(timestamp_utc=stamp(day),message_tracks=[uri(ch) for ch in chs],message_recsplanation_terms=list(labels))
def library(ch,artist="Unit A",title=None):
    return dict(uri=uri(ch),artist=artist,track=title or "Song "+ch)
def pl(ch,artist="Unit A",title=None):
    return dict(track=dict(trackUri=uri(ch),artistName=artist,trackName=title or "Song "+ch))

class Fixture(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="atlas-discovery-test-");self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.ext=self.root/"Spotify Extended Streaming History";self.ext.mkdir()
        self.acc=self.root/"Spotify Account Data";self.acc.mkdir()
        self.tech=self.root/"Spotify Technical Log Information";self.tech.mkdir()
    def put(self,base,name,rows):
        (base/name).write_text(json.dumps(rows,ensure_ascii=False),encoding="utf-8")
    def audio(self,rows,name="Streaming_History_Audio_2025.json"):
        self.put(self.ext,name,rows)
    def raw(self,rows,name="RawCoreStream.json"):
        self.put(self.tech,name,rows)
    def day(self,rows,name="DaylistGenerated.json"):
        self.put(self.tech,name,rows)
    def lib(self,*rows):
        self.put(self.acc,"YourLibrary.json",{"tracks":rows})
    def playlists(self,*rows):
        self.put(self.acc,"Playlist1.json",{"playlists":[{"items":rows,"name":"PRIVATE-playlist"}]})
    def std(self,*rows):
        self.put(self.acc,"StreamingHistory_music_0.json",rows)
    def rows(self,result):
        return {v["id"]:v for v in result["candidates"]}
    def mode(self,result,mode):
        return next(x["order"] for x in result["modes"] if x["id"]==mode)
    def test_union_and_conservative_history_identity(self):
        self.audio([ext("A",20,0),ext("B",30,title="Old Song"),ext("C",31)])
        self.raw([raw("D",40,0,display="E")])
        self.day([daylist(50,"A","B","C","D","E","F","G","H","I","J","J")])
        self.lib(library("F"),library("G",title="  OLD  song"),library("H",title="Earlier Song"),
                 library("I",artist="Two",title="Title"),library("I",artist="Other",title="Dif"))
        self.playlists(pl("F"),pl("K"))
        self.std({"endTime":"2025-01-02 00:01","msPlayed":0,"artistName":"Unit A","trackName":"earlier song"})
        x=d.build(self.root); r=self.rows(x);s=x["summary"]
        self.assertEqual(s["candidateTotal"],11)
        self.assertEqual(s["seenAny"],4);self.assertEqual(s["displayAliasExcluded"],1)
        self.assertEqual(s["unrecorded"],6)
        self.assertEqual(s["candidateTotal"],s["unrecorded"]+s["seenAny"]+s["displayAliasExcluded"])
        self.assertEqual(set(r),set(map(ident,"FGHIJK")))
        self.assertEqual(r[ident("F")]["category"],"new")
        self.assertEqual(r[ident("G")]["category"],"variant")
        self.assertEqual(r[ident("H")]["category"],"variant")
        self.assertEqual(r[ident("I")]["nameStatus"],"conflict")
        self.assertEqual(r[ident("J")]["nameStatus"],"unknown")
        self.assertEqual(r[ident("J")]["evidence"]["recEvents"],1)
        self.assertEqual(set(self.mode(x,"saved")),{ident("F"),ident("K")})
        self.assertEqual(set(self.mode(x,"new")),{ident("F"),ident("K")})
        self.assertEqual(set(self.mode(x,"variant")),{ident("G"),ident("H")})
        self.assertNotIn("PRIVATE-playlist",json.dumps(x))
    def test_standard_only_names_and_unknown_not_claimed_new(self):
        self.std({"endTime":"2025-01-02 00:01","msPlayed":1,"artistName":"Unit A","trackName":"Song B"})
        self.lib(library("A"),library("B"))
        self.day([daylist(50,"A","B","C")])
        x=d.build(self.root);r=self.rows(x)
        self.assertFalse(x["summary"]["longHistoryAvailable"])
        self.assertEqual(r[ident("A")]["category"],"limited")
        self.assertEqual(r[ident("B")]["category"],"variant")
        self.assertEqual(r[ident("C")]["category"],"unknown")
        self.assertFalse(self.mode(x,"new"))
    def test_invalid_time_is_seen_but_not_future_backtest(self):
        rr=ext("A",4,0);rr["ts"]="bad"
        self.audio([rr,ext("B",3)])
        self.day([daylist(5,"A","C")])
        t=d.load_timeline(self.root)
        x=d.build(self.root,t)
        self.assertNotIn(ident("A"),self.rows(x))
        z=d.rank_snapshot(t.plays,t.exposures,when(5))
        self.assertEqual(set(z["eligibleIds"]),{ident("A"),ident("C")})
    def test_corrupt_extended_partition_limits_new_claims(self):
        self.audio([ext("A",0)])
        (self.ext/"Streaming_History_Audio_2025_1.json").write_text("broken")
        self.lib(library("B"));x=d.build(self.root)
        self.assertEqual(self.rows(x)[ident("B")]["category"],"limited")
        self.assertEqual(x["summary"]["coverage"]["extended"]["invalidFiles"],1)
    def test_partitioned_tech_and_duplicate_bytes(self):
        self.audio([ext("A",0)])
        self.raw([raw("B",5,0)],"RawCoreStream_1.json")
        rec=[daylist(20,"A","B","C","C")]
        self.day(rec,"DaylistGenerated_1.json")
        self.day(rec,"DaylistGenerated_2.json")
        self.day([daylist(21,"D")],"DaylistGenerated_3.json")
        self.lib(library("C"),library("D"))
        x=d.build(self.root);r=self.rows(x)
        self.assertEqual(set(r),set(map(ident,"CD")))
        rc=x["summary"]["coverage"]["recommendations"]["Daylist"]
        self.assertEqual(rc["duplicateFiles"],1);self.assertEqual(rc["files"],2)
        self.assertEqual(rc["slots"],5);self.assertEqual(r[ident("C")]["evidence"]["recEvents"],1)
    def test_affinity_skip_peer_rec_days_without_double_count(self):
        self.audio([ext("A",97,40000,skipped=False),ext("B",98,5000,skipped=True),
                    ext("C",99,30000,skipped=True),ext("D",1,0,skipped=None)])
        self.std({"endTime":"2025-04-08 00:00","msPlayed":30000,"artistName":"Unit A","trackName":"Song A"})
        self.lib(library("E"))
        rs=[daylist(100,"A","E","E"),daylist(100,"A","E","E"),
            daylist(99,"E","A"),daylist(98,"B","E",labels=("music","music"))]
        self.day(rs)
        x=d.build(self.root);e=self.rows(x)[ident("E")]["evidence"]
        self.assertEqual(e["recDays"],3);self.assertEqual(e["recEvents"],3)
        self.assertEqual(e["peerGroups"],2);self.assertEqual(e["peerTotal"],3)
        self.assertEqual(e["artistRecent30"],3);self.assertEqual(e["artistAll"],3)
        self.assertEqual(e["artistSkip"],{"skips":2,"known":3})
        self.assertLess(e["scoreParts"]["new"]["skipPenalty"],0)
        self.assertEqual(e["scoreParts"]["new"]["repeat"]>0,True)
    def test_missing_skip_no_penalty(self):
        self.audio([ext("A",20,1),ext("B",20,1)])
        self.lib(library("C"));x=d.build(self.root);e=self.rows(x)[ident("C")]["evidence"]
        self.assertIsNone(e["artistSkip"])
        self.assertEqual(e["scoreParts"]["new"]["skipPenalty"],0)
    def test_memory_is_old_positive_only_and_raw_later_blocks(self):
        self.audio([ext("A",1),ext("A",2),ext("B",1),ext("B",2),ext("C",1,0),ext("D",200)])
        self.raw([raw("B",195)])
        self.lib(library("A"),library("B"),library("C"))
        x=d.build(self.root);m=x["rediscover"]
        self.assertEqual([v["id"] for v in m],[ident("A")])
        self.assertGreater(m[0]["evidence"]["daysSinceLastNameOrURI"],90)
        self.assertEqual(m[0]["evidence"]["historyPositive"],2)
    def test_diverse_order_and_scores_valid(self):
        self.audio([ext("Z",0)])
        self.lib(*(library(c,artist="Unit A") for c in "ABCDE"),
                 library("F",artist="Unit B"),library("G",artist="Unit C"))
        x=d.build(self.root);r=self.rows(x); order=self.mode(x,"new")
        self.assertEqual(len(order),7);self.assertEqual(len(set(order)),7)
        self.assertEqual(len(set(r[u]["artist"] for u in order[:4])),3)
        for v in r.values():
            for value in v["scoreByMode"].values():
                if value is not None:self.assertTrue(0<=value<=100)
    def test_rank_snapshot_cutoff_independent_of_future_and_undated(self):
        p=[d.Play(ident("A"),when(1),ms=0),d.Play(ident("B"),when(1),ms=30000)]
        e=[d.Exposure(ident(c),when(2),"Daylist",group="one") for c in "ABC"]
        before=d.rank_snapshot(p,e,when(3),20)
        self.assertEqual(before["eligibleIds"],[ident("C")])
        after=d.rank_snapshot(p+[d.Play(ident("C"),when(4),"Future artist","Future title",50000),
                                  d.Play(ident("C"),None,"Undated","Undated",50000)],
                              e+[d.Exposure(ident("D"),when(4),"DJ")],when(3),20)
        self.assertEqual(before,after)
    def test_redaction_and_name_conflict(self):
        self.audio([ext("A",0,artist="nobody@example.test",title="203.0.113.9",ip_addr="198.51.100.1")])
        self.lib(library("B",artist="bad@example.test"),library("C",artist="https://invalid.test"))
        self.day([daylist(1,"B","C",labels=("real","bad@example.test","https://invalid.test"))])
        x=d.build(self.root);s=json.dumps(x,ensure_ascii=False)
        self.assertFalse(any(v in s for v in ("@example.test","203.0.113.9","198.51.100.1","invalid.test","ip_addr")))
        self.assertEqual(self.rows(x)[ident("B")]["nameStatus"],"unknown")
        self.assertIn("real",s)
    def test_safety_bound_does_not_raise(self):
        self.audio([ext("A",1),ext("B",2)])
        with patch.object(d,"MAX_PLAYS",1):
            x=d.build(self.root)
        self.assertFalse(x["summary"]["available"])
        self.assertTrue(x["warnings"])
        self.assertFalse(x["candidates"])
        self.assertTrue(all(not m["order"] for m in x["modes"]))
    def test_no_log_or_history_is_an_explicit_limited_mode(self):
        self.lib(library("A"))
        x=d.build(self.root)
        self.assertEqual(self.rows(x)[ident("A")]["category"],"limited")
        self.assertFalse(self.rows(x)[ident("A")]["evidence"]["artistStatsAvailable"])
        self.assertFalse(self.mode(x,"new"))

    def test_missing_ms_and_non_audio_are_not_affinity(self):
        bad=ext("A",20,0);bad["ms_played"]=None
        amb=ext("B",30,50000,episode_name="Other media")
        self.audio([bad,amb])
        video=raw("C",40);video["message_media_type"]="video"
        self.raw([video])
        self.lib(library("D"))
        self.day([daylist(50,"A","B","C","D")])
        x=d.build(self.root)
        self.assertEqual(set(self.rows(x)),{ident("D")})
        row=self.rows(x)[ident("D")]
        self.assertFalse(row["evidence"]["artistStatsAvailable"])
        self.assertFalse(x["summary"]["longHistoryAvailable"])
        self.assertEqual(row["category"],"limited")
        self.assertEqual(x["summary"]["playedPositive"],0)
        self.assertEqual(x["summary"]["displayAliasExcluded"],1)
    def test_different_roots_are_not_mixed(self):
        self.audio([ext("A",0)])
        timeline=d.load_timeline(self.root)
        with tempfile.TemporaryDirectory(prefix="atlas-other-profile-") as other:
            result=d.build(Path(other),timeline)
        self.assertFalse(result["summary"]["available"])
        self.assertFalse(result["candidates"])
    def test_private_network_and_path_tokens(self):
        for value in ("2001:db8::1", "::1", r"\\UNITSERVER\share", "C:/private/file", r"C:\private\file"):
            self.assertFalse(d._safe(value))
        self.assertEqual(d._safe("Music: a title"),"Music: a title")

if __name__=="__main__":unittest.main()

