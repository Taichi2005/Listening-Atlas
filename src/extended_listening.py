"""Local, per-profile listening evidence. Only safe, aggregated fields leave this module."""
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

JST = timezone(timedelta(hours=9))
UTC = timezone.utc
MAX_MS = 24 * 60 * 60 * 1000   # QA bound on *one* row, not on a song/day total
MAX_DOCUMENT = 96 * 1024 * 1024
EXT = re.compile(r"Streaming_History_Audio_([0-9]{4})(?:-([0-9]{4}))?(?:_([0-9]{1,8}))?\.json")
STD = re.compile(r"StreamingHistory_music_([0-9]{1,8})\.json")
STAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})")
REASONS = frozenset("trackdone fwdbtn backbtn endplay clickrow playbtn appload remote trackerror unexpected-exit unexpected-exit-while-paused logout popup uriopen autoplay clickplay clickside error restart changepage".split())
FLAGS = {"skipped": "skipped", "shuffle": "shuffle", "offline": "offline", "incognito": "incognito_mode"}
OTHER_AUDIO = ("episode_name", "episode_show_name", "spotify_episode_uri", "audiobook_title",
               "audiobook_uri", "audiobook_chapter_uri", "audiobook_chapter_title",
               "spotify_video_uri", "video_uri", "video_title")

def text(v):
    return v.strip() if isinstance(v, str) else ""

def pair(artist, title):
    return text(artist), text(title)

def named(k):
    return all(k) and not any(x.casefold() in {"unknown track", "unknown artist"} for x in k)

def track_id(v):
    m = re.fullmatch(r"spotify:track:([A-Za-z0-9]{22})", text(v))
    return m[1] if m else ""

def bounded_piece(p):
    """Compare actual bytes, not a minute/name or a reconstructed subset of fields."""
    with p.open("rb") as f:
        data = f.read(MAX_DOCUMENT + 1)
    if len(data) > MAX_DOCUMENT:
        raise ValueError("size")
    return data

def division_key(match, pattern):
    """Filename validates/identifies parts only. Content timestamps define the span."""
    if pattern == EXT:
        first = int(match[1])
        last = int(match[2]) if match[2] else first
        part = int(match[3] or "0")
        return (first, last, part) if 1 <= first <= last else None
    return (int(match[1]),)

def pieces(folder, pattern, source, warnings):
    fingerprints = set()
    groups = defaultdict(list)
    for p in sorted(folder.glob("*.json"), key=lambda x: x.name):
        match = pattern.fullmatch(p.name)
        if not match:
            continue
        source["selected"] += 1
        identity = division_key(match, pattern)
        if identity is None:
            source["invalidFiles"] += 1
            warnings.append("履歴分割の年の指定が無効なため未集計。")
            continue
        groups[identity].append(p)
    for identity in sorted(groups):
        paths = groups[identity]
        if len(paths) != 1:
            # _0, _00, and identical-range names can refer to the same slot.
            # Do not choose one or quietly double-count distinct payloads.
            source["aliasFiles"] += len(paths)
            source["invalidFiles"] += len(paths)
            warnings.append("同じ分割番号を示す履歴ファイルが複数あるため、その分割は全て未集計。")
            continue
        p = paths[0]
        try:
            if p.stat().st_size > MAX_DOCUMENT:
                raise ValueError("size")
            data = bounded_piece(p)
            digest = hashlib.sha256(data).digest()
            if digest in fingerprints:
                source["duplicateFiles"] += 1
                continue
            rows = json.loads(data.decode("utf-8-sig"))
            del data
            if not isinstance(rows, list):
                raise ValueError("shape")
        except (OSError, ValueError, UnicodeError, RecursionError):
            warnings.append(p.name + "：破損・対象外の形式・上限超過のため未集計。")
            source["invalidFiles"] += 1
            continue
        fingerprints.add(digest)
        source["files"] += 1
        source["raw"] += len(rows)
        yield p.name, rows
        del rows

def parse_dt(row, extended):
    s = row.get("ts" if extended else "endTime")
    if not isinstance(s, str):
        return None
    try:
        if extended:
            if not STAMP.fullmatch(s):
                return None
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        else:
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}", s):
                return None
            dt = datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=UTC)
        dt = dt.astimezone(JST)
        return dt if 1970 <= dt.year <= 2100 else None
    except (TypeError, ValueError, OverflowError):
        return None

def media(row):
    """Extended Audio also contains non-music. Never infer a track from an episode title."""
    uri = text(row.get("spotify_track_uri"))
    if any(text(row.get(f)) for f in OTHER_AUDIO) or uri.startswith(("spotify:episode:", "spotify:audiobook:", "spotify:show:")):
        return "nonMusic", "", ()
    ident = track_id(uri)
    k = pair(row.get("master_metadata_album_artist_name"), row.get("master_metadata_track_name"))
    # Metadata positively identifies music if both music-specific fields exist and
    # the URI is either absent or belongs to an expected track/local namespace.
    if ident or (named(k) and (not uri or uri.startswith(("spotify:local:", "spotify:track:")))):
        return "music", ident, k
    return "unclassified", "", ()

def blank_beh():
    return {"n": 0, **{k: [0, 0] for k in FLAGS}, "start": Counter(), "end": Counter()}

def observe(b, row):
    b["n"] += 1
    for label, field in FLAGS.items():
        v = row.get(field)
        if type(v) is bool:
            b[label][0] += int(v)
            b[label][1] += 1
    for label in ("start", "end"):
        v = text(row.get("reason_" + label)).lower()
        if v and v != "unknown":
            b[label][v if v in REASONS else "other"] += 1

def source_info():
    return dict(selected=0, files=0, invalidFiles=0, aliasFiles=0, duplicateFiles=0, raw=0,
                rows=0, positive=0, ms=0, first=None, last=None)

def span(info, dt):
    if info["first"] is None or dt < info["first"]:
        info["first"] = dt
    if info["last"] is None or dt > info["last"]:
        info["last"] = dt

def tally(info, dt, ms):
    info["rows"] += 1
    info["positive"] += int(ms > 0)
    info["ms"] += ms
    span(info, dt)

def encode_span(info):
    for field in ("first", "last"):
        if info[field]:
            info[field] = info[field].isoformat(timespec="auto")

class Catalog:
    """Account evidence from this import only; playlist and library names are never emitted."""
    def __init__(self):
        self.saved_ids, self.saved_names, self.saved_without_id = set(), set(), set()
        self.list_ids, self.list_names, self.list_without_id = (defaultdict(set) for _ in range(3))
        self.ids_for_name, self.names_for_id = defaultdict(set), defaultdict(set)

    def add(self, k, uri, playlist=None):
        ident = track_id(uri)
        if not ident and not named(k):
            return
        if ident and named(k):
            self.ids_for_name[k].add(ident)
            self.names_for_id[ident].add(k)
        if playlist is None:
            if ident:
                self.saved_ids.add(ident)
            if named(k):
                self.saved_names.add(k)
                if not ident:
                    self.saved_without_id.add(k)
        else:
            if ident:
                self.list_ids[ident].add(playlist)
            if named(k):
                self.list_names[k].add(playlist)
                if not ident:
                    self.list_without_id[k].add(playlist)

def collect(root, catalog, warnings):
    root = Path(root)
    account = root / "Spotify Account Data"
    ei, si = source_info(), source_info()
    outside = dict(rows=0, positive=0, ms=0, first=None, last=None)
    days = defaultdict(lambda: [0] * 7)
    hours = defaultdict(lambda: [0] * 24)
    by = defaultdict(lambda: defaultdict(lambda: [0, 0, 0]))
    behavior = defaultdict(blank_beh)
    latest = {}    # ID -> (latest fully named end timestamp, name pair)
    partial = {}   # retain an observed song title even when no artist was exported
    direct = set()
    used_ext, used_std = [], []
    eq, sq = Counter(), Counter()
    for ext, folder, pattern, info, quality, used in (
        (True, root/"Spotify Extended Streaming History", EXT, ei, eq, used_ext),
        (False, account, STD, si, sq, used_std),
    ):
        # Presence of any selected long source fixes priority even if empty/corrupt:
        # don't silently substitute/merge a different period or another profile.
        windows = []
        for filename, rows in pieces(folder, pattern, info, warnings):
            window = {"first": None, "last": None}
            used.append([filename, len(rows)])
            for row in rows:
                if not isinstance(row, dict):
                    quality["invalid"] += 1
                    continue
                if ext:
                    typ, ident, k = media(row)
                    if typ != "music":
                        quality[typ] += 1
                        continue
                else:
                    ident, k = "", pair(row.get("artistName"), row.get("trackName"))
                ms = row.get("ms_played" if ext else "msPlayed")
                dt = parse_dt(row, ext)
                if dt is None or type(ms) is not int or not 0 <= ms <= MAX_MS:
                    quality["invalid"] += 1
                    if type(ms) is int and ms > MAX_MS:
                        quality["overlong"] += 1
                    continue
                tally(info, dt, ms)
                span(window, dt)
                if not ext and ei["selected"]:
                    # Standard UTC timestamps carry only minutes. A shared
                    # boundary minute may be the very same play: don't claim it.
                    if ei["first"] and (dt < ei["first"].replace(second=0, microsecond=0)
                                        or dt > ei["last"].replace(second=0, microsecond=0)):
                        tally(outside, dt, ms)
                    continue
                day = dt.date().isoformat()
                d = days[day]
                d[0] += 1
                if ext:
                    observe(behavior[day], row)
                    if ident:
                        direct.add(ident)
                        if named(k) and (ident not in latest or (dt, k) > latest[ident]):
                            latest[ident] = dt, k
                        elif not named(k):
                            quality["missingNames"] += 1
                            a, t = (s if s.casefold() not in {"unknown artist", "unknown track"} else "" for s in k)
                            if (a or t) and (ident not in partial or (dt, (a, t)) > partial[ident]):
                                partial[ident] = dt, (a, t)
                    else:
                        quality["nameOnly"] += 1
                if not ms:
                    d[6] += 1
                    quality["zero"] += 1
                    continue
                hours[day][dt.hour] += ms
                d[1] += 1
                d[2] += ms
                d[3] += int(ms >= 30000)
                if not ident and not named(k):
                    quality["unknown"] += 1
                    d[4] += 1
                    d[5] += ms
                    continue
                b = by[ident or k][day]
                b[0] += 1
                b[1] += int(ms >= 30000)
                b[2] += ms
            if window["first"] is not None:
                windows.append((window["first"], window["last"]))
            del rows
        # Intersecting time ranges do not prove identical plays. Flag, don't guess.
        seen_end = None
        overlaps = 0
        for first, last in sorted(windows):
            overlaps += int(seen_end is not None and first <= seen_end)
            seen_end = max(last, seen_end) if seen_end is not None else last
        info["overlappingFiles"] = overlaps
    main = "extended" if ei["selected"] else "standard" if si["selected"] else "none"
    ext = main == "extended"
    primary = ei if ext else si
    q = eq if ext else sq
    for f in ("zero", "nonMusic", "unclassified", "invalid", "overlong", "unknown", "nameOnly"):
        q[f] += 0
    q.update(raw=primary["raw"], duplicateFiles=primary["duplicateFiles"])
    if main == "none":
        warnings.append("音楽履歴が未提供です。聴取実績は計算できません。")
    elif not primary["rows"]:
        warnings.append("選択した主履歴に集計できる音楽行がありません。")
    dates = sorted(days)
    di = {d: i for i, d in enumerate(dates)}
    if ext:
        ids = set(by) | direct | catalog.saved_ids | set(catalog.list_ids)
        ids |= catalog.saved_without_id | set(catalog.list_without_id)
    else:
        ids = set(by) | catalog.saved_names | set(catalog.list_names)
    def name_for_id(ident):
        if ident in latest:
            return latest[ident][1]
        names = catalog.names_for_id.get(ident, set())
        if len(names) == 1:
            return next(iter(names))
        a, t = partial[ident][1] if ident in partial else ("", "")
        return a or "名義未収録", t or "曲名未収録"
    tracks = []
    for u in ids:
        if isinstance(u, str):
            k = name_for_id(u)
            saved, lists = u in catalog.saved_ids, len(catalog.list_ids.get(u, ()))
            count, ident, evidence = 1, u, "extended" if u in direct else "library"
        else:
            k = u
            if ext:
                saved, lists = k in catalog.saved_without_id, len(catalog.list_without_id.get(k, ()))
                count, ident, evidence = 0, "", "search"
            else:
                saved, lists = k in catalog.saved_names, len(catalog.list_names.get(k, ()))
                opts = catalog.ids_for_name.get(k, set())
                count = len(opts)
                ident = next(iter(opts)) if count == 1 else ""
                if ident and catalog.names_for_id[ident] != {k}:
                    ident = ""
                evidence = "library" if ident else "search"
        tracks.append([*k, saved, lists, count,
                       [[di[d], *v] for d, v in sorted(by.get(u, {}).items())], ident, evidence])
    tracks.sort(key=lambda r: (r[0].casefold(), r[1].casefold(), r[0], r[1], r[6]))
    for info in (ei, si, outside):
        encode_span(info)
    si["outside"] = outside
    si["invalidRows"] = sq.get("invalid", 0)
    return dict(source=dict(primary=main, timezone="Asia/Tokyo", extended=ei, standard=si),
                dates=dates, days=[[*days[d], hours[d]] for d in dates], tracks=tracks,
                quality=dict(q), files=used_ext if ext else used_std,
                behavior=dict(denominator="music_rows_including_zero", days=[behavior[d] for d in dates] if ext else []),
                saved=len(catalog.saved_ids) + len(catalog.saved_without_id) if ext else len(catalog.saved_names)), \
           {ident: name_for_id(ident) for ident in direct}

