"""Listening evidence. No network or account credentials. Input files are read-only."""
import json, math, re, hashlib
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime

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
    folder=Path(root)/"Spotify Account Data"; warn=[]
    lib=read(folder/"YourLibrary.json",dict,warn)
    saved=set(); uri_by_key=defaultdict(set); names_by_uri=defaultdict(set)
    for item in array(lib.get("tracks")):
        if isinstance(item,dict):
            k=key(item.get("artist"),item.get("track"))
            if music_key(k):
                saved.add(k)
                u=text(item.get("uri"))
                if track_id(u):
                    uri_by_key[k].add(u); names_by_uri[u].add(k)
    playlists=defaultdict(set)
    for path in sorted(folder.glob("Playlist*.json")):
        if not re.fullmatch(r"Playlist\d+\.json",path.name): continue
        for i,pl in enumerate(array(read(path,dict,warn).get("playlists"))):
            if not isinstance(pl,dict): continue
            for item in array(pl.get("items")):
                tr=item.get("track") if isinstance(item,dict) else None
                if not isinstance(tr,dict): continue
                k=key(tr.get("artistName"),tr.get("trackName"))
                if not music_key(k): continue
                playlists[k].add((path.name,i))
                u=text(tr.get("trackUri"))
                if track_id(u):
                    uri_by_key[k].add(u); names_by_uri[u].add(k)
    files=[p for p in sorted(folder.glob("StreamingHistory_music_*.json")) if re.fullmatch(r'StreamingHistory_music_\d+\.json',p.name)]
    if not files: warn.append("音楽履歴ファイルがありません。聴取指標は計算できません。")
    # Per-track/day compact counts: positive rows, >=30 s rows, milliseconds.
    by=defaultdict(lambda:defaultdict(lambda:[0,0,0]))
    days=defaultdict(lambda:[0,0,0,0,0,0,0]) # rows,pos,ms,>=30s,unknown-count,unknown-ms,zero
    timebins=defaultdict(lambda:[0]*24); quality=Counter(); used=[]
    for p in files:
        before=len(warn); obj=read(p,list,warn)
        if len(warn)==before: used.append([p.name,len(obj)])
        for row in obj:
            quality["raw"]+=1
            if not isinstance(row,dict): quality["invalid"]+=1;continue
            ms=row.get("msPlayed")
            try: dt=datetime.strptime(row["endTime"],"%Y-%m-%d %H:%M")
            except (ValueError,KeyError,TypeError): quality["invalid"]+=1;continue
            if not number(ms): quality["invalid"]+=1;continue
            day=dt.date().isoformat(); d=days[day];d[0]+=1
            if not ms: d[6]+=1;quality["zero"]+=1;continue
            timebins[day][dt.hour]+=ms
            d[1]+=1;d[2]+=ms;d[3]+=int(ms>=30000)
            k=key(row.get("artistName"),row.get("trackName"))
            if not music_key(k):
                quality["unknown"]+=1;d[4]+=1;d[5]+=ms;continue
            b=by[k][day];b[0]+=1;b[1]+=int(ms>=30000);b[2]+=ms
    keys=sorted(set(by)|saved|set(playlists),key=lambda k:(k[0].casefold(),k[1].casefold(),k))
    dates=sorted(days);di={v:i for i,v in enumerate(dates)}
    # History rows have names but no URI; use an exact two-field key and reject conflicting IDs or names.
    def confirmed(k):
        options=uri_by_key[k]
        if len(options)!=1:return ""
        u=next(iter(options))
        return track_id(u) if names_by_uri[u]=={k} else ""
    tracks=[[k[0],k[1],k in saved,len(playlists[k]),len(uri_by_key[k]),[[di[dt],*v] for dt,v in sorted(by[k].items())],confirmed(k)] for k in keys]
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
            u=text(x.get("trackUri")); ns=names_by_uri.get(u,set())
            a,t=next(iter(ns)) if len(ns)==1 else ("","曲名未照合")
            hits.append([index+1,a,t,x.get("count") if number(x.get("count")) else None,x.get("msPlayed") if number(x.get("msPlayed")) else None,track_id(u)])
        wr.append(dict(year=m.group(1),genres=genres,total=total,tracks=hits,tempo=tempo,rankFingerprint=rank_fingerprint))
    return dict(dates=dates,days=[[*days[d],timebins[d]] for d in dates],tracks=tracks,wrapped=wr,daylistEvidence=dict(events=daylist_count,files=daylist_files,reasons=sorted(reason_counts.items(),key=lambda v:(-v[1],v[0].casefold(),v[0]))[:12]),quality=dict(quality),files=used,warnings=warn,saved=len(saved),savedRows=len(array(lib.get("tracks"))),libOK=isinstance(lib.get("tracks"),list) and not any("YourLibrary" in s for s in warn))

