"""Local, aggregate-only Spotify telemetry. Never join to listening history or export raw fields."""
from __future__ import annotations
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import json
from math import ceil
from pathlib import Path
import re
from statistics import median

JST = timezone(timedelta(hours=9))
SOURCES = {
    "AudioFileSelection": "再生用ファイルの選択",
    "AudioStreamingSettingsReport": "ストリーミング音質設定の報告",
    "AudioRouteSegmentEnd": "音の出力先に関する報告",
    "ConnectionInfo": "サーバーへの接続状況",
    "RawCoreStream": "プレイヤーが記録した出力時間",
    "Download": "音声ファイルの部分取得・読み出し",
    "AudioResolve": "音源情報の照会",
    "ConnectTransferResult": "別端末への再生引き継ぎ",
    "PlaybackError": "再生中のエラー",
    "PlaybackRetry": "再生の再試行",
    "Stutter": "出力用音声データの不足",
    "TrackStuck": "再生位置が進まない",
    "AdvanceStuck": "次の曲への移行が進まない",
    "TrackNotPlayed": "読み込まれたが再生されなかった",
}
OS = {"ios":"iOS", "windows":"Windows", "android":"Android", "macos":"macOS", "osx":"macOS", "linux":"Linux"}
ROUTE = {"BluetoothA2DPOutput":"Bluetooth（A2DP）", "virtual-speakers":"仮想スピーカー",
         "Speaker":"スピーカー", "Headphones":"ヘッドホン", "Receiver":"受話口",
         "display_device-display_device":"ディスプレイ出力", "2":"種別コード 2（内訳不明）"}
NETWORK = {"ethernet":"有線 LAN", "wlan":"無線 LAN", "5g":"5G", "4g":"4G", "3g":"3G",
           "2g":"2G", "none":"接続種別なし", "unknown":"不明（ログ値）"}
STRATEGY = {"cached file":"キャッシュ済みファイル", "best matching bitrate":"希望値に近いビットレート",
            "offlined file":"オフライン保存済み", "backend advised bitrate":"サーバーの指定",
            "manifest file":"マニフェスト", "external url":"外部 URL"}
RESULT = {"success":"成功", "failure":"失敗", "failed":"失敗", "cancelled":"キャンセル", "canceled":"キャンセル"}
RETRY = {"metadata_fetch_failed":"メタデータ取得失敗", "metadata_from_stale_cache":"古いキャッシュのメタデータ"}
ADVANCE = {"unplayable":"再生不可", "audio_session_play":"音声セッションの再生"}
NOTPLAYED = {"not-unpaused":"一時停止の解除なし", "only-prepared":"準備のみ", "player-unavailable":"プレイヤー利用不可"}
BLANK = "欠測"
OTHER = "その他（詳細非表示）"
BKEYS = (("message_bytes_from_cdn", "音源の取得元", "CDN（配信サーバー）"),
         ("message_bytes_from_cache", "音源の取得元", "キャッシュ読み出し"),
         ("message_bytes_from_ap", "音源の取得元", "Spotify 内部サーバー"),
         ("message_bytes_from_ethernet", "ダウンロード時の回線", "有線 LAN"),
         ("message_bytes_from_wifi", "ダウンロード時の回線", "Wi-Fi"),
         ("message_bytes_from_carrier", "ダウンロード時の回線", "携帯回線"),
         ("message_bytes_from_unknown", "ダウンロード時の回線", "不明な回線"))

# Static inventory taxonomy checked against the export's supplied dictionary PDF.
# Classification uses filenames only. Never open omitted logs to count their rows.
INVENTORY_GROUPS = (
    ("技術指標として選定", "観測範囲表の信号。読込に成功したファイルを技術指標に使用します。RawCoreStream は推薦分析でも照合に用いられます。", frozenset(SOURCES)),
    ("推薦・自動選曲（別分析）", "曲の推薦・自動継続を扱う別セクションで集計します。技術の指標に重複計上しません。",
     frozenset(("DaylistGenerated DJTrackServed ReleaseRadarServedRecs CoreAutoplayLoadingResults").split())),
    ("出力・再生・端末・接続（補助）", "AccessoryStateEvent、AudioSettingsReport など。音声設定、接続要求、端末の検出・制御の補助記録。機器の個体や同じ再生の重複を避けるため、技術集計の対象外。",
     frozenset(("AccessoryStateEvent AudioOffliningSettingsReport AudioSessionProxyEvent AudioSettingsReport "
                "AutomaticDataSaverEvent AutoTransition BLECharacteristicState BLEDeviceDiscoverySnapshot "
                "BluetoothLowEnergyStartAdvertisingFailed BluetoothMtuNegotiationResult CarDetectionEvent "
                "ClientConnectEnvironment ClientCoreConnectCommand ClientCoreConnectPullOperation "
                "ClientRespondedToConnectStateCommand ClientSentConnectStateCommand ClientSentSetVolumeCommand "
                "ConnectActiveDeviceChanged ConnectConnectivityError ConnectDeviceDiscovered "
                "ConnectStateClientPingResponse ContextPlayerCommandEvent DeviceCapabilitiesRequest "
                "DevicePredictabilityIntentEngineError DeviceSuggestionProvided DeviceSuggestionSourceResult "
                "ExternalAccessoryRemoteInteraction ExternalDeviceInfo IosAudioSessionInterruption "
                "LocalNetworkProbeResult PlaybackGrabbingResult PlaybackSettingsPersistedSetting SystemVolumeControl "
                "TrackPlaybackGenericRequest VoiceContentCreated VoiceContentPlaybackInitalized VoiceContentResolved "
                "WasapiAudioDriverInfo WhereToPlayClientRecommendationNotDisplayed").split())),
    ("取得・保存・キャッシュ（補助）", "CacheReport、ProgressiveDownload など。部分取得、先読み、保存・キャッシュの管理を記録。Download と内容や収録対象が異なり、通信量へ単純合算できないため対象外。",
     frozenset(("AudioIndexRepairReport BackgroundDownloadTaskEvent CacheError CachePruningReport "
                "CacheRealmPruningReport CacheRealmReport CacheReport HeadFileDownload ImageDownload LocalFilesReport "
                "MediaPrefetch Offline2ClientEvent OfflineDeviceEvent OfflineError OfflineEvent "
                "OfflinePlayableCacheReport OfflinePruneReport OfflineReport Prefetch PrefetchError ProgressiveDownload "
                "RemoteDownloadsError SegmentedDownload").split())),
    ("個別機能・一覧・操作", "AddedToCollection、HomeSectionResponse など。個別画面・推薦表示、検索、操作・コンテンツの履歴。表示や操作の信号は聴取・品質の指標ではないため対象外。",
     frozenset(("AddedToCollection AddedToPlaylist AddedToRootlist AddToPlaylist CanvasLoad CanvasState "
                "ContinuumPageResponseV1 ContinuumSectionResponseV1 DJNarrationServed DeeplinkOpen EnhanceTrackAction "
                "HomePodcastCardCandidates HomeSectionResponse KmPageView LikedSongsPageLoadResult "
                "MinimumLyricsCharactersSeen NPVScrollSectionResponse OnRepeatContents PlaybackFromDeeplink "
                "PlaylistCreated RecentsLoadPersistentDataSuccessEvent RecentsShelfDataSourceEvent "
                "RecentsSynchronizeEvent RemovedFromCollection RemovedFromPlaylist RemovedFromRootlist "
                "ResumePointRevisionCreated ResumptionContentResumed SearchViewResponse ShuffleSequenceEvent "
                "SmartShuffleOperationResultAction WrappedLiveCounterShown QuickstartPivotRecommendationProvided").split())),
    ("内部の性能診断・状態・障害", "SemanticMetricClient、MetricMeasurement など。内部品質や性能、設定配信、処理状態の信号。測定名・粒度・母集団が異なり、利用者のエラー率に換算できないため対象外。",
     frozenset(("AndroidAppExitReason AndroidDeviceReport BasslineRequests BrokenObject "
                "CanPlayContentPermissionsMissingMetadataEvent ConfigurationApplied CosmosVideoError "
                "DeadEndsPlaybackTimeoutEvent DesktopUpdateMessageProcessed DrmRequestFailure HomeFeedLoadingErrorEvent "
                "HomeFeedLoadingEvent IosAppExitReason MetricMeasurement RecentsDataSourceErrorEvent "
                "RemoteSessionStartEvent RequestFailure SemanticMetricClient StutterPrediction WindowSize WwwExperiments").split())),
    ("アカウント・認証・プライバシー", "OAuthTokenRefresh、AccountMutated など。認証、設定、プロフィール。個人情報や認証関連の値を必要以上に処理しないため、内容を集計しません。",
     frozenset(("AccountMutated AccountPagesActivity ActionLog ApAuthenticationFailure ApAuthenticationSuccess "
                "AuthHTTPReqWebapi AuthorizationCodeRequestSuccess BirthdateMutated ClientAuthEventRequest "
                "ClientAuthEventStart ClientAuthEventSuccess ClientLanguageRaw ClientLocale DesktopAuthenticationSuccess "
                "ExternalIdentifierMutated FulfilmentRequestStop NewLoginNotificationSent OAuthAuthorizeGrant "
                "OAuthClientRevoked OAuthRefreshTokenIssued OAuthTokenRefresh PasswordMutated "
                "PasswordResetChangePasswordStepNonAuth ProfileDataChanged SessionBinding SessionCreation SettingsMutated "
                "UserAuthenticationFailure UserAuthenticationSuccess").split())),
    ("共同聴取・共有・招待", "Jam、SocialConnect、Share 等。参加者、招待、周辺端末、共有内容に関わるログ。第三者や識別子に関わるため、内容を集計しません。",
     frozenset(("JamNearbyBroadcastStarted JamNearbyBroadcastStopped JamNearbyBroadcastTokenDetected "
                "JamResolveTokenResult JamSocialRadarJoinTokenReceived Share ShareStickerFilterImpact "
                "SocialConnectBroadcastUpdate SocialConnectInviteNotificationCriteriaFailureV1 "
                "SocialConnectInviteNotificationNotSentV2 SocialConnectInviteNotificationReceivedV1 "
                "SocialConnectInviteNotificationSentToParticipantV1 SocialConnectInviteNotificationSentV2 "
                "SocialConnectResolveTokenResult SocialConnectResolveValidationResult SocialConnectSessionCreated "
                "SocialConnectSessionEnded SocialConnectTokenCreated SocialListeningClientSessionCreated "
                "SocialRadarCharacteristicWriteFailed").split())),
    ("広告・販促・アプリ内メッセージ・通知", "AdRequestEvent、PushIosDeviceSettingsV1 など。広告・販促、メール、通知の配信と反応。音楽の聴き方・音声品質と無関係のため対象外。",
     frozenset(("AdFeedbackEvent AdRequestEvent AdRequestServiceEvent AdsIdentityIosTrackingPermissions "
                "ClientMessagingPlatformDismissEvent ClientMessagingPlatformDisplayStatus "
                "ClientMessagingPlatformInteractionEvent ClientMessagingPlatformRequestErrorEvent "
                "ClientMessagingPlatformRequestEvent EmailerEmailMessage EmbeddedNPVAdEvent PartnerBannerSessionEvent "
                "PodcastAdSegmentReceived PushAndroidDeviceSettingsV1 PushIosDeviceSettingsV1 PushkaPushEventV1 "
                "PushkaTokensRegistrationEventV1 PushNotificationDisplayedAndroidEvent PushNotificationsReceivedV1 "
                "PushNotificationTokenValidation PushPermissionRequestStatus TransactionalEmailerEmailEvent "
                "VotingBannerDisplayed VtecEvent").split())),
    ("辞書にない補助情報", "recipients.json はイベント種別として辞書に一致しないため、ファイルの存在だけを計上します。",
     frozenset(("recipients").split())),
)


def inventory_rows(filenames, from_zip=False):
    # Exact allowlist, so arbitrary future filenames are not surfaced.
    groupmap={name.casefold(): idx for idx, (_,_,names) in enumerate(INVENTORY_GROUPS) for name in names}
    family_counts=defaultdict(Counter)
    for f in filenames:
        if from_zip: f=Path(f)
        if f.suffix.lower()!=".json" or (not from_zip and (f.is_symlink() or not f.is_file())):
            continue
        name=re.sub(r"_\d+$","",f.stem).casefold()
        family_counts[groupmap.get(name,-1)][name]+=1
    rows=[["全 JSON（総数）", sum(len(c) for c in family_counts.values()),
            sum(sum(c.values()) for c in family_counts.values()), "JSONファイルの個数と種類数。内容の行数・聴取回数ではありません。"]]
    rows.extend([title,len(family_counts[idx]),sum(family_counts[idx].values()),note]
                for idx,(title,note,_) in enumerate(INVENTORY_GROUPS) if family_counts[idx])
    c=family_counts[-1]
    if c:
        rows.append(["未分類・新規",len(c),sum(c.values()),"内容は開かず、既知の意味を特定できないため対象外。"])
    return rows

def label(v, labels):
    if v is None or v == "": return BLANK
    return labels.get(v, OTHER) if isinstance(v, str) else OTHER

def uint(v, positive=False):
    return v if type(v) is int and v >= int(positive) else None

def dayof(v):
    if not isinstance(v,str): return None
    try:
        dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
        return dt.astimezone(JST).date().isoformat() if dt.tzinfo is not None else None
    except (ValueError, OverflowError): return None

def percent(n,d):
    return round(100*n/d,2) if d else None

def ordered(c):
    return sorted(c, key=lambda x:(-c[x],str(x)))

def kbps(v):
    if v is None: return BLANK
    return v//1000 if v%1000==0 else v/1000

def build(root:Path, inventory=None)->dict:
    folder = Path(root)/"Spotify Technical Log Information"
    cards,sections,warnings=[],[],[]
    def sec(title,note,columns,rows):
        sections.append(dict(title=title,note=note,columns=columns,rows=rows))
    def card(label,value,detail):
        cards.append(dict(label=label,value=value,detail=detail))
    def result(): return dict(sections=sections,cards=cards,warnings=warnings)
    if not folder.is_dir() or folder.is_symlink():
        warnings.append("技術ログのフォルダーが見つからない、またはリンクのため読み取っていません。")
        return result()
    counts,files,invalid_rows=Counter(),Counter(),Counter()
    dates=defaultdict(Counter)
    outcomes=defaultdict(Counter)
    quality,qualityos,qualitymonth,strategies,gap=Counter(),Counter(),defaultdict(Counter),Counter(),Counter()
    settings=defaultdict(Counter)
    routes,connections=Counter(),Counter()
    raw=defaultdict(Counter)
    bytesums,bytevalid=Counter(),Counter()
    lat=defaultdict(list)
    missing=[]
    try: filenames=list(folder.iterdir())
    except OSError:
        warnings.append("技術ログのフォルダーを読み取れません。権限を確認してください。")
        return result()
    for name in SOURCES:
        matcher=re.compile(re.escape(name)+r"(?:_(\d+))?\.json",re.I)
        parts=[]
        for f in filenames:
            m=matcher.fullmatch(f.name)
            if m:
                parts.append((int(m.group(1) or 0),f))
        if not parts: missing.append(name)
        for _,f in sorted(parts):
            try:
                if f.is_symlink() or f.resolve().parent!=folder.resolve():
                    warnings.append(name+" の外部参照ファイルを除外しました。")
                    continue
                with f.open("r",encoding="utf-8-sig") as fp: data=json.load(fp)
                if not isinstance(data,list): raise ValueError("not a row list")
            except (ValueError,OSError,RecursionError):
                warnings.append(name+" の一部を読み取れず、集計から除外しました。")
                continue
            files[name]+=1
            for r in data:
                if not isinstance(r,dict):
                    invalid_rows[name]+=1
                    continue
                counts[name]+=1
                d=dayof(r.get("timestamp_utc"))
                if d: dates[name][d]+=1
                os=label(r.get("context_os_name"),OS)
                if name=="AudioFileSelection":
                    v=uint(r.get("message_bitrate"),True); target=uint(r.get("message_target_bitrate"),True)
                    quality[v]+=1;qualityos[v,os]+=1;qualitymonth[d[:7] if d else BLANK][v]+=1
                    strategies[label(r.get("message_strategy_name"),STRATEGY)]+=1
                    gap[BLANK if None in (v,target) else ("希望値と一致" if v==target else "希望値より高い" if v>target else "希望値より低い")]+=1
                elif name=="AudioStreamingSettingsReport":
                    for key,side in (("message_play_bitrate_wifi","Wi-Fi"),("message_play_bitrate_cellular","携帯回線")):
                        # Effective rate is distinct from the preference sentinel -1 and automatic 0.
                        v=uint(r.get(key),True)
                        settings[side][v]+=1
                elif name=="AudioRouteSegmentEnd":
                    routes[label(r.get("message_current_route_type"),ROUTE)]+=1
                elif name=="ConnectionInfo":
                    connections[label(r.get("message_reachability_type"),NETWORK)]+=1
                elif name=="RawCoreStream":
                    ms=uint(r.get("message_ms_played"));g=raw[os]
                    g["rows"]+=1
                    if ms is not None:
                        g["valid"]+=1;g["ms"]+=ms;g["zero"]+=int(ms==0)
                elif name=="Download":
                    for key,_,_label in BKEYS:
                        v=uint(r.get(key))
                        if v is not None: bytesums[key]+=v;bytevalid[key]+=1
                    v=uint(r.get("message_cdn_initial_latency"))
                    if v is not None: lat[name].append(v)
                elif name=="AudioResolve" or name=="ConnectTransferResult":
                    v=uint(r.get("message_latency_ms" if name=="AudioResolve" else "message_duration"))
                    if v is not None: lat[name].append(v)
                    if name=="ConnectTransferResult": outcomes[name][label(r.get("message_result"),RESULT)]+=1
                elif name=="PlaybackError":
                    fatal=r.get("message_fatal")
                    outcomes[name]["回復不能" if fatal is True else "回復不能ではない" if fatal is False else BLANK]+=1
                elif name in ("PlaybackRetry","AdvanceStuck","TrackNotPlayed"):
                    field,ls={"PlaybackRetry":("message_status",RETRY),"AdvanceStuck":("message_reason_stuck",ADVANCE),
                              "TrackNotPlayed":("message_reason_not_played",NOTPLAYED)}[name]
                    outcomes[name][label(r.get(field),ls)]+=1
                elif name in ("Stutter","TrackStuck"):
                    outcomes[name]["検出"]+=1
            del data
    if missing:
        warnings.append("今回の入力にないログ種別："+ "、".join(missing)+"。未収録は発生ゼロを意味しません。")
    if invalid_rows: warnings.append("行形式の不正により除外："+ "、".join(f"{k} {v}行" for k,v in invalid_rows.items()))
    qn=counts["AudioFileSelection"]
    if qn:
        known={k:v for k,v in quality.items() if k is not None}
        if known:
            top=ordered(known)[0]
            card("最多の選択音質", f"{kbps(top)} kb/s", f"選択 {qn:,} 件中 {known[top]:,} 件（{percent(known[top],qn):.1f}%）。ファイル選択時の値。")
    if routes:
        top=ordered(routes)[0]
        card("最多の音声出力先",top,f"出力経路の記録 {sum(routes.values()):,} 件中 {routes[top]:,} 件。時間の比率ではありません。")
    if files["PlaybackError"]:
        card("再生エラーの記録",f"{counts['PlaybackError']:,} 件",f"うち回復不能の報告 {outcomes['PlaybackError']['回復不能']:,} 件。再生失敗率ではありません。")
    if quality:
        osnames=sorted({o for k,o in qualityos},key=lambda o:-sum(n for (k,os),n in qualityos.items() if o==os))
        rates=sorted(quality,key=lambda r:(r is None,r or 0))
        sec("選ばれた音源のビットレート","AudioFileSelection の選択1件を1行として集計。kb/s は1,000 bit/s。設定値・聴取時間・実効通信速度ではなく、コーデックや可聴品質も断定できません。",
            ["選択値 (kb/s)","選択件数","全選択比 (%)"]+[o+" (件)" for o in osnames],
            [[kbps(k),quality[k],percent(quality[k],qn)]+[qualityos[k,o] for o in osnames] for k in rates])
        sec("月別の音質変化","日本時間の選択件数。各行のビットレート列は件数です。観測開始・終了の月は一部だけの場合があります。",
            ["年月 (JST)","全選択 (件)"]+[str(kbps(k))+(" kb/s" if k is not None else "") for k in rates],
            [[m,sum(c.values())]+[c[k] for k in rates] for m,c in sorted(qualitymonth.items())])
        sec("なぜそのファイルが選ばれたか","選択方法と希望ビットレートとの比較は同じイベントを別々に集計。2分類間は合算しません。比較に片方の値がない場合は欠測です。",
            ["分類","内訳","件数","全選択比 (%)"],
            [["選択方法",k,strategies[k],percent(strategies[k],qn)] for k in ordered(strategies)]+
            [["希望値との比較",k,gap[k],percent(gap[k],qn)] for k in ("希望値と一致","希望値より高い","希望値より低い",BLANK) if gap[k] or k!=BLANK])
    if settings:
        srows=[]
        for side,c in settings.items():
            for k in sorted(c,key=lambda r:(r is None,r or 0)):
                srows.append([side,kbps(k),c[k],percent(c[k],sum(c.values()))])
        sec("回線別の音質設定","設定報告時点で適用されるビットレート。Wi-Fiと携帯回線は同じ報告から各1件。設定の滞在時間・実再生の音質ではありません。正の数以外は欠測扱い。",
            ["回線","設定値 (kb/s)","設定報告 (件)","回線内比 (%)"],srows)
    if routes or connections:
        erows=[]
        for lbl,ct in (("音の出力先",routes),("サーバー接続種別",connections)):
            erows.extend([lbl,k,ct[k],percent(ct[k],sum(ct.values()))] for k in ordered(ct))
        sec("音はどこへ、どう接続したか","出力先は再生開始・曲終了・経路変更等の AudioRouteSegmentEnd。回線はサーバー接続時の ConnectionInfo。別々の分母で、聴取時間比でも機器の台数でもありません。機器の名前は表示しません。",
            ["観測対象","種別","報告 (件)","対象内比 (%)"],erows)
    if raw:
        ms_total=sum(g["ms"] for g in raw.values())
        sec("どの OS が音を出したか","RawCoreStream の出力ミリ秒を OS 別に合計し、時間に換算。動画・種別不明・0秒行も含む技術記録で、拡張再生履歴へ加算できません。OS は台数・個体ではありません。",
            ["OS","記録 (行)","時間あり (行)","うち0秒 (行)","出力 (時間)","出力時間比 (%)"],
            [[k,g["rows"],g["valid"],g["zero"],round(g["ms"]/3600000,2) if g["valid"] else None,percent(g["ms"],ms_total) if g["valid"] else None]
            for k,g in sorted(raw.items(),key=lambda p:-p[1]["ms"])])
    if files["Download"]:
        sec("配信・キャッシュと回線別の読取量","Download の分割ファイルを結合。1 GB＝10億バイト。取得元と回線は同じ転送を別の側面から記録するため足さないでください。キャッシュは通信量ではなく再読込も含みます。端末全体の通信量・請求額は不明です。空欄は全件欠測。",
            ["集計軸","対象","合計 (GB)","有効 (件)","欠測・無効 (件)"],
            [[grp,what,round(bytesums[key]/10**9,4) if bytevalid[key] else None,bytevalid[key],counts["Download"]-bytevalid[key]] for key,grp,what in BKEYS])
    latencydefs=(("Download","CDNから最初の1バイトまで"),("AudioResolve","音源情報の照会"),("ConnectTransferResult","再生引き継ぎ処理"))
    if any(files[k] for k,_ in latencydefs):
        lrows=[]
        for key,what in latencydefs:
            if not files[key]: continue
            vs=sorted(lat[key]); n=len(vs)
            lrows.append([what,counts[key],n,counts[key]-n,median(vs) if n else None,vs[ceil(.95*n)-1] if n else None])
        sec("応答にどれくらいかかったか","各ログ固有の処理時間（ミリ秒）。中央値は中央2値の平均を使用し、95％点は小さい順で上位5％との境界（順位切上げ）。負値・欠測は除外。曲をタップしてから音が出るまでの時間ではありません。",
            ["処理","全記録 (件)","有効 (件)","除外 (件)","中央値 (ms)","95％点 (ms)"],lrows)
    if outcomes:
        erows=[]
        for k in ("PlaybackError","PlaybackRetry","Stutter","TrackStuck","AdvanceStuck","TrackNotPlayed","ConnectTransferResult"):
            c=outcomes[k]
            erows.extend([SOURCES[k],s,c[s],percent(c[s],sum(c.values()))] for s in ordered(c))
        sec("エラー・未再生・端末引き継ぎ","種別ごとに集計。1曲から複数の信号が出るため、種類をまたぐ合計や全曲に対する失敗率は算出しません。音声データ不足は可聴ノイズの確定ではなく、「準備のみ」もエラーを意味しません。",
            ["ログの種類","報告内容","イベント (件)","種類内比 (%)"],erows)
    if files:
        cov=[]
        for k in SOURCES:
            if not files[k]: continue
            days=dates[k]
            cov.append([k,SOURCES[k],files[k],counts[k],min(days) if days else None,max(days) if days else None,len(days),counts[k]-sum(days.values())])
        sec("技術ログの観測範囲","対象は左記の選定ログのみ。期間は各ログの timestamp_utc を日本時間に換算した最初と最後の日、観測日はイベントのある日の数。期間外やイベントのない日は利用・不具合がなかったとは断定できません。種類ごとに収録条件・期間が異なります。定義は同梱の ReadMeFirst_TechnicalLogInformation.pdf に基づきます。",
            ["ログ","意味","ファイル数","記録 (行)","初日 (JST)","最終日 (JST)","観測日数","日時欠測 (行)"],cov)
    sec("技術ログ全体の構成と集計対象", "このフォルダー内の全 JSON をファイル名だけで分類（数値サフィックスの分割ファイルは同一種別）。1種1分類。意味は同梱の辞書PDFの説明に沿って確認。対象外のログ内容はこの技術集計では開きません。",
        ["分類","種別数","ファイル数","内容の概要・集計対象外の理由"],inventory_rows(inventory if inventory is not None else filenames, inventory is not None))
    return result()

