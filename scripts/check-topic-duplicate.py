"""公開済み記事との題材重複を機械的に検査する（D-0104）。

背景: docs/ideas.md の「一言メモ」欄が実態と乖離した進捗情報を持ったままになり、
それを根拠に公開済み記事と同じ題材で新規記事の執筆に着手する事故が発生した
（2026-08-11・silverweek-suitou-tea-tumbler-hikaku）。本スクリプトは ideas.md には
一切依存せず、site/src/content/posts/ 配下の実ファイルのみを正とし、候補の
slug・タイトルが既存の公開済み記事と重複・類似していないかを判定する。

使い方:
  python site/scripts/check-topic-duplicate.py --category <カテゴリ> [--peak YYYY-MM-DD] "<候補slugまたはタイトル>" ["<候補2>" ...]
  （--today YYYY-MM-DD は時期の判定の検証用。基準日を差し替える。通常は付けない）

判定:
  - 候補文字列が既存slugのいずれかと完全一致            -> DUPLICATE
  - 正規化後タイトルが既存タイトルのいずれかと完全一致    -> DUPLICATE
  - 正規化後タイトルの文字bigram Jaccard係数が既存タイトルの
    いずれかと0.6以上                                    -> SIMILAR
  - いずれにも該当しない                                  -> OK

正規化: Unicode NFKC正規化 -> 小文字化 -> 空白（半角・全角）と記号類
  （・ | ｜ （ ） ( ) 【 】 「 」 - ー 〜 ~）を除去

時期の判定（L119・D-0350）: --category が seasons・gift のときだけ、季節の山までの日数を
  publish-article.py の judge_publish_timing（28日・42日の値はそちらが正本）で判定する。
  山の日付は data/advance-pin-calendar.tsv に候補slugの行があればそれ、無ければ --peak。
  どちらも無ければ不合格。山まで28日未満（過ぎて28日未満も含む）= TIMING_NG、
  28〜41日 = 警告つきで合格、42日以上 = 合格。それ以外のカテゴリは時期の判定をしない。
  台帳に peaks が「-」（通年）の行があり --peak も無い記事は、山が無いものとして時期の判定をしない。

終了コード: DUPLICATE または TIMING_NG が1件でもあれば2、それ以外（SIMILAR/OK混在含む）は0。
  引数の誤り（--category 無し・カテゴリ不正・--peak の形式不正）は1。
判定材料（記事・ideas.md等）は一切書き換えない。実行の事実だけを
data/lessons-session.txt（D-0163）と data/production-handoff/（D-0235）へ記録する。
"""

import argparse
import datetime
import importlib.util
import os
import re
import subprocess
import sys
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
POSTS_DIR = os.path.join(ROOT, "site", "src", "content", "posts")

STRIP_CHARS_RE = re.compile(
    r"[\s　・|｜（）()【】「」\-ー〜~]+"
)


def normalize(text):
    """NFKC正規化 -> 小文字化 -> 空白/記号除去"""
    if text is None:
        return ""
    t = unicodedata.normalize("NFKC", text)
    t = t.lower()
    t = STRIP_CHARS_RE.sub("", t)
    return t


def char_bigrams(text):
    if len(text) < 2:
        return {text} if text else set()
    return {text[i:i + 2] for i in range(len(text) - 1)}


def jaccard(a, b):
    set_a = char_bigrams(a)
    set_b = char_bigrams(b)
    if not set_a and not set_b:
        return 1.0
    if not set_a or not set_b:
        return 0.0
    inter = len(set_a & set_b)
    union = len(set_a | set_b)
    return inter / union if union else 0.0


def split_frontmatter(text):
    m = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    if not m:
        return {}
    fm_text = m.group(1)
    data = {}
    for line in fm_text.splitlines():
        m2 = re.match(r"^([A-Za-z_][A-Za-z0-9_]*):\s*(.*)$", line)
        if m2:
            key = m2.group(1)
            val = m2.group(2).strip()
            # クオート除去（簡易）
            if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
                val = val[1:-1]
            data[key] = val
    return data


def load_existing_posts():
    """(slug, title, norm_title) のリストを返す"""
    posts = []
    if not os.path.isdir(POSTS_DIR):
        return posts
    for fname in sorted(os.listdir(POSTS_DIR)):
        if not fname.endswith(".md"):
            continue
        slug = fname[:-3]
        path = os.path.join(POSTS_DIR, fname)
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
        except OSError:
            continue
        fm = split_frontmatter(text)
        title = fm.get("title", "")
        posts.append((slug, title, normalize(title)))
    return posts


def judge_candidate(candidate, posts):
    """候補1件を判定し、(level, message_lines) を返す。level: DUPLICATE/SIMILAR/OK"""
    norm_candidate = normalize(candidate)
    lines = []

    # slug完全一致
    for slug, title, norm_title in posts:
        if candidate == slug:
            lines.append(
                f"DUPLICATE: {candidate} → 既存記事 {slug}「{title}」（slug完全一致）"
            )
            return "DUPLICATE", lines

    # タイトル完全一致
    for slug, title, norm_title in posts:
        if norm_candidate and norm_candidate == norm_title:
            lines.append(
                f"DUPLICATE: {candidate} → 既存記事 {slug}「{title}」（タイトル完全一致）"
            )
            return "DUPLICATE", lines

    # 類似度判定
    best_slug = None
    best_title = None
    best_score = 0.0
    for slug, title, norm_title in posts:
        if not norm_candidate or not norm_title:
            continue
        score = jaccard(norm_candidate, norm_title)
        if score > best_score:
            best_score = score
            best_slug = slug
            best_title = title

    if best_score >= 0.6:
        lines.append(
            f"SIMILAR: {candidate} → 既存記事 {best_slug}「{best_title}」"
            f"（タイトル類似度Jaccard={best_score:.2f}）"
        )
        return "SIMILAR", lines

    lines.append(f"OK: {candidate}")
    return "OK", lines


SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
TIMING_CATEGORIES = ("seasons", "gift")
RE_DATE_ARG = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _load_script(filename, name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(SCRIPTS_DIR, filename))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def judge_topic_timing(category, candidates, peak_text, today):
    """seasons・gift の題材の時期を判定する（L119）。戻り値: (ok, 表示する行のリスト)。
    山の日付は台帳に候補の行があればそれ、無ければ peak_text（YYYY-MM-DD）。
    28日・42日の値と判定は publish-article.py の judge_publish_timing を使う（値を複製しない）。
    読み込み・判定に失敗したときは通さない。today は date。
    """
    if category not in TIMING_CATEGORIES:
        return True, ["TIMING_SKIP: category=%s は時期の判定なし" % category]
    try:
        pa = _load_script("publish-article.py", "publish_article")
        cal_module = _load_script("check-advance-pin-today.py", "check_advance_pin_today")
        calendar, _problems = cal_module.load_calendar()
        entry = next((calendar[c] for c in candidates if c in calendar), None)
        peaks = None
        source = ""
        if entry is not None and entry["peaks"]:
            peaks, source = list(entry["peaks"]), "台帳 advance-pin-calendar.tsv"
        elif peak_text:
            d = datetime.datetime.strptime(peak_text, "%Y-%m-%d").date()
            peaks, source = [(d.month, d.day)], "--peak"
        elif entry is not None:
            return True, ["TIMING_SKIP: 台帳で山が無い（通年）の記事のため時期の判定なし"]
        if peaks is None:
            return False, ["TIMING_NG: 山の日付が分かりません。山の日付を --peak で渡してください（例: --peak 2026-12-25）"]
        verdict, days, peak = pa.judge_publish_timing(peaks, today)
    except Exception as e:  # noqa: BLE001
        return False, ["TIMING_NG: 時期の判定に失敗しました（%s）" % e]
    label = ("山 %s まで%d日" % (peak.strftime("%m-%d"), days)) if days >= 0 else (
        "山 %s を%d日過ぎています" % (peak.strftime("%m-%d"), -days))
    if verdict == "ng":
        return False, ["TIMING_NG: %s（山の前後%d日未満の題材は選ばない・山の出所: %s）"
                       % (label, pa.TIMING_NG_DAYS, source),
                       "  → 別の題材を選ぶ（山まで%d日以上の題材）" % pa.TIMING_NG_DAYS]
    if verdict == "warn":
        return True, ["TIMING_OK: %s（山の出所: %s）" % (label, source),
                      "【警告】山まで%d〜%d日です。標準は6〜8週前（%d日以上）。公開が遅れると先行ピンの期間が短くなります"
                      % (pa.TIMING_NG_DAYS, pa.TIMING_WARN_DAYS - 1, pa.TIMING_WARN_DAYS)]
    return True, ["TIMING_OK: %s（山の出所: %s）" % (label, source)]


def parse_args(argv):
    """引数を読む。誤りは終了コード1（2は DUPLICATE と同じ「不合格」のため使わない）。"""
    class _Parser(argparse.ArgumentParser):
        def error(self, message):
            print("エラー: %s" % message, file=sys.stderr)
            print(__doc__)
            sys.exit(1)

    parser = _Parser(add_help=False)
    # カテゴリの一覧の正本は categories.ts（読み取りは check-article-portability.py を再利用する・D-0358）
    categories = _load_script("check-article-portability.py", "check_article_portability").load_category_slugs()
    if not categories:
        parser.error("categories.ts から CATEGORY_SLUGS を読み取れませんでした")
    parser.add_argument("--category", required=True, choices=categories)
    parser.add_argument("--peak", default=None)
    parser.add_argument("--today", default=None)
    parser.add_argument("candidates", nargs="+")
    args = parser.parse_args(argv)
    for name in ("peak", "today"):
        value = getattr(args, name)
        if value is not None and not RE_DATE_ARG.match(value):
            parser.error("--%s には YYYY-MM-DD を指定してください" % name)
    return args


MARKER_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "record-lesson.py")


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


def record_production_step(kind, **fields):
    """production runのstep記録（D-0235）。判定そのものには影響しない。
    記録の失敗で本来の処理を止めないため、例外はすべて握りつぶす。"""
    try:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "production-run.py")
        spec = importlib.util.spec_from_file_location("production_run", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.record_step(kind, **fields)
    except Exception:
        pass


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    # 日次フロー実行の記録（D-0163）。判定・公開処理そのものには影響しない。
    mark_daily_session()

    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    args = parse_args(sys.argv[1:])
    candidates = args.candidates
    posts = load_existing_posts()

    levels = []
    for candidate in candidates:
        level, lines = judge_candidate(candidate, posts)
        levels.append(level)
        for line in lines:
            print(line)

    today = (datetime.datetime.strptime(args.today, "%Y-%m-%d").date() if args.today
             else datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).date())
    timing_ok, timing_lines = judge_topic_timing(args.category, candidates, args.peak, today)
    for line in timing_lines:
        print(line)

    if "DUPLICATE" in levels:
        overall = "DUPLICATE"
    elif not timing_ok:
        overall = "TIMING_NG"
    elif "SIMILAR" in levels:
        overall = "SIMILAR"
    else:
        overall = "OK"

    print(f"RESULT: {overall}")
    record_production_step("topic_check", slug=candidates[0], result=overall)
    sys.exit(2 if overall in ("DUPLICATE", "TIMING_NG") else 0)


if __name__ == "__main__":
    main()
