"""Backtest offline discovery on a weekly UTC clock; no network, raw identifiers or names in results."""
from __future__ import annotations

from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from discovery import TooLarge, load_timeline, normalize_id, rank_snapshot
from extended_listening import MAX_MS

K = 10
WEEK = timedelta(days=7)
LOOKBACK = 4 * WEEK
MAX_WEEKS = 12
MIN_WEEKS = 3
MIN_TARGETS = 5
LIMIT_REASON = "安全な集計上限を超えたため、期間の途中だけで精度を計算することはしません。"
BASELINE = "同じ候補を過去の推薦記録の多い順に並べる（同数は曲ID順）"
NOTE = (
    "日時のある記録だけで、月曜0時（UTC）までの順位を再現します。"
    "初めて聴いたと断定せず、その後7日以内に長期履歴で1回30秒以上の再生が記録されたかを調べます。"
    "時刻が同じ再生は過去側、7日後ちょうどは結果側です。保存・プレイリスト・後日の曲名は使いません。"
    "今の画面の並びを丸ごと評価した数字ではありません。ログの途中欠損や記録外の行動、推薦と再生の因果は分かりません。"
)


def _result():
    return dict(available=False, period="", samples=0, k=K, windowDays=7, baseline=BASELINE,
                results=[], reason="", note=NOTE, model="時点情報だけの候補順位")


def _unavailable(report, why):
    report["reason"] = why
    return report


def _next_monday(when):
    when = when.astimezone(timezone.utc)
    midnight = when.replace(hour=0, minute=0, second=0, microsecond=0)
    nxt = midnight + timedelta(days=(-midnight.weekday()) % 7)
    return nxt if nxt >= when else nxt + WEEK


def _percent(n, d):
    return f"{n:,} / {d:,}（{100 * n / d:.1f}%）" if d else "対象なし"


def _id(value):
    # Input records were validated in discovery.load_timeline; never use a name as an ID.
    return normalize_id(value)


def _timed(row):
    value = row.time
    return isinstance(value, datetime) and value.tzinfo is not None and value.utcoffset() is not None


def evaluate_timeline(plays, exposures):
    """Cut off all features before calling the shared ranker. Only long-history rows are labels."""
    report = _result()
    plays = sorted((p for p in plays if _timed(p)), key=lambda row: row.time)
    exposures = sorted((e for e in exposures if _timed(e) and _id(e.id)), key=lambda row: row.time)
    extended = [p for p in plays if p.source == "extended" and _id(p.id) and not getattr(p,"alias",False)
                and type(p.ms) is int and 0 <= p.ms <= MAX_MS]
    if not extended:
        return _unavailable(report, "日時と曲IDを照合できる長期再生履歴がありません。通常履歴だけでは検証できません。")
    if not exposures:
        return _unavailable(report, "照合できる日時・曲IDのある推薦ログがありません。")
    # Generate weeks from actual dated exposures, not from later plays or hits.
    # Forecast only when a recommendation event was recorded in the preceding 7 days.
    periods = sorted({_next_monday(e.time) for e in exposures})
    first, last = extended[0].time, extended[-1].time
    complete = [c for c in periods if first <= c - LOOKBACK and c + WEEK <= last]
    if not complete:
        return _unavailable(report, "推薦記録のある週に、長期履歴の観測開始から28日経過し、その後7日間が観測末端を越えない区間がありません。")
    times = [p.time for p in plays]
    ex_times = [e.time for e in exposures]
    ext_times = [p.time for p in extended]
    eligible_union, shown, common = set(), [set(), set()], Counter()
    totals = [Counter(), Counter()]
    used = []
    for cutoff in complete[-MAX_WEEKS:]:
        past = plays[:bisect_right(times, cutoff)]
        prior = exposures[:bisect_right(ex_times, cutoff)]
        # Snapshots, end-of-export labels and posterior plays never reach the ranker.
        rows = rank_snapshot(past, prior, cutoff, k=K, mode="new")
        if rows.get("limited"):
            return _unavailable(report, LIMIT_REASON)
        eligible = set(map(_id, rows["eligibleIds"]))
        top = list(map(_id, rows["order"]))
        # Defend the evaluator's contract if the live ranker's candidate policy later changes.
        observed = {_id(p.id) for p in past if _id(p.id)}
        exposed = {_id(e.id) for e in prior}
        if not eligible <= exposed or eligible & observed:
            return _unavailable(report, "当時の推薦記録と既聴除外を検証できなかったため、数値を表示しません。")
        # If every candidate fits into one list, ranking cannot beat a simple baseline.
        if len(eligible) <= K or len(top) < K:
            continue
        top = top[:K]
        if len(set(top)) != K or not set(top) <= eligible:
            return _unavailable(report, "候補と順位を同じ条件で照合できなかったため、数値を表示しません。")
        # Duplicated slots or copies of an event do not promote a track in the baseline.
        events = {(_id(e.id), e.source, e.time) for e in prior if _id(e.id) in eligible}
        frequencies = Counter(ident for ident, _, _ in events)
        base = sorted(eligible, key=lambda u: (-frequencies[u], u))[:K]
        # One candidate, one target per week; repeated listening requires separate UTC dates.
        dates = defaultdict(set)
        lo, hi = bisect_right(ext_times, cutoff), bisect_right(ext_times, cutoff + WEEK)
        for p in extended[lo:hi]:
            ident = _id(p.id)
            if ident in eligible and p.ms >= 30_000:
                dates[ident].add(p.time.astimezone(timezone.utc).date())
        positives = set(dates)
        repeated = {u for u, d in dates.items() if len(d) >= 2}
        common["positive"] += len(positives)
        common["repeated"] += len(repeated)
        eligible_union.update(eligible)
        used.append(cutoff)
        for stats, unique, pick in zip(totals, shown, (top, base)):
            picked = set(pick)
            hits = len(picked & positives)
            stats["weeksHit"] += bool(hits)
            stats["hits"] += hits
            stats["repeats"] += len(picked & repeated)
            unique.update(picked)
    n = report["samples"] = len(used)
    if used:
        report["period"] = f"{used[0]:%Y-%m-%d} ～ {used[-1] + WEEK:%Y-%m-%d}（UTC）"
    report["targets"] = common["positive"]
    if n < MIN_WEEKS or common["positive"] < MIN_TARGETS:
        return _unavailable(report, (
            f"数値を表示する条件は、比較可能な週が3週以上、後で30秒以上聴いた候補が5曲以上です（現在 {n}週、{common['positive']}曲）。"
            f"候補が{K}曲を超え、双方で上位{K}曲を出せる週だけを比較します。"
        ))
    def row(label, a, b, d):
        report["results"].append(dict(label=label, model=_percent(a, d), baseline=_percent(b, d)))
    a, b = totals
    row(f"上位{K}曲に後で聴いた曲があった週", a["weeksHit"], b["weeksHit"], n)
    row("後で聴いた候補のうち上位で拾えた曲", a["hits"], b["hits"], common["positive"])
    if common["repeated"] >= MIN_TARGETS:
        row("別のUTC日にも30秒以上聴いた候補のうち拾えた曲", a["repeats"], b["repeats"], common["repeated"])
    row("全比較週の候補のうち一度でも上位に入った曲", len(shown[0]), len(shown[1]), len(eligible_union))
    report["available"] = True
    report["note"] += (
        f" 直前7日に推薦のある、28日以上の履歴と7日先の観測末端を満たす直近最大{MAX_WEEKS}週から、"
        f"候補が{K}曲超で比較可能な週を使用。曲の拾い上げは当時の候補内が分母で、そこで推薦できなかった曲は含みません。"
    )
    return report


def build(root):
    try:
        timeline = load_timeline(root)
    except TooLarge:
        return _unavailable(_result(), LIMIT_REASON)
    return evaluate_loaded(timeline)

def evaluate_loaded(timeline):
    """Apply the same completeness gate when the report builder shares a loaded timeline."""
    if timeline.coverage.get("extended", {}).get("invalidFiles", 0):
        return _unavailable(_result(), "読み込めなかった長期履歴ファイルがあり、過去とその後を同じ条件で比べられません。")
    return evaluate_timeline(timeline.plays, timeline.exposures)

