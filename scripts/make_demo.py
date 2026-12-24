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
    # Fictional unrecorded catalog entries, a same-name variant, and ID-only recommendations.
    discovery_artists=artists+["Imaginary Signals","Invented Horizons","Demo Analog Collective","Synthetic Orchestra"]
    discovery_tracks=[(discovery_artists[i%len(discovery_artists)],themes[i%len(themes)]+" / Unheard Demo "+str(i+1),"spotify:track:"+"DEMO"+str(1000+i).zfill(18)) for i in range(36)]
    variant=(tracks[0][0],tracks[0][1],"spotify:track:"+"DEMO"+str(1999).zfill(18))
    anonymous=["spotify:track:"+"DEMO"+str(3000+i).zfill(18) for i in range(4)]
    archive=[(artists[i%6],"Archived Demo "+str(i+1),"spotify:track:"+"DEMO"+str(4000+i).zfill(18)) for i in range(6)]
    evaluation_groups=[]
    for w in range(4):
        cutoff=datetime(2025,7,7)+timedelta(weeks=w)
        candidates=[(discovery_artists[(i+w)%len(discovery_artists)],"Evaluation Demo "+str(w*12+i+1),"spotify:track:"+"DEMO"+str(5000+w*12+i).zfill(18)) for i in range(12)]
        evaluation_groups.append((cutoff,candidates))
    library=[{"artist":artist,"track":title,"album":"Synthetic album","uri":uri} for artist,title,uri in tracks[:24]+discovery_tracks[:18]+[variant]+archive[:2]]
    write(account,"YourLibrary.json",{"tracks":library})
    write(account,"Playlist1.json",{"playlists":[{"name":"Synthetic rotation","items":[{"track":{"artistName":artist,"trackName":title,"trackUri":uri}} for artist,title,uri in tracks[:18]+discovery_tracks[12:]+archive[2:]]}]})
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
        if year==2023:
            for i,(artist,title,uri) in enumerate(archive):
                for day in (3,21,53):
                    stamp=datetime(2023,3,1)+timedelta(days=day,hours=i)
                    extended_rows.append({"ts":stamp.isoformat()+"Z","ms_played":180000,"master_metadata_track_name":title,"master_metadata_album_artist_name":artist,"spotify_track_uri":uri,"skipped":False})
        if year==2025:
            for cutoff,candidates in evaluation_groups:
                for i,(artist,title,uri) in enumerate(candidates[:4]):
                    stamp=cutoff+timedelta(days=2,hours=i+1)
                    extended_rows.append({"ts":stamp.isoformat()+"Z","ms_played":140000,"master_metadata_track_name":title,"master_metadata_album_artist_name":artist,"spotify_track_uri":uri,"skipped":False})
            extended_rows.sort(key=lambda x:x["ts"])
        write(long,"Streaming_History_Audio_"+str(year)+".json",extended_rows)
        total_extended+=len(extended_rows)
    # Add a new standard-only observation after the long-history cutoff.
    rows.append({"artistName":tracks[0][0],"trackName":tracks[0][1],"endTime":"2025-12-04 12:00","msPlayed":142000})
    write(account,"StreamingHistory_music_1.json",rows[(len(rows)-1)//2:])
    write(account,"Wrapped2025.json",{"topGenres":{"topGenres":["ambient","dream pop","instrumental","minimal techno","synthwave"],"totalNumGenres":87},"party":{"weightedMsAvgTempo":112.4}})
    all_technical={name:[] for name in SOURCES}
    # Independent synthetic technical observations. They do not infer a single connection chain.
    tech_date=lambda i:(base+timedelta(days=183+i%90,hours=i%24)).isoformat()+"Z"
    rate_opts=[96000,160000,320000,700000]
    os_names=["windows","ios","android"]
    routes={"windows":["Speaker","display_device-display_device","Headphones"],"ios":["BluetoothA2DPOutput","Speaker","Receiver"],"android":["BluetoothA2DPOutput","Headphones","Speaker"]}
    for i in range(720):
        osname=os_names[i%3];day=i%90
        weights=([69,24,6,1] if day<30 else [26,55,17,2] if day<60 else [14,26,55,5])
        bitrate=rng.choices(rate_opts,weights)[0] if i%47 else None
        target=[96000,160000,320000][min(2,day//30)]
        all_technical["AudioFileSelection"].append({"timestamp_utc":tech_date(i),"context_os_name":osname,"message_bitrate":bitrate,"message_target_bitrate":target,"message_strategy_name":rng.choice(["best matching bitrate","best matching bitrate","cached file","offlined file"])})
    for i in range(132):
        osname=os_names[i%3];wifi=rng.choice([320000,320000,700000,160000]);mobile=rng.choice([96000,96000,160000,320000])
        all_technical["AudioStreamingSettingsReport"].append({"timestamp_utc":tech_date(i),"context_os_name":osname,"message_play_bitrate_wifi":wifi,"message_play_bitrate_cellular":mobile,"message_user_selected_play_bitrate_wifi":0 if i%7==0 else wifi,"message_user_selected_play_bitrate_cellular":-1 if i%13==0 else mobile})
    for i in range(350):
        osname=os_names[i%3];current=rng.choices(routes[osname],[65,24,11])[0]
        previous=routes[osname][(i+1)%3]
        all_technical["AudioRouteSegmentEnd"].append({"timestamp_utc":tech_date(i),"context_os_name":osname,"message_current_route_type":current,"message_previous_route_type":previous,"message_reason":"route_change" if i%8==0 else "end_song"})
    for i in range(390):
        osname=os_names[i%3];net=rng.choices(["wlan","ethernet","4g","5g"],[55,40 if osname=="windows" else 2,25,17])[0]
        all_technical["ConnectionInfo"].append({"timestamp_utc":tech_date(i),"context_os_name":osname,"message_reachability_type":net,"message_ipv6_failed":i%17==0})
    for i in range(480):
        osname=os_names[i%3];b=rng.randrange(100_000,3_000_000);network=i%5
        dd={"timestamp_utc":tech_date(i),"context_os_name":osname,"message_bitrate":rng.choice(rate_opts),"message_bytes_from_cdn":b,"message_bytes_from_cache":b//2,"message_bytes_from_ap":0,"message_cdn_initial_latency":rng.randrange(12,420),"message_bytes_from_ethernet":0,"message_bytes_from_wifi":0,"message_bytes_from_carrier":0,"message_bytes_from_unknown":0}
        if network==0:dd["message_bytes_from_ethernet"]=b
        elif network==1:dd["message_bytes_from_carrier"]=b
        elif network==2 or network==3:dd["message_bytes_from_wifi"]=b
        else:dd["message_bytes_from_wifi"]=b//2;dd["message_bytes_from_carrier"]=b//2
        if i%53==0:dd.pop("message_bytes_from_unknown")
        all_technical["Download"].append(dd)
    all_technical["RawCoreStream"]=[{"timestamp_utc":tech_date(i),"message_media_type":"audio","context_os_name":rng.choice(os_names),"message_content_uri":tracks[i%len(tracks)][2],"message_ms_played":rng.randrange(70_000,245_000)} for i in range(380)]
    all_technical["AudioResolve"]=[{"timestamp_utc":tech_date(i),"message_latency_ms":rng.randrange(10,180)} for i in range(160)]
    all_technical["PlaybackError"]=[{"timestamp_utc":tech_date(i),"message_fatal":i%4==0} for i in range(6)]
    all_technical["ConnectTransferResult"]=[{"timestamp_utc":tech_date(i),"context_os_name":rng.choice(os_names),"message_device_type":rng.choice(["computer","speaker","cast_video"]),"message_result":"failure" if i%9==0 else "success","message_target_device_is_local":i%6!=0,"message_duration":rng.randrange(100,2600)} for i in range(44)]
    if "IosAudioSessionInterruption" in all_technical:
        all_technical["IosAudioSessionInterruption"]=[{"timestamp_utc":tech_date(i),"context_os_name":"ios","message_interruption_type":"began" if i%2==0 else "ended","message_reason":"routeDisconnected" if i%5==0 else "default","message_should_resume":i%5!=0} for i in range(18)]
    if "DeadEndsPlaybackTimeoutEvent" in all_technical:
        all_technical["DeadEndsPlaybackTimeoutEvent"]=[{"timestamp_utc":tech_date(i),"context_os_name":"windows","message_signal":rng.choice(["stuck","slow","recovered"])} for i in range(10)]
    for name,items in all_technical.items():write(tech,name+".json",items)
    daylist=[{"timestamp_utc":tech_date(i),"message_tracks":[tracks[(i+j)%len(tracks)][2] for j in range(12)]+[discovery_tracks[(i+j)%len(discovery_tracks)][2] for j in range(4)]+[anonymous[i%len(anonymous)],variant[2]],"message_recsplanation_terms":["ambient","instrumental","focus"] if i%3 else ["synthwave","dream pop"],"message_title_terms":["sample"],"message_title_concepts":["spotify:concept:DEMOONLY"]} for i in range(55)]
    for cutoff,candidates in evaluation_groups:
        daylist.append({"timestamp_utc":(cutoff-timedelta(days=1,hours=5)).isoformat()+"Z","message_tracks":[u for _,_,u in candidates],"message_recsplanation_terms":["synthetic context"]})
    write(tech,"DaylistGenerated.json",daylist)
    write(tech,"DJTrackServed.json",[{"timestamp_utc":tech_date(i),"message_track_uri":discovery_tracks[i%len(discovery_tracks)][2] if i%3==0 else tracks[(i+7)%len(tracks)][2]} for i in range(90)])
    write(tech,"ReleaseRadarServedRecs.json",[{"timestamp_utc":tech_date(i),"message_track_uris":[tracks[(i+j+33)%len(tracks)][2] for j in range(9)]+[discovery_tracks[(i+j)%len(discovery_tracks)][2] for j in range(3)]} for i in range(18)])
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
        report.write_text(render(sample,profile="DEMO / 合成サンプル（個人データなし・アプリ判定モック）",spotify_app={"registered":True,"status":"registered"}),encoding="utf-8")
        embedded=json.loads(report.read_text("utf-8").split('<script id="dataset" type="application/json">',1)[1].split("</script>",1)[0])
        assert embedded["listen"]["quality"]["raw"]==count and embedded["listen"]["source"]["primary"]=="extended" and embedded["listen"]["source"]["standard"]["outside"]["rows"]==1 and "genreReference" not in embedded and "genreReferences" not in embedded
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=str(edge),headless=True,args=["--disable-background-networking","--disable-sync","--no-first-run"])
            ctx=browser.new_context(offline=True,viewport={"width":1280,"height":1000},device_scale_factor=1)
            page=ctx.new_page();errors=[];outside=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.on("request",lambda r:outside.append(r.url) if not r.url.startswith(("file:","data:","about:")) else None)
            page.goto(report.as_uri())
            for view,theme,name in [("home","dark","overview"),("ranking","light","ranking"),("discovery","dark","discovery"),("discovery","light","discovery-details"),("technical","dark","technical"),("technical","light","technical-connections")]:
                page.select_option("#theme",theme);page.locator('[data-page="'+view+'"]').click()
                assert "合成サンプル" in page.locator("#profile").inner_text()
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
                if name=="discovery":
                    assert page.locator(".disco-card").count()>0
                    page.set_viewport_size({"width":1600,"height":1000})
                    page.locator(".disco-choose").evaluate('(el)=>el.scrollIntoView({block:"start"})')
                if name=="discovery-details":
                    page.set_viewport_size({"width":1320,"height":1000})
                    page.locator(".disco-card").first.locator("[data-disco-detail]").click()
                    page.locator(".disco-score-breakdown summary").click()
                if name=="technical":
                    assert page.locator('[data-chart-id="bitrate_week"] .chart-svg').count()==1
                    page.set_viewport_size({"width":1600,"height":1000})
                    page.locator(".tech-toolbar").evaluate('(el)=>el.scrollIntoView({block:"start"})')
                if name=="technical-connections":
                    page.set_viewport_size({"width":1600,"height":1000})
                    page.locator('[data-tech-group="接続と出力"]').click()
                    page.locator('[data-chart-id="output_os"]').evaluate('(el)=>el.scrollIntoView({block:"start"})')
                page.wait_for_timeout(160)
                page.mouse.move(0,0)
                page.screenshot(path=str(dest/(name+".png")))
                if name=="discovery-details":page.locator("#closeDialog").click()
            assert not errors and not outside,(errors,outside)
            # Optional local verification of the self-contained SVG art (not an additional committed asset).
            page.goto((dest/"atlas-banner.svg").as_uri())
            page.screenshot(path=str(sample/"banner-preview.png"))
            ctx.close();browser.close()
    print("Prepared 6 real app screenshots from synthetic-only deterministic fixtures; no external requests.")
if __name__=="__main__":main()
