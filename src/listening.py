"""Listening evidence. No network or account credentials. Input files are read-only."""
import json, math, re, hashlib
from pathlib import Path
from collections import Counter, defaultdict
from extended_listening import Catalog, collect

def read(p, kind, warn):
    try:
        obj=json.loads(p.read_text(encoding="utf-8-sig"))
        if isinstance(obj, kind): return obj
        raise ValueError("shape")
    except (ValueError, OSError, UnicodeError, RecursionError):
        warn.append(p.name+"：未収録・読み取り不能・形式違いのため未集計")
        return {} if kind is dict else []

def array(v): return v if isinstance(v,list) else []
def text(v): return v.strip() if isinstance(v,str) else ""
def key(a,t): return (text(a),text(t))
def track_id(v):
    m=re.fullmatch(r"spotify:track:([A-Za-z0-9]{22})",text(v))
    return m.group(1) if m else ""
def number(v): return type(v) is int and 0<=v<=2**53-1
def music_key(k):
    return all(k) and all(x.casefold() not in {"unknown track","unknown artist"} for x in k)

def build(root):
    folder = Path(root) / "Spotify Account Data"
    warn = []
    catalog = Catalog()
    libfile = folder / "YourLibrary.json"
    lib = read(libfile, dict, warn) if libfile.is_file() else {}
    for item in array(lib.get("tracks")):
        if isinstance(item, dict):
            catalog.add(key(item.get("artist"), item.get("track")), item.get("uri"))
    for path in sorted(folder.glob("Playlist*.json")):
        if not re.fullmatch(r"Playlist[0-9]{1,8}\.json", path.name):
            continue
        for i, pl in enumerate(array(read(path, dict, warn).get("playlists"))):
            if not isinstance(pl, dict):
                continue
            for item in array(pl.get("items")):
                tr = item.get("track") if isinstance(item, dict) else None
                if isinstance(tr, dict):
                    catalog.add(key(tr.get("artistName"), tr.get("trackName")), tr.get("trackUri"), (path.name, i))
    history, history_names = collect(root, catalog, warn)
    labels=defaultdict(set); label_counts=Counter()
    reason_counts=Counter(); daylist_count=0; daylist_files=[]
    dlroot=Path(root)/"Spotify Technical Log Information"
    for dl in sorted(dlroot.glob("DaylistGenerated*.json")):
        if not re.fullmatch(r"DaylistGenerated(?:_\d+)?\.json",dl.name): continue
        before=len(warn); events=read(dl,list,warn)
        if len(warn)==before: daylist_files.append(dl.name)
        for ev in events:
            if not isinstance(ev,dict): continue
            daylist_count+=1
            reason_counts.update(set(n for n in map(text,array(ev.get("message_recsplanation_terms"))) if n))
            for field in ("title","description","recsplanation"):
                ids=ev.get("message_"+field+"_concepts"); terms=ev.get("message_"+field+"_terms")
                if not isinstance(ids,list) or not isinstance(terms,list) or len(ids)!=len(terms): continue
                for u,n in zip(ids,terms):
                    if isinstance(u,str) and u.startswith("spotify:concept:") and text(n) and not text(n).startswith("spotify:"):
                        labels[u].add(text(n));label_counts[u]+=1
    wr=[]
    for p in sorted(folder.glob("Wrapped*.json")):
        m=re.fullmatch(r'Wrapped(\d{4})\.json',p.name)
        if not m: continue
        w=read(p,dict,warn); g=w.get("topGenres");g=g if isinstance(g,dict) else {}
        raw_rank=array(g.get("topGenres"))
        rank_fingerprint=None
        if len(raw_rank)==5 and all(isinstance(v,str) and v.startswith("spotify:concept:") and len(v)>len("spotify:concept:") for v in raw_rank) and len(set(raw_rank))==5:
            rank_fingerprint=hashlib.sha256(json.dumps(raw_rank,ensure_ascii=False,separators=(",",":")).encode("utf-8")).hexdigest()
        genres=[]
        for v in raw_rank:
            v=text(v)
            if v.startswith("spotify:concept:"):
                hits=labels.get(v,set())
                genres.append([next(iter(hits)) if len(hits)==1 else "", "daylist" if len(hits)==1 else "conflict" if hits else "id_only",label_counts[v]])
            elif v and not v.startswith("spotify:"): genres.append([v,"official",0])
            else: genres.append(["","id_only" if v.startswith("spotify:") else "missing",0])
        part=w.get("party"); part=part if isinstance(part,dict) else {}
        tempo=part.get("weightedMsAvgTempo"); tempo=tempo if type(tempo) in (int,float) and math.isfinite(tempo) and tempo>0 else None
        c=g.get("totalNumGenres");total=c if number(c) else None
        top=w.get("topTracks"); top=top if isinstance(top,dict) else {}; hits=[]
        for index,x in enumerate(array(top.get("topTracks"))):
            if not isinstance(x,dict):continue
            u=text(x.get("trackUri")); ident=track_id(u); ns=catalog.names_for_id.get(ident,set())
            a,t=next(iter(ns)) if len(ns)==1 else ("","曲名未照合")
            if ident in history_names: a,t=history_names[ident]
            hits.append([index+1,a,t,x.get("count") if number(x.get("count")) else None,x.get("msPlayed") if number(x.get("msPlayed")) else None,track_id(u)])
        wr.append(dict(year=m.group(1),genres=genres,total=total,tracks=hits,tempo=tempo,rankFingerprint=rank_fingerprint))
    history.update(wrapped=wr, daylistEvidence=dict(events=daylist_count, files=daylist_files, reasons=sorted(reason_counts.items(), key=lambda v:(-v[1], v[0].casefold(), v[0]))[:12]), warnings=warn, savedRows=len(array(lib.get("tracks"))), libOK=isinstance(lib.get("tracks"), list))
    return history
