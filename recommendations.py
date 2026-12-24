"""Offline recommendation evidence for Spotify Listening Atlas; no network or writes."""
from __future__ import annotations

import json
import re
from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

TECH = "Spotify Technical Log Information"
ACCT = "Spotify Account Data"
SOURCES = (
    ("Daylist", "DaylistGenerated", "message_tracks"),
    ("DJ", "DJTrackServed", "message_track_uri"),
    ("Release Radar", "ReleaseRadarServedRecs", "message_track_uris"),
)
URI = re.compile(r"spotify:track:[0-9A-Za-z]{22}\Z")
PRIVATE = re.compile(r"(?:https?://|spotify:|\b[^\s@]+@[^\s@]+\.[^\s@]+|\b(?:\d{1,3}\.){3}\d{1,3}\b)", re.I)
DAYPART = {"early morning": "早朝", "morning": "朝", "afternoon": "午後", "evening": "夕方", "night": "夜", "late night": "深夜"}
WEEK = {"Monday": "月", "Tuesday": "火", "Wednesday": "水", "Thursday": "木", "Friday": "金", "Saturday": "土", "Sunday": "日"}
W = timedelta(days=7)


def _label(x):
    if not isinstance(x, str) or PRIVATE.search(x):
        return ""
    return " ".join(x.split())[:160]


def _track(x):
    return x if isinstance(x, str) and URI.fullmatch(x) else None


def _items(x):
    return x if isinstance(x, list) else []


def _date(row):
    x = row.get("timestamp_utc")
    if not isinstance(x, str):
        return None
    try:
        t = datetime.fromisoformat(x.replace("Z", "+00:00"))
        return t.astimezone(timezone.utc) if t.tzinfo else None
    except (ValueError, OverflowError):
        return None


def _bounds(dates):
    good = [d for d in dates if d is not None]
    return (min(good), max(good)) if good else (None, None)


def _period(span):
    return f"{span[0]:%Y-%m-%d} ～ {span[1]:%Y-%m-%d}" if span[0] else "日付不明"


def _freq(c):
    return sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))


def _rankmap(c):
    ranks = {}
    for i, (_, n) in enumerate(_freq(c), 1):
        ranks.setdefault(n, i)
    return ranks


def _ratio(n, denom):
    return f"{100*n/denom:.1f}%" if denom else "分母なし"


def _terms(r, field):
    return {l for x in _items(r.get("message_" + field + "_terms")) if (l := _label(x))}


def _facts(rows, field):
    slots, event_ct, first = Counter(), Counter(), {}
    bad = 0
    for r in rows:
        t = _date(r)
        v = r.get(field)
        seq = [v] if field == "message_track_uri" else _items(v)
        ids = [u for x in seq if (u := _track(x))]
        bad += len(seq)-len(ids)
        slots.update(ids)
        for u in set(ids):
            event_ct[u] += 1
            if t is not None and (u not in first or t < first[u]):
                first[u] = t
    return slots, event_ct, first, bad


def build(root: Path) -> dict:
    """Read allowlisted local exports; expose labels/aggregates, never raw IDs."""
    root = Path(root).resolve()
    warnings, sections, cards = [], [], []
    def get(path, kind):
        try:
            path = path.resolve()
            path.relative_to(root)
            with path.open(encoding="utf-8-sig") as f:
                v = json.load(f)
            if not isinstance(v, kind):
                raise ValueError
            if kind is list:
                rows = [r for r in v if isinstance(r, dict)]
                if len(rows) != len(v):
                    warnings.append(f"{path.name}: 行の形式が異なる {len(v)-len(rows):,} 件を除外。")
                v = rows
            return v
        except (OSError, UnicodeError, ValueError, RecursionError):
            warnings.append(f"{path.name}: 未収録、または形式を読み取れないため未集計。")
            return None

    def get_parts(folder, stem):
        paths=[p for p in sorted(folder.glob(stem+"*.json")) if re.fullmatch(re.escape(stem)+r"(?:_\d+)?\.json",p.name)]
        if not paths: return get(folder/(stem+".json"),list)
        values=[get(p,list) for p in paths]
        return [r for v in values if v is not None for r in v] if any(v is not None for v in values) else None
    def sec(title, note, columns, rows):
        sections.append(dict(title=title, note=note, columns=columns, rows=rows))
    def card(label, value, detail):
        cards.append(dict(label=label, value=str(value), detail=detail))
    tech, account = root/TECH, root/ACCT
    streams = get_parts(tech,"RawCoreStream")
    saved_src = get(account/"YourLibrary.json", dict)
    saved_ok = saved_src is not None and isinstance(saved_src.get("tracks"), list)
    if saved_src is not None and not saved_ok:
        warnings.append("YourLibrary.json: 保存曲一覧がないため保存状態は判定不可。")
    saved, name_opts = set(), defaultdict(set)
    def register(uri, title, artist):
        title, artist = _label(title), _label(artist)
        if uri and title and artist:
            name_opts[uri].add((title, artist))
    for r in _items((saved_src or {}).get("tracks")):
        if isinstance(r, dict) and (u := _track(r.get("uri"))):
            saved.add(u)
            register(u, r.get("track"), r.get("artist"))
    for p in sorted(account.glob("Playlist*.json")):
        if not re.fullmatch(r"Playlist[0-9]+\.json", p.name):
            continue
        exported = get(p, dict) or {}
        for pl in _items(exported.get("playlists")):
            if not isinstance(pl, dict): continue
            for r in _items(pl.get("items")):
                tr = r.get("track") if isinstance(r, dict) else None
                if isinstance(tr, dict):
                    register(_track(tr.get("trackUri")), tr.get("trackName"), tr.get("artistName"))
    # Never merge by name; omit unresolved or ambiguous local names from named rankings.
    names = {u:next(iter(v)) for u,v in name_opts.items() if len(v)==1}
    played = set()
    play_times = defaultdict(list)
    observed = []
    for r in streams or []:
        u = _track(r.get("message_content_uri"))
        ms = r.get("message_ms_played")
        if not u or r.get("message_media_type") != "audio" or type(ms) is not int or ms < 0:
            continue
        t = _date(r)
        if t:
            observed.append(t)
        if ms >= 30000:
            played.add(u)
            if t:
                play_times[u].append(t)
    for a in play_times.values(): a.sort()
    span = _bounds(observed)
    play_ok = streams is not None and bool(observed)
    events, facts, spans = {}, {}, {}
    for label, fname, key in SOURCES:
        rows = get_parts(tech,fname)
        events[label] = rows
        facts[label] = _facts(rows or [], key)
        spans[label] = _bounds(_date(r) for r in rows or [])
        if facts[label][3]:
            warnings.append(f"{label}: 曲IDでない {facts[label][3]:,} 枠を除外。")
    keys = [a for a,_,_ in SOURCES if events[a] is not None]
    unique = set().union(*(set(facts[k][0]) for k in keys))
    total = sum(sum(facts[k][0].values()) for k in keys)
    if keys:
        card("推薦枠", f"{total:,}", f"収録 {len(keys)} 種類の生成・配信ログ。再登場を含み、再生数ではありません。")
        card("推薦に登場した曲", f"{len(unique):,} 曲", "同じ曲IDは3つの推薦元をまたいでも1曲。")
        if play_ok and unique:
            hits = len(unique & played)
            card("再生記録とも一致", f"{hits:,} 曲", f"推薦 {len(unique):,} 曲中 {_ratio(hits,len(unique))}。音声の1記録30秒以上・全観測期間。")
        if saved_ok and unique:
            hits = len(unique & saved)
            card("保存曲とも一致", f"{hits:,} 曲", f"推薦 {len(unique):,} 曲中 {_ratio(hits,len(unique))}。保存時期や経路は判定しません。")
    overview, joins, windows = [], [], []
    for label in keys:
        rows, b = events[label], spans[label]
        c, e, first, _ = facts[label]
        us, num = set(c), len(c)
        overview.append([label,_period(b),len(rows),sum(c.values()),num,sum(c.values())-sum(e.values())])
        p, s = len(us & played),len(us & saved)
        joins.append([label,num,p if play_ok else "判定不可",_ratio(p,num) if play_ok else "—",
                      s if saved_ok else "判定不可",_ratio(s,num) if saved_ok else "—",
                      len(us & played & saved) if play_ok and saved_ok else "判定不可"])
        eligible = {u:t for u,t in first.items() if span[0] and span[0] <= t and t + W <= span[1]}
        matched = 0
        for u,t in eligible.items():
            a = play_times.get(u, [])
            i = bisect_right(a,t)
            matched += i < len(a) and a[i] <= t+W
        windows.append([label,num,len(eligible) if play_ok else "判定不可",matched if play_ok else "判定不可",
                        _ratio(matched,len(eligible)) if play_ok else "—"])
    sec("どの推薦面に、どれだけ載ったか",
        "日付はUTC。Daylistは生成、DJとRelease Radarは配信イベント。枠＝曲IDの出現1回。同一リストに同じ曲が2枠あれば2枠・1曲。画面表示、人が見たこと、再生を保証しません。",
        ["推薦元","観測期間（UTC）","ログ件数","曲枠","異なる曲","同じログ内の重複枠"], overview)
    sec("推薦曲を、実際の再生・保存と照合",
        f"分母は各推薦元の異なる曲ID。再生＝RawCoreStreamで同じ音声曲IDに単一30秒以上の記録あり（観測 {_period(span)} UTC）。"
        "保存＝YourLibraryの書き出し時点。前後の順序・推薦の効果・未観測期間の行動は不明。「一致なし」は「聴いていない」ではありません。",
        ["推薦元","推薦曲","再生一致曲","再生一致率","保存一致曲","保存一致率","両方一致"], joins)
    sec("最初に推薦記録が出た後、7日以内に再生記録がある曲",
        "各推薦元で曲IDごとに初登場を1回だけ判定。初登場から7日先までが音声音楽ログの最初と最後の記録の内側にある曲のみ分母。"
        "初登場と同時刻は除き、7日後ちょうどは含む。途中の収録漏れや過去の推薦の有無は不明。別の経路からの再生も含みます。",
        ["推薦元","推薦曲","判定対象曲","7日以内に30秒以上","対象曲に占める割合"],windows)
    day_rows = events.get("Daylist")
    if day_rows is not None:
        roles = [("recsplanation","推薦理由"),("title","タイトル"),("description","説明文")]
        fields = {k:Counter() for k,_ in roles}
        missing = Counter()
        parts, weekdays = defaultdict(list),defaultdict(list)
        for r in day_rows:
            for k,_ in roles:
                labels = _terms(r,k)
                fields[k].update(labels)
                if not labels: missing[k]+=1
            parts[r.get("message_daypart") if isinstance(r.get("message_daypart"),str) else None].append(r)
            weekdays[r.get("message_day_of_week") if isinstance(r.get("message_day_of_week"),str) else None].append(r)
        # Keep independent ranks and shared denominators visibly aligned.
        ranks = [_freq(fields[k]) for k,_ in roles]
        termrows = []
        for i in range(min(30,max((len(x) for x in ranks), default=0))):
            row=[i+1]
            for col in ranks:
                if i<len(col):
                    term,count=col[i]
                    row += [term,count,_ratio(count,len(day_rows))]
                else: row += ["—","—","—"]
            termrows.append(row)
        sec("Daylistはどんな言葉で選曲を説明したか",
            f"生成 {len(day_rows):,} 件が共通の分母。各欄は別の出現回数順（上位30語、同数はラベル順）。同じ欄の同じ語は1生成につき1回。"
            "英語はログ原文。ジャンル・ムード・活動などが混在し、個人の好きなジャンルの順位ではありません。複数ラベルのため割合の合計は100%になりません。",
            ["表示順","推薦理由の語","件数（理由）","割合（理由）","タイトルの語","件数（題）","割合（題）","説明文の語","件数（説明）","割合（説明）"],termrows)
        def grouped(groups, order):
            out=[]
            for key,japanese in order.items():
                subset = groups.get(key, [])
                if not subset: continue
                reason,desc = Counter(),Counter()
                for r in subset:
                    reason.update(_terms(r,"recsplanation")); desc.update(_terms(r,"description"))
                def tops(c): return " / ".join(f"{l} ({n})" for l,n in _freq(c)[:3]) or "語の記録なし"
                out.append([japanese,len(subset),tops(reason),tops(desc)])
            other = sum(len(v) for k,v in groups.items() if k not in order)
            if other: out.append(["その他・不明",other,"—","—"])
            return out
        for title,group,order in [("時間帯",parts,DAYPART),("曜日",weekdays,WEEK)]:
            sec(f"Daylistの{title}別テーマ",
                "Spotifyが生成記録に付けた区分。実際に聴いた日時ではありません。括弧は該当語を含んだ生成件数。それぞれの上位3語。", 
                [title,"生成件数","推薦理由","説明文"],grouped(group,order))
    for label in keys:
        c,e,*_ = facts[label]
        if not c: continue
        ranks = _rankmap(c)
        ranked = sorted(c, key=lambda u: (-c[u], names.get(u,("\uffff","\uffff")), u))
        def ranked_rows(seq):
            out=[]
            for u in seq:
                nm=names.get(u,("曲名未収録","—"))
                out.append([ranks[c[u]],*nm,c[u],e[u],("一致" if u in played else "記録なし") if play_ok else "不明",
                            ("保存あり" if u in saved else "一覧になし") if saved_ok else "不明"])
            return out
        known=sum(u in names for u in c)
        cols=["全体順位","曲名","アーティスト","推薦枠","登場ログ件数","30秒以上の再生","保存"]
        sec(f"{label}で繰り返し推薦された曲",
            f"全{len(c):,}曲のうち名前をローカルで一意に照合できたのは{known:,}曲。"
            "推薦枠数順の先頭20曲。同数は同順位。曲名未収録の行もそれぞれ別の曲ID。音源や未収録の曲名は外部から取得していません。",cols,
            ranked_rows(ranked[:20]))
        sections[-1]["trackLinks"]=[u.rsplit(":",1)[-1] for u in ranked[:20]]
        if any(u not in names for u in ranked[:20]) and any(u in names for u in ranked[20:]):
            sec(f"{label}で曲名が分かる推薦曲",
                f"未特定の曲を飛ばし、名前を確認できた{known:,}曲の上位20曲を抽出。順位は名前のない曲を含む全{len(c):,}曲中の順位。",cols,
                ranked_rows([u for u in ranked if u in names][:20]))
            sections[-1]["trackLinks"]=[u.rsplit(":",1)[-1] for u in ranked if u in names][:20]
    auto = get_parts(tech,"CoreAutoplayLoadingResults")
    if auto is not None:
        statuses = defaultdict(list)
        for r in auto:
            status=r.get("message_response_status")
            statuses[str(status) if type(status) is int else "不明"].append(r)
        rows = []
        for status, sub in sorted(statuses.items()):
            nums = [v for r in sub if type(v := r.get("message_autoplay_tracks_count")) is int and v>=0]
            rows.append([status,len(sub),len(nums),sum(nums) if nums else "不明",sum(n==0 for n in nums)])
        sec("自動再生が読み込んだ候補",
            f"CoreAutoplayLoadingResults: {len(auto):,}件、{_period(_bounds(_date(r) for r in auto))} UTC。"
            "候補曲数は応答で報告された数の合計。個々の曲IDは収録されず、重複を除いた曲数・表示数・実再生数ではありません。",
            ["応答コード","読込ログ件数","曲数記録あり","候補の延べ数","0曲の応答"],rows)
    return {"sections":sections,"cards":cards,"warnings":warnings}

