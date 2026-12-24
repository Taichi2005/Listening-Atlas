<p align="center">
  <img src="docs/assets/atlas-banner.svg" alt="Listening Atlas — Personal Music Study" width="960">
</p>

<h1 align="center">Listening Atlas</h1>

<p align="center">
  <strong>いつも聴いている音楽を、データからもう一度発見する。</strong><br>
  Spotify の通常・長期ストリーミング履歴と技術ログを、端末内で分析する Windows 向けダッシュボード。
</p>

<p align="center">
  <a href="https://github.com/Taichi2005/Listening-Atlas/releases/download/v2.8/Listening-Atlas-2.8-Windows-x64.zip"><strong>⬇ Windows x64 版をダウンロード（v2.8）</strong></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/Taichi2005/Listening-Atlas/releases/tag/v2.8">リリースノート・SHA-256</a>
</p>

<p align="center">
  Windows x64 · ローカル分析 · Python の追加導入不要<br>
  <sub>Microsoft Edge、.NET Framework 4.5 以降、Microsoft Visual C++ Redistributable x64 が必要です。</sub>
</p>

<img src="docs/assets/discovery.png" alt="音楽を発掘：5つの発掘モードと根拠つき候補カード、検索、曲名・Webリンク、ローカル印" width="100%">

<p align="center"><sub>実際のアプリ画面。すべての画面例は合成サンプルを使用し、個人データは含みません。</sub></p>

## できること

| ワークスペース | 内容 |
| :--- | :--- |
| **概要** | 総聴取時間、聴取日数、よく聴いた曲、年別・月別の変化、観測された再生傾向 |
| **曲ランキング** | 期間・年と曲名・アーティストで絞り込み。聴取時間、履歴件数、30秒以上の記録、再聴日数、保存曲を比較 |
| **嗜好・ジャンル** | アーティストの傾向、年別 Wrapped のジャンル順位、Daylist の選曲理由 |
| **音楽を発掘** | 長期・通常履歴と推薦・保存を照合。5つの目的別モード、具体的な推薦理由、点数内訳、検索・並べ替え、気になる／保留／除外のローカル管理 |
| **レコメンド** | Daylist・DJ・Release Radar の推薦枠、保存曲や技術ログ上の再生記録との一致 |
| **技術ログ** | 最大14種のグラフ（時系列粒度別を含む）で音質推移（日・週・月）、希望値と選択値、OS・回線ごとの設定、接続・出力経路、取得量、遅延・エラーを比較。根拠表・分母・単位・期間も確認 |
| **資料と定義** | 集計に使ったファイル、対象範囲、指標の意味、未収録や不明な情報の説明 |

<img src="docs/assets/overview.png" alt="聴取の概要と音楽を発掘へのショートカット（合成サンプル）" width="100%">

<table>
  <tr>
    <td width="50%"><img src="docs/assets/ranking.png" alt="ライトテーマの曲ランキング"></td>
    <td width="50%"><img src="docs/assets/technical.png" alt="ダークテーマの技術ログ分析"></td>
  </tr>
  <tr>
    <td align="center"><strong>お気に入りを掘り下げる</strong><br><sub>指標を選び、曲の根拠を確認</sub></td>
    <td align="center"><strong>再生環境を読み解く</strong><br><sub>週別の選択音質・観測分母を確認</sub></td>
  </tr>
</table>

<img src="docs/assets/technical-connections.png" alt="接続と出力：OS別の音声出力経路とSpotifyサーバー接続種別、母数付きのグラフ" width="100%">

<p align="center"><sub>技術グラフも同じ合成サンプル（個人データなし）。音声出力とサーバー接続はそれぞれのログの観測を別に表示しています。</sub></p>

- ライト・ダーク・システムテーマに対応。レポートごとの選択を保持。
- 複数のエクスポートを独立したプロファイルとして管理。同じ画面の多重起動を防止。
- **曲名はSpotifyアプリの曲ページ、隣のWebボタンはHTTPSページへのリンク**です。正規曲IDを確認できない場合はWeb検索のみ。アプリが開けない場合はWebボタンを利用してください。

## 音楽を発掘する（v2.8）

既存レポートHTMLは自動書き換えされません。v2.8の発掘機能を使うには元のZIP（同じ人の3種まで）を新しいプロフィールとして取り込んでください。

**目的から選ぶと、ダウンロード済みの自分のデータに根拠がある候補が並びます。** Spotify の推薦そのものを改変したり、外部のおすすめAPIを使ったりはしません。

| モード | 探すもの |
| :--- | :--- |
| ✧ 新規発掘 | 名前と名義の根拠があり、観測範囲の同じ曲IDや同じ曲名・名義との照合で未記録の候補 |
| ◉ 最近の好みに近い | 同じ未記録候補を、直近30日・90日の名義の聴取記録と推薦との関係で並べ替え |
| ◇ 探索強め | 聴取記録の少ない名義や複数の出典を重視し、発掘の幅を広げる |
| ♡ 保存したまま未記録 | 上記候補のうち、保存一覧またはプレイリストに収録されている曲 |
| ↺ 忘れた名曲 | 既聴の別枠。最後の正の記録から90日以上、正の記録2件以上または保存ありの曲。表示は上位1,000曲まで |

候補を検索・発掘順／推薦イベント数順などに並べ替え、曲名でSpotifyのアプリ用曲ページ、横のWebでHTTPSページを明示的に開けます。カードの優先度は0～100の固定ルール点（確率やジャンルではありません）。名義の偏りを抑える調整もあるため点数の降順そのままとは限りません。「根拠を詳しく見る」で観測事実・点数内訳を確認できます。

<img src="docs/assets/discovery-details.png" alt="発掘候補の詳細：具体的な根拠と観測事実、優先度の点数内訳（合成サンプル）" width="100%">

<p align="center"><sub>匿名合成サンプル。曲名・名義・点数・件数は架空の例です。Spotifyを起動・再生していません。</sub></p>

- **未記録 ≠ 未聴。** Daylist・DJ・Release Radar、保存・プレイリストのIDから候補を作り、長期・通常・技術ログで既存の記録を保守的に確認します。0msや再生時間不明の曲IDも記録ありとして除外し、別表示/分類矛盾のURIは再生と数えず候補から除外します。同名・別ID、名称不足・競合、長期IDの不足は別枠です。曲名・アーティスト・ジャンルを推測補完しません。不明名義の親和性は未観測と表示します。
- **自分だけのリスト。** 気になる・保留・除外はレポート専用のランダムキーを用い、同じレポートのローカルなブラウザー保存領域に記録。再起動後もその保存領域が利用可能なら保持します。別プロフィールや新規インポートには引き継がず、Spotifyのライブラリ・再生履歴を変更しません。保存機能が無効の場合は画面を開いている間だけ有効です。
- **簡易検証。** 十分な日付付き推薦と長期聴取記録がある場合、過去の週境界より前の記録のみで候補を並べ、その後7日（UTC）の30秒以上の初記録を、推薦記録数ベースの比較順と同じ候補母集団で比較します。Top10、評価窓の数・分母、比較値を表示。名称不明IDも含めた当時の順位の代理評価で、現行の名称確認済みモードの精度ではありません。3週・5対象未満、破損等は評価不可。拾えた曲が少ない場合、わずかな差だけで優劣は確定できません。因果や将来の的中は保証しません。
- 発掘機能の安全上限は履歴観測120万行、推薦枠75万、候補ID6万、名称資料30万行。超過時は発掘・評価だけを利用不可にし、他の集計を維持します（ZIP自体の安全上限は別途適用）。

## 技術ログをもっと読みやすく

技術ログタブは4つのグループに分かれています。v2.7では本文幅を活用し、タイルを幅に応じ1〜3列に配置。時系列グラフは約254pxの固定描画高さと読みやすい文字サイズを保ちます。グラフの区分をクリック（またはキーボード選択）すると、選択ポイントの主な値と件数・分母が更新されます。全区分の内訳・定義・データ表・根拠表は必要なときに展開できます。狭い画面ではグラフ内を横スクロールできます。

| グループ | 分かること |
| :--- | :--- |
| 音質 | 実際に選択された音源のビットレートと希望値、OS別分布、日・週・月の推移。時系列の表示範囲は技術ログの日付を基準に変更可能。 |
| 回線別の設定 | Wi-Fi／携帯回線、OSごとの希望設定・実効設定。利用者の指定、指定なし、自動設定を区別。 |
| 接続と出力 | 有線・無線・携帯回線、Bluetooth等の出力経路、同一Download行の回線別取得量、Spotify Connectの引き継ぎ先種別。 |
| 運用品質 | 記録された遅延の中央値・95%点やエラー・タイムアウト・中断などの観測件数。 |

**ビットレートは選択ファイルの値で、実際の音質・コーデック・通信速度とは別です。** 音声出力経路と回線は別イベントの観測であり、ログにない機器名・場所・実際の音の到達先を推定しません。技術ログ内でも期間・分母は異なり、長期聴取履歴への加算はしません。未観測（空白）と実測の0は区別します。

### 曲の開き方

曲IDが確認できた曲は、**曲名そのものがSpotifyアプリへのリンク**です。右横の小さな **Web** ボタンは同じ曲のHTTPSページへのリンクです。PC・ブラウザー・Spotify側の設定によりアプリに引き継がれる場合もあります。画面右上にレポート作成時のWindowsアプリ登録状況を表示します。登録不明・未登録の場合も曲名とWebを区別し、アプリが開けないときはWebを明示的に選べます。旧版の「曲を開く」モードはv2.7以降の新規レポートには適用しません（旧HTMLと旧設定はそのまま保持）。

ブラウザーに外部アプリの起動確認が表示される場合があります。アプリ起動の成功は追跡せず、時間差の自動フォールバックは行いません。Spotifyの曲ページを開いた後の再生操作はSpotifyアプリ内で行ってください。

## はじめ方

### 1. アプリを準備

[**Releases の Windows x64 ZIP**](https://github.com/Taichi2005/Listening-Atlas/releases/tag/v2.8) をダウンロードし、ZIP 全体をフォルダーに解凍します。中の **`Listening Atlas.exe`** を起動してください。

| 動作環境 | 要件 |
| :--- | :--- |
| OS | Windows x64 |
| Windows コンポーネント | .NET Framework 4.5 以降、Microsoft Edge |
| Visual C++ | Microsoft Visual C++ Redistributable **x64 14.51.36247.0 以降**（未導入時は [Microsoft 公式最新版](https://learn.microsoft.com/ja-jp/cpp/windows/latest-supported-vc-redist) を導入） |
| Python | CPython 3.13.17 を同梱。追加インストール不要 |

現行の公開 GitHub リポジトリの Releases から配布ZIPを取得できます。アプリで Spotify アカウントにログインする必要はありません。

### 2. Spotify のデータを取り寄せる

Spotify の [プライバシー設定・データ権利について](https://support.spotify.com/jp/article/data-rights-and-privacy-settings/) を開き、個人データのダウンロードをリクエストします。受信した ZIP は解凍せずに使用できます。<br>
**準備には数日〜数週間程度かかる場合があります。** 長期履歴は [Spotifyスタッフの案内](https://community.spotify.com/t5/Your-Library/Historical-listening/m-p/7169394/highlight/true) では30日が目安です。完了日は保証されないため、申請画面の案内と受信メールをご確認ください。3種類は個別または一括で申請できます。

| エクスポート | 主に分析するもの |
| :--- | :--- |
| **Spotify Account Data**（アカウントデータ） | 通常の直近約1年の聴取履歴、保存ライブラリ・プレイリスト・Wrapped |
| **Spotify Extended Streaming History**（長期ストリーミング履歴） | アカウント登録時からの提供対象の音楽履歴、曲URI、スキップ等の記録。**全期間分析にはこのZIPが必要です。** |
| **Spotify Technical Log Information**（技術ログ情報） | 再生環境・音質・技術イベント・推薦枠 |

[データ申請ページ](https://www.spotify.com/account/privacy/) で取得したい種類を選択してください。各エクスポートの内容は [Spotify 公式のデータ説明（日本語）](https://support.spotify.com/jp/article/understanding-your-data/) および [英語版（通常履歴と長期履歴の期間の区別）](https://support.spotify.com/us/article/understanding-your-data/) を参照してください。

### 3. ZIP をインポート

1. アプリの **「ZIPを選択…」** で、同じアカウントから取得した ZIP を1〜3本選択します（3種類推奨）。
2. 同一アカウントのデータであることを確認し、**「新規プロファイルにインポート」** を押します。
3. 生成されたダッシュボードが開きます。次回は管理画面の一覧からプロファイルを選択できます。

いずれか1種類の ZIP だけでも使用できます。不明・未収録の情報はゼロとして扱わず、異なるアカウントのプロファイルを自動で混合しません。**同一アカウントかどうかはログから完全には検証できないため、ご自身で確認してください。**

## データを読むときのポイント

| 指標 | 読み方 |
| :--- | :--- |
| 聴取時間・履歴件数 | 記録された正の再生時間を集計。30秒以上の履歴や別日に再聴した曲も別の指標で表示します。日付・曜日・時間帯はUTCから日本時間（JST）に換算します。 |
| 長期履歴と通常履歴 | 長期履歴がある場合は主要集計に長期だけを用います。通常履歴の全観測範囲と、長期範囲外と確認できた行は別資料。境界の同一分・重複期間は合算しません。 |
| 曲ID・再生行動 | 長期では記録の曲URIで同名異版を区別。ID未確認は検索リンクとして表示。スキップ・シャッフル等はフラグが観測された音楽行を分母にし、再生0msも観測の母数に含めます。 |
| Wrapped | Spotify の年別順位を表示。元データに名称がない概念 ID は、Daylist の同一 ID に名称が一意に対応する場合のみ補完します。本人提供の公式画面を利用した補完は、年・根拠・対応条件を区別します。 |
| 推薦 | 推薦枠に出た曲と、実際の記録に同じ ID がある曲を区別。推薦が再生の原因だったとは断定しません。 |
| 音質 | 技術ログに記録された選択ビットレートなど。希望値・設定、実効通信速度や体感音質とは異なります。音質の変化は観測件数比であり、聴取時間比とは異なります。 |

データの種類ごとに収録期間や集計の対象が異なります。実測値が存在しない BPM・キー・ジャンル等を推定で作ることはありません。

## プライバシーと安全性

> **分析は端末内で完結します。ソースとリリースには、実際のユーザーのログ・画像・レポートを含みません。**

- 分析に必要な JSON のみ一時処理し、処理終了時に一時データを削除します。元の ZIP は変更しません。長期ログのIPアドレス・国・ユーザー名・ユーザーエージェント等を集計HTMLへ収録しません。
- ユーザー別の LocalAppData 下に、インストール・プロファイルごとに独立した集計 HTML と設定を保存します。
- 外部 API にデータを送信せず、Spotify の曲ページまたは検索ページを開くのは利用者の明示操作時のみです。WindowsのURI登録を読み取るだけで、設定変更・再生操作・音源取得は行いません。検索リンクを押すと曲名と名義がSpotifyに送信されます。ブラウザーやSpotify自身の通信は別扱いです。
- レポートには個人的な音楽嗜好が含まれます。共有や Git への登録を避けてください。

<details>
<summary><strong>対応 ZIP と安全のための上限</strong></summary>

Spotify のアカウントデータ・長期ストリーミング履歴・技術ログの対応 JSON 形式（大小文字、数値分割、Unicode ZIP 名、上位フォルダーに対応）が対象です。長期履歴では Streaming_History_Audio_YYYY[-YYYY][_N].json を分析し、動画（Video）は内容を読み取らず、ポッドキャスト・オーディオブック・分類できない行は音楽ランキングには含めません。未知形式、同種 ZIP の重複、破損・不正パス等は拒否する場合があります。

| 制限 | 上限 |
| :--- | :--- |
| ZIP サイズ | 1本あたり 8 GiB |
| 項目数 | 合計 8,192 |
| 分析対象の展開 JSON | 1ファイル 96 MiB、通常＋技術計 192 MiB、長期計 256 MiB |
| 圧縮率 | 1 MiB 超の場合 500 倍 |
| JSON 構造 | 1ファイル 300万、通常＋技術計 1,000万、長期計 1,500万構造要素まで |
| 技術ログの集計規模 | 音質の正の値128種類、各ログ4,000観測日、1集計表120,000セル |

安全上の制限を超えた場合はエラーを表示し、既存プロファイルを変更しません。技術ログのみが集計上限を超える場合は、技術ログZIPを外した2種類を新規インポートできます。分析対象外の JSON はファイル名の分類のみ行います。以前のレポートを最新形式で表示したい場合は、元 ZIP を新規インポートしてください。単一音楽行は0ms〜24時間・1970〜2100年の有効日時を対象とし、異常値は推定補完しません。

</details>

## リポジトリ構成

```text
Listening-Atlas/
├── src/                    # ランチャー、集計、ダッシュボード、アイコン
├── scripts/                # Windowsビルド、ランタイム準備、デモ画像生成
├── tests/                  # 匿名合成データによるテスト
├── docs/                   # Windows版説明・バナー・合成サンプル画面
├── third-party-notices/    # 第三者コンポーネントのライセンス・通知
├── THIRD_PARTY_NOTICES.md
└── README.md
```

実行用パッケージは [Releases](https://github.com/Taichi2005/Listening-Atlas/releases) にまとめています。本リポジトリの通常ソースツリーに、配布 ZIP やランタイム本体は含めていません。ZIP内の説明書は [Windows版の説明](docs/README-Windows.md) です。

<details>
<summary><strong>開発・ビルド手順（Windows x64）</strong></summary>

公式 CPython **3.13.17 x64**、.NET Framework の C# コンパイラ、Microsoft Edge、上記の Visual C++ ランタイムを準備します。

リポジトリ直下の PowerShell で実行します。

```powershell
python -B -m unittest discover -s tests
python -B scripts/bundle_runtime.py
.\scripts\build_windows.cmd
& '.\src\Listening Atlas.exe'
```

ランタイム生成はインストール済み CPython から対象ファイルをコピーするだけで、自動ダウンロードは行いません。既存のランタイムがある場合は停止します。

README のサンプル画面と5画面幅（2048/1320/850/635/375px）・2テーマのUI検証は Python の Playwright とローカル Microsoft Edge を使用します。合成データ・モックのアプリ登録判定だけを使用し、Spotifyへの通信・曲リンク実起動・再生は行いません。

```powershell
python -B scripts/make_demo.py
python -B scripts/qa_ui.py
python -B scripts/qa_discovery.py
python -B scripts/qa_discovery_scale.py
```

再配布時は [第三者コンポーネントの通知](THIRD_PARTY_NOTICES.md)、[第三者ライセンス資料](third-party-notices/)、CPython の元の `runtime/LICENSE.txt` を保持してください。第三者のライセンスはアプリ本体のライセンスを定めるものではありません。

</details>

## リリース

| バージョン | 主な変更 |
| :--- | :--- |
| [**v2.8**](https://github.com/Taichi2005/Listening-Atlas/releases/tag/v2.8) | 音楽を発掘・5モード・説明付き固定ルール・別録音/未知の分離・ローカルリスト・過去時点の代理評価 |
| [v2.7](https://github.com/Taichi2005/Listening-Atlas/releases/tag/v2.7) | 固定高の技術グラフ、広幅に対応した密度の高いタイル、内訳・根拠表の折り畳み、曲名=アプリ／隣Webの固定リンク |
| [v2.6](https://github.com/Taichi2005/Listening-Atlas/releases/tag/v2.6) | 技術データ最大14グラフ・31根拠表（ログに応じて変動）、日週月の推移、回線・出力、Spotifyアプリ／Webリンクの選択 |
| [v2.5](https://github.com/Taichi2005/Listening-Atlas/releases/tag/v2.5) | 長期ストリーミング履歴ZIP対応、3種インポート、重複加算防止、年別分析、曲URI、観測された再生行動、JST |
| [v2.4](https://github.com/Taichi2005/Listening-Atlas/releases/tag/v2.4) | 年別 Wrapped と利用者がローカルで指定した資料を根拠別に扱うジャンル補完、第三者通知付き Windows x64 配布 |
| v2.3 | ランチャー・同一レポートの多重起動防止、プロファイル分離 |
| v2.2 | 独自アイコン、複数年の Wrapped に対応 |

**v2.8 配布ファイル**: [Listening-Atlas-2.8-Windows-x64.zip](https://github.com/Taichi2005/Listening-Atlas/releases/download/v2.8/Listening-Atlas-2.8-Windows-x64.zip)

配布ZIPのサイズとSHA-256は [v2.8 リリースノート](https://github.com/Taichi2005/Listening-Atlas/releases/tag/v2.8) で確認できます。Windows x64 と Visual C++ 再頒布可能パッケージの動作要件は前版と同じです。

v2.6以前のZIPは従来のReleaseに保存されています。

---

<p align="center">
  <img src="src/atlas-icon.png" width="40" alt="Listening Atlas icon"><br>
  <strong>Listening Atlas</strong> · Personal Music Study<br>
  <sub>Spotify とは独立した、個人向けローカル分析アプリです。</sub>
</p>
