# -*- coding: utf-8 -*-
r"""記事の公開処理（公開前チェック → published化 → コピー → commit → push）を
1本のスクリプトに集約する（D-0128）。

【背景】
published化がこれまで「Editでfrontmatter書き換え → Bashでcp → commit・push」の
3操作に分散していたため、どの単一操作をフックで見張っても抜け道が残り、
公開前チェックを飛ばした経路が通ってしまう形だった。公開処理をこの1本に集約し、
Edit/Writeによるpublished化は .claude/hooks/check-publish-gate.py で拒否する。

【実行順（前段が1つでも失敗したら、以降を一切実行せず終了コード1で中断する）】
  1. output/articles/<slug>.md の存在確認
  2. 公開前チェック群を順に実行（1本でも非ゼロ終了なら中断）
       check-advance-pin-today.py <slug> --require-row
         （category が seasons・gift の記事は、季節の山の台帳 data/advance-pin-calendar.tsv に
           行が無ければ不合格。新規公開だけにかける。D-0275）
       check-article-portability.py <slug>
       check-product-link-presence.py <slug> --min N --new
         （N は category で切り替える。gift・teaware・whisky-glass は3点、それ以外は1点。
           categoryを読めなければ3点。D-0248。--new は初回公開だけに付け、
           af.moshimo.com のリンクを含む記事を不合格にする。D-0260）
       check-fact-source.py <slug>
       check-fact-source.py <slug> --advice
         （保存・衛生・安全・手入れの助言の候補に処置が記録されているか。--revise でもNG。L097・D-0328）
       check-source-fetched.py <slug>
       check-alcohol-article.py <slug> --new
         （お酒の記事の表現と、飲みものの付け忘れ。--new は初回公開だけに付け、付け忘れを見る。D-0360）
       check-pin-image-naming.py
       check-pin-image-style.py <slug>
       check-anchor-consistency.py <slug>
       check-x-post-length.py <slug>
     このうちピン系の3本（check-pin-image-naming・check-pin-image-style・check-x-post-length）は、
     ピンを出さない飲みもの（site/src/data/drinks.ts の pinEnabled が false）の記事では実行しない
     （D-0359。ほかの検査はすべて実行する）。公開開始前の飲みもの（launched が false）の記事は、
     チェック群より前にNGで中断する。drinks.ts を true に変えるだけで公開できるようになる。
     --dry-run のときだけは「公開開始前のため、本番の公開は止まります」を出して残りのチェックへ進む
     （公開開始の前に下書きを仕上げるため・D-0361。設定を読めない・未知の飲みものは --dry-run でも中断する）。
     ※quality-reviewer依頼前にも同じチェックを実行する運用は変えない。
       ここでの再実行は、レビュー往復中のEditで内容が変わっている可能性が
       あるための最終確認である。
     最後に、審査の記録（data/article-review.tsv）が今の本文にあるかを確かめる（D-0349）。
     quality-reviewer が「公開可」を返したら、公開の前に
       python site/scripts/record-article-review.py <slug> --kind new
     を実行しておく。記録が無い・記録のあとに本文が変わったときは
     「HELD_UNREVIEWED_ARTICLE: <slug>」を出して中断する（status・updated の変更は数えない）。
     --dry-run では警告だけを出す（審査前の dry-run では出るのが正常）。
  3. output/articles/<slug>.md の status を published に書き換える
  4. site/src/content/posts/<slug>.md へコピーする（既存があれば上書き）
  5. コピーしたファイルと、public/images/<slug>/ 配下の未追跡画像を add し commit
     （コミットメッセージは `publish: <slug>` の固定書式）
  6. push する

【冪等性】
  途中で失敗した後に同じコマンドを再実行しても二重コミット・二重pushにならない。
  3=既にpublishedならスキップ / 4=上書き / 5=ステージ対象が無ければcommitをスキップ /
  6=push済みなら「差分なし」で正常終了。

【--dry-run】
  1〜2は実際に実行し、3〜6は「何をするか」を1行ずつ表示するだけで一切実行しない。

【改行コード（教訓 L032）】
  新規公開・--revise・--dry-run のいずれでも、検査の前に output/articles/<slug>.md の CRLF を
  LF にそろえる（そろえたときだけ「CRLFをLFにそろえました」を1行出す。--dry-run でも下書きは書き換わる）。

【週3本の確認（GD-0007・GD-0043）】
  10〜12月（日本時間の 10/1〜12/31）は、公開前チェック群の前に rotate-today-tasks.py の
  category_quota_status を使って「今日 gift・seasons の新規記事を出さないと、その週（月〜日）の
  gift・seasons が3本に届かない日」かを判定する。その日は、新規公開は category が gift・seasons
  以外なら NG にし、--revise は今日（日本時間）に date がある gift・seasons の新規公開がまだ
  無ければ NG にする。届く見込みの日・対象期間外は何も変わらない。
  紅茶だけの決まりで、drink が紅茶以外の記事は止めず、本数にも数えない（D-0362）。
  検証用に --dry-run と一緒に限り --today YYYY-MM-DD で基準日を差し替えられる。

【公開後の題材の片付け（D-0374。紅茶の新規公開だけ。--revise・--dry-run・紅茶以外は動かさない）】
  公開に成功した後、docs/tasks.md「## 今月」の同じ slug の [新規記事執筆] の行を [x] にし、
  prune-used-ideas.py の prune() で docs/ideas.md の行を使用済みへ移す。該当の行が無い・更新に失敗した
  ときは【注意】を1行出すだけで、公開は成功のまま（終了コード0）にする。
  --revise では、title か description が変わったときだけ、同じ slug の [CTR改修] の行を [x] にする（D-0375。
  [改修] の行は変えない。該当の行が無い・更新に失敗したときは、同じく【注意】を1行出すだけ）。

【公開時期の確認（W43監査の採用指示・GD-0050。新規公開だけ。--revise は対象外）】
  category が seasons・gift の新規公開で、季節の山の台帳（data/advance-pin-calendar.tsv）の
  次の山 − 公開日（日本時間の今日。--dry-run のとき --today で差し替え可）を見る。
  28日未満はNG（「下書きのまま保留し、その日は先行ピンか改修へ切り替える」）、28〜41日は【警告】、
  42日以上は合格。山を過ぎた直後（山の当日〜27日後）もNG（需要が終わっているため）。28日以上過ぎれば
  来季の山で判定する。山が無い行（通年）・台帳に行が無い記事は対象外（行の有無は --require-row）。
  週3本の確認の直後、公開前チェック群の前に行う。

【--revise の判定Y】
  check-fact-source.py には --revise を付ける。判定Yの新しい型（型4〜14）は【警告】にとどめ、
  通ったチェックの【警告】行はそのまま表示する（公開済みの記事に該当が多く、関係のない改修を止めないため）。

使い方:
  python site/scripts/publish-article.py <slug>
  python site/scripts/publish-article.py <slug> --dry-run

終了コード: 0=完了（または--dry-runで中断なし） / 1=中断（どの段で落ちたかを表示）

【production runのstep記録（D-0235）】
  実行のたびに publish_attempt を1件だけ data/production-handoff/_steps/ へ
  追記する（slug・dry-runか本番か・OK/NG・NGだったチェック名）。記録の成否は
  標準出力・終了コード・公開処理のいずれにも影響しない。

【既存記事の修正・再公開（--prepare-revise / --revise）】
  published化した記事を、公開前チェックを通したうえで修正・再公開するための
  正規経路。正本は常に site/src/content/posts/ 側であり、output/articles/ 側の
  下書きは「修正作業中だけ一時的に存在する作業コピー」として扱う。

  手順:
    1. python site/scripts/publish-article.py --prepare-revise <slug>
       posts側の内容を output/articles/<slug>.md へ用意する（無ければ複製、
       既にあれば posts側と一致するか確認するだけで上書きはしない）。
    2. Editツールで output/articles/<slug>.md を直接修正する。
    3. python site/scripts/publish-article.py --revise <slug> --dry-run
       公開前チェック（Pin・SNS投稿文関連を除いた7本）と変更差分を確認する。
    4. quality-reviewer サブエージェントに変更箇所と前後の整合性を確認させる。
       「公開可」が返ったら python site/scripts/record-article-review.py <slug> --kind revise を
       実行する（title・description だけの変更も同じ。記録が無いと5が止まる・D-0349）。
    5. python site/scripts/publish-article.py --revise <slug>
       本番反映（コピー→git add→commit「revise: <slug>」→push）する。

  --prepare-revise <slug>:
    posts側に記事が無い → 中断。
    下書きが無い → posts側をそのまま output/articles/ へ複製する。
    下書きが posts側と同一 → 何もせず正常終了。
    下書きが posts側と異なる → 差分を表示して中断する（下書きは上書きしない）。

  --revise <slug> [--dry-run]:
    posts側に記事が無い場合・下書きが無い場合・下書きの status が published
    でない場合・下書きが posts側と差分なしの場合は、いずれも中断する。
    公開中の記事を、公開開始前の飲みもの（drinks.ts の launched が false）へ変える改修も中断する（D-0359）。
    posts側の対象記事が git の HEAD と違えば、--prepare-revise・--revise とも入口で止める
    （posts側を直接編集した改修を通さない。posts側を戻して --prepare-revise からやり直す・L096・D-0328）。
    公開前チェックは11本から check-pin-image-naming・check-pin-image-style・
    check-x-post-length（Pin・SNS投稿文は再公開で変わらないため）と
    check-advance-pin-today --require-row（新規公開だけにかけるため・D-0275）を除いた7本。
    商品リンクの基準は「公開中（posts側）の点数以上・上限3」（--min min(3, N)）。
    公開中が0点の記事は商品リンクのチェックを省く（減らしようが無いため）。
    本番実行時は下書きの updated を再公開日（日本時間）へ書き換えたうえで、
    site/src/content/posts/<slug>.md への上書きコピー→
    git add（記事ファイルと、変更のあった public/images/<slug>/ の hero.webp・
    thumb.webp。未追跡・変更・削除を含む。変更が無ければ記事ファイルのみ。
    Pin画像は対象外）→commit「revise: <slug>」→push まで行う（D-0250・D-0268。
    初回の公開では updated を触らない）。--dry-run の表示にも updated の書き換えと、
    git add の対象（記事ファイル＋変更のあった画像）の一覧を含める。
    下書きが公開済みと updated の行以外で同一なら「差分なし」で中断する。
    prune-used-ideas・post-pins-to-pinterest・post-pins-to-buffer の実行や
    production runのstep記録は行わない（再公開はネタ帳消費・SNS新規投稿に
    当たらないため）。

  record-lessonのセッションマーカーは --prepare-revise で作る（D-0268）。改修は
  新規記事の枠と置き換えて日次で回すため、改修だけの日にも教訓記録の催促が働く。
  マーカー作成に失敗しても --prepare-revise は止めない。--revise は作らない。

【カテゴリの一括変更（--recategorize・D-0247。D-0239の例外）】
  公開済み記事の category の行だけを、対応表に従って一括で書き換える。
  python site/scripts/publish-article.py --recategorize <対応表.tsv> [--dry-run]
  対応表: 1行に「slug<TAB>新しいcategory」。空行と # 始まりの行は無視する。

  動き:
    1. 対応表の検査（slugが公開済みで実在／新しいcategoryが categories.ts の許可値／重複なし）。
       対象ファイルに未commitの変更があれば中断する。
    2. 各記事について、公開済みの本文の category の1行だけを置き換える。置き換え後の本文が
       元の本文と category の1行以外で一致することを行単位で確認し、外れれば全体を中断する。
       すでに同じcategoryの記事は「変更なし」として飛ばす。updated は変えない。
    3. 下書き（output/articles/<slug>.md）が公開済みと完全に同じ内容なら、下書きも同じ本文へ
       揃える。異なる場合は下書きに触れず「飛ばした」として報告する。下書きが無ければ何もしない。
    4. check-article-portability.py を全対象に、astro build を1回かける。落ちたら書き換えを
       すべて元に戻して中断する（commit・pushはしない）。
    5. 対象記事だけを add し、commit「recategorize: N記事」を1回、push を1回行う。
       ステージに対象以外のファイルが載っていれば中断する。
  --dry-run は1〜3の内容（対象・飛ばす記事）を表示するだけで、ファイルを書かず、4〜5もしない。
  prune-used-ideas・Pin/Buffer投稿・production runのstep記録は行わない（--reviseと同じ）。

【楽天アフィリエイトへの一括移行（--migrate-rakuten・D-0261。D-0239の例外）】
  公開済み記事の もしもアフィリエイトのリンク（af.moshimo.com）を、リンク作成ページで作った
  楽天アフィリエイトのリンクへ一括で置き換え、商品画像をリンク作成ページの画像（400×400）へ差し替える。
  python site/scripts/publish-article.py --migrate-rakuten <plan.tsv> [--dry-run] [--with <siteからの相対パス> ...]
  plan.tsv は migrate-rakuten-assets.py prepare が作る移行計画
  （slug・item_url_raw・affiliate_url・mode・image_seqs・reason。mode は image／text／keep）。
    image: リンクを置き換え、画像を _migration/candidates/<slug>/<連番>.webp で上書きする
    text : リンクを置き換え、画像の行（と直後の空行）を消し、画像ファイルを git rm する
    keep : 何もしない（リンク作成ページで取得できなかった画像の無い商品。もしものリンクのまま残る）
    keep-text: リンクは変えず（もしものまま）、画像の行（と直後の空行）を消し、画像ファイルを git rm する
          （リンク作成ページで取得できなかった画像のある商品。APIから取った画像を残さないため）

  動き:
    1. 計画の検査（slugが公開済み・リンクの形・差し替え画像が400×400で実在）。対象に未commitの変更があれば中断。
    2. 各記事の本文を書き換える。変えてよいのは、もしものURLを楽天のリンクにすること（同じ商品のもの）と、
       mode=text の商品の画像の行・直後の空行の削除だけ。行単位で照合し、それ以外が1文字でも変われば全体を中断する。
       updated は変えない。
    3. 下書きは、商品リンクの部分（af.moshimo.com・/products/ を含む行）が公開中と同じ記事にだけ同じ置き換えを行う。
       異なる記事は飛ばして報告する。下書きが無ければ何もしない。
    4. 画像を上書きし、check-article-portability.py・check-product-link-presence.py を全対象に、astro build を1回かける。
       落ちたら本文・画像をすべて元に戻して中断する。
    5. mode=text の画像を git rm し、対象（記事・画像・--with のファイル）だけを add して、
       commit「migrate-rakuten: N記事」を1回、push を1回行う。ステージに対象以外が載っていれば中断する。
  --dry-run は1〜3の内容（件数・飛ばす下書き・消す画像）を表示するだけで、ファイルを書かず、4〜5もしない。
  prune-used-ideas・Pin/Buffer投稿・production runのstep記録は行わない（--reviseと同じ）。

【PR表記の一括書き換え（--migrate-pr-line・D-0263。D-0239の例外）】
  公開済み全記事のPR表記を、本文の商品リンクのURLホストから決まる文言に書き換える（GD-0026）。
  規則は check-product-link-presence.py の expected_pr_line が正本（楽天→もしもの順に「・」でつなぐ。
  商品リンクが無ければ「楽天アフィリエイト」）。
  python site/scripts/publish-article.py --migrate-pr-line [--dry-run]
    1. 変えてよいのは、PR表記の行と、経路を説明する定型句（「楽天市場（もしもアフィリエイト経由）」）だけ。
       frontmatter・updated・他の行は変えない。PR表記の行が1行でない記事があれば全体を中断する。
    2. 下書き（output/articles/<slug>.md）は、公開中と完全に同じ内容だった記事だけ同じ本文へ揃える。
       異なる記事は飛ばして報告する。下書きが無ければ何もしない。
    3. check-article-portability.py とPR表記の検査を全対象に、astro build を1回かける。
       落ちたら書き換えをすべて元に戻して中断する。
    4. 対象記事だけを add し、commit「migrate-pr-line: N記事」を1回、push を1回行う。
  --dry-run は1・2の内容（件数・経路の文・飛ばす下書き）を表示するだけで、何も書かない。
  prune-used-ideas・Pin/Buffer投稿・production runのstep記録は行わない（--reviseと同じ）。
"""

import contextlib
import difflib
import hashlib
import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drinks_lib  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SITE = os.path.join(ROOT, "site")
SCRIPTS_DIR = os.path.join(ROOT, "site", "scripts")
DRAFTS_DIR = os.path.join(ROOT, "output", "articles")
POSTS_DIR = os.path.join(ROOT, "site", "src", "content", "posts")

ADVICE_CHECK = ("check-fact-source.py", True, ["--advice"])

# (スクリプト名, slugを引数に取るか, 追加の固定引数)
PRE_PUBLISH_CHECKS = [
    # seasons・gift の新規記事は、先行ピンの季節の山の台帳（data/advance-pin-calendar.tsv）に
    # 行が無ければ止める（D-0275）。行が無い記事は先行ピンの候補から漏れ続けるため。
    ("check-advance-pin-today.py", True, ["--require-row"]),
    ("check-article-portability.py", True, []),
    # 商品点数の必須数はカテゴリで切り替える（gift・teaware・whisky-glass=3、それ以外=1・D-0248）。
    # 実際の --min は publish_checks() が category から決めて差し替える（この3は既定値）。
    # 週次の健全性チェックは引数なし（1点以上）で実行する。
    ("check-product-link-presence.py", True, ["--min", "3"]),
    ("check-fact-source.py", True, []),
    # 保存・衛生・安全・手入れの助言の候補に、1件ずつ処置（source／not_advice）が記録されているか（L097・D-0328）。
    # 新規公開・--revise のどちらでもNG（--revise でも警告にしない）。_revise_checks は引数を書き換えない。
    # generate-script-index.py が文字列リテラルとして読むため、ADVICE_CHECK と同じ値を直書きする。
    ("check-fact-source.py", True, ["--advice"]),
    ("check-source-fetched.py", True, []),
    # お酒の記事の表現の検査（D-0360）。お酒でない記事は素通りする。新規公開では publish_checks() が --new を付け、
    # 全記事について飲みもの（drink）の付け忘れも見る。
    ("check-alcohol-article.py", True, []),
    ("check-pin-image-naming.py", False, []),
    ("check-pin-image-style.py", True, []),
    ("check-anchor-consistency.py", True, []),
    # X向けの本文（ピンmdの「- X用説明文: 」行）が280に収まるかを機械で見る。
    # 文章のルールとして書くだけでは守られないため、公開前に必ず通る位置に置く。
    ("check-x-post-length.py", True, []),
]

# ピン・SNS投稿文の検査。ピンを出さない飲みものの記事の新規公開では外す（D-0359）。
PIN_CHECKS = {
    "check-pin-image-naming.py",
    "check-pin-image-style.py",
    "check-x-post-length.py",
}
# --revise 用: Pin・SNS投稿文はrevise（再公開）で内容が変わらないため除外する3本と、
# 新規公開だけにかける季節の山の台帳の行チェック（D-0275）。
REVISE_EXCLUDED_CHECKS = PIN_CHECKS | {"check-advance-pin-today.py"}
REVISE_PUBLISH_CHECKS = [
    c for c in PRE_PUBLISH_CHECKS if c[0] not in REVISE_EXCLUDED_CHECKS
]

CHECK_TIMEOUT = 120
GIT_TIMEOUT = 180
BUILD_TIMEOUT = 600

RE_FRONTMATTER = re.compile(r"\A---\r?\n(.*?\r?\n)---\r?\n", re.S)
# 行末の \r（CRLF）は先読みで許し、置換のときも消さない（L032）。
RE_STATUS = re.compile(r"^(\s*status:\s*)(\S+)[ \t]*(?=\r?$)", re.M)
RE_CATEGORY = re.compile(r"^(\s*category:\s*)(\S+)[ \t]*(?=\r?$)", re.M)
RE_UPDATED = re.compile(r"^(\s*updated:\s*)(\S+)[ \t]*(?=\r?$)", re.M)

# 商品点数の必須数（D-0248）。gift・teaware・whisky-glass（D-0361）は購入検討が主の題材のため3点必須、
# それ以外のカテゴリは1点以上。categoryを読めなければ厳しい側（3点）に倒す。
STRICT_PRODUCT_CATEGORIES = ("gift", "teaware", "whisky-glass")
JST = timezone(timedelta(hours=9))

# 公開開始前の飲みものの記事を --dry-run で確かめたときに必ず出す1行（D-0361）
PRE_LAUNCH_NOTICE = "【注意】公開開始前のため、本番の公開は止まります（drinks.ts の launched が false）"


def read_category(path):
    """ファイルの frontmatter から category の値を返す。読めなければ None。"""
    try:
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read()
    except OSError:
        return None
    m = RE_FRONTMATTER.match(text)
    if not m:
        return None
    cm = RE_CATEGORY.search(m.group(1))
    return cm.group(2) if cm else None


def read_drink(path):
    """frontmatter の drink の値を返す（書いていない・読めないときは None＝紅茶の扱い）。"""
    return (drinks_lib.read_front(path) or {}).get("drink")


def required_products(category):
    """category に応じた商品点数の必須数（gift・teaware・whisky-glass=3、それ以外=1、不明=3）。"""
    if category is None or category in STRICT_PRODUCT_CATEGORIES:
        return 3
    return 1


def pins_expected(draft_path):
    """ピンを出す飲みものの記事か。判定できないときは True（ピン系の検査を外さない）。"""
    try:
        return drinks_lib.front_pins_allowed(drinks_lib.read_front(draft_path) or {})
    except drinks_lib.DrinksError:
        return True


def check_drink_launch(path):
    """公開開始前の飲みものの記事を止める（D-0359）。戻り値: (通すか, 表示する1行)。
    設定を読み取れないときは通さない。"""
    try:
        error = drinks_lib.launch_error(drinks_lib.read_front(path) or {})
    except drinks_lib.DrinksError as e:
        error = str(e)
    if error:
        return False, "  NG  飲みものの公開開始の確認: %s" % error
    return True, "  OK  飲みものの公開開始の確認"


def awaiting_launch(path):
    """公開開始前の飲みものの記事か（--dry-run だけ先へ進めるための判定・D-0361）。設定を読めないときは False。"""
    try:
        return drinks_lib.awaiting_launch(drinks_lib.read_front(path) or {})
    except drinks_lib.DrinksError:
        return False


def publish_checks(draft_path):
    """初回公開用のチェック群。商品点数の要求を category で切り替え、ピンを出さない飲みものの
    記事ではピン系の3本（PIN_CHECKS）を外す（D-0359）。

    初回公開に限り --new を付け、もしもアフィリエイトのリンクを含む記事を不合格にする
    （新規記事は楽天アフィリエイトのみ・D-0260）。--revise はこの関数を通らないため、
    既存記事のもしものリンクは、第2段（D-0261）で移せなかった商品の分だけ残るため従来どおり通る。
    """
    n = required_products(read_category(draft_path))
    pins = pins_expected(draft_path)
    checks = []
    for name, takes_slug, extra_args in PRE_PUBLISH_CHECKS:
        if name in PIN_CHECKS and not pins:
            continue
        if name == "check-product-link-presence.py":
            extra_args = ["--min", str(n), "--new"]
        elif name == "check-alcohol-article.py":
            extra_args = ["--new"]
        checks.append((name, takes_slug, extra_args))
    return checks


def today_jst():
    """今日の日付（日本時間）を YYYY-MM-DD で返す。"""
    return datetime.now(JST).strftime("%Y-%m-%d")


RE_DATE_ARG = re.compile(r"\A\d{4}-\d{2}-\d{2}\Z")


def pop_today_arg(args):
    """--today YYYY-MM-DD（週3本の判定の基準日を差し替える検証用）を取り出す。
    戻り値: (残りの引数, 基準日 or None, エラー文言 or None)。
    --dry-run と一緒のときだけ使える（本番の公開で判定を迂回させないため）。
    """
    if "--today" not in args:
        return args, None, None
    i = args.index("--today")
    value = args[i + 1] if i + 1 < len(args) else ""
    if not RE_DATE_ARG.match(value):
        return args, None, "--today には YYYY-MM-DD を1つ指定してください"
    if "--dry-run" not in args:
        return args, None, "--today は --dry-run と一緒のときだけ使えます（週3本の判定の検証用）"
    return args[:i] + args[i + 2 :], value, None


def complete_topic(slug, drink, tasks_path=None, ideas_path=None):
    """新規公開した紅茶の記事の題材を、今月節とネタ帳の両方で片付ける（D-0374）。表示する行のリストを返す。
    tasks_path・ideas_path は検証用。失敗しても例外を出さない（公開は成功のままにする）。
    """
    try:
        rotate = _load_sibling("rotate-today-tasks.py")
        if not rotate.quota_applies(drink):
            return []
        tasks_path = tasks_path or rotate.TASKS_MD
        lines = rotate.read_text(tasks_path).split("\n")
        done = rotate.complete_monthly_slug(lines, slug)
        if done:
            rotate.write_text(tasks_path, "\n".join(lines))
        with contextlib.redirect_stdout(io.StringIO()):
            moved = slug in _load_sibling("prune-used-ideas.py").prune(ideas_path=ideas_path)
    except (Exception, SystemExit) as e:  # noqa: BLE001
        return ["【注意】題材の片付けに失敗しました（公開は完了しています）: %s" % e]
    if not done and not moved:
        return ["【注意】今月節にもネタ帳にも %s の行がありません（題材の片付けなし。公開は完了しています）" % slug]
    return ["7. 題材の片付け: 今月節 %s・ネタ帳 %s" % ("完了にした" if done else "該当なし", "ストックから外した" if moved else "該当なし")]


def complete_ctr_row(slug, before_text, after_text, tasks_path=None):
    """改修で title か description が変わったとき、今月節の [CTR改修] の行を完了にする（D-0375）。表示する行のリストを返す。
    変わっていなければ何もしない。tasks_path は検証用。失敗しても例外を出さない（改修は成功のままにする）。
    """
    try:
        rotate = _load_sibling("rotate-today-tasks.py")
        if rotate.title_desc(before_text) == rotate.title_desc(after_text):
            return []
        tasks_path = tasks_path or rotate.TASKS_MD
        lines = rotate.read_text(tasks_path).split("\n")
        if not rotate.complete_monthly_slug(lines, slug, rotate.CTR_TAG_RE):
            return ["【注意】title か description を変えましたが、今月節に %s の未完了の [CTR改修] の行はありません（改修は完了しています）" % slug]
        rotate.write_text(tasks_path, "\n".join(lines))
    except Exception as e:  # noqa: BLE001
        return ["【注意】[CTR改修] の行を完了にできませんでした（改修は完了しています）: %s" % e]
    return ["7. 今月節の [CTR改修] の行を完了にした: %s" % slug]


def _load_sibling(filename):
    spec = importlib.util.spec_from_file_location(
        os.path.splitext(filename)[0].replace("-", "_"), os.path.join(SCRIPTS_DIR, filename))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_category_quota(category, revise, today=None, posts_dir=None, drink=None):
    """10〜12月の週3本（GD-0007・GD-0043）の判定を rotate-today-tasks.py の関数で行う。
    必要な日は、新規公開は gift・seasons 以外を NG にし、--revise は今日 gift・seasons の
    新規公開がまだ無ければ NG にする。紅茶以外の飲みもの（drink）の記事は止めない（D-0362）。
    戻り値: (通すか, 表示する1行)。
    判定の読み込みに失敗したときは通さない（黙って素通りさせない）。
    """
    try:
        path = os.path.join(SCRIPTS_DIR, "rotate-today-tasks.py")
        spec = importlib.util.spec_from_file_location("rotate_today_tasks", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        status = module.category_quota_status(today or today_jst(), posts_dir or POSTS_DIR)
        ok, reason = module.category_quota_gate(category, status, revise, drink)
        exempt = not module.quota_applies(drink)
    except Exception as e:  # noqa: BLE001
        return False, "  NG  週3本の確認（判定に失敗: %s）" % e
    if not ok:
        return False, "  NG  週3本の確認: %s" % reason
    if exempt:
        return True, "  OK  週3本の確認（drink: %s は対象外。紅茶だけの決まり・D-0362）" % drink
    if status is None:
        return True, "  OK  週3本の確認（対象期間外）"
    return True, "  OK  週3本の確認（%s）" % module.category_quota_lines(status)[0]


TIMING_CATEGORIES = ("seasons", "gift")
TIMING_NG_DAYS = 28    # 山まで28日未満の新規公開はNG
TIMING_WARN_DAYS = 42  # 山まで28〜41日は警告（42日以上は合格）
TIMING_NG_ACTION = "下書きのまま保留し、その日は先行ピンか改修へ切り替える"


def _past_peaks(peaks, today):
    """today 以前の山の日付（昨年・今年）を返す。うるう日でない年の 02-29 は 02-28 にする。"""
    found = []
    for month, day in peaks:
        for year in (today.year - 1, today.year):
            try:
                peak = date(year, month, day)
            except ValueError:
                peak = date(year, month, day - 1)
            if peak <= today:
                found.append(peak)
    return found


def judge_publish_timing(peaks, today):
    """季節の山までの日数で公開時期を判定する。peaks は [(月, 日), ...]、today は date。
    戻り値: (判定, 山までの日数, 山の日付)。判定は "ng"（28日未満）・"warn"（28〜41日）・
    "ok"（42日以上）・"skip"（山が無い＝通年）。山は今日以降で最も近いもの（過ぎていれば翌年）。
    """
    if not peaks:
        return "skip", None, None
    spec = importlib.util.spec_from_file_location(
        "check_advance_pin_today", os.path.join(SCRIPTS_DIR, "check-advance-pin-today.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # 山を過ぎた直後（山の当日〜27日後）の公開も、需要が終わっているため同じくNG（日数は負で返す）。
    # 28日以上過ぎていれば来季の山（次の山）で判定する。
    for peak in sorted(_past_peaks(peaks, today), reverse=True)[:1]:
        since = (today - peak).days
        if since < TIMING_NG_DAYS:
            return "ng", -since, peak
    peak = module.next_peak(peaks, today)
    days = (peak - today).days
    if days < TIMING_NG_DAYS:
        return "ng", days, peak
    if days < TIMING_WARN_DAYS:
        return "warn", days, peak
    return "ok", days, peak


def check_publish_timing(slug, category, today_text, calendar=None):
    """seasons・gift の新規公開で、季節の山（data/advance-pin-calendar.tsv）までの日数を確かめる
    （W43監査の採用指示・GD-0050。--revise は呼ばない）。戻り値: (通すか, 表示する行のリスト)。
    台帳に行が無い記事は対象外にする（行の有無は check-advance-pin-today.py --require-row が止める）。
    判定の読み込みに失敗したときは通さない（黙って素通りさせない）。
    """
    if category not in TIMING_CATEGORIES:
        return True, ["  OK  公開時期の確認（category: %s は対象外）" % category]
    try:
        if calendar is None:
            spec = importlib.util.spec_from_file_location(
                "check_advance_pin_today", os.path.join(SCRIPTS_DIR, "check-advance-pin-today.py"))
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            calendar, _problems = module.load_calendar()
        entry = calendar.get(slug)
        if entry is None:
            return True, ["  OK  公開時期の確認（台帳に行が無いため対象外。行の有無は --require-row が止める）"]
        today = datetime.strptime(today_text, "%Y-%m-%d").date()
        verdict, days, peak = judge_publish_timing(entry["peaks"], today)
    except Exception as e:  # noqa: BLE001
        return False, ["  NG  公開時期の確認（判定に失敗: %s）" % e]
    if verdict == "skip":
        return True, ["  OK  公開時期の確認（山が無い通年の記事のため対象外）"]
    label = ("山 %s まで%d日" % (peak.strftime("%m-%d"), days)) if days >= 0 else (
        "山 %s を%d日過ぎています" % (peak.strftime("%m-%d"), -days))
    if verdict == "ng":
        return False, ["  NG  公開時期の確認: %s（山の前後%d日未満の新規公開は止める）" % (label, TIMING_NG_DAYS),
                       "      %s" % TIMING_NG_ACTION]
    if verdict == "warn":
        return True, ["  OK  公開時期の確認（%s）" % label,
                      "    【警告】山まで%d〜%d日です。標準は6〜8週前（42日以上）。公開が遅れると先行ピンの期間が短くなります"
                      % (TIMING_NG_DAYS, TIMING_WARN_DAYS - 1)]
    return True, ["  OK  公開時期の確認（%s）" % label]


def normalize_updated(text):
    """updated の値を固定文字列に置き換えた本文を返す（updated以外の差分判定用）。"""
    m = RE_FRONTMATTER.match(text)
    if not m:
        return text
    front = m.group(1)
    um = RE_UPDATED.search(front)
    if not um:
        return text
    new_front = front[: um.start(2)] + "<UPDATED>" + front[um.end(2) :]
    return text[: m.start(1)] + new_front + text[m.end(1) :]


def set_updated(text, date_str):
    """updated の値を date_str へ書き換えた本文を返す。updated 行が無ければ None。"""
    m = RE_FRONTMATTER.match(text)
    if not m:
        return None
    front = m.group(1)
    um = RE_UPDATED.search(front)
    if not um:
        return None
    new_front = front[: um.start(2)] + date_str + front[um.end(2) :]
    return text[: m.start(1)] + new_front + text[m.end(1) :]


# --- 記事の審査ゲート（D-0349） ------------------------------------------------

# この日（日本時間）より前の実行ではゲートを無効にする。ゲートを止めたいときは先の日付にする。
ARTICLE_REVIEW_START = "2026-12-13"
ARTICLE_REVIEW_LEDGER = os.path.join(ROOT, "data", "article-review.tsv")
ARTICLE_REVIEW_COLUMNS = ("slug", "kind", "date", "sha256")


def article_review_hash(text):
    """審査の記録とゲートの両方が使う、記事mdのハッシュ（このほかに同じ計算を書かない）。

    対象は frontmatter を含む全文。公開処理が書き換える status・updated の行だけ固定値に置き換え、
    改行を LF にそろえてから sha256 を取る。
    """
    text = text.replace("\r\n", "\n")
    m = RE_FRONTMATTER.match(text)
    if m:
        front = RE_STATUS.sub("status: <STATUS>", m.group(1), count=1)
        front = RE_UPDATED.sub("updated: <UPDATED>", front, count=1)
        text = text[: m.start(1)] + front + text[m.end(1) :]
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_article_reviews(ledger=None):
    """審査の台帳の行を [{列名: 値}, ...] で返す。台帳が無ければ空。"""
    path = ledger or ARTICLE_REVIEW_LEDGER
    if not os.path.isfile(path):
        return []
    rows = []
    for line in read_text(path).splitlines():
        cells = line.split("\t")
        if len(cells) == len(ARTICLE_REVIEW_COLUMNS) and tuple(cells) != ARTICLE_REVIEW_COLUMNS:
            rows.append(dict(zip(ARTICLE_REVIEW_COLUMNS, cells)))
    return rows


def check_article_review(slug, text, kind, dry_run, today, published_text=None, ledger=None):
    """審査の記録（record-article-review.py）が今の本文にあるかを確かめる（D-0349）。

    通すのは、開始日より前・改修で記事mdが公開済みと同一（updated 以外）・台帳にその slug の
    今のハッシュと一致する行がある、のどれか。--dry-run は同じ表示を警告として出して通す
    （審査の前に打つ dry-run では警告が出るのが正常）。台帳を読めないときは通さない。
    戻り値: (通すか, 表示する行のリスト)。
    """
    if today < ARTICLE_REVIEW_START:
        return True, ["  OK  審査の記録の確認（開始日 %s より前のため対象外）" % ARTICLE_REVIEW_START]
    if published_text is not None and normalize_updated(text) == normalize_updated(published_text):
        return True, ["  OK  審査の記録の確認（記事mdが公開済みと同じため対象外）"]
    try:
        recorded = [r for r in load_article_reviews(ledger) if r["slug"] == slug]
        digest = article_review_hash(text)
    except Exception as e:  # noqa: BLE001
        reason = "審査の台帳を確かめられません（%s）" % e
    else:
        for row in recorded:
            if row["sha256"] == digest:
                return True, ["  OK  審査の記録の確認（%s・%s）" % (row["kind"], row["date"])]
        if recorded:
            reason = "審査の記録（最新 %s）のあとに記事mdが変わっています" % recorded[-1]["date"]
        else:
            reason = "審査の記録がありません"
    return dry_run, [
        "  %sHELD_UNREVIEWED_ARTICLE: %s" % ("【警告】" if dry_run else "", slug),
        "      %s。quality-reviewer の「公開可」を得てから、次を実行してください" % reason,
        "      python site/scripts/record-article-review.py %s --kind %s" % (slug, kind),
    ]


def out(text=""):
    print(text)


def abort(message):
    """中断メッセージを表示して終了コード1を返す。"""
    out("【中断】%s" % message)
    return 1


# --- ステップ2: 公開前チェック群 -----------------------------------------------


def record_production_step(kind, **fields):
    """production runのstep記録（D-0235）。公開処理そのものには影響しない。
    記録の失敗で公開を止めないため、例外はすべて握りつぶす。"""
    try:
        path = os.path.join(SCRIPTS_DIR, "production-run.py")
        spec = importlib.util.spec_from_file_location("production_run", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.record_step(kind, **fields)
    except Exception:
        pass


def fix_quick_table_anchors(slug):
    """新規公開のチェック前に、下書きの表の1列目へアンカーを自動で付ける（L049）。

    check-anchor-consistency.py <slug> --fix を呼び、付けた行を1行ずつ出す。--revise では呼ばない
    （公開済みの記事を頼まれずに変えないため）。失敗しても止めない（後段のチェックが判定する）。
    """
    try:
        result = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS_DIR, "check-anchor-consistency.py"), slug, "--fix"],
            cwd=ROOT,
            capture_output=True,
            timeout=CHECK_TIMEOUT,
        )
    except Exception as e:
        out("  アンカー自動付与: 実行に失敗（%s）。後段のチェックで判定します" % e)
        return
    text = result.stdout.decode("utf-8", errors="replace") if result.stdout else ""
    for line in text.splitlines():
        out("  " + line)


def run_checks(slug, attempt=None, checks=None):
    """公開前チェックを順に実行する。1本でも落ちたらFalseを返す。

    attempt は呼び出し元が渡す記録用の辞書で、落ちたチェック名を書き戻す
    （D-0235）。標準出力・終了コードはこの引数の有無で変わらない。
    checks を省略すると PRE_PUBLISH_CHECKS を使う。--revise は
    REVISE_PUBLISH_CHECKS 由来の _revise_checks() の結果を明示的に渡す。
    """
    if checks is None:
        checks = PRE_PUBLISH_CHECKS
    for script_name, takes_slug, extra_args in checks:
        script_path = os.path.join(SCRIPTS_DIR, script_name)
        cmd = [sys.executable, script_path]
        if takes_slug:
            cmd.append(slug)
        cmd.extend(extra_args)
        label = script_name + ((" " + slug) if takes_slug else "")
        if extra_args:
            label += " " + " ".join(extra_args)
        try:
            result = subprocess.run(
                cmd,
                cwd=ROOT,
                capture_output=True,
                timeout=CHECK_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            out("  NG  %s（タイムアウト %d秒）" % (label, CHECK_TIMEOUT))
            if attempt is not None:
                attempt["failed_check"] = script_name
            return False
        except Exception as e:
            out("  NG  %s（実行に失敗: %s）" % (label, e))
            if attempt is not None:
                attempt["failed_check"] = script_name
            return False

        stdout_text = result.stdout.decode("utf-8", errors="replace") if result.stdout else ""
        stderr_text = result.stderr.decode("utf-8", errors="replace") if result.stderr else ""

        if result.returncode == 0:
            out("  OK  %s" % label)
            # 通ったチェックが出す【警告】（--revise の判定Y新型など）は隠さず1行ずつ出す
            for line in stdout_text.splitlines():
                if line.startswith("【警告】"):
                    out("    " + line)
            continue

        if attempt is not None:
            attempt["failed_check"] = script_name
        out("  NG  %s（終了コード: %d）" % (label, result.returncode))
        out("  --- %s の出力 ---" % script_name)
        for line in (stdout_text or stderr_text).rstrip("\n").splitlines():
            out("  " + line)
        out("  ---")
        return False
    return True


# --- ステップ3: status書き換え -------------------------------------------------


def read_text(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def normalize_line_endings(draft_path, slug):
    """下書きの CRLF を LF にそろえる（教訓 L032）。検査・差分・status書き換えの前に呼ぶ。

    記事を Python やエディタで書き換えると CRLF 化し、status 行の検出や差分判定が崩れるため。
    そろえたときだけ1行出す。戻り値: そろえたら True。
    """
    with open(draft_path, "rb") as f:
        raw = f.read()
    if b"\r\n" not in raw:
        return False
    with open(draft_path, "wb") as f:
        f.write(raw.replace(b"\r\n", b"\n"))
    out("  CRLFをLFにそろえました: output/articles/%s.md（%d行）" % (slug, raw.count(b"\r\n")))
    return True


def current_status(draft_path):
    """(status文字列, エラーメッセージ) を返す。読めない場合は (None, 理由)。"""
    text = read_text(draft_path)
    m = RE_FRONTMATTER.match(text)
    if not m:
        return None, "frontmatter（--- で囲まれた先頭ブロック）が見つかりません"
    sm = RE_STATUS.search(m.group(1))
    if not sm:
        return None, "frontmatter に status 行が見つかりません"
    return sm.group(2), None


def set_published(draft_path):
    """statusをpublishedへ書き換える。既にpublishedなら書き換えない。"""
    text = read_text(draft_path)
    m = RE_FRONTMATTER.match(text)
    front = m.group(1)
    sm = RE_STATUS.search(front)
    new_front = front[: sm.start()] + sm.group(1) + "published" + front[sm.end() :]
    write_text(draft_path, text[: m.start(1)] + new_front + text[m.end(1) :])


# --- ステップ5・6: git ---------------------------------------------------------


def git(*args):
    return subprocess.run(
        ["git", "-C", SITE] + list(args),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=GIT_TIMEOUT,
    )


def untracked_images(slug):
    """public/images/<slug>/ 配下の未追跡ファイル（siteからの相対パス）を返す。"""
    rel_dir = "public/images/%s" % slug
    if not os.path.isdir(os.path.join(SITE, "public", "images", slug)):
        return []
    result = git("ls-files", "--others", "--exclude-standard", "--", rel_dir)
    if result.returncode != 0:
        return []
    return [line for line in result.stdout.splitlines() if line.strip()]


REVISE_IMAGE_NAMES = ("hero.webp", "thumb.webp")


def changed_revise_images(slug):
    """--revise で記事と一緒に add する画像を返す（siteからの相対パス）。
    public/images/<slug>/ の hero.webp・thumb.webp のうち、git status で変更あり
    （未追跡・変更・削除）のものだけ。Pin画像・他の画像は対象にしない。
    """
    paths = ["public/images/%s/%s" % (slug, name) for name in REVISE_IMAGE_NAMES]
    result = git("status", "--porcelain", "--", *paths)
    if result.returncode != 0:
        return []
    return [line[3:].strip() for line in result.stdout.splitlines() if len(line) > 3]


def diff_text(old_text, new_text, old_label, new_label):
    """unified diffを1つの文字列で返す（difflib）。"""
    return "".join(
        difflib.unified_diff(
            old_text.splitlines(keepends=True),
            new_text.splitlines(keepends=True),
            fromfile=old_label,
            tofile=new_label,
        )
    )


def out_lines(text):
    for line in text.rstrip("\n").splitlines():
        out("  " + line)


def ahead_count():
    """origin/main より何コミット先行しているか。判定できなければNone。"""
    result = git("rev-list", "--count", "@{u}..HEAD")
    if result.returncode != 0:
        return None
    try:
        return int(result.stdout.strip())
    except ValueError:
        return None


# --- メイン --------------------------------------------------------------------


MARKER_SCRIPT = os.path.join(SCRIPTS_DIR, "record-lesson.py")


def mark_daily_session():
    """教訓リストのセッションマーカーを作る（D-0163）。
    このスクリプトは日次フローでしか実行されないため、実行された事実を
    「今日は日次セッションである」ことの根拠として record-lesson.py へ渡す。
    マーカーの失敗で本来の処理が止まるのは本末転倒のため、例外・非ゼロ終了は
    すべて握りつぶし、呼び出し元の動作には一切影響させない。
    """
    try:
        subprocess.run(
            [sys.executable, MARKER_SCRIPT, "mark"],
            capture_output=True,
            timeout=15,
        )
    except Exception:
        pass


def posts_head_problem(slug):
    """posts側の対象記事が git の HEAD と違えば、止める理由の文を返す（同じなら None・L096・D-0328）。

    改修の正規経路は output/articles/ 側の下書きを直すことで、posts側を直接編集すると
    公開前チェックを通らない変更が --revise のコピーで紛れ込む・上書きされるため、
    --prepare-revise と --revise の入口で止める。git の判定に失敗したときも止める（黙って通さない）。
    """
    rel = "src/content/posts/%s.md" % slug
    try:
        result = git("status", "--porcelain", "--untracked-files=all", "--", rel)
    except Exception as e:  # noqa: BLE001
        return "site/%s が git の HEAD と同じか確かめられません（%s）" % (rel, e)
    if result.returncode != 0:
        return "site/%s が git の HEAD と同じか確かめられません（%s）" % (rel, (result.stderr or result.stdout).strip())
    status = result.stdout.strip()
    if not status:
        return None
    return (
        "site/%s が git の HEAD と違います（git status: %s・L096）。posts側を直接編集しないでください。"
        "posts側の変更を戻して（git -C site checkout -- %s）、"
        "python site/scripts/publish-article.py --prepare-revise %s からやり直してください"
        "（記事の修正は output/articles/%s.md で行います）" % (rel, status, rel, slug, slug)
    )


def _run_prepare_revise(rest_args):
    """--prepare-revise <slug>: posts側の内容を下書きとして用意する。"""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    # 改修は新規記事の枠と置き換えて日次で回すため、日次フロー実行の記録を残す（D-0268）。
    # 失敗しても処理は止めない（mark_daily_session は例外を握りつぶす）。
    mark_daily_session()

    if len(rest_args) != 1 or rest_args[0].startswith("-"):
        out(__doc__)
        return 1

    slug = rest_args[0]
    draft_path = os.path.join(DRAFTS_DIR, "%s.md" % slug)
    published_path = os.path.join(POSTS_DIR, "%s.md" % slug)

    out("=== publish-article.py --prepare-revise %s ===" % slug)

    out("1. 公開済みの存在確認: site/src/content/posts/%s.md" % slug)
    if not os.path.isfile(published_path):
        return abort(
            "site/src/content/posts/%s.md が見つかりません。この記事はまだ公開されていません"
            % slug
        )
    head_problem = posts_head_problem(slug)
    if head_problem:
        return abort(head_problem)
    out("  OK（git の HEAD と同じ）")

    published_text = read_text(published_path)

    if not os.path.isfile(draft_path):
        out("2. 下書きが無いため、公開済みの内容をそのまま output/articles/%s.md へ複製します" % slug)
        write_text(draft_path, published_text)
        out("  完了: output/articles/%s.md" % slug)
        out("=== --prepare-revise 完了 ===")
        return 0

    draft_text = read_text(draft_path)
    out("2. 既存の下書きと公開済み内容を比較します")
    if draft_text == published_text:
        out("  OK  下書きは公開済み内容と同一です。そのまま --revise へ進められます")
        out("=== --prepare-revise 完了（変更なし） ===")
        return 0

    out("  下書きが公開済み内容と異なります。下書きは上書きしていません")
    out("  --- 差分（site/src/content/posts/ → output/articles/） ---")
    out_lines(
        diff_text(
            published_text,
            draft_text,
            "site/src/content/posts/%s.md" % slug,
            "output/articles/%s.md" % slug,
        )
    )
    out("  ---")
    return abort(
        "output/articles/%s.md が公開済み内容と異なるため中断しました。"
        "どちらが新しいかは判断せず、内容を確認してください" % slug
    )


def _revise_checks(published_path):
    """--revise 用のチェック群と、公開中の商品点数Nを返す（Nが数えられなければNone）。

    商品リンクの基準は「公開中の点数から減らさない（上限3）」。数え方は
    check-product-link-presence.py の count_products を再利用する（複製しない）。
    """
    path = os.path.join(SCRIPTS_DIR, "check-product-link-presence.py")
    spec = importlib.util.spec_from_file_location("check_product_link_presence", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _, body = module.split_frontmatter(read_text(published_path))
    n = module.count_products(body)
    checks = []
    for name, takes_slug, extra_args in REVISE_PUBLISH_CHECKS:
        if name == "check-product-link-presence.py":
            if n == 0:
                # --min は1以上のみ。公開中0点なら減ることは無いので点数は見ず、PR表記だけ検査する
                extra_args = ["--pr-line-only"]
            else:
                extra_args = ["--min", str(min(3, n))]
        elif name == "check-anchor-consistency.py":
            # 比較表の項目と見出しのアンカー（L049・D-0329）は、--revise では警告にとどめる
            # （既存記事の改修を、関係のない表で止めないため。新規公開はNG）
            extra_args = ["--revise"]
        elif name == "check-fact-source.py" and (name, takes_slug, extra_args) != ADVICE_CHECK:
            # 判定Yの新型（型4〜14）は公開済みの記事に該当が多いため、--revise では警告にとどめる
            # （助言の候補の処置 --advice は --revise でもNGのまま。引数を書き換えない・D-0328）
            extra_args = ["--revise"]
        checks.append((name, takes_slug, extra_args))
    return checks, n


def _run_revise(rest_args):
    """--revise <slug> [--dry-run]: 公開済み記事を修正・再公開する。"""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    rest_args, today_arg, today_err = pop_today_arg(list(rest_args))
    if today_err:
        return abort(today_err)
    dry_run = "--dry-run" in rest_args
    positional = [a for a in rest_args if not a.startswith("-")]
    unknown = [a for a in rest_args if a.startswith("-") and a != "--dry-run"]
    if len(positional) != 1 or unknown:
        out(__doc__)
        return 1

    slug = positional[0]
    draft_path = os.path.join(DRAFTS_DIR, "%s.md" % slug)
    published_path = os.path.join(POSTS_DIR, "%s.md" % slug)

    out("=== publish-article.py --revise %s%s ===" % (slug, "（--dry-run）" if dry_run else ""))

    out("1. 公開済みの存在確認: site/src/content/posts/%s.md" % slug)
    if not os.path.isfile(published_path):
        return abort(
            "site/src/content/posts/%s.md が見つかりません。この記事はまだ公開されていません。"
            "新規公開は python site/scripts/publish-article.py %s で行ってください" % (slug, slug)
        )
    head_problem = posts_head_problem(slug)
    if head_problem:
        return abort(head_problem + "。以降の処理（コピー・commit・push）は一切実行していません")
    out("  OK（git の HEAD と同じ）")

    if not os.path.isfile(draft_path):
        return abort(
            "output/articles/%s.md が見つかりません。"
            "先に python site/scripts/publish-article.py --prepare-revise %s を実行してください"
            % (slug, slug)
        )
    normalize_line_endings(draft_path, slug)

    status, err = current_status(draft_path)
    if err:
        return abort("output/articles/%s.md の %s" % (slug, err))
    if status != "published":
        return abort(
            "output/articles/%s.md の status が published ではありません（%s）。"
            "この記事は公開済みのため、下書きの status は published のまま修正してください"
            % (slug, status)
        )

    launch_ok, launch_line = check_drink_launch(draft_path)
    if not launch_ok and check_drink_launch(published_path)[0]:
        out(launch_line)
        return abort("公開中の記事を公開開始前の飲みものへ変える改修のため、以降の処理（コピー・commit・push）は一切実行していません")

    out("  週3本の確認（10〜12月の gift・seasons 週3本・GD-0043）")
    quota_ok, quota_line = check_category_quota(
        read_category(published_path), True, today_arg, drink=read_drink(published_path))
    out(quota_line)
    if not quota_ok:
        return abort("週3本の確認に失敗したため、以降の処理（コピー・commit・push）は一切実行していません")

    published_text = read_text(published_path)
    draft_text = read_text(draft_path)
    if normalize_updated(draft_text) == normalize_updated(published_text):
        return abort(
            "output/articles/%s.md は site/src/content/posts/%s.md と差分がありません"
            "（updated の行は差分に数えません）" % (slug, slug)
        )
    # 再公開日（日本時間）を updated に反映する（D-0250）。下書きの updated が何であっても上書きする。
    revised_date = today_jst()
    draft_text = set_updated(draft_text, revised_date)
    if draft_text is None:
        return abort("output/articles/%s.md の frontmatter に updated 行が見つかりません" % slug)
    diff = diff_text(
        published_text,
        draft_text,
        "site/src/content/posts/%s.md" % slug,
        "output/articles/%s.md" % slug,
    )

    out("2. 公開前チェック群（Pin・SNS投稿文関連の3本と季節の山の台帳の行チェックを除いた6本）")
    revise_checks, published_products = _revise_checks(published_path)
    out("  商品リンク基準: 公開中の点数（%d点）以上（上限3）" % published_products)
    if not run_checks(slug, checks=revise_checks):
        return abort("公開前チェックに失敗したため、以降の処理（コピー・commit・push）は一切実行していません")
    reviewed, review_lines = check_article_review(
        slug, draft_text, "revise", dry_run, today_arg or today_jst(), published_text)
    for line in review_lines:
        out(line)
    if not reviewed:
        return abort("審査の記録が無いため、以降の処理（コピー・commit・push）は一切実行していません")

    out("3. 変更差分")
    out_lines(diff)

    add_targets = ["src/content/posts/%s.md" % slug] + changed_revise_images(slug)

    if dry_run:
        out("4. [dry-run] updated を %s へ更新し、site/src/content/posts/%s.md へ上書きコピーする" % (revised_date, slug))
        out(
            "5. [dry-run] git add -- %s → git commit -m \"revise: %s\""
            % (" ".join(add_targets), slug)
        )
        out("   add 対象: 記事ファイル + 変更のあった hero・thumb 画像（%d件）" % (len(add_targets) - 1))
        for target in add_targets:
            out("   - %s" % target)
        out("6. [dry-run] git push")
        out("=== dry-run 完了（4〜6は実行していません） ===")
        return 0

    # 4. updated を再公開日へ書き換え（下書き側）→コピー
    write_text(draft_path, draft_text)
    out("4. updated を %s（日本時間の再公開日）へ更新: output/articles/%s.md" % (revised_date, slug))
    shutil.copyfile(draft_path, published_path)
    out("   コピー完了: site/src/content/posts/%s.md" % slug)

    # 5. add・commit（記事ファイルと、変更のあった hero・thumb 画像。Pin画像はrevise対象外）
    result = git("add", "--", *add_targets)
    if result.returncode != 0:
        return abort("git add に失敗しました: %s" % (result.stderr or result.stdout).strip())
    out("5. git add: %s" % " ".join(add_targets))

    staged = git("diff", "--cached", "--quiet")
    if staged.returncode == 0:
        out("   ステージ対象に差分が無いため commit をスキップ")
    elif staged.returncode == 1:
        result = git("commit", "-m", "revise: %s" % slug)
        if result.returncode != 0:
            return abort("git commit に失敗しました: %s" % (result.stderr or result.stdout).strip())
        out("   git commit: revise: %s" % slug)
    else:
        return abort("git diff --cached の判定に失敗しました: %s" % (staged.stderr or staged.stdout).strip())

    # 6. push
    ahead = ahead_count()
    if ahead == 0:
        out("6. git push は差分なしのためスキップ（origin/main と同一）")
    else:
        result = git("push")
        if result.returncode != 0:
            return abort("git push に失敗しました: %s" % (result.stderr or result.stdout).strip())
        out("6. git push 完了")
        push_out = (result.stdout + result.stderr).strip()
        for line in push_out.splitlines():
            out("   " + line)

    for line in complete_ctr_row(slug, published_text, draft_text):
        out(line)
    out("=== 再公開完了: %s ===" % slug)
    out("再公開のため prune-used-ideas・post-pins-to-pinterest・post-pins-to-buffer は実行しない")
    return 0


def _load_allowed_categories():
    """categories.ts の CATEGORY_SLUGS を返す（check-article-portability.py の読み取りを再利用する）。"""
    path = os.path.join(SCRIPTS_DIR, "check-article-portability.py")
    spec = importlib.util.spec_from_file_location("check_article_portability", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.load_category_slugs()


def _parse_recategorize_map(map_path):
    """対応表（slug<TAB>category）を読む。(list of (slug, category), エラー文言) を返す。"""
    if not os.path.isfile(map_path):
        return None, "対応表が見つかりません: %s" % map_path
    rows = []
    seen = set()
    for no, raw in enumerate(read_text(map_path).splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
            return None, "対応表 %d行目が「slug<TAB>category」の形ではありません: %s" % (no, raw)
        slug, category = parts[0].strip(), parts[1].strip()
        if slug in seen:
            return None, "対応表に同じslugが2回あります: %s" % slug
        seen.add(slug)
        rows.append((slug, category))
    if not rows:
        return None, "対応表に有効な行がありません"
    return rows, None


def _replace_category(text, new_category):
    """本文の category の1行だけを置き換える。(新しい本文, エラー文言) を返す。

    置き換え後が元の本文と category の1行以外で一致することを行単位で確認する。
    """
    m = RE_FRONTMATTER.match(text)
    if not m:
        return None, "frontmatterが見つかりません"
    front = m.group(1)
    cm = RE_CATEGORY.search(front)
    if not cm:
        return None, "category 行が見つかりません"
    new_front = front[: cm.start(2)] + new_category + front[cm.end(2) :]
    new_text = text[: m.start(1)] + new_front + text[m.end(1) :]
    old_lines = text.splitlines(keepends=True)
    new_lines = new_text.splitlines(keepends=True)
    if len(old_lines) != len(new_lines):
        return None, "行数が変わりました"
    changed = [i for i, (a, b) in enumerate(zip(old_lines, new_lines)) if a != b]
    if len(changed) > 1:
        return None, "category 以外の行も変わりました（%d行）" % len(changed)
    if changed and not old_lines[changed[0]].lstrip().startswith("category:"):
        return None, "category 以外の行が変わりました（%d行目）" % (changed[0] + 1)
    return new_text, None


def _run_build():
    """astro build を実行する。(成功か, 出力末尾) を返す。"""
    try:
        result = subprocess.run(
            ["node", os.path.join(SITE, "node_modules", "astro", "astro.js"), "build"],
            cwd=SITE,
            capture_output=True,
            timeout=BUILD_TIMEOUT,
        )
    except Exception as e:
        return False, "ビルドの実行に失敗: %s" % e
    text = (result.stdout or b"").decode("utf-8", errors="replace") + (result.stderr or b"").decode(
        "utf-8", errors="replace"
    )
    return result.returncode == 0, "\n".join(text.rstrip("\n").splitlines()[-15:])


def _run_recategorize(rest_args):
    """--recategorize <対応表> [--dry-run]: 公開済み記事の category の行だけを一括で書き換える（D-0247）。"""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    dry_run = "--dry-run" in rest_args
    positional = [a for a in rest_args if not a.startswith("-")]
    unknown = [a for a in rest_args if a.startswith("-") and a != "--dry-run"]
    if len(positional) != 1 or unknown:
        out(__doc__)
        return 1

    out("=== publish-article.py --recategorize %s%s ===" % (positional[0], "（--dry-run）" if dry_run else ""))

    out("1. 対応表の検査")
    rows, err = _parse_recategorize_map(positional[0])
    if err:
        return abort(err)
    allowed = _load_allowed_categories()
    if not allowed:
        return abort("categories.ts から CATEGORY_SLUGS を読み取れませんでした")
    for slug, category in rows:
        if category not in allowed:
            return abort("%s: category '%s' は許可値（%s）にありません" % (slug, category, ", ".join(allowed)))
        if not os.path.isfile(os.path.join(POSTS_DIR, "%s.md" % slug)):
            return abort("site/src/content/posts/%s.md が見つかりません（公開済みの記事だけが対象です）" % slug)
    rel_paths = ["src/content/posts/%s.md" % slug for slug, _ in rows]
    status = git("status", "--porcelain", "--", *rel_paths)
    if status.returncode != 0:
        return abort("git status に失敗しました: %s" % (status.stderr or status.stdout).strip())
    if status.stdout.strip():
        return abort("対象記事に未commitの変更があります。先に片付けてください:\n" + status.stdout.rstrip())
    out("  OK  %d件" % len(rows))

    out("2. category の1行だけを置き換えた本文を作る")
    plans = []  # (slug, old_text, new_text, old_category, new_category, draft_action)
    for slug, category in rows:
        published_path = os.path.join(POSTS_DIR, "%s.md" % slug)
        old_text = read_text(published_path)
        old_category = read_category(published_path)
        if old_category == category:
            out("  変更なし  %s（すでに %s）" % (slug, category))
            continue
        new_text, err = _replace_category(old_text, category)
        if err:
            return abort("%s: %s。何も書き換えていません" % (slug, err))
        draft_path = os.path.join(DRAFTS_DIR, "%s.md" % slug)
        if not os.path.isfile(draft_path):
            draft_action = "なし"
        elif read_text(draft_path) == old_text:
            draft_action = "揃える"
        else:
            draft_action = "飛ばす"
        plans.append((slug, old_text, new_text, old_category, category, draft_action))
        out("  %s: %s → %s（下書き: %s）" % (slug, old_category, category, draft_action))
    if not plans:
        out("=== 変更対象がありません ===")
        return 0
    skipped = [p[0] for p in plans if p[5] == "飛ばす"]
    if skipped:
        out("  下書きが公開済みと異なるため触らない記事（%d件）: %s" % (len(skipped), ", ".join(skipped)))

    if dry_run:
        out("3. [dry-run] 書き換え・チェック・ビルド・commit・push は実行していません")
        out("=== dry-run 完了（変更対象 %d件） ===" % len(plans))
        return 0

    # 3. 書き換え（失敗時に戻せるよう元の本文を保持している）
    written = []  # (path, old_text)

    def rollback():
        for path, old in written:
            write_text(path, old)

    for slug, old_text, new_text, _oc, _nc, draft_action in plans:
        published_path = os.path.join(POSTS_DIR, "%s.md" % slug)
        write_text(published_path, new_text)
        written.append((published_path, old_text))
        if draft_action == "揃える":
            draft_path = os.path.join(DRAFTS_DIR, "%s.md" % slug)
            write_text(draft_path, new_text)
            written.append((draft_path, old_text))
    out("3. 書き換え完了（公開済み %d件・下書きを揃えたもの %d件）" % (len(plans), sum(1 for p in plans if p[5] == "揃える")))

    # 4. チェックとビルド
    out("4. portability チェックとビルド")
    ng = False
    for slug, *_rest in plans:
        result = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS_DIR, "check-article-portability.py"), slug],
            cwd=ROOT,
            capture_output=True,
            timeout=CHECK_TIMEOUT,
        )
        if result.returncode != 0:
            out("  NG  check-article-portability.py %s" % slug)
            out_lines((result.stdout or b"").decode("utf-8", errors="replace"))
            ng = True
            break
    if not ng:
        out("  OK  check-article-portability.py（%d件）" % len(plans))
        ok, tail = _run_build()
        if not ok:
            out("  NG  astro build")
            out_lines(tail)
            ng = True
        else:
            out("  OK  astro build")
    if ng:
        rollback()
        return abort("チェックまたはビルドに失敗したため、書き換えをすべて元に戻しました（commit・pushは実行していません）")

    # 5. add・commit（1回）・push（1回）
    staged_before = git("diff", "--cached", "--name-only")
    if staged_before.returncode != 0:
        rollback()
        return abort("git diff --cached に失敗しました。書き換えを元に戻しました")
    foreign = [f for f in staged_before.stdout.split() if f not in rel_paths]
    if foreign:
        rollback()
        return abort("対象以外のファイルがステージされています（%s）。書き換えを元に戻しました" % ", ".join(foreign))
    result = git("add", "--", *rel_paths)
    if result.returncode != 0:
        return abort("git add に失敗しました: %s" % (result.stderr or result.stdout).strip())
    out("5. git add: %d件" % len(rel_paths))
    result = git("commit", "-m", "recategorize: %d記事" % len(plans))
    if result.returncode != 0:
        return abort("git commit に失敗しました: %s" % (result.stderr or result.stdout).strip())
    out("   git commit: recategorize: %d記事" % len(plans))
    result = git("push")
    if result.returncode != 0:
        return abort("git push に失敗しました: %s" % (result.stderr or result.stdout).strip())
    out("6. git push 完了")
    for line in (result.stdout + result.stderr).strip().splitlines():
        out("   " + line)
    out("=== カテゴリ変更完了: %d記事 ===" % len(plans))
    return 0


# --- 楽天アフィリエイトへの一括移行（--migrate-rakuten・D-0261） ---------------

MIGRATION_DIR = os.path.join(ROOT, "output", "product-images", "_migration")
PUBLIC_IMAGES_DIR = os.path.join(SITE, "public", "images")
RE_MOSHIMO_URL = re.compile(r"https?://[^\s\)\"'\]<>]*af\.moshimo\.com[^\s\)\"'\]<>]*")
RE_RAKUTEN_LINK = re.compile(
    r"https://hb\.afl\.rakuten\.co\.jp/ichiba/[0-9a-f]{8}(?:\.[0-9a-f]{8}){3}/"
    r"\?pc=([A-Za-z0-9%._~!*'()-]+)&link_type=picttext&ut=[A-Za-z0-9%]+"
)
RE_ANY_PRODUCT_URL = re.compile(
    r"https?://[^\s\)\"'\]<>]*(?:af\.moshimo\.com|hb\.afl\.rakuten\.co\.jp)[^\s\)\"'\]<>]*"
)
RE_PRODUCT_IMAGE_LINE = re.compile(r"\[!\[[^\]]*\]\(/images/([a-z0-9-]+)/products/(\d+)\.webp\)\]\(([^)]+)\)")
MIGRATE_MODES = ("image", "text", "keep", "keep-text")
KEEP_LINK_MODES = ("keep", "keep-text")      # もしものリンクを残す
DROP_IMAGE_MODES = ("text", "keep-text")     # 画像の行を消して文字リンクにする


def _moshimo_item(url):
    """もしものURLの url= にある楽天の商品URL（無ければ None）。"""
    from urllib.parse import parse_qs, urlparse

    values = parse_qs(urlparse(url).query).get("url")
    return values[0] if values else None


def _strip_query(url):
    from urllib.parse import urlsplit, urlunsplit

    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc, p.path, "", ""))


def _parse_migrate_plan(plan_path):
    """移行計画を読む。({slug: {item_url_raw: dict}}, エラー文言) を返す。"""
    if not os.path.isfile(plan_path):
        return None, "移行計画が見つかりません: %s" % plan_path
    lines = read_text(plan_path).splitlines()
    header = lines[0].split("\t") if lines else []
    need = ["slug", "item_url_raw", "affiliate_url", "mode", "image_seqs", "reason"]
    if header != need:
        return None, "移行計画の見出し行が違います（必要: %s）" % " ".join(need)
    plan = {}
    for no, raw in enumerate(lines[1:], start=2):
        if not raw.strip():
            continue
        cols = raw.split("\t")
        if len(cols) != len(need):
            return None, "移行計画 %d行目の列数が違います" % no
        row = dict(zip(need, cols))
        if row["mode"] not in MIGRATE_MODES:
            return None, "移行計画 %d行目の mode が不正です: %s" % (no, row["mode"])
        if row["mode"] not in KEEP_LINK_MODES:
            m = RE_RAKUTEN_LINK.fullmatch(row["affiliate_url"])
            if not m:
                return None, "移行計画 %d行目のリンクが楽天アフィリエイトの形ではありません" % no
            from urllib.parse import unquote

            if unquote(m.group(1)) != _strip_query(row["item_url_raw"]):
                return None, "移行計画 %d行目のリンクの pc が商品URLと違います" % no
        row["seqs"] = [s for s in row["image_seqs"].split(",") if s]
        items = plan.setdefault(row["slug"], {})
        if row["item_url_raw"] in items:
            return None, "移行計画に同じ記事×商品が2回あります: %s %s" % (row["slug"], row["item_url_raw"])
        items[row["item_url_raw"]] = row
    if not plan:
        return None, "移行計画に有効な行がありません"
    return plan, None


def _product_lines(text):
    return [l for l in text.splitlines() if "af.moshimo.com" in l or "/products/" in l or "hb.afl.rakuten.co.jp" in l]


def _migrate_text(text, slug, items):
    """本文を書き換える。(新しい本文, 置き換えたURL数, 消した画像の連番, エラー文言) を返す。

    変えてよいのは「もしものURLを同じ商品の楽天のリンクにする」「mode=text の商品の画像の行と
    直後の空行を消す」だけ。書き換えた後に、元の本文と行単位で照合し直す（_verify_migration）。
    """
    unknown = []
    count = [0]

    def sub(mm):
        item = _moshimo_item(mm.group(0))
        row = items.get(item)
        if row is None:
            unknown.append(item or mm.group(0))
            return mm.group(0)
        if row["mode"] in KEEP_LINK_MODES:
            return mm.group(0)
        count[0] += 1
        return row["affiliate_url"]

    out_lines_ = []
    removed = []  # (元の行番号, 連番)
    drop_blank_after = None
    for no, line in enumerate(text.splitlines(keepends=True)):
        if drop_blank_after is not None and no == drop_blank_after + 1 and line.strip() == "":
            removed.append((no, None))
            continue
        m = RE_PRODUCT_IMAGE_LINE.fullmatch(line.strip())
        if m and "af.moshimo.com" in m.group(3):
            row = items.get(_moshimo_item(m.group(3)))
            if row is not None and row["mode"] in DROP_IMAGE_MODES:
                if m.group(1) != slug or m.group(2) not in row["seqs"]:
                    return None, 0, [], "%d行目の画像の連番が計画と違います" % (no + 1)
                removed.append((no, m.group(2)))
                drop_blank_after = no
                continue
        out_lines_.append(RE_MOSHIMO_URL.sub(sub, line))
    if unknown:
        return None, 0, [], "計画に無い商品のもしものリンクがあります: %s" % ", ".join(sorted(set(unknown)))
    new_text = "".join(out_lines_)
    err = _verify_migration(text, new_text, slug, items, removed)
    if err:
        return None, 0, [], err
    return new_text, count[0], [seq for _no, seq in removed if seq], None


def _verify_migration(old_text, new_text, slug, items, removed):
    """書き換えの前後を行単位で照合する。外れていればエラー文言、問題なければ None。"""
    from urllib.parse import unquote

    old_lines = old_text.splitlines(keepends=True)
    new_lines = new_text.splitlines(keepends=True)
    removed_nos = {no for no, _seq in removed}
    for no, seq in removed:
        line = old_lines[no]
        if seq is None:
            if line.strip() != "" or (no - 1) not in removed_nos:
                return "%d行目: 消してよいのは画像の行の直後の空行だけです" % (no + 1)
            continue
        m = RE_PRODUCT_IMAGE_LINE.fullmatch(line.strip())
        if not m or items.get(_moshimo_item(m.group(3)), {}).get("mode") not in DROP_IMAGE_MODES:
            return "%d行目: 消してよいのは文字リンクにする商品の画像の行だけです" % (no + 1)
    kept = [l for no, l in enumerate(old_lines) if no not in removed_nos]
    if len(kept) != len(new_lines):
        return "行数が合いません（元 %d行・消した %d行・後 %d行）" % (len(old_lines), len(removed_nos), len(new_lines))
    for i, (a, b) in enumerate(zip(kept, new_lines)):
        if RE_ANY_PRODUCT_URL.sub("<AFF>", a) != RE_ANY_PRODUCT_URL.sub("<AFF>", b):
            return "商品リンク以外の文字が変わった行があります: %s" % b.strip()[:80]
        ua = RE_ANY_PRODUCT_URL.findall(a)
        ub = RE_ANY_PRODUCT_URL.findall(b)
        if len(ua) != len(ub):
            return "商品リンクの数が変わった行があります: %s" % b.strip()[:80]
        for x, y in zip(ua, ub):
            if x == y:
                continue
            item = _moshimo_item(x)
            m = RE_RAKUTEN_LINK.fullmatch(y)
            if item is None or not m or unquote(m.group(1)) != _strip_query(item):
                return "別の商品のリンクに置き換わった行があります: %s" % b.strip()[:80]
    return None


def _image_size(path):
    from PIL import Image

    with Image.open(path) as im:
        return im.size


def _run_check(script, args):
    result = subprocess.run(
        [sys.executable, os.path.join(SCRIPTS_DIR, script)] + args,
        cwd=ROOT,
        capture_output=True,
        timeout=CHECK_TIMEOUT,
    )
    return result.returncode == 0, (result.stdout or b"").decode("utf-8", errors="replace")


def _run_migrate_rakuten(rest_args):
    """--migrate-rakuten <plan.tsv> [--dry-run] [--with <path> ...]（D-0261）。"""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    dry_run = "--dry-run" in rest_args
    args = [a for a in rest_args if a != "--dry-run"]
    with_paths = []
    if "--with" in args:
        i = args.index("--with")
        with_paths = args[i + 1 :]
        args = args[:i]
        if not with_paths:
            out(__doc__)
            return 1
    if len(args) != 1 or args[0].startswith("-"):
        out(__doc__)
        return 1
    for p in with_paths:
        if p.startswith("-") or ".." in p.replace("\\", "/").split("/") or os.path.isabs(p):
            return abort("--with には site からの相対パスを指定してください: %s" % p)

    out("=== publish-article.py --migrate-rakuten %s%s ===" % (args[0], "（--dry-run）" if dry_run else ""))

    out("1. 計画の検査")
    plan, err = _parse_migrate_plan(args[0])
    if err:
        return abort(err)
    for slug, items in plan.items():
        if not os.path.isfile(os.path.join(POSTS_DIR, "%s.md" % slug)):
            return abort("site/src/content/posts/%s.md が見つかりません" % slug)
        for row in items.values():
            if row["mode"] != "image":
                continue
            for seq in row["seqs"]:
                cand = os.path.join(MIGRATION_DIR, "candidates", slug, "%s.webp" % seq)
                if not os.path.isfile(cand):
                    return abort("差し替え画像がありません: %s" % os.path.relpath(cand, ROOT))
                if _image_size(cand) != (400, 400):
                    return abort("差し替え画像が400×400ではありません: %s" % os.path.relpath(cand, ROOT))
    rel_posts = ["src/content/posts/%s.md" % s for s in plan]
    rel_images_dirs = ["public/images/%s/products" % s for s in plan]
    status = git("status", "--porcelain", "--", *(rel_posts + rel_images_dirs))
    if status.returncode != 0:
        return abort("git status に失敗しました: %s" % (status.stderr or status.stdout).strip())
    if status.stdout.strip():
        return abort("対象に未commitの変更があります。先に片付けてください:\n" + status.stdout.rstrip())
    out("  OK  %d記事・記事×商品 %d組" % (len(plan), sum(len(v) for v in plan.values())))

    out("2. 本文の書き換え（行単位で照合）")
    jobs = []  # (slug, old, new, n_urls, removed_seqs, draft_action, draft_new)
    total_urls = 0
    for slug in sorted(plan):
        items = plan[slug]
        published_path = os.path.join(POSTS_DIR, "%s.md" % slug)
        old = read_text(published_path)
        new, n_urls, removed_seqs, err = _migrate_text(old, slug, items)
        if err:
            return abort("%s: %s。何も書き換えていません" % (slug, err))
        draft_path = os.path.join(DRAFTS_DIR, "%s.md" % slug)
        draft_action, draft_new = "なし", None
        if os.path.isfile(draft_path):
            draft_old = read_text(draft_path)
            if draft_old == old:
                draft_action, draft_new = "揃える", new
            elif _product_lines(draft_old) == _product_lines(old):
                draft_new, _n, _r, err = _migrate_text(draft_old, slug, items)
                if err:
                    return abort("%s の下書き: %s。何も書き換えていません" % (slug, err))
                draft_action = "置き換え"
            else:
                draft_action = "飛ばす"
        total_urls += n_urls
        jobs.append((slug, old, new, n_urls, removed_seqs, draft_action, draft_new))
    keep = [(s, r) for s, items in plan.items() for r in items.values() if r["mode"] in KEEP_LINK_MODES]
    replace_images = [(s, seq) for s, items in plan.items() for r in items.values() if r["mode"] == "image" for seq in r["seqs"]]
    removed_images = [(j[0], seq) for j in jobs for seq in j[4]]
    moshimo_left = sum(len(RE_MOSHIMO_URL.findall(j[2])) for j in jobs)
    out("  置き換えるもしものURL: %d件（残すもの %d件）" % (total_urls, moshimo_left))
    out("  上書きする画像: %d件 / 画像の行を消して文字リンクにする: %d件" % (len(replace_images), len(removed_images)))
    for s, seq in removed_images:
        out("    文字リンク化: %s 連番%s（%s）" % (s, seq, next(r["reason"] for r in plan[s].values() if seq in r["seqs"])))
    for s, r in keep:
        out("    取得できず残す: %s %s（%s）" % (s, r["item_url_raw"], r["reason"]))
    counts = {}
    for j in jobs:
        counts[j[5]] = counts.get(j[5], 0) + 1
    out("  下書き: %s" % " / ".join("%s %d件" % (k, v) for k, v in sorted(counts.items())))
    skipped = [j[0] for j in jobs if j[5] == "飛ばす"]
    if skipped:
        out("  下書きの商品リンクの部分が公開中と異なるため触らない記事: %s" % ", ".join(skipped))

    if dry_run:
        out("3. [dry-run] 書き換え・画像の上書き・チェック・ビルド・commit・push は実行していません")
        out("=== dry-run 完了（%d記事） ===" % len(jobs))
        return 0

    # 3. 書き換えと画像の上書き（失敗時に戻せるよう元の中身を持っておく）
    written = []  # (path, old_bytes or old_text, is_binary)

    def rollback():
        for path, old_value, is_binary in reversed(written):
            if is_binary:
                with open(path, "wb") as f:
                    f.write(old_value)
            else:
                write_text(path, old_value)

    for slug, old, new, _n, _r, draft_action, draft_new in jobs:
        published_path = os.path.join(POSTS_DIR, "%s.md" % slug)
        write_text(published_path, new)
        written.append((published_path, old, False))
        if draft_new is not None:
            draft_path = os.path.join(DRAFTS_DIR, "%s.md" % slug)
            written.append((draft_path, read_text(draft_path), False))
            write_text(draft_path, draft_new)
    for slug, seq in replace_images:
        dst = os.path.join(PUBLIC_IMAGES_DIR, slug, "products", "%s.webp" % seq)
        with open(dst, "rb") as f:
            written.append((dst, f.read(), True))
        shutil.copyfile(os.path.join(MIGRATION_DIR, "candidates", slug, "%s.webp" % seq), dst)
    out("3. 書き換え完了（公開済み %d件・下書き %d件・画像 %d件）" % (
        len(jobs), sum(1 for j in jobs if j[6] is not None), len(replace_images)))

    # 4. チェックとビルド
    out("4. チェックとビルド")
    ng = None
    for slug, *_rest in jobs:
        ok, text = _run_check("check-article-portability.py", [slug])
        if not ok:
            ng = ("check-article-portability.py %s" % slug, text)
            break
        ok, text = _run_check("check-product-link-presence.py", [slug])
        if not ok:
            ng = ("check-product-link-presence.py %s" % slug, text)
            break
    if ng is None:
        out("  OK  check-article-portability.py・check-product-link-presence.py（%d件）" % len(jobs))
        ok, tail = _run_build()
        if not ok:
            ng = ("astro build", tail)
        else:
            out("  OK  astro build")
    if ng is not None:
        out("  NG  %s" % ng[0])
        out_lines(ng[1])
        rollback()
        return abort("チェックまたはビルドに失敗したため、本文・画像をすべて元に戻しました（commit・pushは実行していません）")

    # 5. git rm・add・commit（1回）・push（1回）
    staged_before = git("diff", "--cached", "--name-only")
    if staged_before.returncode != 0 or staged_before.stdout.strip():
        rollback()
        return abort("すでにステージされているファイルがあります（%s）。書き換えを元に戻しました"
                     % ", ".join(staged_before.stdout.split()))
    rm_targets = ["public/images/%s/products/%s.webp" % (s, seq) for s, seq in removed_images]
    if rm_targets:
        result = git("rm", "-q", "--", *rm_targets)
        if result.returncode != 0:
            rollback()
            return abort("git rm に失敗しました: %s" % (result.stderr or result.stdout).strip())
    add_targets = [p for j in jobs for p in ["src/content/posts/%s.md" % j[0]]]
    add_targets += ["public/images/%s/products/%s.webp" % (s, seq) for s, seq in replace_images]
    add_targets += with_paths
    result = git("add", "-A", "--", *add_targets)
    if result.returncode != 0:
        return abort("git add に失敗しました: %s" % (result.stderr or result.stdout).strip())
    staged = git("diff", "--cached", "--name-only")
    allowed = set(add_targets) | set(rm_targets)
    foreign = [f for f in staged.stdout.split() if f not in allowed]
    if foreign:
        return abort("対象以外のファイルがステージされました（%s）。commit していません" % ", ".join(foreign))
    out("5. git rm: %d件 / git add: %d件" % (len(rm_targets), len(add_targets)))
    message = "migrate-rakuten: %d記事" % len(jobs)
    result = git("commit", "-m", message)
    if result.returncode != 0:
        return abort("git commit に失敗しました: %s" % (result.stderr or result.stdout).strip())
    out("   git commit: %s" % message)
    result = git("push")
    if result.returncode != 0:
        return abort("git push に失敗しました: %s" % (result.stderr or result.stdout).strip())
    out("6. git push 完了")
    for line in (result.stdout + result.stderr).strip().splitlines():
        out("   " + line)
    out("=== 楽天アフィリエイトへの一括移行完了: %d記事 ===" % len(jobs))
    return 0


# --- PR表記の一括書き換え（--migrate-pr-line・D-0263） ----------------------------

# PR表記の行以外で、リンクの経路を説明している定型句（例: 「楽天市場（もしもアフィリエイト経由）」）。
RE_ROUTE_PHRASE = re.compile(r"楽天市場（(?:もしも|楽天)アフィリエイト経由）")


def _load_link_check():
    path = os.path.join(SCRIPTS_DIR, "check-product-link-presence.py")
    spec = importlib.util.spec_from_file_location("check_product_link_presence", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _pr_migrate_text(text, link_check):
    """PR表記の行と経路の定型句を、商品リンクのホストから決まる文言へ書き換える。

    返り値は (新しい本文, [(行番号, 種別, 旧, 新)], エラー or None)。frontmatterは触らない。
    行末の \\r は保つ。PR表記の行が1行でなければエラー。
    """
    m = RE_FRONTMATTER.match(text)
    start = m.end() if m else 0
    names = "・".join(link_check.program_names(text))
    expected = link_check.expected_pr_line(text)
    head, body = text[:start], text[start:]
    base_line = head.count("\n")
    changes, lines = [], body.split("\n")
    pr_count = 0
    for i, line in enumerate(lines):
        cr = "\r" if line.endswith("\r") else ""
        core = line[: len(line) - len(cr)]
        if link_check.RE_PR_LINE.match(core):
            pr_count += 1
            new_core, kind = expected, "PR表記"
        elif RE_ROUTE_PHRASE.search(core):
            new_core, kind = RE_ROUTE_PHRASE.sub("楽天市場（%s経由）" % names, core), "経路の文"
        else:
            continue
        if new_core != core:
            changes.append((base_line + i + 1, kind, core, new_core))
            lines[i] = new_core + cr
    if pr_count != 1:
        return None, [], "PR表記の行が%d行あります（1行だけの記事が対象）" % pr_count
    return head + "\n".join(lines), changes, None


def _run_migrate_pr_line(rest_args):
    """--migrate-pr-line [--dry-run]（D-0263）。"""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    dry_run = "--dry-run" in rest_args
    if [a for a in rest_args if a != "--dry-run"]:
        out(__doc__)
        return 1
    out("=== publish-article.py --migrate-pr-line%s ===" % ("（--dry-run）" if dry_run else ""))
    link_check = _load_link_check()

    out("1. 本文の書き換え案（行単位）")
    jobs = []  # (slug, old, new, changes, draft_action)
    for name in sorted(n for n in os.listdir(POSTS_DIR) if n.endswith(".md")):
        slug = name[:-3]
        old = read_text(os.path.join(POSTS_DIR, name))
        new, changes, err = _pr_migrate_text(old, link_check)
        if err:
            return abort("%s: %s。何も書き換えていません" % (slug, err))
        if not changes:
            continue
        draft_path = os.path.join(DRAFTS_DIR, name)
        draft_action = "なし"
        if os.path.isfile(draft_path):
            draft_action = "揃える" if read_text(draft_path) == old else "飛ばす"
        jobs.append((slug, old, new, changes, draft_action))
    rel_posts = ["src/content/posts/%s.md" % j[0] for j in jobs]
    status = git("status", "--porcelain", "--", *rel_posts) if rel_posts else None
    if status is not None:
        if status.returncode != 0:
            return abort("git status に失敗しました: %s" % (status.stderr or status.stdout).strip())
        if status.stdout.strip():
            return abort("対象に未commitの変更があります。先に片付けてください:\n" + status.stdout.rstrip())

    n_pr = sum(1 for j in jobs for c in j[3] if c[1] == "PR表記")
    route = [(j[0], c) for j in jobs for c in j[3] if c[1] == "経路の文"]
    by_name = {}
    for j in jobs:
        pr = next(c[3] for c in j[3] if c[1] == "PR表記")
        by_name[pr] = by_name.get(pr, 0) + 1
    out("  書き換える記事: %d件（PR表記の行 %d・経路の文 %d）" % (len(jobs), n_pr, len(route)))
    for text, n in sorted(by_name.items()):
        out("    %d件 → %s" % (n, text))
    for slug, c in route:
        out("    経路の文: %s:%d  「%s」→「%s」" % (slug, c[0], c[2], c[3]))
    counts = {}
    for j in jobs:
        counts[j[4]] = counts.get(j[4], 0) + 1
    out("  下書き: %s" % " / ".join("%s %d件" % (k, v) for k, v in sorted(counts.items())))
    skipped = [j[0] for j in jobs if j[4] == "飛ばす"]
    if skipped:
        out("  下書きが公開中と異なるため触らない記事: %s" % ", ".join(skipped))
    if not jobs:
        out("=== 書き換える記事はありません ===")
        return 0

    if dry_run:
        out("2. [dry-run] 書き換え・チェック・ビルド・commit・push は実行していません")
        out("=== dry-run 完了（%d記事） ===" % len(jobs))
        return 0

    written = []  # (path, 元の本文)

    def rollback():
        for path, old_text in reversed(written):
            write_text(path, old_text)

    for slug, old, new, _changes, draft_action in jobs:
        published_path = os.path.join(POSTS_DIR, "%s.md" % slug)
        write_text(published_path, new)
        written.append((published_path, old))
        if draft_action == "揃える":
            draft_path = os.path.join(DRAFTS_DIR, "%s.md" % slug)
            write_text(draft_path, new)
            written.append((draft_path, old))
    out("2. 書き換え完了（公開済み %d件・下書き %d件）" % (
        len(jobs), sum(1 for j in jobs if j[4] == "揃える")))

    out("3. チェックとビルド")
    ng = None
    for slug, _old, new, _c, _d in jobs:
        ok, text = _run_check("check-article-portability.py", [slug])
        if not ok:
            ng = ("check-article-portability.py %s" % slug, text)
            break
        problem = link_check.pr_line_problem(read_text(os.path.join(POSTS_DIR, "%s.md" % slug)))
        if problem:
            ng = ("PR表記 %s" % slug, "期待: %s\n実際: %s" % (problem[0], " / ".join(problem[1])))
            break
    if ng is None:
        out("  OK  check-article-portability.py・PR表記（%d件）" % len(jobs))
        ok, tail = _run_build()
        if not ok:
            ng = ("astro build", tail)
        else:
            out("  OK  astro build")
    if ng is not None:
        out("  NG  %s" % ng[0])
        out_lines(ng[1])
        rollback()
        return abort("チェックまたはビルドに失敗したため、本文をすべて元に戻しました（commit・pushは実行していません）")

    staged_before = git("diff", "--cached", "--name-only")
    if staged_before.returncode != 0 or staged_before.stdout.strip():
        rollback()
        return abort("すでにステージされているファイルがあります（%s）。書き換えを元に戻しました"
                     % ", ".join(staged_before.stdout.split()))
    result = git("add", "-A", "--", *rel_posts)
    if result.returncode != 0:
        return abort("git add に失敗しました: %s" % (result.stderr or result.stdout).strip())
    staged = git("diff", "--cached", "--name-only")
    foreign = [f for f in staged.stdout.split() if f not in set(rel_posts)]
    if foreign:
        return abort("対象以外のファイルがステージされました（%s）。commit していません" % ", ".join(foreign))
    out("4. git add: %d件" % len(rel_posts))
    message = "migrate-pr-line: %d記事" % len(jobs)
    result = git("commit", "-m", message)
    if result.returncode != 0:
        return abort("git commit に失敗しました: %s" % (result.stderr or result.stdout).strip())
    out("   git commit: %s" % message)
    result = git("push")
    if result.returncode != 0:
        return abort("git push に失敗しました: %s" % (result.stderr or result.stdout).strip())
    out("5. git push 完了")
    for line in (result.stdout + result.stderr).strip().splitlines():
        out("   " + line)
    out("=== PR表記の一括書き換え完了: %d記事 ===" % len(jobs))
    return 0


def main():
    """本体（_run）を呼び、その結果を production run の step として1件だけ記録する。

    標準出力・終了コードは _run() のものをそのまま返す（D-0235で追加した記録は
    公開処理の挙動を変えない）。

    --prepare-revise / --revise はここで分岐し、_run() を経由しない
    （record_production_step は呼ばない。D-0239）。mark_daily_session は
    --prepare-revise が自分で呼ぶ（改修も日次の生産に数えるため。D-0268）。
    """
    args = list(sys.argv[1:])

    if args[:1] == ["--prepare-revise"]:
        return _run_prepare_revise(args[1:])

    if args[:1] == ["--revise"]:
        return _run_revise(args[1:])

    if args[:1] == ["--recategorize"]:
        return _run_recategorize(args[1:])

    if args[:1] == ["--migrate-rakuten"]:
        return _run_migrate_rakuten(args[1:])

    if args[:1] == ["--migrate-pr-line"]:
        return _run_migrate_pr_line(args[1:])

    attempt = {"slug": None, "dry_run": False, "failed_check": None}
    rc = _run(attempt)
    record_production_step(
        "publish_attempt",
        slug=attempt["slug"],
        dry_run=attempt["dry_run"],
        result="OK" if rc == 0 else "NG",
        failed_check=attempt["failed_check"],
    )
    return rc


def _run(attempt):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    # 日次フロー実行の記録（D-0163）。判定・公開処理そのものには影響しない。
    mark_daily_session()

    args, today_arg, today_err = pop_today_arg([a for a in sys.argv[1:]])
    if today_err:
        return abort(today_err)
    dry_run = "--dry-run" in args
    attempt["dry_run"] = dry_run
    positional = [a for a in args if not a.startswith("-")]
    unknown = [a for a in args if a.startswith("-") and a != "--dry-run"]

    if len(positional) != 1 or unknown:
        out(__doc__)
        return 1

    slug = positional[0]
    attempt["slug"] = slug
    draft_path = os.path.join(DRAFTS_DIR, "%s.md" % slug)
    published_path = os.path.join(POSTS_DIR, "%s.md" % slug)

    out("=== publish-article.py %s%s ===" % (slug, "（--dry-run）" if dry_run else ""))

    # 1. 存在確認
    out("1. 下書きの存在確認: output/articles/%s.md" % slug)
    if not os.path.isfile(draft_path):
        return abort("output/articles/%s.md が見つかりません" % slug)
    out("  OK")
    normalize_line_endings(draft_path, slug)

    # 2. 公開前チェック群
    out("2. 公開前チェック群")
    launch_ok, launch_line = check_drink_launch(draft_path)
    pre_launch = not launch_ok and dry_run and awaiting_launch(draft_path)
    out("  " + PRE_LAUNCH_NOTICE if pre_launch else launch_line)
    if not launch_ok and not pre_launch:
        attempt["failed_check"] = "drink-launch"
        return abort("公開開始前の飲みものの記事のため、以降の処理（status書き換え・コピー・commit・push）は一切実行していません")
    new_checks = publish_checks(draft_path)
    if not pins_expected(draft_path):
        out("  ピンを出さない飲みものの記事のため、ピン系の3本（%s）は実行しない（D-0359）" % "・".join(sorted(PIN_CHECKS)))
    out("  商品点数の必須数: %d点（category: %s）" % (required_products(read_category(draft_path)), read_category(draft_path)))
    quota_ok, quota_line = check_category_quota(
        read_category(draft_path), False, today_arg, drink=read_drink(draft_path))
    out(quota_line)
    if not quota_ok:
        attempt["failed_check"] = "category-quota"
        return abort("週3本の確認に失敗したため、以降の処理（status書き換え・コピー・commit・push）は一切実行していません")
    timing_ok, timing_lines = check_publish_timing(slug, read_category(draft_path), today_arg or today_jst())
    for line in timing_lines:
        out(line)
    if not timing_ok:
        attempt["failed_check"] = "publish-timing"
        return abort("公開時期の確認に失敗したため、以降の処理（status書き換え・コピー・commit・push）は一切実行していません")
    fix_quick_table_anchors(slug)
    if not run_checks(slug, attempt, checks=new_checks):
        return abort("公開前チェックに失敗したため、以降の処理（status書き換え・コピー・commit・push）は一切実行していません")
    # 審査の記録の確認（D-0349）。アンカー自動付与の後の本文で照合する
    reviewed, review_lines = check_article_review(
        slug, read_text(draft_path), "new", dry_run, today_arg or today_jst())
    for line in review_lines:
        out(line)
    if not reviewed:
        attempt["failed_check"] = "article-review"
        return abort("審査の記録が無いため、以降の処理（status書き換え・コピー・commit・push）は一切実行していません")

    # 3. status書き換え
    status, err = current_status(draft_path)
    if err:
        return abort("output/articles/%s.md の %s" % (slug, err))
    if status not in ("draft", "published"):
        return abort(
            "output/articles/%s.md の status が想定外の値です（%s）。draft か published のみ扱えます"
            % (slug, status)
        )

    if dry_run:
        if status == "published":
            out("3. [dry-run] status は既に published のため書き換えをスキップする")
        else:
            out("3. [dry-run] output/articles/%s.md の status を draft → published に書き換える" % slug)
        out(
            "4. [dry-run] output/articles/%s.md → site/src/content/posts/%s.md へコピーする（%s）"
            % (slug, slug, "既存を上書き" if os.path.isfile(published_path) else "新規作成")
        )
        add_targets = ["src/content/posts/%s.md" % slug] + untracked_images(slug)
        out(
            "5. [dry-run] git add %s → git commit -m \"publish: %s\"（ステージ対象が無ければcommitはスキップ）"
            % (" ".join(add_targets), slug)
        )
        ahead = ahead_count()
        if ahead is None:
            out("6. [dry-run] git push（先行コミット数を判定できないため実行時はpushを試みる）")
        elif ahead == 0:
            out("6. [dry-run] git push は差分なしのためスキップする（origin/main と同一）")
        else:
            out("6. [dry-run] git push（現在 origin/main より %d コミット先行）" % ahead)
        if pre_launch:
            out(PRE_LAUNCH_NOTICE)
        out("=== dry-run 完了（3〜6は実行していません） ===")
        return 0

    # 3. 実行
    if status == "published":
        out("3. status は既に published のため書き換えをスキップ")
    else:
        set_published(draft_path)
        out("3. status を draft → published に書き換え: output/articles/%s.md" % slug)

    # 4. コピー
    os.makedirs(POSTS_DIR, exist_ok=True)
    shutil.copyfile(draft_path, published_path)
    out("4. コピー完了: site/src/content/posts/%s.md" % slug)

    # 5. add・commit
    add_targets = ["src/content/posts/%s.md" % slug] + untracked_images(slug)
    result = git("add", "--", *add_targets)
    if result.returncode != 0:
        return abort("git add に失敗しました: %s" % (result.stderr or result.stdout).strip())
    out("5. git add: %s" % " ".join(add_targets))

    staged = git("diff", "--cached", "--quiet")
    if staged.returncode == 0:
        out("   ステージ対象に差分が無いため commit をスキップ")
    elif staged.returncode == 1:
        result = git("commit", "-m", "publish: %s" % slug)
        if result.returncode != 0:
            return abort("git commit に失敗しました: %s" % (result.stderr or result.stdout).strip())
        out("   git commit: publish: %s" % slug)
    else:
        return abort("git diff --cached の判定に失敗しました: %s" % (staged.stderr or staged.stdout).strip())

    # 6. push
    ahead = ahead_count()
    if ahead == 0:
        out("6. git push は差分なしのためスキップ（origin/main と同一）")
    else:
        result = git("push")
        if result.returncode != 0:
            return abort("git push に失敗しました: %s" % (result.stderr or result.stdout).strip())
        out("6. git push 完了")
        push_out = (result.stdout + result.stderr).strip()
        for line in push_out.splitlines():
            out("   " + line)

    for line in complete_topic(slug, read_drink(draft_path)):
        out(line)
    out("=== 公開完了: %s ===" % slug)
    return 0


if __name__ == "__main__":
    sys.exit(main())
