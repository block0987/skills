# skills

調査や開発に使う14件のAgent Skillsを収録しています。各ディレクトリの `SKILL.md` に使い方があり、スクリプトは単体でも実行できます。

## 目的別の一覧

### 調査と資料の読み取り

| Skill | できること | 使用例 |
|---|---|---|
| [adaptive-research](adaptive-research/SKILL.md) | 質問の内容に応じて調べる範囲を決め、判断を左右する点に絞って追加調査します。 | 店の当日受付の確認、料金プランの損益分岐点の計算 |
| [read-public-web](read-public-web/SKILL.md) | Xの公開投稿をIDで照合します。記事の本文を開けない場合は公開版を探し、論文はDOIで照合します。 | 投稿の引用元の追跡、保存済みJSONからの本文の抽出 |
| [inspect-page](inspect-page/SKILL.md) | 保存したHTMLから本文や表を抜き出します。日付の矛盾を調べ、数値のある段落と出典候補を対応付けます。 | 料金表のCSV化、改定前後で期限の記載が変わった箇所の特定 |
| [feed-changes](feed-changes/SKILL.md) | 手元のRSS・Atom・JSON Feedを前回の記録と照合し、新着と改訂を分けます。URLの追跡パラメーターを除いた照合も選べます。 | 複数の配信元で重複した記事をまとめ、未読分をJSONLに保存 |
| [read-documents](read-documents/SKILL.md) | PDFのページやOffice文書の該当箇所を検索します。保存したメールは送信者や件名で絞れます。 | 報告書の数値と表計算ファイルのセルの照合 |
| [memory-search](memory-search/SKILL.md) | ローカルのMarkdownやテキストから日本語の語句を探し、重複をまとめて元の行番号を返します。 | 長い作業記録から特定の仕様を決めた理由を抽出 |

### 開発とデータ分析

| Skill | できること | 使用例 |
|---|---|---|
| [frontend-audit](frontend-audit/SKILL.md) | ソース上の表示ずれの要因を絞ります。画像から余白を測り、座標記録から文字の基準線やレイアウトシフトを調べます。 | 金額と単位のずれ、画像の読み込み後に動いた箇所の特定 |
| [navigate-code](navigate-code/SKILL.md) | リポジトリの検索結果を絞り、Pythonの定義や依存先をたどります。Notebookはセルのソースだけを比較できます。 | 編集した関数を呼び出すテスト候補の抽出 |
| [review-changes](review-changes/SKILL.md) | Gitの差分を小分けにし、追加行の未カバー箇所を特定します。JUnitの失敗やロックファイルも前後で比較できます。 | 以前から失敗していたテストを除いた回帰の調査 |
| [inspect-data](inspect-data/SKILL.md) | CSVやJSONの欠損と型の違いを集計し、一意キーでレコードを突き合わせます。SQLiteの外部キーも調べられます。 | 更新日時の変化を除き、金額が変わった注文だけを集計 |

### VMでの実行と作業の再開

| Skill | できること | 使用例 |
|---|---|---|
| [run-task](run-task/SKILL.md) | VMの空き容量から並列数の目安を求め、実行時間とログ出力を制限します。保存したログの追記部分だけを読めます。 | ビルドを一度実行し、診断コードごとに失敗を集約 |
| [workspace-handoff](workspace-handoff/SKILL.md) | 中断時から変わったファイルを特定します。選んだ成果物をZIPにまとめ、転送後に内容を検証できます。 | 入力変更の検出、アーカイブ内の必要なCSVだけの展開 |
| [lease-queue](lease-queue/SKILL.md) | JSONLの各ジョブに期限付きの実行権を割り当て、ワーカーごとの結果をSQLiteで管理します。 | 中断したジョブの再割り当てと入力順での結果の回収 |
| [schedule-window](schedule-window/SKILL.md) | タイムゾーンをまたぐ勤務時間の重なりを求め、ICSの繰り返し予定や例外日を反映します。 | 東京とロンドンの両方で45分空いている時間帯の検索 |

## 導入と実行

必要なSkillのディレクトリを丸ごと利用先のスキル格納先にコピーします。各Skillは同じディレクトリにある補助モジュールを参照します。旧版から移行する場合は末尾の対応表で旧名を確認してください。履歴DBや作業中のファイルは別の場所に保管します。

以下のコマンドはリポジトリのルートで実行します。Python 3.11以上を推奨します。`adaptive-research` は手順だけで利用できます。

| 追加で必要なもの | 使用する処理 |
|---|---|
| Git | Git差分の解析や追跡ファイルの列挙 |
| ripgrep（`rg`） | `navigate-code` の `windows.py` |
| Popplerの `pdftotext` または `pypdf` | PDFの本文検索 |
| IANAタイムゾーンデータ、繰り返し予定には `python-dateutil` | 予定の展開と空き時間の計算 |
| POSIX環境 | `run-task` のプロセスグループを使う時間制限 |
| Pillow | スクリーンショットの画素計測 |

多くの一覧コマンドは既定で出力を1,800文字に抑えます。続きが必要なときだけ、入力とオプションを変えずに末尾の `--offset` を付けて再実行します。`--budget` の単位は各コマンドの `--help` で確認できます。全件の出力が必要な場合は、対応するコマンドで `--save` に新規ファイルを指定します。

### 表示ずれの調査

VMにブラウザーや自動操作ツールを導入する必要はありません。手元にある資料から実行できる検査を選びます。

| 入力 | 分かること | 判定の限界 |
|---|---|---|
| HTMLとCSS | 画像領域の確保漏れや再レイアウトを起こし得る指定の行番号 | 実際の描画位置とCLSは未計測 |
| スクリーンショット | 単色の背景上にある要素の端と、その間隔 | 字形の下端から文字の基準線は特定不可 |
| 座標を含むJSON | 基準線の差や間隔のばらつき、修正前後の移動量 | 同じ画面幅とスクロール位置で比較 |
| シフトの時刻とスコアを含むJSON | 記録中のCLSと影響を受けた要素 | 動いた要素が原因とは限らず、未対応環境は `n/a` |

```sh
S=frontend-audit/scripts
python3 "$S/audit.py" source site/index.html site/app.css --group
python3 "$S/pixels.py" screen.png --rect 10 80 720 8 --bg ffffff --scale 2 --gap 12
python3 "$S/audit.py" check after.json --before before.json --width 390
python3 "$S/audit.py" check after.json --row '#price' '#unit' --ref '#price'
```

画像の `--rect` には左上の座標と幅・高さを画像上のピクセルで指定します。`--scale 2` は画像の幅がCSS上の幅の2倍の場合です。`--gap 12` は期待する間隔をCSSピクセルで指定します。文字列を検査した結果が `dy=+4px` なら、対象の基準線は参照元より4px下です。

実測データが必要なときは、信頼できる開発用HTMLから計測用のコピーを作れます。

```sh
python3 frontend-audit/scripts/audit.py preview site/index.html --out site/preview.html
```

普段のブラウザーでコピーを開き、現象を再現してから `Alt+Shift+L` を押すとJSONを保存できます。元のページのスクリプトや通信はそのまま動作します。開発サーバーを使う場合や計測項目の詳細は[計測手順とJSONの例](frontend-audit/references/capture.md)を参照してください。

### ほかの使用例

```sh
python3 inspect-page/scripts/page.py article.html --overview
python3 inspect-page/scripts/page.py article.html --before old.html --find 期限
python3 feed-changes/scripts/feeds.py news.xml tech.json --state feeds.db --clean-links --summary
python3 inspect-data/scripts/records.py old.csv new.csv -k id --field amount --examples 0
python3 schedule-window/scripts/zones.py --date 2027-01-12 --zone Asia/Tokyo=09:00-19:00 --zone Europe/London=09:00-17:00 --busy team.ics --minutes 45 --first
```

フィードのプレビューは既読履歴を進めません。差分を確定する回に `--ack --save fresh.jsonl` を加えると、全件の保存後に履歴を更新します。`read-public-web` は外部の公開サービスを利用するため、公開可能なURLと検索語だけを指定します。`--plan` で通信前に送信先を確認できます。

## 旧版からの移行

旧版の51件を14件に整理しました。表中の各行は移行先を示します。スクリプト名や引数の変更はリンク先の使用例で確認できます。

| 移行先 | 旧名 |
|---|---|
| [navigate-code](navigate-code/SKILL.md) | `repo-map` / `search-windows` / `slice-python` / `trace-imports` / `slice-notebook` |
| [review-changes](review-changes/SKILL.md) | `review-hunks` / `diff-coverage` / `diff-lockfiles` / `junit-failures` |
| [inspect-data](inspect-data/SKILL.md) | `table-profile` / `json-shape` / `inspect-sqlite` / `diff-records` |
| [read-documents](read-documents/SKILL.md) | `pdf-passages` / `office-slice` / `mail-digest` |
| [workspace-handoff](workspace-handoff/SKILL.md) | `workspace-delta` / `task-checkpoint` / `pack-artifacts` / `select-archive` |
| [run-task](run-task/SKILL.md) | `timebox-run` / `triage-output` / `read-delta` / `vm-budget` |
| [schedule-window](schedule-window/SKILL.md) | `calendar-slice` / `time-overlap` |
| [inspect-page](inspect-page/SKILL.md) | `extract-webpage` / `page-metadata` / `affiliate-links` / `claim-sources` / `page-changes` / `html-tables` / `web-alternates` のフィード検出 |
| [frontend-audit](frontend-audit/SKILL.md) | `measure-layout` / `align-baselines` / `layout-overflow` / `nested-radii` / `contrast-check` / `pointer-targets` / `modern-html` と `modern-css` のレイアウト検査 |
| [read-public-web](read-public-web/SKILL.md) | `read-public-web` / `x-post-reader` / `web-alternates` の公開版検索 |
| [feed-changes](feed-changes/SKILL.md) | `feed-changes` / `clean-links` |
| 同名で継続 | `adaptive-research` / `memory-search` / `lease-queue` |
| 廃止 | `article-signals` / `template-overlap` / `web-baseline` |

語句の一致からAIの利用やテンプレートの流用を判断する機能を廃止しました。固定のブラウザー対応表と、HTMLやCSSの一般的な書き換え提案も削除しました。対応状況を調べるときは対象ブラウザーのバージョンに合わせて[Web Platform Dashboard](https://webstatus.dev/)を参照してください。
