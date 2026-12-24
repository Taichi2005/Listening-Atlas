"""Build a portable private dashboard only beside this program. No server, API, or network."""
import importlib,json,os,sys,tempfile,re,base64
from datetime import datetime
from pathlib import Path
from listening import build as listening
HERE=Path(__file__).resolve().parent

def feature(name,root,inventory=None):
    result=importlib.import_module(name).build(root, inventory=inventory) if name=="technical" else importlib.import_module(name).build(root)
    if not isinstance(result,dict) or not all(isinstance(result.get(k),list) for k in ("cards","sections","warnings")):
        raise ValueError(name+": incorrect component format")
    return result

def normalize_references(reference, wrapped):
    """Private, explicitly passed image transcriptions; never read a personal sidecar during a ZIP import.
    An aligned supplement is limited to one confirmed year and exact ordered concept-ID fingerprint,
    with every already-resolved rank independently checked against supplied display labels.
    """
    legacy=isinstance(reference,dict) and "rankings" not in reference
    items=[reference] if legacy else reference.get("rankings") if isinstance(reference,dict) else None
    if not isinstance(items,list) or not 1<=len(items)<=20: raise ValueError("Invalid user-provided ranking")
    years=set(); out=[]
    for item in items:
        if not isinstance(item,dict) or not isinstance(item.get("genres"),list): raise ValueError("Invalid user-provided ranking")
        names=item["genres"]; year=item.get("year");confirmed=item.get("yearConfirmed") is True
        if len(names)!=5 or not all(isinstance(n,str) and 0<len(n.strip())<=100 for n in names) or not (year is None or type(year) is int and 2010<=year<=2100):raise ValueError("Invalid user-provided ranking")
        names=[n.strip() for n in names]
        if year in years:raise ValueError("Duplicate supplied ranking year")
        years.add(year);r={"year":year,"yearConfirmed":confirmed,"genres":names}
        if "rankFingerprint" in item or "anchors" in item:
            fingerprint=item.get("rankFingerprint"); anchors=item.get("anchors")
            if not isinstance(fingerprint,str) or not re.fullmatch(r"[0-9a-f]{64}",fingerprint) or not isinstance(anchors,list) or not 2<=len(anchors)<=5:
                raise ValueError("Invalid ranking evidence")
            checked={}
            for a in anchors:
                if not isinstance(a,dict):raise ValueError("Invalid ranking anchor")
                rank=a.get("rank");log_name=a.get("logName");screen_name=a.get("screenName")
                if type(rank) is not int or not 1<=rank<=5 or rank in checked or not isinstance(log_name,str) or not log_name.strip() or screen_name!=names[rank-1]:
                    raise ValueError("Invalid ranking anchor")
                checked[rank]=log_name.strip()
            source=[w for w in wrapped if w.get("year")==str(year)]
            r["alignment"]="unverified"
            if confirmed and len(source)==1:
                w=source[0];rows=w.get("genres",[])
                if w.get("rankFingerprint")!=fingerprint:
                    r["alignment"]="different_ids"
                elif len(rows)!=5:
                    r["alignment"]="different_length"
                else:
                    known={i+1:g[0] for i,g in enumerate(rows) if g[0] and g[1] in ("official","daylist")}
                    eligible=all((g[0] and g[1] in ("official","daylist")) or (not g[0] and g[1]=="id_only") for g in rows)
                    if eligible and len(known)>=2 and known==checked:
                        r["alignment"]="aligned"
                        r["anchorRanks"]=sorted(known)
                    else:r["alignment"]="conflict"
            elif confirmed and not source:r["alignment"]="no_log"
        out.append(r)
    return legacy,out

def render(root,inventory=None,profile=None,genre_reference=None,spotify_app=None):
    # Read Windows protocol registration only; no player activation. Tests/demo can pass a mock.
    if spotify_app is None:
        from spotify_links import detect
        spotify_app=detect()
    registered=spotify_app.get("registered") if isinstance(spotify_app,dict) else None
    if registered is not True and registered is not False: registered=None
    app_status={"registered":registered,"status":"registered" if registered is True else "unregistered" if registered is False else "unknown"}
    data={"listen":listening(root), "recommendations":feature("recommendations",root),"technical":feature("technical",root,inventory), "profile":profile,
          "built":datetime.now().astimezone().isoformat(timespec="minutes"),"spotifyApp":app_status}
    if genre_reference is not None:
        legacy,refs=normalize_references(genre_reference,data["listen"]["wrapped"])
        if legacy:data["genreReference"]=refs[0]
        else:data["genreReferences"]=refs
    payload=json.dumps(data,ensure_ascii=False,separators=(",",":"),allow_nan=False)
    payload=payload.replace("&",r"\u0026").replace("<",r"\u003c").replace(">",r"\u003e").replace("\u2028",r"\u2028").replace("\u2029",r"\u2029")
    template=(HERE/"shell.html").read_text(encoding="utf-8-sig")
    values={"__ICON_PNG__":base64.b64encode((HERE/"atlas-icon.png").read_bytes()).decode("ascii"),"/*__STYLE__*/":(HERE/"style.css").read_text(encoding="utf-8-sig"),"/*__APP__*/":(HERE/"ui.js").read_text(encoding="utf-8-sig"),"__ATLAS_JSON__":payload}
    return re.sub("|".join(re.escape(k) for k in values),lambda m:values[m.group()],template)

if __name__=="__main__":
    print("Use Listening Atlas.exe to import selected ZIP archives.")
    sys.exit(2)
