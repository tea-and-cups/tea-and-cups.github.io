# -*- coding: utf-8 -*-
"""hero・Pin画像（pin1〜3）のChatGPT用依頼文を組み立てる（D-0126）。

背景:
  依頼文をその場で毎回組み立てると、寸法・比率・ブランドロゴ禁止等の
  固定要素の指定漏れが起き、ChatGPT側の生成物がやり直しになり、Chrome連携ツールの
  往復（トークン消費の主因）が増えていた（reports/2026-08-15-5.md の実測調査）。
  このスクリプトは「そのまま貼れる依頼文」を機械的に組み立てることで、指定漏れそのものを
  無くす。構図4軸（アングル/フレーミング/テキスト配置/背景小物）とPin1〜3の「型」の選定は
  従来どおり pick-image-variation.py（および --set-style での記録）で行う。本スクリプトは
  それを読み取って依頼文に反映するだけで、選定ロジックは持たない。

型の正本:
  data/image-variation.tsv（pick-image-variation.py が読み書きする台帳）の image_style列。
  このスクリプトは新しい管理ファイルを作らず、read_ledger() 経由でこの台帳のみを読む。

節構成（hero・Pin共通・D-0172）:
  依頼文は【比率】【用途】【構図】【画像に描く文字】（Pinの CTAあり群のみ【誘導の帯】）
  【描かない要素】【仕上げ】の順で組み立てる。比率は冒頭と末尾の2箇所に置く（生成AIが
  長い依頼文の途中の指示を取りこぼしやすいため）。否定形の指示は【描かない要素】へ集約し、
  他の節では肯定形のホワイトリスト（描いてよい文字はこれだけ）で書く。

寸法・比率の根拠（実測・reports/2026-08-15-5.md／D-0172）:
  hero: 横縦比およそ一・八倍を指示する。site/scripts/hero-to-webp.py の TARGET=(1400, 735)
        は「WebP変換後」の正規サイズ（D-0020）であり、ChatGPTが生成時に出せる寸法ではない
        （生成側の最も横に広い形は約1.75倍）。達成不可能な実寸を指示すると他の指示への追従が
        弱まるため、実寸ではなく比率で指示する。1.8倍あれば hero-to-webp.py の縦長ガード
        下限（横縦比1.4・D-0148）を確実に上回る。あわせて中央クロップで上下が削られるため、
        見出し文言を上下の端へ寄せない指示を【画像に描く文字】節に置く。
  pin : output/Pin-images/ 配下の直近実測で、pin108〜119の12枚は 1024x1536（比率2:3）で
        一貫していた。pin120〜122（2026-08-15）はプロンプトで異なる比率（四対五等）を
        指定したためズレていた（1122x1402／1003x1568）。本スクリプトは実測で最も長く
        安定していた 2:3 を正規値として毎回のプロンプトに固定する。縦長という指示と整合する
        よう「横二に対して縦三」の語順で書く（D-0172以前は「三対二」と書いており、縦長指示と
        矛盾して横長Pinが生成される原因になっていた）。

半角ASCII・算用数字は依頼文にそのまま書いてよい（D-0195）。javascript_tool 経由の入力
（D-0193）で半角がプロンプトへ保持されることを実機で確認したため、D-0149由来の漢数字変換と
出力直前のASCII検査は撤去した。唯一の例外は【画像に描く文字】節の文言連番で、ここだけは
analyze-pin-metrics.py の解析対象のため漢数字を維持する（to_kanji の注記を参照）。

型ごとの指示方針（TYPE_GUIDANCE）は rules/image-generation-flow.md 1-3節の表と重複させず、
このスクリプトを正本とする（rules側は表の型名一覧のみ残し、指示文言はここを参照する形にした。
D-0126）。型の候補プール自体（型名の一覧）は pick-image-variation.py の IMAGE_STYLES を正本と
し、ここでは複製しない。

Pin画像に焼き込む文言の必須指定（D-0148）:
  画像内テキストをChatGPTの自律生成に任せると本文と食い違い、quality-reviewerの2回目往復と
  Pin画像の作り直しを招いていた（対象期間8記事中5記事で発生）。そのため pin1〜3それぞれに
  --pin1-text / --pin2-text / --pin3-text で「その1枚に描く文言のすべて」を渡すことを必須に
  する。1つでも未指定・制約違反があればプロンプトを一切出力せず exit 1 で終わる。
  文言は全角の縦棒「｜」で区切る（PowerShell対策として半角の縦棒も受け付ける）。
  制約は1枚あたり1〜6件・1件あたり30文字以内（低情報量条件の記事は1〜2件・後述）。
  ランキング型のPinに限り、渡された文言を
  順位ラベルとして扱い、追加でちょうど3件・各10文字以内を課す（旧 --ranking-labels の
  役割はここへ統合した。同じ「画像内文言」を2系統の引数で管理すると片方が腐るため・
  D-0126と同じ理由）。

条件による分岐の強制（D-0152・情報量×CTAの4群）:
  対象記事が属する群は article_seq を4で割った余りで決まる。判定そのものは
  pick-image-variation.py が正本で、ここでは piv.conditions_for_slug() /
  piv.cta_text_for_seq() / piv.is_low_density() / piv.LOW_INFO_STYLES を呼ぶだけにする
  （余りの計算を2箇所に持たせない）。

  情報量が「少なめ」の群（低情報量条件）は、次を満たさない限りプロンプトを一切出力せず
  exit 1 で終わる。
    - --pin1-text / --pin2-text / --pin3-text が各1〜2件であること
    - pin1〜3に選ばれた型が3つとも低密度プールに含まれること

  CTAありの群は、pin1〜3の3枚すべての依頼文にCTA帯の指示（CTA_BAND_RULES）を足す。
  1枚だけに入れる方式は取らない（同一記事内でCTAあり・なしが混在すると、ボードと
  スロットの違いが条件差に混ざるため）。CTA文言は piv.CTA_TEXTS（件数は同定数側で定義）から article_seq で
  機械的に選び、自由入力は受け付けない（表記ゆれ防止）。
  **CTA文言は --pinN-text の件数制限の対象外**（見出しとCTAは役割が異なり、件数に含めると
  見出しが入らなくなるため）。CTAなしの群の依頼文にはCTAの記述が一切入らない。

hero画像に焼き込む見出し文言の必須指定（D-0173）:
  hero用の【画像に描く文字】節は、以前はプレースホルダー《…》を出力し、AIが手で置き換える
  前提だった。置き換えを忘れると説明文がそのまま画像へ焼き込まれるため、pin側（D-0148）と
  同じく --hero-text で受け取る必須引数にした。受け取り方・検査は --pinN-text と同一で、
  上限件数だけが異なる（見出しは一行または二行のため1〜2件・1件あたり30文字以内）。
  未指定・件数超過・文字数超過・半角英数字混入のいずれでも、hero用もpin用もプロンプトを
  一切出力せず exit 1 で終わる。

ブランド固定要素と写実の指定（D-0244・D-0274）:
  全画像共通で、【仕上げ】に琥珀・生成り・深い茶の3色基調と明朝系の書体を置く。
  右下の「琥珀時間」は生成側に描かせない（D-0274）。後処理（hero-to-webp.py の stamp_brand）で
  必ず合成するため、【描かない要素】に「サイト名は描かない」「右下の角を空ける」の2文を置く。
  「文言その[漢数字]」の連番は増やさない（analyze-pin-metrics.py の文言件数がずれるため）。
  写実の指定（実物を撮った写真の質感）は hero と PHOTO_STYLES（写真ヒーロー）の Pin にだけ付け、
  図解・イラスト系の型には付けない。構図の4軸・型の選び方は変更しない。

先行ピン1枚用のモード（D-0256・D-0275）:
  --advance-pin <slug> を付けると、既存記事へ足す先行ピンの依頼文を1枚分だけ出す。
  番号・構図4軸・型の候補は piv.advance_pin_plan() が決め、台帳（直近8記事の4枚セット用）は
  読むだけで書き換えない。--style には候補の型（その記事の他のピンの型と、直近の先行ピンの型を
  除いたもの）だけを渡せる。文言は --pin-text（1〜6件・1件30文字以内）。依頼文の節構成・
  右下を空ける指示（D-0274）は4枚モードと同じ。条件の分岐（D-0152）とCTA帯は適用しない。
  4枚モードの引数・出力は変えていない。

比較の二分割構図（実験 EX-0004・D-0317。判定は戻しで、自動適用は止めた・D-0340）:
  型「比較グリッド」は文言の件数に関係なく TYPE_GUIDANCE の指示方針を使い、CTA帯も通常どおり扱う。
  --compare-split <スロット>（4枚モードは pin1〜pin3・先行ピンのモードは pin）を付けたPinだけが
  左右二分割（文言3件=見出し・左の対象・右の対象、CTA帯なし）になる。型・件数が合わなければエラー。
  通常の手順では付けない。

1件目の問いかけ（実験B・EX-0011・D-0343）:
  ピン503以降の記事の1件目（4枚モードの pin1。ピンmdの末尾が -01）だけ、画像の最初の文言とタイトル1行目を
  記事で答えている問いかけ型にする。型「Q&A形式」以外の型でも、型の指示の後ろに GUIDANCE_QUESTION_FIRST_ADDON が付く。
  型「Q&A形式」の指示は GUIDANCE_QA_QUESTION_FIRST に差し替わり、
  最初の文言が「？」で終わらなければ標準エラーに警告を出す（止めない）。切り替え・開始ピンは
  HEAD_QUESTION_EXPERIMENT_AUTO・HEAD_QUESTION_EXPERIMENT_FROM_PIN（False で従来に戻る。check-pin-image-style.py の
  疑問形検査の例外もこの定数を読む）。先行ピンのモードは対象外。

寒色の無地背景（実験 EX-0014・D-0355）:
  ピン563以降のピン画像（4枚モードの pin1〜3・先行ピンのモード）は、背景の指定を寒色の無地に差し替える
  （台帳の背景小物の値は使わず、色の行は背景を除く指定にする）。hero は対象外。切り替え・開始ピンは
  COOL_BACKGROUND_EXPERIMENT_AUTO・COOL_BACKGROUND_EXPERIMENT_FROM_PIN（False で従来に戻る）。

heroだけのモード（--hero-only・D-0359）:
  ピンを出さない飲みものの記事（site/src/data/drinks.ts の pinEnabled が false）の hero の依頼文だけを作る。
  ピンの型と文言は求めない。構図は piv.hero_only_row() が決め、台帳（連番・4群）は読み書きしない。
  用途・題材・写実・描かないものの文は、飲みもの別に HERO_DRINK_WORDING で持つ（無い飲みものはエラー）。
  題材は --subject で記事に合わせて変えられる。紅茶の記事では使えない（4枚モードを使う）。

使い方:
  python site/scripts/make-image-prompt.py <slug> --hero-text "見出し文言"
    --pin1-text "文言A｜文言B" --pin2-text "文言C" --pin3-text "文言D｜文言E｜文言F"
  python site/scripts/make-image-prompt.py --advance-pin <slug> --style "<型名>"
    --pin-text "文言A｜文言B" [--prompt-only pin]
  python site/scripts/make-image-prompt.py --hero-only <slug> --hero-text "見出し文言"
    [--subject "写すもの"] [--prompt-only hero]
"""

import importlib.util
import json
import os
import re
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
import drinks_lib  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "pick_image_variation", os.path.join(SCRIPT_DIR, "pick-image-variation.py")
)
piv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(piv)


# --- 文言連番の漢数字表記（analyze-pin-metrics.py の解析対象・D-0195） ---
_KANJI_DIGITS = "〇一二三四五六七八九"


def to_kanji(n):
    """0〜9999の整数を漢数字表記に変換する（十/百/千の頭の「一」は省略する標準表記）。

    この関数は make-image-prompt.py:278/290 の文言連番専用として残している。
    出力された「文言その[漢数字]」は analyze-pin-metrics.py が解析し、
    D-0152 の文言件数の集計に使用される。D-0149 の回避策の名残ではないため、
    analyze-pin-metrics.py 側の対応なしに削除してはならない。
    """
    if n < 0 or n > 9999:
        raise ValueError("to_kanjiは0〜9999のみ対応: %r" % (n,))
    if n == 0:
        return _KANJI_DIGITS[0]
    s = ""
    for unit_name, unit_val in (("千", 1000), ("百", 100), ("十", 10)):
        d, n = divmod(n, unit_val)
        if d > 0:
            s += unit_name if d == 1 else (_KANJI_DIGITS[d] + unit_name)
    if n > 0:
        s += _KANJI_DIGITS[n]
    return s


# --- 節構成（hero・Pin共通・D-0172） ---
# 依頼文は【比率】【用途】【構図】【画像に描く文字】（【誘導の帯】）【描かない要素】【仕上げ】の
# 順に組み立てる。節の区切りは全角の【】のみを使う（節見出しの表記を機械的に揃えるため）。
SEC_RATIO = "比率"
SEC_PURPOSE = "用途"
SEC_COMPOSITION = "構図"
SEC_TEXT = "画像に描く文字"
SEC_CTA = "誘導の帯"
SEC_EXCLUDE = "描かない要素"
SEC_FINISH = "仕上げ"


def section(title, bodies):
    """【見出し】＋本文行 の1節を組み立てる。空の行は落とす。"""
    return "\n".join(["【%s】" % title] + [b for b in bodies if b])


# --- 比率（D-0172） ---
# hero: 生成側（ChatGPT）が直接出せる最も横に広い形は約一・七五倍で、hero-to-webp.py の
#       出力寸法（1400x735・約1.90）は生成時には達成できない。達成不可能な実寸を指示すると
#       他の指示への追従も弱まるため、比率表記（およそ一・八倍）で指示する。一・八倍あれば
#       hero-to-webp.py の縦長ガード下限（横縦比1.4）を確実に上回る。
HERO_RATIO_APPROX = "1.8"

# pin: 実測（pin108〜119・12枚で一貫）した1024x1536＝2:3。縦長であることが要件のため、
#      横（PIN_RATIO_W）を先に、縦（PIN_RATIO_H）を後に置いて「二に対して三」と読ませる。
PIN_RATIO_W, PIN_RATIO_H = 2, 3


def hero_ratio_head():
    return (
        "この画像は横長で作る。横の長さが縦の長さのおよそ{r}倍になる、横に広い形にする。"
    ).format(r=HERO_RATIO_APPROX)


def hero_ratio_tail():
    return "横長で、横の長さが縦の長さのおよそ{r}倍になる形で出力する。".format(r=HERO_RATIO_APPROX)


def pin_ratio_head():
    return (
        "この画像は縦長で作る。横の長さ{w}に対して縦の長さ{h}の比率にする。"
    ).format(w=PIN_RATIO_W, h=PIN_RATIO_H)


def pin_ratio_tail():
    return (
        "縦長で、横の長さ{w}に対して縦の長さ{h}の比率で出力する。"
    ).format(w=PIN_RATIO_W, h=PIN_RATIO_H)


# --- ブランド固定要素（D-0244・D-0274） ---
# 右下の「琥珀時間」は生成側に描かせず、後処理（hero-to-webp.py の stamp_brand）で必ず合成する（D-0274）。
# 生成側にも描かせると二重になるため、【描かない要素】で描画を禁じ、合成する右下の角を空けさせる。
BRAND_MARK = "琥珀時間"
BRAND_MARK_EXCLUDE_RULES = [
    "サイト名「%s」は画像内に描かない（後処理で入れる）。" % BRAND_MARK,
    "右下の角（幅・高さとも約15%）には文字や主題を置かない。",
]
# 色と書体は全画像共通の【仕上げ】に置く（構図の4軸・型は変更しない）。
BRAND_FINISH_RULES = [
    "全体の色は、琥珀色・生成り・深い茶色の三色を基調にする。",
    "画像に描く文字は、明朝系（細めのセリフ体）で統一する。",
]

# 写真系の型（D-0244）。TYPE_GUIDANCE で「物撮り・情景写真」と定義している型だけを挙げる。
PHOTO_STYLES = {"写真ヒーロー"}


def is_photo_style(style):
    return style in PHOTO_STYLES


# --- rules/image-generation-flow.md にある既存の固定要素（正本はこのファイル・D-0126） ---
# 【用途】節。
HERO_PURPOSE = "紅茶と器の暮らしを紹介するブログの、記事の見出しに使う横長画像を一枚作る。"
PIN_PURPOSE = "紅茶と器の暮らしを紹介するブログの、写真共有サイト向けの縦長画像を一枚作る。"

# 【描かない要素】節（D-0172）。否定形の指示はこの1節に集約し、他の節では繰り返さない
# （同じ趣旨の否定文を各所に散らすと他の指示への追従が弱まるため）。
# 2文目は実在ブランドの模造禁止（D-0059）であり、削除しない。
EXCLUDE_RULES = [
    "上に挙げた文言以外の文字・数字・記号・説明文・英字・記入欄は描かない。",
    "実在の商標を思わせるロゴや文字は描かず、缶や箱の面は無地にする。",
] + BRAND_MARK_EXCLUDE_RULES
# hero は右下の印が幅の約73〜83%・下端付近に載る（hero-to-webp.py の HERO_STAMP）ため、空ける範囲を印の位置に合わせる。
HERO_CORNER_RULE = "右下（右端から幅の約30%・下端から高さの約15%の範囲）には文字や主題を置かない。"
HERO_EXCLUDE_RULES = EXCLUDE_RULES[:-1] + [HERO_CORNER_RULE]

# 写実の指定（D-0244）。hero画像と、写真系の型（PHOTO_STYLES）のPin画像にだけ付ける。
# 図解・イラスト系の型（比較グリッド・手順図解等）には付けない（写真の質感を求めると図の可読性が落ちるため）。
# 肯定形の指示は【構図】へ、避けたい表現は D-0172 の方針に従い【描かない要素】へ置く。
REALISM_COMPOSITION_RULE = (
    "実物を撮った写真に見える質感にする。"
    "自然光で、器や茶葉の実際の質感と、手前にピントが合い背景が自然にぼける被写界深度を表現する。"
)
REALISM_EXCLUDE_RULE = "CGのような光沢、イラスト調、過度に整った左右対称は避ける。"

# 飲みもの別の hero の文（D-0359）。キーは site/src/data/drinks.ts の slug。紅茶の文は上の定数が正本で、ここには置かない。
HERO_DRINK_WORDING = {
    "whisky": {
        "purpose": "琥珀色の飲みものを紹介する読みものの、記事の見出しに使う横長画像を一枚作る。",
        "subject": "氷の入ったロックグラスに注いだウイスキー",
        "composition": [
            "写実的な写真にする。自然光で、グラスや氷、飲みものの実際の質感と、"
            "手前にピントが合い背景が自然にぼける被写界深度を表現する。",
            "紅茶の写真と同じ落ち着いた色調にする（合わせるのは色調だけで、紅茶や茶器は写さない）。",
        ],
        "exclude": [
            "人物の顔、飲んでいる場面、車、子どもは写さない。",
            "実在の銘柄のラベルやロゴは写さない。瓶を写すときは、ラベルの無い無地の瓶にする。",
        ],
        "background": {"布ナプキン＋陶器小物": "食器用のふきん＋ガラスの小物"},
    },
}

# heroは後工程の hero-to-webp.py が 1400x735 へ中央クロップするため上下が削られる。
# 端に寄った見出し文言は切れて作り直しになる（D-0148）。
HERO_MARGIN_RULE = (
    "見出しの文字と主要な被写体は、画像の上下の端から十分に内側へ入れて配置する。"
    "上部帯または下部帯の指定であっても、端に接するほど寄せない。"
)

# CTA帯の意匠・文言指示（D-0152）。CTAありの群のPin依頼文にだけ足す。
# 生成AIが制御できない微細指定（余白の割合・外周の枠線の太さ）は置かない（D-0172）。
CTA_BAND_RULES = [
    "画像の下部に、角丸の帯を一つだけ置く。",
    "帯の地の色は濃い茶色系にし、帯の中の文字の色は白にする。",
    "帯の中に描く文字は「{text}」の一つだけとする。",
    "帯の下側に少しの余白を空ける。",
    "帯は見出しの文言と重ならない位置に置き、見出しの文言と帯の文言がどちらも読める大きさにする。",
]


def cta_instruction(cta_text):
    return [line.format(text=cta_text) for line in CTA_BAND_RULES]


TEXT_POSITION_LABEL = {"上部帯": "画像上部", "下部帯": "画像下部", "中央": "画像中央"}


def text_position_line(text_position, ranking):
    if ranking:
        return "各順位の枠内に、白抜き等の読みやすい文字で配置する。"
    pos = TEXT_POSITION_LABEL.get(text_position, text_position)
    return "{pos}に、白抜き等の読みやすい文字で配置する。".format(pos=pos)


def text_whitelist_head(count, has_cta):
    """【画像に描く文字】節の冒頭。肯定形のホワイトリストとして書く（D-0172）。

    「文字を入れない仕上げは不可」という否定文は「必ず描き込む」が同じ役割を果たすため置かない。
    """
    n = count
    only = "この{n}件".format(n=n)
    if has_cta:
        only += "と、後述の【%s】に指定する文言" % SEC_CTA
    return (
        "次の{n}件の文言を必ず画像に描き込む。一字一句そのまま描く。"
        "画像に描いてよい文字は{only}だけとする。"
    ).format(n=n, only=only)


def hero_text_section(text_position, texts):
    """渡された見出し文言をそのまま列挙する（プレースホルダーは出さない・D-0173）。

    冒頭文・列挙の書式は pin側（pin_text_section）と同一にする（覚える規則を増やさないため）。
    """
    lines = [
        text_whitelist_head(len(texts), False),
        text_position_line(text_position, False),
    ]
    for i, t in enumerate(texts, 1):
        # 連番の漢数字は analyze-pin-metrics.py が解析する（D-0152の文言件数の分母）。算用数字にしない。
        lines.append("文言その{n}：「{t}」".format(n=to_kanji(i), t=t))
    lines.append(HERO_MARGIN_RULE)
    return section(SEC_TEXT, lines)


def pin_text_section(text_position, texts, ranking, has_cta, compare_split=False):
    """渡された文言をそのまま列挙する焼き込み指示を作る（D-0148・半角はそのまま渡す。D-0180）。
    compare_split=True は文言ごとの置き場所を固定する（見出しは上部・対象名は左右の区画の上部。EX-0004）。"""
    position = COMPARE_SPLIT_TEXT_POSITION if compare_split else text_position_line(text_position, ranking)
    lines = [
        text_whitelist_head(len(texts), has_cta),
        position,
    ]
    for i, t in enumerate(texts, 1):
        # 連番の漢数字は analyze-pin-metrics.py が解析する（D-0152の文言件数の分母）。算用数字にしない。
        lines.append("文言その{n}：「{t}」".format(n=to_kanji(i), t=t))
    return section(SEC_TEXT, lines)


def background_phrase(value):
    """背景小物の軸の値を、曖昧語回避（rules/image-generation-flow.md 1節）を適用した表現に変換する。"""
    if "布ナプキン" in value:
        note = "（「布ナプキン」は多義語のため、食器用のふきん・ディッシュクロス等キッチン用途と一意にわかる語で指示する）"
        return value.replace("布ナプキン", "食器用のふきん") + note
    return value


AXIS_LABEL = {"angle": "アングル", "framing": "フレーミング", "text_position": "テキスト配置", "background": "背景小物"}


def axis_summary(row, background_override=None):
    """構図の軸の要約。background_override があれば台帳の背景小物の代わりに「背景＝…」と書く。"""
    if background_override:
        return "アングル＝{angle}／フレーミング＝{framing}／背景＝{background}".format(
            angle=row["angle"], framing=row["framing"], background=background_override)
    return "アングル＝{angle}／フレーミング＝{framing}／背景小物＝{background}".format(
        angle=row["angle"],
        framing=row["framing"],
        background=background_phrase(row["background"]),
    )


# --- Pin画像に焼き込む文言（--pinN-text・旧 --ranking-labels の統合先・D-0148） ---
RANKING_KEY = "ランキング"
RANKING_LABEL_COUNT = 3
RANKING_LABEL_MAX_LEN = 10

PIN_TEXT_SEP_FULL = "｜"  # 正規の区切り（全角）
PIN_TEXT_SEP_HALF = "|"   # PowerShell対策で受け付ける半角
PIN_TEXT_MAX_COUNT = 6
PIN_TEXT_MIN_COUNT = 1
PIN_TEXT_MAX_LEN = 30
PIN_TEXT_EXAMPLE = (
    'python site/scripts/make-image-prompt.py <slug> '
    '--hero-text "雨の日の紅茶時間" '
    '--pin1-text "雨の日の一杯｜香りで気分転換" --pin2-text "淹れる前と後" '
    '--pin3-text "茶葉｜湯温｜蒸らし時間"'
)


# --- hero画像に焼き込む見出し文言（--hero-text・D-0173） ---
# 受け取り方・検査は --pinN-text と同一に揃える（上限件数だけが異なる。見出しは一行または二行）。
HERO_TEXT_OPT = "--hero-text"

# Codex経路（codex-gateway.py）へ渡すため、1スロットのプロンプト本文だけを出すオプション（D-0199）。
# 未指定時の出力は従来と1文字も変えない（Claude for Chrome 経路を代替手順として温存するため）。
PROMPT_ONLY_OPT = "--prompt-only"
HERO_TEXT_MIN_COUNT = 1
HERO_TEXT_MAX_COUNT = 2
HERO_TEXT_MAX_LEN = 30
HERO_TEXT_EXAMPLE = (
    'python site/scripts/make-image-prompt.py <slug> '
    '--hero-text "雨の日の紅茶時間" '
    '--pin1-text "雨の日の一杯｜香りで気分転換" --pin2-text "淹れる前と後" '
    '--pin3-text "茶葉｜湯温｜蒸らし時間"'
)


def hero_text_error(detail):
    """--hero-text 関連のエラーを標準エラーへ出して exit 1 する（D-0173）。

    hero用・pin用のどちらの依頼文も出力しない（--pinN-text と同じ挙動）。
    """
    lines = [
        "【エラー】%s" % detail,
        "hero画像に焼き込む見出し文言は %s での指定が必須です"
        "（%d〜%d件・1件あたり%d文字以内。区切りは全角の縦棒「%s」）。"
        % (HERO_TEXT_OPT, HERO_TEXT_MIN_COUNT, HERO_TEXT_MAX_COUNT,
           HERO_TEXT_MAX_LEN, PIN_TEXT_SEP_FULL),
        "見出しは一行または二行のため上限は%d件です（Pinの上限%d件とは異なります）。"
        % (HERO_TEXT_MAX_COUNT, PIN_TEXT_MAX_COUNT),
        "記述例: %s" % HERO_TEXT_EXAMPLE,
        "文言は実在のブランド名ではなく、記事本文と一致する語にしてください。",
    ]
    sys.stderr.write("\n".join(lines) + "\n")
    sys.exit(1)


def parse_hero_texts(raw):
    """--hero-text の値を検証して文言リストにする。違反時は exit 1（プロンプトは出力しない）。"""
    if raw is None:
        hero_text_error("%s が指定されていません。" % HERO_TEXT_OPT)
    normalized = raw.replace(PIN_TEXT_SEP_HALF, PIN_TEXT_SEP_FULL)
    texts = [v.strip() for v in normalized.split(PIN_TEXT_SEP_FULL)]
    texts = [v for v in texts if v]
    if len(texts) < HERO_TEXT_MIN_COUNT:
        hero_text_error("%s に文言が1件も含まれていません（空文字）。" % HERO_TEXT_OPT)
    if len(texts) > HERO_TEXT_MAX_COUNT:
        hero_text_error(
            "%s が%d件を超えています（受け取った件数: %d件）: %s"
            % (HERO_TEXT_OPT, HERO_TEXT_MAX_COUNT, len(texts), "／".join(texts))
        )
    too_long = [v for v in texts if len(v) > HERO_TEXT_MAX_LEN]
    if too_long:
        hero_text_error(
            "%s に%d文字を超える文言があります: %s"
            % (HERO_TEXT_OPT, HERO_TEXT_MAX_LEN,
               "／".join("%s（%d文字）" % (v, len(v)) for v in too_long))
        )
    return texts


def pin_text_opt(slot):
    """スロット名（pin1等）に対応するオプション名を返す。"""
    return "--%s-text" % slot


def pin_text_error(detail):
    """画像内文言（--pinN-text）関連のエラーを標準エラーへ出して exit 1 する（D-0148）。"""
    lines = [
        "【エラー】%s" % detail,
        "Pin画像に焼き込む文言は pin1〜pin3 のすべてで指定が必須です"
        "（1枚あたり%d〜%d件・1件あたり%d文字以内。区切りは全角の縦棒「%s」）。"
        % (PIN_TEXT_MIN_COUNT, PIN_TEXT_MAX_COUNT, PIN_TEXT_MAX_LEN, PIN_TEXT_SEP_FULL),
        "ランキング型のPinに限り、順位ラベルとして扱うためちょうど%d件・各%d文字以内が必要です。"
        % (RANKING_LABEL_COUNT, RANKING_LABEL_MAX_LEN),
        "記述例: %s" % PIN_TEXT_EXAMPLE,
        "文言は実在のブランド名ではなく、記事本文と一致する語にしてください。",
        "ランキング型の文言を用意できない場合は、次を打ち直して別の型へ変更してかまいません:",
        '  python site/scripts/pick-image-variation.py --set-style <slug> "pin1=<型名>" "pin2=<型名>" "pin3=<型名>"',
    ]
    sys.stderr.write("\n".join(lines) + "\n")
    sys.exit(1)


NEWLINE_RE = re.compile(r"[\r\n]")


def reject_newline_text(opt, raw):
    """描き込み文言に改行が含まれていればプロンプトを出力せず exit 1（D-0180）。

    半角英数字は許可する（2026-08-31の実測で、送信時に脱落しないことを確認した）。
    改行だけはChatGPTの入力欄で挙動が変わり送信事故の原因になるため従来どおり禁じる。
    """
    if not NEWLINE_RE.search(raw):
        return
    lines = [
        "【エラー】%s の値に改行が含まれています。" % opt,
        "改行はChatGPTの入力欄で挙動が変わり、途中送信の事故になるため使えません。",
        "一行で書き、区切りが必要な場合は全角の縦棒「%s」を使ってください。" % PIN_TEXT_SEP_FULL,
        "受け取った値: %s" % repr(raw),
    ]
    sys.stderr.write("\n".join(lines) + "\n")
    sys.exit(1)


def low_info_error(problems, slug):
    """低情報量条件（D-0152）の違反をまとめて出し、プロンプトを一切出力せず exit 1。

    どのPinが何件だったか・どの型が高密度だったかを具体的に並べる（1件ずつ止めない）。
    """
    lines = [
        "【エラー】記事「%s」は%s（article_seqを4で割った余りが2または0・D-0152）のため、"
        "次の条件を満たさない限り依頼文を出力しません。" % (slug, piv.CONDITION_LOW),
        "  条件1: --pinN-text が各%d〜%d件であること"
        % (piv.LOW_INFO_TEXT_MIN, piv.LOW_INFO_TEXT_MAX),
        "  条件2: pin1〜3の型が3つとも低密度プールに含まれること（%s）"
        % "／".join(piv.LOW_INFO_STYLES),
        "",
        "違反の内訳:",
    ]
    lines.extend("  - %s" % p for p in problems)
    lines.extend([
        "",
        "型を入れ替える場合:",
        '  python site/scripts/pick-image-variation.py --set-style %s "pin1=<型名>" "pin2=<型名>" "pin3=<型名>"'
        % slug,
        "（現行条件＝余りが1または3の記事は従来どおり%d〜%d件・型は12種すべて使えます。"
        "CTA帯の有無はこの件数制限に影響しません）"
        % (PIN_TEXT_MIN_COUNT, PIN_TEXT_MAX_COUNT),
    ])
    sys.stderr.write("\n".join(lines) + "\n")
    sys.exit(1)


def check_low_info_condition(slug, styles, texts):
    """低情報量条件の記事について、文言件数と型の密度をまとめて検証する（D-0152）。

    現行条件の記事では何もしない（挙動を一切変えない）。
    """
    problems = []
    for slot in piv.PIN_SLOTS:
        n = len(texts[slot])
        if not (piv.LOW_INFO_TEXT_MIN <= n <= piv.LOW_INFO_TEXT_MAX):
            problems.append(
                "%s の %s が%d件です（%d〜%d件にしてください）: %s"
                % (slot, pin_text_opt(slot), n,
                   piv.LOW_INFO_TEXT_MIN, piv.LOW_INFO_TEXT_MAX,
                   "／".join(texts[slot])))
    for slot in piv.PIN_SLOTS:
        style = styles[slot]
        if not piv.is_low_density(style):
            problems.append(
                "%s の型「%s」は高密度です（低密度プールに含まれていません）" % (slot, style))
    if problems:
        low_info_error(problems, slug)


def parse_pin_texts(slot, raw, style):
    """--pinN-text の値を検証して文言リストにする。違反時は exit 1（プロンプトは出力しない）。"""
    opt = pin_text_opt(slot)
    if raw is None:
        pin_text_error("%s（型「%s」）の %s が指定されていません。" % (slot, style, opt))
    normalized = raw.replace(PIN_TEXT_SEP_HALF, PIN_TEXT_SEP_FULL)
    texts = [v.strip() for v in normalized.split(PIN_TEXT_SEP_FULL)]
    texts = [v for v in texts if v]
    if len(texts) < PIN_TEXT_MIN_COUNT:
        pin_text_error("%s の %s に文言が1件も含まれていません（空文字）。" % (slot, opt))
    if len(texts) > PIN_TEXT_MAX_COUNT:
        pin_text_error(
            "%s の %s が%d件を超えています（受け取った件数: %d件）。"
            % (slot, opt, PIN_TEXT_MAX_COUNT, len(texts))
        )
    too_long = [v for v in texts if len(v) > PIN_TEXT_MAX_LEN]
    if too_long:
        pin_text_error(
            "%s の %s に%d文字を超える文言があります: %s"
            % (slot, opt, PIN_TEXT_MAX_LEN, "／".join("%s（%d文字）" % (v, len(v)) for v in too_long))
        )
    if is_ranking(style):
        if len(texts) != RANKING_LABEL_COUNT:
            pin_text_error(
                "%s はランキング型（%s）のため順位ラベルがちょうど%d件必要ですが、%d件でした。"
                % (slot, style, RANKING_LABEL_COUNT, len(texts))
            )
        over = [v for v in texts if len(v) > RANKING_LABEL_MAX_LEN]
        if over:
            pin_text_error(
                "%s はランキング型のため各順位ラベルは%d文字以内が必要です: %s"
                % (slot, RANKING_LABEL_MAX_LEN, "／".join("%s（%d文字）" % (v, len(v)) for v in over))
            )
    return texts


# --- 型ごとの指示方針（rules/image-generation-flow.md 1-3節の表を正本としてここへ一本化。D-0126） ---
TYPE_GUIDANCE = {
    "写真ヒーロー": "物撮り・情景写真として、メイン画像と同様の方向性で仕上げる。",
    "比較グリッド": "二〜四項目を並べたグリッド／表形式にする。各項目にラベルと短い説明を付ける。",
    "手順図解": "三〜五ステップを段組みで示す。各段に番号とキャプションを付ける。",
    "チェックリスト": "三〜六項目のチェックボックス風レイアウトにする。",
    "ビフォーアフター": "左右または上下で対比構造にする。",
    # 最初に列挙した文言は問いではなく答えの言い切りにする（L100・GD-0036の疑問形チェックに合わせて生成側で守る）。
    # 「文言その[漢数字]」の語はここに書かない（analyze-pin-metrics.py の文言件数がずれるため）。
    "Q&A形式": (
        "質問と回答を吹き出し等で対比させる。"
        "最初に列挙した文言は問いではなく答えの言い切りにして、一番目立つ吹き出しに置く（文末を「？」にしない）。"
        "問いの中身を見せるときは、二つ目以降に列挙した文言で示す。"
    ),
    "ポイント整理": "記事の要点を三〜四個の箇条書き風レイアウトで見せる。",
    # ランキング型は渡された順位ラベル（--pinN-text）を埋め込む形にする（D-0144・D-0148）。
    # 他の型と違い、この値は format() 用のテンプレートであり、そのままは使わない
    # （埋め込みは ranking_guidance() が行う）。
    "ランキング": (
        "一位〜三位の順位構造（番付形式）にする。"
        "一位には「{label1}」、二位には「{label2}」、三位には「{label3}」という文言を、"
        "それぞれの順位の枠内に読みやすい文字で焼き込む。"
        "空欄・破線・点線など「記入欄が空のまま」に見える表現は作らない。"
        "指定した三つの文言以外の説明文や商品名・ブランド名を勝手に描き足さない。"
    ),
    "数字訴求型": "統計・数字を大きく見せるインフォグラフィック風にする。",
    "用語解説型": "辞書・用語集ふうのレイアウトにする。",
    "シーン別ガイド": "用途・シチュエーション別に分岐したレイアウトにする。",
    "相関図フローチャート": "要素同士の関係性を線・矢印で示す図にする。",
}


# 比較の二分割構図（実験 EX-0004・D-0317）。判定は戻し（2026-12-06）のため自動適用はしない（D-0340）。
# --compare-split を付けたPinだけが二分割になる（付けて条件を満たさなければエラー）。
# 固定する値は、ピン354以降44枚の実測の最頻値: 文言3件（2件と同数・見出し1＋左右の対象2）・CTA帯なし・配色は全画像共通の3色基調。
COMPARE_SPLIT_AUTO = False
COMPARE_SPLIT_OPT = "--compare-split"
COMPARE_SPLIT_STYLE = "比較グリッド"
COMPARE_SPLIT_TEXT_COUNT = 3
COMPARE_SPLIT_TEXT_POSITION = (
    "文言その一は画像の上部に一行で、文言その二は左の区画の上部に、文言その三は右の区画の上部に、"
    "白抜き等の読みやすい文字で配置する。"
)
COMPARE_SPLIT_GUIDANCE = (
    "画像の中央に縦の細い線を一本だけ引き、左右二つの同じ大きさの区画に分ける。"
    "左の区画には文言その二の対象、右の区画には文言その三の対象を、同じ構成で一つずつ置く。"
    "文言その一は画像全体の見出しとして区画の外に一行で描き、文言その二・その三は各区画の対象の名前として描く。"
    "左右の区画で色や背景を変えず、琥珀・生成り・深い茶の三色基調で統一する。"
    "帯や矢印、三つ目の区画は作らない。"
)


# 実験B（W49 P-2・EX-0011・D-0343）: 範囲内の1件目だけ、画像の最初の文言とタイトル1行目を問いかけ型にする。
# 範囲＝ピン番号が HEAD_QUESTION_EXPERIMENT_FROM_PIN 以上で、ファイル名の末尾が「-01」のピン（記事の1件目）。
# 2件目以降（-02 以降・先行ピン・差し替えピン）と範囲外は従来どおり（答えの言い切り）。
# 戻し方: HEAD_QUESTION_EXPERIMENT_AUTO を False にする（この1か所で、下の生成側の指示と
# check-pin-image-style.py の疑問形検査（GD-0036）の例外が一緒に止まる）。
# 誠実さ: 疑問文は誘導先の記事の本文（見出しの節）で答えているものに限る。記事に答えの無い問い・あおる問いにしない。
HEAD_QUESTION_EXPERIMENT_AUTO = True
HEAD_QUESTION_EXPERIMENT_FROM_PIN = 503
HEAD_QUESTION_EXPERIMENT_SLOT = "pin1"   # 4枚モードで記事の1件目になるスロット
HEAD_QUESTION_EXPERIMENT_FIRST_SUFFIX = "-01"   # ピンmdのファイル名末尾が「-01」＝記事の1件目
GUIDANCE_QA_QUESTION_FIRST = (
    "質問と回答を吹き出し等で対比させる。"
    "最初に列挙した文言は、記事で答えている問いかけ（文末は「？」）にして、一番目立つ吹き出しに置く。"
    "答えは、二つ目以降に列挙した文言で示す。"
    "問いは、リンク先の記事の本文で答えているものに限り、記事に答えの無い問いやあおる問いにしない。"
)
# Q&A形式以外の型の範囲内の1件目では、型の指示方針はそのまま、この1文を後ろに足す（実験B）。
GUIDANCE_QUESTION_FIRST_ADDON = (
    "加えて、最初に列挙した文言は、記事で答えている問いかけ（文末は「？」）にして、一番目立つ位置に置く。"
    "問いは、リンク先の記事の本文で答えているものに限り、記事に答えの無い問いやあおる問いにしない。"
)
RE_PIN_FILE_NUMBER = re.compile(r"-pin-(\d+)-")


def head_question_experiment_range(pin_num):
    """ピン番号が実験Bの範囲か。AUTO が False なら常に False。"""
    return bool(HEAD_QUESTION_EXPERIMENT_AUTO and pin_num is not None and pin_num >= HEAD_QUESTION_EXPERIMENT_FROM_PIN)


def head_question_experiment_applies(pin_num, file_name):
    """実験Bの範囲内の1件目か（範囲内で、ファイル名末尾が -01）。"""
    return (head_question_experiment_range(pin_num)
            and os.path.splitext(file_name or "")[0].endswith(HEAD_QUESTION_EXPERIMENT_FIRST_SUFFIX))


def new_article_first_pin_number(slug, pins_dir=None):
    """4枚モードで slug の記事の1件目（pin1）になるピン番号。
    ピンmd（末尾 -01）が既にあればその番号、無ければ output/pins/ の最大番号の次。取れなければ None。"""
    pins_dir = pins_dir or os.path.join(os.path.dirname(os.path.dirname(SCRIPT_DIR)), "output", "pins")
    try:
        names = os.listdir(pins_dir)
    except OSError:
        return None
    biggest = 0
    for name in names:
        m = RE_PIN_FILE_NUMBER.search(name)
        if not m:
            continue
        number = int(m.group(1))
        if name.endswith("-%s-01.md" % slug):
            return number
        biggest = max(biggest, number)
    return biggest + 1 if biggest else None


def first_slot_question_experiment(slug, slot, pins_dir=None):
    """4枚モードの slot が実験Bの範囲内の1件目か。"""
    if slot != HEAD_QUESTION_EXPERIMENT_SLOT:
        return False
    return head_question_experiment_range(new_article_first_pin_number(slug, pins_dir))


# 実験（W52 P-1・EX-0014・D-0355）: 範囲内のピン画像の背景を寒色の無地にする。
# 範囲＝ピン番号が COOL_BACKGROUND_EXPERIMENT_FROM_PIN 以上（4枚モードの pin1〜3・先行ピンのモード）。
# 変えるのは背景の指定だけ（主題物・器・紅茶の色・文字の型・構図の型は変えない）。hero・商品画像・動画は対象外。
# 戻し方: COOL_BACKGROUND_EXPERIMENT_AUTO を False にする（台帳の背景小物の値は記録のまま残る）。
#   False にすると、送信用JPEGの左右の帯の色（publish-pin-images.py の pad_colors・D-0357）も生成り色に戻る。
COOL_BACKGROUND_EXPERIMENT_AUTO = True
COOL_BACKGROUND_EXPERIMENT_FROM_PIN = 563
COOL_BACKGROUND_AXIS_VALUE = "寒色の無地"   # 台帳の「背景小物」の代わりに依頼文へ書く値
COOL_BACKGROUND_COMPOSITION_RULE = "背景と器を置く面は、淡い青や青灰などの寒色の無地にする。"
COOL_BACKGROUND_EXCLUDE_RULE = "背景に木目・布・生成り色は使わない。"
# BRAND_FINISH_RULES の色の行（「全体の色は…」）は背景とぶつかるため、範囲内はこの行に差し替える。
COOL_BACKGROUND_COLOR_RULE = "背景を除く色は、琥珀色・生成り・深い茶色の三色を基調にする。"
COOL_BACKGROUND_FINISH_RULES = [COOL_BACKGROUND_COLOR_RULE] + BRAND_FINISH_RULES[1:]


def cool_background_experiment_range(pin_num):
    """ピン番号が寒色背景の実験の範囲か。AUTO が False なら常に False。"""
    return bool(COOL_BACKGROUND_EXPERIMENT_AUTO and pin_num is not None
                and pin_num >= COOL_BACKGROUND_EXPERIMENT_FROM_PIN)


def pin_number_for_slot(slug, slot, pins_dir=None):
    """4枚モードの slot（pin1〜pin3）のピン番号。そのピンmdがあればその番号、
    無ければ記事の1件目の番号から数える。取れなければ None。"""
    pins_dir = pins_dir or os.path.join(os.path.dirname(os.path.dirname(SCRIPT_DIR)), "output", "pins")
    index = piv.PIN_SLOTS.index(slot)
    own = re.compile(r"-pin-(\d+)-%s-%02d\.md$" % (re.escape(slug), index + 1))
    try:
        names = os.listdir(pins_dir)
    except OSError:
        return None
    for name in names:
        m = own.search(name)
        if m:
            return int(m.group(1))
    first = new_article_first_pin_number(slug, pins_dir)
    return None if first is None else first + index


# 台帳・pick-image-variation.py 側の型名は変更せず、依頼文へ埋め込む時だけ表記を差し替える
# （型名を変えると check-pin-image-style.py の重複判定と台帳の既存値が壊れるため）。
STYLE_DISPLAY_NAME = {"Q&A形式": "一問一答形式"}


def display_style(style):
    return STYLE_DISPLAY_NAME.get(style, style)


def build_drink_hero_prompt(row, texts, wording, subject=None):
    """ピンを出さない飲みものの記事の hero の依頼文（D-0359）。節構成と、比率・文字・右下を空ける指定は
    build_hero_prompt と同じにし、飲みもの別の文だけを wording（HERO_DRINK_WORDING の値）から取る。"""
    row = dict(row, background=wording["background"].get(row["background"], row["background"]))
    return "\n".join([
        section(SEC_RATIO, [hero_ratio_head()]),
        section(SEC_PURPOSE, [wording["purpose"]]),
        section(SEC_COMPOSITION, [
            "主題は、%s。" % (subject or wording["subject"]),
            axis_summary(row) + "の構図で、物撮りまたは情景写真として仕上げる。",
        ] + wording["composition"]),
        hero_text_section(row["text_position"], texts),
        section(SEC_EXCLUDE, HERO_EXCLUDE_RULES + wording["exclude"] + [REALISM_EXCLUDE_RULE]),
        section(SEC_FINISH, BRAND_FINISH_RULES + [hero_ratio_tail()]),
    ])


def build_hero_prompt(row, texts):
    """hero用の依頼文を6節構成で組み立てる（D-0172・heroに【誘導の帯】は無い）。"""
    return "\n".join([
        section(SEC_RATIO, [hero_ratio_head()]),
        section(SEC_PURPOSE, [HERO_PURPOSE]),
        section(SEC_COMPOSITION, [
            axis_summary(row) + "の構図で、物撮りまたは情景写真として仕上げる。",
            REALISM_COMPOSITION_RULE,
        ]),
        hero_text_section(row["text_position"], texts),
        section(SEC_EXCLUDE, HERO_EXCLUDE_RULES + [REALISM_EXCLUDE_RULE]),
        section(SEC_FINISH, BRAND_FINISH_RULES + [hero_ratio_tail()]),
    ])


def is_ranking(style):
    """型名にランキングが含まれるか（D-0144）。"""
    return RANKING_KEY in style


def ranking_guidance(labels):
    return TYPE_GUIDANCE[RANKING_KEY].format(label1=labels[0], label2=labels[1], label3=labels[2])


def check_compare_split(slot, style, texts):
    """--compare-split の条件（型が比較グリッド・文言がちょうど3件）を満たさなければ exit 1。"""
    if style != COMPARE_SPLIT_STYLE:
        pin_text_error("%s の型は「%s」のため %s を付けられません（付けられるのは型「%s」だけ）。"
                       % (slot, style, COMPARE_SPLIT_OPT, COMPARE_SPLIT_STYLE))
    if len(texts) != COMPARE_SPLIT_TEXT_COUNT:
        pin_text_error("%s は %s のため文言がちょうど%d件（見出し・左の対象・右の対象）必要ですが、%d件でした。"
                       % (slot, COMPARE_SPLIT_OPT, COMPARE_SPLIT_TEXT_COUNT, len(texts)))


def is_compare_split(style, texts):
    """二分割構図の自動適用の判定。COMPARE_SPLIT_AUTO が False の間は常に False（EX-0004 は戻し・D-0340）。"""
    return COMPARE_SPLIT_AUTO and style == COMPARE_SPLIT_STYLE and len(texts) == COMPARE_SPLIT_TEXT_COUNT


def build_pin_prompt(row, style, texts, cta_text=None, compare_split=False, question_first=False,
                     cool_background=False):
    """Pin一枚分の依頼文を組み立てる。cta_textがあればCTA帯の指示を足す（D-0152）。
    compare_split=True（--compare-split）は型の指示方針を左右二分割に置き換え、CTA帯は付けない。
    question_first=True（実験B・範囲内の1件目）は、型「Q&A形式」の指示方針を「最初の文言は問いかけ」へ置き換える。
    cool_background=True（寒色背景の実験の範囲内）は、背景の指定だけを寒色の無地に差し替える。"""
    compare_split = compare_split or is_compare_split(style, texts)
    if compare_split:
        cta_text = None   # 二分割構図のPinはCTA帯なしに固定する（EX-0004）
    ranking = is_ranking(style)
    if compare_split:
        guidance = COMPARE_SPLIT_GUIDANCE
        if cool_background:   # 「三色基調で統一」が背景にも掛からないようにする
            guidance = guidance.replace("琥珀・生成り・深い茶の三色基調で統一する。",
                                        "背景を除く色は琥珀・生成り・深い茶の三色基調で統一する。")
    elif ranking:
        guidance = ranking_guidance(texts)
    elif question_first and HEAD_QUESTION_EXPERIMENT_AUTO and style == "Q&A形式":
        guidance = GUIDANCE_QA_QUESTION_FIRST   # 実験B: 範囲内の1件目では、この指示が従来のQ&A指示より優先される
    else:
        guidance = TYPE_GUIDANCE.get(style)
    if guidance is None:
        print("型ごとの指示方針が未定義です（TYPE_GUIDANCEにない型）: %s" % style)
        sys.exit(1)
    if question_first and HEAD_QUESTION_EXPERIMENT_AUTO and style != "Q&A形式":
        guidance = guidance + GUIDANCE_QUESTION_FIRST_ADDON   # 実験B: Q&A型以外の1件目にも問いかけ指示を足す
    photo = is_photo_style(style)
    composition = [
        "型は「%s」。" % display_style(style),
        guidance,
        (axis_summary(row, COOL_BACKGROUND_AXIS_VALUE) if cool_background else axis_summary(row)) + "を反映する。",
    ]
    if cool_background:
        composition.append(COOL_BACKGROUND_COMPOSITION_RULE)
    if photo:
        composition.append(REALISM_COMPOSITION_RULE)
    exclude = EXCLUDE_RULES + ([REALISM_EXCLUDE_RULE] if photo else [])
    if cool_background:
        exclude = exclude + [COOL_BACKGROUND_EXCLUDE_RULE]
    finish = COOL_BACKGROUND_FINISH_RULES if cool_background else BRAND_FINISH_RULES
    parts = [
        section(SEC_RATIO, [pin_ratio_head()]),
        section(SEC_PURPOSE, [PIN_PURPOSE]),
        section(SEC_COMPOSITION, composition),
        pin_text_section(row["text_position"], texts, ranking, bool(cta_text), compare_split),
    ]
    if cta_text:
        parts.append(section(SEC_CTA, cta_instruction(cta_text)))
    parts.extend([
        section(SEC_EXCLUDE, exclude),
        section(SEC_FINISH, finish + [pin_ratio_tail()]),
    ])
    return "\n".join(parts)


# --- ChatGPT入力欄への投入用JavaScript（D-0193） ---
# 合成イベント（computer:type / left_click）の不達が常態化しているため、入力と送信は
# javascript_tool 経由を標準手順とする（rules/image-generation-flow.md 2-0の1項）。
# JSコードはAIが書き起こさず、この出力に同梱したものをそのまま使わせる（セレクタ取り違え防止）。
# プロンプト文字列は json.dumps でJSの文字列リテラルへ埋め込む（引用符・バックスラッシュ・
# 改行を安全にエスケープするため。手書きの文字列連結はしない）。

JS_INSERT_TMPL = (
    "(function()"
    + "{"
    + "var e=document.querySelector('#prompt-textarea')"
    "||document.querySelector('div.ProseMirror[contenteditable=\"true\"]')"
    "||document.querySelector('textarea');"
    "if(!e)return 'ERROR:editor-not-found';"
    "e.focus();var r=document.createRange();r.selectNodeContents(e);"
    "var s=getSelection();s.removeAllRanges();s.addRange(r);"
    "document.execCommand('delete');"
    "document.execCommand('insertText',false,%s);"
    "return 'OK len='+((e.innerText||e.value||'').length);"
    + "}"
    + ")()"
)

JS_SEND = (
    "(function()"
    + "{"
    + "var b=document.querySelector('[data-testid=send-button]')"
    "||Array.from(document.querySelectorAll('button')).find(function(x)"
    + "{"
    + "var a=x.getAttribute('aria-label')||'';return /\u9001\u4fe1|Send/.test(a);"
    + "}"
    + ");"
    "if(!b)return 'ERROR:send-button-not-found';"
    "if(b.disabled)return 'WAIT:send-button-disabled';"
    "b.click();return 'CLICKED path='+location.pathname;"
    + "}"
    + ")()"
)

JS_CONFIRM = (
    "(function()"
    + "{"
    + "var e=document.querySelector('#prompt-textarea')"
    "||document.querySelector('div.ProseMirror[contenteditable=\"true\"]')"
    "||document.querySelector('textarea');"
    "return 'path='+location.pathname+' len='+(((e&&(e.innerText||e.value))||'').length);"
    + "}"
    + ")()"
)


def print_js_section(blocks):
    """プロンプト本文の後ろに、javascript_tool 用の呼び出しコードを出力する（D-0193）。"""
    print("=== javascript_tool 用（ツール名は mcp__claude-in-chrome__javascript_tool を使うこと） ===")
    print("判定基準: JS-3 の len が 0 かつ path が /c/ で始まっていれば送信成功。"
          "JS-2 が WAIT を返した場合は2秒待って JS-2 を再実行（最大2回まで）。")
    print("このゾーンはツール呼び出し用であり、ChatGPTの入力欄へ貼る文章ではない。"
          "ピンファイルのプロンプト全文にも記録しない。")
    print()
    for name, body in blocks:
        print("[JS-1 入力] %s" % name)
        print(JS_INSERT_TMPL % json.dumps(body, ensure_ascii=False))
        print()
    print("[JS-2 送信]（JS-1の約2秒後に実行する）")
    print(JS_SEND)
    print()
    print("[JS-3 送信確認]（JS-2の約3秒後に実行する）")
    print(JS_CONFIRM)
    print()


# --- 先行ピン1枚用のモード（D-0256・D-0275） ---
# 既存記事へ足す先行ピンの依頼文を1枚分だけ出す。番号・構図4軸・型の候補は
# piv.advance_pin_plan() が決め（台帳は書き換えない）、ここでは依頼文に組み立てるだけにする。
# 依頼文の節構成・右下を空ける指示（D-0274）・文言の検査は4枚モードと同じ関数を通す。
ADVANCE_PIN_OPT = "--advance-pin"
ADVANCE_STYLE_OPT = "--style"
ADVANCE_SLOT = "pin"  # --pin-text・--prompt-only pin のスロット名
ADVANCE_USAGE = (
    'usage: make-image-prompt.py %s <slug> %s "<型名>" %s "文言1｜文言2" [%s %s]'
    % (ADVANCE_PIN_OPT, ADVANCE_STYLE_OPT, pin_text_opt(ADVANCE_SLOT), PROMPT_ONLY_OPT, ADVANCE_SLOT)
)


# --- heroだけのモード（ピンを出さない飲みものの記事・D-0359） ---
HERO_ONLY_OPT = "--hero-only"
HERO_SUBJECT_OPT = "--subject"
HERO_ONLY_USAGE = 'usage: make-image-prompt.py %s <slug> %s "見出し文言" [%s "写すもの"] [%s hero]' % (
    HERO_ONLY_OPT, HERO_TEXT_OPT, HERO_SUBJECT_OPT, PROMPT_ONLY_OPT)


def _pop_option(argv, opt, usage=ADVANCE_USAGE):
    """argv から「opt 値」を取り除き、値を返す。opt が無ければ None。値が無ければ exit 1。"""
    if opt not in argv:
        return None
    i = argv.index(opt)
    if i + 1 >= len(argv):
        sys.stderr.write("%s の値が指定されていません。\n%s\n" % (opt, usage))
        sys.exit(1)
    value = argv[i + 1]
    del argv[i:i + 2]
    return value


def advance_main(argv):
    """--advance-pin <slug> --style <型名> --pin-text "…" [--prompt-only pin]"""
    slug = _pop_option(argv, ADVANCE_PIN_OPT)
    style_raw = _pop_option(argv, ADVANCE_STYLE_OPT)
    raw_text = _pop_option(argv, pin_text_opt(ADVANCE_SLOT))
    prompt_only = _pop_option(argv, PROMPT_ONLY_OPT)
    split_slot = _pop_option(argv, COMPARE_SPLIT_OPT)
    if split_slot is not None and split_slot != ADVANCE_SLOT:
        sys.stderr.write("先行ピンのモードでは %s に指定できるのは %s だけです（指定値: %s）。\n"
                         % (COMPARE_SPLIT_OPT, ADVANCE_SLOT, split_slot))
        sys.exit(1)
    if argv or not slug or slug.startswith("-"):
        sys.stderr.write(ADVANCE_USAGE + "\n")
        sys.exit(1)
    if prompt_only is not None and prompt_only != ADVANCE_SLOT:
        sys.stderr.write("先行ピンのモードでは %s に指定できるのは %s だけです（指定値: %s）。\n"
                         % (PROMPT_ONLY_OPT, ADVANCE_SLOT, prompt_only))
        sys.exit(1)

    plan = piv.advance_pin_plan(slug)
    if not plan["existing_pins"]:
        sys.stderr.write("output/pins/ に %s へ誘導する既存のピンがありません"
                         "（先行ピンは既存記事へ足すピンです。slugを確認する）。\n" % slug)
        sys.exit(1)
    candidates = "／".join(plan["candidates"])
    if style_raw is None:
        sys.stderr.write("%s が指定されていません。選べる型: %s\n" % (ADVANCE_STYLE_OPT, candidates))
        sys.exit(1)
    style = piv.resolve_style(style_raw)
    if style not in plan["candidates"]:
        sys.stderr.write(
            "【エラー】型「%s」は、この記事の他のピンか直近の先行ピンで使った型のため選べません。\n"
            "選べる型: %s\n" % (style, candidates))
        sys.exit(1)
    if raw_text is not None:
        reject_newline_text(pin_text_opt(ADVANCE_SLOT), raw_text)
    texts = parse_pin_texts(ADVANCE_SLOT, raw_text, style)
    if split_slot is not None:
        check_compare_split(ADVANCE_SLOT, style, texts)

    body = build_pin_prompt(plan["row"], style, texts, compare_split=split_slot is not None,
                            cool_background=cool_background_experiment_range(plan["pin_num"]))
    if prompt_only is not None:
        print(body)
        return
    print("■ 先行ピン1枚用（ピン%d・%s・型「%s」・この行はChatGPTへ貼らない）"
          % (plan["pin_num"], plan["file_name"], style))
    print()
    print("--- %s ---" % ADVANCE_SLOT)
    print(body)
    print()
    print_js_section([(ADVANCE_SLOT, body)])


def hero_only_main(argv):
    """--hero-only <slug> --hero-text "…" [--subject "…"] [--prompt-only hero]（台帳は読み書きしない）"""
    slug = _pop_option(argv, HERO_ONLY_OPT, HERO_ONLY_USAGE)
    raw_text = _pop_option(argv, HERO_TEXT_OPT, HERO_ONLY_USAGE)
    subject = _pop_option(argv, HERO_SUBJECT_OPT, HERO_ONLY_USAGE)
    prompt_only = _pop_option(argv, PROMPT_ONLY_OPT, HERO_ONLY_USAGE)
    if argv or not slug or slug.startswith("-") or prompt_only not in (None, "hero"):
        sys.stderr.write(HERO_ONLY_USAGE + "\n")
        sys.exit(1)
    fronts = [drinks_lib.read_front(os.path.join(d, slug + ".md"))
              for d in (drinks_lib.DRAFTS_DIR, drinks_lib.POSTS_DIR)]
    front = next((f for f in fronts if f is not None), None)
    if front is None:
        sys.stderr.write("記事がありません: %s（飲みものを drink から決めるため、下書きを先に作る）\n" % slug)
        sys.exit(1)
    if drinks_lib.pins_allowed(slug):
        sys.stderr.write("%s はピンを出す飲みものの記事です。%s は使えません（4枚モードで hero とピンの依頼文を作る）。\n"
                         % (slug, HERO_ONLY_OPT))
        sys.exit(1)
    drink = drinks_lib.drink_slug(front)
    if drink not in HERO_DRINK_WORDING:
        sys.stderr.write("飲みもの %s の hero の文が HERO_DRINK_WORDING にありません（記事の drink の書き忘れも確かめる）。\n" % drink)
        sys.exit(1)
    for opt, raw in ((HERO_TEXT_OPT, raw_text), (HERO_SUBJECT_OPT, subject)):
        if raw is not None:
            reject_newline_text(opt, raw)
    texts = parse_hero_texts(raw_text)
    body = build_drink_hero_prompt(piv.hero_only_row(slug), texts, HERO_DRINK_WORDING[drink], subject)
    if prompt_only is not None:
        print(body)
        return
    print("--- hero ---")
    print(body)
    print()
    print_js_section([("hero", body)])


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    # エラーはすべて標準エラーへ出すため、こちらも同じくUTF-8へ寄せる（既定のcp932だと文字化けする）
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    argv = sys.argv[1:]

    if ADVANCE_PIN_OPT in argv:
        advance_main(argv)
        return

    if HERO_ONLY_OPT in argv:
        hero_only_main(argv)
        return

    prompt_only = None
    if PROMPT_ONLY_OPT in argv:
        i = argv.index(PROMPT_ONLY_OPT)
        if i + 1 >= len(argv):
            sys.stderr.write("%s の値（スロット名）が指定されていません。\n" % PROMPT_ONLY_OPT)
            sys.exit(1)
        prompt_only = argv[i + 1]
        del argv[i:i + 2]
        if prompt_only not in piv.IMAGE_SLOTS:
            sys.stderr.write(
                "%s に指定できるのは %s のいずれかです（指定値: %s）。\n"
                % (PROMPT_ONLY_OPT, "／".join(piv.IMAGE_SLOTS), prompt_only)
            )
            sys.exit(1)

    split_slot = None
    if COMPARE_SPLIT_OPT in argv:
        i = argv.index(COMPARE_SPLIT_OPT)
        if i + 1 >= len(argv):
            pin_text_error("%s の値（スロット名）が指定されていません。" % COMPARE_SPLIT_OPT)
        split_slot = argv[i + 1]
        del argv[i:i + 2]
        if split_slot not in piv.PIN_SLOTS:
            pin_text_error("%s に指定できるのは %s のいずれかです（指定値: %s）。"
                           % (COMPARE_SPLIT_OPT, "／".join(piv.PIN_SLOTS), split_slot))

    raw_hero_text = None
    if HERO_TEXT_OPT in argv:
        i = argv.index(HERO_TEXT_OPT)
        if i + 1 >= len(argv):
            hero_text_error("%s の値が指定されていません。" % HERO_TEXT_OPT)
        reject_newline_text(HERO_TEXT_OPT, argv[i + 1])
        raw_hero_text = argv[i + 1]
        del argv[i:i + 2]

    raw_texts = {}
    for slot in piv.PIN_SLOTS:
        opt = pin_text_opt(slot)
        if opt in argv:
            i = argv.index(opt)
            if i + 1 >= len(argv):
                pin_text_error("%s の値が指定されていません。" % opt)
            reject_newline_text(opt, argv[i + 1])
            raw_texts[slot] = argv[i + 1]
            del argv[i:i + 2]

    if len(argv) != 1:
        print(
            'usage: make-image-prompt.py <slug> %s "見出し文言" ' % HERO_TEXT_OPT
            + " ".join('%s "文言1｜文言2"' % pin_text_opt(s_) for s_ in piv.PIN_SLOTS)
        )
        sys.exit(1)
    slug = argv[0]

    rows = piv.read_ledger()
    by_type = {r["image_type"]: r for r in rows if r["slug"] == slug and r["image_type"] in piv.IMAGE_SLOTS}

    missing = [s for s in piv.IMAGE_SLOTS if s not in by_type]
    if missing:
        print("台帳（data/image-variation.tsv）に %s の行がありません: %s" % (slug, "・".join(missing)))
        print("先に python site/scripts/pick-image-variation.py %s を実行してください。" % slug)
        sys.exit(1)

    styles = {s: by_type[s]["image_style"].strip() for s in piv.PIN_SLOTS}
    blanks = [s for s in piv.PIN_SLOTS if not styles[s]]
    if blanks:
        print("型（image_style）が未記録です: %s" % "・".join(blanks))
        print("先に型を選定し、次を実行してから再実行してください:")
        print('  python site/scripts/pick-image-variation.py --set-style %s "pin1=<型名>" "pin2=<型名>" "pin3=<型名>"' % slug)
        sys.exit(1)

    values = [styles[s] for s in piv.PIN_SLOTS]
    if len(set(values)) != len(values):
        dupes = sorted({v for v in values if values.count(v) > 1})
        print("pin1〜3の型が重複しています（重複した型: %s）。" % "／".join(dupes))
        print("台帳の型選定をやり直してから再実行してください（同一記事内で異なる3つの型が必要）。")
        sys.exit(1)

    # --- 画像内文言の検証（D-0148・プロンプトを1行も出力する前に全スロットを判定する） ---
    hero_texts = parse_hero_texts(raw_hero_text)
    texts = {}
    for slot in piv.PIN_SLOTS:
        texts[slot] = parse_pin_texts(slot, raw_texts.get(slot), styles[slot])

    if split_slot is not None:
        check_compare_split(split_slot, styles[split_slot], texts[split_slot])

    # --- 条件による分岐（D-0152・余りの判定は piv 側の1関数に集約） ---
    conditions = piv.conditions_for_slug(slug, rows)
    info_condition = conditions[0] if conditions else None
    cta_condition = conditions[1] if conditions else None

    if info_condition == piv.CONDITION_LOW:
        check_low_info_condition(slug, styles, texts)

    # CTA文言は --pinN-text の件数制限の対象外のため、件数検証の後にここで足す（D-0152）。
    # 文言はピン単位で変える（D-0157）。添字の計算は piv 側の1関数に集約し、ここでは複製しない。
    cta_texts = {slot: None for slot in piv.PIN_SLOTS}
    if cta_condition == piv.CTA_YES:
        article_seq = piv.seq_for_slug(slug, rows)
        for pin_no, slot in enumerate(piv.PIN_SLOTS, start=1):
            cta_texts[slot] = piv.cta_text_for_seq(article_seq, pin_no)
    for slot in piv.PIN_SLOTS:
        if slot == split_slot or is_compare_split(styles[slot], texts[slot]):
            cta_texts[slot] = None   # 二分割構図のPinはCTA帯なしに固定する（EX-0004）

    # 実験B（D-0343）: 範囲内の1件目（pin1）だけ、最初の文言を問いかけ型にする。
    question_first = {slot: first_slot_question_experiment(slug, slot) for slot in piv.PIN_SLOTS}
    if question_first[HEAD_QUESTION_EXPERIMENT_SLOT]:
        head = texts[HEAD_QUESTION_EXPERIMENT_SLOT][0]
        if not head.endswith(("？", "?")):
            sys.stderr.write(
                "【警告】実験B（ピン%d以降の1件目）: %s の最初の文言「%s」が問いかけ（文末「？」）ではありません。"
                "記事で答えている問いかけにしてください（rules/image-generation-flow.md）。\n"
                % (HEAD_QUESTION_EXPERIMENT_FROM_PIN, HEAD_QUESTION_EXPERIMENT_SLOT, head))

    blocks = [("hero", build_hero_prompt(by_type["hero"], hero_texts))]
    for slot in piv.PIN_SLOTS:
        blocks.append((slot, build_pin_prompt(by_type[slot], styles[slot], texts[slot], cta_texts[slot],
                                                   compare_split=(slot == split_slot),
                                                   question_first=question_first[slot],
                                                   cool_background=cool_background_experiment_range(
                                                       pin_number_for_slot(slug, slot)))))

    if prompt_only is not None:
        # 区切り行・条件メタ行・JS注入コード・操作手順は一切出さない（D-0199）。
        print(dict(blocks)[prompt_only])
        return

    if conditions:
        print("■ 条件: %s／%s（D-0152・この行はChatGPTへ貼らない）" % (info_condition, cta_condition))
        if cta_condition == piv.CTA_YES:
            listed = "／".join(
                "%s=%s" % (slot, "「%s」" % cta_texts[slot] if cta_texts[slot] else "なし（二分割）")
                for slot in piv.PIN_SLOTS
            )
            print("■ CTA文言: %s（3枚とも別の文言・この行も貼らない）" % listed)
        print()

    if question_first[HEAD_QUESTION_EXPERIMENT_SLOT]:
        print("■ 実験B: %s は記事の1件目（ピン%d以降）のため、最初の文言とタイトル1行目を記事で答えている問いかけ型にする"
              "（2件目以降は答えの言い切り・この行はChatGPTへ貼らない）" % (
                  HEAD_QUESTION_EXPERIMENT_SLOT, HEAD_QUESTION_EXPERIMENT_FROM_PIN))
        print()

    for name, body in blocks:
        print("--- %s ---" % name)
        print(body)
        print()

    print_js_section(blocks)


if __name__ == "__main__":
    main()
