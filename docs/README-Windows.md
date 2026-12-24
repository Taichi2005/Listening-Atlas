# Listening Atlas 2.5 — Windows x64

Spotifyの3種類のエクスポートデータを、端末内で分析するアプリです。

## 使い方

1. このZIPをすべて解凍します。
2. Windows x64、.NET Framework 4.5以降、Microsoft Edgeが必要です。また、Microsoft Visual C++ Redistributable x64（14.51.36247.0以降）が未導入なら [Microsoft公式最新版](https://learn.microsoft.com/ja-jp/cpp/windows/latest-supported-vc-redist) をインストールしてください。CPython 3.13.17は同梱済みです。
3. **Listening Atlas.exe** を開き、「ZIPを選択…」で同じSpotifyアカウントのZIPを1〜3本選びます。ZIPの解凍は不要です。
4. 同じアカウントのデータであることを確認し、「新規プロファイルにインポート」を押します。

### Spotifyからデータを取得する

[Spotify アカウントのプライバシー](https://www.spotify.com/account/privacy/) からデータのダウンロードを申請できます。

- **Spotify Account Data**：通常（直近約1年）の履歴、保存ライブラリ、プレイリスト、Wrapped
- **Spotify Extended Streaming History**：アカウント登録時からの提供対象の長期履歴。全期間分析にはこれを選択します
- **Spotify Technical Log Information**：技術イベントや推薦の記録

準備に数日〜数週間かかる場合があります。長期履歴は[Spotifyスタッフの案内](https://community.spotify.com/t5/Your-Library/Historical-listening/m-p/7169394/highlight/true)では30日が目安です。完了日の保証ではありませんので、申請画面と受信メールをご確認ください。

[Spotify公式のデータ説明（日本語）](https://support.spotify.com/jp/article/understanding-your-data/) ／ [英語版（通常履歴と長期履歴の期間の区別）](https://support.spotify.com/us/article/understanding-your-data/)

## 読み方

- 長期履歴がある場合、曲ランキング・聴取時間は長期の音楽記録のみ。通常履歴の重複は加算しません。長期範囲外の通常履歴も別資料として表示し、同じ分精度の境界を除外します。
- 日付・時間帯は日本時間（JST）。主要履歴の実際の最初・最後の日時と年ごとの絞り込みを表示します。
- 長期は記録の曲URIで同名異版を区別し、URI未確認の曲は検索リンクと明示します。
- スキップ等は観測フラグのある有効音楽行（0msを含む）の比率です。完走率、好き嫌いとは異なります。
- 動画、ポッドキャスト、オーディオブック、分類不能の行を音楽聴取時間に足しません。推薦と実際の再生、技術ログも別の指標です。
- Wrappedの名称がない概念IDは、同一IDの名称に根拠がある場合だけ補完します。曲やジャンルを推測で作りません。

## 安全性・保存

元のZIPは変更せず、分析対象だけを一時処理します。長期のIPアドレス・国・アカウント識別情報・ユーザーエージェントなどをレポートに収録しません。個人レポートはLocalAppData内の独立したプロファイルへ保存し、配布物には含めません。レポートに含まれる曲名・集計値は個人情報として扱ってください。

インポート時の上限：ZIP1本8GiB、全8192項目、1分析JSON96MiB、通常＋技術JSON192MiB、長期JSON256MiB、構造要素は1ファイル300万・通常＋技術1000万・長期1500万、1MiB超の圧縮率500倍。安全上の制約で処理できないファイルは拒否し、既存プロファイルは維持します。

長期Audioファイルは Streaming_History_Audio_YYYY[-YYYY][_N].json に対応します。単一音楽行は0ms〜24時間、1970〜2100年の有効日時が対象です。同一内容の重複分割だけを除外し、同時刻の正当な個別再生は保持します。

Spotifyへの曲ページ・検索リンクは明示クリック時のみ。検索すると曲名とアーティスト名がSpotifyに送られます。アプリは音源の取得や再生を行いません。

## バージョンと第三者ライセンス

[Listening Atlas v2.5 リリース](https://github.com/Taichi2005/Listening-Atlas/releases/tag/v2.5)
（アクセス権のあるGitHubアカウントが必要です）

この配布に含むCPythonと第三者コンポーネントについては THIRD_PARTY_NOTICES.md、third-party-notices/、runtime/LICENSE.txt を確認してください。第三者ライセンスはアプリ本体のライセンスを定めるものではありません。
