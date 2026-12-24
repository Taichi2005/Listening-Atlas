"""Representative offline scale QA: fictional 103,000 rows, 30,000+ recommendation slots."""
from datetime import datetime,timedelta,timezone
from pathlib import Path
import ctypes,json,os,sys,tempfile,time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from build_atlas import discovery_bundle

def uri(i): return "spotify:track:"+("SCALE"+str(i).zfill(17))
def write_array(path,rows):
    with path.open("w",encoding="utf-8") as out:
        out.write("[")
        for i,row in enumerate(rows):
            if i:out.write(",")
            json.dump(row,out,separators=(",",":"),ensure_ascii=False)
        out.write("]")

def peak_mib():
    if os.name!="nt":return None
    from ctypes import wintypes
    class C(ctypes.Structure):
        _fields_=[("cb",wintypes.DWORD),("PageFaultCount",wintypes.DWORD)]+[(k,ctypes.c_size_t) for k in ("PeakWorkingSetSize","WorkingSetSize","QuotaPeakPagedPoolUsage","QuotaPagedPoolUsage","QuotaPeakNonPagedPoolUsage","QuotaNonPagedPoolUsage","PagefileUsage","PeakPagefileUsage")]
    c=C();c.cb=ctypes.sizeof(c)
    ctypes.windll.kernel32.GetCurrentProcess.restype=wintypes.HANDLE
    f=ctypes.windll.psapi.GetProcessMemoryInfo;f.argtypes=[wintypes.HANDLE,ctypes.POINTER(C),wintypes.DWORD];f.restype=wintypes.BOOL
    return round(c.PeakWorkingSetSize/1048576,1) if f(ctypes.windll.kernel32.GetCurrentProcess(),ctypes.byref(c),c.cb) else None

def main():
    with tempfile.TemporaryDirectory(prefix="atlas-fictional-scale-") as td:
        root=Path(td)
        a=root/"Spotify Account Data";t=root/"Spotify Technical Log Information";x=root/"Spotify Extended Streaming History"
        for p in (a,t,x):p.mkdir()
        start=datetime(2024,1,1,tzinfo=timezone.utc);N=103_000
        def history():
            for i in range(N):
                q=i%3000
                yield {"ts":(start+timedelta(minutes=10*i)).isoformat(),"spotify_track_uri":uri(q),"master_metadata_track_name":"Scale Demo Track "+str(q),"master_metadata_album_artist_name":"Scale Demo Artist "+str(q%100),"ms_played":140000 if i%19 else 0,"skipped":i%17==0}
        write_array(x/"Streaming_History_Audio_2024-2025_0.json",history())
        cutoff=start+timedelta(minutes=10*(N-1))
        def recs():
            for e in range(1550):
                yield {"timestamp_utc":(cutoff-timedelta(days=93)+timedelta(minutes=86*e)).isoformat(),"message_tracks":[uri(3000+(e*20+j)%5000) for j in range(20)],"message_title_terms":["Fictional scale context"]}
        write_array(t/"DaylistGenerated.json",recs())
        (a/"YourLibrary.json").write_text(json.dumps({"tracks":[{"artist":"Scale Demo Artist "+str(i%100),"track":"Scale Candidate "+str(i),"uri":uri(i)} for i in range(3000,3600)]}),"utf-8")
        tic=time.perf_counter()
        d,e=discovery_bundle(root)
        secs=time.perf_counter()-tic
        assert d["summary"]["available"] and d["summary"]["candidateTotal"]==5000
        assert d["summary"]["strictNamed"]==600 and len(d["candidates"])==5000
        assert len(d["modes"][0]["order"])==600
        assert e["available"] or e["reason"]
        b=len(json.dumps({"discovery":d,"evaluation":e},ensure_ascii=False,separators=(",",":")).encode("utf-8"))
        print(f"PASS: {N:,} fictional music rows / 31,000 recommendation slots / 5,000 distinct IDs, 600 named candidates. Discovery and historical evaluation {secs:.2f}s; aggregate {b:,} bytes; process peak working set {peak_mib()} MiB. Evaluation available={e['available']}, windows={e['samples']}.")
if __name__=="__main__":main()
