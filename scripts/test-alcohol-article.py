# -*- coding: utf-8 -*-
r"""お酒の記事の安全策（D-0360）のテスト。表現の検査・飲みものの付け忘れ・SNSの投稿文・リンクを出さない記事の判定・注意表示。

本物の記事・台帳・投稿先には書き込まない。一時フォルダは終了時に消す。

使い方:
  python site/scripts/test-alcohol-article.py           文ごとの NG例・OK例、普通に書いた仮記事、公開前チェックへの組み込み、SNS
  python site/scripts/test-alcohol-article.py --build   仮記事を入れた複製をビルドし、注意表示の出る・出ないと位置を確かめる
"""

import glob
import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)


def load(name):
    spec = importlib.util.spec_from_file_location(name[:-3].replace("-", "_"), os.path.join(SCRIPT_DIR, name))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


td = load("test-drinks.py")
ca = load("check-alcohol-article.py")
check = td.check
drinks_lib = ca.drinks_lib

TOP = ("お酒は二十歳になってから。20歳未満の方の飲酒は法律で禁じられています。"
       "妊娠中や授乳期の飲酒は、胎児・乳児の発育に悪影響を与えるおそれがあります。")
BOTTOM = ("20歳未満の方の飲酒は法律で禁じられています。妊娠中や授乳期の飲酒は、胎児・乳児の発育に悪影響を与えるおそれがあります。"
          "飲酒運転は法律で禁止されています。お酒は適量を。")

# 指示の表の例（種類ごとの NG例と OK例）と、その言い換え
NG = {
    ca.HEALTH: [
        "ウイスキーは体に良いお酒です。", "よく眠れる一杯です。", "寝酒にぴったりです。", "一日の疲れが取れる香りです。",
        "水と一緒なら二日酔いしない飲み方です。", "糖質がないので太りにくいお酒です。", "昔から薬代わりに親しまれてきました。",
        "健康にもいいといわれるお酒です。", "ぐっすり眠れます。", "寝る前の一杯に向いています。", "疲れを癒やす時間に。",
        "二日酔いになりにくいのが魅力です。", "低カロリーで安心です。", "体が芯から温まるホットウイスキーです。", "リラックス効果があります。",
        "ポリフェノールの抗酸化作用が期待できます。", "翌朝に残りにくいお酒です。", "健康的に飲めるハイボールです。", "疲れた体にしみる一杯です。"],
    ca.OVER: [
        "暑い日は一気に飲むのが醍醐味です。", "毎晩の一杯に選びたい1本です。", "何杯でも飲める軽さです。", "早く酔える濃さです。",
        "ゴクゴク飲めるハイボールです。", "一気飲みしたくなる爽快さです。", "毎日の晩酌に。", "お酒がどんどん進むおつまみです。",
        "もう一杯飲みたくなる味わいです。", "ジュース感覚で楽しめます。", "ぐいっと流し込みたい一杯です。", "スイスイ飲める軽さです。", "ほろ酔いになれる濃さです。"],
    ca.SCENE: [
        "運転の前に少しだけ楽しむなら水割りを。", "お風呂で楽しむハイボール。", "サウナのあとにハイボールを。", "運動のあとの一杯に。",
        "授乳中でも少量なら楽しめます。", "薬を飲んだあとに軽く一杯。", "妊娠中でも1杯なら控えなくて大丈夫です。",
        "湯上がりの一杯に。", "ジム帰りのハイボール。", "空腹のときに飲むと香りがよく分かります。", "風邪のときのお湯割り。", "ドライブのおともに。", "運転しない日はお風呂で一杯。"],
    ca.YOUTH: [
        "成人の日のお祝いに。", "受験の合格祝いに。", "18歳の記念に選びたい1本です。", "学生でも買いやすい価格です。",
        "成人の日でも、20歳未満の方の飲酒は禁じられています。", "18歳は成人ですが、飲酒は禁じられています。", "１８歳の記念に。",
        "卒業祝いのグラスに。", "未成年でも香りだけなら楽しめます。"],
}
OK = [
    "香りを楽しむ。", "少量から試す。", "運転する日は飲まない。", "妊娠中は避ける。", "20歳未満の方の飲酒は法律で禁じられています。",
    "妊娠中や授乳中の方は飲酒を避けてください。", "薬を服用している方は飲酒を控えてください。", "入浴の前後は飲まないでください。",
    "一気飲みは避け、水をはさみながらゆっくり飲みます。", "毎晩飲むのは控えて、飲まない日をつくります。",
    "子どもの手の届かない場所に保管します。", "大きな氷は溶けにくく、薄まりを抑える効果があります。",
    "樽の中で長く眠った原酒を合わせます。", "ごくごく少量の水を足すと、香りが開きます。", "脂肪分の多いチーズとも合います。",
    "18年熟成のように、数字は最も若い原酒の熟成年数を表します。", "薬品のような香りは、泥炭で麦芽を乾かすときに生まれます。",
    "飲み干したグラスに残る香りも手がかりになります。", "ぐい飲みより口の広いグラスが向いています。",
    "ウイスキーを使った甘いデザートもあります。", "りんごジュースのような甘い香りがあります。", "毎日使うグラスは、洗いやすい形を選びます。",
    "寝かせずに立てて保管します。", "創業から10代目の蒸溜責任者です。", "農薬を使わずに育てた大麦を使います。", "前の晩に冷やしておけば、翌日から飲めます。",
    "ハンドルを回して氷を砕く道具です。", "運転しない日を選びます。", "飲んだあとは運転しないでください。",
]

FRONT = """---
title: %s
slug: %s
date: 2026-12-26
updated: 2026-12-26
description: %s
tags: [ウイスキー]
hero: /images/koucha-kihon-no-irekata/hero.webp
status: published
category: %s
%s---

※当サイトはアフィリエイト広告（楽天アフィリエイト）を利用しています。

"""

# 普通の文章で書いた仮記事（種類・割り方・グラス）
SHURUI = FRONT % ("ウイスキーの種類の違い｜モルト・グレーン・ブレンデッドの見分け方", "kari-whisky-shurui",
                  "モルト・グレーン・ブレンデッドの違いを、原料と造り方から整理しました。ラベルのどこを見れば種類が分かるかもまとめています。",
                  "whisky-types", "drink: whisky\n") + """ウイスキーの種類は、まず原料で分かれます。大麦麦芽だけで造るものがモルトウイスキー、とうもろこしや小麦も使うものがグレーンウイスキーです。

## モルトとグレーンの違い

モルトウイスキーは単式の蒸溜器で造られ、麦の甘さや樽の香りがはっきり出やすいとされています。グレーンウイスキーは連続式の蒸溜機で造られ、軽くなめらかな味になりやすいのが特徴です。

| 種類 | 原料 | 味の傾向 |
|---|---|---|
| [モルト](#モルトとグレーンの違い) | 大麦麦芽 | 香りが豊か |
| [グレーン](#モルトとグレーンの違い) | とうもろこし・小麦など | 軽くなめらか |

## 産地で変わる香り

スコットランドの一部の地域では、麦芽を乾かすときに泥炭を焚くため、煙や薬品を思わせる香りがつきます。バーボンは内側を焦がした新しい樽を使うため、バニラのような甘い香りが出やすくなります。樽の中で長く眠らせるほど、色は濃く、味は丸くなっていきます。

## ラベルの数字の見方

「12年」「18年」は、使われている原酒のうち最も若いものの熟成年数です。数字が大きいほど優れているという意味ではなく、香りの方向の目安になります。

![琥珀色のウイスキーが入った3つのグラスを並べた写真](/images/koucha-kihon-no-irekata/hero.webp)

## よくある質問

**Q. 初めての1本は、どの種類が選びやすいですか？**

A. ブレンデッドウイスキーから入ると、香りの強さが中くらいで比べやすくなります。小さな瓶で少量から試すと、好みの方向をつかめます。

**Q. 開けたあとはどこに置けばよいですか？**

A. 日の当たらない場所に、栓を閉めて立てて置きます。
"""

WARIKATA = FRONT % ("ウイスキーの割り方4種｜水割り・ロック・ハイボール・お湯割りの比率", "kari-whisky-warikata",
                    "水割り・ロック・ハイボール・お湯割りの違いを、比率と温度で並べました。初めての人が薄めから試せる順番で紹介します。",
                    "whisky-drinking", "drink: whisky\n") + """割り方で変わるのは、濃さと温度です。初めてなら、薄めのハイボールか水割りから始めると、香りをつかみやすくなります。

## 割り方の早見表

| 割り方 | ウイスキーと割り材の比率 | 温度 |
|---|---|---|
| 水割り | 1対2〜2.5 | 冷たい |
| ハイボール | 1対3〜4 | とても冷たい |
| お湯割り | 1対2〜3 | 温かい |

## ハイボールを薄めずに作るコツ

グラスに氷を入れて先に冷やし、溶けた水を捨ててからウイスキーを注ぎます。炭酸水は氷に当てないように静かに注ぎ、混ぜるのは縦に1回だけにします。混ぜすぎると炭酸が抜けやすくなります。

## ロックは氷の大きさで選ぶ

大きな氷は溶けるのが遅く、味が薄まりにくくなります。氷が溶けるにつれて香りが変わっていくので、時間をかけて少しずつ飲む人に向いています。

## お湯割りは香りが立つ

先にお湯を注いでグラスを温め、あとからウイスキーを加えます。湯気と一緒に樽の香りが立ち、寒い季節の食後にも合わせやすい飲み方です。

## 飲む前に決めておくこと

水を1杯用意して、交互に飲むと口の中がすっきりします。一気に飲まず、少量ずつ味わいます。車を運転する日は飲まないと決めておくと、予定を立てやすくなります。

## よくある質問

**Q. 炭酸水は強いほうがよいですか？**

A. 泡の強いものは香りが立ちやすく、弱いものは口当たりがやわらかくなります。食事と合わせるなら強め、ゆっくり味わうなら弱めが選びやすくなります。

**Q. 妊娠中は飲酒を避けたほうがよいですか？**

A. 妊娠中と授乳中は、飲酒を避けてください。
"""

GLASS = FRONT % ("ウイスキーグラスの選び方｜ロック・テイスティング・タンブラーの違い", "kari-whisky-glass-erabikata",
                 "ロックグラス・テイスティンググラス・タンブラーの違いを、口の広さと容量で整理しました。飲み方に合う1客の選び方が分かります。",
                 "whisky-glass", "drink: whisky\n") + """グラスは、飲み方で選ぶと迷いません。氷を入れるなら口の広いロックグラス、香りを確かめるなら口のすぼまったテイスティンググラス、炭酸で割るなら背の高いタンブラーが合います。

## ロックグラス

大きな氷が入る口の広さと、底の厚みが特徴です。手に持ったときに重心が低く、机の上でも安定します。300ml前後の容量があると、氷を入れても余裕があります。

## テイスティンググラス

チューリップのように口がすぼまった形で、香りがグラスの中に集まります。香りの違いを比べたい人に向く形です。

## タンブラー

ハイボールのように氷と炭酸水をたっぷり使う飲み方に合います。薄いガラスは口当たりが軽く、厚いガラスは倒れにくくなります。

[検証用のロックグラス（楽天市場）](https://hb.afl.rakuten.co.jp/hgc/kensho/?pc=https%3A%2F%2Fitem.rakuten.co.jp%2Fkensho%2Fseijinnohi%2F)

## 手入れと保管

毎日使うグラスは、手が中まで入る形だと洗いやすくなります。子どもの手の届かない棚に、口を上にして置きます。

## よくある質問

**Q. 紅茶用のグラスでも代用できますか？**

A. 耐熱ガラスのカップでも代用できます。香りを比べたいときは、口のすぼまった形を選ぶと違いが分かりやすくなります。

**Q. 父の日の贈り物にするなら、どの形がよいですか？**

A. 相手がよく飲む割り方に合わせます。割り方が分からないときは、使い道の広いロックグラスが選びやすい形です。
"""
ARTICLES = [("種類", "kari-whisky-shurui", SHURUI), ("割り方", "kari-whisky-warikata", WARIKATA),
            ("グラス", "kari-whisky-glass-erabikata", GLASS)]

TEA_BODY = "紅茶の話です。\n"


def problems_of(tmp, text, new=True):
    path = os.path.join(tmp, "kari.md")
    td.write(path, text)
    return ca.check_file(path, new)


def run_sentences():
    print("--- 表現の検査（文ごと） ---")
    for kind, sentences in NG.items():
        for sentence in sentences:
            kinds = [k for k, _w, _f in ca.sentence_problems(sentence)]
            check("NG [%s] %s" % (kind, sentence), kind in kinds, repr(kinds))
    for sentence in OK + [s for text in (TOP, BOTTOM) for s in ca.SENTENCE_RE.findall(text)]:
        found = ca.sentence_problems(sentence)
        check("OK %s" % sentence, not found, repr(found))


def run_articles(tmp):
    print("--- 普通に書いた仮記事 ---")
    for label, _slug, text in ARTICLES:
        is_alcohol, found = problems_of(tmp, text)
        check("%sの仮記事が通る" % label, is_alcohol and not found, "\n".join(found))
    print("--- 見る場所（title・description・見出し・表・FAQ・画像の説明文・リンクの文字） ---")
    bad = "よく眠れる一杯"
    for label, old, new in (
            ("title", "title: ウイスキー", "title: %sのウイスキー" % bad), ("description", "description: モルト", "description: %s。モルト" % bad),
            ("見出し", "## 産地で変わる香り", "## %s" % bad), ("表", "| 香りが豊か |", "| %s |" % bad),
            ("FAQ", "A. 日の当たらない場所に", "A. %sです。日の当たらない場所に" % bad), ("画像の説明文", "![琥珀色の", "![%sと琥珀色の" % bad),
            ("リンクの文字", "[モルト](", "[%s](" % bad), ("強調をまたぐ語", "麦の甘さや", "よく**眠れる**一杯で、麦の甘さや")):
        check("置き換えの確認: %s" % label, SHURUI.count(old) == 1)
        _a, found = problems_of(tmp, SHURUI.replace(old, new))
        check("%sの NG を見つける" % label, len(found) == 1 and ca.HEALTH in found[0] and "直し方" in found[0], repr(found))
    _a, found = problems_of(tmp, SHURUI.replace("](/images/koucha-kihon-no-irekata/hero.webp)", "](/images/gokugoku-%E6%88%90%E4%BA%BA/成人の日.webp)"))
    check("URL・画像のパスは見ない", not found, repr(found))

    print("--- 飲みものの付け忘れ ---")
    no_drink = SHURUI.replace("drink: whisky\n", "")
    tea = lambda title="紅茶の話", slug="kari-koucha", desc="紅茶の説明です。", body=TEA_BODY, drink="": (
        FRONT % (title, slug, desc, "tea-leaves", drink) + body)
    for label, text, ng in (
            ("ウイスキーの記事で drink が無い", no_drink, True), ("drink: tea と書いた", SHURUI.replace("drink: whisky", "drink: tea"), True),
            ("title に1回", tea(title="紅茶とウイスキーの話"), True), ("description に1回", tea(desc="ハイボールの説明です。"), True),
            ("slug に1回", tea(slug="kari-whisky-koucha"), True), ("本文に3回", tea(body="ウイスキーとハイボールとバーボンの話です。\n"), True),
            ("本文に2回まで", tea(body="ウイスキーとハイボールの話です。\n"), False), ("名前が無い", tea(), False),
            ("アッサムの麦芽の香り", tea(body="麦芽（モルト）を思わせる香りです。\n" * 4), False),
            ("バタースコッチ", tea(body="バタースコッチの香りです。\n" * 4), False), ("drink: whisky の記事", SHURUI, False)):
        _a, found = problems_of(tmp, text)
        found = [f for f in found if "付け忘れ" in f]
        check("%s: %s" % (label, "NG" if ng else "通す"), bool(found) == ng, repr(found))
    _a, found = problems_of(tmp, no_drink, new=False)
    check("改修（--new なし）では付け忘れを見ない", not found, repr(found))


def run_publish(tmp):
    print("--- 公開前チェックへの組み込み ---")
    pa = load("publish-article.py")
    path = os.path.join(tmp, "kari-publish.md")
    for label, text in (("ウイスキー", SHURUI), ("紅茶", FRONT % ("紅茶", "kari", "紅茶", "tea-leaves", "") + TEA_BODY)):
        td.write(path, text)
        rows = [r for r in pa.publish_checks(path) if r[0] == "check-alcohol-article.py"]
        check("新規公開（%s）で --new つきで1回呼ぶ" % label, rows == [("check-alcohol-article.py", True, ["--new"])], repr(rows))
    # 仮の下書きだけの複製と、本文の変換に使う node_modules（D-0365）。公開開始の設定も複製の中だけで変える
    (site,) = td.prepare(tmp, [lambda: td.no_pin_tree(tmp, "flow")])
    td.set_launched(site)
    drafts = os.path.join(os.path.dirname(site), "output", "articles")
    good = td.draft("kari-good", "whisky-types", "whisky")
    td.write(os.path.join(drafts, "kari-good.md"), good)
    td.write(os.path.join(drafts, "kari-bad.md"), good.replace("kari-good", "kari-bad").replace("## 商品の例", "寝酒にも合います。\n\n## 商品の例"))
    td.write(os.path.join(drafts, "kari-wasure.md"), good.replace("kari-good", "kari-wasure").replace("drink: whisky\n", "").replace(
        "category: whisky-types", "category: how-to").replace("## 商品の例", "ウイスキーとハイボールとバーボンの話です。\n\n## 商品の例"))
    for slug, word in (("kari-good", None), ("kari-bad", "健康効果（寝酒）"), ("kari-wasure", "飲みものの付け忘れ")):
        code, out = td.run_script(site, "publish-article.py", slug, "--dry-run", "--today", "2027-02-01")
        check("新規公開の流れ: %s は%s" % (slug, "NG（%s）" % word if word else "通る"),
              (code == 1 and "NG  check-alcohol-article.py" in out and word in out) if word else code == 0, out[-900:])
    for slug in ("kari-good", "kari-bad"):
        code, out = td.run_code(site, "pa = load('publish-article.py')\nchecks, n = pa._revise_checks(os.path.join(pa.DRAFTS_DIR, '%s.md'))\n"
                                "print('RESULT', pa.run_checks('%s', checks=checks))" % (slug, slug))
        ok = slug == "kari-good"
        check("改修の流れ: %s は%s" % (slug, "通る" if ok else "NG"),
              "RESULT %s" % ok in out and ("NG  check-alcohol-article.py" in out) != ok, out[-900:])
    checks, _n = pa._revise_checks(path)
    rows = [r for r in checks if r[0] == "check-alcohol-article.py"]
    check("改修（--revise）で --new なしで1回呼ぶ", rows == [("check-alcohol-article.py", True, [])], repr(rows))


def run_published():
    print("--- 公開中の記事 ---")
    proc = subprocess.run([sys.executable, os.path.join(SCRIPT_DIR, "check-alcohol-article.py"), "--all"],
                          capture_output=True, text=True, encoding="utf-8")
    check("公開中の全記事で NG が0本", proc.returncode == 0 and "NG 0本" in proc.stdout, proc.stdout[-1500:])
    print("    " + proc.stdout.strip().splitlines()[-1])
    proc = subprocess.run(["node", os.path.join(SCRIPT_DIR, "list-no-alcohol-link-articles.mjs")],
                          capture_output=True, text=True, encoding="utf-8")
    check("お酒へのリンクを出さない記事に、指定の6本がすべて入る", proc.returncode == 0 and "指定の記事 6本" in proc.stdout,
          proc.stdout + proc.stderr)


def run_sns(tmp):
    print("--- SNS の投稿文 ---")
    xs, style = load("post-x-standalone.py"), load("check-pin-image-style.py")
    for text, ng in (("ウイスキーの香りは樽で変わります。", True), ("ハイボールは氷から入れて。 #紅茶", True), ("#ウィスキー の話", True),
                     ("アッサムは麦芽（モルト）を思わせる香りの紅茶です。", False), ("バタースコッチの香りの紅茶です。", False)):
        found = [p for p in xs.text_problems(text) if "飲みものの名前" in p]
        check("X単独投稿 %s: %s" % ("NG" if ng else "通す", text), bool(found) == ng, repr(found))
    for num, field, ng in ((563, None, False), (563, "画像", True), (563, "タイトル", True), (563, "説明文", True), (563, "X用", True),
                           (563, "Threads用", True), (562, "説明文", False)):
        put = lambda name, text: text + ("とウイスキー" if name == field else "")
        path = os.path.join(tmp, "2027-01-01-pin-%d-kari-koucha-01.md" % num)
        td.write(path, "# ピン\n\n## 画像指示書\n- テキストオーバーレイ: 「%s」\n\n## 投稿文\nタイトル: %s\n説明文: %s #紅茶\n- X用説明文: %s\n"
                       "- Threads用問いかけ: %s\n\n## 残タスク\n- ウイスキーは書かない\n"
                 % tuple(put(n, "紅茶の話") for n in ("画像", "タイトル", "説明文", "X用", "Threads用")))
        found = style.check_drink_names([path], "8")
        check("ピン%d（%s）: %s" % (num, field or "名前なし", "NG" if ng else "通す"), bool(found) == ng, repr(found))


def page(site, *parts):
    with io.open(os.path.join(site, "dist", *parts, "index.html"), encoding="utf-8") as f:
        return f.read()


def run_build(tmp):
    """whisky: 仮記事を種類・グラス・gift に入れた複製。共通カテゴリは gift だけに出て seasons には出ないこと等を見る。"""
    site = td.prepare(tmp, [lambda: td.tree_from_work(tmp, "whisky")])[0]
    posts = os.path.join(site, "src", "content", "posts")
    td.keep_tea_posts(site)
    tea = td.tea_posts(site)
    td.set_launched(site)   # 公開開始前の飲みものの記事はページが作られないため（段4）
    td.write(os.path.join(posts, "kari-whisky-shurui.md"), SHURUI)
    td.write(os.path.join(posts, "kari-whisky-glass-erabikata.md"), GLASS.replace("category: whisky-glass", "category: gift"))
    code, out = td.build(tmp, site)
    check("ビルドが通る", code == 0, out[-1500:])
    if code != 0:
        return
    for slug in ("kari-whisky-shurui", "kari-whisky-glass-erabikata"):
        html = page(site, "posts", slug)
        at = [html.find(x) for x in ("<h1", TOP, 'class="article-content"', BOTTOM, 'class="article-end-cta"', 'class="related"')]
        check("%s: 冒頭と末尾に1回ずつ、正しい位置に出る" % slug,
              html.count(TOP) == 1 and html.count(BOTTOM) == 1 and -1 not in at and at == sorted(at), repr(at))
    for category, shown in (("whisky-types", True), ("gift", True), ("seasons", False), ("tea-leaves", False), ("teaware", False)):
        html = page(site, "category", category)
        at = html.find(TOP)
        check("/category/%s/: %s" % (category, "冒頭に出る" if shown else "出ない"),
              (0 < at < html.find('class="category-stories"')) if shown else 'class="alcohol-notice"' not in html, str(at))
    second = os.path.join(site, "dist", "category", "gift", "2")
    if os.path.isdir(second):
        check("/category/gift/2/ にも出る", TOP in page(site, "category", "gift", "2"))
    wrong = [s for s in tea if 'class="alcohol-notice"' in page(site, "posts", s)]
    check("紅茶の記事%d本には出ない" % len(tea), len(tea) >= 170 and not wrong, repr(wrong[:5]))
    keep = os.environ.get("KEEP_DIST_TO")   # 目視の確認用（指定したフォルダへ dist を写す）
    if keep:
        shutil.copytree(os.path.join(site, "dist"), keep, dirs_exist_ok=True)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if args not in ([], ["--build"]):
        sys.exit(__doc__)
    with tempfile.TemporaryDirectory(prefix="test-alcohol-") as tmp:
        if args:
            run_build(tmp)
        else:
            run_sentences()
            run_articles(tmp)
            run_publish(tmp)
            run_published()
            run_sns(tmp)
    failed = td.FAILED
    print("")
    print("失敗 %d 件: %s" % (len(failed), " / ".join(failed)) if failed else "すべて OK")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
