"""Private offline discovery: fixed rules on the user's selected export only."""
from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from extended_listening import EXT, STD, MAX_DOCUMENT, MAX_MS, media, parse_dt, pieces, source_info

UTC = timezone.utc
REC_SOURCES = (
    ("Daylist", "DaylistGenerated", "message_tracks"),
    ("DJ", "DJTrackServed", "message_track_uri"),
    ("Release Radar", "ReleaseRadarServedRecs", "message_track_uris"),
)
MODE_INFO = (
    ("new", "発掘", "名前も一意で、長期・技術・通常履歴の観測に該当しない曲。好みとの接点を優先。"),
    ("recent", "最近の好み", "発掘と同じ対象。直近の名義再生と推薦日時を強めに評価。"),
    ("explore", "探索寄り", "発掘と同じ対象。聴取の少ない名義・多様な出典も優先。"),
    ("saved", "保存したまま未記録", "発掘対象のうち、書き出し時点の保存一覧またはプレイリストに収録されている曲。"),
    ("memory", "忘れた名曲", "実再生あり。最後の正再生から90日以上、2回以上の正再生または保存あり。"),
    ("variant", "同名・別版の可能性", "同じ正規化曲名・名義の履歴がある別ID。新規とは断定しません。"),
    ("unknown", "曲名未特定", "名称がない、または同じIDに矛盾する名称がある曲。"),
    ("limited", "判定制限", "長期URI履歴がない、または長期分割ファイルに不足・破損がある場合の暫定候補。"),
)
DEFINITIONS = (
    "この機能は選択した書き出しデータだけを用いる固定ルールによる発掘。Spotifyの推薦そのもの・AIモデル・再生確率ではありません。",
    "候補源はDaylist生成、DJ配信、Release Radar配信、保存一覧、プレイリストの曲ID。推薦枠は実再生ではありません。保存・プレイリストは書き出し時点の状態で、保存日時・追加理由を推測しません。",
    "既聴の除外は長期・RawCoreStreamの有効な音楽曲IDの全記録（0ms・時刻や再生時間の欠測を含む）を使用。Rawの別表示URIと長期の他媒体欄と矛盾した曲URIも保守的に除外し、音楽再生とは数えません。Rawの音声以外の実content曲URIは記録として除外するだけで、正再生や好みには加えません。通常履歴や長期の名前のみの記録は正規化した曲名と名義の一致で別版の可能性に分類します。",
    "未記録は収録された観測範囲内の不在です。実際に一度も聴いていないこと、別バージョン・別名での再生がないことは保証しません。入力は同じ人のエクスポートを想定し、アカウントの識別・混在判定は行いません。",
    "曲名と名義は同じ曲IDに保存・プレイリスト・長期履歴が明示した一意の組だけを採用。NFKC、大小文字と空白だけで比較。名称衝突は未特定の別枠で、外部補完や曖昧な名寄せはしません。",
    "好みの集計は長期履歴を優先、長期分割が未選択なら通常履歴、いずれも未選択ならRaw。選択されている上位履歴の破損や欠測を下位履歴で隠しません。長期・通常・Rawの再生数は加算しません。正再生とは記録のms>0。名義は正規化表示名の近似で、同名アーティストの識別ではありません。名義・時刻・再生時間が有効な行がなければ名義親和性/探索性は加点しません。",
    "30/90日は全観測の最終UTC時点から遡ります。現在時刻ではないため再ビルドしても同一入力の順位は同じ。欠測は非再生・嫌いとみなしません。",
    "推薦の反復は異なるUTC日と異なる生成/配信イベント（同じイベント内の重複枠は1回）を区別。Daylist内の共通掲載曲に観測された30秒以上の正再生があれば接点の手がかりです。テーマ語はリスト全体の文脈で、曲固有のジャンルではありません。",
    "各モードのスコアは0〜100の比較用ルール点。推薦日・複数出典・名義再生数・共掲載・保存/プレイリスト・探索性に上限付き加点。明示skippedの記録が名義に3回以上ある場合のみ率に応じ減点。短時間視聴だけでは嫌いと判定しません。",
    "加点の基準は、推薦最終日から120日で新しさ0、log(1+推薦日数)を12日で上限、出典数を3で上限、名義の正再生30/90/全観測をlog(1+件数)で40/120/400件上限（通常の比重25/35/40%、最近モード50/30/20%）、共掲載生成6件、明示保存、プレイリスト3件で各上限。探索性は全観測名義親和性の補数。スキップ減点率は明示skip件数÷(明示有無を記録した件数+3)。",
    "各内訳の最大点（新しさ/推薦反復/出典/親和性/共掲載/保存/プレイリスト/探索性、スキップ最大減点）は発掘15/18/8/24/17/10/5/3、-12、最近25/12/5/32/12/8/4/2、-12、探索12/12/10/16/16/7/5/22、-10、保存12/7/5/25/12/30/7/2、-12。合計を0〜100に収めます。忘れた名曲は経過730日上限35点・正再生80件対数上限45点・保存15点・プレイリスト最大5点と明示スキップ減点。",
    "上位表示は、一意の名義ごと2曲までを先に並べる多様性優先順です。候補が少ない時は残りを後続に表示。未知名を同一名義とはみなしません。点数順の厳密な順位ではありません。",
    "忘れた名曲の再生回数は長期（なければRaw）の同一URI。名前から別URIの再生を加えません。通常履歴の同名やRawで後日再生が確認できる候補は保守的に後回し/除外。上位1,000件まで。",
    "カタログ外の曲の新規探索、楽曲名や音源の検索・取得・再生、アカウント操作は行いません。公開APIも使いません。",
)
MAX_PLAYS = 1_200_000
MAX_EXPOSURES = 750_000
MAX_CANDIDATES = 60_000
MAX_CATALOG_ROWS = 300_000
ID_RE = re.compile(r"(?:spotify:track:)?([A-Za-z0-9]{22})")
URI_RE = re.compile(r"spotify:track:([A-Za-z0-9]{22})")
PRIVATE_RE = re.compile(r"\b[A-Za-z][A-Za-z0-9+.-]*://|spotify:|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|\b(?:\d{1,3}\.){3}\d{1,3}\b|[A-Za-z]:[/\\]|\\\\|(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![0-9A-Fa-f])", re.I)
ANON = frozenset({"unknown", "unknown artist", "unknown track", "不明", "名称未収録", "曲名未収録", "名義未収録"})


class TooLarge(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Play:
    id: str
    time: datetime | None
    artist: str = ""
    title: str = ""
    ms: int | None = 0
    skipped: bool | None = None
    source: str = "extended"
    # The URI was displayed next to actual content, so it is not a play.
    alias: bool = False
    audio: bool = True


@dataclass(frozen=True, slots=True)
class Exposure:
    id: str
    time: datetime | None
    source: str
    labels: tuple[str, ...] = ()
    group: str = ""


@dataclass(slots=True)
class Timeline:
    plays: list[Play]
    exposures: list[Exposure]
    warnings: list[str]
    coverage: dict
    anchor: datetime | None
    root: Path | None = None


@dataclass(slots=True)
class Profile:
    saved: set
    playlists: dict
    names: dict
    warnings: list


def normalize_id(x):
    m = ID_RE.fullmatch(x) if isinstance(x, str) else None
    return m[1] if m else ""


def _uri(x):
    m = URI_RE.fullmatch(x) if isinstance(x, str) else None
    return m[1] if m else ""


def _safe(x, cap=180):
    if not isinstance(x, str) or not x.strip() or len(x)>cap or PRIVATE_RE.search(x):
        return ""
    if any(unicodedata.category(c) in ("Cc", "Cf", "Cs") and not c.isspace() for c in x):
        return ""
    s = " ".join(x.split())
    return s if s.casefold() not in ANON else ""


def _norm(x):
    return " ".join(unicodedata.normalize("NFKC", x).casefold().split())


def _name(artist, title):
    a,t = _safe(artist),_safe(title)
    return (a,t) if a and t else None


def _pairkey(pair):
    return tuple(_norm(x) for x in pair)


def _ms(x):
    return x if type(x) is int and 0 <= x <= MAX_MS else None


def _utc(x):
    if not isinstance(x, datetime) or x.tzinfo is None:
        return None
    try:
        d = x.astimezone(UTC)
        return d if 1970 <= d.year <= 2100 else None
    except (ValueError, TypeError, OverflowError):
        return None


def _stamp(x):
    if not isinstance(x, str) or len(x)>64:
        return None
    try:
        return _utc(datetime.fromisoformat(x.replace("Z", "+00:00")))
    except (ValueError, OverflowError):
        return None


def _iso(t):
    return t.isoformat(timespec="seconds") if t is not None else None


def _date(t):
    return t.date().isoformat() if t is not None else None


def _fit(root,path):
    """Do not read a symlink or junction outside the selected profile."""
    try:
        path.resolve().relative_to(root)
        return not path.is_symlink()
    except (OSError, ValueError, RuntimeError):
        return False


def _safe_file(root,path):
    return _fit(root,path) and path.is_file()


def _load(root,path,kind,warnings):
    if not _safe_file(root,path):
        if path.exists():
            warnings.append("選択した入力先以外への参照を除外しました。")
        return None
    try:
        if path.stat().st_size>MAX_DOCUMENT:
            raise TooLarge
        with path.open("rb") as f:
            data = f.read(MAX_DOCUMENT+1)
        if len(data)>MAX_DOCUMENT:
            raise TooLarge
        obj = json.loads(data.decode("utf-8-sig"))
        if not isinstance(obj,kind):
            raise ValueError
        return obj
    except TooLarge:
        raise
    except (OSError, ValueError, UnicodeError, RecursionError):
        # Caller passes allowlisted basename only.
        warnings.append(path.name+"：形式を読めないため発掘では集計しません。")
        return None


def _tech_parts(root,stem,c,warnings):
    """Match only allowlisted event names; avoid duplicate or ambiguous parts."""
    folder=root/"Spotify Technical Log Information"
    c.update(selected=0,files=0,invalidFiles=0,duplicateFiles=0)
    if not _fit(root,folder):
        c["invalidFiles"]+=1
        warnings.append("選択した入力先以外への技術ログ参照を除外しました。")
        return
    pattern=re.compile(re.escape(stem)+r"(?:_([0-9]{1,8}))?\.json")
    groups=defaultdict(list)
    for p in folder.glob(stem+"*.json"):
        m=pattern.fullmatch(p.name)
        if m:
            c["selected"]+=1
            groups[int(m[1] or "0")].append(p)
            if c["selected"]>512:raise TooLarge
    hashes=set()
    for n,paths in sorted(groups.items()):
        if len(paths)!=1:
            c["invalidFiles"]+=len(paths)
            warnings.append(stem+"：同じ分割番号の技術ログが複数あるため、この分割は未集計。")
            continue
        p=paths[0]
        try:
            if not _safe_file(root,p):raise ValueError
            if p.stat().st_size>MAX_DOCUMENT:raise TooLarge
            with p.open("rb") as f:data=f.read(MAX_DOCUMENT+1)
            if len(data)>MAX_DOCUMENT:raise TooLarge
            h=hashlib.sha256(data).digest()
            if h in hashes:
                c["duplicateFiles"]+=1
                continue
            rs=json.loads(data.decode("utf-8-sig"))
            if not isinstance(rs,list):raise ValueError
            hashes.add(h);c["files"]+=1
        except TooLarge:raise
        except (OSError,ValueError,UnicodeError,RecursionError):
            c["invalidFiles"]+=1
            warnings.append(stem+"：読めない技術ログ分割を除外しました。")
            continue
        del data
        yield rs
        del rs


def _coverage():
    return {"first":None,"last":None,"rows":0,"positive":0,"uriRows":0,
            "files":0,"selected":0,"invalidFiles":0,"invalidRows":0,"aliasRows":0,"nonAudioRows":0}


def _rec_cov():
    return {"first":None,"last":None,"events":0,"slots":0,"tracks":0,"invalidRows":0}


def _touch(c,d):
    if d is not None:
        c["first"] = min(c["first"],d) if c["first"] is not None else d
        c["last"] = max(c["last"],d) if c["last"] is not None else d


def _final_cov(c):
    for k in ("first","last"):
        c[k] = _iso(c[k])


def load_timeline(root: Path) -> Timeline:
    """Only time-stamped facts from their own rows, never names from future snapshots."""
    root = Path(root).resolve()
    warnings, plays, exposures = [], [], []
    cv = {s:_coverage() for s in ("extended","standard","raw")}
    cv["recommendations"] = {s:_rec_cov() for s,_,_ in REC_SOURCES}
    anchor = None

    def add_play(p,c):
        nonlocal anchor
        if len(plays)>=MAX_PLAYS:
            raise TooLarge
        plays.append(p)
        if p.alias:
            c["aliasRows"]+=1
            return
        c["rows"]+=1
        c["positive"]+=int(p.audio and p.ms is not None and p.ms>0)
        c["nonAudioRows"]+=int(not p.audio)
        c["uriRows"]+=bool(p.id)
        c["invalidRows"]+=int(p.time is None or p.ms is None)
        _touch(c,p.time)
        if p.time is not None:
            anchor = max(anchor,p.time) if anchor else p.time

    for ext,folder,pattern,source in (
        (True,root/"Spotify Extended Streaming History",EXT,"extended"),
        (False,root/"Spotify Account Data",STD,"standard"),
    ):
        c=cv[source]
        if not _fit(root,folder):
            warnings.append("選択した入力先以外への履歴参照を除外しました。")
            c["invalidFiles"]+=1
            continue
        # pieces() handles byte-identical duplicates/ambiguous split numbers.
        # Refuse an entire source if a matching file points outside the profile.
        matching=[p for p in folder.glob("*.json") if pattern.fullmatch(p.name)]
        if any(not _safe_file(root,p) for p in matching):
            c["selected"]=len(matching);c["invalidFiles"]=len(matching)
            warnings.append("選択した入力先以外への履歴参照があるため、その履歴は発掘対象外です。")
            continue
        if any(p.stat().st_size>MAX_DOCUMENT for p in matching):
            raise TooLarge
        info=source_info()
        for _,rs in pieces(folder,pattern,info,warnings):
            for r in rs:
                if not isinstance(r,dict):
                    c["invalidRows"]+=1
                    continue
                if ext:
                    kind,ident,k=media(r)
                    if kind!="music":
                        # A track URI explicitly recorded beside other-media evidence is
                        # ambiguous observation only, never a positive music play.
                        if (ambiguous:=_uri(r.get("spotify_track_uri"))):
                            add_play(Play(ambiguous,_utc(parse_dt(r,True)),ms=None,source=source,alias=True,audio=False),c)
                        continue
                    a,t=k
                else:
                    ident="";a=r.get("artistName");t=r.get("trackName")
                a,t=_safe(a),_safe(t)
                dt=_utc(parse_dt(r,ext))
                ms=_ms(r.get("ms_played" if ext else "msPlayed"))
                skip=r.get("skipped") if ext else None
                if type(skip) is not bool:skip=None
                if not ident and not (a and t):
                    c["invalidRows"]+=1
                    continue
                add_play(Play(ident,dt,a,t,ms,skip,source),c)
            del rs
        c.update(files=info["files"],selected=info["selected"],invalidFiles=info["invalidFiles"])

    c=cv["raw"]
    for raw in _tech_parts(root,"RawCoreStream",c,warnings):
        for r in raw:
            if not isinstance(r,dict):
                c["invalidRows"]+=1
                continue
            ident=_uri(r.get("message_content_uri"))
            disp=_uri(r.get("message_displayed_content_uri"))
            dt=_stamp(r.get("timestamp_utc"))
            if ident:
                # Include actual track content even if the media type is video or unknown
                # for conservative absence checks. Preferences use the richer history when present.
                add_play(Play(ident,dt,ms=_ms(r.get("message_ms_played")),source="raw",audio=r.get("message_media_type")=="audio"),c)
            if disp and disp!=ident:
                add_play(Play(disp,dt,ms=None,source="raw",alias=True),c)
        del raw

    for source,file,key in REC_SOURCES:
        c=cv["recommendations"][source]
        ids=set()
        for rs in _tech_parts(root,file,c,warnings):
            for r in rs:
                if not isinstance(r,dict):
                    c["invalidRows"]+=1
                    continue
                c["events"]+=1
                dt=_stamp(r.get("timestamp_utc"))
                v=r.get(key)
                seq=[v] if source=="DJ" else v if isinstance(v,list) else []
                valid=[u for item in seq if (u:=_uri(item))]
                c["slots"]+=len(valid)
                ids.update(valid)
                if not dt or len(valid)!=len(seq) or not valid:c["invalidRows"]+=1
                _touch(c,dt)
                if dt is not None:anchor=max(anchor,dt) if anchor else dt
                labels=()
                if source=="Daylist":
                    acc=set()
                    for field in ("title","description","recsplanation"):
                        terms=r.get("message_"+field+"_terms")
                        if isinstance(terms,list):
                            for x in terms[:100]:
                                if (txt:=_safe(x,90)):acc.add(txt)
                    labels=tuple(sorted(acc)[:30])
                # Deterministic group for exact duplicate generation. Do not expose event/session IDs.
                group=hashlib.sha256(("|".join(sorted(set(valid)))+"|"+(_iso(dt) or "")+"|"+source).encode("ascii")).hexdigest()[:24]
                if len(exposures)+len(set(valid))>MAX_EXPOSURES:
                    raise TooLarge
                for u in set(valid):
                    exposures.append(Exposure(u,dt,source,labels,group))
            del rs
        c["tracks"]=len(ids)
    for c in (cv["extended"],cv["standard"],cv["raw"],*cv["recommendations"].values()):
        _final_cov(c)
    return Timeline(plays,exposures,warnings,cv,anchor,root)


def _profile(root:Path)->Profile:
    root=Path(root).resolve(); warnings=[];saved=set();lists=defaultdict(set); names=defaultdict(set)
    account=root/"Spotify Account Data"; n=0
    def add(u,a,t,pl=None):
        nonlocal n
        n+=1
        if n>MAX_CATALOG_ROWS:raise TooLarge
        if not u:return
        if pl is None:saved.add(u)
        else:lists[u].add(pl)
        if (pair:=_name(a,t)):names[u].add(pair)
    v=_load(root,account/"YourLibrary.json",dict,warnings) or {}
    tracks=v.get("tracks")
    if isinstance(tracks,list):
        for r in tracks:
            if isinstance(r,dict):add(_uri(r.get("uri")),r.get("artist"),r.get("track"))
    del v
    if _fit(root,account):
        for p in sorted(account.glob("Playlist*.json")):
            if not re.fullmatch(r"Playlist[0-9]{1,8}\.json",p.name):continue
            v=_load(root,p,dict,warnings) or {}
            arr=v.get("playlists")
            if not isinstance(arr,list):continue
            for i,pl in enumerate(arr):
                items=pl.get("items") if isinstance(pl,dict) else None
                if not isinstance(items,list):continue
                for row in items:
                    t=row.get("track") if isinstance(row,dict) else None
                    if isinstance(t,dict):add(_uri(t.get("trackUri")),t.get("artistName"),t.get("trackName"),(p.name,i))
            del v
    return Profile(saved,lists,names,warnings)


def _clamp(n,l=1):
    return min(1,max(0,n/l)) if l>0 else 0


def _logcap(n,top):
    return _clamp(math.log1p(max(0,n)),math.log1p(top))


def _age(anchor,t):
    if anchor is None or t is None:return None
    return max(0,(anchor-t).total_seconds()/86400)


def _fresh(anchor,t,days):
    age=_age(anchor,t)
    return max(0,1-age/days) if age is not None else 0


def _choose_primary(plays,force=None):
    if force in ("extended","standard","raw"):return force
    for source in ("extended","standard","raw"):
        if any(p.source==source and p.time is not None and not p.alias and p.ms is not None for p in plays):
            return source
    return "none"


def _resolve(options):
    # The same normalized pair can have capitalization/spacing differences.
    pairs={_pairkey(x) for x in options}
    if len(pairs)>1:return (None,None,"conflict")
    if len(pairs)!=1:return (None,None,"unknown")
    a,t=sorted(options,key=lambda x:(_pairkey(x),x))[0]
    return (a,t,"known")


def _prepare(plays, exposures, anchor, *, cutoff=False, force_primary=None, profile=None):
    """Prepare bounded, point-in-time evidence. No source is queried here."""
    # Do not pass a current Library snapshot to historical evaluation.
    if cutoff and profile is not None:
        raise ValueError("snapshot profile is not time-stamped")
    names=defaultdict(set)
    saved=set(); lists={}
    if profile is not None:
        for u,v in profile.names.items():names[u].update(v)
        saved=profile.saved;lists=profile.playlists
    prior=[]
    seen=set();aliases=set();positives=set();longs=set();all_name_keys=set();name_latest={}
    earliest={};latest={}
    by_source=defaultdict(lambda:defaultdict(lambda:[0,0,0,None,None,0,0]))
    for n,p in enumerate(plays):
        if n>=MAX_PLAYS:raise TooLarge
        d=_utc(p.time)
        if cutoff and (d is None or anchor is None or d>anchor):continue
        u=normalize_id(p.id)
        pair=_name(p.artist,p.title)
        ms=_ms(p.ms)
        if not u and not pair:continue
        if p.alias:
            if u:aliases.add(u)
            continue
        if u:seen.add(u)
        if not p.audio:continue
        if pair:
            k=_pairkey(pair)
            all_name_keys.add(k)
            if u:names[u].add(pair)
        elif not u:
            continue
        prior.append(Play(u,d,*(pair or ("","")),ms,p.skipped if type(p.skipped) is bool else None,p.source))
        if u and d is not None:
            v=by_source[p.source][u]
            v[0]+=1
            if type(p.skipped) is bool:
                v[6]+=1;v[5]+=int(p.skipped)
            if ms is not None and ms>0:
                positives.add(u); v[1]+=1; v[2]+=int(ms>=30_000)
                if ms>=30_000:longs.add(u)
                v[3]=min(d,v[3]) if v[3] else d
                v[4]=max(d,v[4]) if v[4] else d
                earliest[u]=min(earliest[u],d) if u in earliest else d
                latest[u]=max(latest[u],d) if u in latest else d
        if pair and d is not None and ms is not None and ms>0:
            k=_pairkey(pair);name_latest[k]=max(name_latest[k],d) if k in name_latest else d
    primary=_choose_primary(prior,force_primary)
    artist=defaultdict(lambda:[0,0,0,0,0]);artist_stats_available=False
    for p in prior:
        if p.source!=primary or p.time is None:continue
        # For a voluntarily supplied full snapshot, use the known same-ID name
        # only if the original row had no artist. In historical evaluation the
        # names dictionary contains only evidence available by the cutoff.
        a=p.artist
        if not a and p.id:
            a=_resolve(names[p.id])[0] or ""
        if not a:continue
        v=artist[_norm(a)]
        if p.ms is not None:artist_stats_available=True
        if type(p.skipped) is bool:
            v[4]+=1;v[3]+=int(p.skipped)
        if p.ms is not None and p.ms>0:
            v[0]+=1
            age=_age(anchor,p.time)
            v[1]+=int(age is not None and age<=30)
            v[2]+=int(age is not None and age<=90)
    rec=defaultdict(lambda:{"sources":set(),"days":set(),"groups":set(),"first":None,"last":None,"contexts":Counter(),"peer":0,"peerTotal":0})
    groups={}
    for n,e in enumerate(exposures):
        if n>=MAX_EXPOSURES:raise TooLarge
        if e.source not in {s for s,_,_ in REC_SOURCES}:continue
        u=normalize_id(e.id); d=_utc(e.time)
        if not u or (cutoff and (d is None or anchor is None or d>anchor)):continue
        # Group tokens are internal, never output. Default token is the timestamp.
        # Cap the supplied token; track uniqueness is still enforced by sets.
        token=e.group if isinstance(e.group,str) and len(e.group)<=200 else ""
        g=(e.source,d,token)
        group=groups.setdefault(g,[set(),set()])
        group[0].add(u)
        if isinstance(e.labels,(tuple,list)):
            group[1].update(v for x in e.labels[:100] if (v:=_safe(x,90)))
    for (src,d,token),(ids,labels) in groups.items():
        peer_count=len(ids&longs) if src=="Daylist" else 0
        for u in ids:
            v=rec[u]
            v["sources"].add(src);v["groups"].add((src,d,token))
            if d is not None:
                v["days"].add(d.date());v["first"]=min(v["first"],d) if v["first"] else d
                v["last"]=max(v["last"],d) if v["last"] else d
            if src=="Daylist":
                v["contexts"].update(labels)
                v["peerTotal"]+=1
                v["peer"]+=int(peer_count>int(u in longs))
    pool=set(rec)|set(saved)|set(lists)
    if len(pool)>MAX_CANDIDATES:raise TooLarge
    return dict(artistStatsAvailable=artist_stats_available,names=names,saved=saved,lists=lists,seen=seen,aliases=aliases,positive=positives,
                latest=latest,earliest=earliest,nameLatest=name_latest,bySource=by_source,
                seenNames=all_name_keys,artists=artist,rec=rec,pool=pool,primary=primary,anchor=anchor)


def _track_history(s,u):
    # URI stats are taken only from the first source containing records.
    # Standard export has no URI, so no ambiguous attempt to merge by name.
    for q in ("extended","raw"):
        h=s["bySource"].get(q,{}).get(u)
        if h is not None:
            return (q,h)
    return (None,[0,0,0,None,None,0,0])


def _points(e,anchor,last_rec,mode):
    age30=_logcap(e["artistRecent30"],40)
    age90=_logcap(e["artistRecent90"],120)
    all_aff=_logcap(e["artistAll"],400)
    repeat=_logcap(e["recDays"],12)
    fresh=_fresh(anchor,last_rec,120)
    src=_clamp(len(e["recSources"]),3)
    peer=_clamp(e["peerGroups"],6)
    saved=1 if e["saved"] else 0
    playlist=_clamp(e["playlistCount"],3)
    known=e["artistSkip"]
    # Negative evidence needs repeated explicit observations and is shrunk
    # to avoid a single skip dwarfing sparse positive evidence.
    skip=known["skips"]/(known["known"]+3) if known is not None and known["known"]>=3 else 0
    novelty=(1-all_aff) if e["artistKnown"] and e["artistStatsAvailable"] else 0
    weights={
        "new":(15,18,8,24,17,10,5,3,12),
        "recent":(25,12,5,32,12,8,4,2,12),
        "explore":(12,12,10,16,16,7,5,22,10),
        "saved":(12,7,5,25,12,30,7,2,12),
    }[mode]
    aff=(0.50*age30+0.30*age90+0.20*all_aff) if mode=="recent" else (0.25*age30+0.35*age90+0.40*all_aff)
    vals=(fresh,repeat,src,aff,peer,saved,playlist,novelty,-skip)
    keys=("recency","repeat","sources","affinity","cooccurrence","saved","playlist","novelty","skipPenalty")
    parts={k:round(v*w,2) for k,v,w in zip(keys,vals,weights)}
    return round(min(100,max(0,sum(parts.values()))),2),parts


def _common_row(s,u):
    a,t,status=_resolve(s["names"].get(u,set()))
    r=s["rec"].get(u)
    av=s["artists"].get(_norm(a),[0,0,0,0,0]) if a else [0,0,0,0,0]
    source,h=_track_history(s,u)
    srcs=sorted(r["sources"],key=lambda x:("Daylist","DJ","Release Radar").index(x)) if r else []
    saved=u in s["saved"];lists=len(s["lists"].get(u,()))
    sources=srcs+ (["保存"] if saved else [])+(["プレイリスト"] if lists else [])
    contexts=sorted(r["contexts"].items(),key=lambda kv:(-kv[1],kv[0]))[:8] if r else []
    e=dict(recDays=len(r["days"]) if r else 0,recEvents=len(r["groups"]) if r else 0,recSources=srcs,
           daylistContexts=[{"label":k,"events":n} for k,n in contexts],
           peerGroups=r["peer"] if r else 0, peerTotal=r["peerTotal"] if r else 0,
           artistRecent30=av[1],artistRecent90=av[2],artistAll=av[0],artistKnown=bool(a),artistStatsAvailable=s["artistStatsAvailable"],
           artistSkip={"skips":av[3],"known":av[4]} if av[4] else None,saved=saved,playlistCount=lists,
           historySource=source,historyPositive=h[1],historyTotal=h[0],history30s=h[2],historySkip={"skips":h[5],"known":h[6]} if h[6] else None,
           lastPlayed=_iso(s["latest"].get(u)),firstPlayed=_iso(s["earliest"].get(u)),
           historyMatch="uri" if u in s["seen"] else "displayAlias" if u in s["aliases"] else "none",
           scoreParts={})
    return dict(id=u,title=t,artist=a,nameStatus=status,sources=sources,
                first=_iso(r["first"]) if r else None,last=_iso(r["last"]) if r else None,
                scoreByMode={k:None for k,_,_ in MODE_INFO},reasons=[],evidence=e)


def _reasons(row):
    e=row["evidence"];r=[]
    if e["saved"]:r.append("保存一覧に収録")
    if e["playlistCount"]:r.append(f"プレイリスト {e['playlistCount']}件に収録")
    if e["recDays"]:r.append(f"推薦 {e['recDays']}日・{e['recEvents']}イベントに登場（再生数ではない）")
    elif e["recEvents"]:r.append("日時不明の推薦記録あり")
    if len(e["recSources"])>1:r.append(f"{len(e['recSources'])}種類の推薦面から登場")
    if e["artistAll"]:r.append(f"同じ名義の正再生：直近30日 {e['artistRecent30']}件・90日 {e['artistRecent90']}件・全観測 {e['artistAll']}件")
    if e["artistKnown"] and e["artistStatsAvailable"] and not e["artistAll"]:r.append("採用履歴に同じ名義の正再生なし（探索候補）")
    elif not e["artistStatsAvailable"]:r.append("名義の親和性を計算できる履歴が不足")
    if e["peerGroups"]:r.append(f"30秒以上の再生が確認できる曲とDaylist {e['peerGroups']}生成で共掲載")
    if e["daylistContexts"]:r.append("推薦リスト文脈："+ " / ".join(v["label"] for v in e["daylistContexts"][:3]))
    if e["artistSkip"] and e["artistSkip"]["known"]>=3:
        v=e["artistSkip"];r.append(f"明示スキップ {v['skips']}/{v['known']}件（名義・記録ありのみ）")
    if row["category"]=="variant":
        r.append("同じ曲名・名義の既存記録があり、別版の可能性")
    if row["category"]=="unknown":
        r.append("ローカルに十分な名称がない、または候補名称が競合")
    if row["category"]=="limited":
        r.append("長期の曲IDによる照合が不足しているため判定制限")
    if row["category"]=="memory":
        r.insert(0,f"同一曲IDの正再生 {e['historyPositive']}件・最後の再生 {_date(_stamp(e['lastPlayed'])) or '不明'}")
    return r or ["収録ログだけでは追加の根拠がありません。"]


def _candidate(s,u,reliable=True,backtest=False):
    row=_common_row(s,u);e=row["evidence"];status=row["nameStatus"]
    if status!="known":
        category="unknown"
    elif _pairkey((row["artist"],row["title"])) in s["seenNames"]:
        category="variant";e["historyMatch"]="name"
    elif not reliable:
        category="limited"
    else:
        category="new"
    row["category"]=category
    last_rec=_stamp(row["last"])
    # scoreParts includes comparison inputs even for separate tabs;
    # scoreByMode is null whenever the candidate is not eligible for that tab.
    for mode in ("new","recent","explore","saved"):
        eligible=backtest or category=="new" and (mode!="saved" or e["saved"] or e["playlistCount"]>0)
        if not eligible and not (category!="new" and mode=="new"):continue
        score,parts=_points(e,s["anchor"],last_rec,mode)
        if eligible:
            row["scoreByMode"][mode]=score
            e["scoreParts"][mode]=parts
        if category!="new" and mode=="new":
            row["scoreByMode"][category]=score
            e["scoreParts"][category]=parts
    row["reasons"]=_reasons(row)
    return row


def _memory(s,u):
    row=_common_row(s,u);e=row["evidence"];t=s["latest"].get(u)
    if row["nameStatus"]!="known" or t is None:
        return None
    k=_pairkey((row["artist"],row["title"]))
    last=max(t,s["nameLatest"].get(k,t))
    age=_age(s["anchor"],last)
    if age is None or age<90 or not e["historyPositive"] or not (e["historyPositive"]>=2 or e["saved"]):
        return None
    row["category"]="memory";e["daysSinceLastNameOrURI"]=int(age)
    parts={"elapsed":round(35*_clamp(age,730),2),
           "repeat":round(45*_logcap(e["historyPositive"],80),2),
           "saved":15 if e["saved"] else 0,
           "playlist":round(5*_clamp(e["playlistCount"],3),2)}
    sk=e["historySkip"]
    parts["skipPenalty"]=-round(15*sk["skips"]/(sk["known"]+3),2) if sk is not None and sk["known"]>=3 else 0
    row["scoreByMode"]["memory"]=round(max(0,sum(parts.values())),2)
    e["scoreParts"]["memory"]=parts
    row["reasons"]=_reasons(row)
    return row


def _order(rows,mode):
    """Diversity: take the first two per name in each wave before repeats."""
    eligible=[r for r in rows if r["scoreByMode"].get(mode) is not None]
    eligible.sort(key=lambda r:(-r["scoreByMode"][mode],r["id"]))
    # Rather than repeatedly scanning queues, precompute the wave index.
    counts=Counter(); ordered=[]
    for idx,r in enumerate(eligible):
        artist=_norm(r["artist"]) if r["artist"] else None
        key=("name",artist) if artist else ("id",r["id"])
        wave=counts[key]//2;counts[key]+=1
        ordered.append((wave,idx,r["id"]))
    ordered.sort()
    return [v[2] for v in ordered]


def rank_snapshot(plays, exposures, cutoff, k=20, mode="new"):
    """Historical evaluation; all row facts are at or before cutoff.

    Unknown-name URI candidates participate (no future metadata, Library snapshot or name guessing).
    eligibleIds is only for exact backtest denominator/baseline matching, never rendered.
    """
    cut=_utc(cutoff)
    if cut is None or type(k) is not int or k<0 or mode not in ("new","recent","explore"):
        raise ValueError("invalid discovery snapshot")
    try:
        s=_prepare(plays,exposures,cut,cutoff=True)
        pool=s["pool"]-s["seen"]-s["aliases"]
        rows=[]
        for u in sorted(pool):
            r=_candidate(s,u,backtest=True)
            if r["category"]!="variant":rows.append(r)
        ids=[r["id"] for r in rows]
        return {"order":_order(rows,mode)[:k],"eligible":len(ids),"eligibleIds":ids}
    except TooLarge:
        return {"order":[],"eligible":0,"eligibleIds":[],"limited":True}


def _modes(rows, memory):
    modes=[]
    for name,label,note in MODE_INFO:
        order=_order(memory if name=="memory" else rows,name)
        modes.append(dict(id=name,label=label,note=note,order=order))
    return modes


def _blank_summary():
    return dict(available=False,candidateTotal=0,unrecorded=0,known=0,strictNamed=0,variants=0,
                unknownNames=0,conflicts=0,limited=0,rediscover=0,rediscoverTotal=0,
                seenAny=0,playedPositive=0,displayAliasExcluded=0,longHistoryAvailable=False,
                savedUnrecorded=0,playlistUnrecorded=0,historySource="none",coverage={},
                anchorDate=None,anchorTime=None)


def unavailable(reason=None):
    return dict(schema=1,summary=_blank_summary(),modes=_modes([],[]),candidates=[],rediscover=[],
                warnings=[reason or "発掘集計の安全上限を超えました。他タブは変更せず、この機能だけを停止します。"],
                definitions=list(DEFINITIONS))


def build(root,timeline=None):
    """Build report for one chosen local profile. No writes, network, user/account identifiers."""
    try:
        root=Path(root).resolve()
        if timeline is not None and (not isinstance(timeline,Timeline) or timeline.root!=root):
            return unavailable("別の入力先から読み込んだタイムラインを混ぜないため、発掘機能だけを停止します。")
        tl=timeline if timeline is not None else load_timeline(root); p=_profile(root)
        cv=tl.coverage; warnings=tl.warnings+p.warnings
        force="extended" if cv["extended"]["selected"] else "standard" if cv["standard"]["selected"] else None
        s=_prepare(tl.plays,tl.exposures,tl.anchor,force_primary=force,profile=p)
        long_ok=any(v.source=="extended" and v.id and v.time is not None and v.ms is not None for v in tl.plays)
        reliable=long_ok and not cv["extended"]["invalidFiles"]
        if not long_ok:warnings.append("長期の有効な曲ID履歴がありません。名前/技術ログだけで未聴とは判定せず、暫定候補を表示します。")
        elif not reliable:warnings.append("長期分割に未集計部分があり、名前付き候補も判定制限に分けます。")
        if any(cv[src]["invalidRows"] or cv[src]["invalidFiles"] for src in ("extended","standard","raw")):
            warnings.append("破損・日時/再生時間/名称情報不足などの行があります。確認できた曲IDは保守的に除外、好みの点数は有効な記録だけで算出します。")
        # A displayed alternative ID is observation, not proof of playback.
        seen=s["seen"]; aliases=s["aliases"]; pool=s["pool"]
        unseen=pool-seen-aliases
        rows=[_candidate(s,u,reliable=reliable) for u in sorted(unseen)]
        counts=Counter(r["category"] for r in rows)
        status=Counter(r["nameStatus"] for r in rows)
        memory=[]
        for u in sorted(s["positive"]):
            m=_memory(s,u)
            if m is not None:memory.append(m)
        total_memory=len(memory)
        order=_order(memory,"memory")[:1000]
        mby={r["id"]:r for r in memory}
        memory=[mby[u] for u in order]
        summary=_blank_summary()
        summary.update(available=True,candidateTotal=len(pool),unrecorded=len(unseen),
            known=status["known"],strictNamed=counts["new"],variants=counts["variant"],
            unknownNames=status["unknown"],conflicts=status["conflict"],limited=counts["limited"],
            rediscover=len(memory),rediscoverTotal=total_memory,seenAny=len(pool&seen),
            playedPositive=len(pool&s["positive"]),displayAliasExcluded=len((pool&aliases)-seen),
            longHistoryAvailable=long_ok,savedUnrecorded=sum(r["evidence"]["saved"] for r in rows),
            playlistUnrecorded=sum(r["evidence"]["playlistCount"]>0 for r in rows),
            historySource=s["primary"],coverage=cv,anchorDate=_date(tl.anchor),anchorTime=_iso(tl.anchor))
        return dict(schema=1,summary=summary,modes=_modes(rows,memory),
                    candidates=rows,rediscover=memory,warnings=list(dict.fromkeys(warnings)),
                    definitions=list(DEFINITIONS))
    except TooLarge:
        return unavailable()


