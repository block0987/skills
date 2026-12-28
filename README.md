# skills

自分用の Agent Skills をまとめたリポジトリです。

各スキルはディレクトリごとに完結しており、`SKILL.md` と Python スクリプト（`scripts/`）で構成しています。`read-public-web` 以外はローカルファイルのみで動作し、基本機能は Python 標準ライブラリだけで動きます。

## スキル一覧

### 調査・ドキュメント

| Skill | 概要 |
|---|---|
| [adaptive-research](adaptive-research/SKILL.md) | 質問や判断材料に応じて調査の深さを調整する手順書（スクリプトなし） |
| [read-public-web](read-public-web/SKILL.md) | Xの公開投稿・スレッドの取得と検索、記事や論文（DOI）の公開版・保存版の探索 |
| [inspect-page](inspect-page/SKILL.md) | 保存済みHTMLからの本文・表・メタデータ抽出、改定前後の比較、数値と出典リンクの照合 |
| [feed-changes](feed-changes/SKILL.md) | ローカルのRSS / Atom / JSON Feedの新着・更新管理、追跡パラメーター付きURLの重複排除 |
| [read-documents](read-documents/SKILL.md) | PDF・Office文書（XLSX / DOCX / PPTX）・EMLメールの検索と該当箇所の抽出 |
| [memory-search](memory-search/SKILL.md) | ローカルのMarkdown / テキストメモから日本語フレーズや語句を行番号付きで検索 |

### 開発・データ分析

| Skill | 概要 |
|---|---|
| [navigate-code](navigate-code/SKILL.md) | リポジトリ構成の把握、ripgrep検索、Pythonのシンボル・影響テスト追跡、Notebookセル比較 |
| [review-changes](review-changes/SKILL.md) | Git差分のhunkレビュー、変更行のカバレッジ漏れ・JUnit回帰・ロックファイル差分の確認 |
| [verify-spec](verify-spec/SKILL.md) | 仕様から導いた期待値と実装の照合、プロパティベーステスト（PBT）とミューテーションテストによる検出力の検証 |
| [inspect-data](inspect-data/SKILL.md) | CSV / TSV / JSON / JSONLの欠損・型チェック、主キー突合による差分比較、SQLiteスキーマ確認 |
| [frontend-audit](frontend-audit/SKILL.md) | HTML/CSSの静的チェック、スクリーンショットの余白計測、計測JSONからのレイアウトずれ検出 |

### 実行・運用

| Skill | 概要 |
|---|---|
| [run-task](run-task/SKILL.md) | タイムアウト・出力制限付きコマンド実行、並列数見積もり、ビルドログ集約・追記読み取り |
| [workspace-handoff](workspace-handoff/SKILL.md) | 変更スナップショット・チェックポイントによる作業再開、アーカイブ選択展開、成果物ZIPの検証 |
| [lease-queue](lease-queue/SKILL.md) | SQLiteの期限付きリースを使ったJSONLジョブのワーカー分配と結果回収 |
| [schedule-window](schedule-window/SKILL.md) | 複数タイムゾーンの勤務時間とICS予定表からの空き時間探索・予定展開 |

## 使い方

### スキルとして使う

使いたいスキルのディレクトリを丸ごとスキル置き場へコピーします。各スクリプトは同じディレクトリ内の補助モジュールや `references/` を参照するため、ディレクトリ構成は保ったまま配置します。

```sh
git clone https://github.com/block0987/skills.git
cp -r skills/navigate-code /path/to/skills/
```

履歴用の SQLite DB や作業中の出力ファイルは、スキルディレクトリの外に置きます。

### スクリプトを単体で実行する

各スクリプトは CLI として単体でも実行できます。オプションの詳細は各ディレクトリの `SKILL.md` または `--help` で確認できます。

```sh
python3 navigate-code/scripts/outline.py src --largest 5
python3 review-changes/scripts/hunks.py --files --untracked
python3 verify-spec/scripts/verify.py price.py contract.py --spec SPEC.md --mutate fee --report run.json
python3 inspect-data/scripts/columns.py export.csv --issues
python3 inspect-page/scripts/page.py article.html --overview
```

- 出力が長くなりやすいコマンドは既定で文字数を制限しています。続きは出力末尾の `--offset` を付けて再実行し、全件保存する場合は対応コマンドの `--save` を使います。
- スキル自体が外部通信を行うのは `read-public-web` のみです。`--plan` を付けると通信前に送信先を確認できます。
- `verify-spec` は[仕様に基づく検証コード](verify-spec/references/runner.md)を用意して使います。独立した受け入れ条件がある場合は `--acceptance approved.json` で要件IDと期待値を照合できます。対象のソースファイルは書き換えません。検証対象のコード自体は実行するため、テスト用の環境とデータを使います。

## 動作環境

Python 3.11 以上を前提としています（`adaptive-research` は Markdown のみ）。一部の処理では以下のツールやパッケージも使います。

| 依存 | 用途 |
|---|---|
| `git` | `review-changes` での差分解析、`navigate-code` での追跡ファイル列挙 |
| `rg` (ripgrep) | `navigate-code` の `windows.py` |
| `pdftotext` (Poppler) または `pypdf` | `read-documents` での PDF 検索 |
| `Pillow` | `frontend-audit` でのスクリーンショット計測（`pixels.py`） |
| `python-dateutil` | `schedule-window` での繰り返し予定（RRULE）展開 |
| POSIX 環境 | `run-task` のプロセスグループを使ったタイムアウト制御 |

## License

[MIT](LICENSE)
