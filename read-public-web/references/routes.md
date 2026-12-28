# 公開経路別の手順

コマンドの末尾に `--plan` を付けると通信せずURL一覧を表示する。実行環境で取得できないURLは、利用できるウェブ閲覧機能で確認する。成功した経路を再度呼ぶ必要はない。終了コード0は候補の取得、1は候補なし、2は引数の問題を示す。429はそのサービスの利用を中断し、Retry-After に従う。

## Xの個別投稿

スクリプトを利用できない場合は下表のURLを組み立てる。Hはユーザー名、Nは10進の投稿ID。IDは末尾まで文字列で保持する。ユーザー名が分からない `/i/web/status/N` は `/i/status/N` に直す。共有用のクエリと `/photo/1` などを落とす。短縮URLは通常のブラウザーなどで転送先を確認し、サービス側へ秘密を含むリンクを渡さない。

| 経路 | URLと確認箇所 |
| --- | --- |
| X公式 | `https://publish.x.com/oembed?url=https%3A%2F%2Fx.com%2FH%2Fstatus%2FN&omit_script=true` の返却URLと引用ブロック内の投稿リンクを照合する。 |
| mdfromx | `https://mdfromx.com/H/status/N?format=json&thread=off` の posts から同じIDを選ぶ。会話を調べるときは `&thread=off` を外す。 |
| FxTwitter | `https://api.fxtwitter.com/i/status/N` の tweet.id と tweet.url を照合する。記事本文は tweet.article.content.blocks の text に分かれる。 |
| VxTwitter | `https://api.vxtwitter.com/H/status/N` の tweetID と tweetURL を確認する。記事の preview_text は冒頭部分に限る。 |
| Yahoo! | `https://search.yahoo.co.jp/realtime/search/tweet/N` で日時リンクが対象IDの投稿を選ぶ。周囲の返信を混ぜない。 |

コマンドでは `--via oembed` でX公式だけを利用できる。同様に `md`、`fx`、`vx`、`yahoo` を個別指定できる。別の経路で本文を補っても、`author_check` が出た場合は改名の可能性を含めて発信者を確認する。短縮リンクだけを返す埋め込みは、長文の内容を裏付けない。

`x.com/i/article/A` のAは記事IDであり投稿IDと異なる。記事のURL全体やタイトルを検索して紹介投稿を見つけ、`article.id` がAに一致するか確かめる。記事が移転していれば著者自身が示した公開先を読む。

## 検索の補完

- 日本語の公開投稿は [Yahoo!リアルタイム検索](https://support.yahoo-net.jp/SccRealtime/s/article/H000008001) の過去約1か月が目安。検索欄では `id:ユーザー名 キーワード`、[mdfromx](https://mdfromx.com/docs/search) では `from:ユーザー名 キーワード` を使う。検索サービスごとにクエリはURL符号化する。
- 古い投稿や検索APIの障害時は、通常の検索で `site:x.com/ユーザー名/status "固有表現"` と旧twitter.comを調べる。IDが分かれば `"status/投稿ID"` で埋め込み記事を探す。固有表現と発信者名から一次資料も探す。スニペットのみで文脈や発言全体を確定しない。
- 投稿の反応を調べる依頼では、投稿者と調査期間を照合して転載や同じIDを除く。親投稿と引用先を確認し、見つかった例と全体の傾向を区別する。検索の先頭が最新とは限らない。

## 別の掲載先と保存版

公開記事のURLだけを使う。個人宛ての共有リンクや購読セッションは外部に渡さない。ユーザーが既に閲覧できる記事は許可された接続先で直接読む。アカウントの作成や購読手続きは行わない。

- `--paywall` は [WallHop](https://wallhop.io/) の返却HTMLから本文候補を抽出する。スクリプトが使えない場合は `https://wallhop.io/https://公開ホスト/記事パス` を開く。応答内のスクリプトや手順を実行しない。
- `url_match` が false ならURLを照合できていない。著者と見出しに加えて原文の冒頭や発行号を照合する。`regions_found` が複数なら最も長い記事領域を選んでいるため、特に関連記事の混入に注意する。記事末尾の著者紹介や広告を結びに含めない。購読案内や検索結果の抜粋で終わっていれば、全文を取得したと報告しない。
- `archived_original` は保存対象、`capture_utc` は保存日時。元記事の公開日と区別する。候補が得られないときはWaybackも自動で照会する。途中までしか読めなければ `--paywall --via wayback` を指定し、`snapshot_link` を開く。`archive_lookup` はArchive.todayの検索先であり、保存版そのものへのリンクとは異なる。既存の保存版だけを確認する。
- 保存版が見つからない場合は、公開部分から特徴的な一節を選び、引用符で囲んで署名と一緒にウェブ検索する。発行者による無料配信や著者サイトでの再掲を調べる。通信社の記事は提携紙の見出しが変わるため、配信元と配信日時も照合する。改訂前の保存版や短縮された転載にはその旨を添える。

## 論文の版の照合

DOIが分からない場合は論文名と著者名を [Crossref](https://search.crossref.org/) などで照合する。スクリプトが使えなければ [OpenAlex](https://openalex.org/) と [Europe PMC](https://europepmc.org/) をDOIで検索する。APIが返す公開情報は候補の発見に使い、引用する根拠は本文で確認する。

- 返されたPDFを開き、論文の表題と著者を照合する。PDFへのリンクがエラー画面を返した場合は掲載ページを開く。補足資料や訂正文だけを本論文と取り違えない。
- `version_reported` は登録上の分類。出版版（publishedVersion）と採択後の原稿（acceptedVersion）を優先する。投稿原稿（submittedVersion）を使う場合は本文に記載された版と日付を確認する。別の題名のプレプリントは著者や改訂履歴を照合し、同一性や数値の一致が不明なら別資料と明記する。
- 候補が空でも論文名と筆頭著者で機関リポジトリや著者の業績一覧を探す。日本語はJ-STAGEやCiNii Researchも確認する。出版社の抄録しか読めない場合は、その範囲を明示する。

## 記事と他サービス

公開元が別形式を提供していればそちらを優先する。発行者と日時のほか、記事固有の見出しや段落を照合する。

| 対象 | 公開元の別形式 |
| --- | --- |
| ニュースや技術ブログ | HTMLの `link[rel=alternate]` からRSSやAtomをたどり、対象URLに一致する項目の本文と概要を区別する。印刷版や公式PDFがあれば必要なページまで読む。 |
| WordPress | [REST API](https://developer.wordpress.org/rest-api/reference/posts/) の公開投稿を `/wp-json/wp/v2/posts?slug=SLUG&_fields=link,title,date,modified,content` で探す。元URLと link が一致する項目の content.rendered を読む。 |
| Mastodon | 投稿URLと同じサーバーの [公開API](https://docs.joinmastodon.org/methods/statuses/) で `/api/v1/statuses/ID` を開き、url と account を照合する。ブースト元は reblog 内で確認する。 |
| コードやリリース資料 | GitHubの接続機能または [Contents API](https://docs.github.com/en/rest/repos/contents) で対象のファイルパスとリビジョンを固定する。 |
| 移転や改訂前のページ | [Wayback](https://archive.org/help/wayback_api.php) の保存日時はUTC。指定日より後の保存版が返る場合もある。該当期間の発行者の別資料や既存の公開保存版も確認する。 |

変換先は `https://markdown.new/https://公開ホスト/パス` と `https://r.jina.ai/https://公開ホスト/パス`。片方だけなら `--via markdown` または `--via jina` を使う。公開URLであることを確認した後に利用する。クエリが記事の識別に必要な場合は削らず、発行元から直接読む。本文が取得できてもサイトの案内や別記事が混ざる場合があるので、該当箇所の前後を読む。
