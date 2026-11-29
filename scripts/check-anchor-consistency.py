# -*- coding: utf-8 -*-
r"""記事内のページ内リンク（#見出しID）が実際に生成される見出しIDと一致するかを
機械チェックする（公開前チェックの1本）。

【背景】
比較記事の比較早見表から詳細セクションへのページ内リンクが、実際に生成される
見出しIDと一致しない事象が2026-08-16/17/18の3記事で連続発生した。検出が
quality-reviewer の都度の手作業実測に依存していたため、機械的な停止条件にする。

【見出しIDの生成元】
site/astro.config.mjs が @astrojs/markdown-remark の rehypeHeadingIds を使用しており、
その実装（site/node_modules/@astrojs/markdown-remark/dist/rehype-collect-headings.js）は
github-slugger の同一インスタンスで文書順に slug() を適用し、末尾の "-" を1つ除去する。
本スクリプトはスラッグ生成規則をPython側で再実装せず、記事1本につき1回だけ node を
起動して本物の github-slugger を呼ぶ（規則の二重実装を避けるため）。

【判定】
  対象: frontmatter とコードフェンス（```）内を除いた本文
  停止: 見出しに「**」「[」「`」が含まれる場合（IDの予測が未実測のため不合格にする）
  停止: astro.config.mjs に experimentalHeadingIdCompat がある場合（末尾"-"除去の前提が崩れる）
  不合格: 本文中の Markdown リンク `](#...)` の指すIDが、本文の見出しIDに存在しない場合のみ
  「見出しはあるがリンクが無い」は一般には不合格にしない。ただし例外として、直前の非空行に
  「早見表」を含む表（L049）は、各データ行の1列目に `](#…)` が無ければ不合格にする。
  リンク先の実在は上の一般判定が全リンクに対して行う。公開済み全記事の違反は0件
  （実測）のため --revise でも同じく不合格にする。
  比較表の項目（L049・D-0329）: 「早見表」の語が直前に無い表でも、表の1列目の項目（リンク記法・強調を
  除いた文字列）が、同じ記事の H2・H3 見出しの文字列と一致する（MIN_ITEM_LEN 字以上）か、見出しに含まれる
  （MIN_PARTIAL_ITEM_LEN 字以上。「1月」が「秋（9〜11月）」に当たる型を除く）なら、項目に
  [項目](#見出しID) が要る。ただし項目のセルに、同じ記事に実在する見出し（どの見出しでもよい）への
  アンカーリンクが1つでもあれば通す。無ければ、新規公開は不合格、--revise は【警告】だけで通す
  （既存記事の改修を関係のない表で止めないため）。リンク先IDの実在は上の一般判定が行う。

  表の項目の対象にする見出し・リンク先の見出し（L123）: まとめ・よくある質問・FAQ・Q.・出典・参考・おわりになどの、
  項目の詳細ではない見出しは、項目との照合にも --fix の付与先にも使わない。表の1列目・ヘッダー行からそれらの
  見出しへのリンクがあれば、新規公開は不合格、--revise は【警告】だけで通す。
  商品名を列に並べた表（ヘッダー行の1列目が空）のヘッダー行（L049・D-0040）: 列 k の商品名には、表より後の
  「k. 〜」の詳細見出しへのリンクが要る。その見出しが1つに決まる列にリンクが無い、またはヘッダー行にリンクが
  1つも無ければ、新規公開は不合格、--revise は【警告】だけで通す。

使い方:
  python site/scripts/check-anchor-consistency.py <slug>
  python site/scripts/check-anchor-consistency.py <slug> --revise   比較表の項目の判定を警告にとどめる
  python site/scripts/check-anchor-consistency.py <slug> --fix      下書きの表の1列目へアンカーを自動で付ける（L049）
    対象は下書き（output/articles/<slug>.md）だけ。上のチェックが不合格にする行のうち、1列目にリンクが無く、
    対応する H2・H3 見出し（まとめ・FAQ などを除く）が1つに決まる行だけ [項目](#見出しID) にする。
    商品名を列に並べた表は、ヘッダー行の列 k を「k. 〜」の見出しへ付ける。
    見出しが無い・2つ以上の行は触らず、チェックが従来どおりNGにする。publish-article.py が新規公開（--dry-run を含む）のチェック前に呼ぶ。
    --revise の改修では呼ばない（公開済みの記事を頼まれずに変えないため）。付けた行は1行ずつ出力する。

終了コード: 0=OK（不一致0件、またはページ内リンク0件） / 1=不一致あり、または実行不能
"""

import json
import os
import re
import subprocess
import sys
from urllib.parse import unquote

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DRAFTS_DIR = os.path.join(ROOT, "output", "articles")
POSTS_DIR = os.path.join(ROOT, "site", "src", "content", "posts")
SLUGGER_ENTRY = os.path.join(ROOT, "site", "node_modules", "github-slugger", "index.js")
ASTRO_CONFIG = os.path.join(ROOT, "site", "astro.config.mjs")

NODE_TIMEOUT = 60

# 比較表の項目の判定（L049・D-0329）で対象にする項目の最小文字数。1文字（「水」「氷」等）は
# 多くの見出しに含まれ、見出しとの対応を意味しないため対象にしない。
# 見出しと完全に一致する項目は MIN_ITEM_LEN 字以上、見出しの一部に含まれるだけの項目は
# MIN_PARTIAL_ITEM_LEN 字以上で対象にする（短い語は別の語の一部として含まれやすいため）。
MIN_ITEM_LEN = 2
MIN_PARTIAL_ITEM_LEN = 3
RE_HEADING_H23 = re.compile(r"^(#{2,3}) +(.+?)\s*$")
# 表の項目の「詳細」ではない見出し（まとめ・FAQ・出典など）。表の項目の照合・自動付与の対象にせず、
# 表の1列目・ヘッダー行からこれらの見出しへのリンクは不合格にする（L123）。
RE_NON_DETAIL_HEADING = re.compile(r"^(まとめ|よくある質問|FAQ|Q[.．:：\s\d]|出典|参考|おわりに|はじめに|結論)", re.I)
# 商品名を列に並べた表（ヘッダー行の1列目が空）の列 k に対応する詳細見出し「k. 〜」
RE_NUMBERED_HEADING = re.compile(r"^(\d+)[.．]\s*")
RE_MD_LINK_TEXT = re.compile(r"\[([^\]\[]*)\]\([^)]*\)")
RE_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$")

RE_FRONTMATTER = re.compile(r"\A---\r?\n(.*?\r?\n)---[ \t]*\r?\n", re.S)
RE_FENCE = re.compile(r"^\s{0,3}```")
RE_HEADING = re.compile(r"^(#{1,6}) +(.+?)\s*$")
# Markdown リンクのうち、リンク先が # で始まるものだけ（外部リンクは対象外）
RE_ANCHOR_LINK = re.compile(r"\[([^\]\[]*)\]\(\s*#([^)\s\"']*)")
# 見出しに使われていた場合にIDの予測が保証できないインライン記法。
# 「*」「_」の単体は日本語の見出しで誤検知しうるため対象に含めない。
RE_HEADING_INLINE_MARKUP = re.compile(r"\*\*|\[|`")

# github-slugger を同一インスタンスで文書順に適用し、Astro と同じ末尾"-"除去を行う。
NODE_SCRIPT = r"""
let raw = '';
process.stdin.setEncoding('utf8');
for await (const chunk of process.stdin) raw += chunk;
const input = JSON.parse(raw);
const mod = await import(input.sluggerUrl);
const Slugger = mod.default;
const slugger = new Slugger();
const ids = input.headings.map((text) => {
  let slug = slugger.slug(text);
  if (slug.endsWith('-')) slug = slug.slice(0, -1);
  return slug;
});
process.stdout.write(JSON.stringify(ids));
"""


def out(text=""):
    print(text)


def resolve_path(slug):
    draft = os.path.join(DRAFTS_DIR, "%s.md" % slug)
    if os.path.isfile(draft):
        return draft
    published = os.path.join(POSTS_DIR, "%s.md" % slug)
    if os.path.isfile(published):
        return published
    return None


def io_read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def body_lines(text):
    """frontmatter を除いた本文を [(元ファイルの行番号, 行), ...] で返す。"""
    m = RE_FRONTMATTER.match(text)
    offset = 0
    if m:
        offset = text[: m.end()].count("\n")
        text = text[m.end() :]
    return [(i + offset + 1, line) for i, line in enumerate(text.split("\n"))]


def strip_fences(lines):
    """コードフェンス内の行を除いた [(行番号, 行), ...] を返す。"""
    kept = []
    in_fence = False
    for lineno, line in lines:
        if RE_FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        kept.append((lineno, line))
    return kept


def find_markup_headings(lines):
    """インライン記法を含む見出しを [(行番号, 見出し行の原文), ...] で返す。

    heading_text() で記法を除去した後では検出できないため、必ず除去より前に呼ぶ。
    """
    result = []
    for lineno, line in lines:
        m = RE_HEADING.match(line)
        if m and RE_HEADING_INLINE_MARKUP.search(m.group(2)):
            result.append((lineno, line.rstrip()))
    return result


def find_quick_table_violations(lines):
    """「早見表」を直前の非空行に持つ表で、1列目にページ内リンクが無い行を返す（L049）。

    戻り値: [(行番号, 1列目のテキスト), ...]
    """
    violations = []
    prev_text = ""
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i][1]
        if line.lstrip().startswith("|"):
            block = []
            while i < n and lines[i][1].lstrip().startswith("|"):
                block.append(lines[i])
                i += 1
            if "早見表" in prev_text:
                for ln, row in block[2:]:  # 先頭2行は見出し行・区切り行
                    cells = row.strip().strip("|").split("|")
                    first = cells[0] if cells else ""
                    if not RE_ANCHOR_LINK.search(first):
                        violations.append((ln, first.strip()))
            prev_text = ""
            continue
        if line.strip():
            prev_text = line
        i += 1
    return violations


def plain_cell(cell):
    """表のセルからリンク記法・強調・コードの記号を除いた文字列を返す。"""
    s = RE_MD_LINK_TEXT.sub(r"\1", cell)
    for mark in ("**", "__", "~~", "`", "*"):
        s = s.replace(mark, "")
    return s.strip()


def find_heading_table_items(lines):
    """表の1列目の項目が H2・H3 見出しと一致するか、見出しに含まれるものを返す（L049・D-0329）。

    戻り値: [(行番号, 項目の文字列, [一致した見出しの行番号...], [1列目のリンク先ID...]), ...]
    完全一致の見出しがあればそれだけを、無ければ（項目が MIN_PARTIAL_ITEM_LEN 字以上のとき）
    項目を含む見出しを返す。
    表は「見出し行・区切り行・データ行」の形のものだけを見る。
    """
    headings = detail_headings(lines)
    result = []
    i = 0
    n = len(lines)
    while i < n:
        if not lines[i][1].lstrip().startswith("|"):
            i += 1
            continue
        block = []
        while i < n and lines[i][1].lstrip().startswith("|"):
            block.append(lines[i])
            i += 1
        if len(block) < 3 or not RE_TABLE_SEP.match(block[1][1]):
            continue
        for lineno, row in block[2:]:
            cells = row.strip().strip("|").split("|")
            first = cells[0] if cells else ""
            item = plain_cell(first)
            if len(item) < MIN_ITEM_LEN:
                continue
            matched = [hl for hl, text in headings if item == text]
            if not matched and len(item) >= MIN_PARTIAL_ITEM_LEN:
                matched = [hl for hl, text in headings if item in text]
            if not matched:
                continue
            targets = [unquote(m.group(2)) for m in RE_ANCHOR_LINK.finditer(first)]
            result.append((lineno, item, matched, targets))
    return result


def detail_headings(lines):
    """H2・H3 見出しのうち、表の項目の詳細にあたるもの（まとめ・FAQ・出典などを除く）を返す。

    戻り値: [(行番号, 見出しテキスト), ...]（L123）
    """
    headings = []
    for lineno, line in lines:
        m = RE_HEADING_H23.match(line)
        if m:
            text = heading_text(m.group(2))
            if not RE_NON_DETAIL_HEADING.match(text):
                headings.append((lineno, text))
    return headings


def pick_unique_heading(item, headings, quick):
    """項目に対応する見出しを1つに決める。決まらなければ None（一致なし・2つ以上）。

    完全一致を優先し、無ければ（3字以上の項目に限り）項目を含む見出しを見る。
    項目を含む見出しが2つ以上あるときは、項目で始まる見出し（「グラニュー糖：…」型）が1つだけなら
    それを選ぶ（「1. 製菓用グラニュー糖 1kg」のような別の見出しに含まれるだけの見出しを除く）。
    早見表の行（quick=True）は1文字の項目でも完全一致を対象にする。
    """
    exact = [hl for hl, text in headings if item == text]
    if exact and (quick or len(item) >= MIN_ITEM_LEN):
        return exact[0] if len(exact) == 1 else None
    if len(item) >= MIN_PARTIAL_ITEM_LEN:
        partial = [hl for hl, text in headings if item in text]
        if len(partial) == 1:
            return partial[0]
        if len(partial) > 1:
            prefixed = [hl for hl, text in headings if text.startswith(item)]
            if len(prefixed) == 1:
                return prefixed[0]
    return None


def iter_tables(lines):
    """「見出し行・区切り行・データ行」の形の表を [[(行番号, 行), ...], ...] で返す。"""
    tables = []
    i = 0
    n = len(lines)
    while i < n:
        if not lines[i][1].lstrip().startswith("|"):
            i += 1
            continue
        block = []
        while i < n and lines[i][1].lstrip().startswith("|"):
            block.append(lines[i])
            i += 1
        if len(block) >= 3 and RE_TABLE_SEP.match(block[1][1]):
            tables.append(block)
    return tables


def split_cells(row):
    return row.strip().strip("|").split("|")


def find_header_products(lines):
    """商品名を列に並べた表（ヘッダー行の1列目が空）のヘッダー行の、リンクが要る列を返す（L049）。

    列 k のセルに対応する詳細見出しは、表より後にある「k. 〜」の見出しがちょうど1つのときに決める。
    戻り値: [(ヘッダー行の行番号, 列の位置, セルの原文, リンクの有無, 見出しの行番号 or None, ヘッダー行にリンクが1つも無いか), ...]
    リンクが要るのは、対応する見出しが決まる列、またはヘッダー行にリンクが1つも無い表の列。
    """
    numbered = []
    for lineno, text in detail_headings(lines):
        m = RE_NUMBERED_HEADING.match(text)
        if m:
            numbered.append((lineno, int(m.group(1))))
    result = []
    for block in iter_tables(lines):
        cells = split_cells(block[0][1])
        if len(cells) < 3 or cells[0].strip():
            continue
        filled = [(col, c) for col, c in enumerate(cells) if col >= 1 and c.strip()]
        if len(filled) < 2:
            continue
        no_link_at_all = not any(RE_ANCHOR_LINK.search(c) for _, c in filled)
        last_line = block[-1][0]
        for col, cell in filled:
            cands = [ln for ln, num in numbered if ln > last_line and num == col]
            target = cands[0] if len(cands) == 1 else None
            has_link = bool(RE_ANCHOR_LINK.search(cell))
            if not has_link and (target is not None or no_link_at_all):
                result.append((block[0][0], col, cell.strip(), has_link, target, no_link_at_all))
    return result


def find_anchor_fixes(lines):
    """自動で直せる表の行を返す（L049）。

    対象: 「早見表」を直前の非空行に持つ表の行、または表の1列目の項目が H2・H3 見出しと一致
    （MIN_ITEM_LEN 字以上）か含まれる（MIN_PARTIAL_ITEM_LEN 字以上）行のうち、
    1列目に `](#` のリンクが無く、リンクやかぎ括弧を含まず、対応する見出しが1つに決まるもの。
    対応づける見出しからまとめ・FAQ・出典などは除く（L123）。
    あわせて、商品名を列に並べた表のヘッダー行（find_header_products）も、列に対応する見出しが決まるものを返す。
    戻り値: [(行番号, 列の位置, セルの原文（前後の空白を除く）, 項目, 見出しの行番号), ...]（データ行は列の位置 0）
    """
    headings = detail_headings(lines)
    fixes = []
    for lineno, col, cell, _has_link, target, _none in find_header_products(lines):
        if target is not None and "[" not in cell and "](" not in cell:
            fixes.append((lineno, col, cell, plain_cell(cell), target))
    prev_text = ""
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i][1]
        if not line.lstrip().startswith("|"):
            if line.strip():
                prev_text = line
            i += 1
            continue
        block = []
        while i < n and lines[i][1].lstrip().startswith("|"):
            block.append(lines[i])
            i += 1
        quick = "早見表" in prev_text
        prev_text = ""
        if len(block) < 3 or not (quick or RE_TABLE_SEP.match(block[1][1])):
            continue
        for lineno, row in block[2:]:
            cells = row.strip().strip("|").split("|")
            first = cells[0].strip() if cells else ""
            if not first or "[" in first or "](" in first:
                continue  # 空・既存のリンク（アンカー有無を問わず）は触らない
            item = plain_cell(first)
            if not item:
                continue
            target = pick_unique_heading(item, headings, quick)
            if target is not None:
                fixes.append((lineno, 0, first, item, target))
    return fixes


def fix_anchors(slug):
    """下書き output/articles/<slug>.md の表の1列目へ [項目](#見出しID) を付ける（L049）。

    付けたのは1行ずつ出力する。付けられない行（一致する見出しが無い・2つ以上）は触らず、
    後段のチェックが従来どおりNGにする。戻り値: 終了コード（0=正常・1=実行不能）。
    """
    path = os.path.join(DRAFTS_DIR, "%s.md" % slug)
    if not os.path.isfile(path):
        out("アンカー自動付与: 下書きが見つかりません（output/articles/%s.md）" % slug)
        return 1
    with open(path, encoding="utf-8", newline="") as f:
        text = f.read()
    lines = strip_fences(body_lines(text))
    if find_markup_headings(lines):
        out("アンカー自動付与: スキップ（見出しにインライン記法があり、IDを予測できないため）")
        return 0
    fixes = find_anchor_fixes(lines)
    if not fixes:
        out("アンカー自動付与: 対象なし")
        return 0
    headings = collect_headings(lines)
    ids, reason = slugify_all([t for _, t in headings])
    if ids is None:
        return env_error(reason)
    id_of_line = {ln: anchor_id for (ln, _), anchor_id in zip(headings, ids)}
    raw_lines = text.split("\n")
    done = 0
    for lineno, col, first, item, target in fixes:
        anchor_id = id_of_line.get(target)
        if not anchor_id:
            continue
        raw = raw_lines[lineno - 1]
        m = re.match(r"^(\s*\|)(.*)$", raw, re.S)
        if not m:
            continue
        cells = m.group(2).split("|")
        if col >= len(cells) or cells[col].strip() != first:
            continue
        lead = cells[col][: len(cells[col]) - len(cells[col].lstrip())]
        trail = cells[col][len(cells[col].rstrip()):]
        cells[col] = "%s[%s](#%s)%s" % (lead, first, anchor_id, trail)
        raw_lines[lineno - 1] = m.group(1) + "|".join(cells)
        out("アンカー自動付与: %d行目 / %s列目%s: %s → [%s](#%s)" % (
            lineno, col + 1, "（ヘッダー行）" if col else "", item, first, anchor_id))
        done += 1
    if done:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write("\n".join(raw_lines))
    else:
        out("アンカー自動付与: 対象なし")
    return 0


def check_astro_config():
    """astro.config.mjs の見出しID設定を確認する。問題があれば理由（文字列）を返す。

    注意: ここで拾えるのは設定変更のみで、Astro本体のバージョン更新による
    見出しID生成規則の変更は拾えない。
    """
    try:
        source = io_read(ASTRO_CONFIG)
    except Exception as e:
        return "site/astro.config.mjs を読めませんでした: %s" % e
    if "experimentalHeadingIdCompat" in source:
        return "site/astro.config.mjs に experimentalHeadingIdCompat が指定されています"
    return None


def heading_text(raw):
    """見出し行のMarkdown記法を除き、レンダリング後のテキスト内容へ寄せる。

    rehypeHeadingIds はテキストノードのみを連結するため、強調・リンク等の記法文字は
    IDに影響しない。コードスパン（`...`）の中身はそのまま連結される。
    """
    parts = []
    for i, segment in enumerate(raw.split("`")):
        if i % 2 == 1:  # コードスパンの中身はそのまま
            parts.append(segment)
            continue
        s = segment
        s = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", s)  # 画像 → alt
        s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)  # リンク → テキスト
        s = s.replace("**", "").replace("__", "").replace("~~", "")
        s = s.replace("*", "")
        s = s.replace("{", "${")  # rehype-collect-headings の非コードテキストの扱い
        parts.append(s)
    return "".join(parts)


def collect_headings(lines):
    """[(行番号, 見出しテキスト), ...] を文書順で返す。"""
    result = []
    for lineno, line in lines:
        m = RE_HEADING.match(line)
        if m:
            result.append((lineno, heading_text(m.group(2))))
    return result


def collect_anchor_links(lines):
    """[(行番号, リンクテキスト, 指しているID), ...] を返す。"""
    result = []
    for lineno, line in lines:
        for m in RE_ANCHOR_LINK.finditer(line):
            target = unquote(m.group(2))
            result.append((lineno, m.group(1), target))
    return result


def slugify_all(texts):
    """github-slugger（本物）で文書順にIDへ変換する。失敗時は (None, 理由)。"""
    if not os.path.isfile(SLUGGER_ENTRY):
        return None, "site/node_modules/github-slugger が見つかりません（site で npm install が必要）"
    payload = json.dumps(
        {
            "sluggerUrl": "file:///" + SLUGGER_ENTRY.replace("\\", "/").lstrip("/"),
            "headings": texts,
        },
        ensure_ascii=False,
    )
    try:
        result = subprocess.run(
            ["node", "--input-type=module", "-e", NODE_SCRIPT],
            input=payload.encode("utf-8"),
            capture_output=True,
            timeout=NODE_TIMEOUT,
        )
    except FileNotFoundError:
        return None, "node コマンドが見つかりません"
    except subprocess.TimeoutExpired:
        return None, "node の実行がタイムアウトしました（%d秒）" % NODE_TIMEOUT
    except Exception as e:
        return None, "node の起動に失敗しました: %s" % e

    if result.returncode != 0:
        stderr = result.stderr.decode("utf-8", errors="replace").strip()
        return None, "node が終了コード %d で失敗しました: %s" % (result.returncode, stderr)
    try:
        ids = json.loads(result.stdout.decode("utf-8", errors="replace"))
    except ValueError:
        return None, "node の出力をJSONとして読めませんでした"
    if not isinstance(ids, list) or len(ids) != len(texts):
        return None, "node の出力件数が見出し数と一致しません"
    return ids, None


def env_error(reason):
    out("環境エラー: %s" % reason)
    out("これは記事の問題ではなく実行環境の問題です。ページ内リンクの検証ができないため、")
    out("公開を通さずに中断します。環境を復旧してから再実行してください。")
    return 1


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    args = sys.argv[1:]
    revise = "--revise" in args
    fix = "--fix" in args
    args = [a for a in args if a not in ("--revise", "--fix")]
    if len(args) != 1 or (fix and revise):
        out("使い方: python site/scripts/check-anchor-consistency.py <slug> [--revise | --fix]")
        return 1
    if fix:
        return fix_anchors(args[0])

    slug = args[0]
    path = resolve_path(slug)
    if path is None:
        out("見つかりません: output/articles/%s.md / site/src/content/posts/%s.md" % (slug, slug))
        return 1

    config_problem = check_astro_config()
    if config_problem is not None:
        out("見出しID設定: NG（%s）" % config_problem)
        out("見出しIDの生成規則が変わった可能性があるため、本スクリプトの末尾ハイフン除去処理")
        out("（slug が \"-\" で終わる場合に1つ除去する箇所）の見直しが必要です。")
        out("Astroの実際の挙動を実測し直してから公開してください。")
        return 1

    lines = strip_fences(body_lines(io_read(path)))

    markup_headings = find_markup_headings(lines)
    if markup_headings:
        out("見出しの記法: NG（%d件の見出しにインライン記法が含まれています）" % len(markup_headings))
        for lineno, raw in markup_headings:
            out("  %d行目: %s" % (lineno, raw))
        out("")
        out("Astroが生成するIDの予測と一致するか未実測のため、見出しはプレーンテキストで書いてください")
        out("（「**」「[」「`」を見出しに使わない）。")
        return 1

    table_violations = find_quick_table_violations(lines)
    if table_violations:
        out("早見表のアンカーリンク: NG（%d行の1列目にページ内リンクがありません）" % len(table_violations))
        for lineno, first in table_violations:
            out("  %d行目 / 1列目: %s" % (lineno, first))
        out("早見表の各行は、詳細見出しへの [名前](#見出しID) を1列目に付けてください（L049）。")
        return 1

    links = collect_anchor_links(lines)
    items = find_heading_table_items(lines)
    header_missing = find_header_products(lines)
    if not links and not items and not header_missing:
        out("ページ内リンク: OK（本文にページ内リンクはありません）")
        return 0

    headings = collect_headings(lines)
    ids, reason = slugify_all([text for _, text in headings])
    if ids is None:
        return env_error(reason)

    valid = set(ids)
    id_of_line = {lineno: anchor_id for (lineno, _), anchor_id in zip(headings, ids)}
    bad = [(lineno, text, target) for lineno, text, target in links if target not in valid]

    if bad:
        out("ページ内リンク: NG（%d件中 %d件が存在しない見出しIDを指しています）" % (len(links), len(bad)))
        for lineno, text, target in bad:
            out("  %d行目 / リンクテキスト: %s / 指しているID: #%s" % (lineno, text, target))
        out("")
        out("本文の全見出しID（正しいIDへ書き換える際の参照用）:")
        for (lineno, text), anchor_id in zip(headings, ids):
            out("  %d行目 #%s  ← %s" % (lineno, anchor_id, text))
        return 1

    # 表の1列目・ヘッダー行から、まとめ・FAQ・出典などの詳細ではない見出しへのリンク（L123）
    id_text = {anchor_id: text for (_, text), anchor_id in zip(headings, ids)}
    wrong_targets = []
    for block in iter_tables(lines):
        for r, (lineno, row) in enumerate(block):
            cells = split_cells(row)
            for col, cell in enumerate(cells):
                if col > 0 and r > 0:
                    break
                for m in RE_ANCHOR_LINK.finditer(cell):
                    text = id_text.get(unquote(m.group(2)))
                    if text is not None and RE_NON_DETAIL_HEADING.match(text):
                        wrong_targets.append((lineno, col + 1, m.group(1), text))
    if wrong_targets:
        prefix = "【警告】" if revise else ""
        out(prefix + "表の項目のリンク先: %s（%d件がまとめ・FAQ・出典などの見出しを指しています）" % (
            "警告（--revise のため通します）" if revise else "NG", len(wrong_targets)))
        for lineno, col, text, heading in wrong_targets:
            out("%s  %d行目 / %d列目: %s → %s" % (prefix, lineno, col, text, heading))
        out(prefix + "表の項目の詳細ではない見出しへはリンクを付けず、その項目の詳細の見出しへ付けてください（L123）。")
        if not revise:
            return 1

    if header_missing:
        prefix = "【警告】" if revise else ""
        out(prefix + "商品名の列のヘッダー行のアンカー: %s（%d列に、見出しへのリンクがありません）" % (
            "警告（--revise のため通します）" if revise else "NG", len(header_missing)))
        for lineno, col, cell, _l, target, none_linked in header_missing:
            if target is not None and target in id_of_line:
                out("%s  %d行目 / %d列目: %s → 付けるリンク: [%s](#%s)" % (prefix, lineno, col + 1, cell, cell, id_of_line[target]))
            else:
                out("%s  %d行目 / %d列目: %s → 対応する「%d. 〜」の見出しが決まりません（ヘッダー行にリンクが1つもありません）" % (
                    prefix, lineno, col + 1, cell, col))
        out(prefix + "商品名を列に並べた表は、ヘッダー行の各商品名に、その商品の詳細見出し（「N. 〜」）への [商品名](#見出しID) を付けてください（D-0040・L049）。")
        if not revise:
            return 1

    missing = []
    for lineno, item, matched, targets in items:
        wanted = [id_of_line[hl] for hl in matched if hl in id_of_line]
        if not any(t in valid for t in targets):  # 記事内に実在する見出しへのリンクがあれば、どの見出しでも通す
            missing.append((lineno, item, wanted[0] if wanted else ""))
    if missing:
        prefix = "【警告】" if revise else ""
        head = "比較表の項目と見出しのアンカー: %s（%d行の1列目に、見出しへのリンクがありません）" % (
            "警告（--revise のため通します）" if revise else "NG", len(missing))
        out(prefix + head)
        for lineno, item, anchor_id in missing:
            out("%s  %d行目 / 1列目: %s → 付けるリンク: [%s](#%s)" % (prefix, lineno, item, item, anchor_id))
        out(prefix + "表の1列目の項目が H2・H3 見出しと同じ（または3字以上で見出しに含まれる）ときは、項目に"
            " [項目](#見出しID) を付けてください（L049）。見出しとは別の項目なら、項目名を見出しに含まれない語にします。")
        if not revise:
            return 1
    out("ページ内リンク: OK（%d件すべて見出しIDと一致）" % len(links) if links else
        "ページ内リンク: OK（本文にページ内リンクはありません）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
