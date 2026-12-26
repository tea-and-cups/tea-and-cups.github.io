# -*- coding: utf-8 -*-
r"""飲みもの（src/data/drinks.ts）とカテゴリの組み合わせ・記事0本のカテゴリの扱いのテスト（D-0358）。

サイトを一時フォルダへ複製してビルドする。本物の記事フォルダ・dist・台帳には書き込まない。
一時フォルダは終了時に消す（途中で落ちても消す）。

--compare <commit>  そのコミットを2回、今の作業ツリーを1回ビルドし、出力ファイルの一覧と中身を比べる。
                    2回のコミットどうしの差（ビルドのたびに変わる差）も表示する
--cases             仮記事を入れた複製で次を確かめる
  a. drink: whisky ＋ whisky-types … 検査と題材の重複確認を通り、カテゴリページが出る
  b. drink 無記入 ＋ whisky-types  … ビルドが止まり、記事名が出る
  c. drink: whisky ＋ gift         … 検査を通り、記事ページが出る
  d. drink が未知の値               … 検査で NG
  あわせて、既存記事がすべて紅茶と扱われること・行き先の無いカテゴリへのリンクが無いこと・
  wait-for-deploy.sh --routes の確認対象（通信はダミー）を確かめる

使い方:
  python site/scripts/test-drinks.py --compare <commit>
  python site/scripts/test-drinks.py --cases
"""

import concurrent.futures
import datetime
import glob
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.dirname(SCRIPT_DIR)
ROOT = os.path.dirname(SITE)
BUILD_TIMEOUT = 600
TEXT_SUFFIXES = (".md", ".astro", ".ts", ".js", ".mjs", ".json", ".css", ".py", ".sh")
FAILED = []

TEA_CATEGORIES = ["care", "gift", "how-to", "seasons", "tea-leaves", "teaware"]
WHISKY_CATEGORIES = ["whisky-types", "whisky-drinking", "whisky-glass"]

ARTICLE = """---
title: %(title)s
slug: %(slug)s
date: 2026-12-26
updated: 2026-12-26
description: 検証用の仮記事です。
tags: [検証用]
hero: /images/koucha-kihon-no-irekata/hero.webp
status: published
category: %(category)s
%(drink)s---

検証用の本文です。

## 見出し

検証用の本文です。
"""

# 記事の飲みものを、ページと同じ読み取り経路（getCollection）で書き出す検証用のページ
PROBE = """import { getCollection } from 'astro:content';
export const GET = async () => new Response(JSON.stringify(
  (await getCollection('posts')).map((p) => [p.data.slug, p.data.drink, p.data.category])));
"""


def check(label, cond, detail=""):
    print("%s  %s%s" % ("OK " if cond else "NG ", label, (" ... " + detail) if (detail and not cond) else ""))
    if not cond:
        FAILED.append(label)


def git(*args):
    # autocrlf=input: 公開のビルド（Linux）と同じ LF で取り出す
    return subprocess.run(["git", "-c", "core.autocrlf=input", "-C", SITE] + list(args),
                          capture_output=True, check=True).stdout


def tree_from_commit(tmp, name, commit):
    site = os.path.join(tmp, name, "site")
    os.makedirs(site)
    with tarfile.open(fileobj=io.BytesIO(git("archive", "--format=tar", commit))) as tar:
        tar.extractall(site, filter="data")
    return site


def tree_from_work(tmp, name):
    """作業ツリーの複製。追跡中のファイルと、src・scripts の未追跡ファイルを入れる。"""
    site = os.path.join(tmp, name, "site")
    listed = git("ls-files", "-z", "-c") + git("ls-files", "-z", "-o", "--exclude-standard", "src", "scripts")
    for rel in sorted(set(listed.decode("utf-8").split("\0")) - {""}):
        source = os.path.join(SITE, rel)
        if os.path.isfile(source):
            target = os.path.join(site, rel)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(source, "rb") as f:
                body = f.read()
            if rel.endswith(TEXT_SUFFIXES):  # 公開のビルドはコミットの中身（LF）で動くため、手元のCRLFをそろえる
                body = body.replace(b"\r\n", b"\n")
            with open(target, "wb") as f:
                f.write(body)
    data =os.path.join(tmp, name, "data")
    os.makedirs(data)
    shutil.copyfile(os.path.join(ROOT, "data", "advance-pin-calendar.tsv"),
                    os.path.join(data, "advance-pin-calendar.tsv"))
    return site


def copy_node_modules(tmp):
    """約1万ファイルあるため、上位のフォルダごとに並行して複製する（ビルドの作業用フォルダは除く）。"""
    source, target = os.path.join(SITE, "node_modules"), os.path.join(tmp, "node_modules")
    os.makedirs(target)

    def copy_one(name):
        path = os.path.join(source, name)
        (shutil.copytree if os.path.isdir(path) else shutil.copyfile)(path, os.path.join(target, name))

    names = [n for n in os.listdir(source) if n not in (".astro", ".vite", ".cache")]
    with concurrent.futures.ThreadPoolExecutor(12) as pool:
        list(pool.map(copy_one, names))


def prepare(tmp, makers):
    """node_modules と、サイトの複製を並行して用意する。"""
    with concurrent.futures.ThreadPoolExecutor(len(makers) + 1) as pool:
        modules = pool.submit(copy_node_modules, tmp)
        trees = [f.result() for f in [pool.submit(m) for m in makers]]
        modules.result()
    return trees


def build(tmp, site):
    env = dict(os.environ, ASTRO_TELEMETRY_DISABLED="1")
    proc = subprocess.run(["node", os.path.join(tmp, "node_modules", "astro", "astro.js"), "build"], cwd=site, env=env,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=BUILD_TIMEOUT)
    return proc.returncode, re.sub(r"\x1b\[[0-9;]*m", "", (proc.stdout or "") + (proc.stderr or ""))


def dist_files(site):
    """dist の {相対パス: 中身のハッシュ}。"""
    dist = os.path.join(site, "dist")
    found = {}
    for base, _dirs, names in os.walk(dist):
        for name in names:
            path = os.path.join(base, name)
            with open(path, "rb") as f:
                found[os.path.relpath(path, dist).replace("\\", "/")] = hashlib.sha256(f.read()).hexdigest()
    return found


def diff(a, b):
    return sorted(set(a) - set(b)), sorted(set(b) - set(a)), sorted(k for k in set(a) & set(b) if a[k] != b[k])


def html_only(files):
    return {k: v for k, v in files.items() if k.endswith(".html")}


def digest(files):
    return hashlib.sha256("\n".join("%s %s" % kv for kv in sorted(files.items())).encode()).hexdigest()[:16]


def show_first_difference(rel, before, after):
    texts = []
    for site in (before, after):
        with io.open(os.path.join(site, "dist", rel), encoding="utf-8", newline="") as f:
            texts.append(f.read())
    at = next((i for i, (x, y) in enumerate(zip(*texts)) if x != y), min(map(len, texts)))
    print("      %s（%d文字目・長さ %d → %d）" % (rel, at, len(texts[0]), len(texts[1])))
    for label, text in zip(("前", "後"), texts):
        print("        %s: %r" % (label, text[max(0, at - 80):at + 160]))


def category_links(site):
    """全ページの /category/ 配下へのリンク {行き先のパス: 件数}。"""
    links = {}
    for path in glob.glob(os.path.join(site, "dist", "**", "*.html"), recursive=True):
        with io.open(path, encoding="utf-8") as f:
            for href in re.findall(r'href="(?:https://kohaku-jikan\.com)?(/category/[^"#?]*)"', f.read()):
                links[href] = links.get(href, 0) + 1
    return links


def check_category_links(label, site, absent):
    links = category_links(site)
    dead = sorted(h for h in links if not os.path.isfile(os.path.join(site, "dist", h.strip("/"), "index.html")))
    check("%s: /category/ へのリンクの行き先がすべてある（%d種類・%d件）" % (label, len(links), sum(links.values())),
          bool(links) and not dead, ", ".join(dead))
    for slug in absent:
        page = os.path.isdir(os.path.join(site, "dist", "category", slug))
        linked = [h for h in links if h.startswith("/category/%s/" % slug)]
        check("%s: 記事0本の %s はページもリンクも無い" % (label, slug), not page and not linked, repr(linked))
    return links


def run_compare(tmp, commit):
    trees = prepare(tmp, [lambda: tree_from_commit(tmp, "base1", commit), lambda: tree_from_commit(tmp, "base2", commit),
                          lambda: tree_from_work(tmp, "work")])
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        results = list(pool.map(lambda s: build(tmp, s), trees))
    for label, (code, out) in zip(("%s 1回目" % commit, "%s 2回目" % commit, "作業ツリー"), results):
        check("ビルドが通る: %s" % label, code == 0, out[-1500:])
    if FAILED:
        return
    base1, base2, work = [dist_files(s) for s in trees]
    for label, files in (("%s 1回目" % commit, base1), ("%s 2回目" % commit, base2), ("作業ツリー", work)):
        html = html_only(files)
        print("    %s: 全%dファイル・HTML %dページ・HTMLの照合値 %s" % (label, len(files), len(html), digest(html)))
    noise = diff(base1, base2)
    print("    同じコミットの2回のビルドの差: 片方だけ %d・中身違い %d" % (len(noise[0]) + len(noise[1]), len(noise[2])))
    for rel in (noise[0] + noise[1] + noise[2])[:20]:
        print("      " + rel)
    only_base, only_work, changed = diff(html_only(base1), html_only(work))
    check("HTML のURL一覧が一致", not only_base and not only_work, repr((only_base + only_work)[:10]))
    check("全ページの HTML が一致", not changed, "%d件 %r" % (len(changed), changed[:10]))
    for rel in changed[:3]:
        show_first_difference(rel, trees[0], trees[2])
    rest = [k for part in diff(base1, work) for k in part if not k.endswith(".html")]
    check("HTML 以外（サイトマップ・画像・CSS・JS）も一致", not rest, "%d件 %r" % (len(rest), rest[:10]))
    check_category_links("作業ツリー", trees[2], WHISKY_CATEGORIES)


def add_article(site, slug, category, drink):
    path = os.path.join(site, "src", "content", "posts", slug + ".md")
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(ARTICLE % {"title": "検証用の仮記事 %s" % slug, "slug": slug, "category": category,
                           "drink": "drink: %s\n" % drink if drink is not None else ""})


def run_script(site, name, *args):
    proc = subprocess.run([sys.executable, os.path.join(site, "scripts", name)] + list(args), capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=120)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def routes(site):
    """複製した wait-for-deploy.sh --routes の確認対象。curl は常に 200 を返すダミーに替える。"""
    fake = os.path.join(os.path.dirname(site), "fakebin")
    os.makedirs(fake)
    with io.open(os.path.join(fake, "curl"), "w", encoding="utf-8", newline="\n") as f:
        f.write("#!/bin/bash\nprintf 200\n")
    script = os.path.join(site, "scripts", "wait-for-deploy.sh")
    with io.open(script, encoding="utf-8") as f:
        text = f.read()
    with io.open(script, "w", encoding="utf-8", newline="\n") as f:
        f.write(text.replace("C:/Claude/Tea_TeaCut/site", site.replace("\\", "/")))
    git_bash = os.path.join(os.path.dirname(os.path.dirname(shutil.which("git"))), "bin", "bash.exe")
    bash = git_bash if os.path.isfile(git_bash) else "bash"
    unix = subprocess.run([bash, "-c", 'cygpath -u "$1"', "_", fake], capture_output=True, text=True).stdout.strip() or fake
    proc = subprocess.run([bash, "-c", 'PATH="$1:$PATH"; export PATH; exec bash "$2" --routes', "_", unix,
                           script.replace("\\", "/")],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    return proc.returncode, re.findall(r"^OK   200  (\S+)", proc.stdout or "", re.M), (proc.stdout or "") + (proc.stderr or "")


def run_cases(tmp):
    plain, whisky, broken, clean = prepare(
        tmp, [lambda name=name: tree_from_work(tmp, name) for name in ("plain", "whisky", "broken", "clean")])
    existing = len(glob.glob(os.path.join(plain, "src", "content", "posts", "*.md")))
    add_article(whisky, "kari-whisky-types", "whisky-types", "whisky")
    add_article(whisky, "kari-whisky-gift", "gift", "whisky")
    with io.open(os.path.join(whisky, "src", "pages", "drink-probe.json.ts"), "w", encoding="utf-8") as f:
        f.write(PROBE)
    add_article(broken, "kari-mismatch", "whisky-types", None)
    add_article(plain, "kari-unknown", "tea-leaves", "coffee")
    add_article(plain, "kari-empty", "tea-leaves", "")
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        whisky_build = pool.submit(build, tmp, whisky)
        broken_build = pool.submit(build, tmp, broken)
        unknown_build = pool.submit(build, tmp, plain)
        (w_code, w_out), (b_code, b_out), (u_code, u_out) = [
            x.result() for x in (whisky_build, broken_build, unknown_build)]

    print("--- a. whisky ＋ whisky-types ---")
    code, out = run_script(whisky, "check-article-portability.py", "kari-whisky-types")
    check("可搬性の検査を通る", code == 0, out)
    peak = (datetime.date.today() + datetime.timedelta(days=60)).isoformat()  # seasons・gift の時期の判定を通す日付
    for category in TEA_CATEGORIES + WHISKY_CATEGORIES:
        code, out = run_script(whisky, "check-topic-duplicate.py", "--category", category, "--peak", peak,
                               "kari-no-daizai", "検証用の仮題")
        check("題材の重複確認が %s で OK を返す" % category, code == 0 and "RESULT: OK" in out, out[-600:])
    code, out = run_script(whisky, "check-topic-duplicate.py", "--category", "whisky-none", "x", "y")
    check("題材の重複確認が categories.ts に無いカテゴリを拒否する", code == 1, out[:300])
    check("ビルドが通る", w_code == 0, w_out[-1500:])
    if w_code == 0:
        check("カテゴリページが出る", os.path.isfile(os.path.join(whisky, "dist", "category", "whisky-types", "index.html")))
        links = check_category_links("1本公開後", whisky, WHISKY_CATEGORIES[1:])
        check("whisky-types へのリンクが出る", links.get("/category/whisky-types/", 0) > 0)
        with io.open(os.path.join(whisky, "dist", "drink-probe.json"), encoding="utf-8") as f:
            rows = json.load(f)
        tea = [r for r in rows if r[1] == "tea"]
        check("既存の%d本がすべて tea" % existing,
              len(tea) == existing and sorted(r[0] for r in rows if r[1] != "tea") == ["kari-whisky-gift", "kari-whisky-types"],
              repr([r for r in rows if r[1] != "tea"][:10]))

    print("--- b. drink 無記入 ＋ whisky-types ---")
    check("ビルドが止まり、記事名が出る", b_code != 0 and "kari-mismatch" in b_out, "code=%s %s" % (b_code, b_out[-1500:]))
    print("\n".join("    " + l for l in b_out.splitlines() if "kari-mismatch" in l or "drink" in l))

    print("--- c. whisky ＋ gift ---")
    code, out = run_script(whisky, "check-article-portability.py", "kari-whisky-gift")
    check("可搬性の検査を通る", code == 0, out)
    check("記事ページが出る", os.path.isfile(os.path.join(whisky, "dist", "posts", "kari-whisky-gift", "index.html")))

    print("--- d. 未知の値 ---")
    for slug in ("kari-unknown", "kari-empty"):
        code, out = run_script(plain, "check-article-portability.py", slug)
        check("%s は検査で NG" % slug, code == 1 and "drink" in out, out)
        print("\n".join("    " + l for l in out.splitlines() if "NG" in l))
    check("ビルドも止まる", u_code != 0, "code=%s" % u_code)

    print("--- wait-for-deploy.sh --routes の確認対象 ---")
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        (_c, plain_routes, plain_out), (_w, whisky_routes, _o) = pool.map(routes, (clean, whisky))
    cats = lambda found: sorted(p.split("/")[2] for p in found if re.match(r"^/category/.", p))
    check("今の記事では従来の6カテゴリ（全%d件）" % len(plain_routes), cats(plain_routes) == TEA_CATEGORIES,
          repr(cats(plain_routes)) + plain_out[-300:])
    check("仮記事を足すと whisky-types だけ増える", cats(whisky_routes) == sorted(TEA_CATEGORIES + ["whisky-types"]),
          repr(cats(whisky_routes)))


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if not (args == ["--cases"] or (len(args) == 2 and args[0] == "--compare")):
        sys.exit(__doc__)
    with tempfile.TemporaryDirectory(prefix="test-drinks-") as tmp:
        if args[0] == "--compare":
            run_compare(tmp, args[1])
        else:
            run_cases(tmp)
    print("")
    if FAILED:
        print("失敗 %d 件: %s" % (len(FAILED), " / ".join(FAILED)))
        sys.exit(1)
    print("すべて OK")


if __name__ == "__main__":
    main()
