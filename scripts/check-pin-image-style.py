"""Pin画像（pin1〜3）の「型」（image_style）を機械確認する（D-0062）。

確認内容:
  1. 記録漏れチェック（最優先）: 対象記事のpin1〜3のimage_style列が3つとも
     埋まっているか。1つでも空欄なら `--set-style` の実行忘れとしてエラーにする。
     （--set-styleは型を選定した後の別ステップのため、忘れても他の処理は正常に
     流れてしまい、台帳が空欄のままpushされる。空欄の行は次回以降の重複除外
     計算からも無視されるため、除外の仕組み自体が徐々に効かなくなる。
     よって空欄そのものを機械的に止める）
  2. 重複チェック（1を通過した場合のみ実施）:
     - 対象記事のpin1〜3の型が3つとも異なるか
     - 直近2記事（対象記事を含まない直前2記事・image_styleが空欄の行は
       計算対象外）で使われた型と重複していないか
     pick-image-variation.py 側で候補不足による緩和（直近1記事のみの除外／
     除外なし）が発生する状態の場合は、重複を警告のみに留めエラーにしない。
     緩和の有無は台帳の内容から同じロジックで再計算して判定する。
     条件（情報量×CTAの4群・D-0152）は piv.conditions_for_slug() から引く。判定に効くのは
     情報量条件だけで、CTAの有無は型の選定に影響しない（CTAありでもpin1〜3の3枚すべてに
     同じ帯を入れるため、型の重複判定は変わらない）。CTA条件は参考として出力に表示する。
  3. Pin投稿文の数量表記チェック（D-0126）: output/pins/配下の対象記事のPin
     投稿文ファイル（「## 投稿文」節）に、漢数字2文字以上＋単位（ml/ミリリットル/
     cc/円/度/分/秒/個/枚/杯/人）が直後に続く表記がないか検査する。
     検知したらNG（「五百ミリリットル」等、本来アラビア数字で書くべき数量表記）。
     漢数字1文字＋単位（「一杯」「一枚」「十分」等の慣用表現・数量の断定ではない
     ことが多い）は実測（reports/2026-08-15-5.md）で誤検知の主因だったため対象外
     とする。対象記事のPin投稿文ファイルが見つからない場合はこの節をスキップする
     （画像生成前などファイル未作成の段階でこのチェックを走らせるケースがあるため）。
  4. Pin先頭文言の疑問形チェック（GD-0036前半・ピン352以降）。ただし実験B（EX-0011・D-0343）の範囲内の1件目
     （ピン503以降・ピンmdの末尾が -01）だけ疑問形を通す。範囲・切り替えは make-image-prompt.py の
     HEAD_QUESTION_EXPERIMENT_*（False で例外が外れる）。2件目以降・範囲外・先行ピン・差し替えピンは従来どおりNG。
  4-2. Pin先頭文言の予告チェック（W42監査の採用指示・GD-0039・ピン360以降）: 先頭文言（最初の「…」）が
     「数字＋つの＋（基準・ポイント・コツ・方法・理由・違い・条件・選び方）」を含むものはNG
     （答えを示さず、数を予告するだけの文言のため）。
  4-3. Pin先頭の予告型チェック（W43監査の採用指示・GD-0053・ピン370以降）: 画像の先頭文言と、
     投稿文（「## 投稿文」節）の1行目（「タイトル:」の値と「説明文:」の最初の1文）の末尾が
     「まとめました・まとめ・紹介します・ご紹介・解説します・調べました・チェック」、または
     「疑問」（疑問に答えます等を含む）で終わる予告型ならNG。調べ方・案内だけで答えを渡さない先頭を止める。
     4・4-2 の判定は変えない。
  5. Pin画像の「琥珀時間」合成チェック（GD-0036後半・D-0274・ピン352以降）:
     output/Pin-images/ の画像（PNG）に、後処理で合成した目印（tEXtチャンク）が
     入っているかを検査する。目印は copy-pin-image.sh が配置時に入れる。目印が無い・
     画像が見つからない場合はNG（生の cp で置いた、または配置前の可能性）。
     目印のキー名と読み取りは hero-to-webp.py を唯一の定義元とする。
  6. 助言の出典チェック（S-0037 候補B・2026-11-29・ピン479以降）: 出典の無い助言がピンに写って出ていく
     経路を止める。対象の欄は 画像の文字（テキストオーバーレイの「」内）・タイトル・説明文（ハッシュタグ除く）・
     X用説明文・Threads用問いかけ。助言らしい文＝ピン内のどこかに話題の語があり、その文に述語がある
     （--advice と同じ形・疑問文は除く）。誘導先の記事の助言ブロックに2文字の重なり（しきい値0.5）で照合し、
     照合できない、または照合したブロックが出典も処置も無い（未処置）ならNG。直し方は「ピンから助言の文を外す」。
     ピン563以降は、1つの文にカフェインの語と摂取の注意の語がある文も照合し、照合したブロックに出典か処置が
     無ければ、助言の候補でないブロックでもNG（D-0357）。
     判定・照合は check-fact-source.py の send_advice_sentences・advice_match が唯一の定義元（Cの
     post-x-standalone.py と共有）。--advance-pin の検査は advice_check=False で外せる
     （check-advance-pin-today.py が過去の日付を判定するときだけ使う）。
  7. 薬剤を勧める投稿文の注意書き（L154・ピン542以降）: ピンから作る X・Threads の投稿文（組み立ては
     post-pins-to-buffer.py）に漂白剤類の語があるのに、製品の表示・説明書の注意が無いものはNG。
     画像の文字・Pinterest の説明文は対象外。語の一覧と判定は check-fact-source.py の
     chemical_caution_hits（post-x-standalone.py と共有）。先行ピン・差し替えピンのモードでも見る。
  8. ピン・SNSに出さない飲みものの名前（D-0360・ピン563以降）: 画像の文字・タイトル・説明文・X用説明文・
     Threads用問いかけに、ウイスキー等の名前（drinks.ts の nameWords）があればNG。先行ピン・差し替えピンの
     モードでも見る。

先行ピンのモード（--advance-pin <ピン番号>・D-0256・D-0275）:
  先行ピン（ピンmdに「- 先行ピン作成日:」行があるもの）は既存記事へ足す1枚で、台帳に行を
  持たない。このモードは台帳の有無を見ず、その1枚だけに次を適用する: 型がピンmdに書かれ、
  その記事の他のピン・直近の先行ピンと重ならないこと／上の3・4・5（数量表記・先頭文言の
  疑問形・右下の合成の目印）。記事単位の検査（slug指定）は先行ピンのファイルを対象から外す。
  差し替えピン（「- 差し替え元ピン:」行があるもの・D-0282）もこのモードで検査できる
  （check-replacement-pins.py --verify が呼ぶ）。

使い方:
  python site/scripts/check-pin-image-style.py <slug>
  python site/scripts/check-pin-image-style.py --advance-pin <ピン番号>
  python site/scripts/check-pin-image-style.py --survey-head-preview <開始ピン> <終了ピン>
    （読み取り専用。範囲内のピンのうち、4-2 の予告に当たる先頭文言の件数と文言を出す）
  python site/scripts/check-pin-image-style.py --survey-head-forecast <開始ピン> <終了ピン>
    （読み取り専用。範囲内のピンのうち、4-3 の予告型に当たる先頭の件数と文言を出す）
  python site/scripts/check-pin-image-style.py --survey-advice <開始ピン> <終了ピン>
    （読み取り専用。開始ピン番号（479）に関係なく範囲内のピンを全件見て、6 の助言の検査にかかるものを出す）
"""

import glob
import importlib.util
import os
import re
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# 型プール・台帳の読み書きロジックは pick-image-variation.py を唯一の定義元とする
# （ファイル名にハイフンを含むため通常のimportができず、importlibで読み込む）
_spec = importlib.util.spec_from_file_location(
    "pick_image_variation", os.path.join(SCRIPT_DIR, "pick-image-variation.py")
)
piv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(piv)

# 合成済みの目印（キー名・読み取り）は hero-to-webp.py を唯一の定義元とする（D-0274）
_spec_h2w = importlib.util.spec_from_file_location(
    "hero_to_webp", os.path.join(SCRIPT_DIR, "hero-to-webp.py")
)
h2w = importlib.util.module_from_spec(_spec_h2w)
_spec_h2w.loader.exec_module(h2w)

# 助言の判定・記事のブロックとの照合は check-fact-source.py を唯一の定義元とする（S-0037 候補B）
_spec_fs = importlib.util.spec_from_file_location(
    "check_fact_source", os.path.join(SCRIPT_DIR, "check-fact-source.py")
)
fs = importlib.util.module_from_spec(_spec_fs)
_spec_fs.loader.exec_module(fs)

if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
import drinks_lib  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))
PINS_DIR = os.path.join(ROOT, "output", "pins")
PIN_IMAGES_DIR = os.path.join(ROOT, "output", "Pin-images")
ADVANCE_PIN_OPT = "--advance-pin"

# 漢数字2文字以上＋単位。1文字（「一杯」「一枚」「十分」等の慣用表現）は誤検知の
# 主因だったため対象外にする（実測・reports/2026-08-15-5.md、D-0126）。
KANJI_QUANTITY_RE = re.compile(
    r"[〇一二三四五六七八九十百千]{2,}(?:ml|ミリリットル|cc|円|度|分|秒|個|枚|杯|人)"
)


# Pinの先頭文言＝画像指示書「- テキストオーバーレイ:」行の最初の「…」（GD-0036・前半）。
# 末尾が「？」「?」の疑問形はNG。既存ピンを止めないため、ピン352以降だけを対象にする。
HEAD_QUESTION_FROM_PIN = 352
RE_PIN_NUMBER = re.compile(r"-pin-(\d+)-")
RE_OVERLAY_LINE = re.compile(r"^- テキストオーバーレイ:\s*(.*)$", re.M)
RE_FIRST_QUOTED = re.compile(r"「([^」]*)」")


def head_text_of(content):
    """ピンmdの先頭文言（最初の「…」の中身）を返す。無ければ None。"""
    m = RE_OVERLAY_LINE.search(content)
    if not m:
        return None
    q = RE_FIRST_QUOTED.search(m.group(1))
    return q.group(1).strip() if q else None


def is_head_question(text):
    return text is not None and text.endswith(("？", "?"))


_MIP_CACHE = []


def _load_make_image_prompt():
    """make-image-prompt.py を読み込む（1プロセスにつき1回）。実験B（D-0343）の定数・判定の唯一の定義元。"""
    if not _MIP_CACHE:
        spec = importlib.util.spec_from_file_location(
            "make_image_prompt", os.path.join(SCRIPT_DIR, "make-image-prompt.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MIP_CACHE.append(mod)
    return _MIP_CACHE[0]


def head_question_experiment_exempt(name):
    """実験B（EX-0011・D-0343）の範囲内の1件目か。範囲内の1件目だけ、画像の最初の文言の疑問形を許す。
    切り替え・開始ピン・「1件目」の定義は make-image-prompt.py の定数（HEAD_QUESTION_EXPERIMENT_*）が正本。
    タイトル1行目には疑問形の検査が元から無く（この検査は画像の最初の文言だけを見る）、例外は要らない。"""
    m = RE_PIN_NUMBER.search(name)
    if not m:
        return False
    return _load_make_image_prompt().head_question_experiment_applies(int(m.group(1)), name)


def check_head_question(slug, files=None):
    """ピン352以降の先頭文言が疑問形でないかを検査する。戻り値: NGメッセージのリスト。
    ただし実験Bの範囲内の1件目（ピン503以降・末尾 -01）は疑問形を許す（D-0343・戻し方は make-image-prompt.py の定数）。

    files を渡すと、slug から探す代わりにそのファイルだけを検査する（先行ピンのモード用）。
    """
    if files is None:
        files = find_pin_files(slug)
    ng_messages = []
    checked = 0
    exempted = []
    for path in files:
        name = os.path.basename(path)
        m = RE_PIN_NUMBER.search(name)
        if not m or int(m.group(1)) < HEAD_QUESTION_FROM_PIN:
            continue
        checked += 1
        with open(path, encoding="utf-8") as f:
            head = head_text_of(f.read())
        if is_head_question(head):
            if head_question_experiment_exempt(name):
                exempted.append(name)
                print("  OK（実験B・範囲内の1件目）: %s: 先頭文言「%s」は問いかけ型（D-0343）" % (name, head))
                continue
            print("  [NG] %s: 先頭文言「%s」が疑問形です（答えの文言にする・GD-0036）" % (name, head))
            ng_messages.append("%s: 先頭文言「%s」が疑問形" % (name, head))
    if not ng_messages and not exempted:
        print("  OK: ピン%d以降の対象%d件に疑問形の先頭文言なし" % (HEAD_QUESTION_FROM_PIN, checked))
    return ng_messages


# 先頭文言が「3つの基準」のように数を予告するだけで答えを示さない形（W42監査の採用指示・GD-0039）。
# 既存ピンを止めないため、ピン360以降だけを対象にする。
HEAD_PREVIEW_FROM_PIN = 360
RE_HEAD_PREVIEW = re.compile(
    r"[0-9０-９一二三四五六七八九十]+つの(?:基準|ポイント|コツ|方法|理由|違い|条件|選び方)"
)


def is_head_preview(text):
    return text is not None and RE_HEAD_PREVIEW.search(text) is not None


def check_head_preview(slug, files=None):
    """ピン360以降の先頭文言が「数字＋つの＋…」の予告だけでないかを検査する。戻り値: NGメッセージのリスト。

    files を渡すと、slug から探す代わりにそのファイルだけを検査する（先行ピンのモード用）。
    """
    if files is None:
        files = find_pin_files(slug)
    ng_messages = []
    checked = 0
    for path in files:
        name = os.path.basename(path)
        m = RE_PIN_NUMBER.search(name)
        if not m or int(m.group(1)) < HEAD_PREVIEW_FROM_PIN:
            continue
        checked += 1
        with open(path, encoding="utf-8") as f:
            head = head_text_of(f.read())
        if is_head_preview(head):
            print("  [NG] %s: 先頭文言「%s」は数を予告するだけで答えを示していません"
                  "（「3つの基準」ではなく、その基準そのもの・結論を書く）" % (name, head))
            ng_messages.append("%s: 先頭文言「%s」が予告だけ" % (name, head))
    if not ng_messages:
        print("  OK: ピン%d以降の対象%d件に予告だけの先頭文言なし" % (HEAD_PREVIEW_FROM_PIN, checked))
    return ng_messages


def survey_head_preview(first, last):
    """範囲内のピンのうち、予告に当たる先頭文言を出す（読み取り専用）。"""
    hits = []
    total = 0
    for path in sorted(glob.glob(os.path.join(PINS_DIR, "*.md"))):
        m = RE_PIN_NUMBER.search(os.path.basename(path))
        if not m or not (first <= int(m.group(1)) <= last):
            continue
        total += 1
        with open(path, encoding="utf-8") as f:
            head = head_text_of(f.read())
        if is_head_preview(head):
            hits.append((int(m.group(1)), head))
    print("範囲 ピン%d〜%d: ピンmd %d件中 該当 %d件" % (first, last, total, len(hits)))
    for num, head in sorted(hits):
        print("  ピン%d: 「%s」" % (num, head))


# 先頭が「〜をまとめました」「〜をご紹介します」のように、調べ方・案内だけで終わり答えを渡さない予告型
# （W43監査の採用指示・GD-0053）。既存ピンを止めないため、ピン370以降だけを対象にする。
# 検査する先頭は2つ: 画像の先頭文言（最初の「…」）と、投稿文（「## 投稿文」節）の1行目
# （「タイトル:」の値と、「説明文:」の最初の1文）。末尾（句読点・記号を除く）が次の語で終われば予告型。
HEAD_FORECAST_FROM_PIN = 370
FORECAST_ENDINGS = (
    "まとめました", "まとめ", "紹介します", "ご紹介", "解説します", "調べました", "チェック",
)
# 「疑問」を主語にした予告。「ペアカップの疑問」のように疑問で終わる先頭と、
# 「疑問に答えます」「疑問を解消します」のように疑問を受ける案内で終わる文（まとめ・紹介系の末尾は上で拾う）
RE_FORECAST_DOUBT = re.compile(r"疑問(?:に答え(?:ます|る)|を(?:解消|整理|解説)(?:します|する))?$")
RE_TRAILING_MARKS = re.compile(r"[\s。．.、，,！!～〜~…・」』）)]+$")
RE_POST_SECTION = re.compile(r"## 投稿文\n(.*?)(?:\n## |\Z)", re.S)
RE_POST_TITLE = re.compile(r"^タイトル:\s*(.*)$", re.M)
RE_POST_BODY = re.compile(r"^説明文:\s*(.*)$", re.M)


def is_forecast_text(text):
    """末尾が予告型の語（FORECAST_ENDINGS）か、「疑問」で終わる（または疑問を受ける案内で終わる）か。"""
    if not text:
        return False
    plain = RE_TRAILING_MARKS.sub("", text.strip())
    return plain.endswith(FORECAST_ENDINGS) or RE_FORECAST_DOUBT.search(plain) is not None


def post_first_lines(content):
    """投稿文の1行目として検査する文を [(ラベル, 文)] で返す（タイトルと、説明文の最初の1文）。"""
    section = RE_POST_SECTION.search(content)
    if not section:
        return []
    out = []
    title = RE_POST_TITLE.search(section.group(1))
    if title and title.group(1).strip():
        out.append(("投稿文タイトル", title.group(1).strip()))
    body = RE_POST_BODY.search(section.group(1))
    if body and body.group(1).strip():
        first = re.split(r"(?<=[。！？!?])", body.group(1).strip(), maxsplit=1)[0]
        out.append(("投稿文1文目", first.split(" #")[0].strip()))
    return out


def forecast_hits(content):
    """ピンmdの内容から、予告型に当たる先頭を [(ラベル, 文)] で返す（画像の先頭文言＋投稿文の1行目）。"""
    hits = []
    head = head_text_of(content)
    if is_forecast_text(head):
        hits.append(("画像の先頭文言", head))
    hits.extend((label, text) for label, text in post_first_lines(content) if is_forecast_text(text))
    return hits


def check_head_forecast(slug, files=None):
    """ピン370以降の先頭（画像の先頭文言・投稿文の1行目）が予告型でないかを検査する。戻り値: NGメッセージのリスト。

    files を渡すと、slug から探す代わりにそのファイルだけを検査する（先行ピンのモード用）。
    """
    if files is None:
        files = find_pin_files(slug)
    ng_messages = []
    checked = 0
    for path in files:
        name = os.path.basename(path)
        m = RE_PIN_NUMBER.search(name)
        if not m or int(m.group(1)) < HEAD_FORECAST_FROM_PIN:
            continue
        checked += 1
        with open(path, encoding="utf-8") as f:
            hits = forecast_hits(f.read())
        for label, text in hits:
            print("  [NG] %s: %s「%s」は調べ方・案内で終わる予告型です"
                  "（結論を先に書く。条件つきでも選び方の答えを一文で置く・GD-0053）" % (name, label, text))
            ng_messages.append("%s: %s「%s」が予告型" % (name, label, text))
    if not ng_messages:
        print("  OK: ピン%d以降の対象%d件に予告型の先頭なし" % (HEAD_FORECAST_FROM_PIN, checked))
    return ng_messages


def survey_head_forecast(first, last):
    """範囲内のピンのうち、予告型（4-3）に当たる先頭を出す（読み取り専用）。"""
    found = []
    total = 0
    for path in sorted(glob.glob(os.path.join(PINS_DIR, "*.md"))):
        m = RE_PIN_NUMBER.search(os.path.basename(path))
        if not m or not (first <= int(m.group(1)) <= last):
            continue
        total += 1
        with open(path, encoding="utf-8") as f:
            for label, text in forecast_hits(f.read()):
                found.append((int(m.group(1)), label, text))
    pins = sorted({num for num, _, _ in found})
    print("範囲 ピン%d〜%d: ピンmd %d件中 該当 %d件（該当箇所 %d）" % (first, last, total, len(pins), len(found)))
    for num, label, text in sorted(found):
        print("  ピン%d [%s]: 「%s」" % (num, label, text))


# Pin画像のファイル名「ピン{番号} …」（rules/image-generation-flow.md 1-2）から番号を取る。
RE_PIN_IMAGE_NUMBER = re.compile(r"^ピン(\d+)")
COPY_PIN_IMAGE_CMD = 'bash "C:/Claude/Tea_TeaCut/site/scripts/copy-pin-image.sh" <Downloads内のファイル名> <配置後のファイル名>'


def check_brand_stamp(slug, files=None):
    """ピン352以降のPin画像に「琥珀時間」の合成済みの目印があるかを検査する（GD-0036後半・D-0274）。

    境界は先頭文言の疑問形チェックと同じ HEAD_QUESTION_FROM_PIN を使う。戻り値: NGメッセージのリスト。
    files を渡すと、slug から探す代わりにそのファイルだけを検査する（先行ピンのモード用）。
    """
    if files is None:
        files = find_pin_files(slug)
    targets = []
    for path in files:
        m = RE_PIN_NUMBER.search(os.path.basename(path))
        if m and int(m.group(1)) >= HEAD_QUESTION_FROM_PIN:
            targets.append(int(m.group(1)))

    images = {}
    if os.path.isdir(PIN_IMAGES_DIR):
        for name in sorted(os.listdir(PIN_IMAGES_DIR)):
            m = RE_PIN_IMAGE_NUMBER.match(name)
            if m and os.path.isfile(os.path.join(PIN_IMAGES_DIR, name)):
                images.setdefault(int(m.group(1)), []).append(name)

    ng_messages = []
    for num in targets:
        names = images.get(num, [])
        if not names:
            print("  [NG] ピン%d: output/Pin-images/ に画像が見つかりません（「%s」の合成を確認できません）"
                  % (num, h2w.BRAND_TEXT))
            ng_messages.append("ピン%d: Pin画像が見つからない" % num)
            continue
        for name in names:
            if h2w.pin_has_brand_stamp(os.path.join(PIN_IMAGES_DIR, name)):
                continue
            print("  [NG] %s: 「%s」の合成済みの目印がありません" % (name, h2w.BRAND_TEXT))
            ng_messages.append("%s: 「%s」の合成済みの目印がない" % (name, h2w.BRAND_TEXT))
    if ng_messages:
        print("       合成前の原本（~/Downloads）から、次のスクリプトで配置し直してください"
              "（生の cp では合成されません）:")
        print("       " + COPY_PIN_IMAGE_CMD)
    else:
        print("  OK: ピン%d以降の対象%d件すべてに合成済みの目印あり" % (HEAD_QUESTION_FROM_PIN, len(targets)))
    return ng_messages


# Pinの助言の出典チェック（S-0037 候補B・2026-11-29）。出典の無い助言が、ピン（画像の文字・タイトル・説明文・
# X用説明文・Threads用問いかけ）に写されて出ていく経路を止める。既存ピンを止めないため、実装した時点で
# まだ投稿していなかった最小のピン番号（479）以降だけを対象にする。判定・照合は check-fact-source.py の
# send_advice_sentences・advice_match（文字の2文字ずつの重なり・しきい値0.5）を唯一の定義元とする。
ADVICE_FROM_PIN = 479
# カフェインの語と摂取の注意の語が同じ文にある場合の照合（D-0357）。導入時に未作成だった最小の番号以降
ADVICE_CAFFEINE_FROM_PIN = 563
RE_PIN_X_LINE = re.compile(r"^- X用説明文:\s*(.*)$", re.M)
RE_PIN_THREADS_LINE = re.compile(r"^- Threads用問いかけ:\s*(.*)$", re.M)
ADVICE_FIX_HINT = ("直し方: ピンから助言の文を外す（記事側の出典・処置は、記事の改修の流れ"
                   "（publish-article.py --prepare-revise → --revise）でのみ行う）")


def find_article_path(slug, published_first=True):
    """誘導先の記事のパスを返す。無ければ None。新規公開の前は下書き優先、公開済みの記事のピンは公開中を優先する。"""
    order = (fs.POSTS_DIR, fs.DRAFTS_DIR) if published_first else (fs.DRAFTS_DIR, fs.POSTS_DIR)
    for directory in order:
        path = os.path.join(directory, "%s.md" % slug)
        if os.path.isfile(path):
            return path
    return None


def pin_advice_fields(content):
    """ピンmdから助言の検査の対象の欄を [(欄の名前, 本文)] で返す。

    対象: 画像の文字（テキストオーバーレイの「」内すべて）・タイトル・説明文・X用説明文・Threads用問いかけ。
    ハッシュタグは check-fact-source.py 側で除く。
    """
    fields = []
    overlay = RE_OVERLAY_LINE.search(content)
    if overlay:
        fields.extend(("画像の文字", q.group(1).strip()) for q in RE_FIRST_QUOTED.finditer(overlay.group(1)))
    section = RE_POST_SECTION.search(content)
    if section:
        title = RE_POST_TITLE.search(section.group(1))
        if title:
            fields.append(("タイトル", title.group(1).strip()))
        body = RE_POST_BODY.search(section.group(1))
        if body:
            fields.append(("説明文", body.group(1).strip()))
        x_line = RE_PIN_X_LINE.search(section.group(1))
        if x_line:
            fields.append(("X用説明文", x_line.group(1).strip()))
        threads = RE_PIN_THREADS_LINE.search(section.group(1))
        if threads:
            fields.append(("Threads用問いかけ", threads.group(1).strip()))
    return [(label, text) for label, text in fields if text]


def pin_advice_problems(content, slug, article_path, dispositions=None, caffeine=False):
    """ピンmd1枚の助言の問題を [(欄の名前, 文, 理由)] で返す（無ければ空）。

    助言らしい文（loose）が無ければ記事は読まない。あれば誘導先の記事のブロックに照合し、
    照合できない・照合したブロックが未処置のどちらかなら問題にする。
    caffeine=True（ピン563以降）は、カフェインの摂取の注意の文も照合し、その文は出典か処置を必須にする（D-0357）。
    """
    sentences = fs.send_advice_sentences(pin_advice_fields(content), caffeine=caffeine)
    if not sentences:
        return []
    if article_path is None:
        return [(label, text, "誘導先の記事（%s）が output/articles/・site/src/content/posts/ に見つかりません" % slug)
                for label, text, _strict in sentences]
    infos = fs.article_advice_infos(article_path, slug, dispositions)
    problems = []
    for label, text, strict in sentences:
        verdict = fs.advice_match(text, infos, require_source=strict)
        if verdict["status"] == "unmatched":
            problems.append((label, text, "記事のどのブロックにも照合できません（重なり最大 %.2f・しきい値 %.1f）"
                             % (verdict["score"], fs.ADVICE_MATCH_THRESHOLD)))
        elif verdict["status"] == "undisposed":
            info = verdict["info"]
            problems.append((label, text, "照合した記事のブロック（L%d「%s」）に出典URLも処置の記録もありません"
                             % (info["line"], info["head"])))
    return problems


def check_pin_advice(slug, files=None, published_first=True, dispositions=None, start=None):
    """ピン%d以降の助言の文が、出典のある（または処置済みの）記事のブロックに照合できるかを検査する。
    戻り値: NGメッセージのリスト。files を渡すと、slug から探す代わりにそのファイルだけを検査する。"""
    start = ADVICE_FROM_PIN if start is None else start
    if files is None:
        files = find_pin_files(slug)
    article_path = None
    article_resolved = False
    ng_messages = []
    checked = 0
    for path in files:
        name = os.path.basename(path)
        m = RE_PIN_NUMBER.search(name)
        if not m or int(m.group(1)) < start:
            continue
        checked += 1
        with open(path, encoding="utf-8") as f:
            content = f.read()
        if not article_resolved:
            article_path = find_article_path(slug, published_first)
            article_resolved = True
        caffeine = int(m.group(1)) >= ADVICE_CAFFEINE_FROM_PIN
        for label, text, reason in pin_advice_problems(content, slug, article_path, dispositions, caffeine):
            print("  [NG] %s: %s「%s」: %s" % (name, label, text, reason))
            ng_messages.append("%s: %s「%s」の助言が記事の出典・処置に照合できない" % (name, label, text))
    if ng_messages:
        print("       " + ADVICE_FIX_HINT)
    else:
        print("  OK: ピン%d以降の対象%d件に、出典・処置に照合できない助言の文なし" % (start, checked))
    return ng_messages


def survey_advice(first, last):
    """範囲内のピンのうち、助言の検査にかかるものを出す（読み取り専用。開始ピン番号に関係なく範囲を全件見る）。"""
    entries = [e for e in piv.read_pin_entries(PINS_DIR) if first <= e["num"] <= last]
    ng_pins = []
    sentence_count = 0
    for entry in sorted(entries, key=lambda e: e["num"]):
        with open(os.path.join(PINS_DIR, entry["file"]), encoding="utf-8") as f:
            content = f.read()
        sentence_count += len(fs.send_advice_sentences(pin_advice_fields(content)))
        problems = pin_advice_problems(content, entry["slug"], find_article_path(entry["slug"]), caffeine=True)
        if problems:
            ng_pins.append((entry["num"], entry["slug"], problems))
    print("範囲 ピン%d〜%d: ピンmd %d件中 NG %d件（助言らしい文の合計 %d）"
          % (first, last, len(entries), len(ng_pins), sentence_count))
    for num, slug, problems in ng_pins:
        for label, text, reason in problems:
            print("  ピン%d（%s）%s「%s」: %s" % (num, slug, label, text, reason))


# 薬剤を勧める投稿文の注意書き（L154）。判定・語の一覧は check-fact-source.py の chemical_caution_hits が
# 唯一の定義元。対象はピンから作る X・Threads の投稿文で、画像の文字と Pinterest の説明文は見ない。
# 送信済みのピンを止めないため、実装した時点の次の番号（542）以降だけを対象にする。
CHEM_FROM_PIN = 542
_BUFFER_CACHE = []


def pin_sns_texts(path, pin_num):
    """ピンmd1枚から実際に送る X・Threads の投稿文を [(SNS名, 本文)] で返す。

    組み立ては post-pins-to-buffer.py が正本（リンクなしの回は説明文の1文目だけが送られるため、
    ピンmdの欄ではなく組み立てた本文を見る）。送らない側は含めない。
    """
    if not _BUFFER_CACHE:
        spec = importlib.util.spec_from_file_location(
            "post_pins_to_buffer", os.path.join(os.path.dirname(os.path.abspath(__file__)), "post-pins-to-buffer.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _BUFFER_CACHE.append(mod)
    buffer_mod = _BUFFER_CACHE[0]
    buffer_mod.PINS_DIR = os.path.dirname(os.path.abspath(path))
    fields, reason = buffer_mod.parse_pin_file(os.path.basename(path))
    if fields is None:
        print("  （%s: 投稿文を組み立てられません（この内容では投稿されない）: %s）" % (os.path.basename(path), reason))
        return []
    texts = []
    for service, label in (("twitter", "X"), ("threads", "Threads")):
        text, _url_or_reason = buffer_mod.build_text(pin_num, fields, service)
        if text is not None:
            texts.append((label, text))
    return texts


def check_pin_chemical(files, heading, start=None):
    """ピン%d以降の X・Threads の投稿文に、注意の無い薬剤の語が無いかを検査する。戻り値: NGメッセージのリスト。
    対象のピンが無ければ何も表示しない（heading は対象があるときだけ出す）。"""
    start = CHEM_FROM_PIN if start is None else start
    targets = []
    for path in files:
        m = RE_PIN_NUMBER.search(os.path.basename(path))
        if m and int(m.group(1)) >= start:
            targets.append((path, int(m.group(1))))
    if not targets:
        return []
    print()
    print("=== %s. 薬剤を勧める投稿文の注意書き（L154・ピン%d以降） ===" % (heading, start))
    ng_messages = []
    for path, pin_num in targets:
        name = os.path.basename(path)
        for label, text in pin_sns_texts(path, pin_num):
            hits = fs.chemical_caution_hits(text)
            if hits:
                message = fs.chemical_caution_message(hits)
                print("  [NG] %s: %sの投稿文: %s" % (name, label, message))
                ng_messages.append("%s: %sの投稿文: %s" % (name, label, message))
    if ng_messages:
        print("       " + fs.CHEM_FIX_HINT)
    else:
        print("  OK: 対象%d件の X・Threads の投稿文に、注意の無い薬剤の語なし" % len(targets))
    return ng_messages


# ピン・SNSに出さない飲みものの名前（D-0360）。導入時に未作成だった最小の番号以降
DRINK_NAME_FROM_PIN = 563


def check_drink_names(files, heading):
    """ピン563以降の文に、ピン・SNSに出さない飲みものの名前が無いかを検査する。戻り値: NGメッセージのリスト。
    対象のピンが無ければ何も表示しない。"""
    targets = [p for p in files if (m := RE_PIN_NUMBER.search(os.path.basename(p))) and int(m.group(1)) >= DRINK_NAME_FROM_PIN]
    if not targets:
        return []
    print()
    print("=== %s. ピン・SNSに出さない飲みものの名前（D-0360・ピン%d以降） ===" % (heading, DRINK_NAME_FROM_PIN))
    ng_messages = []
    for path in targets:
        with open(path, encoding="utf-8") as f:
            fields = pin_advice_fields(f.read())
        for label, text in fields:
            names = drinks_lib.no_pin_names(text)
            if names:
                message = "%s: %s「%s」に%s" % (os.path.basename(path), label, text, "・".join(names))
                print("  [NG] " + message)
                ng_messages.append(message)
    if ng_messages:
        print("       " + drinks_lib.NAME_FIX_HINT)
    else:
        print("  OK: 対象%d件に名前なし" % len(targets))
    return ng_messages


def find_pin_files(slug):
    pattern = os.path.join(PINS_DIR, "*-%s-*.md" % slug)
    return sorted(glob.glob(pattern))


def is_advance_pin_file(path):
    """ピンmdが先行ピン（「- 先行ピン作成日:」行あり・D-0256）か。目印の定義は piv が正本。"""
    try:
        with open(path, encoding="utf-8") as f:
            return piv.advance_pin_date(f.read()) is not None
    except OSError:
        return False


def check_advance_pin(pin_num, advice_check=True):
    """先行ピン1枚（ピン番号 pin_num）の検査。戻り値: NGメッセージのリスト（空なら合格）。

    advice_check=False のときだけ、助言の出典チェック（ADVICE_FROM_PIN 以降・S-0037 候補B）を外す。
    過去の日付の判定（check-advance-pin-today.py の pin_shortfalls）が、当時は無かった検査で
    過去の日を不足に変えないために使う。--verify・公開前チェック・差し替えピンの検査は既定のまま入る。

    先行ピンは既存記事へ足す1枚で、4枚セット用の台帳（data/image-variation.tsv）に行を持たない。
    そのため台帳の有無は見ず、型はピンmdの「- 型:」行で確かめる。数量表記・先頭文言の疑問形・
    右下の合成の目印は、通常のピンと同じ関数でこの1ファイルだけを検査する。
    """
    entries = piv.read_pin_entries(PINS_DIR)
    entry = next((e for e in entries if e["num"] == pin_num), None)
    if entry is None:
        print("  [NG] ピン%d の投稿文ファイルが output/pins/ にありません" % pin_num)
        return ["ピン%d: 投稿文ファイルが無い" % pin_num]
    name = entry["file"]
    path = os.path.join(PINS_DIR, name)
    # 差し替えピン（「- 差し替え元ピン:」行・D-0282）も同じ1枚の検査を受けるため、目印として認める。
    kind = "先行ピン" if entry["advance_date"] else "差し替えピン"
    print("対象: %s（%s）" % (name, kind))
    if not entry["advance_date"] and entry.get("replace_from") is None:
        print("  [NG] 「%s」行も「%s」行もありません（先行ピンのモードは先行ピン・差し替えピンだけを検査します）"
              % (piv.ADVANCE_PIN_LABEL.strip(), piv.REPLACE_FROM_LABEL.strip()))
        return ["%s: 先行ピン作成日・差し替え元ピンの行が無い" % name]

    ng = []
    print()
    print("=== 1. 型（ピンmdの「- 型:」行・台帳は見ない） ===")
    style = entry["style"]
    article_styles, previous = piv.advance_style_exclusions(entry["slug"], pin_num, entries)
    if style not in piv.IMAGE_STYLES:
        print("  [NG] 型「%s」は型候補プールにありません。指定できる型: %s"
              % (style or "（行なし）", "／".join(piv.IMAGE_STYLES)))
        ng.append("%s: 型が候補プールに無い" % name)
    else:
        problems = []
        if style in article_styles:
            problems.append("この記事の他のピンと同じ型です")
        if previous and previous["style"] == style:
            problems.append("直近の先行ピン（ピン%d）と同じ型です" % previous["num"])
        # 避ける型を除くと候補が残らない場合は、選ぶ側（piv.advance_pin_plan）と同じく重複を許す。
        excluded = set(article_styles)
        if previous and previous["style"] in piv.IMAGE_STYLES:
            excluded.add(previous["style"])
        if problems and len(excluded) < len(piv.IMAGE_STYLES):
            for p in problems:
                print("  [NG] 型「%s」: %s" % (style, p))
                ng.append("%s: %s" % (name, p))
        else:
            print("  OK: 型=%s（この記事の他のピン: %s／直近の先行ピン: %s）"
                  % (style, "／".join(sorted(article_styles)) or "型の記録なし",
                     "%s（ピン%d）" % (previous["style"], previous["num"]) if previous else "なし"))

    print()
    print("=== 2. Pin投稿文の数量表記チェック（漢数字＋単位・D-0126） ===")
    ng.extend(check_kanji_quantity(entry["slug"], files=[path]))
    print()
    print("=== 3. Pin先頭文言の疑問形チェック（GD-0036・ピン%d以降） ===" % HEAD_QUESTION_FROM_PIN)
    ng.extend(check_head_question(entry["slug"], files=[path]))
    print()
    print("=== 3-2. Pin先頭文言の予告チェック（GD-0039・ピン%d以降） ===" % HEAD_PREVIEW_FROM_PIN)
    ng.extend(check_head_preview(entry["slug"], files=[path]))
    print()
    print("=== 3-3. Pin先頭の予告型チェック（GD-0053・ピン%d以降） ===" % HEAD_FORECAST_FROM_PIN)
    ng.extend(check_head_forecast(entry["slug"], files=[path]))
    print()
    print("=== 4. Pin画像の「%s」合成チェック（GD-0036・D-0274・ピン%d以降） ==="
          % (h2w.BRAND_TEXT, HEAD_QUESTION_FROM_PIN))
    ng.extend(check_brand_stamp(entry["slug"], files=[path]))
    if advice_check:
        print()
        print("=== 5. 助言の出典チェック（S-0037 候補B・ピン%d以降） ===" % ADVICE_FROM_PIN)
        ng.extend(check_pin_advice(entry["slug"], files=[path], published_first=True))
    ng.extend(check_pin_chemical([path], "6"))
    ng.extend(check_drink_names([path], "7"))
    return ng


def check_kanji_quantity(slug, files=None):
    """Pin投稿文（「## 投稿文」節）の数量表記を検査する。戻り値: NGメッセージのリスト。

    files を渡すと、slug から探す代わりにそのファイルだけを検査する（先行ピンのモード用）。
    """
    if files is None:
        files = find_pin_files(slug)
    if not files:
        print("  （対象のPin投稿文ファイルが見つかりません。未作成の段階の場合はスキップ）")
        return []

    ng_messages = []
    any_hit = False
    for path in files:
        with open(path, encoding="utf-8") as f:
            content = f.read()
        m = re.search(r"## 投稿文\n(.*?)(?:\n## |\Z)", content, re.S)
        if not m:
            continue
        section = m.group(1)
        base_offset = m.start(1)
        for mm in KANJI_QUANTITY_RE.finditer(section):
            any_hit = True
            # 該当箇所を含む行番号を出す
            line_no = content.count("\n", 0, base_offset + mm.start()) + 1
            name = os.path.basename(path)
            print("  [NG] %s 行%d: 「%s」（漢数字表記の数量はアラビア数字にする）" % (name, line_no, mm.group()))
            ng_messages.append("%s 行%d: %s" % (name, line_no, mm.group()))
    if not any_hit:
        print("  OK: 検査対象%d件のPin投稿文ファイルに漢数字の数量表記なし" % len(files))
    return ng_messages


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if len(sys.argv) == 3 and sys.argv[1] == ADVANCE_PIN_OPT and sys.argv[2].isdigit():
        ng = check_advance_pin(int(sys.argv[2]))
        print()
        if ng:
            print(f"総合: NG（{len(ng)}件）")
            sys.exit(1)
        print("総合: OK")
        return

    if (len(sys.argv) == 4 and sys.argv[1] == "--survey-head-preview"
            and sys.argv[2].isdigit() and sys.argv[3].isdigit()):
        survey_head_preview(int(sys.argv[2]), int(sys.argv[3]))
        return

    if (len(sys.argv) == 4 and sys.argv[1] == "--survey-head-forecast"
            and sys.argv[2].isdigit() and sys.argv[3].isdigit()):
        survey_head_forecast(int(sys.argv[2]), int(sys.argv[3]))
        return

    if (len(sys.argv) == 4 and sys.argv[1] == "--survey-advice"
            and sys.argv[2].isdigit() and sys.argv[3].isdigit()):
        survey_advice(int(sys.argv[2]), int(sys.argv[3]))
        return

    if len(sys.argv) != 2 or sys.argv[1].startswith("-"):
        sys.exit("usage: check-pin-image-style.py <slug>\n"
                 "       check-pin-image-style.py %s <ピン番号>" % ADVANCE_PIN_OPT)
    slug = sys.argv[1]

    # 先行ピンは台帳に行を持たず、--advance-pin のモードで1枚ずつ検査する。
    # 記事単位の検査（3〜5）からは外す（作成途中の先行ピンで新規記事の公開前チェックを止めないため）。
    pin_files = [p for p in find_pin_files(slug) if not is_advance_pin_file(p)]

    rows = piv.read_ledger()
    target = {r["image_type"]: r for r in rows if r["slug"] == slug and r["image_type"] in piv.PIN_SLOTS}

    print(f"対象記事: {slug}")
    print()
    print("=== 1. 型の記録漏れチェック（--set-styleの実行忘れ） ===")

    missing_rows = [s for s in piv.PIN_SLOTS if s not in target]
    if missing_rows:
        print(f"  [NG] 台帳に {slug} の行がありません: {'・'.join(missing_rows)}")
        print("       先に python site/scripts/pick-image-variation.py <slug> を実行する")
        print()
        print("総合: NG")
        sys.exit(1)

    styles = {s: target[s]["image_style"].strip() for s in piv.PIN_SLOTS}
    blanks = [s for s in piv.PIN_SLOTS if not styles[s]]
    if blanks:
        print(f"  [NG] image_styleが空欄です: {'・'.join(blanks)}")
        print("       型を選定したら必ず次を実行して台帳に記録する:")
        print(f'       python site/scripts/pick-image-variation.py --set-style {slug} "pin1=<型名>" "pin2=<型名>" "pin3=<型名>"')
        print()
        print("総合: NG")
        sys.exit(1)

    unknown = [f"{s}={styles[s]}" for s in piv.PIN_SLOTS if styles[s] not in piv.IMAGE_STYLES]
    if unknown:
        print(f"  [NG] 型候補プールに無い値が記録されています: {'、'.join(unknown)}")
        print("       指定できる型: " + "／".join(piv.IMAGE_STYLES))
        print()
        print("総合: NG")
        sys.exit(1)

    print("  OK: " + "、".join(f"{s}={styles[s]}" for s in piv.PIN_SLOTS))

    print()
    print("=== 2. 型の重複チェック ===")

    conditions = piv.conditions_for_slug(slug, rows) or (piv.CONDITION_CURRENT, piv.CTA_NONE)
    condition, cta = conditions
    _candidates, used, lookback = piv.available_styles(rows, exclude_slug=slug, condition=condition)
    low_info = condition == piv.CONDITION_LOW
    relaxed = (not low_info) and lookback < piv.STYLE_LOOKBACK
    used_ref = piv.recent_style_usage(rows, exclude_slug=slug, lookback=piv.STYLE_LOOKBACK)

    ng = []
    warn = []

    # CTAの有無は型の重複判定に影響しない（3枚すべてに同じ帯を入れるため）。参考として表示だけする。
    print(f"  条件: {condition}／{cta}（D-0152）")

    values = [styles[s] for s in piv.PIN_SLOTS]
    if len(set(values)) != len(values):
        dupes = sorted({v for v in values if values.count(v) > 1})
        ng.append(f"記事内でpin1〜3の型が重複しています: {'／'.join(dupes)}")
    else:
        print("  OK: pin1〜3の型は3つとも異なる")

    if low_info:
        # 低情報量条件では「直近2記事の除外」は適用しない（候補が数種しかなく枯れるため・D-0152）。
        # 代わりに、3つとも低密度プールに含まれているかを見る（make-image-prompt.pyと同じ判定関数）。
        high = [f"{s}={styles[s]}" for s in piv.PIN_SLOTS if not piv.is_low_density(styles[s])]
        if high:
            ng.append(f"低情報量条件のため型は低密度プール（{'／'.join(piv.LOW_INFO_STYLES)}）"
                      f"から選ぶ必要がありますが、高密度の型が指定されています: {'、'.join(high)}")
        else:
            print(f"  OK: pin1〜3の型は3つとも低密度プール（{'／'.join(piv.LOW_INFO_STYLES)}）に含まれる")
        print(f"  ※この条件では直近2記事との重複はチェックしません（候補が{len(piv.LOW_INFO_STYLES)}種しかないため・D-0152）")
    else:
        overlap = sorted(set(values) & used_ref)
        if overlap:
            message = f"直近{piv.STYLE_LOOKBACK}記事で使用済みの型と重複しています: {'／'.join(overlap)}"
            if relaxed:
                warn.append(message)
            else:
                ng.append(message)
        else:
            print(f"  OK: 直近{piv.STYLE_LOOKBACK}記事で使用済みの型（{'／'.join(sorted(used_ref)) if used_ref else '記録なし'}）と重複なし")

        if relaxed:
            detail = "直近1記事のみの除外" if lookback == 1 else "除外なし（プール全体）"
            print(f"  ※緩和適用中（{detail}）: 候補が3個未満になるため、直近記事との重複は警告のみとしエラーにしません")

    print()
    for m in warn:
        print(f"  [警告] {m}")
    for m in ng:
        print(f"  [NG] {m}")

    print()
    print("=== 3. Pin投稿文の数量表記チェック（漢数字＋単位・D-0126） ===")
    kanji_quantity_ng = check_kanji_quantity(slug, files=pin_files)
    ng.extend(kanji_quantity_ng)

    print()
    print("=== 4. Pin先頭文言の疑問形チェック（GD-0036・ピン352以降） ===")
    ng.extend(check_head_question(slug, files=pin_files))

    print()
    print("=== 4-2. Pin先頭文言の予告チェック（GD-0039・ピン360以降） ===")
    ng.extend(check_head_preview(slug, files=pin_files))

    print()
    print("=== 4-3. Pin先頭の予告型チェック（GD-0053・ピン370以降） ===")
    ng.extend(check_head_forecast(slug, files=pin_files))


    print()
    print("=== 5.Pin画像の「琥珀時間」合成チェック（GD-0036・D-0274・ピン352以降） ===")
    ng.extend(check_brand_stamp(slug, files=pin_files))

    print()
    print("=== 6. 助言の出典チェック（S-0037 候補B・ピン%d以降） ===" % ADVICE_FROM_PIN)
    ng.extend(check_pin_advice(slug, files=pin_files, published_first=False))
    ng.extend(check_pin_chemical(pin_files, "7"))
    ng.extend(check_drink_names(pin_files, "8"))

    print()
    if ng:
        print(f"総合: NG（{len(ng)}件）")
        sys.exit(1)
    print("総合: OK" + ("（警告あり）" if warn else ""))


if __name__ == "__main__":
    main()
