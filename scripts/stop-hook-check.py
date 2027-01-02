# -*- coding: utf-8 -*-
r"""Stopフック用: セッション終了時に check-doc-governance.py を実行し、
【警告】があれば1回だけ会話の継続を強制する。あわせて sync-to-gdrive.py で
運営文書をGoogleドキュメントへ同期する（D-0064。対象一覧は sync-to-gdrive.py の
TARGET_FILES が正本）。同期の直前に generate-script-index.py で docs/script-index.md を
再生成する（D-0135。索引も同期対象のため、同期より前に最新化する必要がある）。

.claude/settings.local.json のStopフックから呼ばれる。手で直接実行しない（D-0056）。

さらに、直前のアシスタント応答（last_assistant_message）に固定サマリーの見出し
「【オーナーが今やること】」が含まれるのにトークン消費量の出力がまだ含まれていない
場合、session-token-usage.py を実行しその出力を強制的に追記する（D-0066）。
これによりAI自身がsession-token-usage.pyを手動実行する必要はなくなる
（CLAUDE.md 5節ステップ6参照）。見出し検知は has_summary_heading_in() が担い、
装飾記号（#・**等）の種類を問わない部分一致判定を行う（D-0081。経緯はD-0071参照）。
session-token-usage.py のサブプロセス起動時には cwd=PROJECT_ROOT を明示的に指定する
（D-0084）。同スクリプト自体もD-0084で__file__基準の絶対パス解決へ変更済みだが、
呼び出し側でも二重にcwdを固定し、将来的な変更で再びos.getcwd()等が使われても
影響を受けないようにする。

Stopフックのcommandから、hook入力JSON（stdin）を受け取って呼ばれる想定。
stop_hook_active が true の場合（=このフック自身が直前に継続を強制した
2回目以降のStop発火）は無条件で停止を許可し、無限ループを避ける。この判定は
governance判定・トークン追記判定のどちらよりも前に行う（先行ピンが未完了のときだけ、
止めずに【警告】を1行出す・D-0275）。例外は記事なしの検査だけで、合計の回数に上限を付けて
2回目以降も止める（D-0375。下の「記事なしで終わる紅茶の日次」参照）。

check-doc-governance.py は【警告】が1件でもあれば終了コード1、
それ以外（【通知】のみ・異常なし・初回実行）は終了コード0を返す
（同スクリプトのdocstring・sys.exit(1 if warnings else 0)を参照）。

governance警告とトークン追記条件が同一ターンで両方成立した場合、block()は1回のみ
呼び出し、reasonはgovernance警告の内容を先に、トークン消費量の内容を後ろに連結する。

sync-to-gdrive.py が同期失敗を報告した場合（終了コード0以外・実行中の例外・
タイムアウト）は、その旨をblock()のreasonへ合流させ、会話の継続を1回だけ強制する
（D-0142）。旧実装はstderrへのprintのみで、AIの会話コンテキストにも固定サマリーにも
届かず、4セッション連続の同期停止が誰にも気づかれなかった（D-0141）。検知は
既に正しく動いていたため新しい検知は作らず、既にある情報の行き先をD-0082（未commit
検知）と同じ経路へ変えるだけとする。stderrへのprintはログとして残す。
継続強制の回数制御は既存の stop_hook_active 方式をそのまま使う（新しい制御は作らない）。
このため sync-to-gdrive.py・generate-script-index.py の実行位置は block() より前になる
（reasonの組み立てに同期結果が要るため）。generate-script-index.py の失敗は
従来どおりstderrへの警告のみで、reasonには載せない（索引は次回セッションで再生成される
ため、同期のように「静かに止まり続ける」性質を持たないため）。

さらに、site/リポジトリに未commitの変更（変更・未追跡ファイル）が残っていないかを
`git status --porcelain` で検知する（D-0080）。記事のpublished化・Pin画像追加に伴う
正常な差分（site/src/content/posts/配下・site/public/images/配下）は誤検知を避けるため
対象から除外する。

D-0080は当初この検知結果をprint()で平文出力する「情報提供のみ」方式だったが、
①平文出力はAIの会話コンテキストへ届く経路がなく実際には機能していなかったこと、
②block()のJSONと同一stdoutに平文が混在するとトークン追記機構（D-0066・D-0081）の
JSONパースを壊すリスクがあることが判明したため、検知結果をblock()のreasonへ統合する
方式へ変更した（D-0082）。

■ stdout出力の規律（D-0082）
このスクリプトがstdoutへ書き出してよいのは block() による1本のJSONのみとする
（例外は stop_hook_active が true のときの先行ピンの【警告】で、systemMessage として出す・D-0275。
記事なしの検査も同時に止めるときは、block() の JSON に systemMessage を足して1本にする・D-0375）。
平文をstdoutへ出してはならない（人間向けの警告・エラーはすべてstderrへ出す）。
子プロセスの出力は subprocess.run(capture_output=True) で捕捉しており、
このスクリプトのstdoutへは素通ししない。

■ reason文言の規律（D-0082補足・2026-08-10／D-0096で対象を3箇所へ拡大）
Stopフックのblock()はAIの直前の応答を編集できず、新しいターンを差し込む仕組みである。
そのため「【未決定事項】欄に記載してください」等とだけ書くと、AIが固定サマリー全体を
書き直して2重表示になる（2026-08-10のpin100セッションで実測確認）。トークン追記・
未commit検知・ガバナンス警告のreasonは、いずれも冒頭で「固定サマリー全体を再出力しない
こと。直前の応答に続けて、該当分のみを出力すること」を明示する。この前置き文は
NO_RESUMMARY_PREFIX としてモジュール先頭で1箇所だけ定義し、3箇所すべてがそれを参照する
（D-0096。当初はトークン追記・未commit検知の2箇所にしか前置きが入っておらず、
ガバナンス警告が単独で成立した場合に元の2重表示問題が再発する欠陥があったため）。

■ 教訓リストの記録漏れ検知（D-0163）
record-lesson.py check を実行し、標準出力に LESSON_NOT_RECORDED が含まれる場合、
教訓の記録（add / bump / none）を促す文言を既存のreason統合へ合流させる。
日次セッションかどうかの判別はマーカー方式（data/lessons-session.txt に書かれた
セッションIDと現在の CLAUDE_CODE_SESSION_ID の一致）で行い、日次フローでしか
実行されないスクリプト（check-topic-duplicate.py・publish-article.py・
publish-article.py --prepare-revise。D-0268）がマーカーを作る。
改善・修正セッションではマーカーが作られないため、この検知は何も要求しない。
追加する子プロセスはこの1本のみで、処理はファイル1本の読み比べに留める。

■ 先行ピンの未完了による継続の強制（D-0275）
日次ノルマの先行ピン1件/日（D-0256）を、AIの注意ではなく終了時の検査で守らせる。
次の両方を満たすときだけ、既存のreason統合へ合流させて終了を止める。
  (1) 今日が「日次を実施した日」である。次のどれかで判定する（daily_done_on()）。
      (a) docs/tasks.md「## 今日」節の date マーカーが今日（日本時間）で、その節に
          [新規記事執筆]・[改修]・[改修+画像] のいずれかを含む完了行（- [x]）がある
      (b) reports/ に今日の日次レポート（YYYY-MM-DD.md・YYYY-MM-DD-N.md。weekly・monthly は除く）がある
      (c) site の git log に、今日（日本時間）のコミットで src/content/posts/ の紅茶の記事を変更したものがある
          （紅茶以外の飲みものの記事だけのコミットは数えない・D-0364）
      (b)(c) を足したのは、rotate-today-tasks.py が「今日」節を掃除すると (a) が働かなくなるため
      （今日節の見出しは残るようにしたが、完了行は日付が変わると消える）。
      (a) で完了行に限るのは、
      rotate-today-tasks.py が日次の実施に関係なく、その日の最初のセッション開始時に
      マーカーを今日へ書き換えるため（未完了行が持ち越された日は、日次をしていなくても
      マーカーが今日になる）。完了行は日付が変わると rotate が消すので、今日のマーカーの
      下にある完了行は今日完了したものに限られる。
  (2) check-advance-pin-today.py の判定が ADVANCE_PIN_NEXT か ADVANCE_PIN_INCOMPLETE である。
(1) を満たさない日（改善・修正だけの日）は子プロセスを起動せず、何も出さない。
stop_hook_active が true のときは止めない（無限ループを避けるため）。(1)(2) を満たして
いれば【警告】1行を {"systemMessage": ...} のJSON1本としてstdoutへ出し、同じ行をstderrへも出す。

■ ウイスキーの予約実行（whisky-routine）のセッション（D-0364）
どの予約実行かは whisky_routine.py の session_task_name() で判定する。このセッションでは、先行ピンの
未完了を求めず、ガバナンス警告のうち紅茶の日次の項目（TEA_ONLY_WARNINGS を含む行）を外す。
ほかの検知（未commit・同期・教訓・status.md の記事本数など）は同じ。判定できないときは従来どおり動く。
ウイスキーのレポート（reports/whisky-YYYY-MM-DD.md）は (b) の名前の形に当たらないため数えない。

■ 記事なしで終わる紅茶の日次による継続の強制（D-0369・D-0374）
紅茶の予約実行（daily-routine）で今日（日本時間）に始まったセッションが、次のどれも満たさずに終わろうと
したら、既存のreason統合へ合流させて終了を止める（ウイスキーの予約実行・手動・窓口の指示文は対象外）。
  (1) site の git log に、今日（日本時間）のコミットで src/content/posts/ に紅茶の記事を足したものがある
  (2) 今日の題材が改修の行（rotate-today-tasks.py の MONTHLY_NEXT が [改修]・[改修+画像]）で、その行に
      slug がある紅茶の記事を変更したコミットがある。[CTR改修] だけの日は記事ありに数えない
  (3) 今日の日付の保留（rotate-today-tasks.py --hold が行に書く印）が ARTICLE_HOLD_MIN 件以上ある
  (4) 候補が1件も残っておらず、今日の日付の保留が1件以上ある
保留は、data/webfetch-log.md の今日の行にある URL を持つものだけを数える（--manual の保留は数えない）。
候補の数え方と保留の読み方は rotate-today-tasks.py の topic_state・count_holds_on が正本。
git が使えないときは止めない。
止める回数（D-0375）: 新しいターンの最初の終了は、それまでの回数に関係なく止める。同じターンの2回目以降
（stop_hook_active が true）は、このセッションでこの検査が止めた回数の合計が ARTICLE_BLOCK_MAX 回に
達するまで止め、達したら通す。回数は会話記録に残る差し戻し文（ARTICLE_STOP_MARKER を含むもの）を数える。
会話記録が読めない・差し戻し文が（ほかの検査の分も含めて）1つも見つからないときは、数えられないとみなして
通す（終われなくなるのを防ぐ）。

■ 所要時間の記録（D-0136）
4つの子プロセス（governance判定・トークン集計・索引生成・Googleドライブ同期）それぞれの
所要秒数と結果を data/stop-hook-timing.tsv へ1セッション1行で追記する。目的は
①Stopフックの親タイムアウト（.claude/settings.local.json）に対して実測がどれだけ
余裕を持っているかを継続的に見えるようにすること、②将来「失敗の検知」を設計する際の
材料を貯めることの2点であり、この時点では検知・警告は行わず記録のみとする。
記録処理（write_timing_log）は全体をtry/exceptで包み、失敗してもフックの他の処理を
止めない。固定上限30行（ヘッダ行を除く）で、超えた分は古い行から捨てる。
data/配下はGit管理外（D-0043）のため、この位置に置いてよい。

■ 子プロセスのstderr保存（2026-09-02）
子プロセスが異常終了（終了コード0以外）またはタイムアウトした場合に限り、
data/hook-child-errors.log へ1レコード（日時／子プロセス名／終了状況／経過秒／
stderr末尾2000文字）を追記する。正常終了時は何も書かない。保持は「全体で直近N件」
ではなく「子プロセス名ごとに直近 CHILD_ERROR_MAX_PER_CHILD 件」とする。
check-doc-governance.py は【警告】が1件でもあれば終了コード1を返す仕様のため、
全体で件数を切ると governance のレコードが常時積まれ、本当に見たい他の子プロセスの
異常終了を押し出してしまうためである。governance を記録対象から除外する案は採らない
（Pythonの例外も終了コード1を返すため、除外すると governance 自身のクラッシュを
検知できなくなる）。ファイル内の並びは従来どおり日時の昇順を保つ。
書き込み処理（write_child_error）は全体をtry/exceptで包み、失敗しても
Stopフック本体の処理は止めない。
data/stop-hook-timing.tsv の列構成（D-0136）は一切変更しない。

■ block()の呼び出し規律（D-0082／D-0142で同期失敗を4項目目として追加）
ガバナンス警告・トークン未出力・未commit検知・同期失敗・教訓リスト未記録（D-0163）・
先行ピンの未完了（D-0275）・記事なし（D-0369）が同時に成立しても、block()の
呼び出しは1回のみ・出力されるJSONも1つのみとし、reasonに全項目をまとめて含める。
継続強制の回数制御は既存の stop_hook_active 方式（1回だけ強制・2回目以降は無条件で
終了を許可）をそのまま使う。記事なしの検査だけは、2回目以降も合計の上限まで止める（D-0375）。

使い方:
  python site/scripts/stop-hook-check.py < hook入力JSON
"""

import datetime
import json
import os
import re
import subprocess
import sys
import time

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
try:
    import drinks_lib
    import whisky_routine
except Exception:  # 部品が壊れても、フックは従来どおり動かす
    drinks_lib = whisky_routine = None

GOVERNANCE_SCRIPT = os.path.join(SCRIPT_DIR, "check-doc-governance.py")
SCRIPT_INDEX_SCRIPT = os.path.join(SCRIPT_DIR, "generate-script-index.py")
GDRIVE_SYNC_SCRIPT = os.path.join(SCRIPT_DIR, "sync-to-gdrive.py")
TOKEN_USAGE_SCRIPT = os.path.join(SCRIPT_DIR, "session-token-usage.py")
RECORD_LESSON_SCRIPT = os.path.join(SCRIPT_DIR, "record-lesson.py")
SITE_ROOT = os.path.dirname(SCRIPT_DIR)
# site/scripts -> site -> プロジェクトルート。__file__基準のためカレントディレクトリに依存しない。
PROJECT_ROOT = os.path.dirname(SITE_ROOT)

# 先行ピンの未完了による継続の強制（D-0275）。
ADVANCE_PIN_SCRIPT = os.path.join(SCRIPT_DIR, "check-advance-pin-today.py")
# 今日節・dateマーカー・完了行の読み方は rotate-today-tasks.py が正本（起動はせず関数だけ使う）。
TASKS_ROTATE_MODULE = os.path.join(SCRIPT_DIR, "rotate-today-tasks.py")
TASKS_MD = os.path.join(PROJECT_ROOT, "docs", "tasks.md")
REPORTS_DIR = os.path.join(PROJECT_ROOT, "reports")
DAILY_TASK_TAGS = ("[新規記事執筆]", "[改修]", "[改修+画像]")
ADVANCE_PIN_OPEN_MARKERS = ("ADVANCE_PIN_NEXT", "ADVANCE_PIN_INCOMPLETE")
ADVANCE_PIN_RULE_SECTION = "rules/image-generation-flow.md 1-4節"
# ウイスキーの予約実行のセッションで外すガバナンス警告（紅茶の日次の作業を求めるもの・D-0364）
TEA_ONLY_WARNINGS = ("docs/tasks.md", "docs/ideas.md", "product-links")
# 判定に使う「今日」（YYYY-MM-DD）。None のときは日本時間の今日。検証で差し替える。
ADVANCE_PIN_TODAY = None

# 記事なしで終わる紅茶の日次による継続の強制（D-0369・D-0374）。「今日」は ADVANCE_PIN_TODAY と共通。
ARTICLE_BLOCK_MAX = 3  # 同じターンの2回目以降も止めるのは、止めた回数の合計がこの数に達するまで（D-0375）
ARTICLE_STOP_MARKER = "の紅茶の新規記事の公開コミットがありません"  # 差し戻し文を会話記録で見分ける文字列
STOP_FEEDBACK_PREFIX = "Stop hook feedback"
ARTICLE_HOLD_MIN = 3  # 見送るまでに試す題材の数
ARTICLE_PAGES_MAX = 5  # 1題材で読むページの目安（文面だけ。機械では止めない）
IDEAS_MD = os.path.join(PROJECT_ROOT, "docs", "ideas.md")
WEBFETCH_LOG = os.path.join(PROJECT_ROOT, "data", "webfetch-log.md")
REVISE_NEXT_RE = re.compile(r"^MONTHLY_NEXT: - \[ \] (?:\[M-\d+\] )?\[(?:改修|改修\+画像)\]")

SUMMARY_HEADING = "【オーナーが今やること】"
TOKEN_OUTPUT_MARKER = "このセッションの使用トークン数"
LESSON_NOT_RECORDED_MARKER = "LESSON_NOT_RECORDED"

# reason冒頭の前置き文（D-0082補足／D-0096でガバナンス警告の経路にも適用対象を拡大）。
# トークン追記・未commit検知・ガバナンス警告の3箇所すべてがこの定数を参照する。
NO_RESUMMARY_PREFIX = (
    "固定サマリー全体を再出力しないこと。直前の応答に続けて、該当分のみを出力すること。"
    "【オーナーが今やること】等の固定サマリーの見出しを再掲してはならない。"
    "出力するのは以下の内容の行だけとする。\n"
)

# 記事published化・Pin/hero画像追加に伴う正常な一時差分は誤検知対象から除外する（D-0080）。
GIT_DIRTY_EXCLUDED_PREFIXES = ("src/content/posts/", "public/images/")

# 所要時間の記録（D-0136）。data/配下はGit管理外（D-0043）。
TIMING_LOG = os.path.join(PROJECT_ROOT, "data", "stop-hook-timing.tsv")
TIMING_MAX_ROWS = 30  # ヘッダ行を除いたデータ行の固定上限。超えたら古い行から捨てる。
# 記録対象の子プロセス。表示順＝TSVの列順であり、実行順に並べてある。
TIMING_KEYS = ("governance", "token", "script_index", "gdrive_sync")
TIMING_HEADER = (
    "日時",
    "governance秒", "token秒", "索引生成秒", "同期秒",
    "governance結果", "token結果", "索引生成結果", "同期結果",
)
TIMING_STATUS_SKIPPED = "スキップ"

# 子プロセスのstderr保存（PART A）。data/配下はGit管理外（D-0043）。
# 目的は「子プロセスが異常終了・タイムアウトしたとき、その原因がstderrごと
# 後から追えるようにする」ことのみ。正常終了時は1文字も書かない。
CHILD_ERROR_LOG = os.path.join(PROJECT_ROOT, "data", "hook-child-errors.log")
CHILD_ERROR_SEPARATOR = "===== hook-child-error ====="
CHILD_ERROR_MAX_PER_CHILD = 5  # 子プロセス名ごとに残すレコード数。全体では最大 5種×5件＝25件。
CHILD_ERROR_STDERR_TAIL = 2000  # stderrは末尾この文字数までに切り詰める。

# run_child() が {キー: (所要秒数, 結果)} を積む。未実行のキーはスキップ扱いになる。
_timings = {}


def run_child(key, argv, timeout, **kwargs):
    """子プロセスを実行し、所要秒数と結果を _timings へ記録する（D-0136）。
    返り値は (CompletedProcess or None, 発生した例外 or None)。
    結果は OK（終了コード0）／NG（0以外・例外）／タイムアウト の3種。
    governance判定の「NG」は終了コード1＝【警告】ありを意味し、スクリプトの
    異常終了とは限らない（check-doc-governance.pyのdocstring参照）。
    タイムアウト値そのものは呼び出し側が従来どおり個別に持つ（子側の値は個々の
    処理が異常に長引いたときに止める役割を担うため、親側の値と連動させない）。
    """
    start = time.perf_counter()
    try:
        result = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            **kwargs
        )
    except subprocess.TimeoutExpired as exc:
        elapsed = time.perf_counter() - start
        _timings[key] = (elapsed, "タイムアウト")
        write_child_error(key, "タイムアウト(%ss)" % timeout, elapsed, getattr(exc, "stderr", None))
        return None, exc
    except Exception as exc:
        elapsed = time.perf_counter() - start
        _timings[key] = (elapsed, "NG")
        write_child_error(key, "例外: %s" % type(exc).__name__, elapsed, str(exc))
        return None, exc
    elapsed = time.perf_counter() - start
    _timings[key] = (elapsed, "OK" if result.returncode == 0 else "NG")
    if result.returncode != 0:
        write_child_error(key, "exit %d" % result.returncode, elapsed, result.stderr)
    return result, None


def _child_error_field(block, label):
    """レコード本文から「label: 値」行の値を取り出す。最初に一致した行を採用する
    （ヘッダ行はstderr本文より必ず前に来るため、stderr側に同じ書式の行があっても
    ヘッダが優先される）。見つからなければ空文字を返す。
    """
    prefix = label + ": "
    for line in block.splitlines():
        if line.startswith(prefix):
            return line[len(prefix):].strip()
    return ""


def trim_child_error_blocks(blocks):
    """レコード群を、子プロセス名ごとに直近 CHILD_ERROR_MAX_PER_CHILD 件へ絞り込む。
    返す並びは日時の昇順（同一日時は元の順序を保つ＝安定ソート）。
    子プロセス名を取り出せなかったレコードは空文字のグループへまとめ、同じ上限を適用する。
    """
    order = sorted(range(len(blocks)), key=lambda i: _child_error_field(blocks[i], "日時"))
    by_child = {}
    for i in order:
        by_child.setdefault(_child_error_field(blocks[i], "子プロセス"), []).append(i)
    keep = set()
    for indices in by_child.values():
        keep.update(indices[-CHILD_ERROR_MAX_PER_CHILD:])
    return [blocks[i] for i in order if i in keep]


def write_child_error(key, status, seconds, stderr_text):
    """子プロセスが異常終了・タイムアウトした場合にのみ、その状況とstderr末尾を
    data/hook-child-errors.log へ1レコード追記する（PART A）。
    正常終了時は呼ばれない（＝何も書かない）。
    ログ書き込みの失敗でStopフック本体を落としてはならないため、全体をtry/exceptで
    包み、失敗はstderrへの警告のみに留める（stdoutへは書かない・D-0082のstdout規律）。
    追記後、子プロセス名ごとに直近 CHILD_ERROR_MAX_PER_CHILD 件だけを残す
    （governanceのレコードが他の子プロセスの異常終了を押し出すのを防ぐため）。
    書き戻す並びは日時の昇順で、時系列で読める形を保つ。
    """
    try:
        if stderr_text is None:
            stderr_text = ""
        if isinstance(stderr_text, bytes):
            stderr_text = stderr_text.decode("utf-8", "replace")
        stderr_text = stderr_text.strip()
        if len(stderr_text) > CHILD_ERROR_STDERR_TAIL:
            stderr_text = stderr_text[-CHILD_ERROR_STDERR_TAIL:]

        body = (
            "日時: %s\n" % time.strftime("%Y-%m-%d %H:%M:%S")
            + "子プロセス: %s\n" % key
            + "終了状況: %s\n" % status
            + "経過秒: %.2f\n" % seconds
            + "stderr末尾(最大%d文字):\n" % CHILD_ERROR_STDERR_TAIL
            + (stderr_text if stderr_text else "（stderrは空）")
            + "\n"
        )

        existing = ""
        if os.path.exists(CHILD_ERROR_LOG):
            with open(CHILD_ERROR_LOG, "r", encoding="utf-8", errors="replace") as f:
                existing = f.read()

        # 区切り行でレコード単位に分割し、子プロセス名ごとに直近N件だけ残す。
        blocks = [b for b in existing.split(CHILD_ERROR_SEPARATOR + "\n") if b.strip()]
        blocks.append(body)
        blocks = trim_child_error_blocks(blocks)

        directory = os.path.dirname(CHILD_ERROR_LOG)
        if directory and not os.path.isdir(directory):
            os.makedirs(directory)
        with open(CHILD_ERROR_LOG, "w", encoding="utf-8", newline="\n") as f:
            for block in blocks:
                f.write(CHILD_ERROR_SEPARATOR + "\n" + block)
    except Exception as exc:
        print(
            "警告: hook-child-errors.logの記録中にエラーが発生しました: %s" % exc,
            file=sys.stderr,
        )


def write_timing_log():
    """_timings の内容を data/stop-hook-timing.tsv へ1行追記する（D-0136）。
    この処理自体が失敗してもフックの他の処理を止めないため、全体をtry/exceptで包み、
    失敗はstderrへの警告のみに留める（stdoutへは書かない・D-0082のstdout規律）。
    """
    try:
        row = [time.strftime("%Y-%m-%d %H:%M:%S")]
        for key in TIMING_KEYS:
            seconds, _status = _timings.get(key, (None, TIMING_STATUS_SKIPPED))
            row.append("" if seconds is None else "%.2f" % seconds)
        for key in TIMING_KEYS:
            _seconds, status = _timings.get(key, (None, TIMING_STATUS_SKIPPED))
            row.append(status)

        rows = []
        if os.path.exists(TIMING_LOG):
            with open(TIMING_LOG, "r", encoding="utf-8") as f:
                rows = [line.rstrip("\n") for line in f if line.strip()]
            if rows and rows[0].split("\t")[0] == TIMING_HEADER[0]:
                rows = rows[1:]
        rows.append("\t".join(row))
        rows = rows[-TIMING_MAX_ROWS:]

        directory = os.path.dirname(TIMING_LOG)
        if directory and not os.path.isdir(directory):
            os.makedirs(directory)
        with open(TIMING_LOG, "w", encoding="utf-8", newline="\n") as f:
            f.write("\t".join(TIMING_HEADER) + "\n")
            for line in rows:
                f.write(line + "\n")
    except Exception as exc:
        print(
            "警告: stop-hook-timing.tsvの記録中にエラーが発生しました: %s" % exc,
            file=sys.stderr,
        )


def block(reason, system_message=None):
    payload = {"decision": "block", "reason": reason}
    if system_message:
        payload["systemMessage"] = system_message
    print(json.dumps(payload, ensure_ascii=False))


def has_summary_heading_in(message):
    """last_assistant_messageに固定サマリー見出し「【オーナーが今やること】」が
    含まれているかを判定する（D-0081）。
    行の中にマーカー文字列が含まれているかの部分一致判定とし、装飾記号
    （#・**・__・絵文字付き等）の種類を問わない。装飾記号を都度列挙して剥がす
    方式は、未対応の記法が出るたびに検知漏れを繰り返した（D-0071の`#`限定修正が
    `**`太字記法で再発）ため廃止した。
    地の文中の言及（例:「〜という文言を含む応答」）でも行内に文字列が含まれれば
    Trueになるが、判定を緩めることによる誤検知（無駄にトークン追記が走るだけ）は、
    判定を厳しくすることによる検知漏れ（D-0066が機能しない）より実害が小さいため
    許容する。
    """
    return any(SUMMARY_HEADING in line for line in message.splitlines())


def build_reason(*parts):
    """検知結果（ガバナンス警告・トークン未出力・未commit）を1本のreason文字列へ
    統合する（D-0082）。空の項目は捨て、1件も無ければNoneを返す。
    呼び出し側はNoneでなければblock()を「1回だけ」呼ぶ。この関数を経由することで、
    検知が何件同時に成立してもblock()の呼び出しとJSON出力が1つに保たれる。
    """
    filled = [p for p in parts if p]
    if not filled:
        return None
    return "\n\n".join(filled)


def build_governance_reason(returncode, stdout):
    """check-doc-governance.pyの実行結果からreason文字列を組み立てる（D-0096）。
    【警告】が1件でもある場合の経路・警告行を特定できなかった場合のフォールバック
    経路の両方で、冒頭に NO_RESUMMARY_PREFIX を付ける。返り値はcheck_git_dirty()と
    同じく前置き込みの完成形の文字列（またはNone）とし、呼び出し側はそのまま
    reason_partsへappendするだけでよい形に揃える。
    returncode == 0（警告なし）ならNoneを返す。
    """
    if returncode == 0:
        return None
    warnings = [line for line in stdout.splitlines() if line.startswith("【警告】")]
    if warnings:
        governance_message = "\n".join(warnings)
    else:
        governance_message = (
            "check-doc-governance.pyが警告終了コード(%d)を返しましたが、"
            "【警告】行を特定できませんでした。標準出力: %s"
            % (returncode, stdout[:500])
        )
    return NO_RESUMMARY_PREFIX + governance_message


def drop_tea_warnings(stdout):
    """ガバナンスの出力から、紅茶の日次の作業を求める【警告】の行を外す（D-0364）。"""
    return "\n".join(
        line for line in stdout.splitlines()
        if not (line.startswith("【警告】") and any(word in line for word in TEA_ONLY_WARNINGS)))


def build_token_reason(token_output):
    """トークン追記のreason文字列を組み立てる（D-0096でgovernance・未commit検知と
    同じNO_RESUMMARY_PREFIX参照に統一）。"""
    return (
        NO_RESUMMARY_PREFIX +
        "固定サマリーにトークン消費量の表示が含まれていなかったため、"
        "Stopフックが自動的に追記します。\n%s" % token_output
    )


def build_lesson_reason(lesson_result, lesson_exc):
    """教訓リストの記録漏れ（record-lesson.py check）をreason文字列へ組み立てる（D-0163）。
    check は日次フローのマーカー（data/lessons-session.txt）が現在のセッションIDと
    一致するときだけ LESSON_NOT_RECORDED を出力する。改善・修正セッションでは
    マーカーが作られないため何も出力されず、この関数もNoneを返す（＝誤爆しない）。
    check は仕様上 exit 1 を使わないため、判定は標準出力のマーカー文字列のみで行う。
    返り値は他の系統と同じくNO_RESUMMARY_PREFIX込みの完成形とする。
    """
    if lesson_result is None:
        print(
            "警告: record-lesson.py checkの実行中にエラーが発生しました: %s" % lesson_exc,
            file=sys.stderr,
        )
        return None
    if LESSON_NOT_RECORDED_MARKER not in (lesson_result.stdout or ""):
        return None
    return (
        NO_RESUMMARY_PREFIX +
        "教訓リストが未記録です。record-lesson.py list で既存項目を確認し、"
        "add / bump / none のいずれかを実行してください"
        "（python site/scripts/record-lesson.py list ／ "
        "add --category <カテゴリ> --summary \"<40字以内>\" ／ bump --id <L番号> ／ none）。"
    )


def build_sync_reason(sync_result, sync_exc):
    """sync-to-gdrive.py の同期失敗をreason文字列へ組み立てる（D-0142）。
    成功（終了コード0）ならNoneを返す。返り値はcheck_git_dirty()等と同じく
    NO_RESUMMARY_PREFIX 込みの完成形とし、呼び出し側はreason_partsへappendするだけでよい。
    再認可はオーナーのブラウザ操作を伴うため、AIが自己判断で実行しないことを明記する。
    """
    if sync_result is not None and sync_result.returncode == 0:
        return None

    if sync_result is None:
        detail = "sync-to-gdrive.pyの実行自体に失敗しました: %s" % sync_exc
    else:
        output = (sync_result.stdout or sync_result.stderr or "").strip()
        detail = "sync-to-gdrive.py の終了コード=%d / 出力の要点:\n%s" % (
            sync_result.returncode,
            output[-800:] if output else "（出力なし）",
        )

    return (
        NO_RESUMMARY_PREFIX +
        "【警告】Googleドキュメントへの同期が失敗しました（sync-to-gdrive.py・D-0142）。\n"
        + detail + "\n"
        "復旧にはオーナーのブラウザ操作（Google OAuthの再認可）が必要になる場合があります"
        "（過去にリフレッシュトークン失効で発生・D-0141）。\n"
        "取るべき行動: 同期が失敗したことを（既に出力済みの）固定サマリーの【未決定事項】欄に"
        "相当する追記として記載し、オーナーへ報告してください。"
        "オーナーへ報告し、指示があるまで再認可（sync-to-gdrive.py --init やブラウザでの認可操作）を"
        "AIの自己判断で実行してはなりません。"
    )


def advance_pin_today():
    """先行ピンの判定に使う今日の日付（YYYY-MM-DD・日本時間）。"""
    if ADVANCE_PIN_TODAY:
        return ADVANCE_PIN_TODAY
    return time.strftime("%Y-%m-%d", time.gmtime(time.time() + 9 * 3600))


def _load_rotate():
    """rotate-today-tasks.py を読み込む（起動はせず関数だけ使う）。"""
    import importlib.util
    spec = importlib.util.spec_from_file_location("rotate_today_tasks", TASKS_ROTATE_MODULE)
    rotate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rotate)
    return rotate


def _tasks_show_daily_done(tasks_path, date_text):
    """(a) docs/tasks.md「## 今日」節の date マーカーが date_text で、その節に DAILY_TASK_TAGS の
    いずれかを含む完了行（- [x]）がある。読めない・節が無い場合は False。
    """
    if not os.path.isfile(tasks_path):
        return False
    try:
        rotate = _load_rotate()
        lines = rotate.read_text(tasks_path).split("\n")
        for start, end in rotate.find_today_sections(lines):
            marker = rotate.DATE_MARKER_RE.match(lines[start + 1]) if start + 1 < end else None
            if not marker or marker.group(1) != date_text:
                continue
            for line in lines[start + 2:end]:
                if rotate.is_checked_line(line) and any(tag in line for tag in DAILY_TASK_TAGS):
                    return True
    except Exception as exc:
        print("警告: 日次の実施判定（docs/tasks.md）に失敗しました: %s" % exc, file=sys.stderr)
    return False


def _report_exists_on(reports_dir, date_text):
    """(b) reports/ に date_text の日次レポート（YYYY-MM-DD.md または YYYY-MM-DD-N.md）がある。
    weekly-・monthly- で始まるファイルは対象外。
    """
    try:
        names = os.listdir(reports_dir)
    except OSError:
        return False
    pattern = re.compile(r"^%s(?:-\d+)?\.md$" % re.escape(date_text))
    return any(pattern.match(name) for name in names)


def _post_commits_on(site_root, date_text, *options):
    """date_text（日本時間）のコミットが変更した src/content/posts/ のファイルを、コミットごとのリストで返す。
    options は git log へ足す引数。git が使えない・失敗した場合は None。
    """
    try:
        day = datetime.date.fromisoformat(date_text)
        next_day = day + datetime.timedelta(days=1)
        result = subprocess.run(
            ["git", "-C", site_root, "log",
             "--since=%s 00:00:00 +0900" % day.isoformat(),
             "--until=%s 00:00:00 +0900" % next_day.isoformat(),
             *options,
             "--format=commit %H", "--name-only", "--", "src/content/posts/"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15,
        )
    except Exception as exc:
        print("警告: 記事のコミットの確認（git log）に失敗しました: %s" % exc, file=sys.stderr)
        return None
    if result.returncode != 0:
        return None
    return [[line.strip() for line in block.split("\n")[1:] if line.strip()]
            for block in ("\n" + result.stdout).split("\ncommit ")[1:]]


def _post_commit_on(site_root, date_text):
    """(c) site の git log に、date_text（日本時間）のコミットで src/content/posts/ の紅茶の記事を変更したものがある。
    紅茶以外の飲みものの記事だけを変更したコミットは数えない（D-0364。飲みものが分からない記事は紅茶とみなす）。
    git が使えない・失敗した場合は False。
    """
    for paths in _post_commits_on(site_root, date_text) or []:
        # ファイル名の出ないコミット（取り込み）は、従来どおり数える
        if not paths or any(_is_tea_post(site_root, path) for path in paths):
            return True
    return False


def _is_tea_post(site_root, relpath):
    """紅茶（既定の飲みもの）の記事か。ファイルが無い・設定を読めないときは True（従来どおり数える）。"""
    try:
        front = drinks_lib.read_front(os.path.join(site_root, relpath))
        return front is None or drinks_lib.drink_slug(front) == drinks_lib.load_drinks()["default"]
    except Exception:
        return True


def daily_done_on(tasks_path, date_text, reports_dir=None, site_root=None):
    """date_text が「日次を実施した日」かを判定する（D-0275）。次のどれかが成り立てば True。
      (a) docs/tasks.md「## 今日」節の date マーカーが date_text で、その節に DAILY_TASK_TAGS の
          いずれかを含む完了行（- [x]）がある
      (b) reports/ に date_text の日次レポートがある
      (c) site の git log に、date_text（日本時間）のコミットで src/content/posts/ の紅茶の記事を変更したものがある
    (a) は「## 今日」節が rotate-today-tasks.py の掃除で消えると働かないため、(b)(c) で補う。
    読めない・どれも成り立たない場合は False（＝止めない側に倒す）。
    reports_dir・site_root は省略時にモジュール定数 REPORTS_DIR・SITE_ROOT を呼び出し時に読む。
    """
    reports_dir = REPORTS_DIR if reports_dir is None else reports_dir
    site_root = SITE_ROOT if site_root is None else site_root
    return (_tasks_show_daily_done(tasks_path, date_text)
            or _report_exists_on(reports_dir, date_text)
            or _post_commit_on(site_root, date_text))


ADVANCE_PIN_CARRYOVER_MARKER = "ADVANCE_PIN_CARRYOVER"


def _daily_report_lines(reports_dir, date_text):
    """date_text の日次レポート（YYYY-MM-DD.md・YYYY-MM-DD-N.md）の全行。読めなければ空。"""
    pattern = re.compile(r"^%s(?:-\d+)?\.md$" % re.escape(date_text))
    lines = []
    try:
        for name in sorted(n for n in os.listdir(reports_dir) if pattern.match(n)):
            with open(os.path.join(reports_dir, name), encoding="utf-8", errors="replace") as f:
                lines.extend(f.read().splitlines())
    except OSError:
        return []
    return lines


def _carryover_reported_on(reports_dir, date_text):
    """今日の日次レポートに、先行ピンの画像が作り直し上限に達して翌日へ持ち越した旨の行
    （行頭が ADVANCE_PIN_CARRYOVER）がある。あれば終了を止めない（rules/image-generation-flow.md 1-4節）。
    """
    return any(line.startswith(ADVANCE_PIN_CARRYOVER_MARKER)
               for line in _daily_report_lines(reports_dir, date_text))


def advance_pin_open_line(child_env):
    """今日が日次を実施した日で、先行ピンが未完了なら、その判定行を返す。それ以外は None（D-0275）。

    日次を実施していない日は check-advance-pin-today.py を起動しない。
    所要時間TSV（D-0136）の列は変えないため、キー"advance_pin"は TIMING_KEYS に含めない。
    """
    today = advance_pin_today()
    if not daily_done_on(TASKS_MD, today):
        return None
    if _carryover_reported_on(REPORTS_DIR, today):
        return None
    result, exc = run_child(
        "advance_pin", [sys.executable, ADVANCE_PIN_SCRIPT, "--date", today], 30, env=child_env
    )
    if result is None:
        print("警告: check-advance-pin-today.pyの実行中にエラーが発生しました: %s" % exc, file=sys.stderr)
        return None
    for line in (result.stdout or "").splitlines():
        if line.startswith(ADVANCE_PIN_OPEN_MARKERS):
            return line.strip()
    return None


def build_advance_pin_warning(open_line):
    """先行ピンが未完了であることの【警告】1行（止める・止めないの両方で使う）。"""
    return (
        "【警告】今日は日次を実施した日ですが、先行ピン（1件/日・D-0256）が未完了です: %s"
        % open_line
    )


def build_advance_pin_reason(open_line):
    """先行ピンの未完了をreason文字列へ組み立てる（D-0275）。未完了でなければ None。
    判定行（候補の slug か、未完了のピン番号と理由を含む）と手順の節番号を必ず入れる。
    """
    if not open_line:
        return None
    return (
        NO_RESUMMARY_PREFIX
        + build_advance_pin_warning(open_line) + "\n"
        "取るべき行動: %s の手順で、判定行の slug（ADVANCE_PIN_INCOMPLETE の場合は判定行のピン）の"
        "先行ピンを1件、--verify・quality-reviewer・post-pins-to-pinterest.py・"
        "post-pins-to-buffer.py まで終えてください。終えたら "
        "python site/scripts/check-advance-pin-today.py が ADVANCE_PIN_DONE を出すことを確認し、"
        "当日のreports/へ追記してください。候補が無い日の免除は、同スクリプトが "
        "ADVANCE_PIN_NONE を出した場合だけです（AIの判断で見送らない）。"
        % ADVANCE_PIN_RULE_SECTION
    )


def is_tea_scheduled_run(payload, date_text):
    """紅茶の予約実行（daily-routine）で、date_text に始まったセッションか。判定できなければ False。
    別の日に始まった日次の会話を後から続ける場合は対象外にする（開始時刻が読めないときは対象）。
    """
    if whisky_routine is None:
        return False
    if whisky_routine.session_task_name(payload) != whisky_routine.DAILY_TASK_NAME:
        return False
    path = payload.get("transcript_path")
    stamp = whisky_routine.transcript_task(path)[1] if path else None
    if not stamp:
        return True
    try:
        started = datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return True
    return started.astimezone(whisky_routine.JST).date().isoformat() == date_text


def _revise_next_row(tasks_path, date_text):
    """今月節から次に選ぶ行（MONTHLY_NEXT）が改修の行ならその行を、違えば None を返す。"""
    try:
        rotate = _load_rotate()
        line = rotate.monthly_next_line(rotate.read_text(tasks_path).split("\n"), today=date_text)
    except Exception as exc:
        print("警告: 今日の題材の行（docs/tasks.md）の確認に失敗しました: %s" % exc, file=sys.stderr)
        return None
    return line if REVISE_NEXT_RE.match(line) else None


def tea_article_done(site_root, date_text, tasks_path):
    """date_text の紅茶の記事がコミット済みか。新規記事を足したコミットがあるか、今日の題材が改修の行で
    その行に slug がある紅茶の記事を変更したコミットがあれば True。git が使えないときも True（止めない）。
    """
    added = _post_commits_on(site_root, date_text, "--diff-filter=A")
    if added is None:
        return True
    if any(_is_tea_post(site_root, path) for paths in added for path in paths):
        return True
    row = _revise_next_row(tasks_path, date_text)
    if not row:
        return False
    for paths in _post_commits_on(site_root, date_text) or []:
        for path in paths:
            slug = os.path.splitext(os.path.basename(path))[0]
            if (re.search(r"(?<![a-z0-9-])%s(?![a-z0-9-])" % re.escape(slug), row)
                    and _is_tea_post(site_root, path)):
                return True
    return False


def article_holds_state(tasks_path, ideas_path, log_path, site_root, date_text):
    """題材の保留と候補の残りを (通すか, 今日の保留の件数, 残りの候補の件数) で返す（D-0374）。"""
    rotate = _load_rotate()
    tasks, ideas = (rotate.read_text(path).split("\n") for path in (tasks_path, ideas_path))
    holds = rotate.count_holds_on(tasks, ideas, date_text, log_path)
    posts_dir = os.path.join(site_root, "src", "content", "posts")
    quota = rotate.category_quota_status(date_text, posts_dir)
    left = len(rotate.topic_state(tasks, ideas, date_text, bool(quota and quota["required"]), posts_dir)["rows"])
    return holds >= ARTICLE_HOLD_MIN or (left == 0 and holds >= 1), holds, left


def article_missing_on(payload, date_text):
    """紅茶の予約実行が、記事なし・題材の保留なしで終わろうとしていれば (今日の保留の件数, 残りの候補の件数) を返す
    （D-0369・D-0374）。そうでなければ None。検査自体の失敗でフックを落とさないため、例外は stderr へ出して None にする。
    """
    try:
        if not is_tea_scheduled_run(payload, date_text) or tea_article_done(SITE_ROOT, date_text, TASKS_MD):
            return None
        ok, holds, left = article_holds_state(TASKS_MD, IDEAS_MD, WEBFETCH_LOG, SITE_ROOT, date_text)
        return None if ok else (holds, left)
    except Exception as exc:
        print("警告: 記事の有無の確認に失敗しました: %s" % exc, file=sys.stderr)
        return None


def article_block_count(payload):
    """このセッションで、記事なしの検査が終了を止めた回数を会話記録から数える（D-0375）。
    数えるのは、Stopフックの差し戻し（isMeta の発言）のうち ARTICLE_STOP_MARKER を含むものだけ。
    読めないとき・差し戻し文が1つも無いときは None（2回目以降の終了なら必ず1つはあるため、数えられていない）。
    """
    found, feedbacks = set(), 0
    try:
        with open(payload.get("transcript_path") or "", encoding="utf-8", errors="replace") as f:
            for number, line in enumerate(f):
                if STOP_FEEDBACK_PREFIX not in line:
                    continue
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if entry.get("type") != "user" or not entry.get("isMeta"):
                    continue
                text = whisky_routine._message_text(entry)
                if text.startswith(STOP_FEEDBACK_PREFIX):
                    feedbacks += 1
                    if ARTICLE_STOP_MARKER in text:
                        found.add(entry.get("uuid") or number)
    except Exception as exc:
        print("警告: 終了を止めた回数を数えられませんでした: %s" % exc, file=sys.stderr)
        return None
    return len(found) if feedbacks else None


def build_article_reason(date_text, holds, left):
    """記事なしで終わろうとしていることをreason文字列へ組み立てる（D-0369・D-0374）。"""
    if left:
        next_step = ("2. 絞っても書けなければ、次のコマンドで理由をその題材の行に残し、出力された次の候補へ進む。"
                     "保留が%d件になるか、候補が尽きたら終えてよい\n" % ARTICLE_HOLD_MIN)
    else:
        next_step = ("2. 候補が1件も残っていない。researcher を起動して docs/ideas.md に題材を補充し、その題材で書く。"
                     "書けなければ次のコマンドで保留にする\n")
    return (
        NO_RESUMMARY_PREFIX
        + "【警告】紅茶の予約実行ですが、今日（%s）%s"
        "（今日の題材が [改修] の行なら、その改修の公開でも通ります。CTR改修だけの日は通りません）。"
        "今日の保留 %d件・残りの候補 %d件。\n"
        "取るべき行動:\n"
        "1. 出典が足りないときは、まず取れた出典の範囲に題材を絞って書き、公開まで終える。出典の基準は緩めない。"
        "1題材で読むページは%d件まで\n"
        "%s"
        "python site/scripts/rotate-today-tasks.py --hold <slugかM番号> --until <再開日> --url <今日読んだURL> --reason \"足りない点を1行\"\n"
        "3. 見送りの理由は、その題材の行にだけ書く。docs/status.md やレポートに、全体の決まりとして書かない\n"
        "審査などの返事待ちで止まった場合は、待って公開まで進める。"
        % (date_text, ARTICLE_STOP_MARKER, holds, left, ARTICLE_PAGES_MAX, next_step)
    )


def check_git_dirty(site_root):
    """site/リポジトリの未commit差分を検知する（D-0080）。
    記事ファイル・pin/hero画像ファイルの差分は正常な公開作業中の一時状態として除外する。
    検知できない場合（gitコマンド失敗等）はNoneを返し、何も警告しない。
    """
    try:
        result = subprocess.run(
            ["git", "-C", site_root, "status", "--porcelain"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
    except Exception:
        return None
    if result.returncode != 0:
        return None

    def _path_of(line):
        # porcelain短縮形式: "XY path" または "XY orig -> new"（リネーム）
        path = line[3:].strip().strip('"')
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        return path.replace("\\", "/")

    lines = [line for line in result.stdout.splitlines() if line.strip()]
    remaining = [
        line for line in lines if not _path_of(line).startswith(GIT_DIRTY_EXCLUDED_PREFIXES)
    ]
    if not remaining:
        return None
    return (
        NO_RESUMMARY_PREFIX +
        "【警告】site/リポジトリに未commitの変更があります（D-0080）。\n"
        "取るべき行動: 未commitの差分があることを（既に出力済みの）固定サマリーの【未決定事項】欄に相当する追記として記載し、"
        "オーナーへ報告してください。AIの自己判断でcommit・pushを行ってはなりません"
        "（未commit状態の差分は書きかけの作業や実験的な変更である可能性があり、"
        "内容を確認せず自動的に確定させることを防ぐためです）。\n"
        "対象:\n" + "\n".join(remaining)
    )


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")

    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        payload = {}

    child_env = dict(os.environ)
    child_env["PYTHONIOENCODING"] = "utf-8"

    is_whisky = bool(whisky_routine) and whisky_routine.session_task_name(payload) == whisky_routine.TASK_NAME

    if payload.get("stop_hook_active"):
        # 記事なしの検査以外は止めない（無限ループを避ける）。先行ピンが未完了なら【警告】を1行出す（D-0275）。
        open_line = None if is_whisky else advance_pin_open_line(child_env)
        warning = build_advance_pin_warning(open_line) if open_line else None
        if warning:
            print(warning, file=sys.stderr)
        # 記事なしのときだけ、止めた回数の合計が上限に達するまで止める。数えられないときは通す（D-0375）。
        today = advance_pin_today()
        missing = article_missing_on(payload, today)
        count = article_block_count(payload) if missing else None
        if count is not None and count < ARTICLE_BLOCK_MAX:
            block(build_article_reason(today, *missing), warning)
        elif warning:
            print(json.dumps({"systemMessage": warning}, ensure_ascii=False))
        sys.exit(0)

    reason_parts = []

    result, exc = run_child(
        "governance", [sys.executable, GOVERNANCE_SCRIPT], 30, env=child_env
    )
    if result is None:
        block("check-doc-governance.pyの実行中にエラーが発生しました: %s" % exc)
        write_timing_log()
        sys.exit(0)

    returncode, governance_out = result.returncode, result.stdout
    if is_whisky and "【警告】" in governance_out:
        governance_out = drop_tea_warnings(governance_out)
        if "【警告】" not in governance_out:
            returncode = 0
    reason_parts.append(build_governance_reason(returncode, governance_out))

    last_assistant_message = payload.get("last_assistant_message") or ""
    # 判定ロジック本体は has_summary_heading_in() に切り出し、
    # test-stop-hook-check.py から同じ関数を直接呼べるようにしてある（D-0081）。
    # 詳細は同関数のdocstring参照。
    has_summary_heading = has_summary_heading_in(last_assistant_message)
    has_token_output = TOKEN_OUTPUT_MARKER in last_assistant_message

    if has_summary_heading and not has_token_output:
        token_result, token_exc = run_child(
            "token",
            [sys.executable, TOKEN_USAGE_SCRIPT],
            30,
            env=child_env,
            cwd=PROJECT_ROOT,
        )
        if token_result is None:
            token_output = (
                "session-token-usage.pyの実行中にエラーが発生しました: %s" % token_exc
            )
        else:
            token_output = token_result.stdout.strip() or token_result.stderr.strip()
        reason_parts.append(build_token_reason(token_output))

    # 未commit差分の検知結果もreason_partsへ統合する（D-0082）。
    # 旧実装はここでprint()による平文出力を行っていたが、AIの会話コンテキストへ
    # 届く経路がなく機能しておらず、かつblock()のJSONと同一stdoutに平文が混在して
    # トークン追記機構のJSONパースを壊すリスクがあったため取りやめた。
    reason_parts.append(check_git_dirty(SITE_ROOT))

    # 教訓リストの記録漏れ検知（D-0163）。子プロセスはこの1本のみで、判定は
    # data/lessons-session.txt の読み比べだけの軽い処理である。
    # 所要時間TSV（D-0136）の列は既存4本のまま変えないため、_timingsのキー"lesson"は
    # TIMING_KEYSに含めず記録対象外とする（列構成を変えると過去行と食い違うため）。
    lesson_result, lesson_exc = run_child(
        "lesson", [sys.executable, RECORD_LESSON_SCRIPT, "check"], 15, env=child_env
    )
    reason_parts.append(build_lesson_reason(lesson_result, lesson_exc))

    # 記事なしで終わる紅茶の予約実行（D-0369・D-0374）。予約実行かの判定で対象外のセッションを外す。
    today = advance_pin_today()
    missing = article_missing_on(payload, today)
    if missing:
        reason_parts.append(build_article_reason(today, *missing))

    # 先行ピンの未完了（D-0275）。日次を実施した日だけ子プロセスを起動する。
    # ウイスキーの予約実行には求めない（D-0364）。
    reason_parts.append(build_advance_pin_reason(None if is_whisky else advance_pin_open_line(child_env)))

    # 索引生成・同期は block() より前に実行する（D-0142）。同期の失敗をreasonへ
    # 合流させるため、block()を呼ぶ時点で同期結果が確定している必要がある。
    # docs/script-index.md を再生成する。sync-to-gdrive.py より前に実行することで、
    # 同期対象へ追加した索引が同じセッションの最新状態で同期される。
    # 索引生成の失敗は従来どおりreasonへ載せず、stderrへの警告のみとする。
    index_result, index_exc = run_child(
        "script_index", [sys.executable, SCRIPT_INDEX_SCRIPT], 60, env=child_env
    )
    if index_result is None:
        print(
            "警告: generate-script-index.pyの実行中にエラーが発生しました: %s" % index_exc,
            file=sys.stderr,
        )
    elif index_result.returncode != 0:
        print(
            "警告: generate-script-index.pyが索引の生成失敗を報告しました。\n%s"
            % (index_result.stdout or index_result.stderr),
            file=sys.stderr,
        )

    sync_result, sync_exc = run_child(
        "gdrive_sync", [sys.executable, GDRIVE_SYNC_SCRIPT], 60, env=child_env
    )
    if sync_result is None:
        print(
            "警告: sync-to-gdrive.pyの実行中にエラーが発生しました: %s" % sync_exc,
            file=sys.stderr,
        )
    elif sync_result.returncode != 0:
        print(
            "警告: sync-to-gdrive.pyが同期失敗を報告しました。\n%s"
            % (sync_result.stdout or sync_result.stderr),
            file=sys.stderr,
        )

    # 上のstderr出力はログとして残したうえで、同じ検知結果をreasonへも合流させる（D-0142）。
    reason_parts.append(build_sync_reason(sync_result, sync_exc))

    # block()の呼び出しは1回のみ・出力されるJSONも1つのみ（D-0082）。
    reason = build_reason(*reason_parts)
    if reason:
        block(reason)

    # 記録のみ・検知や警告は行わない（D-0136）。失敗してもここで止まらない。
    write_timing_log()

    sys.exit(0)


if __name__ == "__main__":
    main()
