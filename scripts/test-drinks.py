# -*- coding: utf-8 -*-
r"""飲みもの（src/data/drinks.ts）とカテゴリの組み合わせ・記事0本のカテゴリの扱いのテスト（D-0358）と、
ピンを出さない飲みものの記事の扱い（D-0359）のテスト。

サイトを一時フォルダへ複製してビルドする。本物の記事フォルダ・dist・台帳には書き込まない。
一時フォルダは終了時に消す（途中で落ちても消す）。

--compare <commit>  そのコミットを2回、今の作業ツリーを1回ビルドし、出力ファイルの一覧と中身を比べる。
                    2回のコミットどうしの差（ビルドのたびに変わる差）も表示する
--cases             仮記事を入れた複製で次を確かめる
  a. drink: whisky ＋ whisky-types … 検査と題材の重複確認を通り、カテゴリページが出る
  b. drink 無記入 ＋ whisky-types  … ビルドが止まり、記事名が出る
  c. drink: whisky ＋ gift         … 検査を通り、記事ページが出る
  d. drink が未知の値               … 検査で NG
  e. 公開開始前（launched が false）… 記事・カテゴリ・/whisky/ のページもリンクも出ない（段4）
  f. 公開開始後                     … /whisky/ とメニューのリンクが出る。お酒へのリンクを出さない記事には出ない。
                                      紅茶の記事の関連記事は、ウイスキーの記事を足しても変わらない（段4）
  あわせて、既存記事がすべて紅茶と扱われること・行き先の無いカテゴリへのリンクが無いこと・
  wait-for-deploy.sh --routes の確認対象（通信はダミー）を確かめる
--no-pin            仮記事・仮のピンmdを入れた複製で、公開前の検査（公開開始前は --dry-run だけ先へ進み、付けない公開は止まる・
                    whisky-glass は3点必須・tags の数値は NG〔D-0361〕・食い違いは NG・公開開始後は
                    ピン無しで合格・紅茶はピンが無いと NG のまま・太字の記号 ** が残る下書きは、紅茶の新規・ウイスキーの
                    新規・改修のどれでも NG〔D-0365〕）、ピン・投稿・動画の経路ごとの除外と拒否、
                    hero だけの依頼文を確かめる（ビルドしない。送信用の値が無いため送信もできない）

使い方:
  python site/scripts/test-drinks.py --compare <commit>
  python site/scripts/test-drinks.py --cases
  python site/scripts/test-drinks.py --no-pin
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


def html_of(site, *parts):
    with io.open(os.path.join(site, "dist", *parts, "index.html"), encoding="utf-8") as f:
        return f.read()


def related_block(html):
    found = re.search(r'<aside class="related".*?</aside>', html, re.S)
    return re.findall(r'href="(/posts/[^"]+)"', found.group(0)) if found else []


def no_alcohol_link_slugs():
    """お酒へのリンクを出さない記事の slug（テンプレートと同じ関数を呼ぶ mjs の出力から取る）。"""
    out = subprocess.run(["node", os.path.join(SCRIPT_DIR, "list-no-alcohol-link-articles.mjs")],
                         capture_output=True, text=True, encoding="utf-8").stdout
    return re.findall(r"^  ([a-z0-9-]+)  ", out, re.M)


def check_drink_pages(before, whisky):
    """before: 公開開始前のまま仮記事を入れた複製 ／ whisky: 公開を始めた複製（どちらもビルド済み）。"""
    print("--- e. 公開開始前 ---")
    exists = lambda site, *parts: os.path.isfile(os.path.join(site, "dist", *parts, "index.html"))
    check("記事・カテゴリ・/whisky/ のページが無い", not any(
        exists(before, *p) for p in (("posts", "kari-whisky-types"), ("category", "whisky-types"), ("whisky",))))
    pages = glob.glob(os.path.join(before, "dist", "**", "*.html"), recursive=True)
    linked = []
    for path in pages:
        with io.open(path, encoding="utf-8") as f:
            if "whisky" in f.read():
                linked.append(path)
    check("どのページにもウイスキーのリンクが無い（%dページ）" % len(pages), len(pages) > 200 and not linked, repr(linked[:3]))
    check("/tea/ は出る", exists(before, "tea"))

    print("--- f. 公開開始後 ---")
    check("/whisky/ が出て、注意表示がボタンより上にある", exists(whisky, "whisky") and
          0 < html_of(whisky, "whisky").find("alcohol-short--hero") < html_of(whisky, "whisky").find('class="drink-hero__button"'))
    check("トップのメニューとカードに /whisky/ がある", html_of(whisky).count('href="/whisky/"') >= 2)
    hidden = no_alcohol_link_slugs()
    wrong = [s for s in hidden if re.search(r'href="[^"]*whisky', html_of(whisky, "posts", s))]
    check("お酒へのリンクを出さない記事%d本に、お酒のリンクが無い" % len(hidden), len(hidden) >= 6 and not wrong, repr(wrong))
    tea = tea_posts(SITE)
    moved = [s for s in tea if related_block(html_of(before, "posts", s)) != related_block(html_of(whisky, "posts", s))]
    check("紅茶の記事%d本の関連記事が、足す前と同じ" % len(tea), len(tea) >= 170 and not moved, repr(moved[:5]))


def run_cases(tmp):
    plain, whisky, broken, clean, before = prepare(
        tmp, [lambda name=name: tree_from_work(tmp, name) for name in ("plain", "whisky", "broken", "clean", "before")])
    for site in (plain, whisky, broken, clean, before):
        keep_tea_posts(site)
        set_launched(site, site is whisky)
    add_article(before, "kari-whisky-types", "whisky-types", "whisky")
    existing = len(glob.glob(os.path.join(plain, "src", "content", "posts", "*.md")))
    add_article(whisky, "kari-whisky-types", "whisky-types", "whisky")
    add_article(whisky, "kari-whisky-gift", "gift", "whisky")
    with io.open(os.path.join(whisky, "src", "pages", "drink-probe.json.ts"), "w", encoding="utf-8") as f:
        f.write(PROBE)
    add_article(broken, "kari-mismatch", "whisky-types", None)
    add_article(plain, "kari-unknown", "tea-leaves", "coffee")
    add_article(plain, "kari-empty", "tea-leaves", "")
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        whisky_build = pool.submit(build, tmp, whisky)
        before_build = pool.submit(build, tmp, before)
        broken_build = pool.submit(build, tmp, broken)
        unknown_build = pool.submit(build, tmp, plain)
        (w_code, w_out), (b_code, b_out), (u_code, u_out) = [
            x.result() for x in (whisky_build, broken_build, unknown_build)]
        n_code, n_out = before_build.result()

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

    check("公開開始前の複製のビルドが通る", n_code == 0, n_out[-1500:])
    if n_code == 0 and w_code == 0:
        check_drink_pages(before, whisky)

    print("--- wait-for-deploy.sh --routes の確認対象 ---")
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        (_c, plain_routes, plain_out), (_w, whisky_routes, _o) = pool.map(routes, (clean, whisky))
    cats = lambda found: sorted(p.split("/")[2] for p in found if re.match(r"^/category/.", p))
    check("今の記事では従来の6カテゴリ（全%d件）" % len(plain_routes), cats(plain_routes) == TEA_CATEGORIES,
          repr(cats(plain_routes)) + plain_out[-300:])
    check("仮記事を足すと whisky-types だけ増える", cats(whisky_routes) == sorted(TEA_CATEGORIES + ["whisky-types"]),
          repr(cats(whisky_routes)))


# --- --no-pin: ピンを出さない飲みものの記事（D-0359） -----------------------------------------

DRAFT = """---
title: %(title)s
slug: %(slug)s
date: 2026-01-10
updated: 2026-01-10
description: 検証用の仮記事です。
tags: [検証用]
hero: /images/koucha-kihon-no-irekata/hero.webp
status: %(status)s
category: %(category)s
%(drink)s---

※当サイトはアフィリエイト広告（楽天アフィリエイト）を利用しています。

検証用の本文です。

## 商品の例

[検証用の商品（楽天市場）](https://hb.afl.rakuten.co.jp/hgc/kensho/?pc=https%%3A%%2F%%2Fitem.rakuten.co.jp%%2Fkensho%%2F1%%2F)

## よくある質問

**Q. グラスはどのように選べばよいですか？**

A. 手に持ったときの重さと口の広さを見比べて、使う場面に合うものを選びます。使う場面を先に決めておくと比べやすくなります。
"""

PIN_MD = """# ピン%(num)d: 検証用

- 審査: 公開可 2026-01-10
- ステータス: 画像生成済み（output/Pin-images/ピン%(num)d 検証用（誘導先 検証用の記事）.png）
- 誘導先URL: https://kohaku-jikan.com/posts/%(slug)s/?utm_source=pinterest&utm_medium=social&utm_campaign=%(slug)s&utm_content=pin%(num)d
ボード: %(board)s

## 画像指示書
- 型: 写真ヒーロー
- 記事連番: %(num)d

## 投稿文
タイトル: 検証用のタイトル
説明文: 検証用の説明文です。 #検証用
- X用説明文: 検証用の説明文です。 #検証用
"""

X_MD = """# 検証用

## XS-%(num)04d
- 予定日: 2027-02-01
- 材料: %(slug)s ＃よくある質問「グラスはどのように選べばよいですか？」
- 本文: グラスは、手に持ったときの重さと口の広さを見比べて選んで。
- 審査: 公開可 2026-01-10
"""

LEFT_BOLD = "検証用の本文です。香りは**産地と製法で変わります。"   # 閉じ忘れの太字（D-0365）
WHISKY, TEA = "kari-whisky-fuyu", "kari-koucha-fuyu"          # 公開中（seasons・台帳に山あり）
WHISKY_DRAFT, TEA_DRAFT = "kari-whisky-shitagaki", "kari-koucha-shitagaki"   # 下書き
WHISKY_PIN, TEA_PIN = 9001, 9002


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def read(path):
    with io.open(path, encoding="utf-8") as f:
        return f.read()


def draft(slug, category, drink, status="draft"):
    return DRAFT % {"title": "検証用の仮記事 %s" % slug, "slug": slug, "category": category, "status": status,
                    "drink": "drink: %s\n" % drink if drink else ""}


def set_launched(site, on=True):
    """ウイスキーの launched だけを on の値にそろえる。戻り値は書き換えた後の値（読めなければ None）。

    公開を始めた後（D-0363）も、公開開始前の動きを確かめられるように、複製の中で false にも戻せるようにしている。"""
    path = os.path.join(site, "src", "data", "drinks.ts")
    text, count = re.subn(r"(slug: 'whisky',.*?\n    launched: )(?:true|false)", r"\g<1>" + ("true" if on else "false"),
                          read(path), count=1, flags=re.S)
    write(path, text)
    return on if count == 1 else None


def tea_posts(site):
    """記事フォルダにある紅茶の記事の slug（drink が無記入か tea）。"""
    paths = glob.glob(os.path.join(site, "src", "content", "posts", "*.md"))
    return sorted(os.path.basename(p)[:-3] for p in paths if not re.search(r"^drink: *(?!tea\b)\S", read(p).split("\n---", 1)[0], re.M))


def keep_tea_posts(site):
    """複製から、紅茶以外の本物の記事を外す（仮記事だけで数や位置を確かめるため）。"""
    tea = set(tea_posts(site))
    for path in glob.glob(os.path.join(site, "src", "content", "posts", "*.md")):
        if os.path.basename(path)[:-3] not in tea:
            os.remove(path)


def no_pin_tree(tmp, name):
    """--no-pin 用の複製。記事は仮記事だけにし、台帳は空にする。.env は送信できない値だけを置く。"""
    site = tree_from_work(tmp, name)
    root = os.path.dirname(site)
    posts = os.path.join(site, "src", "content", "posts")
    for path in glob.glob(os.path.join(posts, "*.md")):
        os.remove(path)
    for rel in ("data/pinterest-boards.md", "data/buffer-channels.tsv", "data/image-variation.tsv", "data/video-runtime.json",
                ".claude/hooks/check-pin-board.py"):
        target = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, *rel.split("/")), target)
    write(os.path.join(root, ".env"), "BUFFER_API_KEY_EXPIRES_AT=2099-01-01\n")
    write(os.path.join(root, "data", "pin-posted.md"), "# 検証用\n")
    for folder in ("pins", "Pin-images"):
        os.makedirs(os.path.join(root, "output", folder))
    peak = (datetime.date.today() + datetime.timedelta(days=40)).strftime("%m-%d")
    write(os.path.join(root, "data", "advance-pin-calendar.tsv"),
          "slug\tpeaks\t根拠\n%s\t%s\t検証用\n%s\t%s\t検証用\n" % (WHISKY, peak, TEA, peak))
    write(os.path.join(posts, WHISKY + ".md"), draft(WHISKY, "seasons", "whisky", "published"))
    write(os.path.join(posts, TEA + ".md"), draft(TEA, "seasons", None, "published"))
    for slug, category, drink in ((WHISKY_DRAFT, "whisky-types", "whisky"), (TEA_DRAFT, "tea-leaves", None),
                                  ("kari-kuichigai", "whisky-types", None), ("kari-kuichigai-2", "tea-leaves", "whisky")):
        write(os.path.join(root, "output", "articles", slug + ".md"), draft(slug, category, drink))
    return site


def ng_lines(out):
    return "\n".join("    " + l for l in out.splitlines() if "NG" in l or "HELD" in l or "拒否" in l)[:900]


def run_code(site, code):
    """複製した scripts を読み込んで code を実行する（ハイフン入りのスクリプトは load() で読む）。"""
    head = ("import importlib.util, os, sys\nS = %r\nsys.path.insert(0, S)\nsys.stdout.reconfigure(encoding='utf-8')\n"
            "def load(name):\n"
            "    spec = importlib.util.spec_from_file_location(name[:-3].replace('-', '_'), os.path.join(S, name))\n"
            "    m = importlib.util.module_from_spec(spec)\n    spec.loader.exec_module(m)\n    return m\n"
            % os.path.join(site, "scripts"))
    proc = subprocess.run([sys.executable, "-c", head + code], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=120)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def run_publish_cases(before, after):
    print("--- 公開前の検査 ---")
    publish = lambda site, slug: run_script(site, "publish-article.py", slug, "--dry-run", "--today", "2027-02-01")
    notice = "公開開始前のため、本番の公開は止まります"
    code, out = publish(before, WHISKY_DRAFT)
    check("公開開始前の --dry-run: ウイスキーの記事はほかのチェックまで進み、注意を出して合格（D-0361）",
          code == 0 and notice in out and "OK  check-anchor-consistency.py" in out and "dry-run 完了" in out, out)
    drafts = os.path.join(os.path.dirname(before), "output", "articles")
    path = os.path.join(drafts, WHISKY_DRAFT + ".md")
    text = read(path)
    code, out = run_script(before, "publish-article.py", WHISKY_DRAFT)
    check("公開開始前の本番: ウイスキーの記事は止まり、下書きも公開側も変わらない",
          code == 1 and "NG  飲みものの公開開始の確認" in out and "OK  check-" not in out and read(path) == text
          and not os.path.exists(os.path.join(before, "src", "content", "posts", WHISKY_DRAFT + ".md")), out)
    print(ng_lines(out))
    write(os.path.join(drafts, "kari-michi.md"), draft("kari-michi", "whisky-types", "coffee"))
    code, out = publish(before, "kari-michi")
    check("未知の飲みものは --dry-run でも止まる", code == 1 and "NG  飲みものの公開開始の確認" in out and notice not in out, out)

    link = "[検証用の商品（楽天市場）](https://hb.afl.rakuten.co.jp/hgc/kensho/?pc=https%3A%2F%2Fitem.rakuten.co.jp%2Fkensho%2F1%2F)"
    for count in (2, 3):
        slug = "kari-glass-%d" % count
        body = draft(slug, "whisky-glass", "whisky")
        assert body.count(link) == 1
        write(os.path.join(drafts, slug + ".md"), body.replace(
            link, "\n\n".join(link.replace("kensho%2F1%2F", "kensho%2F{}%2F".format(n)) for n in range(1, count + 1))))
        code, out = publish(before, slug)
        check("whisky-glass で商品%d点は%s" % (count, "合格" if count == 3 else "NG"),
              code == 0 if count == 3 else (code == 1 and "NG  check-product-link-presence.py" in out), out)
    for slug, tags, ok in (("kari-tag-ng", "[検証用, 2027]", False), ("kari-tag-ok", '[検証用, "2027"]', True)):
        write(os.path.join(drafts, slug + ".md"), draft(slug, "whisky-types", "whisky").replace("tags: [検証用]", "tags: " + tags))
        code, out = publish(before, slug)
        check("tags: %s は%s" % (tags, "合格" if ok else "NG（直し方つき）"),
              code == 0 if ok else (code == 1 and "tagsの値が文字列: NG" in out and '"2027" と引用符で囲んで' in out), out)
    for slug in ("kari-kuichigai", "kari-kuichigai-2"):
        code, out = publish(after, slug)
        check("食い違い（%s）は NG" % slug, code == 1 and "飲みものとカテゴリの組み合わせ: NG" in out, out)
        print(ng_lines(out))
    code, out = publish(after, WHISKY_DRAFT)
    check("公開開始後: ウイスキーの記事はピン無しで合格", code == 0 and "dry-run 完了" in out, out)
    ran = re.findall(r"^  OK  (check-\S+\.py)", out, re.M)
    check("外れるのはピン系の3本だけ", "ピン系の3本" in out and ran == [
        "check-advance-pin-today.py", "check-article-portability.py", "check-product-link-presence.py",
        "check-fact-source.py", "check-fact-source.py", "check-source-fetched.py", "check-alcohol-article.py",
        "check-anchor-consistency.py"], repr(ran))
    code, out = publish(after, TEA_DRAFT)
    check("紅茶の記事はピンが無いと NG のまま", code == 1 and "NG  check-pin-image-style.py" in out, out)
    print(ng_lines(out))

    print("--- 太字の記号 ** の残り（D-0365） ---")
    drafts = os.path.join(os.path.dirname(after), "output", "articles")
    for slug, category, drink in (("kari-futoji-koucha", "tea-leaves", None), ("kari-futoji-whisky", "whisky-types", "whisky")):
        write(os.path.join(drafts, slug + ".md"), draft(slug, category, drink).replace("検証用の本文です。", LEFT_BOLD))
        code, out = publish(after, slug)
        check("新規（%s）: ** が残る下書きは公開前チェックで止まる" % (drink or "紅茶"),
              code == 1 and "NG  check-article-portability.py" in out and "太字の記号の残り: NG" in out, out)
        print(ng_lines(out))
    write(os.path.join(drafts, "kari-futoji-ok.md"), draft("kari-futoji-ok", "whisky-types", "whisky").replace(
        "検証用の本文です。", "選ぶときは**「香り」「渋み」**の2つを見ます。書き方は `**太字**` です。"))
    code, out = publish(after, "kari-futoji-ok")
    check("新規: かっこに接する太字（サイトが太字にする形）と、コードの中の ** は通る", code == 0 and "dry-run 完了" in out, out)


def run_revise_bold_cases(site):
    """改修（--revise）でも、太字の記号が残る下書きが止まるか。公開済みとの比較に git が要るため、複製の中に作る。"""
    print("--- 太字の記号 ** の残り: 改修（D-0365） ---")
    drafts, posts = os.path.join(os.path.dirname(site), "output", "articles"), os.path.join(site, "src", "content", "posts")
    for args in (["init", "-q"], ["add", "src/content/posts"],
                 ["-c", "user.name=test", "-c", "user.email=test@example.com", "commit", "-q", "-m", "test"]):
        subprocess.run(["git", "-c", "core.autocrlf=false", "-C", site] + args, capture_output=True, check=True)
    for slug in (TEA, WHISKY):
        text = read(os.path.join(posts, slug + ".md"))
        for body, ok in ((text.replace("検証用の本文です。", LEFT_BOLD), False), (text.replace("検証用の本文です。", "検証用の本文を直しました。"), True)):
            write(os.path.join(drafts, slug + ".md"), body)
            code, out = run_script(site, "publish-article.py", "--revise", slug, "--dry-run", "--today", "2027-02-01")
            stopped = "NG  check-article-portability.py" in out and "太字の記号の残り: NG" in out
            check("改修（%s）: %s" % (slug, "** が無ければこの検査を通る" if ok else "** が残る下書きは止まる"),
                  "OK  check-article-portability.py" in out if ok else code == 1 and stopped, out)
        os.remove(os.path.join(drafts, slug + ".md"))


def run_route_cases(site):
    root = os.path.dirname(site)
    print("--- ピンを出さない記事の除外・拒否（同じ条件の紅茶と比べる） ---")
    code, out = run_script(site, "check-published-pins-missing.py")
    check("check-published-pins-missing: ウイスキーは警告せず、紅茶は警告する", WHISKY not in out and TEA in out, out)

    boards = re.findall(r"^\|\s*([^|]+?)\s*\|", read(os.path.join(root, "data", "pinterest-boards.md")), re.M)
    board = next(b for b in boards if run_script(site, "check-pin-board-name.py", b)[0] == 0)
    for slug, num, denied in ((WHISKY, WHISKY_PIN, True), (TEA, TEA_PIN, False)):
        text = PIN_MD % {"num": num, "slug": slug, "board": board}
        name = "2026-01-11-pin-%d-%s-01.md" % (num, slug)
        payload = {"tool_name": "Write", "tool_input": {
            "file_path": os.path.join(root, "output", "pins", name), "content": text.replace("- 審査: 公開可 2026-01-10\n", "")}}
        proc = subprocess.run([sys.executable, os.path.join(root, ".claude", "hooks", "check-pin-board.py")],
                              input=json.dumps(payload), capture_output=True, text=True, encoding="utf-8", timeout=60)
        check("check-pin-board.py（フック）: %s" % ("ウイスキーのピンmdは拒否" if denied else "紅茶のピンmdは通す"),
              proc.returncode == (2 if denied else 0) and ("D-0359" in proc.stderr) == denied, proc.stderr)
        write(os.path.join(root, "output", "pins", name), text)   # 以降は、フックを通らずに作られた場合の確認

    held = "HELD_DRINK_NO_PIN: %d " % WHISKY_PIN
    code, out = run_script(site, "post-pins-to-pinterest.py", "--dry-run")   # トークンが無いため通信の前に止まる
    check("post-pins-to-pinterest: ウイスキーは保留、紅茶は対象", held in out and "今回の対象1件" in out, out)
    code, out = run_script(site, "post-pins-to-buffer.py", "--dry-run")
    check("post-pins-to-buffer: ウイスキーは保留、紅茶は対象",
          held in out and "ピン%d: " % TEA_PIN in out and "ピン%d: " % WHISKY_PIN not in out and "（1ピン）" in out, out)
    code, out = run_script(site, "check-pin-posting-status.py")
    check("check-pin-posting-status: 未投稿と分けて出す",
          "PIN_POSTING_" + held in out and "PIN_UNPOSTED: %d\n" % TEA_PIN in out, out)
    code, out = run_script(site, "check-buffer-posting-status.py")
    check("check-buffer-posting-status: 未投稿と分けて出す", "BUFFER_POSTING_" + held in out and "（1ピン" in out, out)

    code, out = run_script(site, "check-advance-pin-today.py")
    check("check-advance-pin-today: 候補は紅茶だけ", "ADVANCE_PIN_NEXT slug=%s" % TEA in out and WHISKY not in out, out)

    code, out = run_script(site, "make-video.py", "next")
    check("make-video next: 題材は紅茶だけ", "NEXT_SLUG: %s" % TEA in out and WHISKY not in out, out)
    code, out = run_script(site, "make-video.py", "next", "--create", WHISKY, "--test")
    check("make-video next --create: ウイスキーは拒否", code == 1 and "拒否" in out and "CREATED" not in out, out)
    video = ("v = load('post-video-pins.py')\npp = load('post-pins-to-pinterest.py')\n"
             "f = {'n': 9, 'guide_url': 'https://kohaku-jikan.com/posts/%s/?utm_campaign=%s&utm_content=video9', 'md_path': 'x/video-9.md',"
             " 'title': 'a', 'description': 'a', 'alt': 'a', 'ai_disclosures': [], 'cover': '0'}\n"
             "for _l, k, _m in v.LIMITS: f.setdefault(k, 'a')\n"
             "try:\n    v.check_fields(f, pp)\n    print('PASS')\nexcept v._Stop as e:\n    print('STOP', e)\n")
    _c, stopped = run_code(site, video % (WHISKY, WHISKY))
    _c, passed = run_code(site, video % (TEA, TEA))
    check("post-video-pins・post-video-to-buffer の検査: ウイスキーは止め、紅茶は通す",
          "STOP" in stopped and "D-0359" in stopped and "D-0359" not in passed, stopped + passed)

    code, out = run_script(site, "post-x-standalone.py", "--candidates", "10")
    check("post-x-standalone --candidates: 材料は紅茶だけ",
          TEA in out and WHISKY not in out and "ピン・SNSを出さない飲みものの記事 1" in out, out)
    for num, slug, ng in ((1, WHISKY, True), (2, TEA, False)):
        md = os.path.join(root, "output", "x-posts", "2027-02-01.md")
        write(md, X_MD % {"num": num, "slug": slug})
        for args in (["--check", md], ["--post", md, "--dry-run"]):
            code, out = run_script(site, "post-x-standalone.py", *args)
            check("post-x-standalone %s: %s" % (args[0], "ウイスキーは拒否" if ng else "紅茶は従来どおり"),
                  ("D-0359" in out) == ng and (code == 1) == ng, "code=%s %s" % (code, out))
        os.remove(md)

    code, out = run_code(site, "m = load('production-run.py')\nprint(m.missing_pin_coverage(%r, [%r]))\nprint(m.missing_pin_coverage(%r, [%r]))"
                         % (root, WHISKY, root, TEA))
    check("production-run: ウイスキーはピン不足に数えない", out.splitlines()[:1] == ["[]"] and "ピン%d" % TEA_PIN in out, out)


def run_hero_cases(site):
    print("--- hero だけの依頼文 ---")
    ledger = os.path.join(os.path.dirname(site), "data", "image-variation.tsv")
    before = read(ledger)
    code, out = run_script(site, "make-image-prompt.py", "--hero-only", WHISKY_DRAFT, "--hero-text", "ウイスキーの選び方",
                           "--prompt-only", "hero")
    words = ["琥珀色の飲みものを紹介する読みもの", "写実的な写真", "自然光", "紅茶の写真と同じ落ち着いた色調", "人物の顔", "飲んでいる場面",
             "実在の銘柄のラベルやロゴ", "車", "子ども", "「ウイスキーの選び方」"]
    check("ウイスキーの依頼文に指定の語がすべて入る", code == 0 and all(w in out for w in words),
          repr([w for w in words if w not in out]) + out)
    check("紅茶のブログの用途・茶葉の指定が入らない", "紅茶と器の暮らし" not in out and "器や茶葉" not in out, out)
    print("\n".join("    " + l for l in out.splitlines()))
    for args in ([WHISKY_DRAFT], ["--advance-pin", WHISKY], ["--replace-pin", WHISKY, str(WHISKY_PIN)]):
        code, out = run_script(site, "pick-image-variation.py", *args)
        check("pick-image-variation %s は拒否" % args[0], code == 1 and "D-0359" in out, out)
    code, out = run_script(site, "make-image-prompt.py", "--hero-only", TEA_DRAFT, "--hero-text", "見出し")
    check("紅茶の記事では --hero-only を使えない", code == 1 and "【" not in out, out)
    check("構図の台帳（連番・4群）が変わらない", read(ledger) == before)
    code, out = run_script(site, "pick-image-variation.py", TEA_DRAFT)
    seqs = [int(x) for x in re.findall(r"^(\d+)\t", before, re.M)]
    check("続けて作る紅茶の記事の連番は、飛ばずに次の番号になる", code == 0 and "article_seq=%d" % (max(seqs) + 1) in out, out)

    folder = os.path.join(os.path.dirname(site), "many")
    for i in range(1, 13):
        write(os.path.join(folder, "kari-%02d.md" % i), draft("kari-%02d" % i, "whisky-types", "whisky").replace(
            "date: 2026-01-10", "date: 2026-01-%02d" % i))
    code, out = run_code(site, "p = load('pick-image-variation.py')\n"
                         "key = lambda r: tuple(r[a] for a in p.AXES)\n"
                         "rows = [key(p.hero_only_row('kari-%%02d' %% i, (%r,))) for i in range(1, 13)]\n"
                         "tea = {key(p.pick_combinations(s)[0]) for s in range(12)}\n"
                         "print(len(set(rows)), len(tea), len(set(rows) & tea), "
                         "all(x != y for a, b in zip(rows, rows[1:]) for x, y in zip(a, b)))" % folder)
    check("hero の構図: 12本続けて重ならず、紅茶の hero とも重ならず、続く記事は4軸とも違う", out.split() == ["12", "12", "0", "True"], out)


def run_no_pin(tmp):
    # 公開前チェックが本文をサイトと同じ変換にかけるため、node_modules も用意する（D-0365）
    before, after = prepare(tmp, [lambda: no_pin_tree(tmp, "before"), lambda: no_pin_tree(tmp, "after")])
    check("公開開始前・公開開始後の2つの複製を作れる", set_launched(before, False) is False and set_launched(after) is True)
    run_publish_cases(before, after)
    run_route_cases(after)
    run_hero_cases(after)
    run_revise_bold_cases(after)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if not (args in (["--cases"], ["--no-pin"]) or (len(args) == 2 and args[0] == "--compare")):
        sys.exit(__doc__)
    with tempfile.TemporaryDirectory(prefix="test-drinks-") as tmp:
        if args[0] == "--compare":
            run_compare(tmp, args[1])
        elif args[0] == "--no-pin":
            run_no_pin(tmp)
        else:
            run_cases(tmp)
    print("")
    if FAILED:
        print("失敗 %d 件: %s" % (len(FAILED), " / ".join(FAILED)))
        sys.exit(1)
    print("すべて OK")


if __name__ == "__main__":
    main()
