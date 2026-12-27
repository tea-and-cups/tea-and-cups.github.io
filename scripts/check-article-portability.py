"""記事の可搬性規約（rules/portability.md・D-0183）を機械的にチェックする。

対象は output/articles/{slug}.md（下書き段階。無ければ site/src/content/posts/{slug}.md）。

チェック項目:
  1. frontmatterのキーが必須9項目と一致しているか（欠落・余分キーの両方を検出）。任意の drink だけは
     あってもよく、値は site/src/data/drinks.ts の DRINK_SLUGS にあるものに限る（D-0358）
  2. categoryが site/src/data/categories.ts の CATEGORY_SLUGS（許可値）のいずれかに収まっているか。
     飲みもの（drink。無記入は紅茶）とカテゴリの組み合わせが、ビルドの判定（drinks.ts の
     drinkCategoryError）と同じ基準で正しいか（D-0359）
  3. 本文（frontmatter除く）が純Markdownのみか（生HTMLタグの疑いを検出。コードブロック内は除外）
  4. 商品リンク（hb.afl.rakuten.co.jp・af.moshimo.com）がMarkdownリンク構文 [text](url) で直書きされているか
  5. hero画像の実ファイルが site/public/ 配下に実在するか（2026-08-15・D-0126。frontmatterに
     heroキーがあるだけでは画像が実際に生成・配置されたことの保証にならないため、画像が無いまま
     quality-reviewer依頼・公開へ進む経路を塞ぐ）
  6. tags の値がすべて文字列か（D-0361。引用符の無い 2027・2027-01-01・true などは YAML で数値・日付・真偽値に
     なり、公開後のビルドが止まる。判定はビルドが使う js-yaml の型の決まりに合わせる）
  7. 太字の記号 ** が画面に残らないか（D-0365）。本文は render-markdown.mjs（サイトと同じ変換）で HTML にして、
     コードの中を除いた文字と画像の説明に ** があれば NG。title・description・tags は変換されずに
     そのまま出るため、** があれば NG。変換を実行できないときも NG にする（黙って通さない）

使い方:
  python site/scripts/check-article-portability.py <slug>

終了コード: 全項目OKなら0、1件でもNGがあれば1
"""

import json
import os
import re
import subprocess
import sys
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drinks_lib  # noqa: E402

REQUIRED_KEYS = [
    "title",
    "slug",
    "date",
    "updated",
    "description",
    "tags",
    "hero",
    "status",
    "category",
]
OPTIONAL_KEYS = ["drink"]

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CATEGORIES_TS = os.path.join(ROOT, "site", "src", "data", "categories.ts")


def resolve_path(slug):
    draft = os.path.join(ROOT, "output", "articles", f"{slug}.md")
    if os.path.isfile(draft):
        return draft
    published = os.path.join(ROOT, "site", "src", "content", "posts", f"{slug}.md")
    if os.path.isfile(published):
        return published
    return None


def load_slugs(path, name):
    m = re.search(name + r"\s*=\s*\[(.*?)\]", io_read(path), re.S)
    if not m:
        return []
    return re.findall(r"'([^']+)'", m.group(1))


def load_category_slugs():
    return load_slugs(CATEGORIES_TS, "CATEGORY_SLUGS")


def io_read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def split_frontmatter(text):
    m = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n(.*)\Z", text, re.S)
    if not m:
        return None, text
    return m.group(1), m.group(2)


def parse_frontmatter_keys(fm_text):
    keys = []
    values = {}
    for line in fm_text.splitlines():
        m = re.match(r"^([a-zA-Z_]+):\s*(.*)$", line)
        if m:
            key = m.group(1)
            keys.append(key)
            values[key] = m.group(2).strip()
    return keys, values


def strip_code_blocks(body):
    # フェンスコードブロック内は誤検知対象から除外する
    return re.sub(r"```.*?```", "", body, flags=re.S)


def check_frontmatter_keys(keys, values):
    missing = [k for k in REQUIRED_KEYS if k not in keys]
    extra = [k for k in keys if k not in REQUIRED_KEYS + OPTIONAL_KEYS]
    detail = []
    if "drink" in keys:
        allowed = list(drinks_lib.load_drinks()["drinks"])
        if values["drink"] not in allowed:
            detail.append(f"drink='{values['drink']}' は許可値（{', '.join(allowed)}）に含まれません")
    ok = not missing and not extra and not detail
    if missing:
        detail.append(f"欠落: {', '.join(missing)}")
    if extra:
        detail.append(f"余分: {', '.join(extra)}")
    return ok, "; ".join(detail)


def check_category(values, allowed_slugs):
    category = values.get("category", "")
    if not allowed_slugs:
        return False, "categories.tsからCATEGORY_SLUGSを読み取れませんでした"
    if category in allowed_slugs:
        return True, ""
    return False, f"category='{category}' は許可値（{', '.join(allowed_slugs)}）に含まれません"


def check_drink_category(values, allowed_slugs):
    drink = drinks_lib.drink_slug(values)
    if drink not in drinks_lib.load_drinks()["drinks"] or values.get("category", "") not in allowed_slugs:
        return True, ""  # 値そのものの誤りは、上の2項目がNGにする
    error = drinks_lib.category_error(drink, values["category"])
    return error is None, error or ""


def check_html_free(body):
    clean = strip_code_blocks(body)
    violations = []
    for i, line in enumerate(clean.splitlines(), start=1):
        for m in re.finditer(r"</?[a-zA-Z][a-zA-Z0-9-]*(?:\s[^<>]*)?>", line):
            violations.append(f"{i}行目: {m.group(0)}")
    ok = not violations
    detail = "; ".join(violations[:5])
    if len(violations) > 5:
        detail += f" 他{len(violations) - 5}件"
    return ok, detail


# 引用符の無い値のうち、js-yaml（Astro が frontmatter を読む部品）が文字列以外にする形。
# yes・no・on・off は js-yaml では文字列のため含めない。
NON_STRING_SCALARS = [
    ("空の値", re.compile(r"(?:~|null|Null|NULL|-)?")),
    ("真偽値", re.compile(r"true|True|TRUE|false|False|FALSE")),
    ("数値", re.compile(
        r"[-+]?(?:0b[01]+|0x[0-9a-fA-F]+|0o[0-7]+|[0-9]+(?:\.[0-9]*)?(?:[eE][-+]?[0-9]+)?)"
        r"|\.[0-9]+(?:[eE][-+]?[0-9]+)?|[-+]?\.(?:inf|Inf|INF)|\.(?:nan|NaN|NAN)")),
    ("日付", re.compile(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
        r"|[0-9]{4}-[0-9]{1,2}-[0-9]{1,2}(?:[Tt]|[ \t]+)[0-9]{1,2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]*)?"
        r"(?:[ \t]*(?:Z|[-+][0-9]{1,2}(?::[0-9]{2})?))?")),
]


def split_tags(fm_text):
    """frontmatter の tags の値を、引用符を付けたままの文字列のリストで返す。読み取れない形なら None。
    [a, b]（複数行も可）と、行頭が - の並びの両方を読む。"""
    m = re.search(r"^tags:[ \t]*(.*(?:\r?\n(?:[ \t]+.*|[ \t]*-.*|\].*|[ \t]*))*)", fm_text, re.M)
    if not m:
        return []
    text = m.group(1).strip()
    if not text.startswith("["):
        lines = [l.strip() for l in text.splitlines() if l.strip() and not l.strip().startswith("#")]
        if not lines or not all(re.match(r"-(?:\s|$)", l) for l in lines):
            return None
        return [re.sub(r"\s+#.*$", "", l[1:]).strip() for l in lines]
    items, current, quote = [], "", None
    for ch in text[1:]:
        if quote:
            current += ch
            quote = None if ch == quote else quote
        elif ch in "\"'" and not current.strip():
            current += ch
            quote = ch
        elif ch in ",]":
            items.append(current.strip())
            current = ""
            if ch == "]":
                return items[:-1] if items[-1] == "" else items  # 末尾の , は値に数えない
        else:
            current += ch
    return None


def check_tags_strings(fm_text):
    items = split_tags(fm_text)
    if items is None:
        return False, "tags を読み取れません。tags: [紅茶, \"2027\"] の形で書いてください"
    detail = []
    for item in items:
        kind = next((name for name, pattern in NON_STRING_SCALARS if pattern.fullmatch(item)), None)
        if kind == "空の値":
            detail.append(f"{item or '（空）'} は空の値です。値を消すか、文字列なら \"{item or '…'}\" と引用符で囲んでください")
        elif kind:
            detail.append(f"{item} は{kind}として読まれ、ビルドが止まります。\"{item}\" と引用符で囲んでください")
    return not detail, "; ".join(detail)


# 商品リンクのホスト。楽天アフィリエイト（D-0260）ともしもアフィリエイトを同等に扱う。
AFFILIATE_HOST_RE = r"(?:af\.moshimo\.com|hb\.afl\.rakuten\.co\.jp)"


def check_affiliate_links_plain(body):
    total = len(re.findall(AFFILIATE_HOST_RE, body))
    if total == 0:
        return True, "該当リンクなし"
    # リンクテキストが画像Markdown `![alt](img)` の場合（CLAUDE.md 5節の商品画像埋め込み形式
    # `[![商品名](画像)](URL)`）にも対応する。画像部分の `]` で閉じ括弧と誤認しないようにする。
    in_link = 0
    for m in re.finditer(r"\[(?:!\[[^\]]*\]\([^)]*\)|[^\[\]])+\]\([^)]*" + AFFILIATE_HOST_RE + r"[^)]*\)", body):
        in_link += len(re.findall(AFFILIATE_HOST_RE, m.group(0)))
    ok = in_link == total
    detail = "" if ok else f"Markdownリンク構文外の出現あり（全{total}件中{total - in_link}件）"
    return ok, detail


def check_hero_exists(values):
    hero = values.get("hero", "")
    if not hero:
        return False, "heroが未設定です"
    path = os.path.join(ROOT, "site", "public", hero.lstrip("/"))
    if os.path.isfile(path):
        return True, ""
    return False, f"hero画像ファイルが実在しません: {hero}"


RENDER_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "render-markdown.mjs")
RENDER_TIMEOUT = 100  # publish-article.py の CHECK_TIMEOUT（120秒）より短くする


def render_bodies(bodies):
    """{キー: 本文} を、サイトと同じ変換で {キー: HTML} にする。戻り値: (HTML の辞書 or None, エラー文言)。"""
    payload = json.dumps([{"id": k, "body": v} for k, v in bodies.items()], ensure_ascii=False)
    try:
        r = subprocess.run(["node", RENDER_SCRIPT], input=payload.encode("utf-8"), capture_output=True,
                           timeout=RENDER_TIMEOUT)
        if r.returncode == 0:
            return json.loads(r.stdout.decode("utf-8")), ""
        lines = [x for x in r.stderr.decode("utf-8", "replace").splitlines() if "Error" in x]
        return None, lines[0].strip() if lines else f"終了コード {r.returncode}"
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return None, str(e)


class _LeftoverBold(HTMLParser):
    """コード（code・pre）の外に残る ** を、前後の文字と一緒に集める。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.code_depth = 0
        self.found = []

    def _add(self, text):
        for m in re.finditer(r"\*\*", text):
            self.found.append(re.sub(r"\s+", " ", text[max(0, m.start() - 10):m.end() + 12]).strip())

    def handle_starttag(self, tag, attrs):
        self.code_depth += tag in ("code", "pre")
        for name, value in attrs:
            if name in ("alt", "title") and value:
                self._add(value)

    def handle_endtag(self, tag):
        if tag in ("code", "pre"):
            self.code_depth = max(0, self.code_depth - 1)

    def handle_data(self, data):
        if not self.code_depth:
            self._add(data)


def check_leftover_bold(fm_text, body, html=None):
    """太字の記号 ** が画面に残らないか。html を渡さなければ、ここで変換する。"""
    detail = []
    raw = [line.strip()[:30] for line in fm_text.splitlines() if "**" in line]
    if raw:
        detail.append(f"frontmatter に ** があります（変換されずにそのまま出るため、消してください）: {'、'.join(raw)}")
    if html is None:
        rendered, error = render_bodies({"body": body})
        if rendered is None:
            return False, "; ".join(detail + [
                f"本文をサイトと同じ変換にかけられません（site で npm install が必要な場合があります）: {error}"])
        html = rendered["body"]
    parser = _LeftoverBold()
    parser.feed(html)
    parser.close()
    if parser.found:
        shown = "、".join(f"「{x}」" for x in parser.found[:5])
        rest = f" 他{len(parser.found) - 5}か所" if len(parser.found) > 5 else ""
        detail.append(f"太字の記号 ** が画面に残ります: {shown}{rest}。"
                      "** が対になっているか、** のすぐ内側に空白が無いかを直してください")
    return not detail, "; ".join(detail)


def check_article(path, allowed_slugs, html=None):
    """1記事分のチェックを実行し、[(項目名, ok, detail), ...] を返す。
    html: 本文を render_bodies() で変換済みならその HTML（多くの記事を調べるとき、変換を1回にまとめるため）。

    check-all-articles-portability.py から共通利用するために、
    main() の判定ロジック本体をここへ切り出したもの（判定ロジックの二重管理を避けるため）。
    """
    text = io_read(path)
    fm_text, body = split_frontmatter(text)
    if fm_text is None:
        return [("frontmatter", False, "frontmatterが見つかりません（--- で始まっていません）")]

    keys, values = parse_frontmatter_keys(fm_text)

    results = []
    results.append(("frontmatter必須9項目", *check_frontmatter_keys(keys, values)))
    results.append(("category(許可値)", *check_category(values, allowed_slugs)))
    results.append(("飲みものとカテゴリの組み合わせ", *check_drink_category(values, allowed_slugs)))
    results.append(("tagsの値が文字列", *check_tags_strings(fm_text)))
    results.append(("本文の純Markdown性", *check_html_free(body)))
    results.append(("商品リンクのURL直書き", *check_affiliate_links_plain(body)))
    results.append(("hero画像の実在", *check_hero_exists(values)))
    results.append(("太字の記号の残り", *check_leftover_bold(fm_text, body, html)))
    return results


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)

    slug = sys.argv[1]
    path = resolve_path(slug)
    if path is None:
        print(f"見つかりません: output/articles/{slug}.md / site/src/content/posts/{slug}.md")
        sys.exit(1)

    allowed_slugs = load_category_slugs()
    results = check_article(path, allowed_slugs)

    ng_count = 0
    for name, ok, detail in results:
        if ok:
            print(f"{name}: OK")
        else:
            ng_count += 1
            print(f"{name}: NG - {detail}")

    print(f"総合: {'OK' if ng_count == 0 else f'NG（{ng_count}件）'}")
    sys.exit(0 if ng_count == 0 else 1)


if __name__ == "__main__":
    main()
