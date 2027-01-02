# -*- coding: utf-8 -*-
r"""Growth Agent の「元に戻せる実験」の台帳 data/experiments.tsv を扱う唯一の入口（S-0027 ①）。

台帳（タブ区切り・UTF-8・LF・1行目ヘッダー）の列（この順）:
  実験ID／状態／種別／対象／内容／設定キー／設定値／範囲／主指標／開始日／判定日／延長／判定／根拠／D番号
  - 状態: 実装待ち／実行中／標準／戻し／不採用
      実装待ち = 種別「ルール」で、窓口の指示文による実装を待っている
      標準     = 効いたので格上げした。種別「設定」は継続判定で自動的に、種別「ルール」は継続判定のあと
                 standardize で窓口の指示を実装し終えたときに入る。設定の設定値は以後も有効
  - 範囲: 「pin>=NNN」「channel=twitter」「slug=a,b」などを「＋」でつないだ形。
    設定値の適用条件と集計の対象を、この1列で兼ねる。空欄は全体。
  - 延長: 判定日を7日延ばした回数（0 か 1）
  - 判定: 空欄／「継続 YYYY-MM-DD」／「戻し YYYY-MM-DD」
台帳はこのスクリプトだけが書く（手で編集しない）。

使い方:
  python site/scripts/experiments.py list
  python site/scripts/experiments.py adopt <audit.mdのパス> <提案番号...> [--dry-run] [--d D-NNNN]
  python site/scripts/experiments.py start <EX-NNNN>
  python site/scripts/experiments.py measure --week-end YYYY-MM-DD --out <ディレクトリ>
  python site/scripts/experiments.py judge <EX-NNNN> 継続|戻し|延長 --reason "<根拠>" [--d D-NNNN]
  python site/scripts/experiments.py judge-due --week-end YYYY-MM-DD [--status <experiments-status.json>] [--dry-run]
  python site/scripts/experiments.py standardize <EX-NNNN> --d D-NNNN
  python site/scripts/experiments.py correct <EX-NNNN> 継続|戻し --reason "<理由>" [--d D-NNNN]

adopt: 監査の「## 新しい実験の提案」節の ```tsv ブロックから、指定した提案番号の行だけを台帳へ足す。
  同じ「対象」に状態が実装待ち・実行中（継続判定済みを除く）の行があれば拒否する（S-0027 ②）。
  search-ctr だけは記事単位（D-0332）: 範囲の slug= で 1〜2本を名指しし、同じ記事に実装待ち・実行中の行があれば拒否、
  同じ週（月〜日・JST。根拠の採用日で判定・不採用の行は数えない）に採用した slug の合計が2本を超えれば拒否、
  EX-IL1 の7本（FROZEN_SLUGS）は 2026-12-09 まで拒否する。
  ブロックの列（この順）: 提案番号(P-N)／種別／対象／内容／設定キー／設定値／範囲／主指標／判定までの日数
  （設定キー・設定値の「-」は空欄として読む）
  開始日=採用日の翌日、判定日=開始日＋日数。種別「設定」は実行中で入る（設定キーが KEYS に無ければ拒否）。
  種別「ルール」は実装待ちで入る（日付は仮。start で付け直す）。判定までの日数は主指標ごとの下限
  （MIN_DAYS）未満を拒否する。
measure: experiments-status.json・pin-14d.json・sns-posts-7d.json を --out へ書く。
  Buffer は growth-metrics.py の buffer.sent_posts を1回だけ呼ぶ。GSC は gsc-ctr-28d の実行中の実験が
  あるときだけ growth-metrics.py の gsc.search_analytics_by_page を呼ぶ。ピンは data/pin-daily-metrics.tsv。
  比較は中央値: ピン=範囲内のピンと開始日より前の同じ枚数のピン／X・Threads=範囲内の投稿と開始前14日の
  投稿。CTR（主指標 gsc-ctr-28d）は中央値を使わず、比較の相手つきで判定する（D-0376・下の「CTR の判定」）。
  X の記事なし投稿（data/x-standalone-posted.tsv の予約済みの postId と Buffer の投稿IDが一致するもの・D-0294）は、
  対象が x-standalone の実験を除くすべての実験で、x-impr-7d・threads-views-7d の前・後から除く（ほかの投稿文の実験を
  汚さないため）。対象が x-standalone の実験は逆に、前・後とも記事なし投稿だけを数える（期間の決め方は同じ）。
  sns-posts-7d.json には残し、post_id と standalone: true を付ける（監査が参考に読む）。
  動画の投稿（data/video-buffer-posted.tsv の postId と一致するもの・D-0298）も同じく前・後から除き、
  sns-posts-7d.json には video: true を付けて残す。
  EX-0004（対象 image-style）・EX-0005（対象 post-text）の行には、全体の値と並べて "narrowed"（絞り込んだ値と条件）を
  出す（NARROW_EXPERIMENTS。実験IDと対象が合う行だけ）。image-style は「- 型:」が比較グリッドで文言3件のピン、post-text は本文のURLの utm_content が範囲の
  pin>=N 以上の X 投稿。この2つの判定案（proposal）は絞り込んだ前後で決め（条件は下の判定案と同じ）、全体の値による案は
  "whole_proposal"・judge-due の根拠の「；参考: 全体 中央値 前X 後Y」に残す。
  判定案（ピン・X・Threads）: 判定日に達し、後が前より上なら継続、以下なら戻し。対象が0件（または比べる前が
  0件）なら、延長0で延長・延長1で戻し。件数が少ないことは保留の理由にしない。判定日前は「途中」。
  CTR の判定（D-0376）: 開始前28日（前）と開始後28日（後）の、GSC のページ別の全行を期間ごとに1回ずつ取る。
  クリック率はクリックの合計÷表示の合計。比 =（対象の後÷前）÷（比較の相手の後÷前）が 1.0 以上なら継続、
  未満なら戻し。比較の相手は、status: published で date が前の期間の初日より前、前の初日〜後の最終日に
  title・description が変わっておらず（rotate-today-tasks.py の title_desc_changes）、その期間に search-ctr の
  実験の対象（不採用の行を除く）でなく、前後の両方で検索の表示がある記事。比較の相手が取れない・対象の変更前の
  クリックが0件・比が出せないときは「判定できない」（台帳には記録しない。閉じるには judge を手で使う）。
judge: 戻し=状態を戻しにする（設定値はその時点で無効）。継続=種別「設定」は標準にして設定値を残す／
  種別「ルール」は判定欄に継続と記録するだけ（標準化は窓口の指示で行い、そのあと standardize で台帳を閉じる）。
  延長=判定日を7日延ばす（上限1回）。実装待ちの行に戻しを付けると不採用になる。
standardize: 状態が「実行中」で判定が「継続 …」の行（標準化待ち）だけを、状態「標準」にする。窓口の指示で標準のルールに
  格上げし終えたときに使う。--d に標準化の D番号（D-NNNN）が要る。根拠と D番号の欄に追記する。標準になった行は
  list・measure の standardization_pending・busy_targets から外れる（判定・集計の対象にもならない）。
correct: 記録した判定を訂正する。判定のある行（状態「戻し」か、継続判定済みの「実行中」）だけが対象で、
  「標準」になった行と、今の判定と同じ判定は拒否する。継続=種別「設定」は標準／種別「ルール」は実行中（標準化待ち）、
  戻し=状態を戻しにする。元の判定と訂正の日付・理由は根拠の欄に追記する（列は増やさない）。
  ルールやコードの切り替えは行わない（台帳だけを直す）。
judge-due: 判定日が --week-end 以前の実行中の行（継続判定済みを除く）に、measure の判定案（継続／戻し／延長）を
  judge と同じ処理で記録する（根拠「中央値 前X 後Y 件数n/m」。CTR は対象と相手の値・2つの比。「判定できない」は
  JUDGE_DUE_SKIP で理由を出して記録しない）。--status があればその判定案を使う（週次 gateway が
  監査の有効判定のあとに呼ぶ）。ルール型の戻しは「RULE_REVERT_NEEDED EX-NNNN」を出す（コードは窓口の指示で戻す）。
  同じ週末日で記録済みの行（根拠に「judge-due（週末日 …）」がある）は飛ばす（gateway の再実行に備える）。
  --week-end は「判定した日」。週次の gateway は対象週の末日ではなく、週次を実行した日（日本時間）を渡す
  （対象週の翌週以降に判定日が来る実験を、次の週次まで1〜2週待たせないため・D-0346）。根拠の「週末日」は
  従来の名称のまま、この日付が入る。--status を使うときは、その week_end も同じ日でなければ拒否する。
  --dry-run は判定対象の一覧（JUDGE_DUE_TARGET）だけを出す。集計（通信）も台帳の書き込みもしない。

生成スクリプトから設定値を読む口は active_setting()（import して使う）。

終了コード: 0=正常 / 1=拒否・入力不備・書き込み失敗
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import importlib.util
import io
import json
import os
import re
import statistics
import subprocess
import sys
from fractions import Fraction

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))
LEDGER = os.path.join(PROJECT_ROOT, "data", "experiments.tsv")
PIN_DAILY_METRICS_TSV = os.path.join(PROJECT_ROOT, "data", "pin-daily-metrics.tsv")
PINS_DIR = os.path.join(PROJECT_ROOT, "output", "pins")
X_STANDALONE_LEDGER = os.path.join(PROJECT_ROOT, "data", "x-standalone-posted.tsv")
VIDEO_BUFFER_LEDGER = os.path.join(PROJECT_ROOT, "data", "video-buffer-posted.tsv")
GROWTH_METRICS_SCRIPT = os.path.join(SCRIPT_DIR, "growth-metrics.py")
ROTATE_SCRIPT = os.path.join(SCRIPT_DIR, "rotate-today-tasks.py")
POSTS_DIR = os.path.join(PROJECT_ROOT, "site", "src", "content", "posts")

COLUMNS = ("実験ID", "状態", "種別", "対象", "内容", "設定キー", "設定値", "範囲", "主指標",
           "開始日", "判定日", "延長", "判定", "根拠", "D番号")
PROPOSAL_COLUMNS = ("提案番号", "種別", "対象", "内容", "設定キー", "設定値", "範囲", "主指標", "判定までの日数")
PROPOSAL_SECTION = "## 新しい実験の提案"

STATES = ("実装待ち", "実行中", "標準", "戻し", "不採用")
KINDS = ("設定", "ルール")
TARGETS = ("pin-hook", "image-style", "post-text", "x-standalone", "search-ctr")
# search-ctr だけは記事単位で同時に回せる（同じ記事は1つ）。週2本 = 1提案 2本まで・同じ週（月〜日・JST。
# 週は根拠の「（YYYY-MM-DD採用）」の採用日で決める）に採用した slug の合計 2本まで（D-0332）。
SEARCH_CTR = "search-ctr"
SEARCH_CTR_PROPOSAL_MAX = 2
SEARCH_CTR_WEEK_MAX = 2
ADOPTED_ON_RE = re.compile(r"^採用: .*?（(\d{4}-\d{2}-\d{2})採用）")
# EX-IL1（内部リンク実験・D-0324）の対象2本と比較用5本（reports/2026-11-07-2.md）。判定日 S-0032 の 2026-12-09
# （その日を含む）まで search-ctr の対象にしない。title・description を変えると EX-IL1 の比較が崩れるため（D-0332）。
_EX_IL1_UNTIL = dt.date(2026, 12, 9)
FROZEN_SLUGS = {slug: _EX_IL1_UNTIL for slug in (
    "mizudashi-koucha-hozon-eisei-qa", "koucha-shomikigen-kireta-fuumi-mikiwame",      # 対象
    "koucha-mizu-nansui-kousui", "kimun-koucha-tanoshimikata", "monburan-kuri-sweets-koucha-erabikata",
    "seiron-koucha-santi-kubun", "nilgiri-koucha-nyumon")}                              # 比較用
# 主指標ごとの「判定までの日数」の下限（成果が出そろうまでの日数＋比べる期間）
MIN_DAYS = {"pin-impr-14d": 21, "x-impr-7d": 14, "threads-views-7d": 14, "gsc-ctr-28d": 28}
# 設定値を持てるキーの一覧。実験の採用時に足す（S-0027 ①では空）。
KEYS: tuple = ()

EXTEND_DAYS = 7
EXTEND_MAX = 1
ID_RE = re.compile(r"^EX-(\d{4})$")
RANGE_SEP_RE = re.compile(r"[＋+]")
RANGE_TERM_RE = re.compile(r"^(pin)(>=|<=|=)(\d+)$|^(channel|slug)=(.+)$")

# measure の窓
PIN_DAYS = 14                 # ピンは作成日から14日分の合計
PIN_CREATED_WEEKS = 4         # pin-14d.json は週末日までの直近4週に作成されたピン
SNS_MATURE_DAYS = 7           # X・Threads は送信から7日たった投稿だけを見る
SNS_BEFORE_DAYS = 14          # X・Threads の「前」= 開始前14日
CTR_DAYS = 28                 # CTR の「前」「後」= 開始前28日・開始後28日
CTR_METRIC = "gsc-ctr-28d"
CTR_RULE_D = "D-0376"         # 比較の相手つきで判定する決まり
UNDECIDABLE = "判定できない"
BUFFER_MAX_SPAN = 90          # growth-metrics.py の --since/--until の上限
METRICS_TIMEOUT_SEC = 300
SITE_POSTS_RE = re.compile(r"/posts/([^/?#]+)/?")
PIN_FILE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})-pin-(\d+)-")
JST = dt.timezone(dt.timedelta(hours=9))
STANDALONE_TARGET = "x-standalone"   # この対象の実験だけ、X の記事なし投稿を集計する（ほかは除く）
METRIC_CHANNEL = {"x-impr-7d": "twitter", "threads-views-7d": "threads"}
VIEW_METRIC = {"twitter": "impressions", "threads": "views"}
REACTION_METRICS = ("reactions", "comments", "reposts", "quotes")


class ExperimentError(Exception):
    """拒否・入力不備（終了コード1）。"""


# --- 台帳 -----------------------------------------------------------------------


def load_ledger(path=None):
    path = path or LEDGER
    if not os.path.exists(path):
        return []
    rows = []
    with open(path, "r", encoding="utf-8") as handle:
        header = None
        for line in handle:
            line = line.rstrip("\r\n")
            if not line.strip():
                continue
            cells = line.split("\t")
            if header is None:
                header = cells
                if tuple(header) != COLUMNS:
                    raise ExperimentError("%s のヘッダーが想定と違います" % path)
                continue
            cells += [""] * (len(COLUMNS) - len(cells))
            rows.append(dict(zip(COLUMNS, cells)))
    return rows


def save_ledger(rows, path=None):
    path = path or LEDGER
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\t".join(COLUMNS) + "\n")
        for row in rows:
            handle.write("\t".join(_cell(row.get(c, "")) for c in COLUMNS) + "\n")
    os.replace(tmp, path)


def _cell(value):
    return str(value).replace("\t", " ").replace("\r", " ").replace("\n", " ")


def _next_id(rows):
    numbers = [int(m.group(1)) for m in (ID_RE.match(r["実験ID"]) for r in rows) if m]
    return "EX-%04d" % (max(numbers, default=0) + 1)


def _find(rows, ex_id):
    for row in rows:
        if row["実験ID"] == ex_id:
            return row
    raise ExperimentError("台帳に %s がありません" % ex_id)


def _date(text):
    return dt.date.fromisoformat(text)


# --- 範囲 -----------------------------------------------------------------------


def parse_range(text):
    """範囲の文字列を [(次元, 演算子, 値)] にする。空欄・「全体」は []（すべてに当てはまる）。"""
    text = (text or "").strip()
    if text in ("", "-", "全体"):
        return []
    terms = []
    for part in RANGE_SEP_RE.split(text):
        part = part.strip()
        m = RANGE_TERM_RE.match(part)
        if not m:
            raise ExperimentError("範囲の書き方が不正です: %s（pin>=N・pin<=N・pin=N・channel=a,b・slug=a,b を＋でつなぐ）" % part)
        if m.group(1):
            terms.append(("pin", m.group(2), int(m.group(3))))
        else:
            values = tuple(v.strip() for v in m.group(5).split(",") if v.strip())
            if not values:
                raise ExperimentError("範囲の値が空です: %s" % part)
            terms.append((m.group(4), "=", values))
    return terms


def _term_ok(term, value):
    dim, op, want = term
    if dim == "pin":
        return op == ">=" and value >= want or op == "<=" and value <= want or op == "=" and value == want
    return value in want


def range_matches(text, pin=None, channel=None, slug=None, ignore_missing=False):
    """範囲に当てはまるか。値が与えられていない次元の条件は、ignore_missing=False なら不一致とする
    （設定値の適用は確かめられないものに広げない）。ignore_missing=True は集計用（ピンに channel は無い等）。"""
    given = {"pin": pin, "channel": channel, "slug": slug}
    for term in parse_range(text):
        value = given[term[0]]
        if value is None:
            if ignore_missing:
                continue
            return False
        if not _term_ok(term, value):
            return False
    return True


def _text_has_slug(text, terms):
    """投稿本文に slug= の条件のどれかの slug が含まれるか（slug の条件が無ければ True）。"""
    for dim, _op, values in terms:
        if dim == "slug" and not any(v in (text or "") for v in values):
            return False
    return True


# --- 取得の口 --------------------------------------------------------------------


def active_setting(key, pin=None, channel=None, slug=None, default=None):
    """状態が「実行中」（開始日を過ぎたもの）か「標準」で、範囲に当てはまる種別「設定」の行の設定値を返す。
    複数当てはまるときは実験IDの新しいものを優先する。無ければ default。"""
    today = dt.date.today()
    try:
        rows = load_ledger()
    except (OSError, ExperimentError):
        return default
    for row in sorted(rows, key=lambda r: r["実験ID"], reverse=True):
        if row["種別"] != "設定" or row["設定キー"] != key:
            continue
        if row["状態"] == "実行中":
            try:
                if _date(row["開始日"]) > today:
                    continue
            except ValueError:
                continue
        elif row["状態"] != "標準":
            continue
        try:
            if range_matches(row["範囲"], pin=pin, channel=channel, slug=slug):
                return row["設定値"]
        except ExperimentError:
            continue
    return default


# --- adopt ----------------------------------------------------------------------


def parse_proposals(audit_text):
    """監査の「## 新しい実験の提案」節の ```tsv ブロックを {提案番号: 行の辞書} にする。"""
    lines = audit_text.splitlines()
    try:
        start = next(i for i, l in enumerate(lines) if l.strip() == PROPOSAL_SECTION)
    except StopIteration:
        raise ExperimentError("「%s」節がありません" % PROPOSAL_SECTION)
    proposals = {}
    in_block = False
    for line in lines[start + 1:]:
        if not in_block and line.startswith("## "):
            break
        if line.strip().startswith("```"):
            if in_block:
                break
            in_block = line.strip() == "```tsv"
            continue
        if not in_block or not line.strip():
            continue
        cells = [c.strip() for c in line.split("\t")]
        if cells[0] == PROPOSAL_COLUMNS[0]:
            continue
        cells += [""] * (len(PROPOSAL_COLUMNS) - len(cells))
        row = dict(zip(PROPOSAL_COLUMNS, cells))
        for key in ("設定キー", "設定値"):   # ルールの空欄は「-」で書かれる（タブの連続が崩れないように）
            if row[key] == "-":
                row[key] = ""
        proposals[row["提案番号"]] = row
    if not proposals:
        raise ExperimentError("「%s」節に ```tsv ブロックの行がありません" % PROPOSAL_SECTION)
    return proposals


def _validate_proposal(p):
    pid = p["提案番号"]
    if p["種別"] not in KINDS:
        raise ExperimentError("%s: 種別は %s のいずれか（%s）" % (pid, "／".join(KINDS), p["種別"]))
    if p["対象"] not in TARGETS:
        raise ExperimentError("%s: 対象は %s のいずれか（%s）" % (pid, "／".join(TARGETS), p["対象"]))
    if p["主指標"] not in MIN_DAYS:
        raise ExperimentError("%s: 主指標は %s のいずれか（%s）" % (pid, "／".join(MIN_DAYS), p["主指標"]))
    try:
        days = int(p["判定までの日数"])
    except ValueError:
        raise ExperimentError("%s: 判定までの日数が整数ではありません（%s）" % (pid, p["判定までの日数"]))
    if days < MIN_DAYS[p["主指標"]]:
        raise ExperimentError("%s: %s の判定までの日数は %d 日以上（%d）" % (pid, p["主指標"], MIN_DAYS[p["主指標"]], days))
    if p["種別"] == "設定" and p["設定キー"] not in KEYS:
        raise ExperimentError("%s: 設定キー「%s」は KEYS に未登録です（実験の採用時に experiments.py の KEYS へ足す）"
                              % (pid, p["設定キー"]))
    parse_range(p["範囲"])
    if p["対象"] == SEARCH_CTR:   # 記事単位・週2本まで（D-0332）。1提案は slug= で 1〜2本を名指しする
        slugs = range_slugs(p["範囲"])
        if not slugs:
            raise ExperimentError("%s: search-ctr は範囲に slug= で記事を名指しする（1提案 %d 本まで）"
                                  % (pid, SEARCH_CTR_PROPOSAL_MAX))
        if len(slugs) > SEARCH_CTR_PROPOSAL_MAX:
            raise ExperimentError("%s: search-ctr の1提案の記事は %d 本まで（%d 本: %s）"
                                  % (pid, SEARCH_CTR_PROPOSAL_MAX, len(slugs), "・".join(slugs)))
    return days


def range_slugs(text):
    """範囲の slug= の値（出てきた順・重複なし）。slug の条件が無ければ []。"""
    slugs = []
    for dim, _op, values in parse_range(text):
        if dim == "slug":
            slugs += [v for v in values if v not in slugs]
    return slugs


def _busy_keys(target, range_text):
    """busy_targets のキー。search-ctr は記事単位（「search-ctr:<slug>」・D-0332）。slug の無い search-ctr は
    「search-ctr」（全記事）。ほかの対象は対象名そのもの。"""
    if target != SEARCH_CTR:
        return [target]
    slugs = range_slugs(range_text)
    return ["%s:%s" % (SEARCH_CTR, s) for s in slugs] or [SEARCH_CTR]


def busy_targets(rows):
    """状態が実装待ち・実行中の行がある対象 {キー: [実験ID]}（同じ対象の新しい実験は採用しない・S-0027 ②）。
    search-ctr だけは記事単位で数え、キーを「search-ctr:<slug>」にする（D-0332）。
    ルールの継続判定済み（標準化待ち）の行は実験が終わっているため数えない。"""
    busy = {}
    for row in rows:
        if row["状態"] == "実装待ち" or (row["状態"] == "実行中" and not row["判定"].startswith("継続")):
            for key in _busy_keys(row["対象"], row["範囲"]):
                busy.setdefault(key, []).append(row["実験ID"])
    return busy


def _adopted_on(row):
    """台帳の行の採用日（根拠の先頭「採用: …（YYYY-MM-DD採用）」）。取れなければ None。"""
    m = ADOPTED_ON_RE.match(row.get("根拠") or "")
    if not m:
        return None
    try:
        return _date(m.group(1))
    except ValueError:
        return None


def _week_monday(day):
    return day - dt.timedelta(days=day.weekday())


def _check_search_ctr(p, rows, new_rows, today):
    """search-ctr の提案の機械チェック（D-0332）: 凍結中の slug／同じ記事の実験／同じ週（月〜日）の合計 slug 数。
    1提案の slug 数（1〜2本）は _validate_proposal が先に確かめる。"""
    pid = p["提案番号"]
    slugs = range_slugs(p["範囲"])
    frozen = [s for s in slugs if s in FROZEN_SLUGS and today <= FROZEN_SLUGS[s]]
    if frozen:
        raise ExperimentError("%s: EX-IL1 の凍結中の記事です（%s まで search-ctr の対象にしない・D-0324）: %s"
                              % (pid, max(FROZEN_SLUGS[s] for s in frozen).isoformat(), "・".join(frozen)))
    busy = busy_targets(rows + new_rows)
    for slug in slugs:
        # 台帳に slug の無い search-ctr の行（全記事）があれば、どの記事とも重なる
        hits = busy.get("%s:%s" % (SEARCH_CTR, slug), []) + busy.get(SEARCH_CTR, [])
        if hits:
            raise ExperimentError("%s: 同じ記事の search-ctr の実験が実行中・実装待ちです（%s）: %s"
                                  % (pid, "・".join(dict.fromkeys(hits)), slug))
    monday = _week_monday(today)
    week = []
    for row in rows + new_rows:
        if row["対象"] != SEARCH_CTR or row["状態"] == "不採用":
            continue
        adopted = _adopted_on(row)
        if adopted is None:
            raise ExperimentError("%s: %s の採用日が根拠から読めないため、週の合計を確かめられません"
                                  % (pid, row["実験ID"]))
        if _week_monday(adopted) == monday:
            week += range_slugs(row["範囲"])
    if len(week) + len(slugs) > SEARCH_CTR_WEEK_MAX:
        raise ExperimentError("%s: 同じ週（%s〜%s）に採用する search-ctr の記事の合計が %d 本を超えます"
                              "（採用済み %d 本: %s ／ 今回 %d 本: %s）"
                              % (pid, monday.isoformat(), (monday + dt.timedelta(days=6)).isoformat(),
                                 SEARCH_CTR_WEEK_MAX, len(week), "・".join(week) or "なし", len(slugs), "・".join(slugs)))


def cmd_adopt(audit_path, numbers, dry_run=False, d_number="", today=None):
    """today は採用日であり、週の合計・EX-IL1 の凍結の基準日でもある（テストで差し替える）。"""
    today = today or dt.datetime.now(JST).date()
    with open(audit_path, "r", encoding="utf-8") as handle:
        proposals = parse_proposals(handle.read())
    rows = load_ledger()
    source = os.path.relpath(os.path.abspath(audit_path), PROJECT_ROOT).replace("\\", "/")
    new_rows = []
    for number in numbers:
        p = proposals.get(number)
        if p is None:
            raise ExperimentError("提案番号 %s がブロックにありません（あるもの: %s）" % (number, "・".join(proposals)))
        tag = "採用: %s %s" % (source, number)
        if any(r["根拠"].startswith(tag + "（") or r["根拠"] == tag for r in rows):
            raise ExperimentError("%s は採用済みです" % tag)
        if p["対象"] == SEARCH_CTR:   # 記事単位（同じ adopt で先に処理した new_rows も含める・D-0332）
            days = _validate_proposal(p)
            _check_search_ctr(p, rows, new_rows, today)
        else:
            busy = busy_targets(rows + new_rows)
            if p["対象"] in busy:
                raise ExperimentError("%s: 対象 %s には実行中・実装待ちの実験があります（%s）"
                                      % (number, p["対象"], "・".join(busy[p["対象"]])))
            days = _validate_proposal(p)
        start = today + dt.timedelta(days=1)
        row = {c: "" for c in COLUMNS}
        row.update({
            "実験ID": _next_id(rows + new_rows),
            "状態": "実行中" if p["種別"] == "設定" else "実装待ち",
            "種別": p["種別"], "対象": p["対象"], "内容": p["内容"],
            "設定キー": p["設定キー"], "設定値": p["設定値"], "範囲": p["範囲"], "主指標": p["主指標"],
            "開始日": start.isoformat(), "判定日": (start + dt.timedelta(days=days)).isoformat(),
            "延長": "0", "判定": "", "根拠": "%s（%s採用）" % (tag, today.isoformat()), "D番号": d_number,
        })
        new_rows.append(row)
    for row in new_rows:
        print("%s%s\t%s" % ("（dry-run・書き込まない）" if dry_run else "", row["実験ID"],
                            "\t".join(row[c] for c in COLUMNS[1:])))
    if not dry_run:
        save_ledger(rows + new_rows)
    return 0


# --- start / judge ----------------------------------------------------------------


def cmd_start(ex_id, today=None):
    today = today or dt.date.today()
    rows = load_ledger()
    row = _find(rows, ex_id)
    if row["状態"] != "実装待ち":
        raise ExperimentError("%s は実装待ちではありません（%s）" % (ex_id, row["状態"]))
    days = (_date(row["判定日"]) - _date(row["開始日"])).days
    start = today + dt.timedelta(days=1)
    row.update({"状態": "実行中", "開始日": start.isoformat(),
                "判定日": (start + dt.timedelta(days=days)).isoformat()})
    save_ledger(rows)
    print("%s を実行中にしました（開始日 %s・判定日 %s）" % (ex_id, row["開始日"], row["判定日"]))
    return 0


def cmd_judge(ex_id, verdict, reason, d_number="", today=None):
    today = today or dt.date.today()
    if not reason.strip():
        raise ExperimentError("--reason が空です")
    rows = load_ledger()
    row = _find(rows, ex_id)
    note = "%s: %s（%s）" % (verdict, reason.strip(), today.isoformat())
    if verdict == "戻し" and row["状態"] == "実装待ち":
        row["状態"] = "不採用"
    elif row["状態"] != "実行中" or row["判定"].startswith("継続"):
        raise ExperimentError("%s は判定できる状態ではありません（%s %s）" % (ex_id, row["状態"], row["判定"]))
    elif verdict == "延長":
        extended = int(row["延長"] or 0)
        if extended >= EXTEND_MAX:
            raise ExperimentError("%s は延長済みです（上限 %d 回）" % (ex_id, EXTEND_MAX))
        row["延長"] = str(extended + 1)
        row["判定日"] = (_date(row["判定日"]) + dt.timedelta(days=EXTEND_DAYS)).isoformat()
    elif verdict == "戻し":
        row["状態"] = "戻し"
        row["判定"] = "戻し %s" % today.isoformat()
    elif verdict == "継続":
        if row["種別"] == "設定":
            row["状態"] = "標準"
        row["判定"] = "継続 %s" % today.isoformat()
    else:
        raise ExperimentError("判定は 継続・戻し・延長 のいずれか（%s）" % verdict)
    row["根拠"] = ("%s；%s" % (row["根拠"], note)) if row["根拠"] else note
    if d_number:
        row["D番号"] = ("%s・%s" % (row["D番号"], d_number)) if row["D番号"] else d_number
    save_ledger(rows)
    print("%s\t%s\t判定日 %s\t延長 %s\t%s" % (ex_id, row["状態"], row["判定日"], row["延長"], row["判定"] or "-"))
    return 0


def cmd_standardize(ex_id, d_number, today=None):
    """継続判定済み（状態「実行中」・判定「継続 …」）の行を状態「標準」にする。種別は問わない。
    標準化（ルールの格上げ）の実装は窓口の指示で済んでいる前提で、台帳だけを閉じる。"""
    today = today or dt.date.today()
    if not re.match(r"^D-\d{4}$", d_number or ""):
        raise ExperimentError("--d に標準化の D番号（D-NNNN）が要ります: %s" % (d_number or "（空）"))
    rows = load_ledger()
    row = _find(rows, ex_id)
    if row["状態"] != "実行中" or not row["判定"].startswith("継続"):
        raise ExperimentError("%s は標準化できる状態ではありません（状態 %s・判定 %s）。実行中で継続判定済みの行だけです"
                              % (ex_id, row["状態"], row["判定"] or "なし"))
    row["状態"] = "標準"
    note = "標準化: %s（%s）" % (d_number, today.isoformat())
    row["根拠"] = ("%s；%s" % (row["根拠"], note)) if row["根拠"] else note
    row["D番号"] = ("%s・%s" % (row["D番号"], d_number)) if row["D番号"] else d_number
    save_ledger(rows)
    print("%s\t%s\t判定日 %s\t延長 %s\t%s" % (ex_id, row["状態"], row["判定日"], row["延長"], row["判定"]))
    return 0


def cmd_correct(ex_id, verdict, reason, d_number="", today=None):
    """記録した判定（継続／戻し）を訂正する。元の判定と訂正の日付は根拠の欄に残す。「標準」の行は訂正できない。"""
    today = today or dt.date.today()
    if not reason.strip():
        raise ExperimentError("--reason が空です")
    if verdict not in ("継続", "戻し"):
        raise ExperimentError("訂正後の判定は 継続・戻し のいずれか（%s）" % verdict)
    rows = load_ledger()
    row = _find(rows, ex_id)
    old = row["判定"]
    if row["状態"] == "標準":
        raise ExperimentError("%s は標準になっているため訂正できません" % ex_id)
    if not old:
        raise ExperimentError("%s は判定が記録されていないため訂正できません（状態 %s）" % (ex_id, row["状態"]))
    if old.startswith(verdict):
        raise ExperimentError("%s の今の判定は %s です（同じ判定への訂正はできません）" % (ex_id, old))
    if verdict == "戻し":
        row["状態"] = "戻し"
    else:
        row["状態"] = "標準" if row["種別"] == "設定" else "実行中"
    row["判定"] = "%s %s" % (verdict, today.isoformat())
    note = "訂正: 元の判定 %s → %s（訂正日 %s）: %s" % (old, verdict, today.isoformat(), reason.strip())
    row["根拠"] = ("%s；%s" % (row["根拠"], note)) if row["根拠"] else note
    if d_number:
        row["D番号"] = ("%s・%s" % (row["D番号"], d_number)) if row["D番号"] else d_number
    save_ledger(rows)
    print("%s\t%s\t判定日 %s\t延長 %s\t%s" % (ex_id, row["状態"], row["判定日"], row["延長"], row["判定"]))
    return 0


def _due_reason(entry, week_end):
    def fmt(value):
        return "-" if value is None else str(value)
    if "comparison" in entry:
        return "judge-due（週末日 %s）: %s" % (week_end.isoformat(), _ctr_text(entry))
    whole_b, whole_a = entry.get("before") or {}, entry.get("after") or {}
    narrowed = entry.get("narrowed")
    # EX-0004・EX-0005: 判定案は絞り込んだ値で決まっているため、それを本体に書き、全体の値は参考として残す
    before, after = ((narrowed.get("before") or {}, narrowed.get("after") or {}) if narrowed else (whole_b, whole_a))
    text = "judge-due（週末日 %s）: 中央値 前%s 後%s 件数%s/%s" % (
        week_end.isoformat(), fmt(before.get("median")), fmt(after.get("median")),
        before.get("count", 0), after.get("count", 0))
    if entry["proposal"] == "延長" or not before.get("count") or not after.get("count"):
        text += "（%s）" % entry.get("reason", "")
    if narrowed:
        text += "；参考: 全体 中央値 前%s 後%s" % (fmt(whole_b.get("median")), fmt(whole_a.get("median")))
    return text


def cmd_judge_due(week_end, status_path=None, today=None, pin_tsv=None, dry_run=False):
    """判定日（week_end 以前）に達した実行中の行へ、measure の判定案をそのまま judge と同じ処理で記録する。
    status_path（measure が書いた experiments-status.json）を渡すとその判定案を使い、無ければその場で集計する。
    ルール型の戻しは RULE_REVERT_NEEDED を出す（コードを戻すのは窓口の指示で行う）。
    week_end は判定した日（D-0346）。dry_run は対象の一覧だけを出し、集計も台帳の書き込みもしない。"""
    rows = load_ledger()
    marker = "judge-due（週末日 %s）" % week_end.isoformat()
    due = [r for r in rows if r["状態"] == "実行中" and not r["判定"].startswith("継続")
           and _date(r["判定日"]) <= week_end]
    for row in [r for r in due if marker in r["根拠"]]:
        # 同じ週末日で記録済み（gateway の再実行・延長後の判定日がまだ週末日以前）は記録し直さない
        print("JUDGE_DUE_SKIP %s（%s で記録済み）" % (row["実験ID"], marker))
        due.remove(row)
    if not due:
        print("JUDGE_DUE_NONE week_end=%s（判定日に達した実行中の実験なし）" % week_end)
        return 0
    if dry_run:
        for row in due:
            print("JUDGE_DUE_TARGET %s\t判定日 %s\t%s\t%s" % (row["実験ID"], row["判定日"], row["対象"], row["主指標"]))
        print("JUDGE_DUE_DRY_RUN week_end=%s targets=%d（集計・台帳の書き込みはしていない）" % (week_end, len(due)))
        return 0
    if status_path:
        with open(status_path, "r", encoding="utf-8") as handle:
            status = json.load(handle)
        if status.get("week_end") != week_end.isoformat():
            raise ExperimentError("%s の week_end（%s）が --week-end（%s）と違います"
                                  % (status_path, status.get("week_end"), week_end))
        entries = {e["id"]: e for e in status.get("experiments") or []}
    else:
        entries = {e["id"]: e for e in collect(rows, week_end, pin_tsv)[0]}
    judged = reverts = errors = 0
    for row in due:
        entry = entries.get(row["実験ID"])
        if entry is not None and entry.get("proposal") == UNDECIDABLE:
            print("JUDGE_DUE_SKIP %s（%s: %s）\t%s" % (
                row["実験ID"], UNDECIDABLE, entry.get("reason", ""), _due_reason(entry, week_end)))
            continue
        if entry is None or entry.get("proposal") not in ("継続", "戻し", "延長"):
            print("JUDGE_DUE_SKIP %s（判定案なし: %s）" % (
                row["実験ID"], "集計に無い" if entry is None else entry.get("proposal")))
            continue
        reason = _due_reason(entry, week_end)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                cmd_judge(row["実験ID"], entry["proposal"], reason, today=today)
        except ExperimentError as exc:
            errors += 1
            print("JUDGE_DUE_ERROR %s %s" % (row["実験ID"], exc))
            continue
        judged += 1
        print("JUDGED %s %s\t%s" % (row["実験ID"], entry["proposal"], reason))
        if entry["proposal"] == "戻し" and row["種別"] == "ルール":
            reverts += 1
            print("RULE_REVERT_NEEDED %s" % row["実験ID"])
    print("JUDGE_DUE_DONE week_end=%s judged=%d rule_revert_needed=%d errors=%d" % (week_end, judged, reverts, errors))
    return 1 if errors else 0


# --- list -------------------------------------------------------------------------


def cmd_list(today=None):
    today = today or dt.date.today()
    rows = load_ledger()
    shown = 0
    for row in rows:
        if row["状態"] == "実装待ち":
            mark = "実装待ち"
        elif row["状態"] == "実行中" and row["判定"].startswith("継続"):
            mark = "継続判定済み・標準化待ち"
        elif row["状態"] == "実行中":
            mark = "判定日到来" if _date(row["判定日"]) <= today else "実行中"
        else:
            continue
        shown += 1
        print("%s\t%s\t%s\t%s\t%s\t範囲=%s\t主指標=%s\t開始 %s\t判定日 %s\t延長 %s" % (
            row["実験ID"], mark, row["種別"], row["対象"], row["内容"], row["範囲"] or "全体",
            row["主指標"], row["開始日"], row["判定日"], row["延長"]))
    if not shown:
        print("EXPERIMENTS_NONE（実行中・実装待ちの実験なし・台帳 %d 行）" % len(rows))
    return 0


# --- measure：データの読み込み ----------------------------------------------------------


def _pin_created_from_files():
    """output/pins のファイル名（YYYY-MM-DD-pin-<番号>-…）から {ピン番号: 作成日}（created_at が空のときの予備）。"""
    created = {}
    try:
        names = os.listdir(PINS_DIR)
    except OSError:
        return created
    for name in names:
        m = PIN_FILE_RE.match(name)
        if m:
            try:
                created[int(m.group(2))] = _date(m.group(1))
            except ValueError:
                continue
    return created


def load_pins(path=None):
    """data/pin-daily-metrics.tsv をピンごとにまとめる。
    戻り値: {ピン番号: {"pin_id", "slug", "created", "created_source", "days": {日付: (状態, imp)},
                         "deleted", "duplicate"}}"""
    path = path or PIN_DAILY_METRICS_TSV
    pins = {}
    if not os.path.exists(path):
        return pins
    fallback = None
    with open(path, "r", encoding="utf-8") as handle:
        header = None
        for line in handle:
            line = line.rstrip("\r\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            cells = line.split("\t")
            if header is None:
                header = cells
                continue
            r = dict(zip(header, cells))
            try:
                number = int(r.get("pin_number") or "")
                day = _date(r.get("date") or "")
            except ValueError:
                continue
            pin = pins.setdefault(number, {"pin_id": r.get("pin_id") or "", "slug": r.get("article_slug") or "",
                                           "created": None, "created_source": "", "days": {},
                                           "deleted": False, "duplicate": False})
            if pin["created"] is None and r.get("created_at"):
                try:
                    pin["created"] = _date(r["created_at"][:10])
                    pin["created_source"] = "created_at"
                except ValueError:
                    pass
            status = r.get("data_status") or ""
            if status == "DELETED":
                pin["deleted"] = True
            if (r.get("duplicate_detected") or "").lower() == "true":
                pin["duplicate"] = True
            try:
                imp = int(r.get("impressions") or 0)
            except ValueError:
                imp = 0
            pin["days"][day] = (status, imp)
    for number, pin in pins.items():
        if pin["created"] is None:
            if fallback is None:
                fallback = _pin_created_from_files()
            if number in fallback:
                pin["created"] = fallback[number]
                pin["created_source"] = "output/pins のファイル名"
    return pins


def pin_14d(pin, as_of):
    """作成日から14日分が as_of までにすべて READY なら14日合計のインプレッション、そうでなければ None。
    削除済み（DELETED）・重複（duplicate_detected）のピンは None。"""
    if pin["created"] is None or pin["deleted"] or pin["duplicate"]:
        return None
    days = [pin["created"] + dt.timedelta(days=i) for i in range(PIN_DAYS)]
    if days[-1] > as_of:
        return None
    total = 0
    for day in days:
        status, imp = pin["days"].get(day, ("", 0))
        if status != "READY":
            return None
        total += imp
    return total


def _pin_pending_reason(pin, as_of):
    if pin["created"] is None:
        return "作成日不明"
    if pin["deleted"]:
        return "DELETED"
    if pin["duplicate"]:
        return "duplicate_detected"
    if pin["created"] + dt.timedelta(days=PIN_DAYS - 1) > as_of:
        return "14日経過前"
    return "14日分に READY でない日がある（PROCESSING・欠損）"


def _run_metrics(args):
    """growth-metrics.py を1回実行し (契約JSON, 問題の文字列 or None) を返す。"""
    try:
        proc = subprocess.run([sys.executable, GROWTH_METRICS_SCRIPT] + [str(a) for a in args],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=METRICS_TIMEOUT_SEC, cwd=PROJECT_ROOT)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, type(exc).__name__
    try:
        payload = json.loads(proc.stdout)
    except ValueError:
        return None, "invalid JSON (rc=%s)" % proc.returncode
    if payload.get("status") != "ok":
        info = payload.get("error") or {}
        return payload, "%s: %s" % (info.get("code"), info.get("message"))
    return payload, None


def fetch_sent_posts(since, until):
    """buffer.sent_posts（送信日時が since〜until・日本時間）を1回取得する。戻り値: (投稿のリスト, 問題 or None)"""
    payload, problem = _run_metrics(["buffer", "--operation", "buffer.sent_posts",
                                     "--since", since.isoformat(), "--until", until.isoformat(), "--limit", "100"])
    if problem:
        return [], problem
    warnings = payload.get("warnings") or []
    return (payload.get("data") or {}).get("series") or [], ("; ".join(warnings) if warnings else None)


def fetch_gsc_by_page(since, until):
    """gsc.search_analytics_by_page（since〜until・全行を1回で。#付きURLの行は記事の行へ畳む）。
    戻り値: ({slug: {"clicks", "impressions"}}, 問題 or None)。同じ slug の行が複数あれば足す。"""
    payload, problem = _run_metrics(["gsc", "--operation", "gsc.search_analytics_by_page",
                                     "--since", since.isoformat(), "--until", until.isoformat(), "--all-rows",
                                     "--fold-fragments"])
    if problem:
        return {}, problem
    pages = {}
    for rec in (payload.get("data") or {}).get("series") or []:
        m = SITE_POSTS_RE.search(rec.get("page") or "")
        if m:
            page = pages.setdefault(m.group(1), {"clicks": 0, "impressions": 0})
            page["clicks"] += int(rec.get("clicks") or 0)
            page["impressions"] += int(rec.get("impressions") or 0)
    return pages, None


def load_standalone_ids(path=None):
    """X の記事なし投稿の台帳（post-x-standalone.py が書く）から、予約済みの postId の集合を返す。"""
    path = path or X_STANDALONE_LEDGER
    ids = set()
    if not os.path.exists(path):
        return ids
    with open(path, "r", encoding="utf-8") as handle:
        header = None
        for line in handle:
            cells = line.rstrip("\r\n").split("\t")
            if header is None:
                header = cells
                continue
            row = dict(zip(header, cells))
            if row.get("状態") == "予約済み" and row.get("postId") not in (None, "", "-"):
                ids.add(row["postId"])
    return ids


def mark_standalone(posts, ids):
    """Buffer の投稿（entity_id）が記事なし投稿の postId と一致すれば standalone: True を付ける。"""
    for post in posts:
        post["standalone"] = bool(post.get("entity_id")) and post.get("entity_id") in ids
    return posts


def load_video_ids(path=None):
    """動画の投稿の台帳（post-video-to-buffer.py が書く）から postId の集合を返す（削除日の有無は問わない）。"""
    path = path or VIDEO_BUFFER_LEDGER
    ids = set()
    if not os.path.exists(path):
        return ids
    with open(path, "r", encoding="utf-8") as handle:
        header = None
        for line in handle:
            cells = line.rstrip("\r\n").split("\t")
            if header is None:
                header = cells
                continue
            row = dict(zip(header, cells))
            if row.get("postId") not in (None, "", "-"):
                ids.add(row["postId"])
    return ids


def mark_video(posts, ids):
    """Buffer の投稿（entity_id）が動画の投稿の postId と一致すれば video: True を付ける。"""
    for post in posts:
        post["video"] = bool(post.get("entity_id")) and post.get("entity_id") in ids
    return posts


def _sent_date(post):
    try:
        sent = dt.datetime.fromisoformat((post.get("sent_at") or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    if sent.tzinfo is None:
        sent = sent.replace(tzinfo=dt.timezone.utc)
    return sent.astimezone(JST).date()


def _post_metrics(post):
    values = {}
    for m in post.get("metrics") or []:
        try:
            values[m.get("type")] = float(m.get("value") or 0)
        except (TypeError, ValueError):
            continue
    service = post.get("service") or ""
    views = values.get(VIEW_METRIC.get(service, ""), 0.0)
    reactions = sum(values.get(k, 0.0) for k in REACTION_METRICS)
    return {"views": _num(views), "reactions": _num(reactions), "clicks": _num(values.get("clicks", 0.0)),
            "raw": {k: _num(v) for k, v in values.items()}}


def _num(value):
    return int(value) if float(value).is_integer() else round(value, 4)


def _median(values):
    return _num(statistics.median(values)) if values else None


# --- measure：実験ごとの比較と判定案 -------------------------------------------------------


def _proposal(row, week_end, before, after):
    """判定案（継続／戻し／延長／途中）と理由。"""
    if week_end < _date(row["判定日"]):
        return "途中", "判定日（%s）前" % row["判定日"]
    extended = int(row["延長"] or 0)
    if not after or not before:
        what = "対象が0件" if not after else "比べる前の対象が0件"
        if extended < EXTEND_MAX:
            return "延長", "%s・延長%d回" % (what, extended)
        return "戻し", "%s・延長済み" % what
    b, a = statistics.median(before), statistics.median(after)
    if a > b:
        return "継続", "後の中央値 %s ＞ 前の中央値 %s" % (_num(a), _num(b))
    return "戻し", "後の中央値 %s ≦ 前の中央値 %s" % (_num(a), _num(b))


def _measure_pin(row, pins, week_end):
    start = _date(row["開始日"])
    after, after_ids, candidates = [], [], set()
    for number, pin in sorted(pins.items()):
        if pin["created"] is None or pin["created"] < start:
            continue
        if not range_matches(row["範囲"], pin=number, slug=pin["slug"], ignore_missing=True):
            continue
        candidates.add(number)
        value = pin_14d(pin, week_end)
        if value is not None:
            after.append(value)
            after_ids.append(number)
    before_pool = sorted(((pin["created"], number, pin_14d(pin, week_end)) for number, pin in pins.items()
                          if number not in candidates and pin["created"] is not None and pin["created"] < start),
                         reverse=True)
    before_pool = [(c, n, v) for c, n, v in before_pool if v is not None][:len(after)]
    before = [v for _c, _n, v in before_pool]
    return {"unit": "ピン（作成から14日合計のインプレッション）",
            "before": {"median": _median(before), "count": len(before), "pins": sorted(n for _c, n, _v in before_pool)},
            "after": {"median": _median(after), "count": len(after), "pins": after_ids,
                      "pending": len(candidates) - len(after)}}, before, after


def _measure_posts(row, posts, week_end):
    channel = METRIC_CHANNEL[row["主指標"]]
    terms = parse_range(row["範囲"])
    start = _date(row["開始日"])
    mature_end = week_end - dt.timedelta(days=SNS_MATURE_DAYS)
    before_lo = start - dt.timedelta(days=SNS_BEFORE_DAYS)
    before, after = [], []
    standalone_only = row["対象"] == STANDALONE_TARGET
    for post in posts:
        if post.get("service") != channel or post.get("video"):
            continue   # 動画の投稿は前・後とも除く（どの実験でも）
        if bool(post.get("standalone")) != standalone_only:
            continue   # 対象 x-standalone は記事なし投稿だけ、それ以外は記事なし投稿を前・後とも除く（D-0294）
        day = _sent_date(post)
        if day is None:
            continue
        views = _post_metrics(post)["views"]
        if before_lo <= day < start:
            before.append(views)
        elif start <= day <= mature_end:
            if not range_matches(row["範囲"], channel=channel, ignore_missing=True):
                continue
            if _text_has_slug(post.get("text"), terms):
                after.append(views)
    return {"unit": "%s の%s1件の%s（取得時点の値）" % (channel, "記事なし投稿" if standalone_only else "投稿",
                                                      VIEW_METRIC[channel]),
            "before": {"median": _median(before), "count": len(before),
                       "window": [before_lo.isoformat(), (start - dt.timedelta(days=1)).isoformat()]},
            "after": {"median": _median(after), "count": len(after),
                      "window": [start.isoformat(), mature_end.isoformat()]}}, before, after


# --- measure：CTR（比較の相手つき・D-0376） -------------------------------------------------


def load_published_dates(posts_dir=None):
    """公開中（status: published）の記事の {slug: 公開日}。slug はファイル名。"""
    posts_dir = posts_dir or POSTS_DIR
    dates = {}
    for name in sorted(os.listdir(posts_dir)):
        if not name.endswith(".md"):
            continue
        with open(os.path.join(posts_dir, name), "r", encoding="utf-8") as handle:
            front = handle.read().split("\n---", 1)[0]
        day = re.search(r"^date:[ \t]*['\"]?(\d{4}-\d{2}-\d{2})", front, re.M)
        if day and re.search(r"^status:[ \t]*['\"]?published['\"]?[ \t]*$", front, re.M):
            dates[name[:-3]] = _date(day.group(1))
    return dates


def changed_title_desc_slugs(since, until):
    """since〜until に title か description が変わった記事の slug。判定の正本は rotate-today-tasks.py の
    title_desc_changes（あちらも experiments.py を読むので、読み込みは呼ぶときだけ）。失敗は例外にする。"""
    spec = importlib.util.spec_from_file_location("rotate_today_tasks_for_experiments", ROTATE_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return {slug for _day, slug in module.title_desc_changes(since.isoformat(), until.isoformat())}


def _ctr_target_slugs(rows, since, until):
    """since〜until に期間が重なる search-ctr の実験（不採用を除く）の対象。戻り値: (slug の集合, 全記事が対象か)。"""
    slugs, all_articles = set(), False
    for row in rows:
        if row.get("状態") == "不採用" or not (row.get("対象") == SEARCH_CTR or row.get("主指標") == CTR_METRIC):
            continue
        if _date(row["開始日"]) > until or _date(row["判定日"]) < since:
            continue
        named = range_slugs(row.get("範囲"))
        slugs.update(named)
        all_articles = all_articles or not named
    return slugs, all_articles


def _ctr_total(pages, slugs):
    clicks = sum(pages[s]["clicks"] for s in slugs)
    impressions = sum(pages[s]["impressions"] for s in slugs)
    return {"clicks": clicks, "impressions": impressions,
            "ctr": round(clicks / impressions, 6) if impressions else None, "count": len(slugs)}


def _ctr_change(before, after):
    """後のクリック率÷前のクリック率（分数のまま）。前のクリックが0件・表示が無いときは None。"""
    if not before["clicks"] or not before["impressions"] or not after["impressions"]:
        return None
    return Fraction(after["clicks"] * before["impressions"], after["impressions"] * before["clicks"])


def _measure_ctr(row, rows, week_end, cache, warnings):
    """戻り値: (実験の状態に足す辞書, 判定案, 理由)。判定案は 継続／戻し／途中／判定できない。"""
    start = _date(row["開始日"])
    windows = ((start - dt.timedelta(days=CTR_DAYS), start - dt.timedelta(days=1)),
               (start, min(start + dt.timedelta(days=CTR_DAYS - 1), week_end)))
    since, until = windows[0][0], windows[1][1]
    problems, fetched = [], []
    for lo, hi in windows:
        if (lo, hi) not in cache:
            cache[(lo, hi)] = fetch_gsc_by_page(lo, hi)
        pages, problem = cache[(lo, hi)]
        if problem:
            problems.append("GSC %s〜%s を取得できなかった: %s" % (lo, hi, problem))
        fetched.append({s: p for s, p in pages.items() if p["impressions"] > 0})
    before_pages, after_pages = fetched

    named = range_slugs(row["範囲"])
    targets = [s for s in named if s in before_pages and s in after_pages]
    before = _ctr_total(before_pages, targets or [s for s in named if s in before_pages])
    after = _ctr_total(after_pages, targets or [s for s in named if s in after_pages])

    others = []
    try:
        if "articles" not in cache:
            cache["articles"] = load_published_dates()
        changed = cache.setdefault("changed", {})
        if (since, until) not in changed:
            changed[(since, until)] = changed_title_desc_slugs(since, until)
        experimented, all_articles = _ctr_target_slugs(rows, since, until)
        excluded = changed[(since, until)] | experimented | set(named)
        if not all_articles:
            others = sorted(s for s, day in cache["articles"].items()
                            if day < since and s not in excluded and s in before_pages and s in after_pages)
    except Exception as exc:  # noqa: BLE001 - 条件を確かめられないまま比べない
        problems.append("比較の相手の条件を確かめられなかった: %s" % exc)
    other_before, other_after = _ctr_total(before_pages, others), _ctr_total(after_pages, others)
    for problem in problems:
        warnings.append("%s: %s" % (row["実験ID"], problem))

    change, other_change = _ctr_change(before, after), _ctr_change(other_before, other_after)
    why = ""
    if problems:
        why = " / ".join(problems)
    elif not named:
        why = "範囲に slug= が無く、対象の記事を特定できない"
    elif not before["clicks"]:
        why = "対象の変更前のクリックが0件"
    elif not targets:
        why = "対象の記事に、前と後の両方の検索の表示が無い"
    elif not others:
        why = "比較の相手が取れない（条件に当てはまる記事が0本）"
    elif not other_before["clicks"]:
        why = "比較の相手が取れない（相手の変更前のクリックが0件）"
    elif not other_change:
        why = "比較の相手の後のクリックが0件で、比が出せない"
    ratio = None if why else change / other_change

    def num(value):
        return None if value is None else round(float(value), 4)

    window = [[w[0].isoformat(), w[1].isoformat()] for w in windows]
    detail = {"unit": "対象と比較の相手のクリック率（クリックの合計÷表示の合計・GSC の全ページ・D-0376）",
              "before": dict(before, window=window[0]), "after": dict(after, window=window[1], pages=targets),
              "comparison": {"before": other_before, "after": other_after, "pages": others,
                             "target_change": num(change), "others_change": num(other_change), "ratio": num(ratio)}}
    if week_end < _date(row["判定日"]):
        return detail, "途中", "判定日（%s）前" % row["判定日"]
    if why:
        return detail, UNDECIDABLE, why
    if ratio >= 1:
        return detail, "継続", "比 %.3f ≧ 1.0" % ratio
    return detail, "戻し", "比 %.3f ＜ 1.0" % ratio


def _ctr_text(entry):
    """判定の行に出す、対象と比較の相手の値・2つの比・向き（1行）。"""
    comparison = entry["comparison"]

    def side(values):
        ctr = "-" if values["ctr"] is None else "%.2f%%" % (values["ctr"] * 100)
        return "クリック%d・表示%d・CTR %s" % (values["clicks"], values["impressions"], ctr)

    def num(value):
        return "-" if value is None else "%.3f" % value

    return ("比較の相手つきで判定（%s） 対象 前[%s] 後[%s] ／ 相手%d本 前[%s] 後[%s] ／ "
            "後÷前 対象%s・相手%s・比%s → %s" % (
                CTR_RULE_D, side(entry["before"]), side(entry["after"]), comparison["before"]["count"],
                side(comparison["before"]), side(comparison["after"]), num(comparison["target_change"]),
                num(comparison["others_change"]), num(comparison["ratio"]), entry["proposal"]))


# --- measure：絞り込んだ値（EX-0004・EX-0005・D-0317） -----------------------------------------
# 範囲では「比較グリッドの3件のピン」「新型のX投稿」を絞れないため、全体の値と並べて "narrowed" に出す。
# 判定案（proposal）は絞り込んだ前後で決める（条件は _proposal のまま）。全体の値による案は "whole_proposal" と
# judge-due の根拠の「参考: 全体 …」に残す。
PIN_STYLE_LINE_RE = re.compile(r"^-\s*型:\s*(.+?)\s*$", re.M)
PIN_TEXT_COUNT_RE = re.compile(r"^-\s*テキストオーバーレイ:.*?（(\d+)件", re.M)
UTM_PIN_RE = re.compile(r"utm_content=pin(\d+)")
NARROW_PIN_STYLE = "比較グリッド"
NARROW_PIN_TEXTS = 3


def load_pin_md_info():
    """output/pins のピン md から {ピン番号: (型, 文言件数 or None)}（「- 型:」行と「（N件」の注記）。"""
    info = {}
    try:
        names = os.listdir(PINS_DIR)
    except OSError:
        return info
    for name in names:
        m = PIN_FILE_RE.match(name)
        if not m:
            continue
        try:
            with open(os.path.join(PINS_DIR, name), "r", encoding="utf-8") as handle:
                text = handle.read()
        except OSError:
            continue
        style = PIN_STYLE_LINE_RE.search(text)
        count = PIN_TEXT_COUNT_RE.search(text)
        info[int(m.group(2))] = (style.group(1) if style else "", int(count.group(1)) if count else None)
    return info


def _range_pin_min(row):
    """範囲の pin>=N の N（無ければ 0）。"""
    return max([t[2] for t in parse_range(row["範囲"]) if t[0] == "pin" and t[1] == ">="], default=0)


# 絞り込みの条件は実験ごとに違うため、実験ID＋対象で決める（終了した実験が台帳から外れれば自然に働かなくなる）。
NARROW_EXPERIMENTS = {"EX-0004": "image-style", "EX-0005": "post-text"}


def _narrow_condition(row):
    if NARROW_EXPERIMENTS.get(row["実験ID"]) != row["対象"]:
        return None
    if row["対象"] == "image-style":
        return ("後=範囲内（pin>=%d）で作成日が開始日以降のうち、ピンmdの「- 型:」が%sでテキストオーバーレイが%d件のピン。"
                "前=開始前の%sのピンの直近の同じ枚数（無ければ直近の全ピン）" % (
                    _range_pin_min(row), NARROW_PIN_STYLE, NARROW_PIN_TEXTS, NARROW_PIN_STYLE))
    if row["対象"] == "post-text":
        return ("後=開始日以降に送信され7日たった X の投稿（記事なし・動画を除く）のうち、本文のURLの utm_content が pin%d 以上のもの。"
                "前=全体の前と同じ" % _range_pin_min(row))
    return None


def _empty_narrowed(row, reason):
    return {"condition": _narrow_condition(row), "before": {"median": None, "count": 0},
            "after": {"median": None, "count": 0}, "proposal": "途中", "reason": reason}


def _narrow_pin(row, pins, week_end, md):
    start = _date(row["開始日"])
    after, after_ids, candidates = [], [], set()
    for number, pin in sorted(pins.items()):
        if pin["created"] is None or pin["created"] < start:
            continue
        if not range_matches(row["範囲"], pin=number, slug=pin["slug"], ignore_missing=True):
            continue
        if md.get(number) != (NARROW_PIN_STYLE, NARROW_PIN_TEXTS):
            continue
        candidates.add(number)
        value = pin_14d(pin, week_end)
        if value is not None:
            after.append(value)
            after_ids.append(number)
    pool = sorted(((pin["created"], number, pin_14d(pin, week_end)) for number, pin in pins.items()
                   if number not in candidates and pin["created"] is not None and pin["created"] < start),
                  reverse=True)
    pool = [(c, n, v) for c, n, v in pool if v is not None]
    same_style = [(c, n, v) for c, n, v in pool if md.get(n, ("", None))[0] == NARROW_PIN_STYLE]
    basis = "比較グリッドのピン" if same_style else "直近の全ピン（開始前に比較グリッドのピンが無い）"
    before_pool = (same_style or pool)[:len(after)]
    before = [v for _c, _n, v in before_pool]
    proposal, reason = _proposal(row, week_end, before, after)
    return {"condition": _narrow_condition(row), "basis_before": basis,
            "before": {"median": _median(before), "count": len(before), "pins": sorted(n for _c, n, _v in before_pool)},
            "after": {"median": _median(after), "count": len(after), "pins": after_ids,
                      "pending": len(candidates) - len(after)},
            "proposal": proposal, "reason": reason}


def _narrow_posts(row, posts, week_end, whole_before):
    channel = METRIC_CHANNEL[row["主指標"]]
    start = _date(row["開始日"])
    mature_end = week_end - dt.timedelta(days=SNS_MATURE_DAYS)
    pin_min = _range_pin_min(row)
    after = []
    for post in posts:
        if post.get("service") != channel or post.get("standalone") or post.get("video"):
            continue
        day = _sent_date(post)
        if day is None or not (start <= day <= mature_end):
            continue
        m = UTM_PIN_RE.search(post.get("text") or "")
        if m and int(m.group(1)) >= pin_min:
            after.append(_post_metrics(post)["views"])
    proposal, reason = _proposal(row, week_end, whole_before, after)
    return {"condition": _narrow_condition(row),
            "before": {"median": _median(whole_before), "count": len(whole_before)},
            "after": {"median": _median(after), "count": len(after),
                      "window": [start.isoformat(), mature_end.isoformat()]},
            "proposal": proposal, "reason": reason}


def build_status(rows, week_end, pins, posts, warnings):
    experiments = []
    gsc_cache = {}
    md_cache = []
    for row in rows:
        if row["状態"] != "実行中" or row["判定"].startswith("継続"):
            continue
        entry = {"id": row["実験ID"], "kind": row["種別"], "target": row["対象"], "content": row["内容"],
                 "key": row["設定キー"], "value": row["設定値"], "range": row["範囲"], "metric": row["主指標"],
                 "start": row["開始日"], "judge_date": row["判定日"], "extended": int(row["延長"] or 0)}
        narrow = _narrow_condition(row) is not None
        if _date(row["開始日"]) > week_end:
            entry.update({"proposal": "途中", "reason": "開始日（%s）が週末日より後" % row["開始日"]})
            if narrow:
                entry["narrowed"] = _empty_narrowed(row, entry["reason"])
            experiments.append(entry)
            continue
        metric = row["主指標"]
        if metric == "pin-impr-14d":
            detail, before, after = _measure_pin(row, pins, week_end)
        elif metric in METRIC_CHANNEL:
            detail, before, after = _measure_posts(row, posts, week_end)
        else:
            detail, proposal, reason = _measure_ctr(row, rows, week_end, gsc_cache, warnings)
        if metric == "pin-impr-14d" or metric in METRIC_CHANNEL:
            proposal, reason = _proposal(row, week_end, before, after)
        entry.update(detail)
        entry.update({"proposal": proposal, "reason": reason})
        if narrow:
            if row["対象"] == "image-style":
                if not md_cache:
                    md_cache.append(load_pin_md_info())
                entry["narrowed"] = _narrow_pin(row, pins, week_end, md_cache[0])
            else:
                entry["narrowed"] = _narrow_posts(row, posts, week_end, before)
            # 判定案は絞り込んだ前後で決める（条件は _proposal のまま）。全体の値による案は whole_proposal に残す
            entry["whole_proposal"] = {"proposal": proposal, "reason": reason}
            entry["proposal"], entry["reason"] = entry["narrowed"]["proposal"], entry["narrowed"]["reason"]
        experiments.append(entry)
    pending_rules = [r["実験ID"] for r in rows if r["状態"] == "実装待ち"]
    return experiments, pending_rules


def build_pin_14d(pins, week_end):
    lo = week_end - dt.timedelta(days=7 * PIN_CREATED_WEEKS - 1)
    confirmed, pending = [], []
    for number, pin in sorted(pins.items()):
        if pin["created"] is None or not (lo <= pin["created"] <= week_end):
            continue
        value = pin_14d(pin, week_end)
        if value is None:
            pending.append({"pin_number": number, "slug": pin["slug"], "created": pin["created"].isoformat(),
                            "reason": _pin_pending_reason(pin, week_end)})
        else:
            confirmed.append({"pin_number": number, "pin_id": pin["pin_id"], "slug": pin["slug"],
                              "created": pin["created"].isoformat(), "created_source": pin["created_source"],
                              "impressions_14d": value})
    return {"created_window": [lo.isoformat(), week_end.isoformat()],
            "rule": "作成日から14日分（作成日〜作成日+13日）が週末日までにすべて READY のピンだけを載せる。"
                    "DELETED・duplicate_detected のピンは除く。作成日は created_at（空なら output/pins のファイル名）",
            "pins": confirmed, "pending": pending}


def build_sns_posts(posts, week_end):
    hi = week_end - dt.timedelta(days=SNS_MATURE_DAYS)
    lo = hi - dt.timedelta(days=6)
    out = []
    for post in sorted(posts, key=lambda p: p.get("sent_at") or ""):
        day = _sent_date(post)
        if day is None or not (lo <= day <= hi):
            continue
        metrics = _post_metrics(post)
        out.append({"service": post.get("service"), "sent_at": post.get("sent_at"),
                    "post_id": post.get("entity_id"), "standalone": bool(post.get("standalone")),
                    "video": bool(post.get("video")),
                    "text_head": (post.get("text") or "").replace("\r", " ").replace("\n", " ")[:40],
                    "views": metrics["views"], "reactions": metrics["reactions"], "clicks": metrics["clicks"],
                    "metrics": metrics["raw"]})
    return {"sent_window": [lo.isoformat(), hi.isoformat()],
            "rule": "送信日（日本時間）が週末日の13日前〜7日前の X・Threads 投稿。値は取得時点のもの"
                    "（views=X は impressions・Threads は views／reactions=reactions+comments+reposts+quotes）。"
                    "standalone=true は X の記事なし投稿（対象 x-standalone の実験だけが数え、ほかの実験の集計からは"
                    "除いている）、video=true は動画の投稿（どの実験の集計からも除いている・参考）",
            "posts": out}


def collect(rows, week_end, pin_tsv=None):
    """measure と judge-due が使う集計。戻り値: (experiments, pending_rules, pins, posts, buffer_source, warnings)"""
    warnings = []
    pins = load_pins(pin_tsv)
    if not pins:
        warnings.append("data/pin-daily-metrics.tsv が無いか空")

    active = [r for r in rows if r["状態"] == "実行中" and not r["判定"].startswith("継続")
              and _date(r["開始日"]) <= week_end]
    sns_lo = week_end - dt.timedelta(days=SNS_MATURE_DAYS + 6)
    lo = min([sns_lo] + [_date(r["開始日"]) - dt.timedelta(days=SNS_BEFORE_DAYS)
                         for r in active if r["主指標"] in METRIC_CHANNEL])
    if (week_end - lo).days + 1 > BUFFER_MAX_SPAN:
        lo = week_end - dt.timedelta(days=BUFFER_MAX_SPAN - 1)
        warnings.append("Buffer の取得期間を %d 日に切り詰めた（%s〜）" % (BUFFER_MAX_SPAN, lo))
    posts, problem = fetch_sent_posts(lo, week_end)   # Buffer はこの1回だけ
    mark_standalone(posts, load_standalone_ids())
    mark_video(posts, load_video_ids())
    buffer_source = {"operation": "buffer.sent_posts", "since": lo.isoformat(), "until": week_end.isoformat(),
                     "posts": len(posts), "standalone_posts": sum(1 for p in posts if p.get("standalone")),
                     "video_posts": sum(1 for p in posts if p.get("video")),
                     "problem": problem}
    if problem:
        warnings.append("Buffer: %s" % problem)

    experiments, pending_rules = build_status(rows, week_end, pins, posts, warnings)
    return experiments, pending_rules, pins, posts, buffer_source, warnings


def cmd_measure(week_end, out_dir, pin_tsv=None):
    rows = load_ledger()
    generated_at = dt.datetime.now(JST).isoformat(timespec="seconds")
    experiments, pending_rules, pins, posts, buffer_source, warnings = collect(rows, week_end, pin_tsv)
    common = {"schema": 1, "week_end": week_end.isoformat(), "generated_at": generated_at}
    outputs = {
        "experiments-status.json": dict(common, ledger="data/experiments.tsv", experiments=experiments,
                                        pending_rules=pending_rules,
                                        standardization_pending=[r["実験ID"] for r in rows if r["状態"] == "実行中"
                                                                 and r["判定"].startswith("継続")],
                                        busy_targets=busy_targets(rows),
                                        buffer=buffer_source, warnings=warnings),
        "pin-14d.json": dict(common, **build_pin_14d(pins, week_end)),
        "sns-posts-7d.json": dict(common, buffer=buffer_source, **build_sns_posts(posts, week_end)),
    }
    os.makedirs(out_dir, exist_ok=True)
    for name, data in outputs.items():
        with open(os.path.join(out_dir, name), "w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=1)
            handle.write("\n")
    print("MEASURE_OK week_end=%s experiments=%d pins_14d=%d sns_posts=%d warnings=%d" % (
        week_end, len(experiments), len(outputs["pin-14d.json"]["pins"]),
        len(outputs["sns-posts-7d.json"]["posts"]), len(warnings)))
    return 0


# --- main -------------------------------------------------------------------------


def build_parser():
    parser = argparse.ArgumentParser(description="Growth Agent の実験台帳（data/experiments.tsv）")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    p = sub.add_parser("adopt")
    p.add_argument("audit")
    p.add_argument("numbers", nargs="+")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--d", default="", help="D番号（任意）")
    p = sub.add_parser("start")
    p.add_argument("ex_id")
    p = sub.add_parser("measure")
    p.add_argument("--week-end", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("judge")
    p.add_argument("ex_id")
    p.add_argument("verdict", choices=["継続", "戻し", "延長"])
    p.add_argument("--reason", required=True)
    p.add_argument("--d", default="", help="D番号（任意）")
    p = sub.add_parser("judge-due")
    p.add_argument("--week-end", required=True)
    p.add_argument("--status", default=None, help="measure が書いた experiments-status.json（任意）")
    p.add_argument("--dry-run", action="store_true", help="判定対象の一覧だけを出す（集計も台帳の書き込みもしない）")
    p = sub.add_parser("standardize")
    p.add_argument("ex_id")
    p.add_argument("--d", required=True, help="標準化の D番号（D-NNNN）")
    p = sub.add_parser("correct")
    p.add_argument("ex_id")
    p.add_argument("verdict", choices=["継続", "戻し"])
    p.add_argument("--reason", required=True)
    p.add_argument("--d", default="", help="D番号（任意）")
    return parser


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        if args.command == "list":
            return cmd_list()
        if args.command == "adopt":
            return cmd_adopt(args.audit, args.numbers, args.dry_run, args.d)
        if args.command == "start":
            return cmd_start(args.ex_id)
        if args.command in ("measure", "judge-due"):
            try:
                week_end = _date(args.week_end)
            except ValueError:
                raise ExperimentError("--week-end は YYYY-MM-DD: %s" % args.week_end)
            if args.command == "judge-due":
                return cmd_judge_due(week_end, args.status, dry_run=args.dry_run)
            return cmd_measure(week_end, args.out)
        if args.command == "judge":
            return cmd_judge(args.ex_id, args.verdict, args.reason, args.d)
        if args.command == "standardize":
            return cmd_standardize(args.ex_id, args.d)
        if args.command == "correct":
            return cmd_correct(args.ex_id, args.verdict, args.reason, args.d)
    except (ExperimentError, OSError, ValueError) as exc:
        print("【エラー】%s" % exc, file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
