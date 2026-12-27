# -*- coding: utf-8 -*-
r"""ウイスキーの予約実行（whisky-routine）の開始判定と、題材の完了の印（D-0364）。

手順は rules/whisky-routine.md。フック（stop-hook-check.py・session-start-check.py）も、
今のセッションがどの予約実行かを知るために、このファイルの session_task_name() を import して使う。

使い方:
  python site/scripts/whisky_routine.py start
  python site/scripts/whisky_routine.py start --wait            約10分待ってから判定する（Bash の timeout は 600000）
  python site/scripts/whisky_routine.py start --skip-products   商品3点必須の題材を飛ばす（リンク作成ページを使えない日）
  python site/scripts/whisky_routine.py done <slug>             公開した題材に完了の印を付ける
  検証用: --today YYYY-MM-DD ／ --ideas-file ／ --posts-dir ／ --sessions-dir ／ --transcripts-dir

start の判定（上から順。終了コードはどれも 0）:
  1. 開始日 START_DATE より前                    → WHISKY_SKIP
  2. 未完了の題材が無い                          → WHISKY_SKIP（試験の12本が完了）
  3. 今日すでにウイスキーの記事を公開している    → WHISKY_SKIP
  4. 紅茶の日次（daily-routine）が作業中         → WHISKY_WAIT（このときだけ --wait で見直す）
  5. それ以外                                    → WHISKY_RUN（未完了の先頭の題材1件）
  公開期限を過ぎた題材は、公開前チェックが止めるため飛ばす（未完了のまま残し、飛ばしたことを1行出す）。

紅茶の日次が「作業中」とみなす条件（daily_working()）:
  ~/.claude/sessions/<pid>.json に、プロセスが生きている daily-routine のセッションがあり、
  status が idle 以外か、最後の動きから QUIET_MINUTES 分たっていない（審査の返事待ちなどで一時的に
  idle になるため）。プロセスが無ければ、正常終了でも失敗でも「終わった」とみなす。
  この記録を読めないときは、会話記録の最後の動きだけで判定する。
  今日の日次がまだ始まっていないときは、GRACE_SECONDS 秒待って見直す（アプリを遅れて起動した日に、
  日次とウイスキーが続けて始まることがあるため）。
"""

import argparse
import ctypes
import datetime
import glob
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drinks_lib  # noqa: E402

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.dirname(SCRIPT_DIR)
ROOT = os.path.dirname(SITE)
IDEAS_MD = os.path.join(ROOT, "docs", "ideas-whisky.md")
POSTS_DIR = os.path.join(SITE, "src", "content", "posts")
DRAFTS_DIR = os.path.join(ROOT, "output", "articles")

TASK_NAME = "whisky-routine"
DAILY_TASK_NAME = "daily-routine"
DRINK = "whisky"
START_DATE = "2027-01-04"
TOTAL = 12

QUIET_MINUTES = 10
WAIT_SECONDS = 580  # Bash の上限（600秒）に収める
GRACE_SECONDS = 60

JST = datetime.timezone(datetime.timedelta(hours=9))
CLAUDE_HOME = os.path.join(os.path.expanduser("~"), ".claude")
SESSIONS_DIR = os.path.join(CLAUDE_HOME, "sessions")
TRANSCRIPTS_DIR = os.path.join(CLAUDE_HOME, "projects", re.sub(r"[^A-Za-z0-9]", "-", ROOT))

STOCK_HEADING = "## ストック"
USED_HEADING = "## 使用済み・見送り"
SLUG_RE = re.compile(r"slug(?:案| は)\s*([a-z0-9]+(?:-[a-z0-9]+)*)")
DEADLINE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})\s*までに公開")
PRODUCTS_MARK = "商品3点必須"
TASK_TAG_RE = re.compile(r'\s*<scheduled-task name="([^"]+)"')


# --- どの予約実行のセッションか ------------------------------------------------

def _message_text(entry):
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(x.get("text") or "" for x in content if isinstance(x, dict) and x.get("type") == "text")
    return ""


def transcript_task(path, max_lines=60):
    """会話記録の最初の発言が予約実行のものなら (予約名, 開始時刻)。違う・読めないときは (None, None)。"""
    try:
        with open(path, encoding="utf-8") as f:
            for i, line in enumerate(f):
                if i >= max_lines:
                    break
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if d.get("type") == "queue-operation" and d.get("operation") == "enqueue":
                    text = d.get("content") if isinstance(d.get("content"), str) else ""
                elif d.get("type") == "user" and not d.get("isMeta"):
                    text = _message_text(d)
                else:
                    continue
                m = TASK_TAG_RE.match(text)
                return (m.group(1), d.get("timestamp")) if m else (None, None)
    except OSError:
        pass
    return None, None


def host_task(host_session_id):
    """デスクトップアプリのセッション記録から予約名を返す。予約実行でない・読めないときは None。"""
    if not host_session_id or not re.match(r"^[A-Za-z0-9_-]+$", host_session_id):
        return None
    tail = os.path.join("claude-code-sessions", "*", "*", host_session_id + ".json")
    bases = [os.path.join(os.environ.get("LOCALAPPDATA") or "", "Claude-Data", "*"),
             os.path.join(os.environ.get("APPDATA") or "", "Claude")]
    for base in bases:
        for path in glob.glob(os.path.join(base, tail)):
            try:
                with open(path, encoding="utf-8") as f:
                    return json.load(f).get("scheduledTaskId")
            except (OSError, ValueError):
                continue
    return None


def session_task_name(payload=None):
    """今のセッションの予約名（ふつうのセッションは None）。フックから使う。例外は出さない。

    会話記録を先に見る。SessionStart の時点では最初の発言がまだ書かれていないため（2026-12-27 実測）、
    そのときはアプリのセッション記録（環境変数 CLAUDE_CODE_HOST_SESSION_ID）で判定する。
    """
    try:
        path = (payload or {}).get("transcript_path")
        name = transcript_task(path)[0] if path else None
        return name or host_task(os.environ.get("CLAUDE_CODE_HOST_SESSION_ID"))
    except Exception:
        return None


# --- 紅茶の日次が作業中か ------------------------------------------------------

def process_alive(pid, proc_start=None):
    """pid のプロセスが生きていて、起動時刻が proc_start（FILETIME の文字列）と同じか。分からないときは True。"""
    if os.name != "nt":
        return True
    try:
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.restype = ctypes.c_void_p
        handle = k.OpenProcess(0x1000, False, int(pid))
        if not handle:
            return ctypes.get_last_error() == 5  # アクセス拒否＝存在する
        handle = ctypes.c_void_p(handle)
        try:
            code = ctypes.c_ulong()
            if k.GetExitCodeProcess(handle, ctypes.byref(code)) and code.value != 259:
                return False
            times = [ctypes.c_ulonglong() for _ in range(4)]
            if proc_start and k.GetProcessTimes(handle, *[ctypes.byref(t) for t in times]):
                return abs(times[0].value - int(proc_start)) < 20000000  # 2秒
            return True
        finally:
            k.CloseHandle(handle)
    except Exception:
        return True


def last_activity(transcript):
    """会話記録の最後の時刻（epoch 秒）。サブエージェントの記録も見る。無ければ 0。"""
    latest = 0.0
    try:
        with open(transcript, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 400000))
            lines = f.read().decode("utf-8", "replace").splitlines()
        for line in reversed(lines):
            try:
                stamp = json.loads(line).get("timestamp")
                latest = datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
                break
            except (ValueError, AttributeError, TypeError):
                continue
        else:
            latest = os.path.getmtime(transcript)
    except OSError:
        return 0.0
    for path in glob.glob(os.path.join(os.path.splitext(transcript)[0], "subagents", "*.jsonl")):
        try:
            latest = max(latest, os.path.getmtime(path))
        except OSError:
            pass
    return latest


def read_sessions(sessions_dir):
    """動いているセッションの記録（pid・sessionId・status を持つもの）。"""
    rows = []
    for path in glob.glob(os.path.join(sessions_dir, "*.json")):
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(d, dict) and d.get("pid") and d.get("sessionId") and d.get("status"):
            rows.append(d)
    return rows


def daily_working(sessions_dir=SESSIONS_DIR, transcripts_dir=TRANSCRIPTS_DIR, now=None, task=DAILY_TASK_NAME):
    """予約実行 task が作業中なら理由の1行、そうでなければ None。"""
    now = time.time() if now is None else now
    sessions = read_sessions(sessions_dir)
    for d in sessions:
        transcript = os.path.join(transcripts_dir, "%s.jsonl" % d["sessionId"])
        name = transcript_task(transcript)[0] or host_task(d.get("hostSessionId"))
        if name != task or not process_alive(d["pid"], d.get("procStart")):
            continue
        if d["status"] != "idle":
            return "%s のセッションが作業中（status: %s）" % (task, d["status"])
        quiet = (now - last_activity(transcript)) / 60
        if quiet < QUIET_MINUTES:
            return "%s のセッションの最後の動きから%d分" % (task, max(0, quiet))
    if sessions:
        return None
    # セッションの記録を読めない（アプリの更新で形が変わったなど）→ 会話記録だけで判定する
    for path in glob.glob(os.path.join(transcripts_dir, "*.jsonl")):
        if now - os.path.getmtime(path) < QUIET_MINUTES * 60 and transcript_task(path)[0] == task:
            quiet = (now - last_activity(path)) / 60
            if quiet < QUIET_MINUTES:
                return "%s の会話記録の最後の動きから%d分（セッションの記録は読めない）" % (task, max(0, quiet))
    return None


def daily_started_on(today, transcripts_dir=TRANSCRIPTS_DIR):
    """today（日本時間）に始まった紅茶の日次の会話記録があるか。"""
    for path in glob.glob(os.path.join(transcripts_dir, "*.jsonl")):
        if datetime.datetime.fromtimestamp(os.path.getmtime(path), JST).date().isoformat() < today:
            continue
        name, stamp = transcript_task(path)
        if name == DAILY_TASK_NAME and stamp:
            started = datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(JST)
            if started.date().isoformat() == today:
                return True
    return False


# --- 題材と公開済みの記事 ------------------------------------------------------

def read_ideas(path=IDEAS_MD):
    """未完了の題材を上から順に返す。"""
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    themes = []
    for line in lines:
        if not line.startswith("- [ ] "):
            continue
        parts = [p.strip() for p in line[len("- [ ] "):].split(" | ")]
        slug, deadline = SLUG_RE.search(line), DEADLINE_RE.search(line)
        themes.append({
            "title": parts[0],
            "category": parts[1] if len(parts) > 1 else "",
            "note": parts[4] if len(parts) > 4 else "",
            "slug": slug.group(1) if slug else None,
            "deadline": deadline.group(1) if deadline else None,
            "products": PRODUCTS_MARK in line,
        })
    return themes


def front(path):
    return drinks_lib.read_front(path) or {}


def git_added_posts(today):
    """today（日本時間）の commit で新しく足された記事のファイル名。git が使えなければ空。"""
    next_day = (datetime.date.fromisoformat(today) + datetime.timedelta(days=1)).isoformat()
    try:
        r = subprocess.run(
            ["git", "-C", SITE, "log", "--diff-filter=A", "--since=%s 00:00:00 +0900" % today,
             "--until=%s 00:00:00 +0900" % next_day, "--name-only", "--format=", "--", "src/content/posts/"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
    except (OSError, subprocess.SubprocessError):
        return set()
    return {os.path.basename(x) for x in r.stdout.split("\n") if x.strip()}


def published_on(today, posts_dir=POSTS_DIR, added=None):
    """today に公開したウイスキーの記事の slug（frontmatter の date か、記事を足した commit の日付で見る）。"""
    added = git_added_posts(today) if added is None else added
    found = []
    for path in sorted(glob.glob(os.path.join(posts_dir, "*.md"))):
        fm = front(path)
        if fm.get("drink") != DRINK or fm.get("status") != "published":
            continue
        if str(fm.get("date") or "")[:10] == today or os.path.basename(path) in added:
            found.append(os.path.splitext(os.path.basename(path))[0])
    return found


# --- 判定 ----------------------------------------------------------------------

def decide(today, themes, published_today, working, skip_products=False):
    """表示する行のリストを返す。1行目の先頭が WHISKY_RUN・WHISKY_WAIT・WHISKY_SKIP。"""
    if today < START_DATE:
        return ["WHISKY_SKIP 開始日前（開始日 %s・今日 %s）" % (START_DATE, today)]
    if not themes:
        return ["WHISKY_SKIP 試験の%d本が完了（未完了の題材なし）" % TOTAL]
    if published_today:
        return ["WHISKY_SKIP 今日すでにウイスキーの記事を公開している（%s）" % "・".join(published_today)]
    if working:
        return ["WHISKY_WAIT 紅茶の日次が作業中（%s）" % working]

    skipped, chosen = [], None
    for t in themes:
        if t["deadline"] and t["deadline"] < today:
            skipped.append("飛ばした題材: %s（公開期限 %s を過ぎた。未完了のまま残す）" % (t["title"], t["deadline"]))
        elif skip_products and t["products"]:
            skipped.append("飛ばした題材: %s（商品3点必須。未完了のまま残す）" % t["title"])
        else:
            chosen = t
            break
    if chosen is None:
        return ["WHISKY_SKIP 今日書ける題材が無い（未完了%d本）" % len(themes)] + skipped
    lines = ["WHISKY_RUN %s" % chosen["title"],
             "slug: %s ／ category: %s ／ drink: %s" % (chosen["slug"], chosen["category"], DRINK)]
    if chosen["note"]:
        lines.append("補足: %s" % chosen["note"])
    if chosen["deadline"]:
        days = (datetime.date.fromisoformat(chosen["deadline"]) - datetime.date.fromisoformat(today)).days
        lines.append("公開期限: %s（今日を除いてあと%d日）" % (chosen["deadline"], days))
    if chosen["slug"] and os.path.isfile(os.path.join(DRAFTS_DIR, chosen["slug"] + ".md")):
        lines.append("下書きあり: output/articles/%s.md（前の回の続きから始める）" % chosen["slug"])
    return lines + skipped


def cmd_start(args):
    if args.wait:
        time.sleep(WAIT_SECONDS)
    today = args.today or datetime.datetime.now(JST).date().isoformat()
    datetime.date.fromisoformat(today)  # 形式の誤りはここで止める

    def judge():
        # 開始日前は、ほかの判定の材料を読まない
        if today < START_DATE:
            return decide(today, [], [], None)
        return decide(today, read_ideas(args.ideas_file), published_on(today, args.posts_dir),
                      daily_working(args.sessions_dir, args.transcripts_dir), args.skip_products)

    lines = judge()
    if (lines[0].startswith("WHISKY_RUN") and not args.wait and not args.today
            and not daily_started_on(today, args.transcripts_dir)):
        time.sleep(GRACE_SECONDS)
        lines = judge()
    print("\n".join(lines))
    return 0


def mark_done(text, slug):
    """題材の行を [x] にして「使用済み」の末尾へ移した本文を返す。見つからなければ None。"""
    lines = text.split("\n")
    hit = [i for i, x in enumerate(lines)
           if x.startswith("- [ ] ") and SLUG_RE.search(x) and SLUG_RE.search(x).group(1) == slug]
    if len(hit) != 1 or USED_HEADING not in lines:
        return None
    row = "- [x] " + lines.pop(hit[0])[len("- [ ] "):]
    end = lines.index(USED_HEADING) + 1
    while end < len(lines) and lines[end].strip():
        end += 1
    lines.insert(end, row)
    return "\n".join(lines)


def cmd_done(args):
    fm = front(os.path.join(args.posts_dir, args.slug + ".md"))
    if fm.get("status") != "published" or fm.get("drink") != DRINK:
        print("エラー: %s は公開中のウイスキーの記事ではないため、印を付けません" % args.slug)
        return 1
    with open(args.ideas_file, encoding="utf-8", newline="") as f:
        raw = f.read()
    new = mark_done(raw.replace("\r\n", "\n"), args.slug)
    if new is None:
        print("エラー: 未完了の題材に slug %s の行がありません（印を付け済みか、slug が台帳と違う）" % args.slug)
        return 1
    with open(args.ideas_file, "w", encoding="utf-8", newline="") as f:
        f.write(new.replace("\n", "\r\n") if "\r\n" in raw else new)
    print("完了の印を付けました: %s（残り%d本）" % (args.slug, len(read_ideas(args.ideas_file))))
    return 0


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="ウイスキーの予約実行の開始判定と完了の印")
    sub = parser.add_subparsers(dest="command", required=True)
    start = sub.add_parser("start")
    start.add_argument("--wait", action="store_true")
    start.add_argument("--skip-products", action="store_true")
    start.add_argument("--today")
    start.add_argument("--sessions-dir", default=SESSIONS_DIR)
    start.add_argument("--transcripts-dir", default=TRANSCRIPTS_DIR)
    done = sub.add_parser("done")
    done.add_argument("slug")
    for p in (start, done):
        p.add_argument("--ideas-file", default=IDEAS_MD)
        p.add_argument("--posts-dir", default=POSTS_DIR)
    args = parser.parse_args()
    return cmd_start(args) if args.command == "start" else cmd_done(args)


if __name__ == "__main__":
    sys.exit(main())
