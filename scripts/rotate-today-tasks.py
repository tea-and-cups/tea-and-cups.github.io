# -*- coding: utf-8 -*-
r"""docs/tasks.md「## 今日」節の完了[x]行を、日付マーカーとの比較だけで機械的に掃除する
（書き込み系・--dry-run で事前確認できる）。

背景: CLAUDE.md 5節ステップ6は「今日」欄から前日以前の完了[x]タスクを削除するよう
指示していたが、タスク行に日付が一切書かれておらず、どの行が前日以前かを機械的にも
目視でも判定する手段が無かった（ルールが物理的に実行不可能だった）。
check-image-gen-needed-today.py（D-0078）・check-routine-due.py（D-0087）と同じ方針で、
自由記述文からの推測は行わず、「書く側が固定タグを機械的に書く」「読む側はそのタグの
比較だけを見る」設計にする（D-0097）。

日付マーカー:
  docs/tasks.md の「## 今日」見出し直下に置く HTMLコメント行 `<!-- date: YYYY-MM-DD -->`。
  Markdown表示に現れず、`## ` で始まらないため check-image-gen-needed-today.py の
  節抽出（次の「## 」見出しの直前まで）を壊さない。

動作:
  - 「## 今日」節の直後にある日付マーカーを読む
  - マーカーの日付が基準日と一致 → 何も書き込まず NO_ROTATE の1行だけを出力
    （同日2回目以降のセッションでその日の完了タスクが消えるのを防ぐため）
  - マーカーの日付が基準日と異なる → 「## 今日」節の完了行（- [x] / - [X]）を削除し、
    マーカーを基準日へ更新し、削除件数と削除した行の全文を出力する。
    未完了行が1つも残らないときも「## 今日」の見出しは消さず、見出しと基準日の日付マーカー
    だけを残す（節が消えると日付マーカーが無くなり、Stopフックの日次判定
    ［stop-hook-check.py の daily_done_on］と check-doc-governance.py の MARKER 警告が働かないため）
  - マーカーが存在しない → 削除は一切行わず、基準日のマーカーを新規挿入するだけに
    とどめ、その旨を出力する（日付が不明な状態で消すのは危険なため）。
    見出し直下が `<!-- date:` で始まるのに日付として読めない場合は、触れずにその旨を出力する
  - 「## 今日」節が存在しない → 「## 今週」の直前（無ければ最初の「## 」見出しの直前、
    それも無ければ末尾）に、見出しと基準日の日付マーカーだけの節を作り直し、
    「作り直しました」と1行出力する

安全策:
  - 未完了行（- [ ]）は年月日にかかわらず絶対に削除しない
  - 「## 今日」「## 今月」以外の節（## 今週・## バックログ等）には一切触れない
    （「## 今日」節が無いときに今週の直前へ空の今日節を足す処理だけが唯一の例外）

「## 今月」節（D-0269）:
  - 見出し直下付近の `<!-- month: YYYY-MM -->` を月マーカーとして読む
  - 今日節から削除する完了行に `[M-nn]` があれば、今月節の同じIDの未完了行を [x] にする
  - 月マーカーが基準日の月より古ければ、今月節の完了行を退避先へ移し（未完了行は残す）、
    マーカーを基準日の月へ更新する。退避先の日付見出しはマーカー月の末日とする
    （退避先の見出し形式 `## YYYY-MM-DD` と14日保持の仕組みをそのまま使うため）
  - 処理の最後に必ず1行、`MONTHLY_NEXT: <最初の選べる未完了行>` か `MONTHLY_NONE` を出す
    （D-0273: 上限に数える改修［タグ [改修]/[改修+画像]・行のどこにも「（上限外）」が無い］の完了が
    REVISE_MONTHLY_CAP 件に達したら、その種類の未完了行を飛ばして残りの先頭を選び、
    行末に「（改修上限 n/4・保留n行）」を添える。「（上限外）」の行・[新規記事執筆] の行は数えず、飛ばさない）
    （どの位置で終わっても出す。日次の題材選びに使う）
  - [CTR改修] の行（title・description だけの変更）と、再開日前の保留の行は選ばない（D-0374）

題材の候補（D-0374）:
  MONTHLY_NEXT / MONTHLY_NONE の後に、`TOPIC_NEXT: <行>` を MONTHLY_NEXT と合わせて TOPIC_SHOWN 件まで出す。
  並びは、今月節の残りの行 → ネタ帳（docs/ideas.md）の山の題材（山が近い順）→ ほかの題材（追加日の新しい順）。
  ネタ帳の行は、補足欄の先頭に次の印がある「記事」の未完了行だけを見る:
    【候補 slug=<slug> cat=<カテゴリ> 時期=通年】（時期は 通年 ／ YYYY-MM-DDから ／ 山YYYY-MM-DD の3つだけ）
  候補にするのは、行に出典URLがあり、公開済みの記事・今月節の行と重ならず、時期が合う行。
  山の題材は、山の56〜28日前だけ（28日の値と判定は publish-article.py の judge_publish_timing が正本）。
  週3本の判定が必要な日（10〜12月）は、gift・seasons の新規記事の行だけを候補にする。
  使える題材（今月節の新規記事の行＋ネタ帳の候補）が TOPIC_REFILL_MIN 本未満か、TOPIC_REFILL_SOFT 本未満で
  直近 TOPIC_RECENT_DAYS 日以内に追加した記事の行が無いときは、MONTHLY_NEXT / MONTHLY_NONE の行末に
  「（使える題材n本・補充要）」を添える（researcher の起動条件）。

CTR改修の枠（D-0375）:
  今月節の未完了の [CTR改修] の行から、上から1行だけを `CTR_NEXT: <行>` で出す。1日1本の枠とは別の追加の作業で、
  その週（月〜日・日本時間）の実施数と実装待ちの実験（search-ctr）の合計が SEARCH_CTR_WEEK_MAX 本（2本。
  正本は experiments.py）未満のときだけ出す。保留中の行と、実施中の実験の対象の記事（busy_targets）は飛ばす。
  実施数は、site/ の git の履歴で title か description が変わった既存記事のうち、data/monthly-queue.tsv の
  CTR改修か data/experiments.tsv の search-ctr にある slug の数（同じ記事は1本）。数えられないときは
  CTR_NEXT を出さず、【注意】で理由を1行出す。
  title か description の変更の判定は title_desc_changes が正本（月次の完了日 codex-gateway.py も使う）。

題材の保留（D-0374。見送りの理由は、この行だけに書く）:
  python site/scripts/rotate-today-tasks.py --hold <slugかM番号> --until YYYY-MM-DD --url <今日読んだURL> --reason "足りない点を1行"
    今月節かネタ帳の未完了の行に【保留 記録日→再開日 url=... 理由】を書き、次の候補を出す。再開日に候補へ戻る。
    --until は翌日から HOLD_MAX_DAYS 日後まで。--url は data/webfetch-log.md の今日の行にあるものだけ。
    --manual を付けると URL の確認を省く（サイトが落ちていて読めない行など）。終了時の検査の件数には数えない。
    --dry-run・--tasks-file・--ideas-file・--date も使える。断ったときは何も書かず終了コード1。

出力:
  終了コードは0。退避先への書き込みに失敗した場合と --hold を断った場合だけ1（tasks.md は書き換えない）。

使い方:
  python site/scripts/rotate-today-tasks.py               # docs/tasks.md に対して実行
  python site/scripts/rotate-today-tasks.py --dry-run      # 書き込みなしの事前確認
  python site/scripts/rotate-today-tasks.py --file <パス>  # 対象ファイルを差し替え
  検証用（省略時は従来どおり）:
    --tasks-file <パス>    対象ファイル（--file と同じ。両方あれば --tasks-file を優先）
    --ideas-file <パス>    ネタ帳（既定 docs/ideas.md。--hold 以外では読むだけ）
    --archive-file <パス>  退避先（既定 docs/tasks-archive.md）
    --date YYYY-MM-DD      基準日（既定 実行日）
    --posts-dir <パス>     週3本の判定で数える記事の置き場（既定 site/src/content/posts）

10〜12月の週3本（GD-0007・GD-0043）:
  最後に MONTHLY_NEXT / MONTHLY_NONE の前で、週3本の判定行を出す。対象は 10/1〜12/31 の日本時間の基準日
  （対象期間外は何も出さない）。その週（月〜日）に frontmatter の date がある status: published の
  紅茶（drinks.ts の DEFAULT_DRINK）の gift・seasons 記事を数える（改修と、ほかの飲みものの記事は数えない・D-0362）。足りない本数（3−数えた本数）が今日を含む週の残り日数
  以上なら `CATEGORY_QUOTA_REQUIRED 今週 n/3・残りm日`（報告対象）と題材の探し方の1行を出し、
  MONTHLY_NEXT は改修の行（[改修]・[改修+画像]）を選ばず gift・seasons の [新規記事執筆] の行だけを選ぶ
  （無ければ MONTHLY_NONE）。届く見込みの日は `CATEGORY_QUOTA_OK 今週 n/3`（報告対象外）だけを出す。
  同じ判定を publish-article.py が使う（必要な日は gift・seasons 以外の新規公開を止め、
  今日 gift・seasons の新規公開が無ければ --revise も止める）。
"""

import calendar
import datetime
import importlib.util
import io
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drinks_lib  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TASKS_MD = os.path.join(ROOT, "docs", "tasks.md")
ARCHIVE_MD = os.path.join(ROOT, "docs", "tasks-archive.md")

TODAY_HEADING = "## 今日"
WEEK_HEADING = "## 今週"
DATE_MARKER_PREFIX_RE = re.compile(r"^<!--\s*date:")
DATE_MARKER_RE = re.compile(r"^<!--\s*date:\s*(\d{4}-\d{2}-\d{2})\s*-->\s*$")

MONTH_HEADING = "## 今月"
MONTH_MARKER_RE = re.compile(r"^<!--\s*month:\s*(\d{4}-\d{2})\s*-->\s*$")
MONTHLY_ID_RE = re.compile(r"\[(M-\d+)\]")

# 改修の月次上限（D-0273。strategy.md「日次ノルマ」の「改修は月4本まで」を機械で守らせる）。
# 上限に数えるのは、今月節の完了行のうちタグが [改修] / [改修+画像] で、行のどこにも
# 「（上限外）」が無い行（後ろに「| …再公開完了…」が続いていても対象外）。
# 「（上限外）」の行（安全・保存の助言の修正など）は数えず、飛ばしもしない。
# [CTR改修]（月次の作業キューの title・description だけの変更・2026-11-01）はタグが REVISE_TAG_RE に
# 当たらないため上限に数えない。1日1本の枠を使わない追加の作業なので、MONTHLY_NEXT にも選ばない（D-0374）。
REVISE_MONTHLY_CAP = 4
REVISE_EXEMPT_SUFFIX = "（上限外）"
REVISE_TAG_RE = re.compile(r"^- \[[ xX]\] (?:\[M-\d+\] )?\[(?:改修|改修\+画像)\]")

# 10〜12月の週3本（GD-0007・GD-0043）。数えるのは、その週（日本時間の月〜日）に frontmatter の date が
# ある status: published の紅茶の gift・seasons 記事（改修とほかの飲みものは数えない・D-0362）。足りない本数が今日を含む週の残り日数
# 以上の日は「今日 gift・seasons の新規記事が必要」とし、MONTHLY_NEXT・publish-article.py に反映する。
QUOTA_CATEGORIES = ("gift", "seasons")
QUOTA_WEEKLY_MIN = 3
QUOTA_FIRST_DAY = "2026-10-01"
QUOTA_LAST_DAY = "2026-12-31"
POSTS_DIR = os.path.join(ROOT, "site", "src", "content", "posts")
FRONT_RE = re.compile(r"\A---\r?\n(.*?\r?\n)---\r?\n", re.S)
NEW_ARTICLE_TAG_RE = re.compile(r"^- \[[ xX]\] (?:\[M-\d+\] )?\[新規記事執筆\]")
QUOTA_ROW_CATEGORY_RE = re.compile(r"（[a-z0-9]+(?:-[a-z0-9]+)*・(?:category:\s*)?([a-z0-9-]+)）")

# 題材の候補と保留（D-0374）
IDEAS_MD = os.path.join(ROOT, "docs", "ideas.md")
WEBFETCH_LOG = os.path.join(ROOT, "data", "webfetch-log.md")
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
STOCK_HEADING = "## ストック"
CTR_TAG_RE = re.compile(r"^- \[[ xX]\] (?:\[M-\d+\] )?\[CTR改修\]")
ROW_SLUG_RE = re.compile(r"（([a-z0-9]+(?:-[a-z0-9]+)*)・(?:category:\s*)?[a-z0-9-]+）")
MONTH_ROW_HEAD_RE = re.compile(r"^(\s*- \[ \] (?:\[M-\d+\] )?(?:\[[^\]]+\] )?)")
CANDIDATE_PREFIX = "【候補"
CANDIDATE_RE = re.compile(
    r"^【候補 slug=([a-z0-9]+(?:-[a-z0-9]+)*) cat=([a-z0-9-]+) "
    r"時期=(?:(通年)|(\d{4}-\d{2}-\d{2})から|山(\d{4}-\d{2}-\d{2}))】")
HOLD_RE = re.compile(r"【保留 (\d{4}-\d{2}-\d{2})→(\d{4}-\d{2}-\d{2}) (?:url=(\S+)|手動) ([^【】]*)】")
WEBFETCH_LOG_ENTRY_RE = re.compile(r"^- (\d{4}-\d{2}-\d{2}) \| (\S+) \| ")
HOLD_MAX_DAYS = 92       # 再開日は翌日からこの日数後まで
TOPIC_SHOWN = 3          # MONTHLY_NEXT と TOPIC_NEXT の合計
TOPIC_PEAK_LEAD_MAX = 56  # 山の題材を候補にする最も早い日（strategy.md の6〜8週前）
TOPIC_REFILL_MIN = 3     # 使える題材がこれ未満なら必ず補充要
TOPIC_REFILL_SOFT = 7    # これ未満で、直近に追加した記事の行も無ければ補充要
TOPIC_RECENT_DAYS = 3

# CTR改修の枠（D-0375）
SITE_DIR = os.path.join(ROOT, "site")
MONTHLY_QUEUE_LEDGER = os.path.join(ROOT, "data", "monthly-queue.tsv")
EXPERIMENTS_LEDGER = os.path.join(ROOT, "data", "experiments.tsv")

ARCHIVE_HEADER = (
    "# tasks-archive.md — tasks.md「今日」欄の削除行アーカイブ（自動生成・参照専用）\n"
    "\n"
    "1. このファイルは rotate-today-tasks.py が自動で追記する。人間・AIが手で編集しない\n"
    "2. 用途は過去の「今日」欄の内容を後から確認することのみ。"
    "**タスクや記事の進捗状態の根拠として参照してはならない**。"
    "進捗の正本は記事frontmatterのstatus（D-0105）、Pin投稿状況は data/pin-posted.md（D-0111）である\n"
    "3. 保持は直近14日分のみ。古い日付のブロックは自動削除される\n"
    "\n"
    "---\n"
)

ARCHIVE_DATE_RE = re.compile(r"^## (\d{4}-\d{2}-\d{2})\s*$")
ARCHIVE_MAX_BLOCKS = 14


def parse_archive(text):
    """アーカイブ本文を (preamble_lines, [[date, [line, ...]], ...]) に分解する。"""
    lines = text.split("\n")
    preamble = []
    i = 0
    while i < len(lines) and not ARCHIVE_DATE_RE.match(lines[i]):
        preamble.append(lines[i])
        i += 1

    blocks = []
    while i < len(lines):
        m = ARCHIVE_DATE_RE.match(lines[i])
        if not m:
            i += 1
            continue
        date = m.group(1)
        i += 1
        block_lines = []
        while i < len(lines) and not ARCHIVE_DATE_RE.match(lines[i]):
            block_lines.append(lines[i])
            i += 1
        while block_lines and block_lines[-1] == "":
            block_lines.pop()
        blocks.append([date, block_lines])
    return preamble, blocks


def render_archive(preamble, blocks):
    out = list(preamble)
    for date, block_lines in blocks:
        if out and out[-1] != "":
            out.append("")
        out.append("## %s" % date)
        out.extend(block_lines)
    text = "\n".join(out)
    if not text.endswith("\n"):
        text += "\n"
    return text


def archive_removed_lines(archive_path, entries):
    """削除された行を退避先（既定 docs/tasks-archive.md）へ追記する。
    entries は [(見出しの日付, [行, ...]), ...]。全件を1回の書き込みで反映する
    （途中で失敗して一部だけ退避された状態を作らないため）。
    追記後、日付見出しブロックが上限を超えていれば古い日付から削除する。
    失敗したら例外を送出する（呼び出し側で tasks.md への書き込みを止めるため）。
    """
    if os.path.isfile(archive_path):
        existing = read_text(archive_path)
    else:
        existing = ARCHIVE_HEADER

    preamble, blocks = parse_archive(existing)

    for marker_date, removed_lines in entries:
        target_block = None
        for block in blocks:
            if block[0] == marker_date:
                target_block = block
                break

        if target_block is None:
            blocks.append([marker_date, list(removed_lines)])
        else:
            target_block[1].extend(removed_lines)

    if len(blocks) > ARCHIVE_MAX_BLOCKS:
        blocks.sort(key=lambda b: b[0])
        blocks = blocks[-ARCHIVE_MAX_BLOCKS:]

    new_text = render_archive(preamble, blocks)
    write_text(archive_path, new_text)


def read_text(path):
    with io.open(path, "r", encoding="utf-8") as f:
        return f.read()


def write_text(path, text):
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def is_checked_line(line):
    """チェックボックスが済み（- [x] / - [X]）の行かどうかを判定する（大文字小文字両対応）。"""
    stripped = line.strip()
    return stripped.startswith("- [x]") or stripped.startswith("- [X]")


def find_today_sections(lines):
    """「## 今日」で始まる（前方一致・サフィックス付き見出しを含む）節をすべて返す。
    各要素は (start, end)。start は見出し行のindex、end は次の「## 」見出し直前
    （無ければファイル末尾）のindex。見出しが1つも無ければ空リスト。
    """
    starts = [i for i, line in enumerate(lines) if line.strip().startswith(TODAY_HEADING)]
    sections = []
    for start in starts:
        end = len(lines)
        for i in range(start + 1, len(lines)):
            if lines[i].startswith("## "):
                end = i
                break
        sections.append((start, end))
    return sections


def find_month_section(lines):
    """「## 今月」で始まる最初の節を (start, end) で返す。無ければ None。
    end は次の「## 」見出し直前（無ければファイル末尾）のindex。
    """
    for start, line in enumerate(lines):
        if line.strip().startswith(MONTH_HEADING):
            end = len(lines)
            for i in range(start + 1, len(lines)):
                if lines[i].startswith("## "):
                    end = i
                    break
            return start, end
    return None


def complete_monthly_ids(lines, ids):
    """今月節の、ids に含まれるIDを持つ未完了行を [x] にする（lines をその場で書き換える）。
    戻り値は (完了にしたID, 今月節に見つからなかったID)。公開時に既に [x] になっている行のIDは、どちらにも入れない。
    """
    section = find_month_section(lines)
    done, missing = [], []
    for mid in ids:
        hit = False
        if section:
            start, end = section
            for i in range(start + 1, end):
                stripped = lines[i].strip()
                if stripped.startswith("- [ ]") and mid in MONTHLY_ID_RE.findall(stripped):
                    lines[i] = lines[i].replace("- [ ]", "- [x]", 1)
                    hit = True
                    break
        if hit:
            done.append(mid)
        elif not (section and any(is_checked_line(line) and mid in MONTHLY_ID_RE.findall(line)
                                  for line in lines[section[0] + 1:section[1]])):
            missing.append(mid)
    return done, missing


def roll_month(lines, run_date):
    """月マーカーが基準日の月より古ければ、今月節の完了行を取り除きマーカーを更新する
    （lines をその場で書き換える）。
    戻り値は None（何もしない）か (旧月, 新月, 退避先の見出し日付, 取り除いた行のリスト)。
    マーカーが読めない場合は文字列（表示用メッセージ）を返し、何もしない。
    """
    section = find_month_section(lines)
    if section is None:
        return None
    start, end = section
    marker_idx = None
    for i in range(start + 1, end):
        if MONTH_MARKER_RE.match(lines[i].strip()):
            marker_idx = i
            break
    if marker_idx is None:
        return "今月節の月マーカー（<!-- month: YYYY-MM -->）が読み取れないため繰越しません"
    old_month = MONTH_MARKER_RE.match(lines[marker_idx].strip()).group(1)
    new_month = run_date[:7]
    if old_month >= new_month:
        return None

    year, month = int(old_month[:4]), int(old_month[5:7])
    archive_date = "%s-%02d" % (old_month, calendar.monthrange(year, month)[1])

    kept, removed = [], []
    for i in range(start + 1, end):
        if i == marker_idx:
            kept.append("<!-- month: %s -->" % new_month)
        elif is_checked_line(lines[i]):
            removed.append(lines[i])
        else:
            kept.append(lines[i])
    lines[start + 1 : end] = kept
    return old_month, new_month, archive_date, removed


def is_capped_revise(stripped):
    """上限に数える改修の行か（タグが [改修] / [改修+画像] で、行のどこにも「（上限外）」が無い）。"""
    return bool(REVISE_TAG_RE.match(stripped)) and REVISE_EXEMPT_SUFFIX not in stripped


def _front_value(front, key):
    m = re.search(r"^%s:[ \t]*(\S+)[ \t]*$" % key, front, re.M)
    return m.group(1).strip("\"'") if m else None


def quota_applies(drink):
    """週3本枠の対象の飲みものか（紅茶だけ・D-0362）。drink が None（無記入）は紅茶として扱う。"""
    return drink is None or drink == drinks_lib.load_drinks()["default"]


def read_published_articles(posts_dir=POSTS_DIR):
    """posts_dir 直下の status: published の紅茶の記事を [(date, category), ...] で返す（週3本枠の計算用）。
    date・category が読めない記事と、紅茶以外の飲みものの記事（D-0362）は含めない。
    """
    articles = []
    if not os.path.isdir(posts_dir):
        return articles
    for name in sorted(os.listdir(posts_dir)):
        if not name.endswith(".md"):
            continue
        try:
            text = read_text(os.path.join(posts_dir, name))
        except OSError:
            continue
        m = FRONT_RE.match(text)
        if not m:
            continue
        front = m.group(1)
        if _front_value(front, "status") != "published" or not quota_applies(_front_value(front, "drink")):
            continue
        date, category = _front_value(front, "date"), _front_value(front, "category")
        if date and category:
            articles.append((date[:10], category))
    return articles


def jst_today():
    """今日の日付（日本時間）を YYYY-MM-DD で返す。"""
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).date().isoformat()


def category_quota_status(today, posts_dir=POSTS_DIR):
    """GD-0007（10〜12月は gift・seasons が週3本以上）の、today（YYYY-MM-DD・日本時間）時点の状態を返す（GD-0043）。
    対象期間外（10/1〜12/31 以外）は None。
    数えるのは、その週（月〜日）に date がある status: published の紅茶の gift・seasons 記事。
    改修と、ほかの飲みものの記事は数えない（D-0362）。
    足りない本数が今日を含む週の残り日数以上なら required（今日 gift・seasons の新規記事を出さないと届かない）。
    戻り値: dict(count, remaining_days, required, published_today, week_start, week_end)。
    """
    if not (QUOTA_FIRST_DAY <= today <= QUOTA_LAST_DAY):
        return None
    day = datetime.date.fromisoformat(today)
    week_start = day - datetime.timedelta(days=day.weekday())
    week_end = week_start + datetime.timedelta(days=6)
    start_s, end_s = week_start.isoformat(), week_end.isoformat()
    count = 0
    published_today = 0
    for date, category in read_published_articles(posts_dir):
        if category in QUOTA_CATEGORIES:
            if start_s <= date <= end_s:
                count += 1
            if date == today:
                published_today += 1
    remaining_days = (week_end - day).days + 1
    return {
        "count": count,
        "remaining_days": remaining_days,
        "required": (QUOTA_WEEKLY_MIN - count) >= remaining_days,
        "published_today": published_today,
        "week_start": start_s,
        "week_end": end_s,
    }


def category_quota_lines(status):
    """セッション開始時に出す行を返す。対象期間外（status が None）は何も出さない。"""
    if status is None:
        return []
    if status["required"]:
        return [
            "CATEGORY_QUOTA_REQUIRED 今週 %d/%d・残り%d日" % (status["count"], QUOTA_WEEKLY_MIN, status["remaining_days"]),
            "新規記事を gift・seasons で書く。題材は ideas.md、無ければ data/advance-pin-calendar.tsv の近い山から選ぶ",
        ]
    return ["CATEGORY_QUOTA_OK 今週 %d/%d" % (status["count"], QUOTA_WEEKLY_MIN)]


def category_quota_gate(category, status, revise, drink=None):
    """公開（新規・--revise）が週3本の要件に反しないかを判定する。(通すか, 理由) を返す。
    紅茶以外の飲みものの記事は止めない（drink が None なら紅茶・D-0362）。required でなければ常に通す。required の日は、新規公開は gift・seasons のみ、
    --revise は今日 gift・seasons の新規公開が既に1本以上あるときだけ通す。
    """
    if status is None or not status["required"] or not quota_applies(drink):
        return True, None
    head = "gift・seasons が今週 %d/%d 本（残り%d日）で、今日 gift・seasons の新規記事を出さないと週3本に届かない日です" % (
        status["count"], QUOTA_WEEKLY_MIN, status["remaining_days"])
    if revise:
        if status["published_today"] >= 1:
            return True, None
        return False, head + "。今日 gift・seasons の新規公開がまだ無いため、--revise は後回しにしてください"
    if category in QUOTA_CATEGORIES:
        return True, None
    return False, head + "。category: %s の新規公開は後回しにして、gift・seasons の新規記事を公開してください" % category


def quota_row_category(stripped):
    """今月節の行末「（slug・category）」「（slug・category: x）」の category を返す。読めなければ None。"""
    found = QUOTA_ROW_CATEGORY_RE.findall(stripped)
    return found[-1] if found else None


def is_held(stripped, today):
    """再開日前の保留の行か（再開日の当日から候補に戻る・D-0374）。"""
    m = HOLD_RE.search(stripped)
    return bool(m) and today < m.group(2)


def month_rows(lines, quota_required=False, today=None):
    """今月節の選べる未完了行（上から順）と、行末に添える注記を返す（D-0273・GD-0043・D-0374）。
    [CTR改修] の行と、再開日前の保留の行は選ばない。
    上限に数える改修の完了が REVISE_MONTHLY_CAP 件に達したら、上限に数える改修の未完了行も選ばず、
    注記「（改修上限 n/4・保留n行）」を返す。
    quota_required（今日 gift・seasons の新規記事を出さないと週3本に届かない日）のときは、
    改修の行（[改修]・[改修+画像]）を上限外も含めてすべて選ばず、gift・seasons の
    [新規記事執筆] の行だけを選び、注記「（週3本のため改修保留n行）」を返す。
    """
    today = today or jst_today()
    section = find_month_section(lines) if lines else None
    candidates = []
    done_count = 0
    if section:
        for line in lines[section[0] + 1:section[1]]:
            stripped = line.strip()
            if is_checked_line(stripped):
                if is_capped_revise(stripped):
                    done_count += 1
            elif stripped.startswith("- [ ]") and not CTR_TAG_RE.match(stripped):
                candidates.append(stripped)
    if quota_required:
        held = sum(1 for s in candidates if REVISE_TAG_RE.match(s))
        rows = [s for s in candidates if NEW_ARTICLE_TAG_RE.match(s) and quota_row_category(s) in QUOTA_CATEGORIES]
        note = "（週3本のため改修保留%d行）" % held
    else:
        capped = done_count >= REVISE_MONTHLY_CAP
        held = sum(1 for s in candidates if is_capped_revise(s)) if capped else 0
        rows = [s for s in candidates if not (capped and is_capped_revise(s))]
        note = "（改修上限 %d/%d・保留%d行）" % (done_count, REVISE_MONTHLY_CAP, held) if capped else ""
    return [s for s in rows if not is_held(s, today)], note


def monthly_next_line(lines, quota_required=False, today=None, extra=""):
    """今月節から MONTHLY_NEXT（最初の選べる行）か MONTHLY_NONE を返す。選び方は month_rows。extra は行末に足す注記。"""
    rows, note = month_rows(lines, quota_required, today)
    if rows:
        return "MONTHLY_NEXT: %s%s%s" % (rows[0], note, extra)
    return "MONTHLY_NONE%s%s" % (note, extra)


def _load_script(filename):
    spec = importlib.util.spec_from_file_location(
        os.path.splitext(filename)[0].replace("-", "_"), os.path.join(SCRIPTS_DIR, filename))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def stock_indexes(lines):
    """ideas.md「## ストック」節の、チェックボックス付きの行の番号（0始まり）を返す。"""
    found, inside = [], False
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("## "):
            inside = stripped == STOCK_HEADING
        elif inside and stripped.startswith(("- [ ]", "- [x]", "- [X]")):
            found.append(i)
    return found


def parse_idea(line):
    """ネタ帳の1行を読む。欄が足りなければ None。mark は候補の印（無い・読めないときは None）。"""
    parts = [p.strip() for p in line.strip().split(" | ")]
    if len(parts) < 5:
        return None
    m = CANDIDATE_RE.match(parts[3])
    return {"row": line.strip(), "title": parts[0][5:].strip(), "kind": parts[1], "added": parts[-1],
            "done": is_checked_line(line), "marked": parts[3].startswith(CANDIDATE_PREFIX),
            "mark": m.groups() if m else None}


def idea_mark_slug(line):
    """ネタ帳の行の候補の印にある slug を返す。印が無ければ None（prune-used-ideas.py・check-doc-governance.py が使う）。"""
    idea = parse_idea(line)
    return idea["mark"][0] if idea and idea["mark"] else None


def _to_date(text):
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        return None


def idea_candidates(ideas_lines, month_lines, today, quota_required=False, posts_dir=None):
    """ネタ帳の候補を並べて返す（D-0374）。戻り値: (行のリスト, 印が読めない行のリスト)。条件と並びは docstring 参照。"""
    day = datetime.date.fromisoformat(today)
    duplicate = _load_script("check-topic-duplicate.py")
    duplicate.POSTS_DIR = posts_dir or POSTS_DIR
    posts = duplicate.load_existing_posts()
    categories = _load_script("check-article-portability.py").load_category_slugs()
    section = find_month_section(month_lines) if month_lines else None
    month_slugs = set()
    if section:
        for line in month_lines[section[0] + 1:section[1]]:
            month_slugs.update(ROW_SLUG_RE.findall(line)[-1:])
    timing = None
    peaks, others, unreadable = [], [], []
    for i in stock_indexes(ideas_lines):
        idea = parse_idea(ideas_lines[i])
        if idea is None or idea["done"] or not idea["marked"]:
            continue
        slug, category, _all_year, start, peak = idea["mark"] or (None,) * 5
        if slug is None or category not in categories or any(d and not _to_date(d) for d in (start, peak)):
            unreadable.append(idea["row"])
            continue
        if not idea["kind"].startswith("記事") or "http" not in HOLD_RE.sub("", idea["row"]) or is_held(idea["row"], today):
            continue
        if quota_required and category not in QUOTA_CATEGORIES:
            continue
        if start and today < start:
            continue
        if peak:
            peak_day = _to_date(peak)
            if not 0 <= (peak_day - day).days <= TOPIC_PEAK_LEAD_MAX:
                continue
            timing = timing or _load_script("publish-article.py")
            if timing.judge_publish_timing([(peak_day.month, peak_day.day)], day)[0] == "ng":
                continue
        if slug in month_slugs or any(duplicate.judge_candidate(c, posts)[0] == "DUPLICATE" for c in (slug, idea["title"])):
            continue
        if peak:
            peaks.append((peak, idea["row"]))
        else:
            others.append((idea["added"], idea["row"]))
    peaks.sort(key=lambda x: x[0])
    others.sort(key=lambda x: x[0], reverse=True)
    return [row for _key, row in peaks + others], unreadable


def topic_state(month_lines, ideas_lines, today, quota_required=False, posts_dir=None):
    """今日の題材の候補をまとめて返す（D-0374。終了時の検査 stop-hook-check.py も使う）。
    戻り値: dict(rows=候補の行［今月節→ネタ帳］, usable=使える題材の数, refill=補充要か, unreadable=印が読めない行)。
    """
    month, _note = month_rows(month_lines, quota_required, today)
    ideas, unreadable = idea_candidates(ideas_lines, month_lines, today, quota_required, posts_dir)
    usable = sum(1 for s in month if NEW_ARTICLE_TAG_RE.match(s)) + len(ideas)
    day = datetime.date.fromisoformat(today)
    recent = False
    for i in stock_indexes(ideas_lines):
        idea = parse_idea(ideas_lines[i])
        added = _to_date(idea["added"]) if idea and idea["kind"].startswith("記事") else None
        recent = recent or bool(added and 0 <= (day - added).days <= TOPIC_RECENT_DAYS)
    refill = usable < TOPIC_REFILL_MIN or (usable < TOPIC_REFILL_SOFT and not recent)
    return {"rows": month + ideas, "month": len(month), "usable": usable, "refill": refill, "unreadable": unreadable}


def topic_lines(month_lines, ideas_lines, today, quota_required=False, posts_dir=None):
    """開始時に出す MONTHLY_NEXT / MONTHLY_NONE と TOPIC_NEXT の行を返す（D-0374）。
    候補の判定に失敗しても MONTHLY_NEXT / MONTHLY_NONE は必ず返し、エラーの1行を添える。
    """
    try:
        state = topic_state(month_lines, ideas_lines, today, quota_required, posts_dir)
    except Exception as e:  # noqa: BLE001
        return [monthly_next_line(month_lines, quota_required, today),
                "【エラー】ネタ帳の候補の判定に失敗しました: %s" % e]
    extra = "（使える題材%d本・補充要）" % state["usable"] if state["refill"] else ""
    out = [monthly_next_line(month_lines, quota_required, today, extra)]
    first = 1 if state["month"] else 0
    out += ["TOPIC_NEXT: %s" % row for row in state["rows"][first:TOPIC_SHOWN]]
    if state["unreadable"]:
        out.append("【注意】ideas.md の候補の印が読めない行が%d件あります（書き方は rotate-today-tasks.py の docstring）: %s"
                   % (len(state["unreadable"]), " ／ ".join(r[:50] for r in state["unreadable"])))
    return out


def title_desc(text):
    """記事の frontmatter の (title, description) を、引用符を外して返す。無い項目は空文字。"""
    m = FRONT_RE.match(text)
    front = m.group(1).replace("\r\n", "\n") if m else ""
    found = [re.search(r"^%s:[ \t]*(.*?)[ \t]*$" % key, front, re.M) for key in ("title", "description")]
    return tuple(x.group(1).strip("\"'") if x else "" for x in found)


def _git(site_dir, *args):
    proc = subprocess.run(["git", "-C", site_dir] + list(args), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=20)
    if proc.returncode != 0:
        raise RuntimeError("git %s: %s" % (args[0], (proc.stderr or "").strip()[:200]))
    return proc.stdout


def title_desc_changes(since, until=None, slug=None, site_dir=None):
    """既存の記事の title か description が変わったコミットを [(コミットの日, slug), ...] で古い順に返す（D-0375）。
    since（その日を含む）・until（その日を含む）は YYYY-MM-DD・日本時間。新規公開と、本文だけの変更は含めない。
    git が使えないときは例外にする。
    """
    site_dir = site_dir or SITE_DIR
    args = ["log", "--reverse", "--diff-filter=M", "-G^(title|description):", "--since=%s 00:00:00 +0900" % since]
    if until:
        args.append("--until=%s 23:59:59 +0900" % until)
    out = _git(site_dir, *args, "--format=commit %H %cs", "--name-only", "--",
               "src/content/posts/%s" % ("%s.md" % slug if slug else ""))
    found, sha, day = [], None, None
    for line in out.split("\n"):
        if line.startswith("commit "):
            _word, sha, day = line.split(" ")
        elif line.endswith(".md"):
            after, before = (_git(site_dir, "show", "%s:%s" % (rev, line)) for rev in (sha, sha + "~1"))
            if title_desc(after) != title_desc(before):
                found.append((day, os.path.splitext(os.path.basename(line))[0]))
    return found


def ctr_week_state(today, site_dir=None, queue_path=None, experiments_path=None):
    """today を含む週（月〜日）の CTR改修の状態を返す（D-0375）。数えられないときは例外にする。
    戻り値: dict(done=実施した slug, waiting=実装待ちの実験の slug, busy=実施中・実装待ちの実験の slug,
    busy_all=全記事が対象の実験があるか, limit=週の上限)。
    """
    ex = _load_script("experiments.py")
    queue = [line.split("\t") for line in read_text(queue_path or MONTHLY_QUEUE_LEDGER).split("\n") if line.strip()]
    tag, slug = queue[0].index("タグ"), queue[0].index("slug")
    known = {row[slug] for row in queue[1:] if row[tag] == "CTR改修"}
    experiments_path = experiments_path or EXPERIMENTS_LEDGER
    if not os.path.isfile(experiments_path):
        raise RuntimeError("%s がありません" % os.path.basename(experiments_path))
    rows = ex.load_ledger(experiments_path)
    waiting = set()
    for row in rows:
        if row["対象"] == ex.SEARCH_CTR:
            slugs = ex.range_slugs(row["範囲"])
            known.update(slugs)
            if row["状態"] == "実装待ち":
                waiting.update(slugs)
    busy = ex.busy_targets(rows)
    prefix = ex.SEARCH_CTR + ":"
    day = datetime.date.fromisoformat(today)
    monday = day - datetime.timedelta(days=day.weekday())
    changes = title_desc_changes(monday.isoformat(), (monday + datetime.timedelta(days=6)).isoformat(), site_dir=site_dir)
    return {"done": {s for _day, s in changes if s in known}, "waiting": waiting,
            "busy": {key[len(prefix):] for key in busy if key.startswith(prefix)}, "busy_all": ex.SEARCH_CTR in busy,
            "limit": ex.SEARCH_CTR_WEEK_MAX}


def ctr_next_lines(month_lines, today, site_dir=None, queue_path=None, experiments_path=None):
    """開始時に出す CTR_NEXT の行（0〜1行）を返す（D-0375）。条件は docstring 参照。例外は出さない。"""
    section = find_month_section(month_lines) if month_lines else None
    rows = [l.strip() for l in month_lines[section[0] + 1:section[1]]] if section else []
    rows = [r for r in rows if r.startswith("- [ ]") and CTR_TAG_RE.match(r) and not is_held(r, today)]
    if not rows:
        return []
    try:
        state = ctr_week_state(today, site_dir, queue_path, experiments_path)
    except Exception as e:  # noqa: BLE001
        return ["【注意】今週の CTR改修の数を数えられないため、CTR_NEXT を出しません: %s" % e]
    used = len(state["done"] | state["waiting"])
    if used >= state["limit"] or state["busy_all"]:
        return []
    for row in rows:
        if ROW_SLUG_RE.findall(row)[-1:] and ROW_SLUG_RE.findall(row)[-1] not in state["busy"]:
            return ["CTR_NEXT: %s（新規記事の公開後に、追加で行う・今週%d本目）" % (row, used + 1)]
    return []


def fetched_urls(date_text, log_path=None):
    """data/webfetch-log.md の date_text の行にある URL の集合を返す。読めなければ空。"""
    found = set()
    try:
        with io.open(log_path or WEBFETCH_LOG, encoding="utf-8", errors="replace") as f:
            for line in f:
                entry = WEBFETCH_LOG_ENTRY_RE.match(line)
                if entry and entry.group(1) == date_text:
                    found.add(entry.group(2))
    except OSError:
        pass
    return found


def count_holds_on(month_lines, ideas_lines, date_text, log_path=None):
    """date_text に記録した保留の行の数（D-0374）。その日に WebFetch で読んだ URL がある行だけを数える
    （手動と、1日1本の題材でない [CTR改修] の行は数えない）。"""
    fetched = fetched_urls(date_text, log_path)
    section = find_month_section(month_lines) if month_lines else None
    rows = month_lines[section[0] + 1:section[1]] if section else []
    rows = [r for r in rows if r.strip().startswith("- [ ]") and not CTR_TAG_RE.match(r.strip())] + [ideas_lines[i] for i in stock_indexes(ideas_lines)]
    holds = [HOLD_RE.search(r) for r in rows]
    return sum(1 for m in holds if m and m.group(1) == date_text and m.group(3) in fetched)


def complete_monthly_slug(lines, slug, tag_re=NEW_ARTICLE_TAG_RE):
    """今月節の、行末の「（slug・カテゴリ）」が slug と同じ未完了行を [x] にする（lines をその場で書き換える）。
    対象のタグは tag_re（既定は [新規記事執筆]。CTR改修は CTR_TAG_RE）。publish-article.py が公開の直後に使う
    （D-0374・D-0375）。完了にした行数を返す。
    """
    section = find_month_section(lines)
    count = 0
    if section:
        for i in range(section[0] + 1, section[1]):
            stripped = lines[i].strip()
            if (stripped.startswith("- [ ]") and tag_re.match(stripped)
                    and ROW_SLUG_RE.findall(stripped)[-1:] == [slug]):
                lines[i] = lines[i].replace("- [ ]", "- [x]", 1)
                count += 1
    return count


def find_hold_row(target, month_lines, ideas_lines):
    """--hold の対象の行を探す。戻り値: ("tasks"か"ideas", 行番号)。1行に決まらなければ ValueError。"""
    section = find_month_section(month_lines)
    month = [(i, month_lines[i].strip()) for i in range(section[0] + 1, section[1])] if section else []
    month = [(i, s) for i, s in month if s.startswith("- [ ]")]
    if re.match(r"^M-\d+$", target):
        hits = [("tasks", i) for i, s in month if target in MONTHLY_ID_RE.findall(s)[:1]]
    else:
        hits = [("tasks", i) for i, s in month if ROW_SLUG_RE.findall(s)[-1:] == [target]]
        hits += [("ideas", i) for i in stock_indexes(ideas_lines)
                 if not is_checked_line(ideas_lines[i]) and idea_mark_slug(ideas_lines[i]) == target]
        if not hits:  # 1行に複数の記事がある改修の行
            token = re.compile(r"(?<![a-z0-9-])%s(?![a-z0-9-])" % re.escape(target))
            hits = [("tasks", i) for i, s in month if REVISE_TAG_RE.match(s) and token.search(s)]
    if len(hits) != 1:
        raise ValueError("対象の未完了の行が%d件のため決められません: %s" % (len(hits), target))
    return hits[0]


def hold_row(line, kind, mark):
    """行に保留の印を付けて返す（前の保留の印は置き換える）。位置は、今月節ではタグの直後、ネタ帳では候補の印の直後。"""
    line = HOLD_RE.sub("", line, count=1)
    if kind == "tasks":
        at = MONTH_ROW_HEAD_RE.match(line).end()
    else:
        at = line.index("】", line.index(CANDIDATE_PREFIX)) + 1
    return line[:at] + mark + line[at:]


def check_hold_args(until, url, reason, manual, today):
    """--hold の引数の誤りを返す。問題が無ければ None。"""
    until_day, day = _to_date(until or ""), datetime.date.fromisoformat(today)
    if until_day is None or not 1 <= (until_day - day).days <= HOLD_MAX_DAYS:
        return "--until は %s から %s までの日付（YYYY-MM-DD）にしてください" % (
            day + datetime.timedelta(days=1), day + datetime.timedelta(days=HOLD_MAX_DAYS))
    if not reason or not reason.strip():
        return "--reason に足りない点を1行で書いてください"
    banned = ["【", "】", "|", "\n", "\r", "[M-", REVISE_EXEMPT_SUFFIX]
    banned += list(_load_script("check-doc-governance.py").IDEAS_FORBIDDEN_WORDS)
    hits = [w for w in banned if w in reason]
    if hits:
        return "--reason に使えない文字があります: %s" % "・".join(repr(w) for w in hits)
    if manual:
        return "--manual と --url は同時に使えません" if url else None
    if not url:
        return "--url に今日読んだページを書いてください（サイトが落ちていて読めないときだけ --manual）"
    if url not in fetched_urls(today):
        return "この URL は data/webfetch-log.md の今日（%s）の行にありません: %s" % (today, url)
    return None


def run_hold():
    """--hold: 題材の行に保留の印を書き、次の候補を出す（D-0374）。断ったときは何も書かず 1 を返す。"""
    today = get_arg("--date") or jst_today()
    target = get_arg("--hold")
    until, url, reason, manual = get_arg("--until"), get_arg("--url"), get_arg("--reason"), "--manual" in sys.argv
    paths = {"tasks": get_arg("--tasks-file") or get_arg("--file") or TASKS_MD, "ideas": get_arg("--ideas-file") or IDEAS_MD}
    try:
        error = check_hold_args(until, url, reason, manual, today)
        if error:
            raise ValueError(error)
        if not target:
            raise ValueError("--hold に slug か M番号を書いてください")
        texts = {}
        for kind, path in paths.items():
            with io.open(path, encoding="utf-8", newline="") as f:  # 改行コードを変えない
                texts[kind] = f.read()
        lines = {kind: text.split("\n") for kind, text in texts.items()}
        kind, index = find_hold_row(target, lines["tasks"], lines["ideas"])
    except (ValueError, OSError) as e:
        print("保留にできません: %s" % e)
        return 1
    mark = "【保留 %s→%s %s %s】" % (today, until, "手動" if manual else "url=" + url, reason.strip())
    lines[kind][index] = hold_row(lines[kind][index], kind, mark)
    if "--dry-run" not in sys.argv:
        with io.open(paths[kind], "w", encoding="utf-8", newline="") as f:
            f.write("\n".join(lines[kind]))
    print("保留にしました（%s %d行目）: %s" % (os.path.basename(paths[kind]), index + 1, lines[kind][index].strip()))
    print("今日節に写した同じ題材の行があれば消し、次の題材へ進んでください。")
    for line in topic_lines(lines["tasks"], lines["ideas"], today, print_category_quota(), get_arg("--posts-dir")):
        print(line)
    return 0


def get_arg(name):
    if name in sys.argv:
        idx = sys.argv.index(name)
        if idx + 1 < len(sys.argv):
            return sys.argv[idx + 1]
    return None


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if "--hold" in sys.argv:
        sys.exit(run_hold())

    # どの位置で終わっても、最後に MONTHLY_NEXT / MONTHLY_NONE・TOPIC_NEXT・CTR_NEXT を出す。
    # state["lines"] は「最後にファイルへ反映された（dry-runなら反映されるはずの）内容」。
    state = {"lines": None}
    code = 0
    try:
        code = run(state)
    finally:
        quota_required = print_category_quota()
        ideas_path = get_arg("--ideas-file") or IDEAS_MD
        ideas_lines = read_text(ideas_path).split("\n") if os.path.isfile(ideas_path) else []
        for line in topic_lines(state["lines"] or [], ideas_lines, get_arg("--date") or jst_today(),
                                quota_required, get_arg("--posts-dir")):
            print(line)
        for line in ctr_next_lines(state["lines"] or [], get_arg("--date") or jst_today()):
            print(line)
    sys.exit(code)


def print_category_quota():
    """週3本の判定行を出し、「今日 gift・seasons の新規記事が必要」なら True を返す（GD-0043）。
    判定に失敗しても開始時チェックを止めず、エラーの1行を出す（黙って飛ばさない）。
    """
    try:
        status = category_quota_status(get_arg("--date") or jst_today(), get_arg("--posts-dir") or POSTS_DIR)
    except Exception as e:  # noqa: BLE001
        print("【エラー】週3本の判定に失敗しました: %s" % e)
        return False
    for line in category_quota_lines(status):
        print(line)
    return bool(status and status["required"])


def run(state):
    dry_run = "--dry-run" in sys.argv
    target = get_arg("--tasks-file") or get_arg("--file") or TASKS_MD
    archive_path = get_arg("--archive-file") or ARCHIVE_MD
    date_arg = get_arg("--date")
    today = date_arg if date_arg else datetime.date.today().isoformat()
    datetime.date.fromisoformat(today)  # 形式が不正なら例外で止める

    if not os.path.isfile(target):
        print("対象ファイルが見つかりません: %s" % target)
        return 0

    text = read_text(target)
    lines = text.split("\n")
    state["lines"] = list(lines)

    sections = find_today_sections(lines)
    new_marker_line = "<!-- date: %s -->" % today

    recreated = False
    if not sections:
        insert_at = None
        for i, line in enumerate(lines):
            if line.startswith(WEEK_HEADING):
                insert_at = i
                break
        if insert_at is None:
            for i, line in enumerate(lines):
                if line.startswith("## "):
                    insert_at = i
                    break
        new_section = [TODAY_HEADING, new_marker_line, ""]
        if insert_at is None:
            if lines and lines[-1].strip() != "":
                lines.append("")
            insert_at = len(lines)
            new_section = [TODAY_HEADING, new_marker_line]
        lines[insert_at:insert_at] = new_section
        recreated = True
        print("「## 今日」節が無かったため、日付マーカー（%s）付きで作り直しました。" % today)

    # 節ごとに独立して判定する。lines への削除・置換は、後ろの節から適用すれば
    # 前の節のindexに影響しないため、開始indexの降順で処理する。
    unreadable_headings = []
    touched_reports = []  # (heading_text, 状態の説明, removed_count, removed_lines)
    pending_archives = []  # (marker_date, removed_lines) を書き込み前に集めておく

    for start, end in sorted(sections, key=lambda s: s[0], reverse=True):
        heading_text = lines[start].strip()
        marker_idx = start + 1
        has_marker = marker_idx < end and DATE_MARKER_RE.match(lines[marker_idx])
        marker_date = DATE_MARKER_RE.match(lines[marker_idx]).group(1) if has_marker else None

        if not has_marker:
            if marker_idx < end and DATE_MARKER_PREFIX_RE.match(lines[marker_idx].strip()):
                unreadable_headings.append(heading_text)
                continue
            lines.insert(marker_idx, new_marker_line)
            touched_reports.append((heading_text, "日付マーカーが無かったため挿入: %s" % today, 0, []))
            continue

        if marker_date == today:
            continue

        section_content = lines[marker_idx + 1 : end]
        kept = []
        removed = []
        for line in section_content:
            if is_checked_line(line):
                removed.append(line)
            else:
                kept.append(line)

        if removed:
            pending_archives.append((marker_date, list(removed)))

        remains = any(l.strip().startswith("- [") for l in kept)

        if remains:
            new_section = [lines[start], new_marker_line] + kept
            lines[start:end] = new_section
            touched_reports.append((heading_text, "マーカー更新: %s -> %s" % (marker_date, today),
                                    len(removed), removed))
        else:
            # 未完了行が1つも残らない → 見出しは残し、基準日の日付マーカーだけにする
            lines[start:end] = [lines[start], new_marker_line, ""]
            touched_reports.append((heading_text, "マーカー更新（未完了行なし・見出しと日付マーカーのみ残す）: %s -> %s"
                                    % (marker_date, today), len(removed), removed))

    if unreadable_headings:
        for h in unreadable_headings:
            print("日付マーカーが読み取れないため触れません: %s" % h)

    if sections and not touched_reports:
        print("NO_ROTATE")

    # 表示は元の並び順（ファイル上から下）にしたいので開始indexの降順で積んだ
    # touched_reports を反転する。
    for heading_text, status, removed_count, removed_lines in reversed(touched_reports):
        print("見出し: %s / %s / 削除件数: %d件" % (heading_text, status, removed_count))
        for line in removed_lines:
            print(line)

    # 今月節: 今日節から消した完了行の [M-nn] を、今月節の同じIDの行へ反映する
    done_ids_input = []
    for report in reversed(touched_reports):
        for line in report[3]:
            for mid in MONTHLY_ID_RE.findall(line):
                if mid not in done_ids_input:
                    done_ids_input.append(mid)
    done_ids, missing_ids = complete_monthly_ids(lines, done_ids_input)
    for mid in done_ids:
        print("今月節: [%s] を完了にしました" % mid)
    for mid in missing_ids:
        print("今月節: [%s] は未完了行として見つからないため変更しません" % mid)

    # 今月節: 月が替わっていれば完了行を退避し、月マーカーを更新する
    rolled = roll_month(lines, today)
    month_archive = None
    if isinstance(rolled, str):
        print(rolled)
        rolled = None
    elif rolled:
        old_month, new_month, archive_date, month_removed = rolled
        print("見出し: %s / 月マーカー更新: %s -> %s / 退避件数: %d件"
              % (MONTH_HEADING, old_month, new_month, len(month_removed)))
        for line in month_removed:
            print(line)
        if month_removed:
            month_archive = (archive_date, list(month_removed))

    if not touched_reports and not done_ids and not rolled and not recreated:
        return 0

    if not dry_run:
        entries = list(pending_archives)
        if month_archive:
            entries.append(month_archive)
        if entries:
            try:
                archive_removed_lines(archive_path, entries)
            except Exception as e:
                print("退避に失敗したため tasks.md への書き込みを中止します: %s" % e)
                return 1
        for marker_date, removed_lines in pending_archives:
            print("退避先: %s（%s・%d件）" % (archive_path, marker_date, len(removed_lines)))
        if month_archive:
            print("退避先: %s（%s・%d件・今月節）" % (archive_path, month_archive[0], len(month_archive[1])))
        write_text(target, "\n".join(lines))

    state["lines"] = lines
    return 0


if __name__ == "__main__":
    main()
