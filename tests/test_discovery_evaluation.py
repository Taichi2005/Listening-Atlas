"""Anonymous fixtures only. Dates and 22-character IDs below are invented for boundary tests."""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as Record
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import discovery_evaluation as evaluation
from discovery import Exposure, Play

UTC = timezone.utc
MON = datetime(2020, 1, 6, tzinfo=UTC)
W = timedelta(days=7)


def ident(n):
    return str(n).zfill(22)


def play(n, when, ms=30000, source="extended", name="shared fictional title"):
    return Play(ident(n), when, artist="fixture artist", title=name, ms=ms, skipped=None, source=source)


def event(n, when, source="DJ"):
    return Exposure(ident(n), when, source)


def fixture(weeks=3, count=15):
    plays = [play(1, MON - 4 * W), play(1, MON + weeks * W)]
    exposures = []
    for i in range(weeks):
        cutoff = MON + i * W
        n = 100 + 100 * i
        # All candidate IDs have independent identity even when their future names match.
        exposures += [event(n + k, cutoff) for k in range(count)]
        # One exact 30s at a UTC boundary, a distinct listening day, and a subthreshold track.
        plays += [play(n, cutoff + timedelta(seconds=1)),
                  play(n, cutoff + timedelta(days=2)),
                  play(n, cutoff + timedelta(days=2)),
                  play(n + 1, cutoff + W), play(n + 2, cutoff + timedelta(hours=1), ms=29999)]
    return plays, exposures


def reference_order(plays, exposures, cutoff, k, mode):
    heard = {p.id for p in plays if p.time <= cutoff}
    pool = {e.id for e in exposures if e.time <= cutoff} - heard
    return dict(order=sorted(pool)[:k], eligibleIds=sorted(pool), eligible=len(pool))


class DiscoveryEvaluationTests(unittest.TestCase):
    def test_shared_real_ranker_synthetic_timeline_and_no_id_output(self):
        plays, exposures = fixture()
        report = evaluation.evaluate_timeline(plays, exposures)
        self.assertTrue(report["available"], report["reason"])
        self.assertEqual((report["samples"], report["targets"]), (3, 6))
        self.assertEqual(len(report["results"]), 3)
        self.assertTrue(all(set(row) == {"label", "model", "baseline"} for row in report["results"]))
        self.assertNotIn("shared fictional title", json.dumps(report))
        self.assertNotIn(ident(100), json.dumps(report))

    def test_strict_temporal_inputs_and_no_future_only_candidates(self):
        plays, exposures = fixture()
        # Valid later metadata/name or an undated account snapshot may not flow to a past rank.
        future = play(8888, MON + W, source="raw", name="future only")
        plays.append(future)
        exposures.append(event(8888, MON + W + timedelta(hours=1)))
        captured = []
        def spy(p, e, cutoff, k, mode):
            self.assertTrue(all(row.time <= cutoff for row in p + e))
            if cutoff == MON:
                self.assertNotIn(8888, [int(row.id) for row in p + e])
                self.assertFalse(any(row.title == "future only" for row in p))
            captured.append(cutoff)
            return reference_order(p, e, cutoff, k, mode)
        with patch.object(evaluation, "rank_snapshot", side_effect=spy):
            result = evaluation.evaluate_timeline(plays[::-1], exposures[::-1])
        self.assertTrue(result["available"])
        self.assertEqual(captured, [MON, MON + W, MON + 2 * W])

    def test_fail_closed_if_candidate_invariants_drift(self):
        p, e = fixture()
        for bad in (ident(1), ident(123456)):
            def drift(plays, exposures, cutoff, k, mode):
                bad_output = reference_order(plays, exposures, cutoff, k, mode)
                bad_output["eligibleIds"].append(bad)
                return bad_output
            with self.subTest(bad=bad), patch.object(evaluation, "rank_snapshot", side_effect=drift):
                out = evaluation.evaluate_timeline(p, e)
                self.assertFalse(out["available"])
                self.assertEqual(out["results"], [])

    def test_baseline_same_eligible_pool_and_duplicate_events_do_not_promote(self):
        plays = [play(1, MON - 4*W), play(1, MON + 3*W)]
        exposures = []
        # Prior batches' eligible but non-target IDs are explicitly marked played at the next cutoff.
        for i in range(3):
            c = MON + i * W
            ns = [100*(i+1)+j for j in range(11)]
            exposures += [event(n, c) for n in ns] + [event(ns[-1], c)] * 200
            plays += [play(ns[0], c + timedelta(hours=1)), play(ns[-1], c + timedelta(hours=2))]
            plays += [play(n, c + W, ms=0) for n in ns[1:-1]]
        with patch.object(evaluation, "rank_snapshot", side_effect=reference_order):
            result = evaluation.evaluate_timeline(plays, exposures)
        self.assertTrue(result["available"])
        self.assertEqual(result["results"][1]["baseline"], "3 / 6（50.0%）")
        self.assertEqual(result["results"][0]["baseline"], "3 / 3（100.0%）")

    def test_undated_or_zoneless_records_do_not_reach_ranking_or_outcomes(self):
        plays, exposures = fixture()
        before = evaluation.evaluate_timeline(plays, exposures)
        p = plays + [play(100, None, source="raw"), play(101, MON.replace(tzinfo=None))]
        e = exposures + [event(999, None), event(1000, MON.replace(tzinfo=None))]
        self.assertEqual(evaluation.evaluate_timeline(p, e), before)

    def test_preserve_zero_ms_history_and_filter_raw_only_labels(self):
        plays, exposures = fixture()
        # One per week heard exactly at cutoff in raw records; despite later long play not a new target.
        plays += [play(100+100*i, MON+i*W, ms=0, source="raw") for i in range(3)]
        plays += [play(105+100*i, MON+i*W+timedelta(hours=4), source="raw") for i in range(3)]
        result = evaluation.evaluate_timeline(plays, exposures)
        self.assertFalse(result["available"])
        self.assertEqual(result["targets"], 3)
        self.assertEqual(result["results"], [])

    def test_censored_tail_rejected_even_one_second_short(self):
        plays, exposures = fixture(4)
        # The next outcome week stops one second short of its horizon. No date-only rounding.
        limit = MON + 4*W - timedelta(seconds=1)
        plays = [p for p in plays if p.time <= limit] + [play(1, limit)]
        with patch.object(evaluation, "rank_snapshot", side_effect=reference_order):
            result = evaluation.evaluate_timeline(plays, exposures)
        self.assertEqual((result["samples"], result["targets"]), (3, 6))

    def test_duplicate_play_and_same_date_cannot_inflate_relisten(self):
        plays, exposures = fixture()
        # Two targets each week; the second is on day 7 and cannot repeat within that same window.
        # Only three actual re-listens so suppress unstable subgroup even with duplicate rows.
        with patch.object(evaluation, "rank_snapshot", side_effect=reference_order):
            a = evaluation.evaluate_timeline(plays, exposures)
            b = evaluation.evaluate_timeline(plays + plays, exposures + exposures)
        self.assertEqual(a, b)
        self.assertEqual(len(a["results"]), 3)

    def test_relisten_uses_separate_utc_dates_not_download_duplicates(self):
        plays, exposures = fixture(5)
        result = evaluation.evaluate_timeline(plays, exposures)
        self.assertTrue(result["available"])
        self.assertEqual(len(result["results"]), 4)
        self.assertIn(" / 5（", result["results"][2]["model"])

    def test_missing_thin_or_saturated_input_never_generates_accuracy(self):
        plays, exposures = fixture()
        inputs = [([], exposures), (plays, []), ([play(9, MON, source="standard")], exposures),
                  ([play(2, MON - W), play(2, MON+W)], exposures), fixture(1)]
        # Identical preexisting pool of 10 candidates: a top-10 comparison would be tautological.
        inputs.append(([play(1, MON-4*W), play(1, MON+3*W)],
                       [event(100+j, MON+i*W) for i in range(3) for j in range(10)]))
        for p, e in inputs:
            with self.subTest(rows=(len(p), len(e))):
                result = evaluation.evaluate_timeline(p, e)
                self.assertFalse(result["available"])
                self.assertTrue(result["reason"])
                self.assertEqual(result["results"], [])

    def test_fixed_clock_tz_and_incomplete_historical_warmup(self):
        self.assertEqual(evaluation._next_monday(MON.astimezone(timezone(timedelta(hours=9)))), MON)
        self.assertEqual(evaluation._next_monday(MON + timedelta(microseconds=1)), MON + W)
        plays, exposures = fixture(4)
        plays = [p for p in plays if p.time != MON - 4*W] + [play(1, MON - 4*W + timedelta(seconds=1))]
        with patch.object(evaluation, "rank_snapshot", side_effect=reference_order):
            result = evaluation.evaluate_timeline(plays, exposures)
        self.assertEqual(result["samples"], 3)
        self.assertTrue(result["period"].startswith("2020-01-13"))

    def test_invalid_durations_do_not_set_observation_end_or_count_as_targets(self):
        plays, exp = fixture(4)
        last = MON + 4*W
        plays = [p for p in plays if p.time != last]
        # Bad duration records neither stretch the horizon nor qualify as later 30s listens.
        plays += [play(499, last, ms=None), play(499, last, ms=True), play(105, MON+W, ms=None)]
        got = evaluation.evaluate_timeline(plays, exp)
        self.assertTrue(got["available"])
        self.assertEqual((got["samples"], got["targets"]), (3, 6))

    def test_overbudget_or_broken_long_file_does_not_fail_entire_dashboard(self):
        p, e = fixture()
        with patch.object(evaluation, "load_timeline", side_effect=evaluation.TooLarge):
            result = evaluation.build(Path("synthetic"))
        self.assertFalse(result["available"])
        self.assertIn("上限", result["reason"])
        with patch.object(evaluation, "rank_snapshot", return_value={"limited":True}):
            self.assertIn("上限", evaluation.evaluate_timeline(p, e)["reason"])
        with patch.object(evaluation, "load_timeline", return_value=Record(
                plays=p, exposures=e, coverage={"extended":{"invalidFiles":1}})):
            self.assertFalse(evaluation.build(Path("synthetic"))["available"])

    def test_real_loader_undated_catalog_and_future_discovery_do_not_rewrite_history(self):
        p, e = fixture()
        with tempfile.TemporaryDirectory(prefix="atlas-evaluation-fixture-") as tmp:
            root = Path(tmp)
            ext = root / "Spotify Extended Streaming History"
            tech = root / "Spotify Technical Log Information"
            acct = root / "Spotify Account Data"
            for folder in (ext, tech, acct):
                folder.mkdir()
            audio = [dict(ts=r.time.isoformat(), ms_played=r.ms, spotify_track_uri="spotify:track:"+r.id,
                          master_metadata_album_artist_name=r.artist, master_metadata_track_name=r.title)
                     for r in p]
            served = [dict(timestamp_utc=r.time.isoformat(), message_track_uri="spotify:track:"+r.id) for r in e]
            def put(file, rows):
                file.write_text(json.dumps(rows), encoding="utf-8")
            apath = ext / "Streaming_History_Audio_2019-2020_0.json"
            epath = tech / "DJTrackServed.json"
            put(apath, audio)
            put(epath, served)
            before = evaluation.build(root)
            self.assertTrue(before["available"], before["reason"])
            # These undated snapshot labels are intentionally identical to a heard song.
            # If used to prune/rank earlier candidates, the retrospectively chosen order/pool changes.
            snapshot = [dict(artist="fixture artist", track="shared fictional title", uri="spotify:track:"+r.id) for r in e]
            put(acct / "YourLibrary.json", {"tracks":snapshot})
            put(acct / "Playlist1.json", {"playlists":[{"items":[{"track":{"trackUri":t["uri"],
                        "trackName":t["track"], "artistName":t["artist"]}} for t in snapshot]}]})
            # This audio row (and same-day later exposure) must not become a new target in that window.
            when = MON + 2 * W + timedelta(hours=3)
            audio.append(dict(ts=when.isoformat(), ms_played=30000, spotify_track_uri="spotify:track:"+ident(875),
                              master_metadata_album_artist_name="unseen", master_metadata_track_name="future"))
            served.append(dict(timestamp_utc=(when+timedelta(hours=1)).isoformat(), message_track_uri="spotify:track:"+ident(875)))
            put(apath, audio)
            put(epath, served)
            self.assertEqual(evaluation.build(root), before)

    def test_build_passes_only_timed_records_never_snapshot_joins(self):
        p, e = fixture()
        timeline = Record(plays=p, exposures=e, coverage={}, saved={"future snapshot"}, names={"unsafe future name"})
        with patch.object(evaluation, "load_timeline", return_value=timeline) as loader:
            result = evaluation.build(Path("synthetic"))
        loader.assert_called_once_with(Path("synthetic"))
        self.assertTrue(result["available"])
        self.assertNotIn("unsafe future name", json.dumps(result))

if __name__ == "__main__":
    unittest.main()

