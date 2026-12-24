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
    "IosAudioSessionInterruption": "iOS音声セッションの中断",
    "DeadEndsPlaybackTimeoutEvent": "プレイヤーの遅延・停止・復帰信号",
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
                "ExternalAccessoryRemoteInteraction ExternalDeviceInfo "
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
                "DesktopUpdateMessageProcessed DrmRequestFailure HomeFeedLoadingErrorEvent "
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
    return v if type(v) is int and int(positive) <= v <= 2**53-1 else None

def bitrate(v):
    return v if type(v) is int and 0 < v <= 10**9 else None


def dayof(v):
    if not isinstance(v,str): return None
    try:
        dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
        if dt.tzinfo is None:return None
        local=dt.astimezone(JST)
        return local.date().isoformat() if 1970<=local.year<=2100 else None
    except (ValueError, OverflowError): return None

def percent(n,d):
    return round(100*n/d,2) if d else None

def ordered(c):
    return sorted(c, key=lambda x:(-c[x],str(x)))

def kbps(v):
    if v is None: return BLANK
    return v//1000 if v%1000==0 else v/1000

# Dashboard contains aggregates only. No playback IDs, IPs, host/device names,
# coordinates, item URIs, or arbitrary raw strings are retained or exported.
QUALITY_SOURCE = "AudioFileSelection"
SETTINGS_SOURCE = "AudioStreamingSettingsReport"
ROUTE_SOURCE = "AudioRouteSegmentEnd"
CONNECTION_SOURCE = "ConnectionInfo"
DOWNLOAD_SOURCE = "Download"
TRANSFER_SOURCE = "ConnectTransferResult"
NET_FIELDS = (("message_bytes_from_ethernet", "有線LAN"),
              ("message_bytes_from_wifi", "Wi-Fi"),
              ("message_bytes_from_carrier", "携帯回線"),
              ("message_bytes_from_unknown", "回線種別不明"))
TRANSFER_TYPES = {"computer":"コンピューター","cast_video":"動画キャスト","speaker":"スピーカー",
                  "tv":"テレビ","smartphone":"スマートフォン","tablet":"タブレット",
                  "game_console":"ゲーム機","receiver":"レシーバー"}
ROUTE_REASON = {"start_playback":"再生開始","end_song":"曲終了","route_change":"経路変更",
                "car_connection_type_change":"車載接続種別変更"}
IOS_REASON = {"default":"既定の理由","routeDisconnected":"出力経路の切断"}
TIMEOUT_SIGNAL = {"stuck":"停止検出","slow":"遅延検出","stuck_timeout":"停止タイムアウト",
                  "slow_timeout":"遅延タイムアウト","recovered":"復帰信号"}
GAP_STATES = ("希望値と一致","希望値より高い","希望値より低い",BLANK)


def rate_label(v):
    return str(kbps(v))+" kb/s" if v is not None else BLANK

def rate_order(values):
    return sorted(values,key=lambda v:(v is None,v or 0))

def preference(v):
    # Supplied dictionary: -1 = no bitrate selected, 0 = automatic policy.
    if type(v) is int:
        if v==-1: return "指定なし (-1)"
        if v==0: return "自動 (0)"
        if bitrate(v) is not None: return rate_label(v)
    return BLANK

def enum_bool(v,yes,no):
    return yes if v is True else no if v is False else BLANK

def date_range(days):
    return dict(first=min(days) if days else None,last=max(days) if days else None)

def time_bucket(d,grain):
    if grain=="day": return d
    if grain=="month": return d[:7]
    day=datetime.strptime(d,"%Y-%m-%d").date()
    try: return (day-timedelta(days=day.weekday())).isoformat()
    except OverflowError: return d

def period_labels(by_period,grain):
    # Fill real calendar gaps with zero observations/null shares. Avoid pathological
    # allocations for unrelated/corrupt centuries-long exports.
    labels=sorted(by_period)
    if not labels: return labels,True
    fmt="%Y-%m" if grain=="month" else "%Y-%m-%d"
    try: first,last=(datetime.strptime(x,fmt).date() for x in (labels[0],labels[-1]))
    except ValueError: return labels,False
    if (last-first).days>3660: return labels,False
    full=[]
    day=first
    while True:
        full.append(day.strftime(fmt))
        if day>=last: break
        if grain=="month":
            day=day.replace(year=day.year+(day.month==12),month=1 if day.month==12 else day.month+1)
        else:
            day+=timedelta(days=7 if grain=="week" else 1)
    return full,True

MAX_RATE_VARIANTS = 128
MAX_OBSERVED_DAYS = 4000
MAX_CHART_CELLS = 120000


class TechnicalLimitError(ValueError):
    """Fixed message for a rejected, excessively complex technical export."""


def limit():
    raise TechnicalLimitError("技術ログの音質値の種類・観測日数・表の規模が安全上の上限を超えています。技術ログを外して他のZIPのみを新規分析できます。既存データは変更しません。")


def cell_budget(labels,cats):
    if len(labels) * max(1,len(cats)) > MAX_CHART_CELLS:
        limit()


class DashboardBuilder:
    def __init__(self):
        self.selected, self.target = Counter(), Counter()
        self.rate_variants=set()
        self.quality_os, self.gap_os = defaultdict(Counter), defaultdict(Counter)
        self.quality_day = defaultdict(Counter)
        self.settings_os, self.prefs_os = defaultdict(Counter), defaultdict(Counter)
        self.routes_os, self.conn_os = defaultdict(Counter), defaultdict(Counter)
        self.route_reasons, self.route_changes = Counter(),Counter()
        self.conn_ipv6 = defaultdict(Counter)
        self.download_net = defaultdict(Counter)
        self.download_bytes, self.download_valid = Counter(),Counter()
        self.transfer, self.transfer_local = defaultdict(Counter),defaultdict(Counter)
        self.interruptions, self.timeout = Counter(),Counter()
        self.charts, self.insights = [],[]

    def add(self,name,r,d,os):
        fields=("message_bitrate","message_target_bitrate") if name==QUALITY_SOURCE else (
            "message_play_bitrate_wifi","message_play_bitrate_cellular",
            "message_user_selected_play_bitrate_wifi","message_user_selected_play_bitrate_cellular"
        ) if name==SETTINGS_SOURCE else ("message_bitrate",) if name==DOWNLOAD_SOURCE else ()
        for key in fields:
            v=bitrate(r.get(key))
            if v is not None:
                self.rate_variants.add(v)
                if len(self.rate_variants)>MAX_RATE_VARIANTS:
                    limit()
        if name==QUALITY_SOURCE:
            v=bitrate(r.get("message_bitrate"))
            t=bitrate(r.get("message_target_bitrate"))
            self.selected[v]+=1
            self.target[t]+=1
            self.quality_os[os][v]+=1
            gap=BLANK if None in (v,t) else GAP_STATES[0] if v==t else GAP_STATES[1] if v>t else GAP_STATES[2]
            self.gap_os[os][gap]+=1
            if d: self.quality_day[d][v]+=1
        elif name==SETTINGS_SOURCE:
            for suf,net in (("wifi","Wi-Fi"),("cellular","携帯回線")):
                group=f"{os} / {net}"
                self.settings_os[group][bitrate(r.get("message_play_bitrate_"+suf))]+=1
                self.prefs_os[group][preference(r.get("message_user_selected_play_bitrate_"+suf))]+=1
        elif name==ROUTE_SOURCE:
            cur=label(r.get("message_current_route_type"),ROUTE)
            self.routes_os[os][cur]+=1
            self.route_reasons[os,label(r.get("message_reason"),ROUTE_REASON)]+=1
            if r.get("message_reason")=="route_change":
                prev=label(r.get("message_previous_route_type"),ROUTE)
                self.route_changes[os,prev,cur]+=1
        elif name==CONNECTION_SOURCE:
            net=label(r.get("message_reachability_type"),NETWORK)
            self.conn_os[os][net]+=1
            self.conn_ipv6[os][enum_bool(r.get("message_ipv6_failed"),"IPv6試行で失敗","失敗フラグなし")]+=1
        elif name==DOWNLOAD_SOURCE:
            v=bitrate(r.get("message_bitrate"))
            vals=[uint(r.get(k)) for k,_ in NET_FIELDS]
            pos=[net for val,(_,net) in zip(vals,NET_FIELDS) if val is not None and val>0]
            # Exclusive row groups. No bytes are inferred or assigned by timestamp.
            if None in vals: group="回線情報が不完全"
            elif len(pos)>1: group="複数回線の記録"
            elif pos: group=pos[0]
            else: group="回線別取得0バイト"
            self.download_net[group][v]+=1
            # Byte totals are directly attributed to each field, including mixed rows.
            # The same event may contribute bytes to more than one network.
            for val,(_,net) in zip(vals,NET_FIELDS):
                if val is not None:
                    self.download_bytes[net,v]+=val
                    self.download_valid[net,v]+=1
        elif name==TRANSFER_SOURCE:
            target=label(r.get("message_device_type"),TRANSFER_TYPES)
            self.transfer[target][label(r.get("message_result"),RESULT)]+=1
            self.transfer_local[target][enum_bool(r.get("message_target_device_is_local"),"同一ローカルネットワーク","ローカル外")]+=1
        elif name=="IosAudioSessionInterruption":
            typ=r.get("message_interruption_type")
            if typ=="began":
                self.interruptions["中断開始",label(r.get("message_reason"),IOS_REASON)]+=1
            elif typ=="ended":
                self.interruptions["中断終了",enum_bool(r.get("message_should_resume"),"再開可能フラグあり","再開可能フラグなし")]+=1
            else:
                self.interruptions["種別不明",BLANK]+=1
        elif name=="DeadEndsPlaybackTimeoutEvent":
            self.timeout[label(r.get("message_signal"),TIMEOUT_SIGNAL)]+=1

    def chart(self,id,group,title,note,kind,unit,denominator,labels,series,totals,days,section,**extra):
        self.charts.append(dict(id=id,group=group,title=title,note=note,kind=kind,unit=unit,
            denominator=denominator,labels=labels,series=series,totals=totals,
            range=date_range(days),section=section,**extra))

    def stacked(self,id,group,title,note,denominator,matrix,labels,cats,days,section,render=str,**extra):
        totals=[sum(matrix.get(k,{}).values()) for k in labels]
        series=[]
        for c in cats:
            vals=[matrix.get(k,{}).get(c,0) for k in labels]
            series.append(dict(label=render(c),counts=vals,values=[percent(n,t) for n,t in zip(vals,totals)]))
        self.chart(id,group,title,note,"stacked","%",denominator,labels,series,totals,days,section,**extra)

    def matrix(self,sec,id,group,title,note,denominator,matrix,days,cats=None,render=str,labels=None,**extra):
        if labels is None: labels=sorted(matrix)
        if cats is None: cats=sorted({c for vals in matrix.values() for c in vals})
        cell_budget(labels,cats)
        totals=[sum(matrix.get(k,{}).values()) for k in labels]
        sec(title,note,[denominator.split("（")[0]+"の分類","全報告 (件)"]+[render(c)+" (件)" for c in cats],
            [[k,n]+[matrix.get(k,{}).get(c,0) for c in cats] for k,n in zip(labels,totals)])
        self.stacked(id,group,title,note,denominator,matrix,labels,cats,days,title,render=render,**extra)

    def finish(self,sec,counts,dates,lat,outcomes,all_days):
        quality_days=dates[QUALITY_SOURCE]
        rate_note="音源ファイルのビットレート（1 kb/s=1,000 bit/s）。コーデック、Lossless、聴感品質、再生時間、通信速度は断定できません。"
        if self.selected:
            rates=rate_order(set(self.selected)|set(self.target))
            title="選択したファイルと希望ビットレート"
            note="AudioFileSelection の同じ行のファイル値と希望値を別系列で比較。未記録・非正値・範囲外（10億bit/s超）を欠測扱い。1行は1選択イベントで再生回数とは限りません。"+rate_note
            total=sum(self.selected.values())
            sec(title,note,["ビットレート (kb/s)","ファイル選択 (件)","希望値 (件)","全選択のファイル比 (%)","全選択の希望値比 (%)"],
                [[kbps(k),self.selected[k],self.target[k],percent(self.selected[k],total),percent(self.target[k],total)] for k in rates])
            labels=[rate_label(k) for k in rates]
            self.chart("bitrate_distribution","音質",title,note,"bar","件","各系列の全選択報告（欠測を含む）",labels,
                [dict(label="選択ファイル",values=[self.selected[k] for k in rates]),dict(label="希望値",values=[self.target[k] for k in rates])],
                [total]*len(labels),quality_days,title)
            os_note="OSごとの全選択件数に対するビットレート分布。OSは端末の個体ではありません。"+rate_note
            self.matrix(sec,"bitrate_os","音質","OS別の選択ビットレート",os_note,"各OSの全選択報告（欠測を含む）",self.quality_os,quality_days,
                cats=rate_order(self.selected),render=rate_label)
            note="各OSの選択イベントのうち、希望値と選択ファイル値が一致/上回る/下回る/比較不能。判定は1行の2フィールドのみ。希望値より低い場合も原因・可聴品質は断定しません。"
            self.matrix(sec,"bitrate_target","音質","OS別の希望値との一致状況",note,"各OSの全選択報告（比較不能を含む）",self.gap_os,quality_days,cats=GAP_STATES)
            known={k:n for k,n in self.selected.items() if k is not None}
            if known:
                k=ordered(known)[0]
                self.insights.append(dict(label="最も選ばれたビットレート",value=rate_label(k),
                    detail=f"全{total:,}件中{known[k]:,}件（{percent(known[k],total):.1f}%）、値の欠測・無効{self.selected[None]:,}件。"))
            same=sum(c[GAP_STATES[0]] for c in self.gap_os.values())
            valid=total-sum(c[BLANK] for c in self.gap_os.values())
            if valid:
                self.insights.append(dict(label="選択ファイルと希望値",value=f"{percent(same,valid):.1f}% 一致",
                    detail=f"両方の値を確認できた{valid:,}件中{same:,}件。比較不能{total-valid:,}件。"))
            missing_time=total-sum(len_ for len_ in quality_days.values())
            for grain,jp in (("day","日"),("week","週"),("month","月")):
                matrix=defaultdict(Counter)
                for d,ct in self.quality_day.items(): matrix[time_bucket(d,grain)].update(ct)
                labels,filled=period_labels(matrix,grain)
                if not labels: continue
                title=f"{jp}別の選択音質の推移"
                note=f"{jp}別の全選択件数を100%として割合表示（欠測値も分母に含む）。JST。週は月曜始まり。日時欠測{missing_time:,}件を期間集計から除外。未観測は0件・割合なし、期間端は部分期間の場合があります。"+rate_note
                if not filled: note+=" 非常に長い期間のため、記録のある期間のみ表示。"
                self.matrix(sec,"bitrate_"+grain,"音質",title,note,f"各{jp}の全選択報告（欠測を含む）",matrix,quality_days,
                    cats=rate_order(self.selected),render=rate_label,labels=labels,grain=grain)
        if self.settings_os:
            note="音質設定報告時点のWi-Fi/携帯回線に対する実効希望値（端末・設定・制約等を考慮）。実ファイル選択や利用回線、設定の継続時間ではありません。1報告に各回線の値があるため回線同士を合算しません。"
            self.matrix(sec,"settings_os","回線別の設定","OS・回線別の実効音質設定",note,"各OS・回線の全設定報告（欠測を含む）",self.settings_os,dates[SETTINGS_SOURCE],
                cats=rate_order({k for c in self.settings_os.values() for k in c}),render=rate_label)
            title="OS・回線別の利用者設定"
            note="同梱データ辞書に基づき -1 は指定なし、0 は自動、正の値は bit/s を kb/s に換算。ユーザーの希望設定であって実際に選ばれたファイルではありません。"
            rows=[]
            for group,c in sorted(self.prefs_os.items()):
                rows.extend([group,k,n,percent(n,sum(c.values()))] for k,n in sorted(c.items()))
            sec(title,note,["OSと回線","設定モード/値","報告 (件)","分類内比 (%)"],rows)
        if self.download_net:
            note="Downloadの同一行のファイルビットレートと回線別取得量を利用。どの回線のbytesが正かで各行を一度だけ分類（2種以上は複数、全項目0は回線別取得0、フィールド不足は不完全）。先読み・部分取得・再読込も含み、聴取時の音質や利用時間の比率にはなりません。"
            self.matrix(sec,"download_network","接続と出力","取得時の回線分類とファイルビットレート",note,"各回線分類の全Download報告（欠測を含む）",self.download_net,dates[DOWNLOAD_SOURCE],
                cats=rate_order({k for c in self.download_net.values() for k in c}),render=rate_label)
            rows=[]
            rates=rate_order({k for c in self.download_net.values() for k in c})
            cell_budget(NET_FIELDS,rates)
            for net in [name for _,name in NET_FIELDS]:
                for rate in rates:
                    valid=self.download_valid[net,rate]
                    n=sum(c[rate] for c in self.download_net.values())
                    b=self.download_bytes[net,rate]
                    rows.append([net,kbps(rate),b if valid else None,b/10**9 if valid else None,valid,n-valid])
            title="回線別・ファイル音質別の取得バイト数"
            note="Download の各ネットワークの bytes をフィールド値から直接合計（1 GB=10億バイト）。複数回線行は各フィールドの実バイトを個々に配分し、回線別件数とは異なります。0と欠測を区別。通信全体・料金・聴取音質ではありません。"
            sec(title,note,["回線","ビットレート (kb/s)","取得 (byte)","取得 (GB)","有効 (件)","欠測 (件)"],rows)
            labels=[net for _,net in NET_FIELDS]
            valid=[sum(self.download_valid[net,r] for r in rates) for net in labels]
            vals=[sum(self.download_bytes[net,r] for r in rates) for net in labels]
            self.chart("download_bytes","接続と出力","回線別の取得バイト総量",note,"bar","GB","各回線bytesの有効記録（0バイトを含む）",labels,
                [dict(label="取得量",values=[x/10**9 if n else None for x,n in zip(vals,valid)])],valid,dates[DOWNLOAD_SOURCE],title)
        if self.routes_os:
            note="AudioRouteSegmentEnd の現在の出力種別×OS。再生開始・曲終了・経路変更等の報告。出力の回数・機器の台数・滞在時間ではありません。ネットワーク接続やビットレート選択とは結合していません。"
            self.matrix(sec,"output_os","接続と出力","OS別の音声出力経路",note,"各OSの全出力経路報告（欠測を含む）",self.routes_os,dates[ROUTE_SOURCE])
            sec("出力経路を報告したきっかけ","同じ AudioRouteSegmentEnd 内の reason を分類。再生開始・曲終了を合計して再生回数にしないでください。",
                ["OS","理由","件数"],[[o,k,n] for (o,k),n in sorted(self.route_reasons.items())])
            if self.route_changes:
                sec("実際に報告された出力経路の切替","route_change 行の前の経路種別と現在の経路種別のみ。接続機器名・個体IDは表示しません。切替中の音途切れは断定できません。",
                    ["OS","前の経路","新しい経路","切替の報告 (件)"],[[o,p,c,n] for (o,p,c),n in sorted(self.route_changes.items(),key=lambda p:(-p[1],p[0]))])
        if self.conn_os:
            note="ConnectionInfo の Spotify サーバー接続に用いたチャネル。none/unknown/欠測を別扱い。接続成功率や利用時間ではなく報告分布です。音声出力先とは別観測で、サーバー名/IP/場所は使用しません。"
            self.matrix(sec,"connection_os","接続と出力","OS別のSpotifyサーバー接続種別",note,"各OSの全接続報告（欠測を含む）",self.conn_os,dates[CONNECTION_SOURCE])
            sec("IPv6 の失敗フラグ","IPv6を試して失敗した場合に true。false は全接続の成功やIPv6試行を保証しません。IPv6試行数の完全な分母がないため成功率を算出しません。",
                ["OS","フラグ","報告 (件)","OS内の全報告比 (%)"],
                [[o,k,n,percent(n,sum(c.values()))] for o,c in sorted(self.conn_ipv6.items()) for k,n in sorted(c.items())])
        if self.transfer:
            note="ConnectTransferResult の転送先の種別×結果。記録に含まれる結果の割合で全試行を保証しません。実際に音が鳴ったことや端末台数は判定できません。"
            self.matrix(sec,"transfer_target","接続と出力","Spotify Connect の再生引き継ぎ先",note,"各転送先種別の全結果報告（欠測を含む）",self.transfer,dates[TRANSFER_SOURCE])
            sec("引き継ぎ先とローカル接続","ConnectTransferResult のローカルネットワーク判定と転送先種別を集計。非ローカルは場所や距離を意味しません。",
                ["転送先の種別","同一ネットワークか","報告 (件)","種別内比 (%)"],
                [[k,s,n,percent(n,sum(c.values()))] for k,c in sorted(self.transfer_local.items()) for s,n in sorted(c.items())])
            ok=sum(c["成功"] for c in self.transfer.values())
            total=sum(sum(c.values()) for c in self.transfer.values())
            self.insights.append(dict(label="再生引き継ぎ結果",value=f"{ok:,}/{total:,} 件 成功",detail="Connectの記録に限定。接続可能性や音が出たことの保証ではありません。"))
        latencydefs=(("Download","CDN 応答開始"),("AudioResolve","音源情報照会"),("ConnectTransferResult","引き継ぎ処理"))
        validlat=[(n,title,sorted(lat[n])) for n,title in latencydefs if counts[n]]
        if validlat:
            labels=[title for name,title,vs in validlat]
            note="辞書の異なる処理時間をそれぞれ表示。ms。負値/欠測は除外。中央値と95%点（順位切上げ）です。タップから実際に音が鳴るまでの時間ではありません。"
            self.chart("latency","運用品質","処理時間の中央値と95%点",note,"bar","ms","各処理の有効な時間報告",labels,
                [dict(label="中央値",values=[median(vs) if vs else None for _,_,vs in validlat]),
                 dict(label="95%点",values=[vs[ceil(.95*len(vs))-1] if vs else None for _,_,vs in validlat])],
                [len(vs) for _,_,vs in validlat],{d for n,_,_ in validlat for d in dates[n]},"応答にどれくらいかかったか")
        diag=[("PlaybackError","再生エラー"),("PlaybackRetry","再試行"),("Stutter","音声バッファ不足"),("TrackStuck","再生位置停止"),("AdvanceStuck","次曲移行停止"),
              ("DeadEndsPlaybackTimeoutEvent","遅延・停止・復帰信号"),("IosAudioSessionInterruption","iOS中断報告")]
        present=[(k,s) for k,s in diag if counts[k]]
        if present:
            title="不調の信号を種類別に確認"
            note="ログ種別ごとの件数で収録条件・期間が異なります（観測範囲表参照）。相互に重複・復帰信号や中断終了も含むため、合計や失敗率は算出しません。未収録は発生ゼロを意味しません。"
            sec(title,note,["ログ","意味","報告 (件)","初日 (JST)","最終日 (JST)"],[[k,s,counts[k],date_range(dates[k])["first"],date_range(dates[k])["last"]] for k,s in present])
            self.chart("errors","運用品質",title,note,"bar","件","各ログ固有の報告件数",[s for k,s in present],
                [dict(label="報告件数",values=[counts[k] for k,s in present])],[counts[k] for k,s in present],{d for k,s in present for d in dates[k]},title)
        if self.interruptions:
            sec("iOS 音声セッションの中断と終了","開始理由と終了時の再開可能フラグを別々に集計。開始と終了は対応付けていません。再開可能でも実際に再開したとは限りません。",
                ["イベント","内容","報告 (件)"],[[k,s,n] for (k,s),n in sorted(self.interruptions.items())])
        if self.timeout:
            sec("プレイヤーの遅延・タイムアウト・復帰信号","DeadEndsPlaybackTimeoutEvent の signal。1回の不具合で複数のイベントを記録する可能性があるので件数を再生失敗に換算しません。",
                ["信号","報告 (件)"],[[k,self.timeout[k]] for k in ordered(self.timeout)])
        return dict(range=date_range(all_days),charts=self.charts,insights=self.insights)


def build(root:Path, inventory=None)->dict:
    folder = Path(root)/"Spotify Technical Log Information"
    cards,sections,warnings=[],[],[]
    def sec(title,note,columns,rows):
        sections.append(dict(title=title,note=note,columns=columns,rows=rows))
    def card(label,value,detail):
        cards.append(dict(label=label,value=value,detail=detail))
    dashboard = dict(range=dict(first=None,last=None), charts=[], insights=[])
    dash=DashboardBuilder()
    def result(): return dict(sections=sections,cards=cards,warnings=warnings,dashboard=dashboard)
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
                if d:
                    if d not in dates[name] and len(dates[name])>=MAX_OBSERVED_DAYS:limit()
                    dates[name][d]+=1
                os=label(r.get("context_os_name"),OS)
                dash.add(name,r,d,os)
                if name=="AudioFileSelection":
                    v=bitrate(r.get("message_bitrate")); target=bitrate(r.get("message_target_bitrate"))
                    quality[v]+=1;qualityos[v,os]+=1;qualitymonth[d[:7] if d else BLANK][v]+=1
                    strategies[label(r.get("message_strategy_name"),STRATEGY)]+=1
                    gap[BLANK if None in (v,target) else ("希望値と一致" if v==target else "希望値より高い" if v>target else "希望値より低い")]+=1
                elif name=="AudioStreamingSettingsReport":
                    for key,side in (("message_play_bitrate_wifi","Wi-Fi"),("message_play_bitrate_cellular","携帯回線")):
                        # Effective rate is distinct from the preference sentinel -1 and automatic 0.
                        v=bitrate(r.get(key))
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
        cell_budget(qualitymonth,rates)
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
            [[grp,what,bytesums[key]/10**9 if bytevalid[key] else None,bytevalid[key],counts["Download"]-bytevalid[key]] for key,grp,what in BKEYS])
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
    dashboard = dash.finish(sec,counts,dates,lat,outcomes,{d for c in dates.values() for d in c})
    sec("技術ログ全体の構成と集計対象", "このフォルダー内の全 JSON をファイル名だけで分類（数値サフィックスの分割ファイルは同一種別）。1種1分類。意味は同梱の辞書PDFの説明に沿って確認。対象外のログ内容はこの技術集計では開きません。",
        ["分類","種別数","ファイル数","内容の概要・集計対象外の理由"],inventory_rows(inventory if inventory is not None else filenames, inventory is not None))
    return result()

