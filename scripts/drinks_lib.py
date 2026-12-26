# -*- coding: utf-8 -*-
r"""飲みものの設定（site/src/data/drinks.ts）の読み取りと、ピン・SNSを出してよい記事かの判定を
1か所にまとめた内部ライブラリ（D-0359）。

単体では実行しない。publish-article.py・check-article-portability.py・ピンと投稿と動画のスクリプト・
.claude/hooks/check-pin-board.py がimportして使う。設定の値も飲みものの名前も、各所へ写さない。

規則:
  - 記事の飲みものは frontmatter の drink。無記入は drinks.ts の DEFAULT_DRINK。
  - pinEnabled が false の飲みものの記事は、ピン・X・Threads・動画のどれにも出さない。
    飲みものの値が drinks.ts に無い記事と、pinEnabled が false の飲みものの専用カテゴリを使う記事
    （drink の書き忘れ）も出さない側に倒す。
  - 下書き（output/articles/）と公開中（site/src/content/posts/）の両方を見て、どちらか一方でも
    出さない記事なら出さない。記事がどちらにも無ければ、この判定では止めない（従来の検査に任せる）。
  - drinks.ts を読み取れないときは DrinksError を送出する（呼び出し側は止まる。黙って通さない）。
"""

import os
import re
import unicodedata

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))
DRINKS_TS = os.path.join(ROOT, "site", "src", "data", "drinks.ts")
DRAFTS_DIR = os.path.join(ROOT, "output", "articles")
POSTS_DIR = os.path.join(ROOT, "site", "src", "content", "posts")

HELD_PREFIX = "HELD_DRINK_NO_PIN"
NO_PIN_REASON = "ピン・SNSを出さない飲みものの記事です（site/src/data/drinks.ts の pinEnabled・D-0359）"
HELD_NEXT_ACTION = "投稿しない。output/pins/ のピンmdが誤って作られたものなら消す（drinks.ts の pinEnabled・D-0359）"

NAME_FIX_HINT = "直し方: その語を外す（ピン・SNSに出さない飲みものの名前。drinks.ts の nameWords・D-0360）"
# 飲みものの名前を含むが、飲みものではない語（菓子・料理の名前）
NOT_DRINK_NAME_RE = re.compile(r"バタースコッチ|スコッチエッグ")

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
FRONTMATTER_RE = re.compile(r"\A\ufeff?---\r?\n(.*?)\r?\n---\s*(?:\r?\n|\Z)", re.S)
GUIDE_LINE_RE = re.compile(r"^[\s-]*誘導先URL\s*[:：]\s*(.+)$", re.M)
URL_SLUG_RE = re.compile(r"/posts/([^/?#\s]+)|[?&]utm_campaign=([^&#\s]+)")

_CACHE = {}


class DrinksError(Exception):
    """drinks.ts を想定の形で読み取れない。"""


def _strings(text):
    return re.findall(r"'([^']*)'", text)


def _array(text, name):
    m = re.search(r"\b%s\s*=\s*\[(.*?)\]" % name, text, re.S)
    if not m:
        raise DrinksError("drinks.ts から %s を読み取れません" % name)
    return _strings(m.group(1))


def load_drinks(path=None):
    """drinks.ts を読む。戻り値: {"default": slug, "common": [カテゴリ], "drinks": {slug: 設定}}。
    設定のキーは name・categories・launched・isAlcohol・nameWords・pinEnabled。1件でも欠けていれば DrinksError。"""
    path = path or DRINKS_TS
    if path in _CACHE:
        return _CACHE[path]
    try:
        with open(path, encoding="utf-8") as f:
            text = re.sub(r"^\s*//.*$", "", f.read(), flags=re.M)
    except OSError as e:
        raise DrinksError("drinks.ts を開けません（%s）" % e)
    default = re.search(r"\bDEFAULT_DRINK\s*=\s*'([^']+)'", text)
    block = re.search(r"\bDRINKS\s*=\s*\[\s*(\{.*?\})\s*,?\s*\]\s*;", text, re.S)
    if not default or not block:
        raise DrinksError("drinks.ts から DEFAULT_DRINK・DRINKS を読み取れません")
    drinks = {}
    for body in re.findall(r"\{([^{}]*)\}", block.group(1)):
        def field(pattern, key):
            m = re.search(r"\b%s:\s*%s" % (key, pattern), body, re.S)
            if not m:
                raise DrinksError("drinks.ts の飲みものの設定に %s がありません（%s）" % (key, " ".join(body.split())[:80]))
            return m.group(1)
        drinks[field(r"'([^']+)'", "slug")] = {
            "name": field(r"'([^']+)'", "name"),
            "categories": _strings(field(r"\[(.*?)\]", "categories")),
            "launched": field(r"(true|false)\b", "launched") == "true",
            "isAlcohol": field(r"(true|false)\b", "isAlcohol") == "true",
            "nameWords": _strings(field(r"\[(.*?)\]", "nameWords")),
            "pinEnabled": field(r"(true|false)\b", "pinEnabled") == "true",
        }
    slugs = _array(text, "DRINK_SLUGS")
    if sorted(slugs) != sorted(drinks) or default.group(1) not in drinks:
        raise DrinksError("drinks.ts の DRINK_SLUGS（%s）と DRINKS（%s）を対応づけられません"
                          % ("・".join(slugs), "・".join(drinks)))
    _CACHE[path] = {"default": default.group(1), "common": _array(text, "COMMON_CATEGORIES"), "drinks": drinks}
    return _CACHE[path]


def read_front(path):
    """記事の frontmatter の {キー: 値}。値の引用符と行末のコメントは外す。ファイルが無ければ None。"""
    try:
        with open(path, encoding="utf-8") as f:
            m = FRONTMATTER_RE.match(f.read())
    except FileNotFoundError:
        return None
    values = {}
    for line in (m.group(1) if m else "").splitlines():
        k = re.match(r"^([A-Za-z_]+):\s*(.*)$", line)
        if k:
            values[k.group(1)] = re.sub(r"\s+#.*$", "", k.group(2)).strip().strip("'\"")
    return values


def drink_slug(front):
    """frontmatter の辞書から飲みものの slug を返す（drink の行が無ければ既定の飲みもの）。"""
    return front.get("drink", load_drinks()["default"])


def category_error(drink, category):
    """飲みものとカテゴリの食い違いの説明（正しければ None）。基準は drinks.ts の drinkCategoryError と同じ。"""
    config = load_drinks()
    if drink not in config["drinks"]:
        return "drink が drinks.ts にありません: %s" % drink
    allowed = config["drinks"][drink]["categories"] + config["common"]
    if category in allowed:
        return None
    return "drink=%s（無記入は %s）では category=%s を使えません（使えるのは %s）" % (
        drink, config["default"], category, "・".join(allowed))


def awaiting_launch(front):
    """設定が正しく読めたうえで、公開開始前（launched が false）の飲みものの記事か。未知の飲みものは False。"""
    config = load_drinks()["drinks"].get(drink_slug(front))
    return config is not None and not config["launched"]


def launch_error(front):
    """公開開始前の飲みものの記事なら、その説明（公開してよければ None）。"""
    drink = drink_slug(front)
    config = load_drinks()["drinks"].get(drink)
    if config is None:
        return "drink が drinks.ts にありません: %s" % drink
    if config["launched"]:
        return None
    return "%s（drink: %s）は公開開始前です（site/src/data/drinks.ts の launched が false・D-0359）" % (config["name"], drink)


def front_pins_allowed(front):
    """frontmatter の辞書（drink・category）から、ピン・SNSを出してよい記事かを返す。"""
    drinks = load_drinks()["drinks"]
    own = drinks.get(drink_slug(front))
    if own is None or not own["pinEnabled"]:
        return False
    return not any(front.get("category") in d["categories"] for d in drinks.values() if not d["pinEnabled"])


def pins_allowed(slug, dirs=None):
    """記事 slug のピン・X・Threads・動画を出してよいか。dirs は記事を探すフォルダ（既定は下書きと公開中）。"""
    load_drinks()  # 記事が見つからないときも、設定が読めなければ止める
    if not slug or not SLUG_RE.match(slug):
        return True
    for directory in dirs or (DRAFTS_DIR, POSTS_DIR):
        front = read_front(os.path.join(directory, slug + ".md"))
        if front is not None and not front_pins_allowed(front):
            return False
    return True


def blocked_slug(md_text):
    """ピン・動画のmd本文の誘導先URLが、ピンを出さない記事を指していれば、その slug（無ければ None）。
    URLのパスと utm_campaign の両方を見る（投稿側はどちらからも slug を取るため）。"""
    for value in GUIDE_LINE_RE.findall(md_text or ""):
        for parts in URL_SLUG_RE.findall(value):
            slug = parts[0] or parts[1]
            if not pins_allowed(slug):
                return slug
    return None


def blocked_file(path):
    """ピンmdのファイルについて blocked_slug() を返す。読めなければ None（読めないmdは投稿側の検査が止める）。"""
    try:
        with open(path, encoding="utf-8") as f:
            return blocked_slug(f.read())
    except OSError:
        return None


def name_hits(text, drink):
    """text に出る、飲みもの drink（slug）を指す語のリスト（出た回数だけ並ぶ。無ければ空）。語は drinks.ts の nameWords。
    英字の語は、語の頭から始まるときだけ数える（butterscotch を scotch と数えない）。"""
    words = load_drinks()["drinks"][drink]["nameWords"]
    if not words:
        return []
    plain = NOT_DRINK_NAME_RE.sub("", unicodedata.normalize("NFKC", text or ""))
    pattern = "|".join((r"(?<![A-Za-z])" if w.isascii() else "") + re.escape(w) for w in words)
    return re.findall(pattern, plain, re.I)


def no_pin_names(text):
    """text に出る、ピン・SNSに出さない飲みものの名前（重複なし・出た順）。投稿文の検査に使う（D-0360）。"""
    drinks = load_drinks()["drinks"]
    return list(dict.fromkeys(n for slug, d in drinks.items() if not d["pinEnabled"] for n in name_hits(text, slug)))


def held_line(prefix, nums):
    """「<prefix>: 601, 602 …」形式の1行を返す。"""
    return "%s: %s — %s" % (prefix, ", ".join(str(n) for n in sorted(nums)), NO_PIN_REASON)
