"""Synthetic offline fixtures for technical dashboard; imports no real account data."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import technical as t

PRIVATE="SYNTHETIC_PRIVATE_VALUE_NEVER_RENDER"
D1="2026-09-20T14:59:00Z"  # Sun in JST
D2="2026-09-20T15:01:00Z"  # Mon in JST
D3="2026-10-02T00:00:00Z"

def row(ts=D1,os="ios",**kw):
    return dict(timestamp_utc=ts,context_os_name=os,context_device_model=PRIVATE,
                message_playback_id=PRIVATE,message_track_id=PRIVATE,message_ap=PRIVATE,**kw)

def quality(rate,target,ts=D1,os="ios"):
    return row(ts,os,message_bitrate=rate,message_target_bitrate=target)

def download(rate,eth,wifi,carrier,unk,ts=D1,**kw):
    return row(ts,message_bitrate=rate,message_bytes_from_ethernet=eth,
               message_bytes_from_wifi=wifi,message_bytes_from_carrier=carrier,
               message_bytes_from_unknown=unk,**kw)

class TechnicalDashboardTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="atlas-tech-test-")
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.folder=self.root/"Spotify Technical Log Information"
        self.folder.mkdir()
    def write(self,name,rows):
        (self.folder/(name+".json")).write_text(json.dumps(rows),encoding="utf-8")
    def build(self):
        out=t.build(self.root)
        self.assertNotIn(PRIVATE,json.dumps(out,ensure_ascii=False,allow_nan=False))
        sections={x["title"]:x for x in out["sections"]}
        for c in out["dashboard"]["charts"]:
            self.assertIn(c["section"],sections)
            self.assertEqual(len(c["labels"]),len(c["totals"]))
            self.assertTrue(all(isinstance(x,str) for x in c["labels"]))
            for s in c["series"]:
                self.assertEqual(len(c["labels"]),len(s["values"]))
                self.assertTrue(all(v is None or type(v) in (int,float) for v in s["values"]))
            if c["kind"]=="stacked":
                for i,n in enumerate(c["totals"]):
                    self.assertEqual(sum(s["counts"][i] for s in c["series"]),n)
                    if n:
                        self.assertAlmostEqual(sum(s["values"][i] for s in c["series"]),100,delta=.15)
                    else:
                        self.assertTrue(all(s["values"][i] is None for s in c["series"]))
        return out
    def chartmap(self,out): return {c["id"]:c for c in out["dashboard"]["charts"]}
    def test_empty_payload(self):
        a=self.build()
        self.assertEqual(a["dashboard"],dict(range=dict(first=None,last=None),charts=[],insights=[]))
        self.assertTrue(a["warnings"])
    def test_time_buckets_and_file_targets(self):
        self.write("AudioFileSelection",[quality(96000,96000),quality(320000,160000,D2,"windows")])
        self.write("AudioFileSelection_1",[quality(None,-1,D3),quality(160000,320000,None),quality(0,0,D3,PRIVATE),None])
        out=self.build(); c=self.chartmap(out)
        self.assertEqual(c["bitrate_distribution"]["range"],dict(first="2026-09-20",last="2026-10-02"))
        self.assertEqual(c["bitrate_distribution"]["series"][0]["values"],[1,1,1,2])
        self.assertEqual(c["bitrate_distribution"]["series"][1]["values"],[1,1,1,2])
        self.assertEqual(sum(c["bitrate_os"]["totals"]),5)
        self.assertEqual(sum(c["bitrate_target"]["totals"]),5)
        for grain in ("day","week","month"):
            self.assertEqual(sum(c["bitrate_"+grain]["totals"]),4)
        self.assertEqual(c["bitrate_day"]["labels"][:3],["2026-09-20","2026-09-21","2026-09-22"])
        self.assertEqual(c["bitrate_day"]["totals"][:3],[1,1,0])
        self.assertEqual(c["bitrate_week"]["labels"],["2026-09-14","2026-09-21","2026-09-28"])
        self.assertEqual(c["bitrate_week"]["totals"],[1,1,2])
        self.assertEqual(c["bitrate_month"]["labels"],["2026-09","2026-10"])
        self.assertEqual(c["bitrate_month"]["totals"],[2,2])
        self.assertTrue(any(s["counts"]==[2,0,0] or sum(s["counts"])==2 for s in c["bitrate_os"]["series"]))
    def test_download_multi_network_and_cache_only(self):
        self.write("Download",[
            download(96000,0,2000000,3000000,0,message_cdn_initial_latency=42),
            download(96000,0,1000000,0,0,message_cdn_initial_latency=-1),
            download(320000,0,0,0,0,message_cdn_initial_latency=None),
            download(None,None,0,500000,0,message_cdn_initial_latency=100)
        ])
        out=self.build(); c=self.chartmap(out)
        q=c["download_network"]
        self.assertEqual(sum(q["totals"]),4)
        self.assertEqual(len(q["labels"]),4)
        for k in ("複数回線の記録","Wi-Fi","回線別取得0バイト","回線情報が不完全"):
            self.assertIn(k,q["labels"])
        b=c["download_bytes"]
        self.assertEqual(b["series"][0]["values"][b["labels"].index("Wi-Fi")],.003)
        self.assertEqual(b["series"][0]["values"][b["labels"].index("携帯回線")],.0035)
        self.assertEqual(b["totals"][b["labels"].index("有線LAN")],3)
        self.assertEqual(c["latency"]["totals"],[2])
        self.assertEqual(c["latency"]["series"][0]["values"],[71])
        self.assertEqual(c["latency"]["series"][1]["values"],[100])
    def test_submicro_gb_preserves_positive_bytes(self):
        self.write("Download",[download(96000,1,499,0,0)])
        out=self.build();c=self.chartmap(out)["download_bytes"]
        self.assertEqual(c["series"][0]["values"][c["labels"].index("有線LAN")],1e-9)
        self.assertEqual(c["series"][0]["values"][c["labels"].index("Wi-Fi")],499e-9)
        self.assertEqual(c["series"][0]["values"][c["labels"].index("携帯回線")],0.0)

    def test_separate_settings_connection_and_output(self):
        self.write("AudioStreamingSettingsReport",[
            row(message_play_bitrate_wifi=160000,message_play_bitrate_cellular=96000,message_user_selected_play_bitrate_wifi=-1,message_user_selected_play_bitrate_cellular=0),
            row(os="windows",message_play_bitrate_wifi=320000,message_play_bitrate_cellular=None,message_user_selected_play_bitrate_wifi=320000)])
        self.write("AudioRouteSegmentEnd",[
            row(message_current_route_type="Speaker",message_current_route_name=PRIVATE,message_reason="start_playback"),
            row(message_current_route_type="BluetoothA2DPOutput",message_current_route_name=PRIVATE,message_previous_route_type="Speaker",message_reason="route_change"),
            row(message_current_route_type=PRIVATE,message_reason=PRIVATE)])
        self.write("ConnectionInfo",[row(message_reachability_type="wlan",message_ipv6_failed=False),row(message_reachability_type="none",message_ipv6_failed=True)])
        self.write("ConnectTransferResult",[
            row(message_result="success",message_device_type="computer",message_target_device_is_local=True,message_duration=350),
            row(message_result=PRIVATE,message_device_type=PRIVATE,message_target_device_is_local=None,message_duration=-1)])
        out=self.build(); c=self.chartmap(out); sections={s["title"]:s for s in out["sections"]}
        self.assertEqual(sum(c["settings_os"]["totals"]),4)
        self.assertEqual(sum(c["output_os"]["totals"]),3)
        self.assertEqual(sum(c["connection_os"]["totals"]),2)
        self.assertEqual(sum(c["transfer_target"]["totals"]),2)
        self.assertNotIn("bitrate_distribution",c)
        self.assertEqual(sections["実際に報告された出力経路の切替"]["rows"],[["iOS","スピーカー","Bluetooth（A2DP）",1]])
        prefs=sections["OS・回線別の利用者設定"]["rows"]
        self.assertIn(["iOS / Wi-Fi","指定なし (-1)",1,100.0],prefs)
        self.assertIn(["iOS / 携帯回線","自動 (0)",1,100.0],prefs)
        self.assertIn(["Windows / Wi-Fi","320 kb/s",1,100.0],prefs)
        self.assertIn(["Windows / 携帯回線",t.BLANK,1,100.0],prefs)
    def test_diagnostic_sources_and_privacy(self):
        self.write("Stutter",[row()])
        self.write("PlaybackError",[row(message_fatal=True),row(message_fatal=False),row(message_fatal=PRIVATE)])
        self.write("IosAudioSessionInterruption",[
            row(message_interruption_type="began",message_reason="routeDisconnected"),
            row(message_interruption_type="ended",message_should_resume=True)])
        self.write("DeadEndsPlaybackTimeoutEvent",[row(message_signal="slow"),row(message_signal="recovered")])
        self.write("OAuthTokenRefresh",[row(message_token=PRIVATE)])
        out=self.build(); s={x["title"]:x for x in out["sections"]}
        self.assertEqual(sum(self.chartmap(out)["errors"]["totals"]),8)
        self.assertIn(["中断開始","出力経路の切断",1],s["iOS 音声セッションの中断と終了"]["rows"])
        self.assertIn(["中断終了","再開可能フラグあり",1],s["iOS 音声セッションの中断と終了"]["rows"])
        self.assertEqual(s["技術ログ全体の構成と集計対象"]["rows"][0][1:3],[5,5])
        names=[n for _,_,ns in t.INVENTORY_GROUPS for n in ns]
        self.assertEqual(len(names),len(set(names)))
    def test_abnormal_distinct_and_dense_matrix_budget(self):
        from unittest.mock import patch
        self.write("AudioFileSelection",[quality(96000+i,96000,D2) for i in range(5)])
        with patch.object(t,"MAX_RATE_VARIANTS",3):
            with self.assertRaises(t.TechnicalLimitError):
                t.build(self.root)
        self.write("AudioFileSelection",[quality(96000,96000,D2),quality(320000,320000,D3)])
        with patch.object(t,"MAX_CHART_CELLS",1):
            with self.assertRaises(t.TechnicalLimitError):
                t.build(self.root)
        with patch.object(t,"MAX_OBSERVED_DAYS",1):
            with self.assertRaises(t.TechnicalLimitError):
                t.build(self.root)

    def test_corrupt_or_nonsensical_input(self):
        (self.folder/"Download.json").write_text("{bad",encoding="utf-8")
        self.write("AudioFileSelection",[quality(10**100,100),quality(-3,0,"invalid"),quality(True,None,PRIVATE)])
        c=self.chartmap(self.build())
        self.assertNotIn("download_network",c)
        self.assertEqual(c["bitrate_distribution"]["series"][0]["values"],[0,3])
        self.assertEqual(sum(c["bitrate_day"]["totals"]),1)


if __name__=="__main__":
    unittest.main()
