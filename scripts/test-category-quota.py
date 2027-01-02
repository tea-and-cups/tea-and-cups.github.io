# -*- coding: utf-8 -*-
r"""10〜12月の gift・seasons 週3本の判定（GD-0007・GD-0043）と、型8の執筆年月の再発防止テスト。

本物の docs/tasks.md・site/src/content/posts・output/ には書き込まない。一時ディレクトリに作った
ダミーの記事と tasks.md を使い、次の群を確かめる:
  1. rotate-today-tasks.py の category_quota_status（必要な日・必要でない日・10月より前/12月より後・境界）
  2. rotate-today-tasks.py を --dry-run --date --posts-dir --tasks-file で起動した出力
     （CATEGORY_QUOTA_REQUIRED／OK の行と、MONTHLY_NEXT が改修の行を選ばないこと）
  3. publish-article.py の check_category_quota（新規公開・--revise の通す/止める）と --today の取り扱い
  3-2. 紅茶以外の飲みものの記事は、止まらず、数えられないこと（D-0362）
  3-3. 題材の候補（TOPIC_NEXT・補充要）・保留（--hold）・公開後の片付け（D-0374）。写しだけを使う
  4. check-fact-source.py の型8（「YYYY年M月執筆」を含む節は通り、年月が無い節は止まる）
最後に参考として、本物の公開記事で 2026-10-13〜10-18 の各日の判定を表示する（読み取りのみ・合否に使わない）。

使い方:
  python site/scripts/test-category-quota.py
"""

import contextlib
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))
FAILED = []


def load(file_name):
    spec = importlib.util.spec_from_file_location(
        file_name[:-3].replace("-", "_"), os.path.join(SCRIPT_DIR, file_name))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check(label, cond, detail=""):
    print("%s  %s%s" % ("OK " if cond else "NG ", label, (" ... " + detail) if (detail and not cond) else ""))
    if not cond:
        FAILED.append(label)


def write(path, text):
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def article(posts_dir, slug, date, category, status="published", drink=None):
    write(os.path.join(posts_dir, slug + ".md"),
          "---\ntitle: %s\nslug: %s\ndate: %s\nupdated: %s\nstatus: %s\ncategory: %s\n%s---\n\n本文\n"
          % (slug, slug, date, date, status, category, "drink: %s\n" % drink if drink else ""))


def run_rotate(args):
    proc = subprocess.run([sys.executable, os.path.join(SCRIPT_DIR, "rotate-today-tasks.py")] + args,
                          capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
    return proc.stdout.splitlines()


# 2026-11-02(月)〜11-08(日) を対象週にする。前週の日曜 11-01 と翌週の月曜 11-09 は数えない。
WEEK = {"mon": "2026-11-02", "tue": "2026-11-03", "wed": "2026-11-04", "thu": "2026-11-05",
        "fri": "2026-11-06", "sat": "2026-11-07", "sun": "2026-11-08"}


def build_posts(tmp, n_in_week, today_gift=False):
    """対象週に gift・seasons を n_in_week 本置く（数えないもの: 前後の週・draft・他カテゴリ・改修だけの updated）。"""
    d = os.path.join(tmp, "posts-%d-%s" % (n_in_week, today_gift))
    if os.path.isdir(d):
        return d
    os.makedirs(d)
    article(d, "prev-sun-gift", "2026-11-01", "gift")
    article(d, "next-mon-gift", "2026-11-09", "gift")
    article(d, "draft-gift", "2026-11-03", "gift", status="draft")
    article(d, "howto-in-week", "2026-11-03", "how-to")
    days = ["2026-11-02", "2026-11-04", "2026-11-05"]
    cats = ["gift", "seasons", "gift"]
    for i in range(n_in_week):
        article(d, "q%d" % i, days[i], cats[i])
    if today_gift:
        article(d, "today-gift", WEEK["sat"], "gift")
    return d


def group_status(rot, tmp):
    print("--- 1. category_quota_status ---")
    cases = [
        ("火曜・0本・残り6日 → 必要でない", WEEK["tue"], 0, False),
        ("金曜・0本・残り3日 → 必要（3-0=3 ≥ 3）", WEEK["fri"], 0, True),
        ("金曜・1本・残り3日 → 必要でない（2 < 3）", WEEK["fri"], 1, False),
        ("土曜・1本・残り2日 → 必要（2 ≥ 2）", WEEK["sat"], 1, True),
        ("土曜・2本・残り2日 → 必要でない（1 < 2）", WEEK["sat"], 2, False),
        ("日曜・2本・残り1日 → 必要（1 ≥ 1）", WEEK["sun"], 2, True),
        ("日曜・3本・残り1日 → 必要でない", WEEK["sun"], 3, False),
    ]
    for label, day, n, want in cases:
        st = rot.category_quota_status(day, build_posts(tmp, n))
        check(label, st is not None and st["required"] == want and st["count"] == n,
              repr(st))
    st = rot.category_quota_status(WEEK["fri"], build_posts(tmp, 1))
    check("残り日数は今日を含む（金曜=3日）", st["remaining_days"] == 3, repr(st))
    check("前後の週・draft・他カテゴリを数えない（0本の週で count=0）",
          rot.category_quota_status(WEEK["tue"], build_posts(tmp, 0))["count"] == 0)
    check("10月より前（2026-09-30）は対象外 None", rot.category_quota_status("2026-09-30", build_posts(tmp, 0)) is None)
    check("12月より後（2027-01-01）は対象外 None", rot.category_quota_status("2027-01-01", build_posts(tmp, 0)) is None)
    st = rot.category_quota_status("2026-10-01", build_posts(tmp, 0))
    check("境界 2026-10-01（木・週は 9/28〜10/4・残り4日）は必要でない",
          st is not None and not st["required"] and st["remaining_days"] == 4
          and st["week_start"] == "2026-09-28", repr(st))
    st = rot.category_quota_status("2026-12-31", build_posts(tmp, 0))
    check("境界 2026-12-31 は対象（木曜・残り4日・必要でない）", st is not None and not st["required"], repr(st))
    check("必要でない日は CATEGORY_QUOTA_OK だけを返す",
          rot.category_quota_lines(rot.category_quota_status(WEEK["tue"], build_posts(tmp, 0)))
          == ["CATEGORY_QUOTA_OK 今週 0/3"])
    lines = rot.category_quota_lines(rot.category_quota_status(WEEK["fri"], build_posts(tmp, 0)))
    check("必要な日は REQUIRED と題材の探し方の2行",
          len(lines) == 2 and lines[0] == "CATEGORY_QUOTA_REQUIRED 今週 0/3・残り3日" and "ideas.md" in lines[1]
          and "advance-pin-calendar.tsv" in lines[1], repr(lines))
    check("対象期間外は何も出さない", rot.category_quota_lines(None) == [])


TASKS = (
    "# tasks.md — ダミー\n\n## 今日\n<!-- date: {d} -->\n\n## 今週\n\n## 今月\n<!-- month: {m} -->\n"
    "- [ ] [M-1] [改修] 先頭の改修（GD-0032・判定X）（rev-a・how-to）\n"
    "- [ ] [M-2] [改修+画像] 画像つき改修（rev-b・gift）（上限外）\n"
    "- [ ] [M-3] [新規記事執筆] howto の新規（new-howto・how-to）\n"
    "{gift}\n## バックログ\n"
)
IDEAS = "# ideas.md\n\n## ストック\n%s\n## 使用済み・見送り（直近のみ）\n"
GIFT_ROW = "- [ ] [M-4] [新規記事執筆] ギフトの新規（new-gift・gift）\n"


def monthly_line(lines):
    """出力のうち MONTHLY_NEXT / MONTHLY_NONE の行（この後に TOPIC_NEXT が続く・D-0374）。"""
    return ([l for l in lines if l.startswith("MONTHLY_")] or [""])[-1]


def group_cli(tmp):
    print("--- 2. rotate-today-tasks.py の出力 ---")
    ideas = os.path.join(tmp, "ideas-empty.md")
    write(ideas, IDEAS % "")
    for label, day, n, with_gift_row, want_first in [
        ("必要な日・gift 新規の行あり → その行を選び、改修を保留と数える", WEEK["fri"], 0, True, "MONTHLY_NEXT: - [ ] [M-4]"),
        ("必要な日・gift・seasons の新規の行なし → MONTHLY_NONE", WEEK["fri"], 0, False, "MONTHLY_NONE"),
        ("必要でない日 → 従来どおり先頭の改修", WEEK["tue"], 0, True, "MONTHLY_NEXT: - [ ] [M-1]"),
    ]:
        tasks = os.path.join(tmp, "tasks-%s-%s.md" % (day, with_gift_row))
        write(tasks, TASKS.format(d=day, m=day[:7], gift=GIFT_ROW if with_gift_row else ""))
        lines = run_rotate(["--dry-run", "--date", day, "--posts-dir", build_posts(tmp, n), "--tasks-file", tasks,
                            "--ideas-file", ideas])
        last = monthly_line(lines)
        check(label, last.startswith(want_first), last)
        if "必要な日" in label:
            check("  └ REQUIRED の行が先頭側に出る", any(l.startswith("CATEGORY_QUOTA_REQUIRED 今週 0/3・残り3日") for l in lines), repr(lines))
            check("  └ 改修保留の注記（2行）", "（週3本のため改修保留2行）" in last, last)
        else:
            check("  └ OK の行を出す（REQUIRED は出さない）",
                  any(l.startswith("CATEGORY_QUOTA_OK 今週 0/3") for l in lines)
                  and not any(l.startswith("CATEGORY_QUOTA_REQUIRED") for l in lines), repr(lines))
            check("  └ 改修保留の注記が付かない", "改修保留" not in last, last)
    tasks = os.path.join(tmp, "tasks-before.md")
    write(tasks, TASKS.format(d="2026-09-30", m="2026-09", gift=GIFT_ROW))
    lines = run_rotate(["--dry-run", "--date", "2026-09-30", "--posts-dir", build_posts(tmp, 0), "--tasks-file", tasks,
                        "--ideas-file", ideas])
    check("10月より前は CATEGORY_QUOTA の行を出さず、従来どおり先頭の改修",
          not any(l.startswith("CATEGORY_QUOTA") for l in lines) and monthly_line(lines).startswith("MONTHLY_NEXT: - [ ] [M-1]"),
          repr(lines))
    # 改修の月上限（D-0273）との併用: 上限に達していても、必要な日は gift・seasons の新規だけを選ぶ
    check("quota_required=False の既定は従来の関数どおり（引数なしで呼べる）",
          load("rotate-today-tasks.py").monthly_next_line(TASKS.format(d="x", m="x", gift="").split("\n")).startswith("MONTHLY_NEXT"))


def group_publish(rot, pub, tmp):
    print("--- 3. publish-article.py の判定 ---")
    req_posts = build_posts(tmp, 0)          # 金曜・0本 → 必要
    ok_posts = build_posts(tmp, 0)           # 火曜 → 必要でない
    fri, tue = WEEK["fri"], WEEK["tue"]
    for cat, want in [("how-to", False), ("tea-leaves", False), ("teaware", False), ("gift", True), ("seasons", True)]:
        ok, line = pub.check_category_quota(cat, False, fri, req_posts)
        check("必要な日・新規公開 category=%s → %s" % (cat, "OK" if want else "NG"), ok == want, line)
    for cat in ("how-to", "gift"):
        ok, line = pub.check_category_quota(cat, False, tue, ok_posts)
        check("必要でない日・新規公開 category=%s → OK" % cat, ok and "CATEGORY_QUOTA_OK" in line, line)
    ok, line = pub.check_category_quota("how-to", True, fri, req_posts)
    check("必要な日・今日の gift・seasons 新規が無い → --revise は NG", not ok and "--revise" in line, line)
    sat_posts = build_posts(tmp, 1, today_gift=True)   # 土曜: 前に1本+今日の gift 1本=2本 → 必要でない（1<2）
    st = rot.category_quota_status(WEEK["sat"], sat_posts)
    check("（準備）土曜に今日の gift が出ると 2本・必要でなくなる", st["count"] == 2 and not st["required"], repr(st))
    # 必要な日のまま今日の新規がある状態: 日曜・今週2本のうち1本が今日(日曜)の gift
    sun_posts = os.path.join(tmp, "sun")
    os.makedirs(sun_posts)
    article(sun_posts, "w1", "2026-11-03", "gift")
    article(sun_posts, "sun-today", WEEK["sun"], "seasons")
    st = rot.category_quota_status(WEEK["sun"], sun_posts)
    check("（準備）日曜・2本（うち1本が今日）は必要（1 ≥ 1）かつ published_today=1",
          st["required"] and st["published_today"] == 1, repr(st))
    ok, line = pub.check_category_quota("how-to", True, WEEK["sun"], sun_posts)
    check("必要な日・今日の gift・seasons 新規がある → --revise は OK", ok, line)
    ok, line = pub.check_category_quota("how-to", False, WEEK["sun"], sun_posts)
    check("  └ ただし新規公開は引き続き gift・seasons のみ（how-to は NG）", not ok, line)
    ok, line = pub.check_category_quota("how-to", True, tue, ok_posts)
    check("必要でない日・--revise は OK", ok, line)
    ok, line = pub.check_category_quota("how-to", False, "2026-09-30", ok_posts)
    check("10月より前は新規公開も OK（対象期間外）", ok and "対象期間外" in line, line)
    ok, line = pub.check_category_quota(None, False, fri, req_posts)
    check("必要な日・category を読めない新規公開は NG（通さない）", not ok, line)
    # --today の取り扱い
    rest, today, err = pub.pop_today_arg(["slug", "--dry-run", "--today", "2026-10-13"])
    check("--today は --dry-run と一緒なら取り出せる", rest == ["slug", "--dry-run"] and today == "2026-10-13" and err is None,
          repr((rest, today, err)))
    _, _, err = pub.pop_today_arg(["slug", "--today", "2026-10-13"])
    check("--today は --dry-run なしだと拒否（本番で判定を迂回させない）", err is not None, repr(err))
    _, _, err = pub.pop_today_arg(["slug", "--dry-run", "--today", "10-13"])
    check("--today の日付の形が違えば拒否", err is not None, repr(err))
    rest, today, err = pub.pop_today_arg(["slug", "--dry-run"])
    check("--today が無ければ何も変えない", rest == ["slug", "--dry-run"] and today is None and err is None)


def group_other_drinks(rot, pub, tmp):
    print("--- 3-2. 紅茶以外の飲みもの（D-0362）---")
    fri, sun = WEEK["fri"], WEEK["sun"]
    req_posts = build_posts(tmp, 0)          # 金曜・0本 → 必要
    for cat in ("whisky-types", "whisky-drinking", "whisky-glass", "gift", "seasons"):
        for revise in (False, True):
            ok, line = pub.check_category_quota(cat, revise, fri, req_posts, drink="whisky")
            check("必要な日・ウイスキー category=%s・%s → 止まらない" % (cat, "--revise" if revise else "新規公開"),
                  ok and "対象外" in line, line)
    # 紅茶2本の週の日曜に、ウイスキーの記事だけを足す
    posts = os.path.join(tmp, "other-drinks")
    os.makedirs(posts)
    article(posts, "tea1", "2026-11-03", "gift")
    article(posts, "tea2", "2026-11-04", "seasons", drink="tea")
    before = rot.category_quota_status(sun, posts)
    article(posts, "w-gift", "2026-11-05", "gift", drink="whisky")
    article(posts, "w-gift-today", sun, "gift", drink="whisky")
    article(posts, "w-seasons", "2026-11-06", "seasons", drink='"whisky"')
    article(posts, "w-types", sun, "whisky-types", drink="whisky")
    after = rot.category_quota_status(sun, posts)
    check("gift・seasons のウイスキーの記事は数えない（足しても判定が同じ・紅茶は無記入も drink: tea も数える）",
          before == after and after["count"] == 2 and after["required"] and after["published_today"] == 0,
          repr((before, after)))
    ok, line = pub.check_category_quota("how-to", True, sun, posts)
    check("今日の新規がウイスキーの gift だけなら、紅茶の --revise は止まったまま", not ok, line)
    for drink in (None, "tea"):
        ok, line = pub.check_category_quota("how-to", False, sun, posts, drink=drink)
        check("必要な日・紅茶（drink=%s）の how-to は止まる" % drink, not ok, line)
        ok, line = pub.check_category_quota("gift", False, sun, posts, drink=drink)
        check("必要な日・紅茶（drink=%s）の gift は通る" % drink, ok and "CATEGORY_QUOTA_REQUIRED" in line, line)
    check("公開用のスクリプトが記事から drink を読める（無記入は None）",
          pub.read_drink(os.path.join(posts, "w-types.md")) == "whisky"
          and pub.read_drink(os.path.join(posts, "tea1.md")) is None)


def idea(slug, when, added="2031-05-01", cat="how-to", title=None, url=" https://example.invalid/a", kind="記事(入門)", hold=""):
    return "- [ ] %s | %s | 検索 | 【候補 slug=%s cat=%s 時期=%s】%s補足%s | %s\n" % (
        title or "題材 " + slug, kind, slug, cat, when, hold, url, added)


def group_topics(rot, pub, tmp):
    print("--- 3-3. 題材の候補・保留・公開後の片付け（D-0374）---")
    posts = os.path.join(tmp, "posts-topics")
    os.makedirs(posts)
    article(posts, "pub-slug", "2031-01-01", "how-to")
    tasks, ideas, log = (os.path.join(tmp, n) for n in ("t-topics.md", "i-topics.md", "log-topics.md"))
    base = "# tasks.md\n\n## 今日\n<!-- date: 2031-05-10 -->\n\n## 今月\n<!-- month: 2031-05 -->\n%s\n## バックログ\n"
    day = "2031-05-10"

    def run(month="", stock="", date=day):
        write(tasks, base % month)
        write(ideas, IDEAS % stock)
        return run_rotate(["--dry-run", "--date", date, "--posts-dir", posts, "--tasks-file", tasks, "--ideas-file", ideas])

    def slugs(lines):
        return [l.split("slug=")[1].split(" ")[0] for l in lines if l.startswith("TOPIC_NEXT") and "slug=" in l]

    new = "- [ ] [M-%d] [新規記事執筆] 題材（new-%d・how-to）\n"
    ctr = "- [ ] [M-9] [CTR改修] title の変更（pub-slug・how-to）\n"
    out = run(ctr + "".join(new % (i, i) for i in (1, 2, 3, 4)), idea("a", "通年"))
    check("今月節が4行 → 合計3件・CTR改修は題材に出ず CTR_NEXT の1行だけに出る", monthly_line(out).startswith("MONTHLY_NEXT: - [ ] [M-1]")
          and len([l for l in out if l.startswith("TOPIC_NEXT")]) == 2
          and [l.split(":")[0] for l in out if "CTR改修" in l] == ["CTR_NEXT"], repr(out))
    stock = (idea("old", "通年", "2031-04-01") + idea("newer", "通年", "2031-05-09") + idea("far", "山2031-07-06")
             + idea("edge", "山2031-07-05", cat="seasons") + idea("near", "山2031-06-07", cat="seasons")
             + idea("soon", "山2031-06-06", cat="seasons") + idea("later", "2031-05-11から") + idea("start", "2031-05-10から", "2031-05-08"))
    out = run(stock=stock)
    check("並びは山の近い順 → 追加日の新しい順（山は56〜28日前だけ）", slugs(out) == ["near", "edge", "newer"], repr(out))
    out = run(stock=idea("pub-slug", "通年") + idea("dup", "通年", title="pub-slug") + idea("nourl", "通年", url="")
              + idea("pin", "通年", kind="ピン") + idea("new-1", "通年") + idea("start", "2031-05-10から"), month="- [x] [M-1] [新規記事執筆] 済み（new-1・how-to）\n")
    check("公開済み・題名の重複・URLなし・ピン・今月節にある題材は出ない（開始日の当日は出る）", slugs(out) == ["start"], repr(out))
    out = run(stock=idea("x", "5月ごろ") + idea("y", "通年", cat="nai-category"))
    check("印が読めない行は候補にせず【注意】で知らせる", not slugs(out) and any(l.startswith("【注意】") and "2件" in l for l in out), repr(out))
    for count, added, want in ((2, "2031-05-10", True), (3, "2031-05-07", False), (6, "2031-05-07", False),
                               (3, "2031-05-06", True), (6, "2031-05-06", True), (7, "2031-05-06", False)):
        out = run(stock="".join(idea("s%d" % i, "通年", added) for i in range(count)))
        check("使える題材%d本・追加日 %s → 補充要%s" % (count, added, "あり" if want else "なし"),
              ("（使える題材%d本・補充要）" % count in monthly_line(out)) == want and ("補充要" in monthly_line(out)) == want, repr(out))
    out = run("".join(new % (i, i) for i in (1, 2, 3, 4)) + ctr, "".join(idea("s%d" % i, "通年", "2031-04-01") for i in range(3)))
    check("使える題材は今月節の新規記事とネタ帳の合計（4+3=7 → 補充要なし）", "補充要" not in monthly_line(out), repr(out))

    # 保留
    url = "https://example.invalid/read"
    write(log, "- %s | %s | s\n- 2031-05-09 | https://example.invalid/old | s\n" % (day, url))
    rot.WEBFETCH_LOG = log
    saved = list(sys.argv)

    def hold(target, *extra):
        sys.argv = ["rotate-today-tasks.py", "--hold", target, "--date", day, "--posts-dir", posts,
                    "--tasks-file", tasks, "--ideas-file", ideas] + list(extra)
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                code = rot.run_hold()
        finally:
            sys.argv = saved
        return code, buf.getvalue()

    def text():
        return rot.read_text(tasks) + rot.read_text(ideas)

    revise = "- [ ] [改修] 2本（aaa、bbb-ccc）の改修（上限外）\n"
    run(new % (1, 1) + revise, idea("a", "通年") + idea("b", "通年", "2031-04-01"))
    before = text()
    good = ("--until", "2031-05-20", "--url", url, "--reason", "足りない")
    for label, target, extra in [
        ("再開日が当日", "a", ("--until", day) + good[2:]), ("再開日が93日後", "a", ("--until", "2031-08-11") + good[2:]),
        ("URLなし", "a", good[:2] + good[4:]), ("URLが前の日の記録", "a", good[:3] + ("https://example.invalid/old",) + good[4:]),
        ("理由なし", "a", good[:4]), ("理由に（上限外）", "a", good[:5] + ("理由（上限外）",)),
        ("理由に禁止語", "a", good[:5] + ("公開済みの記事と重なる",)), ("無い slug", "zzz", good)]:
        code, out = hold(target, *extra)
        check("--hold を断る: %s → 終了コード1・何も書かない" % label, code == 1 and text() == before, out)
    code, out = hold("a", *good)
    mark = "【保留 2031-05-10→2031-05-20 url=%s 足りない】" % url
    check("--hold（slug）→ ネタ帳の候補の印の直後に書き、次の候補を出す", code == 0 and "時期=通年】" + mark + "補足" in text()
          and "MONTHLY_NEXT: - [ ] [M-1]" in out, out)
    code, out = hold("M-1", *good)
    check("--hold（M番号）→ 今月節のタグの直後に書く", code == 0 and "[新規記事執筆] " + mark + "題材（new-1" in text(), out)
    code, out = hold("bbb-ccc", "--until", "2031-08-10", "--manual", "--reason", "サイトが落ちている")
    check("--hold --manual（改修の行の中の slug・92日後）", code == 0
          and "[改修] 【保留 2031-05-10→2031-08-10 手動 サイトが落ちている】2本" in text(), out)
    lines = [rot.read_text(p).split("\n") for p in (tasks, ideas)]
    check("保留の数え方（手動は数えない・別の日は数えない）", rot.count_holds_on(lines[0], lines[1], day) == 2
          and rot.count_holds_on(lines[0], lines[1], "2031-05-11") == 0)
    for date, want in (("2031-05-19", ["b"]), ("2031-05-20", ["M-1", "a", "b"])):
        state = rot.topic_state(lines[0], lines[1], date, False, posts)
        got = [s for s in ("M-1", "a", "b") if any("[%s]" % s in r or "slug=%s " % s in r for r in state["rows"])]
        check("保留の行は再開日の前日は出ず、当日に戻る（%s）" % date, got == want, repr(state["rows"]))
    code, out = hold("a", "--until", "2031-06-01", "--url", url, "--reason", "まだ足りない")
    check("もう一度保留にすると、前の印を置き換える", code == 0 and rot.read_text(ideas).count("【保留") == 1
          and "→2031-06-01 " in rot.read_text(ideas), out)

    # 公開後の片付け（M番号を今日節へ写していない）
    prune = load("prune-used-ideas.py")
    prune.POSTS_DIR = posts
    real_load = pub._load_sibling
    pub._load_sibling = lambda name: prune if name == "prune-used-ideas.py" else real_load(name)
    month = "- [ ] [M-7] [新規記事執筆] 題材（pub-slug・how-to）\n- [ ] [M-8] [新規記事執筆] 既存 pub-slug に触れた別の題材（new-8・how-to）\n" + ctr
    stock = idea("pub-slug", "通年") + idea("other", "通年", hold="既存 pub-slug とは別。")
    run(month, stock)
    before = text()
    check("ウイスキーの新規公開では、何もしない", pub.complete_topic("pub-slug", "whisky", tasks, ideas) == [] and text() == before)
    out = pub.complete_topic("pub-slug", None, tasks, ideas)
    t_lines, i_lines = (rot.read_text(p).split("\n") for p in (tasks, ideas))
    used = i_lines.index("## 使用済み・見送り（直近のみ）")
    check("公開した slug の行だけを、今月節とネタ帳の両方で片付ける", len(out) == 1 and out[0].startswith("7. ")
          and "- [x] [M-7]" in "\n".join(t_lines) and "- [ ] [M-8]" in "\n".join(t_lines) and "- [ ] [M-9] [CTR改修]" in "\n".join(t_lines)
          and not any("slug=pub-slug" in l for l in i_lines[:used]) and any("slug=other" in l for l in i_lines[:used])
          and any("記事化済み（pub-slug）" in l for l in i_lines[used:]), repr((out, i_lines)))
    moved = "\n".join(t_lines).replace("<!-- date: 2031-05-10 -->\n", "<!-- date: 2031-05-10 -->\n- [x] [M-7] [新規記事執筆] 題材（pub-slug）\n")
    write(tasks, moved)
    out = run_rotate(["--dry-run", "--date", "2031-05-11", "--posts-dir", posts, "--tasks-file", tasks, "--ideas-file", ideas])
    check("翌日の rotate で「未完了行として見つからない」を出さない", not any("今月節: [M-7]" in l for l in out), repr(out))
    before = text()
    out = pub.complete_topic("nai-slug", None, tasks, ideas)
    check("一致する行が無い → 注意を1行出すだけ", len(out) == 1 and out[0].startswith("【注意】") and text() == before, repr(out))
    out = pub.complete_topic("pub-slug", None, os.path.join(tmp, "nai.md"), ideas)
    check("更新に失敗 → 例外にせず注意を1行出すだけ", len(out) == 1 and out[0].startswith("【注意】"), repr(out))
    pub._load_sibling = real_load

    # 候補の印がある行は、印の slug だけで公開済みかを見る
    gov = load("check-doc-governance.py")
    gov.POSTS_DIR, gov.IDEAS_MD = posts, ideas
    write(ideas, IDEAS % idea("other", "通年", hold="既存 pub-slug とは別。"))
    check("governance: 別の記事の slug に触れただけの行は警告しない", gov.check_ideas_unchecked_published_slugs() == [])
    write(ideas, IDEAS % (idea("pub-slug", "通年") + "- [ ] 印なし | 記事 | 検索 | pub-slug | 2031-05-01\n"))
    check("governance: 印の slug が公開済みの行と、印が無く slug を含む行は警告する", len(gov.check_ideas_unchecked_published_slugs()) == 2)


def group_ctr(rot, pub, tmp):
    print("--- 3-4. CTR改修の枠・自動の完了・使用済みの整理（D-0375）---")
    repo = os.path.join(tmp, "ctr-repo")
    posts = os.path.join(repo, "src", "content", "posts")
    os.makedirs(posts)
    subprocess.run(["git", "init", "-q", repo], check=True)
    post = '---\r\ntitle: "%s"\r\ndescription: d\r\n---\r\n%s\r\n'

    def commit(when, **texts):
        for slug, text in texts.items():
            write(os.path.join(posts, slug + ".md"), text)
        subprocess.run(["git", "-C", repo, "add", "-A"], check=True, capture_output=True)
        subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "x"],
                       check=True, capture_output=True, env=dict(os.environ, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when))

    queue, exps = os.path.join(tmp, "queue.tsv"), os.path.join(tmp, "exps.tsv")
    write(queue, "M番号\t採用日\t監査パス\tQ番号\tタグ\tslug\t対象指標\t基準値\n"
          + "".join("M-%d\t2031-05-01\tx\tQ-1\t%s\t%s\tgsc-ctr-28d\t-\n" % (i, tag, s) for i, (tag, s) in
                    enumerate((("CTR改修", "a"), ("CTR改修", "b"), ("CTR改修", "c"), ("改修", "body")), 1)))
    ex = load("experiments.py")

    def experiments(*rows):
        write(exps, "\t".join(ex.COLUMNS) + "\n" + "".join("\t".join(
            dict(dict.fromkeys(ex.COLUMNS, ""), 実験ID="EX-%04d" % i, 状態=state, 種別="ルール", 対象="search-ctr",
                 範囲="slug=" + slug)[c] for c in ex.COLUMNS) + "\n" for i, (state, slug) in enumerate(rows, 1)))

    row = "- [ ] [M-%d] [CTR改修] %stitle を直す（%s・how-to）"

    def next_slug(date, *rows):
        lines = ("# tasks.md\n\n## 今月\n<!-- month: 2031-05 -->\n%s\n\n## バックログ\n" % "\n".join(rows)).split("\n")
        out = rot.ctr_next_lines(lines, date, repo, queue, exps)
        return [rot.ROW_SLUG_RE.findall(l.split("（新規記事の公開後に")[0])[-1] if l.startswith("CTR_NEXT: - [ ]") else l for l in out], out

    commit("2031-05-04 12:00:00 +0900", a=post % ("a", 1), b=post % ("b", 1), c=post % ("c", 1), body=post % ("x", 1), ex=post % ("e", 1))
    experiments(("実行中", "ex"))
    rows = [row % (1, "", "a"), row % (2, "", "b"), row % (3, "", "c")]
    got, out = next_slug("2031-05-05", *rows)
    check("週の最初 → 上から1行だけ・公開後に追加で行うと書く", got == ["a"] and "新規記事の公開後に、追加で行う・今週1本目" in out[0], repr(out))
    commit("2031-05-05 00:30:00 +0900", a=post % ("a", 2), body=post % ("台帳が改修だけの記事", 1))
    check("本文だけの変更・CTR改修でない記事の title の変更は数えない", "今週1本目" in next_slug("2031-05-05", *rows)[1][0])
    commit("2031-05-06 05:00:00 +0900", a=post % ("a 改", 2))
    commit("2031-05-06 06:00:00 +0900", a=post % ("a 再改", 2), new=post % ("新規公開", 1))
    got, out = next_slug("2031-05-07", *rows[1:])
    check("同じ記事を2回変えても1本・新規公開は数えない", got == ["b"] and "今週2本目" in out[0], repr(out))
    experiments(("実行中", "ex"), ("実装待ち", "z"))
    check("実装待ちの実験を足して2本 → 出さない", next_slug("2031-05-07", *rows[1:])[1] == [])
    experiments(("実行中", "ex"), ("実行中", "b"), ("標準", "c"))
    check("実施中の実験の対象は飛ばす（終わった実験の対象は出す）", next_slug("2031-05-07", *rows[1:])[0] == ["c"])
    check("保留中の行は飛ばし、再開日に戻る", [next_slug(d, row % (3, "【保留 2031-05-06→2031-05-08 手動 x】", "c"))[0]
          for d in ("2031-05-07", "2031-05-08")] == [[], ["c"]])
    commit("2031-05-11 23:30:00 +0900", ex=post % ("e 改", 1))
    check("日曜の夜に2本目 → その週は出さず、月曜に戻る", [next_slug(d, rows[2])[0] for d in ("2031-05-11", "2031-05-12")] == [[], ["c"]])
    check("CTR改修の行が無ければ何も出さない", next_slug("2031-05-12", "- [x] [M-3] [CTR改修] 済み（c・how-to）")[1] == [])
    for label, kwargs in (("git が使えない", dict(site_dir=tmp)), ("台帳が無い", dict(experiments_path=os.path.join(tmp, "nai.tsv")))):
        lines = ["## 今月"] + rows
        out = rot.ctr_next_lines(lines, "2031-05-12", **dict(dict(site_dir=repo, queue_path=queue, experiments_path=exps), **kwargs))
        check("%s → CTR_NEXT を出さず理由を1行" % label, len(out) == 1 and out[0].startswith("【注意】") and "\n" not in out[0], repr(out))

    # --revise の後の自動の完了
    tasks = os.path.join(tmp, "t-ctr.md")
    base = ("# tasks.md\n\n## 今日\n\n## 今月\n- [ ] [M-1] [CTR改修] x（a・how-to）\n- [ ] [M-2] [CTR改修] a に触れた行（b・how-to）\n"
            "- [ ] [M-3] [改修] 本文（a・how-to）\n- [ ] [M-4] [改修] 本文（c・how-to）\n\n## バックログ\n")
    for label, slug, before, after, want in (
            ("title の変更", "a", post % ("t", 1), post % ("u", 2), base.replace("- [ ] [M-1]", "- [x] [M-1]")),
            ("description の変更", "a", post % ("t", 1), (post % ("t", 1)).replace("description: d", "description: e"), base.replace("- [ ] [M-1]", "- [x] [M-1]")),
            ("本文だけの変更", "a", post % ("t", 1), post % ("t", 2), base), ("[改修] の行しか無い記事", "c", post % ("t", 1), post % ("u", 1), base)):
        write(tasks, base)
        out = pub.complete_ctr_row(slug, before, after, tasks)
        prefix = "7. " if want != base else "【注意】" if slug == "c" else None
        check("--revise: %s → %s" % (label, "該当の [CTR改修] の行だけ完了" if want != base else "行は変えない"),
              rot.read_text(tasks) == want and (out == [] if prefix is None else len(out) == 1 and out[0].startswith(prefix)), repr(out))
    out = pub.complete_ctr_row("a", post % ("t", 1), post % ("u", 1), os.path.join(tmp, "nai.md"))
    check("--revise: tasks.md を更新できない → 例外にせず注意を1行", len(out) == 1 and out[0].startswith("【注意】"), repr(out))

    # 使用済み節の整理
    prune = load("prune-used-ideas.py")
    old = ["- [x] 日付なし%d | 記事 | 検索 | 記事化済み（s%d） | 補足 | 補足2" % (i, i) for i in range(6)]
    dated = ["- [x] 日付あり%d | 記事 | 記事化済み（d%d） | 2031-04-%02d" % (i, i, i) for i in range(1, 5)]
    moved = ["- [x] 新しく移した行 | 記事 | 記事化済み（new） | 2031-03-01"]
    used = old + dated + moved
    drop = prune.select_drop_indexes(used, len(old + dated))
    check("使用済み節: 日付を読めない古い行から落ち、新しく移した行は残る", drop == {0}, repr(drop))
    drop = prune.select_drop_indexes(dated * 3 + moved, 12)
    check("使用済み節: 読めない行が無ければ日付の古い行から落ちる", len(drop) == 3 and drop == {0, 4, 8}, repr(drop))


def group_type8(tmp):
    print("--- 4. 型8（執筆年月）---")
    fs = load("check-fact-source.py")

    def hits_for(section_text, name):
        p = os.path.join(tmp, name + ".md")
        write(p, "---\ntitle: t\nslug: %s\ndate: 2026-10-18\ncategory: gift\nstatus: draft\n---\n\n"
                 "## ギフトの予算の目安\n\n%s\n" % (name, section_text))
        return [v for v in fs.check_xy(p, name) if "型8" in v.get("hit", "")]

    check("「2026年10月執筆」を含む節は OK", not hits_for("相場は2026年10月執筆の時点で3,000円前後といわれています。", "t8a"))
    check("「2026年10月執筆」だけ（時点なし）でも OK", not hits_for("2026年10月執筆。相場は3,000円前後です。", "t8b"))
    check("「2026年10月時点」は引き続き OK", not hits_for("2026年10月時点で3,000円前後です。", "t8c"))
    check("「2026年10月執筆時点」も引き続き OK", not hits_for("2026年10月執筆時点で3,000円前後です。", "t8d"))
    check("全角数字「２０２６年１０月執筆」も OK", not hits_for("２０２６年１０月執筆。", "t8e"))
    check("年月が何も無い節は NG", len(hits_for("相場は3,000円前後です。", "t8f")) == 1)
    check("「執筆」だけで年月が無ければ NG", len(hits_for("執筆時点の相場は3,000円前後です。", "t8g")) == 1)


def show_real(rot):
    print("--- 参考: 本物の公開記事での判定（読み取りのみ）---")
    for day in ("2026-10-13", "2026-10-14", "2026-10-15", "2026-10-16", "2026-10-17", "2026-10-18"):
        st = rot.category_quota_status(day)
        print("  %s  週 %s〜%s  gift・seasons %d/3  残り%d日  %s  今日の新規 %d本"
              % (day, st["week_start"], st["week_end"], st["count"], st["remaining_days"],
                 "必要" if st["required"] else "必要でない", st["published_today"]))


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="test-category-quota-")
    try:
        rot = load("rotate-today-tasks.py")
        pub = load("publish-article.py")
        group_status(rot, tmp)
        group_cli(tmp)
        group_publish(rot, pub, tmp)
        group_other_drinks(rot, pub, tmp)
        group_topics(rot, pub, tmp)
        group_ctr(rot, pub, tmp)
        group_type8(tmp)
        show_real(rot)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("")
    if FAILED:
        print("失敗 %d 件: %s" % (len(FAILED), " / ".join(FAILED)))
        sys.exit(1)
    print("すべて OK")


if __name__ == "__main__":
    main()
