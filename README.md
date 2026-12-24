<p align="center">
  <img src="docs/assets/atlas-banner.svg" alt="Listening Atlas — Personal Music Study" width="960">
</p>

<h1 align="center">Listening Atlas</h1>

<p align="center">
  <strong>いつも聴いている音楽を、データからもう一度発見する。</strong><br>
  Spotify の通常・長期ストリーミング履歴と技術ログを、端末内で分析する Windows 向けダッシュボード。
</p>

<p align="center">
  <a href="https://github.com/Taichi2005/Listening-Atlas/releases/download/v2.5/Listening-Atlas-2.5-Windows-x64.zip"><strong>⬇ Windows x64 版をダウンロード（v2.5）</strong></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/Taichi2005/Listening-Atlas/releases/tag/v2.5">リリースノート・SHA-256</a>
</p>

<p align="center">
  Windows x64 · ローカル分析 · Python の追加導入不要<br>
  <sub>Microsoft Edge、.NET Framework 4.5 以降、Microsoft Visual C++ Redistributable x64 が必要です。</sub>
</p>

<img src="docs/assets/overview.png" alt="ダークテーマの聴取概要：聴取時間、履歴数、曲数、日数とお気に入り曲" width="100%">

<p align="center"><sub>実際のアプリ画面。すべての画面例は合成サンプルを使用し、個人データは含みません。</sub></p>

## できること

| ワークスペース | 内容 |
| :--- | :--- |
| **概要** | 総聴取時間、聴取日数、よく聴いた曲、年別・月別の変化、観測された再生傾向 |
| **曲ランキング** | 期間・年と曲名・アーティストで絞り込み。聴取時間、履歴件数、30秒以上の記録、再聴日数、保存曲を比較 |
| **嗜好・ジャンル** | アーティストの傾向、年別 Wrapped のジャンル順位、Daylist の選曲理由 |
| **レコメンド** | Daylist・DJ・Release Radar の推薦枠、保存曲や技術ログ上の再生記録との一致 |
| **技術ログ** | 選択された音質、端末、音声出力、接続、再生エラーなどの記録。分母・単位・期間も確認 |
| **資料と定義** | 集計に使ったファイル、対象範囲、指標の意味、未収録や不明な情報の説明 |

<table>
  <tr>
    <td width="50%"><img src="docs/assets/ranking.png" alt="ライトテーマの曲ランキング"></td>
    <td width="50%"><img src="docs/assets/technical.png" alt="ダークテーマの技術ログ分析"></td>
  </tr>
  <tr>
    <td align="center"><strong>お気に入りを掘り下げる</strong><br><sub>指標を選び、曲の根拠を確認</sub></td>
    <td align="center"><strong>再生環境を読み解く</strong><br><sub>音質や接続の記録を比較</sub></td>
  </tr>
</table>

- ライト・ダーク・システムテーマに対応。レポートごとの選択を保持。
- 複数のエクスポートを独立したプロファイルとして管理。同じ画面の多重起動を防止。
- 曲名クリックで Spotify の曲ページ、または ID 未確認の場合は明示された検索ページを開けます。自動再生は行いません。

## はじめ方

### 1. アプリを準備

[**Releases の Windows x64 ZIP**](https://github.com/Taichi2005/Listening-Atlas/releases/tag/v2.5) をダウンロードし、ZIP 全体をフォルダーに解凍します。中の **`Listening Atlas.exe`** を起動してください。

| 動作環境 | 要件 |
| :--- | :--- |
| OS | Windows x64 |
| Windows コンポーネント | .NET Framework 4.5 以降、Microsoft Edge |
| Visual C++ | Microsoft Visual C++ Redistributable **x64 14.51.36247.0 以降**（未導入時は [Microsoft 公式最新版](https://learn.microsoft.com/ja-jp/cpp/windows/latest-supported-vc-redist) を導入） |
| Python | CPython 3.13.17 を同梱。追加インストール不要 |

GitHub へのログインと、このリポジトリへのアクセス権がダウンロード時に必要です。アプリで Spotify アカウントにログインする必要はありません。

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
| 音質 | 技術ログに記録された選択ビットレートなど。実効通信速度や体感音質とは異なります。 |

データの種類ごとに収録期間や集計の対象が異なります。実測値が存在しない BPM・キー・ジャンル等を推定で作ることはありません。

## プライバシーと安全性

> **分析は端末内で完結します。ソースとリリースには、実際のユーザーのログ・画像・レポートを含みません。**

- 分析に必要な JSON のみ一時処理し、処理終了時に一時データを削除します。元の ZIP は変更しません。長期ログのIPアドレス・国・ユーザー名・ユーザーエージェント等を集計HTMLへ収録しません。
- ユーザー別の LocalAppData 下に、インストール・プロファイルごとに独立した集計 HTML と設定を保存します。
- 外部 API にデータを送信せず、Spotify ページを開くのは利用者がリンクを押した場合だけです。Spotify の検索リンクを押すと曲名・名義が送信されます。ブラウザー自身の通信は別扱いです。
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

安全上の制限を超えた場合はエラーを表示し、既存プロファイルを変更しません。分析対象外の JSON はファイル名の分類のみ行います。以前のレポートを最新形式で表示したい場合は、元 ZIP を新規インポートしてください。単一音楽行は0ms〜24時間・1970〜2100年の有効日時を対象とし、異常値は推定補完しません。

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

README のサンプル画面は Python の Playwright とローカル Microsoft Edge を使用し、以下で再生成できます。合成データだけを使用し、Spotify 等への通信は行いません。

```powershell
python -B scripts/make_demo.py
```

再配布時は [第三者コンポーネントの通知](THIRD_PARTY_NOTICES.md)、[第三者ライセンス資料](third-party-notices/)、CPython の元の `runtime/LICENSE.txt` を保持してください。第三者のライセンスはアプリ本体のライセンスを定めるものではありません。

</details>

## リリース

| バージョン | 主な変更 |
| :--- | :--- |
| [**v2.5**](https://github.com/Taichi2005/Listening-Atlas/releases/tag/v2.5) | 長期ストリーミング履歴ZIP対応、3種インポート、重複加算防止、年別分析、曲URI、観測された再生行動、JST |
| [v2.4](https://github.com/Taichi2005/Listening-Atlas/releases/tag/v2.4) | 年別 Wrapped と本人提供画面を根拠別に扱うジャンル補完、第三者通知付き Windows x64 配布 |
| v2.3 | ランチャー・同一レポートの多重起動防止、プロファイル分離 |
| v2.2 | 独自アイコン、複数年の Wrapped に対応 |

**v2.5 配布ファイル**: [Listening-Atlas-2.5-Windows-x64.zip](https://github.com/Taichi2005/Listening-Atlas/releases/download/v2.5/Listening-Atlas-2.5-Windows-x64.zip)

配布ZIPのサイズとSHA-256は [v2.5 リリースノート](https://github.com/Taichi2005/Listening-Atlas/releases/tag/v2.5) で確認できます。Windows x64 と Visual C++ 再頒布可能パッケージの動作要件は前版と同じです。

v2.4は旧2種ZIPに対応した版として、既存Releaseに保存されています。

---

<p align="center">
  <img src="src/atlas-icon.png" width="40" alt="Listening Atlas icon"><br>
  <strong>Listening Atlas</strong> · Personal Music Study<br>
  <sub>Spotify とは独立した、個人向けローカル分析アプリです。</sub>
</p>
