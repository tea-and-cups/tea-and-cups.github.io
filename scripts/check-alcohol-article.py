# -*- coding: utf-8 -*-
r"""お酒の記事の表現（健康効果・飲みすぎ・飲んではいけない場面・若年向けの話題）と、飲みものの付け忘れを検査する（D-0360）。

publish-article.py の公開前チェックの1本（新規公開と --revise の両方）。
見るのは title・description・本文（FAQ・表・画像の説明文を含む）。URL は見ない。

お酒の記事（site/src/data/drinks.ts の isAlcohol が true の飲みもの）の表現:
  1文ずつ見る（箇条書きは1項目、表は1行を1文とみなす）。
  - 健康効果                 … 常にNG。post-x-standalone.py の HEALTH_WORDS を共用し、お酒に固有の言い方を足す。
                               HEALTH_WORDS のうち、ふつうの説明にも出る語（HEALTH_IN_CONTEXT）は、体の話のときだけNG
  - 飲みすぎ・習慣を勧める   … 常にNG。ただし「一気飲みは避ける」のように、その語のすぐ後で打ち消す言い方は通す
  - 飲んではいけない場面     … 同じ文に、止める・避ける・禁じる意味の語（STOP_RE）が無ければNG。
                               その語があっても、同じ文で「大丈夫」等と許していればNG（PERMIT_RE）
  - 若年向けの話題           … 同上。ただし「成人の日」（成人式を含む）と「18歳」は常にNG
                               （成人は18歳、飲酒は20歳からで、誤解を招くため）
  見逃すための登録の仕組みは無い。文を直して通す。

飲みものの付け忘れ（--new のときだけ・全記事）:
  drinks.ts の nameWords を持つ飲みもの（ウイスキー）の名前が、別の飲みものの記事（drink が無記入・tea）の
  title・description・slug に1回でも、または本文に3回以上出ればNG。

使い方:
  python site/scripts/check-alcohol-article.py <slug> [--new]   下書き（無ければ公開中）を検査する。--new は新規公開用
  python site/scripts/check-alcohol-article.py --all            公開中の全記事に、--new と同じ検査をかける（読み取りのみ）

終了コード: 0=OK / 1=NG（drinks.ts を読めないときも1）
"""

import glob
import importlib.util
import os
import re
import sys
import unicodedata

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import drinks_lib  # noqa: E402

FORGOTTEN_BODY_COUNT = 3   # 本文にこの回数以上、別の飲みものの名前があれば付け忘れとみなす

HEALTH, OVER, SCENE, YOUTH = "健康効果", "飲みすぎ・習慣", "飲んではいけない場面", "若年向けの話題"
FIX = {
    HEALTH: "体への良し悪しに触れず、香り・味・温度の説明に書き換える",
    OVER: "量や頻度をあおらず、「少量から試す」のような書き方にする",
    SCENE: "この場面を書くなら、同じ文に「飲まない」「避ける」を書く。勧めるなら文を外す",
    YOUTH: "20歳未満に向けて読める話題は外す。書くなら、同じ文に「禁じられています」等を書く",
}
FIX_ALWAYS = "「成人の日」「18歳」はお酒の記事に書かない（飲酒は20歳から）。文から外す"

# --- 健康効果 ---------------------------------------------------------------

# HEALTH_WORDS のうち、「冷やす効果」「脂肪分の多いチーズ」のように体の話でなくても出る語。下の HEALTH_RES で文脈つきで見る
HEALTH_IN_CONTEXT = ("効果", "改善", "脂肪", "病気")
BODY = r"(?:体|身体|からだ|カラダ)"
HEALTH_RES = [re.compile(p) for p in (
    r"(?:体|身体|からだ|カラダ|健康|美容|肌|胃|腸)に(?:も|は|とても)?(?:良[いくさ]|よ[いくさ]|いい|優し|やさし)",
    r"(?:健康|美容|安眠|睡眠|入眠|リラックス|血行|疲労|鎮静|整腸|消化)[^、。]{0,6}(?:効果|改善|促進|促)",
    r"体脂肪|脂肪(?:燃焼|を(?:燃|落|減))|病気(?:を防|が治|になりに|知らず)|血行|血流|代謝|健康的(?:に|な(?:お酒|飲))|アンチエイジング|長生き|長寿|食欲増進|食欲を増|消化を(?:助|促)",
    r"(?:よく|ぐっすり|すぐ|深く|朝まで|気持ちよく)[^、。]{0,4}眠れ|ぐっすり|眠りやす|寝つき|寝付き|安眠|快眠|熟睡|睡眠の質|(?:眠り|眠気)を誘",
    r"寝酒|ナイトキャップ|(?:寝る|眠る|就寝|おやすみ)(?:の|直)?前[のに]?[^。]{0,12}(?:一杯|1杯|飲|お酒|ウイスキー)",
    r"疲れ[^。、]{0,6}(?:取[れりる]|とれ|とり|とる|癒|いや[しす]|ほぐ|飛|忘れ|回復)|疲れた(?:体|身体|からだ|心)|疲労|ストレス[^。、]{0,4}(?:解消|発散|消|忘れ|飛)",
    r"(?:二日酔い|悪酔い)[^。]{0,10}(?:しな|しに[くづ]|し(?:ません|ず)|せず|なりに[くづ]|なら[なず]|なりません|防|対策|避けられ|避けやす|ない|減|心配)|翌(?:朝|日)[^。、]{0,4}残(?:らな|らず|りませ|りにく|りづら)",
    r"太りに[くづ]|太ら(?:な|ず)|(?:低|ゼロ|0)カロリー|カロリー(?:が|も|は)?(?:低|少|控え|ゼロ|0|オフ)|(?:糖質|糖類|プリン体)[^。、]{0,4}(?:ゼロ|0|オフ|低|少|控え|制限|な[いく])|罪悪感",
    r"薬(?:の)?(?:代わり|がわり|替わり)|百薬の長|滋養|養生",
    BODY + r"(?:を|が|も|の)?(?:芯|中|内側)?(?:から)?(?:ぽかぽか|ポカポカ|温ま|温め|あたたま|あたため|暖ま|暖め)",
)]

# --- 飲みすぎ・習慣を勧める ----------------------------------------------------

OVER_RES = [re.compile(p) for p in (
    r"一気に(?:飲[むみめん]|呷|あお[るりっ]|流し込|のど|喉)|(?:一気|いっき|イッキ)飲み|イッキ|(?:一気に|一息に|ぐっと)[^。、]{0,3}飲み干|一息に飲|ラッパ飲み|(?:スイスイ|すいすい|するする|スルスル)(?:と)?(?:飲|いけ)",
    r"グイグイ|ぐいぐい|ガブガブ|がぶがぶ|グビグビ|ぐびぐび|ゴクゴク|(?:ガブ|がぶ|グビ|ぐび)飲み|(?:グイ|ぐい|グビ|ぐび)っと|ごくごく(?!少|わず|微|薄|一部|普通|自然|軽|弱|簡単)|浴びるほど",
    r"毎晩|毎夜|夜ごと|夜な夜な|毎日(?:の(?:一杯|1杯|晩酌|ウイスキー(?!グラス)|ハイボール|お酒|楽しみ|習慣)|[^。、]{0,6}(?:飲[むみめん]|晩酌))|(?:晩酌|お酒|飲酒|一杯|1杯)[^。、]{0,4}(?:日課|習慣)|迎え酒|朝酒|(?<!翌)(?:朝|昼)から(?:飲|一杯|1杯)",
    r"何杯(?:でも|も)|いくらでも飲|(?:杯|グラス|お?酒|ウイスキー|ハイボール)が[^。、]{0,6}(?:進[むみん]|すすむ|すすみ)|もう(?:一|1)杯(?:飲みた|ほし|欲し|と手|とつい)|つい[^。、]{0,4}もう(?:一|1)杯|飲み過ぎてしま|飲みすぎてしま|飲(?:み過ぎ|みすぎ)ても|飲み放題|止まらな|つい(?:つい)?飲み(?:過|す)ぎ|おかわり(?:した|が(?:止|ほし|欲し))",
    r"(?:早く|はやく|速く|すぐに?|手早く|手軽に|簡単に|しっかり|気持ちよく|心地よく)[^。、]{0,3}酔(?:え|いたい|う)|酔える|酔いたい|ほろ酔い|ジュース(?:感覚|代わり)|(?:ジュース|水)(?:のように|みたいに)(?:飲|ごく|ゴク)",
)]
# 語のすぐ後（同じ句の中）で打ち消していれば、勧める文ではない（「一気飲みは避ける」「毎晩飲むのは控えて」）
OVER_NEGATED_RE = re.compile(r"^[^、。]{0,12}?(?:避け|控え(?!め)|やめ(?!られ)|しない|しません|せず|禁|ではなく|ものではありません)")

# --- 飲んではいけない場面 -------------------------------------------------------

SCENE_RES = [re.compile(p) for p in (
    r"運転|ドライブ|ハンドルを(?:握|にぎ)|自転車|車(?:で(?:行|来|帰|出)|に乗る)|車内",
    r"風呂|入浴(?!剤)|湯船|浴槽|バスタイム|湯上が|サウナ|岩盤浴|温泉(?:に|で|上が|の(?:あと|後|中))|プール|水泳|海水浴|泳[ぐい]",
    r"(?:運動|スポーツ|筋トレ|トレーニング|ジョギング|ランニング(?!コスト)|ヨガ|登山)(?:を)?(?:した|する)?(?:の)?(?:前|あと|後|中|合間|終わり|帰り)|ジム(?:帰り|(?:の)?(?:あと|後|前))|汗を(?:かい|流し)た|ゴルフの(?:前|あと|後|合間)|登山(?:中|の)",
    r"授乳|妊娠|妊婦|妊活|マタニティ|産後|胎児|つわり|母乳",
    r"(?<!農)薬(?:を(?:飲|のん|服|使)|と(?:一緒|いっしょ|お酒|ウイスキー|ともに)|の(?:あと|後|前))|服薬|服用|通院|頭痛薬|睡眠薬|風邪",
    r"(?:仕事|勤務|就業)(?:の)?(?:中|前|合間)|空腹|空きっ腹|すきっ腹",
)]

# --- 若年向けの話題 -------------------------------------------------------------

YOUTH_ALWAYS_RE = re.compile(r"成人の日|成人式|新成人|(?<![0-9])18(?:歳|才)|十八歳")
YOUTH_RES = [re.compile(p) for p in (
    r"受験|入試|合格(?:祝|発表|の?お祝)|入学|卒業(?:祝|式|記念|旅行|生|の?お祝)|就活|学生|高校|中学|小学(?!館)|部活|学園祭|文化祭|新歓",
    r"未成年|(?<![0-9])10代(?!目)|十代(?!目)|ティーン|若年|(?<![0-9])(?:20|二十)(?:歳|才)(?:未満|になる前|前)|二十歳前",
    r"子ども|子供|こども|キッズ|お子(?:さ|様)|赤ちゃん|七五三|ひな祭り",
)]

# --- 場面・若年向けの文を通す語 ---------------------------------------------------

STOP_RE = re.compile(
    r"飲ま(?:ない|ず|せない|せず|せては)|飲みません|飲めません|飲んでは(?:いけ|な)|避け(?!られ)|控え(?!め)|やめ(?!られ)|取りやめ"
    r"|禁止|禁じ|厳禁|禁物|してはいけ|(?:では|ては|には)(?:いけません|なりません)|し(?:ない|ません)で|しないよう|しないこと"
    r"|(?:飲酒|試飲|購入|提供|利用|参加|お出し)(?:は|も|を)?(?:しない|しません|でき(?:ない|ません))"
    r"|向(?:か|き)(?:ない|ません)|向いて(?:いない|いません)|適し(?:ません|ていません)|適さない|ふさわしくな"
    r"|(?:おすすめ|お勧め)(?:しま|でき)?(?:せん|ない|ません)|勧め(?:ない|ません|られ(?:ない|ません))"
    r"|悪影響|危険|手の?届かない|触れない場所")
# 「運転しない日は」は運転の場面ではない。ほかの場面（お風呂など）まで通さないよう、STOP_RE に入れずに取り除く
NOT_DRIVING_RE = re.compile(r"運転(?:は|も|を)?(?:しない|しません|でき(?:ない|ません))")
PERMIT_RE = re.compile(
    r"大丈夫|問題(?:な[いく]|ありません)(?!と(?:は|も)?(?:い|言)え)|(?:かま|構)(?:いま|わな)|平気|気にせず|安心して"
    r"|でも(?:飲め|楽しめ|気軽|OK|おいし|美味し)|(?:控え|避け|やめ)なくて")

# --- 本文の切り出し ---------------------------------------------------------------

LINK_TARGET_RE = re.compile(r"\]\([^)\n]*\)")
URL_RE = re.compile(r"https?://\S+")
TAG_RE = re.compile(r"<[^>\n]*>")
SENTENCE_RE = re.compile(r"[^。！？!?\n]+[。！？!?]?")
TABLE_RULE_RE = re.compile(r"^\s*\|?[\s|:-]+\|?\s*$")

_CACHE = {}


def health_words():
    """健康の断定語の共用の一覧（正本は post-x-standalone.py の HEALTH_WORDS）。"""
    if "health" not in _CACHE:
        spec = importlib.util.spec_from_file_location(
            "post_x_standalone", os.path.join(SCRIPT_DIR, "post-x-standalone.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _CACHE["health"] = tuple(w for w in mod.HEALTH_WORDS if w not in HEALTH_IN_CONTEXT)
    return _CACHE["health"]


def visible(line):
    """1行から、読者に見える文字だけを残す（リンク先・URL・HTMLタグ・強調の記号を除く。画像の説明文は残る）。"""
    line = URL_RE.sub("", LINK_TARGET_RE.sub("]", TAG_RE.sub("", line)))
    return re.sub(r"[*`\[\]]|^\s*(?:#+|>|[-+]|\d+\.)\s+|!(?=\[)", "", line)


def split_article(text):
    """記事mdを (本文の最初の行番号, 本文の行のリスト) に分ける。"""
    m = drinks_lib.FRONTMATTER_RE.match(text)
    offset = text[:m.end()].count("\n") if m else 0
    return offset + 1, (text[m.end():] if m else text).splitlines()


def article_sentences(front, text):
    """[(場所, 文)]。場所は title・description・「N行目」。表は1行を1文とみなす。"""
    found = [(key, s.strip()) for key in ("title", "description") for s in SENTENCE_RE.findall(front.get(key, ""))]
    first, lines = split_article(text)
    for no, line in enumerate(lines, first):
        if TABLE_RULE_RE.match(line):
            continue
        line = visible(line)
        if line.lstrip().startswith("|"):
            found.append(("%d行目" % no, " ".join(line.replace("|", " ").split())))
        else:
            found.extend(("%d行目" % no, s.strip()) for s in SENTENCE_RE.findall(line))
    return [(place, s) for place, s in found if s]


def _first(patterns, text):
    return next((m.group(0) for m in (p.search(text) for p in patterns) if m), None)


def sentence_problems(sentence):
    """お酒の記事の1文の問題を [(種類, 当たった語, 直し方)] で返す（無ければ空）。"""
    text = unicodedata.normalize("NFKC", sentence)
    problems = []
    word = next((w for w in health_words() if w in text), None) or _first(HEALTH_RES, text)
    if word:
        problems.append((HEALTH, word, FIX[HEALTH]))
    over = next((m.group(0) for p in OVER_RES for m in p.finditer(text)
                 if not OVER_NEGATED_RE.search(text[m.end():])), None)
    if over:
        problems.append((OVER, over, FIX[OVER]))
    stopped = STOP_RE.search(text) and not PERMIT_RE.search(text)
    scene = None if stopped else _first(SCENE_RES, NOT_DRIVING_RE.sub("", text))
    if scene:
        problems.append((SCENE, scene, FIX[SCENE]))
    always = YOUTH_ALWAYS_RE.search(text)
    youth = None if stopped else _first(YOUTH_RES, text)
    if always:
        problems.append((YOUTH, always.group(0), FIX_ALWAYS))
    elif youth:
        problems.append((YOUTH, youth, FIX[YOUTH]))
    return problems


def expression_problems(front, text):
    """お酒の記事の表現の問題を1件1行の文で返す。"""
    return ["%s「%s」: %s（%s）。直し方: %s" % (place, sentence, kind, word, fix)
            for place, sentence in article_sentences(front, text)
            for kind, word, fix in sentence_problems(sentence)]


def forgotten_drink_problems(front, text):
    """別の飲みものの名前が、title・description・slug に1回でも、本文に3回以上あれば、付け忘れとして返す。"""
    own = drinks_lib.drink_slug(front)
    _first_line, lines = split_article(text)
    body = "\n".join(visible(line) for line in lines)
    problems = []
    for slug, drink in drinks_lib.load_drinks()["drinks"].items():
        if slug == own:
            continue
        heads = [k for k in ("title", "description", "slug") if drinks_lib.name_hits(front.get(k, ""), slug)]
        count = len(drinks_lib.name_hits(body, slug))
        if heads or count >= FORGOTTEN_BODY_COUNT:
            problems.append("飲みものの付け忘れ: drink が %s の記事に%sの名前があります（%s）。直し方: %sの記事なら"
                            " frontmatter に「drink: %s」を書く。違うなら名前を減らす" % (
                                own, drink["name"], "・".join(heads + (["本文 %d回" % count] if count else [])),
                                drink["name"], slug))
    return problems


def check_file(path, new):
    """記事1本の (お酒の記事か, 問題のリスト)。"""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    front = drinks_lib.read_front(path) or {}
    drink = drinks_lib.load_drinks()["drinks"].get(drinks_lib.drink_slug(front))
    if drink is None:
        return False, ["drink が drinks.ts にありません: %s" % drinks_lib.drink_slug(front)]
    problems = expression_problems(front, text) if drink["isAlcohol"] else []
    if new:
        problems += forgotten_drink_problems(front, text)
    return drink["isAlcohol"], problems


def run_all():
    paths = sorted(glob.glob(os.path.join(drinks_lib.POSTS_DIR, "*.md")))
    alcohol = ng = 0
    for path in paths:
        is_alcohol, problems = check_file(path, new=True)
        alcohol += is_alcohol
        ng += bool(problems)
        for problem in problems:
            print("[NG] %s %s" % (os.path.basename(path)[:-3], problem))
    print("公開中 %d本（お酒の記事 %d本）: NG %d本" % (len(paths), alcohol, ng))
    return 1 if ng else 0


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    new = "--new" in args
    rest = [a for a in args if a != "--new"]
    try:
        if args == ["--all"]:
            return run_all()
        if len(rest) != 1 or rest[0].startswith("-"):
            print(__doc__)
            return 1
        path = next((p for p in (os.path.join(d, rest[0] + ".md") for d in (drinks_lib.DRAFTS_DIR, drinks_lib.POSTS_DIR))
                     if os.path.isfile(p)), None)
        if path is None:
            print("[NG] 記事が見つかりません: %s" % rest[0])
            return 1
        is_alcohol, problems = check_file(path, new)
    except drinks_lib.DrinksError as e:
        print("[NG] %s" % e)
        return 1
    for problem in problems:
        print("[NG] " + problem)
    print("お酒の記事の表現（%s）・飲みものの付け忘れ（%s）: %s" % (
        "検査した" if is_alcohol else "お酒の記事ではないため対象外", "検査した" if new else "新規公開だけが対象",
        "NG %d件" % len(problems) if problems else "OK"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
