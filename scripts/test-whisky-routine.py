# -*- coding: utf-8 -*-
r"""whisky_routine.py（ウイスキーの予約実行の開始判定・完了の印）と、フック側の切り分けのテスト（D-0364）。

一時フォルダのダミーだけを使い、実際の台帳・記事・会話記録は書き換えない。
"""
import contextlib
import datetime
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import time

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
import whisky_routine as w  # noqa: E402

SCRIPT = os.path.join(SCRIPT_DIR, "whisky_routine.py")
DEAD_PID = 999999
IDEAS = """# 見本
## ストック
- [ ] 贈る題材 | gift | 記事 | 季節/収益 | 2027-01-17 までに公開。商品3点必須。登録した slug は theme-gift | 2026-12-27
- [ ] 種類の題材 | whisky-types | 比較 | 検索 | slug案 theme-types | 2026-12-27
- [ ] グラスの題材 | whisky-glass | 比較 | 検索 | 商品3点必須。slug案 theme-glass | 2026-12-27

## 使用済み・見送り
- [x] 済んだ題材 | whisky-types | 記事 | 検索 | slug案 theme-used | 2026-12-27
"""

results = []


def check(name, ok, detail=""):
    results.append(ok)
    print("[%s] %s%s" % ("OK" if ok else "NG", name, "" if ok else " — %s" % detail))


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    return path


def load(filename):
    spec = importlib.util.spec_from_file_location(filename.replace("-", "_")[:-3], os.path.join(SCRIPT_DIR, filename))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def transcript(folder, sid, first, minutes_ago):
    """最初の発言が first で、最後の動きが minutes_ago 分前の会話記録を作る。"""
    at = time.time() - minutes_ago * 60
    stamp = datetime.datetime.fromtimestamp(at, datetime.timezone.utc).isoformat().replace("+00:00", "Z")
    rows = [{"type": "queue-operation", "operation": "enqueue", "timestamp": stamp, "content": first},
            {"type": "user", "timestamp": stamp, "message": {"role": "user", "content": first}},
            {"type": "last-prompt"}]
    path = write(os.path.join(folder, sid + ".jsonl"), "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
    os.utime(path, (at, at))
    return path


def scheduled(name):
    return '<scheduled-task name="%s" file="C:\\x\\SKILL.md">\n本文' % name


def session(folder, sid, pid, status):
    write(os.path.join(folder, "%s.json" % sid), json.dumps({"pid": pid, "sessionId": sid, "status": status}))


def test_decide(tmp):
    themes = w.read_ideas(write(os.path.join(tmp, "ideas.md"), IDEAS))
    check("題材は未完了の3件", [t["slug"] for t in themes] == ["theme-gift", "theme-types", "theme-glass"], themes)

    def first(*a, **k):
        return w.decide(*a, **k)[0]
    check("開始日前 → 実行しない", first("2027-01-03", themes, [], None).startswith("WHISKY_SKIP 開始日前"))
    check("開始日前は、完了・作業中より先に判定する", first("2027-01-03", [], ["x"], "作業中").startswith("WHISKY_SKIP 開始日前"))
    check("題材なし → 試験の12本が完了", "試験の12本が完了" in first("2027-02-01", [], [], "作業中"))
    check("今日公開済み → 実行しない（作業中より先）", first("2027-01-04", themes, ["a"], "作業中").startswith("WHISKY_SKIP 今日すでに"))
    check("紅茶の日次が作業中 → WHISKY_WAIT", first("2027-01-04", themes, [], "作業中").startswith("WHISKY_WAIT"))
    lines = w.decide("2027-01-04", themes, [], None)
    check("開始日 → 先頭の題材", lines[0] == "WHISKY_RUN 贈る題材", lines)
    check("期限までの日数が出る", any("あと13日" in x for x in lines), lines)
    check("期限当日は書ける", first("2027-01-17", themes, [], None) == "WHISKY_RUN 贈る題材")
    lines = w.decide("2027-01-18", themes, [], None)
    check("期限を過ぎた題材は飛ばす", lines[0] == "WHISKY_RUN 種類の題材" and any("2027-01-17 を過ぎた" in x for x in lines), lines)
    check("--skip-products は商品3点必須だけを飛ばす", first("2027-01-04", themes, [], None, True) == "WHISKY_RUN 種類の題材")
    check("書ける題材が無い → 実行しない", first("2027-01-18", themes[:1], [], None).startswith("WHISKY_SKIP 今日書ける題材が無い"))


def test_daily_working(tmp):
    cases = [
        # 説明, 予約名（None はふつうの会話）, pid, status, 最後の動き（分前）, 作業中か
        ("日次・busy", "daily-routine", os.getpid(), "busy", 30, True),
        ("日次・idle・3分前（審査の返事待ち）", "daily-routine", os.getpid(), "idle", 3, True),
        ("日次・idle・30分前（終わっている）", "daily-routine", os.getpid(), "idle", 30, False),
        ("日次・プロセスが無い（失敗して終わった）", "daily-routine", DEAD_PID, "busy", 1, False),
        ("ほかの予約実行・busy", "whisky-routine", os.getpid(), "busy", 1, False),
        ("ふつうの会話・busy", None, os.getpid(), "busy", 1, False),
    ]
    for i, (name, task, pid, status, ago, expected) in enumerate(cases):
        sessions, logs = os.path.join(tmp, "s%d" % i), os.path.join(tmp, "t%d" % i)
        transcript(logs, "sid", scheduled(task) if task else "daily-routine の件です", ago)
        session(sessions, "sid", pid, status)
        got = w.daily_working(sessions, logs)
        check("作業中の判定: %s → %s" % (name, expected), bool(got) is expected, got)
    empty = os.path.join(tmp, "none")
    for ago, expected in ((3, True), (30, False)):
        logs = os.path.join(tmp, "f%d" % ago)
        transcript(logs, "sid", scheduled("daily-routine"), ago)
        check("セッションの記録が読めないとき・%d分前 → %s" % (ago, expected), bool(w.daily_working(empty, logs)) is expected)
    today = datetime.datetime.now(w.JST).date().isoformat()
    logs = os.path.join(tmp, "started")
    transcript(logs, "sid", scheduled("daily-routine"), 0)
    check("今日の日次が始まっている", w.daily_started_on(today, logs))
    check("始まっていない日", not w.daily_started_on("2099-01-01", logs))


def test_cli(tmp):
    posts, sessions, logs = (os.path.join(tmp, x) for x in ("posts", "cli_s", "cli_t"))
    ideas = write(os.path.join(tmp, "cli-ideas.md"), IDEAS)
    article = "---\ntitle: x\ndate: %s\nstatus: %s\ndrink: whisky\n---\n本文\n"
    write(os.path.join(posts, "theme-gift.md"), article % ("2027-01-04", "draft"))

    def run(*args):
        r = subprocess.run([sys.executable, SCRIPT] + list(args) + ["--ideas-file", ideas, "--posts-dir", posts],
                           capture_output=True, text=True, encoding="utf-8", timeout=30)
        return r.returncode, r.stdout

    start = ("start", "--today", "2027-01-04", "--sessions-dir", sessions, "--transcripts-dir", logs)
    check("CLI: 開始日 → 実行する", run(*start)[1].startswith("WHISKY_RUN 贈る題材"))
    transcript(logs, "sid", scheduled("daily-routine"), 0)
    session(sessions, "sid", os.getpid(), "busy")
    check("CLI: 日次が作業中 → 待つ", run(*start)[1].startswith("WHISKY_WAIT"))
    session(sessions, "sid", DEAD_PID, "busy")
    check("CLI: 日次が落ちた → 実行する", run(*start)[1].startswith("WHISKY_RUN"))
    code, out = run("done", "theme-gift")
    check("done: 下書きには印を付けない", code == 1 and open(ideas, encoding="utf-8").read() == IDEAS, out)
    write(os.path.join(posts, "theme-gift.md"), article % ("2027-01-04", "published"))
    check("CLI: 今日公開済み → 実行しない", run(*start)[1].startswith("WHISKY_SKIP 今日すでに"))
    code, out = run("done", "theme-gift")
    text = open(ideas, encoding="utf-8").read()
    check("done: 使用済みへ移る", code == 0 and text.count("贈る題材") == 1
          and text.index("- [x] 贈る題材") > text.index(w.USED_HEADING), out)
    check("done: ほかの行は変わらない",
          sorted(text.replace("- [x] 贈る", "- [ ] 贈る").split("\n")) == sorted(IDEAS.split("\n")))
    check("done: 2回目はエラー", run("done", "theme-gift")[0] == 1)


def test_hooks(tmp):
    """フック側: 予約名の読み取り・開始時の表示・日次をした日の判定。"""
    logs = os.path.join(tmp, "hooks")
    whisky = transcript(logs, "w", scheduled("whisky-routine"), 0)
    daily = transcript(logs, "d", scheduled("daily-routine"), 0)
    normal = transcript(logs, "n", "おはよう", 0)
    saved = os.environ.pop("CLAUDE_CODE_HOST_SESSION_ID", None)
    try:
        names = [w.session_task_name({"transcript_path": p}) for p in (whisky, daily, normal)]
        check("予約名の読み取り", names == ["whisky-routine", "daily-routine", None], names)

        host = os.path.join(tmp, "local", "Claude-Data", "c", "claude-code-sessions", "a", "b")
        write(os.path.join(host, "local_1.json"), json.dumps({"scheduledTaskId": "whisky-routine"}))
        old_local, os.environ["LOCALAPPDATA"] = os.environ.get("LOCALAPPDATA", ""), os.path.join(tmp, "local")
        os.environ["CLAUDE_CODE_HOST_SESSION_ID"] = "local_1"
        name = w.session_task_name({"transcript_path": os.path.join(tmp, "まだ無い.jsonl")})
        os.environ["LOCALAPPDATA"] = old_local
        os.environ.pop("CLAUDE_CODE_HOST_SESSION_ID")
        check("会話記録がまだ無いときはアプリの記録で分かる", name == "whisky-routine", name)

        start = load("session-start-check.py")
        start.run_child = lambda script, ok, args=None: print("CHILD " + script) or True
        for label, path, expected in (("whisky-routine", whisky, 0), ("daily-routine", daily, len(start.CHILD_SCRIPTS)),
                                      ("ふつうの会話", normal, len(start.CHILD_SCRIPTS))):
            start.read_hook_payload = lambda p=path: {"transcript_path": p}
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.suppress(SystemExit):
                start.main()
            out = buf.getvalue()
            ok = out.count("CHILD ") == expected and ((start.HEADER in out) is (expected > 0))
            if not expected:
                ok = ok and "rules/whisky-routine.md" in out and "MONTHLY_NEXT" not in out and "ADVANCE_PIN" not in out
            check("開始時の表示: %s は子スクリプト%d本" % (label, expected), ok, out[:200])
    finally:
        if saved is not None:
            os.environ["CLAUDE_CODE_HOST_SESSION_ID"] = saved

    stop = load("stop-hook-check.py")
    repo = os.path.join(tmp, "repo")
    subprocess.run(["git", "init", "-q", repo], capture_output=True, timeout=30)

    def commit(files, when):
        for name, text in files:
            write(os.path.join(repo, "src", "content", "posts", name), text)
        subprocess.run(["git", "-C", repo, "add", "-A"], capture_output=True, timeout=30)
        subprocess.run(["git", "-C", repo, "-c", "user.email=t@example.invalid", "-c", "user.name=t", "commit", "-q", "-m", "x"],
                       capture_output=True, timeout=30, env=dict(os.environ, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when))

    tea, wsk = "---\ntitle: t\n---\n%s\n", "---\ntitle: w\ndrink: whisky\n---\n%s\n"
    commit([("w1.md", wsk % 1)], "2027-01-04 07:00:00 +0900")
    commit([("t1.md", tea % 1)], "2027-01-05 05:30:00 +0900")
    commit([("w2.md", wsk % 1), ("t2.md", tea % 1)], "2027-01-06 07:00:00 +0900")
    reports = os.path.join(tmp, "reports")
    write(os.path.join(reports, "whisky-2027-01-04.md"), "x")
    write(os.path.join(reports, "whisky-2027-01-07.md"), "x")
    write(os.path.join(reports, "2027-01-08.md"), "x")
    for day, expected, why in (("2027-01-04", False, "ウイスキーの公開とレポートだけ"), ("2027-01-05", True, "紅茶の公開"),
                               ("2027-01-06", True, "両方の公開"), ("2027-01-07", False, "ウイスキーのレポートだけ"),
                               ("2027-01-08", True, "紅茶のレポート")):
        got = stop.daily_done_on(os.path.join(tmp, "no-tasks.md"), day, reports_dir=reports, site_root=repo)
        check("日次をした日: %s → %s" % (why, expected), got is expected, got)
    warnings = "【警告】docs/tasks.md の日付\n【警告】product-links: 古い\n【警告】docs/status.md の本数"
    kept = stop.drop_tea_warnings(warnings)
    check("紅茶の警告だけを外す", kept == "【警告】docs/status.md の本数", kept)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    for test in (test_decide, test_daily_working, test_cli, test_hooks):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            test(tmp)
    print("\n%d件中 %d件合格" % (len(results), sum(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
