"""Render README examples from deterministic synthetic records only, offline.
Needs Python with Playwright installed and Microsoft Edge. No account, Spotify data, or network.
"""
import json, math, os, random, sys, tempfile
from datetime import datetime, timedelta
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/"src"
sys.path.insert(0,str(SRC))
from build_atlas import render
from technical import SOURCES
from playwright.sync_api import sync_playwright

def write(folder,name,rows):
    (folder/name).write_text(json.dumps(rows,ensure_ascii=False),encoding="utf-8")

def fixture(root):
    rng=random.Random(24042)
    account=root/"Spotify Account Data"
    tech=root/"Spotify Technical Log Information"
    account.mkdir();tech.mkdir()
    # These invented names and synthetic IDs are never queried on Spotify.
    artists=["Demo Quartet","Sample Workshop","Example Ensemble","Fictional Unit","Mock Studio","Placeholder Group"]
    themes=["Midnight Circuit","Glass Horizon","Paper Satellites","Blue Corridor","Quiet Transit","Signal Sketch","Cloud Geometry","Amber Lines","Orbit Notes","Winter Grid","City Lantern","Morning Drift"]
    tracks=[(artists[i%len(artists)],themes[i%len(themes)]+(" • Demo "+str(i//len(themes)+1) if i>=len(themes) else " • Demo"),"spotify:track:"+("DEMO"+str(i).zfill(18))) for i in range(72)]
    library=[{"artist":artist,"track":title,"album":"Synthetic album","uri":uri} for artist,title,uri in tracks[:24]]
    write(account,"YourLibrary.json",{"tracks":library})
    write(account,"Playlist1.json",{"playlists":[{"name":"Synthetic rotation","items":[{"track":{"artistName":artist,"trackName":title,"trackUri":uri}} for artist,title,uri in tracks[:18]]}]})
    base=datetime(2025,1,1)
    rows=[]
    weights=[30/(i+2)**.78 for i in range(len(tracks))]
    for day in range(330):
        if rng.random()<.16:continue
        n=round(12+10*(1+math.sin(day/41))+rng.randrange(12))
        for j in range(n):
            artist,title,uri=tracks[rng.choices(range(len(tracks)),weights=weights,k=1)[0]]
            stamp=base+timedelta(days=day,hours=6+rng.randrange(16),minutes=rng.randrange(60))
            rows.append({"artistName":artist,"trackName":title,"endTime":stamp.strftime("%Y-%m-%d %H:%M"),"msPlayed":rng.randrange(70_000,265_000)})
    rows.sort(key=lambda x:x["endTime"])
    write(account,"StreamingHistory_music_0.json",rows[:len(rows)//2])
    write(account,"StreamingHistory_music_1.json",rows[len(rows)//2:])
    # Extended export: independent fake account history spanning three calendar years.
    # Standard rows overlap 2025 on purpose. One later standard row must remain separate.
    long=root/"Spotify Extended Streaming History";long.mkdir()
    lookup={(a,t):u for a,t,u in tracks}; total_extended=0
    for year,stride in ((2023,3),(2024,2),(2025,1)):
        extended_rows=[]
        for i,item in enumerate(rows):
            if i%stride:continue
            end=datetime.strptime(item["endTime"],"%Y-%m-%d %H:%M").replace(year=year)
            extended_rows.append({"ts":end.isoformat()+"Z","ms_played":item["msPlayed"],"master_metadata_track_name":item["trackName"],"master_metadata_album_artist_name":item["artistName"],"spotify_track_uri":lookup[(item["artistName"],item["trackName"])],"skipped":i%9==0,"shuffle":i%6==0,"offline":i%20==0,"incognito_mode":False,"reason_start":"clickrow" if i%7==0 else "trackdone","reason_end":"fwdbtn" if i%9==0 else "trackdone"})
        write(long,"Streaming_History_Audio_"+str(year)+".json",extended_rows)
        total_extended+=len(extended_rows)
    # Add a new standard-only observation after the long-history cutoff.
    rows.append({"artistName":tracks[0][0],"trackName":tracks[0][1],"endTime":"2025-12-04 12:00","msPlayed":142000})
    write(account,"StreamingHistory_music_1.json",rows[(len(rows)-1)//2:])
    write(account,"Wrapped2025.json",{"topGenres":{"topGenres":["ambient","dream pop","instrumental","minimal techno","synthwave"],"totalNumGenres":87},"party":{"weightedMsAvgTempo":112.4}})
    all_technical={name:[] for name in SOURCES}
    tech_date=lambda i:(base+timedelta(days=i%300,hours=i%24)).isoformat()+"Z"
    all_technical["AudioFileSelection"]=[{"timestamp_utc":tech_date(i),"context_os_name":rng.choice(["windows","ios","android"]),"message_bitrate":rng.choices([96000,160000,320000],[18,51,31])[0],"message_target_bitrate":160000,"message_strategy_name":"best matching bitrate"} for i in range(460)]
    all_technical["AudioStreamingSettingsReport"]=[{"timestamp_utc":tech_date(i),"message_play_bitrate_wifi":320000,"message_play_bitrate_cellular":160000} for i in range(65)]
    all_technical["AudioRouteSegmentEnd"]=[{"timestamp_utc":tech_date(i),"message_current_route_type":rng.choice(["BluetoothA2DPOutput","Speaker","Headphones"])} for i in range(250)]
    all_technical["ConnectionInfo"]=[{"timestamp_utc":tech_date(i),"message_reachability_type":rng.choice(["wlan","ethernet","4g","5g"])} for i in range(290)]
    all_technical["RawCoreStream"]=[{"timestamp_utc":tech_date(i),"message_media_type":"audio","context_os_name":rng.choice(["windows","ios","android"]),"message_content_uri":tracks[i%len(tracks)][2],"message_ms_played":rng.randrange(70_000,245_000)} for i in range(380)]
    all_technical["AudioResolve"]=[{"timestamp_utc":tech_date(i),"message_latency_ms":rng.randrange(10,180)} for i in range(160)]
    all_technical["PlaybackError"]=[{"timestamp_utc":tech_date(i),"message_fatal":i%4==0} for i in range(6)]
    for name,items in all_technical.items():write(tech,name+".json",items)
    write(tech,"DaylistGenerated.json",[{"timestamp_utc":tech_date(i),"message_tracks":[tracks[(i+j)%len(tracks)][2] for j in range(15)],"message_recsplanation_terms":["ambient","instrumental","focus"] if i%3 else ["synthwave","dream pop"],"message_title_terms":["sample"],"message_title_concepts":["spotify:concept:DEMOONLY"]} for i in range(55)])
    write(tech,"DJTrackServed.json",[{"timestamp_utc":tech_date(i),"message_track_uri":tracks[(i+7)%len(tracks)][2]} for i in range(90)])
    write(tech,"ReleaseRadarServedRecs.json",[{"timestamp_utc":tech_date(i),"message_track_uris":[tracks[(i+j+33)%len(tracks)][2] for j in range(12)]} for i in range(18)])
    write(tech,"CoreAutoplayLoadingResults.json",[])
    return total_extended

def main():
    edge=Path(os.environ.get("ProgramFiles(x86)",r"C:\Program Files (x86)"))/"Microsoft/Edge/Application/msedge.exe"
    if not edge.is_file():raise SystemExit("Microsoft Edge not found.")
    dest=ROOT/"docs"/"assets";dest.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="atlas-readme-synthetic-") as td:
        sample=Path(td)
        count=fixture(sample)
        report=sample/"synthetic.html"
        report.write_text(render(sample,profile="DEMO / 合成サンプル（個人データなし）"),encoding="utf-8")
        embedded=json.loads(report.read_text("utf-8").split('<script id="dataset" type="application/json">',1)[1].split("</script>",1)[0])
        assert embedded["listen"]["quality"]["raw"]==count and embedded["listen"]["source"]["primary"]=="extended" and embedded["listen"]["source"]["standard"]["outside"]["rows"]==1 and "genreReference" not in embedded and "genreReferences" not in embedded
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=str(edge),headless=True,args=["--disable-background-networking","--disable-sync","--no-first-run"])
            ctx=browser.new_context(offline=True,viewport={"width":1280,"height":1000},device_scale_factor=1)
            page=ctx.new_page();errors=[];outside=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.on("request",lambda r:outside.append(r.url) if not r.url.startswith(("file:","data:","about:")) else None)
            page.goto(report.as_uri())
            for view,theme,name in [("home","dark","overview"),("ranking","light","ranking"),("technical","dark","technical")]:
                page.select_option("#theme",theme);page.locator('[data-page="'+view+'"]').click()
                assert "合成サンプル" in page.locator("#profile").inner_text()
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
                page.screenshot(path=str(dest/(name+".png")))
            assert not errors and not outside,(errors,outside)
            # Optional local verification of the self-contained SVG art (not an additional committed asset).
            page.goto((dest/"atlas-banner.svg").as_uri())
            page.screenshot(path=str(sample/"banner-preview.png"))
            ctx.close();browser.close()
    print("Prepared 3 real app screenshots from synthetic-only deterministic fixtures; no external requests.")
if __name__=="__main__":main()
