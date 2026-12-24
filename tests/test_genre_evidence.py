"""Synthetic-only tests for per-year, per-profile image evidence (no account exports)."""
import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from build_atlas import normalize_references
class GenreEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.w={"year":"2025","rankFingerprint":"a"*64,"genres":[["","id_only",0],["Second","daylist",2],["","id_only",0],["","id_only",0],["Fifth","daylist",1]]}
        self.r={"year":2025,"yearConfirmed":True,"genres":["First","Second image","Third","Fourth","Fifth image"],"rankFingerprint":"a"*64,"anchors":[{"rank":2,"logName":"Second","screenName":"Second image"},{"rank":5,"logName":"Fifth","screenName":"Fifth image"}]}
    def status(self):
        return normalize_references({"rankings":[self.r]},[self.w])[1][0]["alignment"]
    def test_exact(self):
        self.assertEqual(self.status(),"aligned")
    def test_mismatched_fingerprint(self):
        self.r["rankFingerprint"]="b"*64
        self.assertEqual(self.status(),"different_ids")
    def test_mismatched_names(self):
        self.r["anchors"][0]["logName"]="Other"
        self.assertEqual(self.status(),"conflict")
    def test_other_year(self):
        self.r["year"]=2026
        self.assertEqual(self.status(),"no_log")
    def test_unknown_year(self):
        self.r["yearConfirmed"]=False
        self.assertEqual(self.status(),"unverified")
    def test_conflicting_log(self):
        self.w["genres"][0]=["","conflict",4]
        self.assertEqual(self.status(),"conflict")
if __name__=="__main__":unittest.main()

