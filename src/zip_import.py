"""Private, offline ZIP intake for Listening Atlas. No extractall, no original paths in errors.

Budgets cover multi-year exports split into thousands of pieces, while bounding the
central directory, temporary disk, decompression and one JSON document's memory.
Only files actually analyzed are decompressed (and CRC checked); the remainder
of a technical inventory is counted from names alone. No pseudo-files are made.
The caller owns a NEW empty local root and must discard it after analysis.
"""
from __future__ import annotations

from contextlib import ExitStack
import ctypes
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import re
import stat
import tempfile
import unicodedata
import zipfile

from technical import INVENTORY_GROUPS, SOURCES

ACCOUNT = "Spotify Account Data"
TECH = "Spotify Technical Log Information"
EXTENDED = "Spotify Extended Streaming History"
FOLDERS = {"account": ACCOUNT, "technical": TECH, "extended": EXTENDED}
MIB = 1024 * 1024
MAX_ZIP = 8 * 1024 * MIB      # physical input per ZIP; ZIP64 supported
MAX_ENTRIES = 8192            # total members (including ignored files)
MAX_CENTRAL = 4 * MIB         # before Python allocates ZipInfo objects
MAX_FILE = 96 * MIB           # one document is parsed at a time
MAX_TOTAL = 192 * MIB         # old account + technical combined limit, unchanged
MAX_EXTENDED_TOTAL = 256 * MIB # multi-year audio only, separate from old budget
MAX_STRUCTURAL_TOTAL = 10_000_000 # old account + technical combined, unchanged
MAX_EXTENDED_STRUCTURAL_TOTAL = 15_000_000 # maximum audio structure across its parts
MAX_STRUCTURAL = 3_000_000    # conservative count before allocating Python containers
MAX_RATIO = 500               # only selected JSON, and only above 1 MiB
CHUNK = 256 * 1024
TECH_READ = frozenset(SOURCES) | {
    "DaylistGenerated", "DJTrackServed", "ReleaseRadarServedRecs", "CoreAutoplayLoadingResults"
}
KNOWN = {n.casefold(): n for _, _, ns in INVENTORY_GROUPS for n in ns}
KNOWN.update({n.casefold(): n for n in TECH_READ})
FORBIDDEN = set('/\\:<>"|?*')
RESERVED = re.compile(r"(?:CON|PRN|AUX|NUL|CLOCK\$|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9])\Z", re.I)
LABELS = {v.casefold(): k for k, v in FOLDERS.items()}


class ImportZipError(ValueError):
    """Display-safe error. Never includes input paths, names or JSON values."""


def fail(message):
    raise ImportZipError(message) from None


def _clean(parts):
    for p in parts:
        n = unicodedata.normalize("NFKC", p)
        if (not n or len(n) > 255 or n in (".", "..") or n.endswith((" ", "."))
                or any(c in FORBIDDEN or unicodedata.category(c) in {"Cc", "Cf", "Cs"} for c in n)
                or RESERVED.fullmatch(n.split(".", 1)[0].rstrip(" "))):
            fail("ZIP内に安全に扱えない名前があります。公式のZIPを選んでください。")


def _parts(info):
    raw = info.orig_filename   # ZipInfo.filename can already be NUL-truncated / rewritten.
    directory = raw.endswith("/")
    parts = tuple((raw[:-1] if directory else raw).split("/"))
    if len(raw) > 2048 or len(parts) > 32:
        fail("ZIP内のフォルダー名が長すぎます。")
    _clean(parts)
    mode = stat.S_IFMT(info.external_attr >> 16)
    # Spotify's current DOS-origin export writes a tiny 11-byte DEFLATE
    # placeholder for its named top directory, rather than a payload-free entry.
    # Ignore this exact metadata convention, never open/extract the placeholder.
    spotify_stub = (
        directory and parts[-1].casefold() in LABELS and info.create_system == 0
        and info.external_attr in (0, 0x10) and info.file_size == 11
        and info.compress_size == 13 and info.compress_type == zipfile.ZIP_DEFLATED
        and not (info.flag_bits & ~0x808)
    )
    if (mode not in (0, stat.S_IFREG, stat.S_IFDIR) or info.external_attr & 0x400
            or (mode == stat.S_IFDIR or info.external_attr & 0x10) and not directory
            or mode == stat.S_IFREG and directory or directory and info.file_size != 0 and not spotify_stub):
        fail("特殊なファイルを含むZIPは読み込めません。")
    if info.flag_bits & (1 | 0x40 | 0x2000):
        fail("暗号化されたZIPは読み込めません。")
    return parts, directory


def _register(tree, explicit, parts, directory):
    key = []
    for i, p in enumerate(parts):
        key.append(unicodedata.normalize("NFKC", p).casefold())
        path = tuple(key)
        item = (p, directory or i < len(parts) - 1)
        if path in tree and tree[path] != item:
            fail("ZIP内でファイル名またはフォルダー名が衝突しています。")
        tree[path] = item
    if path in explicit:
        fail("ZIP内に同じ名前の項目が複数あります。")
    explicit.add(path)


def _account(name):
    if not name.isascii():
        return None
    s = name.casefold()
    if s == "yourlibrary.json":
        return "YourLibrary.json"
    for family, pattern in (
        ("StreamingHistory_music_", r"streaminghistory_music_([0-9]{1,8})\.json"),
        ("Playlist", r"playlist([0-9]{1,8})\.json"),
        ("Wrapped", r"wrapped([0-9]{4})\.json"),
    ):
        m = re.fullmatch(pattern, s)
        if m:
            return family + (m[1] if family == "Wrapped" else str(int(m[1]))) + ".json"
    return None


def _extended(name):
    # Canonical names are fixed: no raw ZIP basename can leak through.
    # Keep unsuffixed official names; normalize numbered aliases for collision checks.
    m = re.fullmatch(r"streaming_history_(audio|video)_([0-9]{4})(?:-([0-9]{4}))?(?:_([0-9]{1,8}))?\.json",
                     name, re.I | re.ASCII)
    if not m:
        return None, None
    start, end = m[2], m[3] or m[2]
    if int(start) < 1 or int(start) > int(end):
        fail("長期履歴のファイル名の年範囲が不正です。")
    # A same-year range names the same partition as a single year.
    period = start if start == end else start + "-" + end
    suffix = "_" + str(int(m[4])) if m[4] else ""
    family = m[1].lower()
    return family, "Streaming_History_" + family.title() + "_" + period + suffix + ".json"


def _extended_key(name):
    # Both unsuffixed and _0 name the first partition of the exact same period.
    # This runs on the canonical name only, with leading-zero aliases already removed.
    return re.sub(r"_0\.json$", ".json", name)


def _tech(name):
    if not name.isascii():
        return None, None
    m = re.fullmatch(r"(.+?)(?:_([0-9]{1,8}))?\.json", name, re.I | re.ASCII)
    if not m or m[1].casefold() not in KNOWN:
        return None, None
    family = KNOWN[m[1].casefold()]
    suffix = "_" + str(int(m[2])) if m[2] else ""
    return family, family + suffix + ".json"


def _local(path):
    # Do not even stat UNC / mapped-network paths. No URL handling.
    p = Path(os.path.abspath(path))
    if os.name == "nt" and (p.drive.startswith("\\\\") or not p.drive
            or ctypes.windll.kernel32.GetDriveTypeW(str(p.anchor)) == 4):
        fail("このPC内のフォルダーとZIPを選んでください。")
    for parent in reversed(p.parents):
        if _linked(parent.lstat()):
            fail("リンクやオンライン専用のフォルダーは使えません。PC内の通常のフォルダーを選んでください。")
    return p


def _linked(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & 0x400)


def _open_zip(stack, path, entries):
    p = _local(path)
    st = p.lstat()
    if not stat.S_ISREG(st.st_mode) or _linked(st) or p.suffix.casefold() != ".zip":
        fail("通常のZIPファイルを選んでください。")
    fp = stack.enter_context(p.open("rb"))
    st = os.fstat(fp.fileno())
    if st.st_size > MAX_ZIP:
        fail("ZIP自体の容量が安全上限（1個8 GiB）を超えています。")
    # CPython 3.13 stdlib; this bounded end-record read also understands ZIP64.
    # Checking after ZipFile() alone would allocate the entire central directory.
    end = zipfile._EndRecData(fp)
    if not end or end[zipfile._ECD_DISK_NUMBER] or end[zipfile._ECD_DISK_START]:
        fail("ZIPの形式が不正、または複数巻に分割されたZIPです。")
    n = end[zipfile._ECD_ENTRIES_TOTAL]
    if (end[zipfile._ECD_SIZE] > MAX_CENTRAL or n + entries > MAX_ENTRIES
            or end[zipfile._ECD_ENTRIES_THIS_DISK] != n):
        fail("ZIPの項目数または目録サイズが安全上限を超えています。")
    z = stack.enter_context(zipfile.ZipFile(fp))
    if len(z.infolist()) != n:
        fail("ZIPの目録が一致しません。")
    return z


@dataclass
class Member:
    parent: tuple
    name: str
    label: str | None
    account: str | None
    extended: str | None
    video: str | None
    family: str | None
    tech_name: str | None
    info: zipfile.ZipInfo


def _scan(z):
    tree, explicit, members = {}, set(), []
    anchors = {k: set() for k in FOLDERS}
    for info in z.infolist():
        parts, directory = _parts(info)
        _register(tree, explicit, parts, directory)
        if directory or "__macosx" in (p.casefold() for p in parts[:-1]) or parts[-1].startswith("._"):
            continue
        if not parts[-1].casefold().endswith(".json"):
            continue
        labels = {LABELS[p.casefold()] for p in parts[:-1] if p.casefold() in LABELS}
        if len(labels) > 1:
            fail("ZIP内のデータ種別が曖昧です。")
        label = next(iter(labels), None)
        parent, name = parts[:-1], parts[-1]
        a, (f, t) = _account(name), _tech(name)
        medium, ext_name = _extended(name)
        if (label is not None and (a and label != "account"
                                   or f in TECH_READ and label != "technical"
                                   or medium and label != "extended")):
            fail("ZIP内のフォルダー名とデータの種類が一致しません。")
        if a:
            anchors["account"].add(parent)
        if f in TECH_READ or f and label == "technical":
            anchors["technical"].add(parent)
        if medium == "audio":
            anchors["extended"].add(parent)
        members.append(Member(parent, name, label, a,
                              ext_name if medium == "audio" else None,
                              ext_name if medium == "video" else None, f, t, info))
    if any(len(v) > 1 for v in anchors.values()):
        fail("同じ種類のデータが複数のフォルダーにあります。1人分の公式ZIPを選んでください。")
    kinds = {k for k, paths in anchors.items() if paths}
    if not kinds:
        fail("Spotifyのアカウントデータ・技術ログ・長期Audio履歴を識別できません。対象の公式ZIPを選んでください。")
    return members, anchors, kinds


def _budget(info, total, extended=False):
    if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        fail("対応していない圧縮形式です。公式のZIPを選んでください。")
    limit = MAX_EXTENDED_TOTAL if extended else MAX_TOTAL
    if info.file_size > MAX_FILE or info.file_size + total > limit:
        fail("対象JSONの容量が安全上限（1ファイル96 MiB・長期256 MiB・その他合計192 MiB）を超えています。")
    if info.file_size > MIB and info.file_size > MAX_RATIO * max(1, info.compress_size):
        fail("対象JSONの圧縮率が安全上限を超えています。")


def _copy(z, info, dst, prior=0, extended=False):
    n = nodes = 0
    with z.open(info) as source, dst.open("xb") as out:
        while block := source.read(CHUNK):
            n += len(block)
            if n > min(MAX_FILE, info.file_size):
                fail("対象JSONのサイズが目録と一致しません。")
            # Count even punctuation inside strings; conservative but cheap and bounded.
            # The source must never allocate millions of tiny dicts before this check.
            nodes += sum(block.count(c) for c in (b"{", b"[", b",", b":"))
            limit = MAX_EXTENDED_STRUCTURAL_TOTAL if extended else MAX_STRUCTURAL_TOTAL
            if nodes > MAX_STRUCTURAL or prior + nodes > limit:
                fail("対象JSONの構造が複雑すぎるため、安全に表示できません。")
            out.write(block)
    if n != info.file_size:
        fail("対象JSONが途中で切れています。")
    return nodes


def _validate(path, kind):
    def finite(s):
        n = float(s)
        if not math.isfinite(n):
            raise ValueError
        return n

    def number(s):
        if len(s) > 100:
            raise ValueError
        return int(s)

    try:
        with path.open(encoding="utf-8-sig") as fp:
            v = json.load(fp, parse_float=finite, parse_int=number, parse_constant=finite)
    except (ValueError, RecursionError, MemoryError):
        fail("対象JSONの文字コード・構文・数値のいずれかを読み込めません。")
    n = path.name
    if kind == "extended":
        ok = isinstance(v, list) and (not v or any(isinstance(r, dict) and
            "ts" in r and "ms_played" in r and any(k in r for k in (
                "spotify_track_uri", "master_metadata_track_name", "master_metadata_album_artist_name",
                "spotify_episode_uri", "episode_name", "audiobook_title", "audiobook_uri"
            )) for r in v))
    elif kind == "technical":
        ok = isinstance(v, list) and (not v or any(isinstance(r, dict) and any(
            k == "timestamp_utc" or k.startswith(("message_", "context_")) for k in r) for r in v))
    elif n.startswith("StreamingHistory"):
        ok = isinstance(v, list) and (not v or any(isinstance(r, dict) and
            ("endTime" in r or "msPlayed" in r) for r in v))
    elif n.startswith("Playlist"):
        ok = isinstance(v, dict) and isinstance(v.get("playlists"), list)
    elif n == "YourLibrary.json":
        ok = isinstance(v, dict) and (not v or any(k in v for k in (
            "tracks", "albums", "artists", "bannedTracks", "shows", "episodes", "books", "audiobooks")))
    else:  # Wrapped variants can omit any music section.
        ok = isinstance(v, dict)
    if not ok:
        fail("対象JSONの構造がSpotifyの対応形式と一致しません。")


def _import(paths, root):
    if not 1 <= len(paths) <= 3:
        fail("1人分のZIPを1～3個選んでください。")
    root = _local(root)
    st = root.lstat()
    if not stat.S_ISDIR(st.st_mode) or _linked(st) or any(root.iterdir()):
        fail("取り込みには新しい空フォルダーが必要です。")
    counts = {k: 0 for k in FOLDERS}
    inventory, anon, aliases = [], {}, set()
    plans, seen_kinds, destinations = [], set(), set()
    n_entries, total, extended_total, uncertain, video_count = 0, 0, 0, False, 0
    with ExitStack() as stack:
        for path in paths:
            z = _open_zip(stack, path, n_entries)
            n_entries += len(z.infolist())
            members, anchors, kinds = _scan(z)
            if kinds & seen_kinds:
                fail("同じ種類のデータが複数のZIPにあります。別のアカウントや期間を結合できません。")
            seen_kinds.update(kinds)
            for m in members:
                dst = None
                if m.video:
                    key = ("extended-video", _extended_key(m.video))
                    if key in destinations:
                        fail("長期履歴のVideoファイルまたは分割番号が重複しています。")
                    destinations.add(key)
                    video_count += 1
                    continue
                if m.account:
                    dst = ("account", m.account)
                elif m.extended:
                    dst = ("extended", m.extended)
                elif m.family in TECH_READ:
                    dst = ("technical", m.tech_name)
                if dst:
                    # Unsuffixed and explicit _0 audio denote the same first part.
                    key = (dst[0], _extended_key(dst[1]) if dst[0] == "extended" else dst[1])
                    if key in destinations:
                        fail("同じ分析用ファイルまたは分割番号が重複しています。")
                    destinations.add(key)
                    if dst[0] == "extended":
                        _budget(m.info, extended_total, True)
                        extended_total += m.info.file_size
                    else:
                        _budget(m.info, total)
                        total += m.info.file_size
                    counts[dst[0]] += 1
                    plans.append((z, m.info, *dst))
                if m.parent not in anchors["technical"] or m.account or m.extended:
                    continue
                if m.tech_name:
                    if m.tech_name in aliases:
                        fail("同じ技術ログまたは分割番号が重複しています。")
                    aliases.add(m.tech_name)
                    inventory.append(m.tech_name)
                elif m.parent in anchors["account"] or m.parent in anchors["extended"]:
                    uncertain = True  # mixed flat archive: cannot attribute this file
                else:
                    stem = unicodedata.normalize("NFKC", m.name[:-5]).casefold()
                    stem = re.sub(r"_[0-9]+$", "", stem)
                    token = anon.setdefault(stem, len(anon) + 1)
                    inventory.append(f"OtherFamily{token:05d}_{len(inventory)}.json")
        warnings = []
        if len(seen_kinds) >= 2:
            warnings.append("複数種類のデータが同じアカウントのものかは自動確認できません。ご自身で選択元を確認してください。")
        names = {"account": "アカウントデータ", "technical": "技術ログ", "extended": "長期Audio履歴"}
        missing = [v for k, v in names.items() if k not in seen_kinds]
        if missing:
            warnings.append("・".join(missing) + "は未提供です。提供された種類のデータだけを分析します。")
        if video_count:
            warnings.append("長期履歴のVideo JSONは分析対象外です。内容は読み込んでいません。")
        if uncertain:
            warnings.append("混在するフォルダーで種別を特定できないJSONは、技術ログの構成件数に含めていません。")
        if "technical" in seen_kinds and not counts["technical"]:
            warnings.append("この技術ログには詳細分析対象がありません。ファイルの構成だけを表示します。")

        # No final directory is visible until every selected file passes validation.
        # Rollback only objects this call actually created; never clear a caller directory.
        published, dirs = [], []
        try:
            with tempfile.TemporaryDirectory(prefix=".atlas-stage-", dir=root) as tmp:
                stage = Path(tmp)
                for name in FOLDERS.values():
                    (stage / name).mkdir()
                structures = ext_structures = 0
                for z, info, kind, name in plans:
                    p = stage / FOLDERS[kind] / name
                    if kind == "extended":
                        ext_structures += _copy(z, info, p, ext_structures, True)
                    else:
                        structures += _copy(z, info, p, structures)
                    _validate(p, kind)
                for folder in FOLDERS.values():
                    d = root / folder
                    d.mkdir()
                    dirs.append(d)
                for _, _, kind, name in plans:
                    dest = root / FOLDERS[kind] / name
                    (stage / FOLDERS[kind] / name).rename(dest)
                    published.append(dest)
        except BaseException:
            for p in reversed(published):
                p.unlink(missing_ok=True)
            for d in reversed(dirs):
                d.rmdir()
            raise
    return {"account": "account" in seen_kinds, "technical": "technical" in seen_kinds,
            "extended": "extended" in seen_kinds, "extended_video_files": video_count,
            "warnings": warnings, "counts": counts, "technical_inventory": inventory}


def import_zips(paths: list[Path], root: Path) -> dict:
    """Read 1–3 selected local archives. Nothing is written to input ZIPs.

    counts = copied analysis JSON files per kind, NOT event counts.
    technical_inventory = synthetic-safe basenames for the file-only inventory;
    unknown private filenames become opaque family tokens. Video files are not read;
    extended_video_files is their filename count, never a row count. Never persist raw ZIPs.
    """
    try:
        return _import(paths, root)
    except ImportZipError:
        raise
    except Exception:
        raise ImportZipError("ZIPを読み込めません。破損・CRCエラー、空き容量、またはアクセス権を確認してください。") from None

