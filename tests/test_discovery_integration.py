"""Integration safety guards and report-local scope. All fixtures are fictional."""
import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
import build_atlas,discovery,discovery_evaluation

def payload(html):return json.loads(html.split('<script id="dataset" type="application/json">',1)[1].split("</script>",1)[0])

class DiscoveryBundleTests(unittest.TestCase):
    def test_incomplete_long_history_blocks_evaluation_in_bundle(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);p=root/"Spotify Extended Streaming History";p.mkdir()
            (p/"Streaming_History_Audio_2025_0.json").write_text(json.dumps([{"ts":"2025-01-01T00:00:00Z","spotify_track_uri":"spotify:track:"+"ANON"+"0"*18,"master_metadata_album_artist_name":"Demo artist","master_metadata_track_name":"Demo title","ms_played":60000}]),"utf-8")
            (p/"Streaming_History_Audio_2025_1.json").write_text("[broken","utf-8")
            with patch.object(discovery_evaluation,"evaluate_timeline",side_effect=AssertionError("incomplete history must not evaluate")):
                model,ev=build_atlas.discovery_bundle(root)
            self.assertTrue(model["summary"]["available"])
            self.assertGreater(model["summary"]["coverage"]["extended"]["invalidFiles"],0)
            self.assertFalse(ev["available"]);self.assertTrue(ev["reason"])
            self.assertEqual(ev["results"],[])
    def test_discovery_limit_keeps_regular_report(self):
        with tempfile.TemporaryDirectory() as td,patch.object(discovery,"load_timeline",side_effect=discovery.TooLarge()):
            data=payload(build_atlas.render(Path(td),spotify_app={"registered":None}))
            self.assertFalse(data["discovery"]["summary"]["available"])
            self.assertFalse(data["discoveryEvaluation"]["available"])
            self.assertIn("listen",data);self.assertIn("technical",data);self.assertIn("recommendations",data)
            self.assertTrue(data["discovery"]["warnings"])
    def test_local_scope_random_and_explicit_same_report_refresh(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            a=payload(build_atlas.render(root,spotify_app={"registered":True}))
            b=payload(build_atlas.render(root,spotify_app={"registered":False}))
            keep=payload(build_atlas.render(root,spotify_app={"registered":None},discovery_scope=a["discoveryScope"]))
            bad=payload(build_atlas.render(root,spotify_app={"registered":None},discovery_scope="unsafe/path"))
            self.assertRegex(a["discoveryScope"],r"^[0-9a-f]{32}$")
            self.assertNotEqual(a["discoveryScope"],b["discoveryScope"])
            self.assertEqual(a["discoveryScope"],keep["discoveryScope"])
            self.assertRegex(bad["discoveryScope"],r"^[0-9a-f]{32}$")
            self.assertNotEqual(bad["discoveryScope"],a["discoveryScope"])

if __name__=="__main__":unittest.main()
