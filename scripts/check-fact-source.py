"""記事の「裏取りが要る事実」に出典URLが併記されているかを機械的に検査する。

記事の種類ではなく「記述の種類」で出典要否を判定する。
判定単位は本文（frontmatter・コードブロック除外）を空行で区切ったブロック。
見出し行（#始まり）は直後のブロックと結合して1単位として扱う。
画像行（![ 始まり）は判定対象から除外する。

裏取りが要る記述のカテゴリ:
  A 発売時期 / B 価格 / C 限定性 / D 受賞・認定 / E 初・首位・シェア
  F 沿革・規模 / G 数値主張 / H 実物を使った行為・観察・「編集部」の記述

カテゴリH（行為・観察・編集部）の特則（D-0245）:
  琥珀時間はAIが下調べ・執筆する媒体のため、淹れた・飲んだ・使った・見比べたといった
  実物を使った行為・観察の記述と、人の存在をうかがわせる「編集部」等の主語は書かない。
  出典URLを併記しても免除しない（出典の有無と無関係に違反）。検知は EXPERIENCE_PATTERNS。
  読者への呼びかけ（「試してみてください」等）と、AIが実際に行った調査の記述
  （「読み比べて整理した」等）は検知しない。

判定X・Y（D-0270・GD-0002/GD-0015の機械化。新規公開・--revise の両方で効く）:
  X 調査の材料: 調査方法を述べる行（「なお、この記事は」で始まる行、または「読み比べて」
    「突き合わせ」を含む行）に、他サイトの記事・解説・ブログ・まとめ・比較サイト・紹介記事等を
    調査の材料として挙げる語（RESEARCH_MATERIAL_WORDS）があればNG。許容する材料は
    楽天データの集計・メーカー/公的資料の突き合わせ（D-0245）。メーカー・官公庁の「解説」は
    RESEARCH_ALLOWED_PREFIXES で除いてから判定する。
  Y 安全・保存の断定: 次の型のどれかに当たる文があり、かつ同じブロック（箇条書きは1項目ずつ）に
    出典URL（アフィリエイト除く）も適用条件の語（SAFETY_CONDITION_WORDS）も無ければNG。
    型1 安全の保証（鉛・カドミウム等＋気にせず・安心等） 型2 使用可否の断定（電子レンジ・食洗機等
    ＋使える・OK等。「対応」は可の語に含めない） 型3 期間の断定（保存・賞味期限等＋期間）。
    語の単独出現では止めない。割れ・やけど・カビは対象にしない。リンク文字・URL・見出し行・疑問文は
    照合しない。型2の可の語は対象語の後20字以内のみ。型3は日付（N月N日）と年号（4桁＋年）を期間とみなさない。
  Yの新しい型（W42監査の採用指示・GD-0039）: 同じブロック（箇条書きは1項目）に出典URL（アフィリエイト
    除く）も適用条件の語も無ければNG。適用条件の語は型1〜3の SAFETY_CONDITION_WORDS に、型4〜7では
    NEW_TYPE_CONDITION_WORDS（商品ページ・注意書き等、商品ごとの表示に委ねる書き方）を足す。
    型4 火気: 火・キャンドル・ろうそく・コンロ・ガス＋離れない・置かない・注意等
    型5 手入れ: 手洗い・つけ置き・研磨・金彩・金縁・漂白＋推奨・禁止の語
    型6 贈答の慣習: のし・水引・表書き・蝶結び・結び切り・内祝い＋慣習を述べる語（一般的・基本・
        選びます等）、または お歳暮・お中元・お年賀＋N月N日・N月頃等の時期
    型7 産地の因果: 季節風・モンスーン・標高・気候・土壌＋もたらす・ため・により等
    型8 予算の年月: category: gift の記事で、見出し（# 見出し、または太字だけの行）に予算・相場を
        含む節に「YYYY年M月時点」（「YYYY年M月執筆時点」「YYYY年M月執筆」も可）が無い。「まとめ」・「相手・予算」のような
        並べた見出し・「予算を抑えたい」のような節約の見出しは対象にしない
    型9 食品の保存期間・衛生（W43監査の採用指示・GD-0048）: 同じブロック（箇条書きは1項目）に
        「数字＋日／時間」（N月N日の日付・4桁の年号は除く）と「以内・保存・日持ち・もつ・冷蔵・常温」が
        あり、同じブロックに出典URL（アフィリエイト除く）が無い。型4〜7と違い、適用条件の語
        （「製品の表示に従う」等）だけでは通さない（保存日数の断定には出典URLを要する）。
        出典を置けない場合は日数の記述を削る。ただし期間を含む1文が抽出の文脈（抽出・漬け・浸す・置く・
        作り方等）で、その文に保存の判断語（以内・保存・日持ち・もつ・傷み・作り置き・飲み切る・抽出後等）が
        無ければ、水出しの抽出時間等であって保存期間ではないため対象にしない（D-0286）
    型10 器の手入れ手順・食品の傷みやすさ（W43検証監査の指摘）: 同じブロック（箇条書きは1項目）に
        「目止め・とぎ汁・研ぎ汁」「傷みやすい・傷みやすく・常温で長く」があり、同じブロックに出典URL
        （アフィリエイト除く）が無い。型9と同じく適用条件の語では免除しない。「煮る・煮て」は紅茶の
        レシピ（チャイ・ホットアップルティー）の誤検知になるため語に入れない
    型11 保存・衛生・安全・手入れの助言（W44週次・2026-10月次の指摘）: 文単位で次のどれかに当たり、同じブロック
        （箇条書きは1項目）に出典URL（アフィリエイト除く）が無い。型9・10と同じく適用条件の語では免除しない。
        (a) 乳児・妊娠中等の語＋与えない・避ける等 (b) 違和感・異臭・「いつもと違う」・サイン等＋飲まない・処分等、
        「一口含んで」 (c) 「早めに飲み切る」「飲み切る前提」、湿気・匂い移り・カビ・直射日光等＋避ける・防ぎきれず等
        (d) 熱湯＋注がない・いきなり・急激な温度変化等 (e) 熱い器＋コースター・ポットマット・直接置かない等
        (f) 子ども・ペット＋手が届く・使わない等 (g) 倒れやすい・ぐらつく等＋使わない・確かめる等。仕様の説明（耐えやすい等）・抽出の説明・「飲み切れる量」・
        「医師に相談」の案内は拾わない。出典を置けない助言は削除する（言い換えて残さない）。
        型5は「重曹」「漂白」の手入れ文に限り適用条件の語（「表示に従う」等）で免除しない。
    型12 体験を示す名詞修飾（2026-11-07の指摘）: 書き手の行為を示す過去形が名詞を修飾する文
        （飲み比べた話・淹れた結果・試した感想・使ってみた印象等）。出典URLでも免除しない。カテゴリHが拾う文は
        二重に出さない。読者への呼びかけ・「〜は含みません」の注記・レビュー投稿者の話は拾わない
    型13 将来の予告（同上）: 記事や紹介を将来に約束する文（〜紹介する予定です・別記事で改めて扱う・
        あらためてご紹介・今後の記事で・近日公開・見つかり次第ご紹介）。出典URLでも免除しない
    型14 総合スコアを購入者のレビュー評価と読める語（2026-11月次の指摘・strategy.md の紹介トーン）:
        「高評価」は、評価の数値が直接かかる形（★4.81と高評価・4.6台と高評価）か、レビューそのものの話
        （高評価のレビュー・高評価が集まる）だけを通す。「イチ押し」（イチオシ・一押し等）は、同じ文に
        「当サイトの選定」があり、同じブロックに「総合スコア」（選定基準）がある場合だけ通す。
        本文（見出し・リンク文字を含む）と frontmatter の title・description を照合する。出典URLでも免除しない
    新規公開（引数 <slug> のみ）ではNG、--revise と --survey-xy（週次）では【警告】にとどめる
    （公開済みの記事に該当が多く、関係のない改修まで止まるため）。
  --survey-xy: 公開済み全記事にX・Yだけをかける読み取り専用モード。型4〜9は【警告】の行で件数と該当を出す。
  --survey-new [N]: 公開済み全記事に型4〜9だけをかけ、型ごとの件数と該当文（等間隔でN件・既定10）を出す
    調整用の読み取り専用モード。

出典とみなすもの（カテゴリA・C〜Gのみ）:
  同一判定単位内の Markdownリンク [表示文字](http〜) または素のhttp(s) URL。
  ただしホストが af.moshimo.com・hb.afl.rakuten.co.jp のものは出典に数えない
  （アフィリエイトリンクを出典に数えるとチェックが実質無効化されるため）。

カテゴリB（価格）の特則:
  記事本文に価格を書かない。出典URLを併記しても許可しない
  （価格は変動するため、出典を付けてもその出典ごと古くなるため）。
  例外は次の2つのみで、いずれも機械的に確定できるものに限る:
    例外1 その記事自身の frontmatter の title に含まれる価格表現と同一の文字列
    例外2 Markdownリンクのリンクテキスト（[ ] の内側）にある価格表現
    例外3 category: gift の記事に限り、贈答の相場・予算帯の区分名（「3,000円台」
          「5,000円以下」「3,000〜5,000円」等）。同じ判定単位に「相場」または「予算」と
          執筆年月（「2026年10月執筆」「2026年10月時点」）があり、アフィリエイトリンクを
          含まない場合のみ。区分名の形をしていない価格（「1,280円」等）は個別商品の価格として
          違反のまま（rules/product-linking.md 5節・D-0249）

違反: 判定単位がA〜Gのいずれかに該当し、かつ
      ・Bに該当する（例外1〜3を除いた上で）場合は出典の有無を問わず違反
      ・A・C〜Gに該当する場合は有効な出典を1つも含まないとき違反
      件数は「判定単位1つ＝1件」で数える（複数カテゴリ該当でも1件）。
      カテゴリ別件数は該当カテゴリごとの延べ数のため、合計は違反総数を超えうる。

使い方:
  python site/scripts/check-fact-source.py <slug>      通常モード（新規公開用。型4〜9もNG）
  python site/scripts/check-fact-source.py <slug> --revise   改修用（型4〜9は【警告】で通す）
  python site/scripts/check-fact-source.py --calibrate 較正モード（公開済み全件）
  python site/scripts/check-fact-source.py --survey-xy / --survey-new [N]（上記）
  python site/scripts/check-fact-source.py <slug> --advice   保存・衛生・安全・手入れの助言の候補（下記）
  python site/scripts/check-fact-source.py <slug> --advice-record <hash> source <URL>
  python site/scripts/check-fact-source.py <slug> --advice-record <hash> not_advice <理由>
  python site/scripts/check-fact-source.py --survey-advice   公開済み全記事の処置の無い候補の件数（読み取りのみ）

助言の候補と処置（L097・D-0328。新規公開・--revise の両方でNG。publish-article.py が --advice を公開前チェックの1本として呼ぶ）:
  型11の語彙に頼らず、ブロック（段落・箇条書きの1項目・表の1行）単位で、話題の語（ADVICE_TOPIC: 保存・冷蔵・
  湿気・洗う・電子レンジ・耐熱・乳児・熱湯・注意等）と助言の述語（ADVICE_PREDICATE: ください・避け・ません・
  目安・使える等）が揃うものを候補にする。話題の語と述語は同じブロックの別の文でもよい。リンク文字・URL・
  見出し行は照合しない。同じブロックに出典URL（has_valid_source＝アフィリエイト除く。型11と同じ判定）が
  あるブロックは、処置の記録を求めない（未処置に数えない。古い記事の改修のたびに出典を取り直さないため・D-0329）。
  処置は data/advice-dispositions.tsv（slug・ブロック本文のハッシュ・先頭40字・処置・出典URLまたは理由・記録日）に
  --advice-record で1行足す。台帳を直接編集しない。source は、URLが記事の本文にあり、data/webfetch-log.md に
  記録があるときだけ記録できる（check-source-fetched.py と同じ照合）。判定のときも、source のURLが本文から
  消えていれば処置の無い候補に戻す。本文が変わってハッシュが合わなくなった行は無視する（消さない）。
  削除した候補はブロックごと無くなるため記録は要らない。型1〜13の判定・終了コードは変えない。
  2026-11-29（S-0037）: 話題の語に アルコール・飲酒・お酒・運転・年齢、述語に 気をつけ を足した。ノンアルコールの
  説明（ノンアル・アルコールを使わない／含まない・お酒を飲まない 等。RE_ADVICE_NONALCOHOL）は、その語句を除いて
  話題の語を判定する（運転・年齢など別の話題の語は除かない）。あわせて、ピン（check-pin-image-style.py）・
  X単独投稿（post-x-standalone.py）が共有する照合を置いた: advice_like_sentences（loose＝話題の語は単位のどこかに
  あればよく、述語は文ごと・疑問文は除く）・article_advice_infos・advice_match（文の2文字組が記事のブロックに
  含まれる割合 ADVICE_MATCH_THRESHOLD=0.5 以上で照合）。
  2026-12-26（D-0357）: 送信側（ピン563以降・X単独投稿）だけ、1つの文にカフェインの語（RE_SEND_CAFFEINE）と摂取の注意の語
  （RE_SEND_INTAKE）がある文も照合する（send_advice_sentences。述語・話題の語は問わない・疑問文は除く）。この文は、
  照合したブロックが助言の候補でなくても出典URLか処置の記録を求める（advice_match の require_source）。--advice と
  公開前チェックには入れず、ADVICE_TOPIC にも足さない。述語の「しょう」は生姜の「しょうが」には当てない
  （「でしょうが」は当てる）。

終了コード: 通常モード OK=0 / 違反あり=1、較正モードは常に0。--advice は OK=0 / 処置の無い候補あり=1、
  --advice-record は 記録=0 / 記録できない=1
  型14は型1〜13と同じ判定Yの1つ（--advice の対象外）。
"""

import glob
import os
import re
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
POSTS_DIR = os.path.join(ROOT, "site", "src", "content", "posts")
DRAFTS_DIR = os.path.join(ROOT, "output", "articles")
CALIBRATION_OUT = os.path.join(ROOT, "output", "fact-source-calibration.md")

EXCERPT_LIMIT = 30
EXCERPT_CHARS = 40
TOP_ARTICLES = 5

# --- 裏取りが要る記述の検知条件 -------------------------------------------------

RE_DATE = re.compile(r"\d{4}年|\d{1,2}月\d{1,2}日|\d{1,2}月")
RE_RELEASE_WORD = re.compile(r"発売|販売開始|登場|リリース")

CATEGORIES = [
    ("B", "価格", re.compile(r"\d[\d,]*円|税込|税抜|希望小売価格")),
    ("C", "限定性", re.compile(r"数量限定|期間限定|限定販売|限定\d|先着|完売")),
    ("D", "受賞・認定", re.compile(r"受賞|金賞|大賞|グランプリ|モンドセレクション|認定")),
    (
        "E",
        "初・首位・シェア",
        re.compile(r"日本初|世界初|業界初|国内初|(?<![最当])初の|No\.1|ナンバーワン|第1位|1位|シェア"),
    ),
    (
        "F",
        "沿革・規模",
        re.compile(r"創業\d{4}|創立\d{4}|設立\d{4}|\d{4}年創業|\d+か国|\d+ヶ国|\d+店舗"),
    ),
    ("G", "数値主張", re.compile(r"\d+(?:\.\d+)?%|約\d+倍")),
]

RE_PRICE_B = CATEGORIES[0][2]  # カテゴリB（価格）の検知パターン

# 例外1: titleから抜き出す価格表現（数字＋円を含む連続した表現）
RE_TITLE_LINE = re.compile(r"^title:\s*(.+?)\s*$", re.M)
RE_PRICE_EXPR = re.compile(r"\d[\d,]*円(?:以下|以上|未満|前後|程度|台|超|以内)?")

# 例外2: Markdownリンクの表示文字部分 [表示文字](
RE_MD_LINK_TEXT = re.compile(r"\[([^\]\n]*)\]\(")

# 例外3（D-0249）: 贈答の相場・予算帯の区分名。category: gift の記事に限る。
# 区分名の形（「〜円台」「〜円以下/以上/未満/以内/超」「A〜B円」「〜B円」）だけを免除し、
# 「1,280円」のような単独の価格は個別商品の価格として違反のまま残す。
RE_CATEGORY_LINE = re.compile(r"^category:\s*(\S+)\s*$", re.M)
RE_BUDGET_BAND = re.compile(
    r"\d[\d,]*円(?:台|以下|以上|未満|以内|超)"
    r"|\d[\d,]*(?:円)?\s*[〜～~]\s*\d[\d,]*円"
    r"|[〜～~]\s*\d[\d,]*円"
)
RE_BUDGET_WORD = re.compile(r"相場|予算")
RE_WRITTEN_YM = re.compile(r"\d{4}年\d{1,2}月(?:執筆|時点)")

# カテゴリH（D-0245）: 実物を使った行為・観察の記述と「編集部」等の主語。
# 過去形の行為（〜たところ）・行為を前提にした条件文（実際に淹れ比べると）・感想の断定・
# 人の存在をうかがわせる主語だけを拾う。「試してみてください」等の読者への呼びかけや、
# 「読み比べて整理した」等のAIが実際に行った調査の記述は拾わない。
RE_EXPERIENCE_ACT = "|".join(
    [
        r"編集部|当編集|私たち|筆者",
        r"比べ(?:て(?:み)?)?たところ",
        r"(?:試し|使っ|飲ん|淹れ|いれ|入れ|作っ|食べ|測っ|量っ|計っ|触っ|並べ)(?:て)?(?:み)?たところ",
        r"実際に[^。、]{0,25}(?:淹れ比べ|見比べ|飲み比べ|食べ比べ|使い比べ|持ち比べ)(?:る)?と",
        r"実際に[^。、]{0,30}(?:て|で)みる?と",
        r"魅力に感じ(?:ます|ています)|(?:実感|痛感)(?:します|しました|しています)",
        r"感じました|驚きました|気づきました",
    ]
)
RE_EXPERIENCE = re.compile(RE_EXPERIENCE_ACT)

# 判定X（調査の材料・D-0270）。調査方法を述べる行に、他サイトの記事等を材料として挙げる語。
RESEARCH_LINE_START = "なお、この記事は"
RESEARCH_LINE_WORDS = ["読み比べて", "突き合わせ"]
RESEARCH_MATERIAL_WORDS = [
    "解説", "検証記事", "紹介記事", "記事", "ブログ", "まとめ", "比較サイト", "レシピサイト",
    "個人サイト", "口コミ", "レビュー記事", "レビューサイト", "ウェブ上", "ネット上", "サイト", "メディア",
]
# 材料語の前に付いていれば許容する出どころ（メーカー・公的資料・楽天データ）
RESEARCH_ALLOWED_PREFIXES = [
    "農林水産省", "厚生労働省", "消費者庁", "経済産業省", "国民生活センター", "公式",
    "メーカー", "各社", "製造元", "楽天",
]
# 判定Y（安全・保存の助言・D-0270。D-0270の調整で「語の出現」から「断定の型」へ変更）
# 同じ文に「対象語」と「断定語」が揃う文だけを拾う（語の単独出現では止めない）。
# 割れ・やけど・カビは語単独では対象にしない。「対応」は可の語に含めない（食洗機対応等の仕様表記を止めない）。
SAFETY_TYPE1_SUBJECT = ["鉛", "カドミウム", "有害", "溶出"]
SAFETY_TYPE1_GUARANTEE = [
    "気にせず", "心配ない", "心配なく", "安心", "問題ない", "問題なく", "大丈夫", "安全",
]
SAFETY_TYPE2_SUBJECT = ["電子レンジ", "食洗機", "オーブン", "直火", "煮沸", "漂白", "熱湯"]
# 型2: 可の語は対象語のあと SAFETY_TYPE2_WINDOW 字以内にあるときだけ数える
SAFETY_TYPE2_OK = ["使える", "使用できる", "OK", "問題ない", "問題なく", "大丈夫"]
SAFETY_TYPE2_WINDOW = 20
# 「もつ」「持つ」は対象語から外した（慣用の「余裕を持つ」等を拾うため）。「日持ち」は残す
SAFETY_TYPE3_SUBJECT = ["保存", "日持ち", "賞味期限", "風味が落ちる"]
# 期間とみなさない表記: 「N月N日」「4桁の数字＋年」（日付・年号）
RE_SAFETY_NOT_PERIOD = re.compile(r"[0-9０-９]{1,2}月[0-9０-９]{1,2}日|[0-9０-９]{4}年")
# 照合から除く記法: Markdownリンク（[文字](URL)）全体、見出し行、疑問文
RE_MD_LINK_FULL = re.compile(r"!?\[[^\]\n]*\]\([^)\n]*\)")
RE_SENTENCE_PARTS = re.compile(r"[^。！？!?\n]+[。！？!?]?")
SAFETY_TYPE3_PERIOD = r"(?:[0-9０-９一二三四五六七八九十百]+\s*(?:日|週間|か月|ヶ月|カ月|年)|半年)"
RE_SAFETY_PERIOD = re.compile(SAFETY_TYPE3_PERIOD)
RE_SENTENCE_SPLIT = re.compile(r"[。！？!?\n]")
SAFETY_ADVICE_WORDS = (
    SAFETY_TYPE1_SUBJECT + SAFETY_TYPE1_GUARANTEE + SAFETY_TYPE2_SUBJECT + SAFETY_TYPE2_OK
    + SAFETY_TYPE3_SUBJECT + ["半年", "数字＋日・週間・か月・ヶ月・カ月・年"]
)
SAFETY_CONDITION_WORDS = [
    "未開封", "開封後", "表示に従", "表示を確認", "記載に従", "記載を確認", "取扱説明書",
    "取扱表示", "メーカーの指示", "メーカーの案内", "商品ページの表示", "商品ページの記載",
    "パッケージの表示", "パッケージの記載", "製品の表示",
    "明記", "記載された", "記載されて", "表示されて",
]
RE_LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")

# 判定Yの拡張（W42監査の採用指示・GD-0039）。型4〜7は文単位（型1〜3と同じ照合）、型8は節単位。
# どれも同じブロックに出典URLか適用条件の語（SAFETY_CONDITION_WORDS）があればOK。
# 新規公開ではNG、--revise と週次（--survey-xy）は【警告】にとどめる（NEW_SAFETY_TYPES）。
NEW_SAFETY_TYPES = ("型4", "型5", "型6", "型7", "型8", "型9", "型10", "型11", "型12", "型13", "型14")
# 型4〜7に限り、商品ごとの表示・注意書きに委ねる書き方も適用条件とみなす（型1〜3の条件語は変えない）
NEW_TYPE_CONDITION_WORDS = ["商品ページ", "注意書き", "商品ごとに", "商品によって", "製品によって", "対応しているか", "対応した商品"]
# 型4 火気: 火元の語と、注意・禁止の語
SAFETY_TYPE4_SUBJECT = ["キャンドル", "ろうそく", "ロウソク", "コンロ", "ガス", "火"]
SAFETY_TYPE4_ADVICE = [
    "離れない", "離れず", "離さない", "離して", "置かない", "近づけ", "注意", "禁止",
    "消し", "危険", "気をつけ", "気を付け", "目を離",
]
# 「火」は花火・火曜・火傷・火加減など別の語に含まれるため、前後の文字で除く
RE_TYPE4_FIRE = re.compile(r"(?<![花弱中強大点出発着])火(?![曜傷加力山])")
# 型5 手入れ: 手入れの語と、推奨・禁止の語
SAFETY_TYPE5_SUBJECT = ["手洗い", "つけ置き", "漬け置き", "研磨", "金彩", "金縁", "漂白", "重曹", "煮沸"]
# 洗浄薬剤の手入れは「製品の表示に従う」等の適用条件では免除しない（手順そのものに出典URLを要する。
# tea-strainer-chakoshi-erabikata が「表示に従ってください」の一文で型5を通っていたため）
SAFETY_TYPE5_STRICT = ["重曹", "漂白", "煮沸"]
SAFETY_TYPE5_ADVICE = [
    "おすすめ", "お勧め", "推奨", "避け", "控え", "禁止", "NG", "ください", "しましょう",
    "ほうがよ", "ほうが安", "ほうが無難", "ほうがい", "方がよ", "方が安", "方が無難", "方がい",
    "ゆっくり", "洗う", "使わない", "しない", "不可", "向いて", "適して",
]
# 型6 贈答の慣習: 作法の語（単独で対象）、または贈る時期の語と日付
RE_TYPE6_SUBJECT = re.compile(
    r"(?:(?<![ぁ-ゖ])|(?<=[のやとはがもをにで]))のし(?:紙|に|の|を|は|が|と|も|で|や(?!す)|、|。|」|）|\s|$)|熨斗|水引|表書き|蝶結び|結び切り|内祝い"
)
# 作法の語を挙げるだけの文（導入・リンクの案内・「結婚祝いや内祝いなど」）は止めず、
# 慣習を述べる・勧める語が同じ文にあるときだけ対象にする
RE_TYPE6_CONVENTION = re.compile(
    r"一般的|基本|通例|とされ|といわれ|添え|つける|つけ|付け|かける|かけ|書く|書きま|届け"
    r"|てかまい|差し支え|失礼|を選びます|を選ぶ|選びます"
)
# 贈る時期の語（お歳暮等）は、日付・時期の具体（N月N日／N月頃・初旬・上旬・中旬・下旬・末／N日頃・まで）と組んだときだけ対象にする
RE_TYPE6_SEASON_DATE = re.compile(
    r"[0-9０-９]{1,2}月[0-9０-９]{1,2}日|[0-9０-９]{1,2}月(?:初旬|上旬|中旬|下旬|頃|ごろ|末)"
    r"|[0-9０-９]{1,2}日(?:頃|ごろ|まで)"
)
SAFETY_TYPE6_SUBJECT = ["のし", "熨斗", "水引", "表書き", "蝶結び", "結び切り", "内祝い"]
SAFETY_TYPE6_SEASON = ["お歳暮", "お中元", "お年賀", "御歳暮", "御中元", "御年賀"]
# 型7 産地の因果: 産地の自然条件の語と、因果の語
SAFETY_TYPE7_SUBJECT = ["季節風", "モンスーン", "標高", "気候", "土壌"]
SAFETY_TYPE7_CAUSE = ["もたらす", "もたらし", "ため", "により", "によって", "から生まれる"]
# 型8 予算の年月: category: gift の記事で、見出しに予算・相場を含む節に「YYYY年M月時点」が無い
RE_TYPE8_HEADING_WORD = re.compile(r"予算|相場")
RE_TYPE8_YM = re.compile(r"[0-9０-９]{4}年[0-9０-９]{1,2}月(?:執筆時点|執筆|時点)")
# 判断要素を並べるだけの見出し（「相手・場面・予算」「予算・相手を問わず」）とまとめ見出しは対象にしない
# 金額を述べない節約の見出し（「予算を抑えたい場合は」）も対象にしない
RE_TYPE8_HEADING_SKIP = re.compile(
    r"^[#\s*]*(?:Q\.\s*)?まとめ|・(?:予算|相場)|(?:予算|相場)・|(?:予算|相場)を(?:抑|節|削|安)"
)
# 型9 食品の保存期間・衛生（GD-0048）: ブロック単位。期間の語と保存の語が同じブロックにあり、
# 同じブロックに出典URLが無ければ違反。適用条件の語（SAFETY_CONDITION_WORDS 等）では免除しない。
# 期間: 数字（または二〜十の漢数字）＋日／時間。「3日月」は除き、日付（N月N日）・年号は期間とみなさない
RE_TYPE9_PERIOD = re.compile(r"[0-9０-９二三四五六七八九十]+\s*(?:日(?!月)|時間)")
SAFETY_TYPE9_KEEP = ["以内", "保存", "日持ち", "もつ", "冷蔵", "常温"]
# 抽出の文脈（水出しの抽出時間・漬け置き時間・作り方の時間）にある期間は保存期間ではないため対象にしない。
# 判定は期間を含む1文ごと。その文に保存の判断語（RE_TYPE9_STORAGE）が1つでもあれば、抽出の語があっても
# 保存期間として扱う（「抽出後の水出し紅茶は2〜3日以内に」「作り置きは1日を目安に」を免除しないため）
RE_TYPE9_EXTRACT = re.compile(r"抽出|漬け|浸|置く|置いて|おく|作り方|引き上げ|開く|渋み|雑味|濃さ|味を確認")
RE_TYPE9_STORAGE = re.compile(
    r"以内|保存|日持ち|もつ|傷|腐|雑菌|作り置き|飲み切|飲みき|抽出後|作った後|開封後|置か(?:ない|ず)|放置")
# 型10 器の手入れ手順・食品の傷みやすさ（W43検証監査の指摘・GD-0048の続き）: ブロック単位。
# 「目止め」「とぎ汁」のような手入れの手順、「傷みやすい」「常温で長く」のような衛生の助言が、同じブロックに
# 出典URLの無いまま書かれていれば違反。型9と同じく適用条件の語（「取扱説明書に従う」「パッケージの表示」等）では
# 免除しない（条件の語は手順や傷みやすさそのものの根拠にならず、実際の2文はこの語で型5に通っていたため）。
# 「煮る・煮て」は紅茶のレシピ（チャイ・ホットアップルティー）に多く誤検知になるため語に入れない。
SAFETY_TYPE10_WORDS = ["目止め", "とぎ汁", "研ぎ汁", "傷みやすい", "傷みやすく", "常温で長く"]
# 型11 保存・衛生・安全・手入れの助言（W44週次・2026-10月次の指摘）: 文単位で照合し、同じブロック
# （箇条書きは1項目）に出典URL（アフィリエイト除く）が無ければ違反。型9・10と同じく適用条件の語
# （「製品の表示に従う」等）では免除しない。次の4つのどれかに当たる文を拾う。
#   (a) 特定の人への注意: 乳児・妊娠中等の語＋与えない・避ける等
#   (b) 傷みの見分け・判断: 違和感・異臭・「いつもと違う」・サイン等＋飲まない・処分等
#   (c) 保存・飲み切りの判断: 「早めに飲み切る」「飲み切る前提」、保存環境（湿気・匂い移り・カビ等）を防ぐ・避ける助言
#   (d) 器の熱衝撃: 熱湯＋注がない・避ける等（急激な温度変化に弱い）
#   (e) 熱い器の置き方 (f) 子ども・ペットへの注意 (g) 器を重ねた安定性の助言（RE_T11_HOT_ITEM 以降の正規表現）
# 淹れ方の手順の「熱湯を注ぐ」、日付や期間だけの記述、読者への「医師に相談」の案内は拾わない。
# 年齢で対象を表す書き方（「1歳未満」「2歳未満」「一歳未満」）も人の語に数える（D-0315）。
RE_T11_PERSON = re.compile(r"乳児|乳幼児|赤ちゃん|幼児|妊娠中|授乳中|妊婦|[0-9０-９一二三四五六七八九十]+歳未満")
RE_T11_PERSON_ADVICE = re.compile(
    r"与えない|与えず|与えて(?:は|も)?いけ|避け|控え|飲まない|飲ませない|摂取しない|させない|禁止|いけません|NG|おすすめしません"
    r"|使わ(?:ない|ず)|使用しない|使用を(?:避|控)|あげない|あげず|入れない|入れず|加えない|加えず")
RE_T11_SIGN = re.compile(
    r"違和感|異変|異臭|異常|いつもと(?:は)?違|おかしい|酸っぱい|発酵臭|変な(?:味|匂い|におい)|サイン|見分け")
RE_T11_DISCARD = re.compile(
    r"飲まない|飲まず|飲み込まず|口にしない|口にせず|口にしないで|処分|捨て(?:る|て|ま)|廃棄|やめ(?:る|て|ま)")
RE_T11_TASTE_TEST = re.compile(r"一口含|少し口に含|味見.{0,10}(?:確認|判断)")
# 「飲み切れる量」（容量の選び方）は飲み切りの判断ではないため、「飲み切れ」は拾わない
RE_T11_KEEP_JUDGE = re.compile(
    r"早め(?:に)?(?:は)?飲み(?:切|き)(?!れ)|飲み(?:切|き)る前提|その日のうちに飲み(?:切|き)(?!れ)|傷む前に")
# 仕様の説明（「熱湯を注いでも急激な温度変化に耐えやすい」）と、抽出の置き場所の説明は助言ではないため除く
RE_T11_NOT_ADVICE = re.compile(r"耐え|強い|対応仕様|抽出|水温")
RE_T11_STORAGE_ENV = re.compile(
    r"湿気|匂い移り|においうつり|香り移り|におい移り|酸化|劣化|カビ|湿った|直射日光|高温多湿|冷暗所")
# 商品の仕様の説明（「湿気を防ぎ」「密閉できる」）は助言ではないため、「防ぐ」「密閉」単独では拾わない。
# 「防ぎきれず」のように、保存の足りなさを断定する形と、避ける・乾かす・長く置かない等の手入れの助言を拾う。
RE_T11_STORAGE_ADVICE = re.compile(
    r"防ぎき|防ぎ切|防げ(?:ない|ず)|避け|乾かし|乾燥さ|置か(?:ない|ず)|生え|長く置|放置|入れ(?:ない|ず)")
RE_T11_HOT_WATER = re.compile(r"熱湯|沸騰したて|沸かしたて")
RE_T11_THERMAL_SHOCK = re.compile(
    r"注が(?:ない|ず)|注ぐのは避け|避け|急激な温度|温度変化|いきなり")
# (e) 熱い器の置き方・耐熱の助言、(f) 子ども・ペットの手が届く場所への注意、(g) 器を重ねた安定性の助言
#   （2026-10月次の指摘: aki-hotel-afternoontea-jitaku-styling の「熱い器を載せるときはコースターやポットマットを
#   間に敷く」「子どもやペットの手が届く場所では使わない」「ぐらつく場合は使いません」が型11を通っていた）
RE_T11_HOT_ITEM = re.compile(r"熱い|熱々|熱を持")
RE_T11_HOT_PLACE_ADVICE = re.compile(
    r"コースター|ポットマット|鍋敷き|鍋しき|間に敷|直接置か|直接載せ|直接のせ|載せない|のせない|置かない|置かず")
RE_T11_CHILD_PET = re.compile(r"子ども|子供|お子さん|小さな子|ペット")
RE_T11_REACH_ADVICE = re.compile(r"手が届|届かない|届く場所|離し|近づけ|使わない|置かない|目を離|いたずら")
RE_T11_STABILITY = re.compile(r"倒れやすく|倒れやすい|ぐらつ|滑りやすい|すべりやすい|安定しにく|崩れやすい")
RE_T11_STABILITY_ADVICE = re.compile(
    r"使わない|使いません|確かめ|確認し|勧めません|おすすめしません|守って|守ります|避け|気をつけ|気を付け|注意")
# 型12 体験を示す名詞修飾（2026-11-07の指摘）: 書き手の行為を示す過去形が名詞を修飾する形
#   （「フォションを他ブランドと横並びで飲み比べた話」「淹れた結果」「試した感想」「使ってみた印象」）。
#   琥珀時間は「琥珀時間の案内人（AI）」（D-0245・D-0361）のため、書き手が実物を使ったと読める表現になる。
#   カテゴリH（RE_EXPERIENCE・「〜たところ」型）が拾う文は二重に出さない。出典URLでは免除しない。
#   読者への呼びかけ（「飲み比べてみたい方に」「試してみてください」）、体験が無いと断る注記
#   （「実際に飲んだ感想は含みません」）、レビュー投稿者の話（「実際に使っている方の声」）、
#   読者の行動の提案（「気に入れば別の機会に贈り物に」）は、行為の動詞の直後に名詞が続かないため拾わない。
RE_T12_ACT = (
    r"(?:飲み比べ|淹れ比べ|食べ比べ|使い比べ|見比べ|持ち比べ"
    r"|試し|使っ|淹れ|いれ|作っ|食べ|測っ|量っ|計っ|触っ|並べ|味わっ|買っ|抽出し|蒸らし)"
    r"(?:て)?(?:み)?た"
    r"|飲ん(?:で(?:み)?た|だ)"
)
# 「読み比べた結果」はAIが実際に行った調査（資料の読み比べ・D-0245）の記述なので、行為の語に入れない。
RE_T12_NOUN = r"(?:話|結果|感想|印象|経験|体験|記録|レポート|様子|所感|感触|エピソード|レビュー|メモ)"
# 名詞の直後が「ではありません」「は含みません」等なら、体験が無いと断る注記なので拾わない。
RE_T12 = re.compile(
    "(?:" + RE_T12_ACT + ")" + r"(?:時|とき|際|あと|後)?(?:の)?" + RE_T12_NOUN
    + r"(?!では(?:あり|ござい|な)|は(?:含|あり|ござい|書き|載せ|ない)|を含(?:み|ま)(?:ません|ない))"
)

# 型13 将来の予告: 記事や紹介を将来に約束する文。守られる仕組みが無いため書かない
#   （「別記事で改めて扱う予定です」「見つかり次第あらためてご紹介する予定です」）。
#   出典URLでは免除しない。「別記事で詳しく紹介しています」のような現在形の案内、
#   読者の予定（「来客の予定がある日」）、メーカーの発売予定は拾わない。
RE_T13 = re.compile(
    r"(?:ご紹介|紹介|解説|公開|追加|更新|掲載|執筆|取り上げる|扱う|ご案内)(?:する|いたす|します|いたします|したい|したいと思います)?予定"
    r"|(?:別記事|今後の記事|後日|のちほど|追って|あらためて|改めて)[^。]{0,10}"
    r"(?:ご紹介(?:する|します|いたします|したい)|紹介(?:する|します|いたします|したい)"
    r"|解説(?:する|します|いたします|したい)|取り上げ(?:る|ます|たい)|扱(?:う|います|いたい))"
    r"|今後の記事|近日公開|近日中に(?:公開|追加|更新|ご紹介)"
    r"|見つかり次第[^。]{0,15}(?:ご紹介|紹介|追加|更新)"
)

# 型14 総合スコアを購入者のレビュー評価と読める語（2026-11月次の指摘・strategy.md の紹介トーン）。
#   サイト独自の総合スコアで選んだ商品を「高評価」と書くと、購入者のレビュー評価と読める。
#   「高評価」を通すのは、評価の数値が直接かかる形（「4.77と高評価」「★4.6台と高評価」）と、
#   レビューそのものの話（「高評価のレビュー」「高評価が集まる」）だけ。数値が同じ行にあるだけ
#   （「★4.72（1,152件） … 高評価の一品」）では通さない。
#   「イチ押し」は、サイトの選定と分かる語（同じ文）と選定基準の総合スコア（同じブロック）が揃う場合だけ通す。
#   「ボタン一押しで開く」のような操作の説明は拾わない。出典URLでは免除しない。
RE_T14_LINK = re.compile(r"!?\[([^\]\n]*)\]\([^)\n]*\)")  # リンクは表示文字だけ残して照合する
RE_T14_HIGH = re.compile(r"高評価")
RE_T14_RATING_BEFORE = re.compile(r"[1-5１-５][.．][0-9０-９]+台?\s*(?:と|の)(?:いう)?\s*$")
RE_T14_REVIEW_AFTER = re.compile(r"^(?:の)?(?:レビュー|口コミ)|^が集ま")
RE_T14_PUSH = re.compile(r"イチ押し|イチオシ|いち押し|いちおし|(?<!ボタン)一押し(?!で)")
T14_SELECTION_WORD = "当サイトの選定"
T14_CRITERIA_WORD = "総合スコア"

RE_MD_HEADING = re.compile(r"^(#{1,6})\s")
RE_BOLD_ONLY_LINE = re.compile(r"^\s*\*\*[^*].*\*\*\s*$")

CATEGORY_LABELS = {"A": "発売時期", "H": "行為・観察・編集部の記述"}
CATEGORY_LABELS.update({key: label for key, label, _ in CATEGORIES})
CATEGORY_ORDER = ["A", "B", "C", "D", "E", "F", "G", "H"]

# --- 出典判定 ------------------------------------------------------------------

RE_URL = re.compile(r"https?://[^\s\)\]\>\"'　]+")
# アフィリエイトリンク（出典に数えない・例外3を使えない）。楽天アフィリエイト（hb.afl.rakuten.co.jp・
# D-0260）ともしもアフィリエイト（af.moshimo.com）を同等に扱う。
RE_AFFILIATE = re.compile(
    r"^https?://(?:[\w.-]+\.)?(?:af\.moshimo\.com|hb\.afl\.rakuten\.co\.jp)", re.IGNORECASE
)
RE_AFFILIATE_ANY = re.compile(r"af\.moshimo\.com|hb\.afl\.rakuten\.co\.jp", re.IGNORECASE)


def io_read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def split_frontmatter(text):
    m = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n(.*)\Z", text, re.S)
    if not m:
        return "", text
    return m.group(1), m.group(2)


def strip_code_blocks(lines):
    """コードブロック内の行を空行に置換する（行番号を保つため削除はしない）。"""
    out = []
    in_code = False
    for line in lines:
        if line.lstrip().startswith("```"):
            in_code = not in_code
            out.append("")
            continue
        out.append("" if in_code else line)
    return out


def build_units(body, body_start_line):
    """本文を判定単位（(開始行番号, [行...]) のリスト）に分割する。"""
    raw_lines = body.splitlines()
    lines = strip_code_blocks(raw_lines)

    blocks = []
    current = []
    for idx, line in enumerate(lines):
        lineno = body_start_line + idx
        if line.strip() == "":
            if current:
                blocks.append(current)
                current = []
            continue
        if line.lstrip().startswith("!["):
            continue  # 画像行は判定対象外
        current.append((lineno, line))
    if current:
        blocks.append(current)

    def is_heading_only(block):
        return all(line.lstrip().startswith("#") for _, line in block)

    units = []
    pending = []
    for block in blocks:
        if is_heading_only(block):
            pending.extend(block)
            continue
        units.append(pending + block)
        pending = []
    if pending:
        units.append(pending)
    return units


def unit_text(unit):
    return "\n".join(line for _, line in unit)


def has_valid_source(text):
    for url in RE_URL.findall(text):
        if not RE_AFFILIATE.match(url):
            return True
    return False


def has_affiliate(text):
    return any(RE_AFFILIATE.match(url) for url in RE_URL.findall(text))


def match_categories(text):
    # URL文字列自体は主張ではない。URLエンコード（%2F 等）や商品IDの数字が
    # 数値主張として誤検知されるため、判定前にURLを除去する。
    text = RE_URL.sub(" ", text)
    hits = []
    if RE_RELEASE_WORD.search(text) and RE_DATE.search(text):
        hits.append("A")
    for key, _label, pattern in CATEGORIES:
        if pattern.search(text):
            hits.append(key)
    return hits


def title_price_expressions(front):
    """frontmatterのtitleに含まれる価格表現を返す（例外1の材料）。"""
    m = RE_TITLE_LINE.search(front or "")
    if not m:
        return []
    return sorted(set(RE_PRICE_EXPR.findall(m.group(1))), key=len, reverse=True)


def is_gift_article(front):
    """frontmatterの category が gift か（例外3の適用条件）。"""
    m = RE_CATEGORY_LINE.search(front or "")
    return bool(m) and m.group(1) == "gift"


def budget_bands_exempt(text, is_gift):
    """例外3: 相場・予算帯の書式なら、区分名を除いた本文を返す。書式でなければNone。

    条件は全部満たすこと: gift記事／「相場」か「予算」を含む／執筆年月を含む／
    アフィリエイトURLを含まない（商品紹介ブロックで個別商品の価格を書けないようにする）。
    """
    if not is_gift:
        return None
    if not (RE_BUDGET_WORD.search(text) and RE_WRITTEN_YM.search(text)):
        return None
    if RE_AFFILIATE_ANY.search(text):
        return None
    return RE_BUDGET_BAND.sub(" ", text)


def price_survives_exceptions(text, title_prices, is_gift=False):
    """例外1〜3を除いてもなお価格表現が残るかを返す。"""
    # 例外2: Markdownリンクの表示文字部分を除去
    masked = RE_MD_LINK_TEXT.sub(lambda m: "[](", text)
    # 例外1: titleに含まれる価格表現と同一の文字列を除去
    for expr in title_prices:
        masked = masked.replace(expr, " ")
    # 例外3: gift記事の相場・予算帯の区分名（執筆年月つき）
    banded = budget_bands_exempt(text, is_gift)
    if banded is not None:
        masked = RE_BUDGET_BAND.sub(" ", masked)
    return bool(RE_PRICE_B.search(RE_URL.sub(" ", masked)))


def research_material_hits(line):
    """調査方法を述べる行なら、他サイトを材料として挙げる語を返す（該当しなければ空）。"""
    is_research = line.startswith(RESEARCH_LINE_START) or any(
        w in line for w in RESEARCH_LINE_WORDS
    )
    if not is_research:
        return []
    masked = RE_URL.sub(" ", line).replace("この記事", " ").replace("記事のヒーロー画像", " ")
    for prefix in RESEARCH_ALLOWED_PREFIXES:
        for w in RESEARCH_MATERIAL_WORDS:
            masked = masked.replace(prefix + "の" + w, " ").replace(prefix + w, " ")
    return [w for w in RESEARCH_MATERIAL_WORDS if w in masked]


def safety_sentence_types(sentence):
    """1文が当たる断定の型 [(型, 語...)] を返す。"""
    out = []
    t1 = [w for w in SAFETY_TYPE1_SUBJECT if w in sentence]
    g1 = [w for w in SAFETY_TYPE1_GUARANTEE if w in sentence]
    if t1 and g1:
        out.append(("型1", t1 + g1))
    t2 = [w for w in SAFETY_TYPE2_SUBJECT if w in sentence]
    g2 = []
    for subj in t2:
        for m in re.finditer(re.escape(subj), sentence):
            window = sentence[m.end():m.end() + SAFETY_TYPE2_WINDOW]
            g2.extend(w for w in SAFETY_TYPE2_OK if w in window and w not in g2)
    if t2 and g2:
        out.append(("型2", t2 + g2))
    t3 = [w for w in SAFETY_TYPE3_SUBJECT if w in sentence]
    m3 = RE_SAFETY_PERIOD.search(RE_SAFETY_NOT_PERIOD.sub(" ", sentence))
    if t3 and m3:
        out.append(("型3", t3 + [m3.group(0)]))
    t4 = [w for w in SAFETY_TYPE4_SUBJECT if w != "火" and w in sentence]
    if RE_TYPE4_FIRE.search(sentence):
        t4.append("火")
    a4 = [w for w in SAFETY_TYPE4_ADVICE if w in sentence]
    if t4 and a4:
        out.append(("型4", t4 + a4))
    t5 = [w for w in SAFETY_TYPE5_SUBJECT if w in sentence]
    a5 = [w for w in SAFETY_TYPE5_ADVICE if w in sentence]
    if t5 and a5:
        out.append(("型5", t5 + a5))
    t6 = sorted({"のし" if m.group(0).startswith("のし") else m.group(0)
                 for m in RE_TYPE6_SUBJECT.finditer(sentence)})
    if not t6 and any(w in sentence for w in SAFETY_TYPE6_SEASON) and RE_TYPE6_SEASON_DATE.search(sentence):
        t6 = [w for w in SAFETY_TYPE6_SEASON if w in sentence] + ["日付"]
    if t6 and (t6[-1] == "日付" or RE_TYPE6_CONVENTION.search(sentence)):
        out.append(("型6", t6))
    t7 = [w for w in SAFETY_TYPE7_SUBJECT if w in sentence]
    c7 = [w for w in SAFETY_TYPE7_CAUSE if w in sentence.replace("資料によって", "")]
    if t7 and c7:
        out.append(("型7", t7 + c7))
    return out


def safety_advice_hits(text):
    """出典も適用条件も無いブロックの断定文を [(型, 語リスト, 文)] で返す（問題なければ空）。"""
    plain = RE_URL.sub(" ", text)
    if has_valid_source(text):
        return []
    old_types_exempt = any(w in plain for w in SAFETY_CONDITION_WORDS)
    new_types_exempt = old_types_exempt or any(w in plain for w in NEW_TYPE_CONDITION_WORDS)
    if old_types_exempt and new_types_exempt and not any(w in plain for w in SAFETY_TYPE5_STRICT):
        return []
    hits = []
    for line in plain.split("\n"):
        if line.lstrip().startswith("#"):
            continue  # 見出し行は照合しない
        line = RE_MD_LINK_FULL.sub(" ", line)  # リンク文字・URLは照合しない
        for sentence in RE_SENTENCE_PARTS.findall(line):
            sentence = sentence.strip()
            if not sentence or sentence[-1] in "？?":
                continue  # 疑問文は照合しない
            for typ, words in safety_sentence_types(sentence):
                if typ == "型5" and any(w in sentence for w in SAFETY_TYPE5_STRICT):
                    pass  # 洗浄薬剤の手入れは適用条件の語で免除しない
                elif typ in NEW_SAFETY_TYPES:
                    if new_types_exempt:
                        continue
                elif old_types_exempt:
                    continue
                hits.append((typ, words, sentence))
    return hits


def _type9_extraction_period(plain, match):
    """型9: 期間 match を含む1文が抽出の文脈で、保存の判断語が無ければ True（保存期間ではない）。"""
    sentence = next((m.group(0) for m in RE_SENTENCE_PARTS.finditer(plain) if m.start() <= match.start() < m.end()), "")
    return bool(RE_TYPE9_EXTRACT.search(sentence)) and not RE_TYPE9_STORAGE.search(sentence)


def food_storage_hits(text):
    """型9: ブロックに期間と保存の語が揃い、出典URLが無ければ [(型, 語リスト, 文)] を返す（無ければ空）。

    適用条件の語では免除しない。リンク文字・URLは照合しない。見出し行と疑問文も含めて
    ブロック全体を見る（「何日もつ？」の見出しと、答えの「2〜3日以内」は同じブロックにあるため）。
    """
    if has_valid_source(text):
        return []
    plain = RE_MD_LINK_FULL.sub(" ", RE_URL.sub(" ", text))
    plain = RE_SAFETY_NOT_PERIOD.sub(" ", plain)
    period = next((m for m in RE_TYPE9_PERIOD.finditer(plain) if not _type9_extraction_period(plain, m)), None)
    keep = [w for w in SAFETY_TYPE9_KEEP if w in plain]
    if not period or not keep:
        return []
    sentence = next((s.strip() for s in RE_SENTENCE_PARTS.findall(plain) if period.group(0) in s), plain.strip())
    return [("型9", [re.sub(r"\s+", "", period.group(0))] + keep, sentence)]


def care_hygiene_hits(text):
    """型10: ブロックに手入れ手順・傷みやすさの語があり、出典URLが無ければ [(型, 語リスト, 文)] を返す（無ければ空）。

    適用条件の語では免除しない。リンク文字・URLは照合しない。
    """
    if has_valid_source(text):
        return []
    plain = RE_MD_LINK_FULL.sub(" ", RE_URL.sub(" ", text))
    words = [w for w in SAFETY_TYPE10_WORDS if w in plain]
    if not words:
        return []
    sentence = next((s.strip() for s in RE_SENTENCE_PARTS.findall(plain) if words[0] in s), plain.strip())
    return [("型10", words, sentence)]


def keeping_safety_sentence_words(sentence):
    """型11: 1文が保存・衛生・安全・手入れの助言に当たれば、当たった語のリストを返す（当たらなければ空）。"""
    person = RE_T11_PERSON.search(sentence)
    if person and RE_T11_PERSON_ADVICE.search(sentence):
        return [person.group(0), RE_T11_PERSON_ADVICE.search(sentence).group(0)]
    taste = RE_T11_TASTE_TEST.search(sentence)
    if taste:
        return [taste.group(0)]
    sign = RE_T11_SIGN.search(sentence)
    if sign and RE_T11_DISCARD.search(sentence):
        return [sign.group(0), RE_T11_DISCARD.search(sentence).group(0)]
    keep = RE_T11_KEEP_JUDGE.search(sentence)
    if keep:
        return [keep.group(0)]
    if RE_T11_NOT_ADVICE.search(sentence):
        return []
    env = RE_T11_STORAGE_ENV.search(sentence)
    if env and RE_T11_STORAGE_ADVICE.search(sentence):
        return [env.group(0), RE_T11_STORAGE_ADVICE.search(sentence).group(0)]
    hot = RE_T11_HOT_WATER.search(sentence)
    if hot and RE_T11_THERMAL_SHOCK.search(sentence):
        return [hot.group(0), RE_T11_THERMAL_SHOCK.search(sentence).group(0)]
    hot_item = RE_T11_HOT_ITEM.search(sentence)
    if hot_item and RE_T11_HOT_PLACE_ADVICE.search(sentence):
        return [hot_item.group(0), RE_T11_HOT_PLACE_ADVICE.search(sentence).group(0)]
    child = RE_T11_CHILD_PET.search(sentence)
    if child and RE_T11_REACH_ADVICE.search(sentence):
        return [child.group(0), RE_T11_REACH_ADVICE.search(sentence).group(0)]
    stable = RE_T11_STABILITY.search(sentence)
    if stable and RE_T11_STABILITY_ADVICE.search(sentence):
        return [stable.group(0), RE_T11_STABILITY_ADVICE.search(sentence).group(0)]
    return []


def keeping_safety_hits(text):
    """型11: ブロックに保存・衛生・安全・手入れの助言の文があり、出典URLが無ければ [(型, 語リスト, 文)] を返す。

    適用条件の語では免除しない。リンク文字・URLは照合しない。見出し行と疑問文は照合しない。
    """
    if has_valid_source(text):
        return []
    plain = RE_URL.sub(" ", text)
    hits = []
    for line in plain.split("\n"):
        if line.lstrip().startswith("#"):
            continue
        line = RE_MD_LINK_FULL.sub(" ", line)
        for sentence in RE_SENTENCE_PARTS.findall(line):
            sentence = sentence.strip()
            if not sentence or sentence[-1] in "？?":
                continue
            words = keeping_safety_sentence_words(sentence)
            if words:
                hits.append(("型11", words, sentence))
    return hits


def _plain_sentences(text):
    """リンク文字・URL・見出し行・疑問文を除いた文を返す（型12・13用）。"""
    plain = RE_URL.sub(" ", text)
    for line in plain.split("\n"):
        if line.lstrip().startswith("#"):
            continue
        line = RE_MD_LINK_FULL.sub(" ", line)
        for sentence in RE_SENTENCE_PARTS.findall(line):
            sentence = sentence.strip()
            if sentence and sentence[-1] not in "？?":
                yield sentence


def experience_noun_hits(text):
    """型12: 書き手の行為を示す過去形が名詞を修飾する文を [(型, 語リスト, 文)] で返す。

    出典URLでは免除しない（カテゴリHと同じ）。カテゴリH（RE_EXPERIENCE）が拾う文は二重に出さない。
    """
    hits = []
    for sentence in _plain_sentences(text):
        m = RE_T12.search(sentence)
        if m and not RE_EXPERIENCE.search(sentence):
            hits.append(("型12", [m.group(0)], sentence))
    return hits


def future_promise_hits(text):
    """型13: 記事や紹介を将来に約束する文を [(型, 語リスト, 文)] で返す。出典URLでは免除しない。"""
    hits = []
    for sentence in _plain_sentences(text):
        m = RE_T13.search(sentence)
        if m:
            hits.append(("型13", [m.group(0)], sentence))
    return hits


def score_praise_hits(text):
    """型14: 総合スコアを購入者のレビュー評価と読める語で表す文を [(型, 語リスト, 文)] で返す。

    textは1つの判定単位（ブロック）。見出し行・リンク文字も照合する（URLは除く）。出典URLでは免除しない。
    """
    plain = RE_URL.sub(" ", RE_T14_LINK.sub(r"\1", text))
    has_criteria = T14_CRITERIA_WORD in plain
    hits = []
    for line in plain.split("\n"):
        for sentence in RE_SENTENCE_PARTS.findall(line):
            sentence = sentence.strip()
            words = []
            for m in RE_T14_HIGH.finditer(sentence):
                if (not RE_T14_RATING_BEFORE.search(sentence[:m.start()])
                        and not RE_T14_REVIEW_AFTER.search(sentence[m.end():])):
                    words.append(m.group(0))
                    break
            push = RE_T14_PUSH.search(sentence)
            if push and not (T14_SELECTION_WORD in sentence and has_criteria):
                words.append(push.group(0))
            if words:
                hits.append(("型14", words, sentence))
    return hits


def safety_sub_units(unit):
    """判定Y用に、箇条書きは1項目ずつ・それ以外はブロック全体を単位にする。"""
    if not any(RE_LIST_ITEM.match(line) for _, line in unit):
        return [unit]
    out, current = [], []
    for item in unit:
        if RE_LIST_ITEM.match(item[1]) and current:
            out.append(current)
            current = []
        current.append(item)
    if current:
        out.append(current)
    return out


def check_xy(path, slug):
    """判定X・Yの違反を返す（既存カテゴリの判定とは独立）。"""
    front, body = split_frontmatter(io_read(path))
    body_start_line = len(front.splitlines()) + 3 if front else 1
    out = []
    # 型14は検索結果に出る title・description も照合する（行番号はファイルの行）
    for i, line in enumerate(front.splitlines()):
        if re.match(r"(?:title|description):", line):
            for typ, words, sentence in score_praise_hits(line):
                out.append({"slug": slug, "line": i + 2, "categories": ["Y"],
                            "excerpt": excerpt(sentence), "hit": typ + ":" + "・".join(words),
                            "sentence": sentence, "in_product_block": False,
                            "new_type": typ in NEW_SAFETY_TYPES})
    for unit in build_units(body, body_start_line):
        for lineno, line in unit:
            hits = research_material_hits(line)
            if hits:
                out.append({"slug": slug, "line": lineno, "categories": ["X"],
                            "excerpt": excerpt(line), "hit": "・".join(hits),
                            "sentence": line, "in_product_block": False})
        for sub in safety_sub_units(unit):
            sub_text = unit_text(sub)
            for typ, words, sentence in (safety_advice_hits(sub_text) + food_storage_hits(sub_text)
                                         + care_hygiene_hits(sub_text) + keeping_safety_hits(sub_text)
                                         + experience_noun_hits(sub_text) + future_promise_hits(sub_text)
                                         + score_praise_hits(sub_text)):
                out.append({"slug": slug, "line": sub[0][0], "categories": ["Y"],
                            "excerpt": excerpt(sentence), "hit": typ + ":" + "・".join(words),
                            "sentence": sentence, "in_product_block": False,
                            "new_type": typ in NEW_SAFETY_TYPES})
    if is_gift_article(front):
        out.extend(budget_year_hits(body, body_start_line, slug))
    out.sort(key=lambda v: v["line"])
    return out


def heading_sections(lines):
    """(見出しの行index, 節の終わりindex, 見出し文) を返す。

    # 見出しは次の同じ階層以上の見出しまで。太字だけの行（**Q. …**）は次の見出しか太字だけの行まで。
    コードブロック内は strip_code_blocks で空行になっているので拾わない。
    """
    marks = []  # (index, level) level: 見出しの # の数、太字だけの行は 7
    for i, line in enumerate(lines):
        m = RE_MD_HEADING.match(line)
        if m:
            marks.append((i, len(m.group(1))))
        elif RE_BOLD_ONLY_LINE.match(line):
            marks.append((i, 7))
    out = []
    for n, (i, level) in enumerate(marks):
        end = len(lines)
        for j, lv in marks[n + 1:]:
            if lv <= level or level == 7:
                end = j
                break
        out.append((i, end, lines[i].strip()))
    return out


def budget_year_hits(body, body_start_line, slug):
    """型8: gift記事で、見出しに予算・相場を含む節に「YYYY年M月時点」が無ければ違反を返す。"""
    lines = strip_code_blocks(body.splitlines())
    hits = []
    for start, end, heading in heading_sections(lines):
        if not RE_TYPE8_HEADING_WORD.search(heading) or RE_TYPE8_HEADING_SKIP.search(heading):
            continue
        section = "\n".join(lines[start:end])
        if RE_TYPE8_YM.search(section):
            continue
        hits.append({"slug": slug, "line": body_start_line + start, "categories": ["Y"],
                     "excerpt": excerpt(heading), "hit": "型8:予算・相場の節に「YYYY年M月時点」なし",
                     "sentence": heading, "in_product_block": False, "new_type": True})
    return hits


def excerpt(text):
    flat = re.sub(r"\s+", " ", text).strip()
    return flat[:EXCERPT_CHARS]


# --- 保存・衛生・安全・手入れの助言の候補と処置（L097・D-0328） --------------------------
# 型11の語彙に頼らず、助言らしいブロックを広く拾い、ブロックごとに処置（source／not_advice）を
# data/advice-dispositions.tsv に記録させる。台帳を読み書きするのはこのスクリプトのサブコマンドだけ。
# 候補: ブロック（段落・箇条書きの1項目・表の1行）に、話題の語（ADVICE_TOPIC）があり、かつ疑問文でない
#   文のどれかに助言の述語（ADVICE_PREDICATE）がある（話題の語と述語は別の文でもよい）。
#   リンク文字・URL・見出し行は照合しない。候補としては拾うが、同じブロックに出典URL（has_valid_source）が
#   あれば undisposed_advice が未処置に数えない（D-0329。台帳の行は書き換えない）。
ADVICE_DISPOSITIONS_PATH = os.path.join(ROOT, "data", "advice-dispositions.tsv")
ADVICE_HEADER = ["slug", "hash", "head40", "disposition", "source_or_reason", "recorded"]
ADVICE_KINDS = ("source", "not_advice")
# 話題の語（指示の語＋一般的な名詞）。直前の設計調査の「案A-一般」の語彙
ADVICE_TOPIC = re.compile(
    r"保存|常温|冷蔵|湿気|洗[うっいえわ]|すす[ぐいが]|浸け置|つけ置|漬け置|漂白|重曹|電子レンジ|食洗機|金彩|耐熱|割れ"
    r"|やけど|期限|子ども|子供"
    r"|冷凍|直射日光|高温多湿|カビ|衛生|雑菌|菌|傷[みむまん]|腐|乳児|乳幼児|赤ちゃん|妊娠|授乳|熱湯|煮沸|賞味|劣化"
    r"|匂い移り|においうつり|収納|変色|ひび|欠け|密閉|開封|ペット|直火|オーブン|加熱|火傷|手洗い|スポンジ|研磨|日持ち"
    r"|作り置き|安全|危険|注意"
    # 口に入れることの安全（2026-11-22・公開済み141本で当たり外れを確認した語だけ。カフェイン・食品は外れが
    # 多く（カフェイン20/109・食品0/7）外した。妊娠中は「妊娠」に含まれる）
    r"|飲食|アレルギ|口に入|持病|服薬"
    # 飲酒・年齢の安全（2026-11-29・S-0037。公開済み148本の新しい候補を全件で当たり外れを確かめた。
    # ノンアルコールの説明で当たるものは RE_ADVICE_NONALCOHOL で外す）
    r"|アルコール|飲酒|お酒|運転|年齢")
# 助言の述語（勧め・禁止・可否・判断・条件）。「気をつけ」は2026-11-29に足した（「運転の予定などに十分気をつけてください」）
ADVICE_PREDICATE = re.compile(
    r"ください|ましょう|しょう(?!が)|でしょう|ません|ない[でよ]?|ず[、。に]|ずに|避け|控え|おすすめ|お勧め|推奨|安心|大丈夫|無難|目安|おそれ|恐れ"
    r"|注意|必要|できます|使えます|使える|向いて|適して|ように|ほうが|方が|守|防|以内|前に|てから|べき|基本|確認|確かめ"
    r"|しやす|にく[いく]|やすい|強い|弱い|NG|OK|可能|不可|します|ます$|気をつけ")
# ノンアルコールの説明（ノンアル・アルコールなし・アルコール不使用・お酒を使わない／飲まない 等）。話題の語の判定の前に
# この語句を除く（アルコール・お酒の語だけで当たる候補を外すため。運転・年齢など別の話題の語は除かない）
RE_ADVICE_NONALCOHOL = re.compile(
    r"ノンアルコール|ノンアル"
    r"|(?:アルコール|お酒|酒)(?:を含む[^。、]{0,12})?(?:は|を|も)?(?:本当に|一切|全く)?"
    r"(?:使わ|使用しな|使用なし|含ま|含ん(?:で|だ)(?:い)?な|含まれ|飲まな|入れな|入って(?:い)?な|なし|無し|不使用|フリー|ゼロ|抜き)")


def has_advice_topic(plain):
    """話題の語（ADVICE_TOPIC）があるか。ノンアルコールの説明の語句は除いて判定する。"""
    return bool(ADVICE_TOPIC.search(RE_ADVICE_NONALCOHOL.sub(" ", plain)))
RE_TABLE_ROW = re.compile(r"^\s*\|")
RE_TABLE_SEPARATOR = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$")


def advice_blocks(unit):
    """判定単位を、段落・箇条書きの1項目・表の1行のブロックに分ける（表の区切り行は除く）。"""
    out = []
    for sub in safety_sub_units(unit):
        current = []
        for item in sub:
            line = item[1]
            if RE_TABLE_ROW.match(line):
                if current:
                    out.append(current)
                    current = []
                if not RE_TABLE_SEPARATOR.match(line):
                    out.append([item])
                continue
            current.append(item)
        if current:
            out.append(current)
    return out


def advice_block_text(block):
    """ハッシュと照合に使うブロック本文（見出し行を除き、各行の前後の空白を落として改行でつなぐ）。"""
    return "\n".join(line.strip() for _, line in block
                     if line.strip() and not line.lstrip().startswith("#"))


def advice_hash(text):
    import hashlib
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def is_advice_candidate(text):
    """ブロック本文が助言らしい（話題の語＋助言の述語）か。"""
    lines = [RE_MD_LINK_FULL.sub(" ", line) for line in RE_URL.sub(" ", text).split("\n")]
    plain = "\n".join(lines)
    if not has_advice_topic(plain):
        return False
    for line in lines:
        for sentence in RE_SENTENCE_PARTS.findall(line):
            sentence = sentence.strip()
            if sentence and sentence[-1] not in "？?" and ADVICE_PREDICATE.search(sentence):
                return True
    return False


def advice_candidates(path):
    """記事全体の候補を [{line, hash, head, text}] で返す（同じ本文のブロックは1件にまとめる）。"""
    front, body = split_frontmatter(io_read(path))
    body_start_line = len(front.splitlines()) + 3 if front else 1
    out, seen = [], set()
    for unit in build_units(body, body_start_line):
        for block in advice_blocks(unit):
            text = advice_block_text(block)
            if not text or not is_advice_candidate(text):
                continue
            h = advice_hash(text)
            if h in seen:
                continue
            seen.add(h)
            line = next((n for n, l in block if l.strip() and not l.lstrip().startswith("#")), block[0][0])
            out.append({"line": line, "hash": h, "head": excerpt(text), "text": text})
    return out


def _source_fetched_module():
    """check-source-fetched.py の照合（normalize・load_log・article_urls）を再利用する。"""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "check_source_fetched", os.path.join(os.path.dirname(os.path.abspath(__file__)), "check-source-fetched.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_advice_dispositions(path=None):
    """台帳を {(slug, hash): 行の辞書} で返す（同じ組は後の行が勝つ）。台帳が無ければ空。"""
    path = path or ADVICE_DISPOSITIONS_PATH
    rows = {}
    if not os.path.isfile(path):
        return rows
    with open(path, encoding="utf-8") as f:
        for raw in f.read().splitlines():
            cols = raw.split("\t")
            if len(cols) < len(ADVICE_HEADER) or cols[0] == ADVICE_HEADER[0] or raw.startswith("#"):
                continue
            row = dict(zip(ADVICE_HEADER, cols))
            rows[(row["slug"], row["hash"])] = row
    return rows


def advice_disposal(cand, row, path, cache):
    """ブロック1件が出典URLか処置の記録で通せるかを (通せるか, 注記) で返す（row は台帳の行か None）。

    source の処置は、その出典URLが今も記事の本文にあるときだけ数える。
    """
    if row and row["disposition"] == "not_advice":
        return True, None
    if has_valid_source(cand["text"]):
        return True, None
    if row and row["disposition"] == "source":
        if "sf" not in cache:
            cache["sf"] = _source_fetched_module()
            cache["urls"] = {cache["sf"].normalize(u)
                             for u in cache["sf"].article_urls(split_frontmatter(io_read(path))[1])}
        if cache["sf"].normalize(row["source_or_reason"]) in cache["urls"]:
            return True, None
        return False, "記録した出典URLが本文にありません"
    return False, None


def undisposed_advice(path, slug, dispositions=None):
    """処置の無い候補を返す。source の処置は、その出典URLが今も記事の本文にあるときだけ数える。
    本文が変わってハッシュが合わなくなった台帳の行は無視する（消さない）。
    同じブロックに出典URL（has_valid_source。アフィリエイトは数えない）があれば処置の記録を求めない（D-0329）。"""
    if dispositions is None:
        dispositions = load_advice_dispositions()
    cache = {}
    out = []
    for cand in advice_candidates(path):
        ok, note = advice_disposal(cand, dispositions.get((slug, cand["hash"])), path, cache)
        if ok:
            continue
        out.append(dict(cand, note=note) if note else cand)
    return out


# --- ピン・X単独投稿の助言の照合（S-0037 候補B・C） ----------------------------------------
# check-pin-image-style.py（ピンの画像の文字・タイトル・説明文・X用説明文・Threads用問いかけ）と
# post-x-standalone.py（X単独投稿の本文）が共用する。出典の無い助言が、記事の外（ピン・X）へ写されたり
# 書き足されたりして出ていく経路を止める。判定は2段:
#   1. 助言らしい文（advice_like_sentences）: 話題の語（ADVICE_TOPIC・ノンアルコールの説明を除く）が
#      ピンまたは投稿のどこかにあり、疑問文でない文に助言の述語（ADVICE_PREDICATE）があれば対象（loose）。
#   2. 照合（advice_match）: その文を記事のブロックと「文字の2文字ずつの重なり」で突き合わせる。
#      文の2文字組のうちブロックにも現れる割合が ADVICE_MATCH_THRESHOLD 以上なら照合できたとみなす。
#      照合したブロックが助言の候補（is_advice_candidate）で、出典URLも処置の記録も無ければ未処置。
ADVICE_MATCH_THRESHOLD = 0.5
RE_ADVICE_LINK = re.compile(r"!?\[([^\]\n]*)\]\([^)\n]*\)")
RE_ADVICE_NOISE = re.compile(r"[\s　、。，．,.！？!?「」『』（）()\[\]｛｝{}・:：;；\-—―〜～~…*#>|｜/／\"'“”‘’]")
RE_ADVICE_HASHTAG = re.compile(r"\s*[#＃][^\s#＃]+")


def advice_bigrams(text):
    """文字の2文字ずつの集合。URL・リンクの記法・記号・空白は除く（リンクの表示文字は残す）。"""
    plain = RE_ADVICE_LINK.sub(r"\1", RE_URL.sub(" ", text))
    plain = RE_ADVICE_NOISE.sub("", plain)
    return {plain[i:i + 2] for i in range(len(plain) - 1)}


def advice_overlap(sentence, block_text):
    """文の2文字組のうち、ブロックにも現れる割合（0〜1）。文が短すぎて2文字組が無ければ0。"""
    a = advice_bigrams(sentence)
    if not a:
        return 0.0
    return len(a & advice_bigrams(block_text)) / len(a)


def _advice_clean_fields(fields):
    """[(欄の名前, 本文)] からハッシュタグ・リンク・URLを除く。"""
    return [(label, RE_ADVICE_HASHTAG.sub("", RE_MD_LINK_FULL.sub(" ", RE_URL.sub(" ", text or ""))))
            for label, text in fields]


def _statement_sentences(cleaned):
    """疑問文でない文を [(欄の名前, 文)] で、欄と本文の順に返す。"""
    out = []
    for label, plain in cleaned:
        for line in plain.split("\n"):
            for sentence in RE_SENTENCE_PARTS.findall(line):
                sentence = sentence.strip()
                if sentence and sentence[-1] not in "？?":
                    out.append((label, sentence))
    return out


def advice_like_sentences(fields):
    """[(欄の名前, 本文)] から、助言らしい文を [(欄の名前, 文)] で返す（loose）。

    ハッシュタグ・リンク・URLは除く。話題の語がどの欄にも無ければ空。疑問文は対象にしない。
    """
    cleaned = _advice_clean_fields(fields)
    if not has_advice_topic("\n".join(p for _, p in cleaned)):
        return []
    return [(label, s) for label, s in _statement_sentences(cleaned) if ADVICE_PREDICATE.search(s)]


# 送信側（ピン・X単独投稿）だけの助言の条件（D-0357）。共有の ADVICE_TOPIC には足さない
# （記事側の --advice と公開前チェックに入れると、公開済みの記事に大量の候補が出るため）
RE_SEND_CAFFEINE = re.compile(r"カフェイン|デカフェ")
RE_SEND_INTAKE = re.compile(r"控え|避け|安心|大丈夫|無難|注意|夜|就寝")


def send_advice_sentences(fields, caffeine=True):
    """送信側で照合する文を [(欄の名前, 文, 出典か処置が必須か)] で返す。

    advice_like_sentences の文に加え、caffeine=True では、1つの文にカフェインの語と摂取の注意の語が両方ある文
    （述語・話題の語は問わない・疑問文は除く）も返し、その文は3番目を True にする。
    """
    loose = set(advice_like_sentences(fields))
    out = []
    for label, sentence in _statement_sentences(_advice_clean_fields(fields)):
        strict = bool(caffeine and RE_SEND_CAFFEINE.search(sentence) and RE_SEND_INTAKE.search(sentence))
        if strict or (label, sentence) in loose:
            out.append((label, sentence, strict))
    return out


# --- 薬剤を勧める投稿文の注意書き（L154） -------------------------------------------
# 漂白剤類の使用を勧める X・Threads の投稿文に、製品の表示・説明書に従う旨が無いと投稿前に止める。
# 語の一覧と判定はここだけに置き、check-pin-image-style.py（ピン由来の投稿文）と
# post-x-standalone.py（X単独投稿）が共用する。
CHEM_WORDS = ("漂白", "塩素", "ハイター", "過炭酸")
CHEM_CAUTION_WORDS = ("表示", "説明書")
CHEM_FIX_HINT = "直し方: 「製品の表示どおりに」のように、製品の表示・説明書に従う旨を同じ投稿文に足す"
# 薬剤の語の直後がこの形なら、使わないことを勧めているだけなので数えない（語の後ろに当てる）
RE_CHEM_NOT_USE = re.compile(
    r"(?:系|剤|の?漂白剤|類|など|タイプ|の使用)*(?:(?:や|と|・)[^。、！？!?\nでにはを]{1,10}?)?"
    r"(?:(?:は|を|も)、?[ 　]*(?:[^。、！？!?\n]{0,12}?(?:には|では|に))?)?"
    r"(?:使わない(?!と)|使わず|使いません|使えない|使えません|使用しない|使用せず|使用しません|使用を避け|"
    r"避け(?=る|ます|て|ましょう|たい|、|。|！|!|\s|$)|控え(?!め)|使用禁止|禁止|不使用|不可|不要|NG|"
    r"(?:使う|使用する)と[^。！？!?\n]{0,15}?(?:の原因にな|傷(?:む|みます|める|めます)|"
    r"(?:変色|劣化|傷み|はがれ)[^。\n]{0,6}?(?:おそれ|恐れ|ことがあ)))")


def chemical_caution_hits(text):
    """投稿文1件のうち、注意の語が無いまま使用を勧めている薬剤の語を返す（問題が無ければ空）。

    URLとハッシュタグは見ない。注意の語（CHEM_CAUTION_WORDS）が投稿文のどこかにあれば空。
    「無漂白」と、直後が使わないことを表す形（RE_CHEM_NOT_USE）の語は数えない。
    """
    plain = RE_ADVICE_HASHTAG.sub("", RE_URL.sub(" ", text or ""))
    if any(w in plain for w in CHEM_CAUTION_WORDS):
        return []
    hits = []
    for word in CHEM_WORDS:
        for m in re.finditer(re.escape(word), plain):
            if not plain[:m.start()].endswith("無") and not RE_CHEM_NOT_USE.match(plain, m.end()):
                hits.append(word)
                break
    return hits


def chemical_caution_message(hits):
    return ("薬剤の注意書き: 「%s」があるのに、製品の表示・説明書の注意が同じ投稿文に無い"
            % "」「".join(hits))


def article_advice_infos(path, slug, dispositions=None):
    """記事の全ブロック（同じ本文は1件）を [{line, hash, head, text, candidate, cleared, sourced}] で返す。

    candidate: 助言の候補（is_advice_candidate）。cleared: 照合の結果としてそのまま通してよい
    （助言の候補でない、または出典URLか処置の記録がある＝undisposed_advice に出てこない）。
    sourced: 候補かどうかに関係なく、出典URLか処置の記録がある（require_source の照合で使う・D-0357）。
    """
    if dispositions is None:
        dispositions = load_advice_dispositions()
    cache = {}
    undisposed = {c["hash"] for c in undisposed_advice(path, slug, dispositions)}
    front, body = split_frontmatter(io_read(path))
    body_start_line = len(front.splitlines()) + 3 if front else 1
    out, seen = [], set()
    for unit in build_units(body, body_start_line):
        for block in advice_blocks(unit):
            text = advice_block_text(block)
            if not text:
                continue
            h = advice_hash(text)
            if h in seen:
                continue
            seen.add(h)
            line = next((n for n, l in block if l.strip() and not l.lstrip().startswith("#")), block[0][0])
            info = {"line": line, "hash": h, "head": excerpt(text), "text": text,
                    "candidate": is_advice_candidate(text), "cleared": h not in undisposed}
            info["sourced"] = advice_disposal(info, dispositions.get((slug, h)), path, cache)[0]
            out.append(info)
    return out


def advice_match(sentence, infos, prefer=None, require_source=False):
    """文を記事のブロックに照合する。戻り値: {"status", "info", "score"}。

    status: "ok"（照合でき、そのブロックは通してよい）／"undisposed"（照合できたが未処置）／"unmatched"（照合できない）。
    prefer（ブロックのハッシュの集合）があれば、その中を先に探し、無ければ記事の全ブロックから探す。
    require_source=True は、助言の候補でないブロックにも出典URLか処置の記録を求める（D-0357）。
    """
    def best(pool):
        top, top_score = None, 0.0
        for info in pool:
            score = advice_overlap(sentence, info["text"])
            if score > top_score:
                top, top_score = info, score
        return (top, top_score) if top is not None and top_score >= ADVICE_MATCH_THRESHOLD else (None, top_score)

    info, score = (None, 0.0)
    if prefer:
        info, score = best([i for i in infos if i["hash"] in prefer])
    if info is None:
        info, score = best(infos)
    if info is None:
        return {"status": "unmatched", "info": None, "score": score}
    passed = info["sourced"] if require_source else info["cleared"]
    return {"status": "ok" if passed else "undisposed", "info": info, "score": score}


def run_advice_gate(slug):
    """<slug> --advice: 処置の無い候補が1件でもあれば NG（終了コード1）。公開前チェック（新規・--revise）の1本。"""
    path = resolve_path(slug)
    if path is None:
        print(f"見つかりません: output/articles/{slug}.md / site/src/content/posts/{slug}.md")
        return 1
    remaining = undisposed_advice(path, slug)
    cands = advice_candidates(path)
    total = len(cands)
    with_source = sum(1 for c in cands if has_valid_source(c["text"]))
    if not remaining:
        print("ADVICE_OK（候補 %d件・うち出典URLあり %d件・すべて処置済みまたは出典URLあり）" % (total, with_source))
        return 0
    print("処置の無い保存・衛生・安全・手入れの助言の候補: %d件 / 候補 %d件（L097）" % (len(remaining), total))
    for cand in remaining:
        note = "〔%s〕" % cand["note"] if cand.get("note") else ""
        print("  L%d [%s] %s%s" % (cand["line"], cand["hash"], cand["head"], note))
    print("各候補に処置を1つ記録してください（<>の中を埋めて、そのまま実行できます）:")
    for cand in remaining:
        print("  # L%d %s" % (cand["line"], cand["head"]))
        print("  python site/scripts/check-fact-source.py %s --advice-record %s source <本文にあるWebFetch済みの出典URL>"
              % (slug, cand["hash"]))
        print("  python site/scripts/check-fact-source.py %s --advice-record %s not_advice <助言ではない理由>"
              % (slug, cand["hash"]))
    print("source: 公的機関・メーカーの出典URL（記事の本文にあり、data/webfetch-log.md に記録があるもの）。"
          "not_advice: 保存・衛生・安全・手入れの助言ではない（商品の仕様の説明・淹れ方の手順等）。"
          "助言なのに出典を置けない場合は、ブロックごと削除する（削除した候補は記録が要らない）")
    return 1


def run_advice_record(slug, digest, kind, value):
    """<slug> --advice-record <hash> <source|not_advice> <URLまたは理由>: 台帳に1行足す。"""
    path = resolve_path(slug)
    if path is None:
        print(f"見つかりません: output/articles/{slug}.md / site/src/content/posts/{slug}.md")
        return 1
    if kind not in ADVICE_KINDS:
        print("処置は source か not_advice のどちらかです: %s" % kind)
        return 1
    value = re.sub(r"[\t\r\n]+", " ", value).strip()
    if not value:
        print("出典URLまたは理由が空です")
        return 1
    cand = next((c for c in advice_candidates(path) if c["hash"] == digest), None)
    if cand is None:
        print("このハッシュの候補は %s にありません: %s（本文が変わった場合は --advice で取り直す）" % (slug, digest))
        return 1
    if kind == "source":
        sf = _source_fetched_module()
        url = value
        if not re.match(r"\Ahttps?://\S+\Z", url) or RE_AFFILIATE.match(url):
            print("出典はアフィリエイトでない http(s) のURLを1つだけ書いてください: %s" % url)
            return 1
        body_urls = {sf.normalize(u) for u in sf.article_urls(split_frontmatter(io_read(path))[1])}
        if sf.normalize(url) not in body_urls:
            print("このURLは記事の本文にありません: %s（本文に出典として書いてから記録する）" % url)
            return 1
        _start, fetched = sf.load_log()
        if fetched is None:
            print("data/webfetch-log.md が無いため、WebFetchの記録を確かめられません")
            return 1
        if sf.normalize(url) not in fetched:
            print("このURLは data/webfetch-log.md に記録がありません: %s（WebFetch で取得してから記録する）" % url)
            return 1
    from datetime import datetime, timedelta, timezone
    recorded = datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d")
    new_file = not os.path.isfile(ADVICE_DISPOSITIONS_PATH)
    with open(ADVICE_DISPOSITIONS_PATH, "a", encoding="utf-8", newline="\n") as f:
        if new_file:
            f.write("\t".join(ADVICE_HEADER) + "\n")
        f.write("\t".join([slug, digest, cand["head"].replace("\t", " "), kind, value, recorded]) + "\n")
    print("ADVICE_RECORDED %s %s %s" % (slug, digest, kind))
    return 0


def run_survey_advice():
    """--survey-advice: 公開済み全記事の、処置の無い候補の件数（合計・中央値・最大・上位5記事）を出す（読み取りのみ）。"""
    dispositions = load_advice_dispositions()
    per = []
    for path in sorted(glob.glob(os.path.join(POSTS_DIR, "*.md"))):
        if not is_published(path):
            continue
        slug = os.path.splitext(os.path.basename(path))[0]
        per.append((slug, len(undisposed_advice(path, slug, dispositions))))
    counts = [n for _, n in per]
    print("ADVICE_SURVEY 記事 %d本 / 処置の無い候補 合計 %d件 / 中央値 %s / 最大 %d / 0件の記事 %d本" % (
        len(per), sum(counts), statistics.median(counts) if counts else 0, max(counts) if counts else 0,
        sum(1 for n in counts if n == 0)))
    for slug, n in sorted(per, key=lambda x: (-x[1], x[0]))[:TOP_ARTICLES]:
        print("  %d件  %s" % (n, slug))
    return 0


def check_article(path, slug, with_xy=False):
    """1記事を検査し、(違反リスト, 例外適用前のB該当単位数) を返す。"""
    text = io_read(path)
    front, body = split_frontmatter(text)
    body_start_line = len(front.splitlines()) + 3 if front else 1
    title_prices = title_price_expressions(front)
    is_gift = is_gift_article(front)

    violations = []
    b_before = 0
    for unit in build_units(body, body_start_line):
        text_u = unit_text(unit)
        cats = match_categories(text_u)
        experience = RE_EXPERIENCE.search(RE_URL.sub(" ", text_u))
        if not cats and not experience:
            continue
        if "B" in cats:
            b_before += 1
            if not price_survives_exceptions(text_u, title_prices, is_gift):
                cats = [c for c in cats if c != "B"]
        # Bは出典併記による免除を認めない。A・C〜Gは従来どおり出典があれば通す。
        if has_valid_source(text_u):
            cats = [c for c in cats if c == "B"]
        # Hも出典併記による免除を認めない（D-0245）。
        if experience:
            cats = cats + ["H"]
        if not cats:
            continue
        violations.append(
            {
                "slug": slug,
                "line": unit[0][0],
                "categories": cats,
                "excerpt": excerpt(text_u),
                "hit": experience.group(0) if experience else "",
                "in_product_block": has_affiliate(text_u),
            }
        )
    if with_xy:
        violations.extend(check_xy(path, slug))
        violations.sort(key=lambda v: v["line"])
    return violations, b_before


def resolve_path(slug):
    draft = os.path.join(DRAFTS_DIR, f"{slug}.md")
    if os.path.isfile(draft):
        return draft
    published = os.path.join(POSTS_DIR, f"{slug}.md")
    if os.path.isfile(published):
        return published
    return None


def is_published(path):
    head = io_read(path).splitlines()[:20]
    return any(re.match(r"\s*status:\s*published\s*$", line) for line in head)


# --- 出力 ----------------------------------------------------------------------


def run_single(slug, revise=False):
    path = resolve_path(slug)
    if path is None:
        print(f"見つかりません: output/articles/{slug}.md / site/src/content/posts/{slug}.md")
        return 1

    violations, _ = check_article(path, slug, with_xy=True)
    if revise:
        # --revise: 判定Yの新しい型（NEW_SAFETY_TYPES）は公開済みの記事に該当が多いため【警告】にとどめる
        for v in violations:
            if v.get("new_type"):
                print("【警告】L%d [%s] %s 〔%s〕" % (v["line"], "".join(v["categories"]), v["excerpt"], v["hit"]))
        violations = [v for v in violations if not v.get("new_type")]
    if not violations:
        print("FACT_SOURCE_OK")
        return 0

    print(f"出典が併記されていない要裏取り記述・行為観察の記述: {len(violations)}件")
    for v in violations:
        cats = "".join(v["categories"])
        hit = f" 〔検知語: {v['hit']}〕" if v.get("hit") else ""
        print(f"  L{v['line']} [{cats}] {v['excerpt']}{hit}")
    print("該当箇所に一次情報のURLを併記するか、断定を避けた表現へ書き換えてください")
    if any("H" in v["categories"] for v in violations):
        print("[H] 実物を使った行為・観察・「編集部」の記述は出典を付けても通りません。"
              "資料に基づく表現（〜が目安とされています／出典の記述）に書き換えるか削除してください")
    if any("X" in v["categories"] for v in violations):
        print("[X] 調査方法の行に他サイトの記事・解説等を材料として挙げています。実際の調査"
              "（楽天データの集計・メーカー/公的資料の突き合わせ）どおりに書き直してください。"
              "検知語一覧: " + "・".join(RESEARCH_MATERIAL_WORDS)
              + "（許容する出どころ: " + "・".join(RESEARCH_ALLOWED_PREFIXES) + "）")
    # 出典URLでは直らない型（下の型4〜11の案内・出典の案内に含めない）
    wording_types = ("型12", "型13", "型14")
    sources_needed = [v for v in violations
                      if "Y" in v["categories"] and v["hit"].split(":")[0] not in wording_types]
    if any(v["hit"].startswith("型12") for v in violations):
        print("[Y 型12] 書き手の行為（飲み比べた・淹れた・試した・使ってみた等）が名詞（話・結果・感想・印象等）を修飾する"
              "表現は、書き手が実物を使ったと読めるため書けません（出典URLを付けても通りません・D-0245）。"
              "AIが実際に行った調査（資料を読み比べて整理した等）か、読者への提案（試してみてください）に書き直すか、削除してください")
    if any(v["hit"].startswith("型13") for v in violations):
        print("[Y 型13] 記事や紹介を将来に約束する文（〜予定です・あらためてご紹介・今後の記事で・近日公開等）は、"
              "守られる仕組みが無いため書けません（出典URLを付けても通りません）。"
              "予告の文を削除するか、既存記事へのリンク（現在形の案内）に置き換えてください")
    if any(v["hit"].startswith("型14") for v in violations):
        print("[Y 型14] 当サイト独自の総合スコアを根拠に「高評価」と書くと、購入者のレビュー評価と読めます"
              "（出典URLを付けても通りません）。「高評価」は評価の数値を直接付ける（★4.8と高評価）か、"
              "レビューそのものの話（高評価のレビュー・高評価が集まる）に限ります。「イチ押し」は同じ文に"
              "「当サイトの選定」、同じ段落に選定基準（レビュー評価・レビュー件数・価格・ブランドから出す"
              "当サイト独自の総合スコア）を書いてください（docs/strategy.md の紹介トーン）")
    if sources_needed:
        print("[Y] 安全・保存の助言に出典URLも適用条件もありません。出典を付けるか、適用条件"
              "（未開封の場合・製品の表示に従う等）を付けるか、断定を削除してください。"
              "検知語一覧: " + "・".join(SAFETY_ADVICE_WORDS)
              + " ／ 条件語一覧: " + "・".join(SAFETY_CONDITION_WORDS))
    if any(v.get("new_type") and v["hit"].split(":")[0] not in wording_types for v in violations):
        print("[Y 型4〜11] 火気（型4）・手入れ（型5）・贈答の慣習（型6）・産地の因果（型7）の助言・断定も、"
              "同じ段落（箇条書きは1項目）に出典URLか適用条件が要ります。"
              "型4語: " + "・".join(SAFETY_TYPE4_SUBJECT) + " ／ 注意語: " + "・".join(SAFETY_TYPE4_ADVICE)
              + "。型5語: " + "・".join(SAFETY_TYPE5_SUBJECT) + " ／ 推奨・禁止語: " + "・".join(SAFETY_TYPE5_ADVICE)
              + "。型6語: " + "・".join(SAFETY_TYPE6_SUBJECT) + "（またはお歳暮・お中元・お年賀＋日付）"
              + "。型7語: " + "・".join(SAFETY_TYPE7_SUBJECT) + " ／ 因果語: " + "・".join(SAFETY_TYPE7_CAUSE)
              + "。型8: category: gift の見出しに予算・相場を含む節には「2026年10月時点」「2026年10月執筆」の形の年月を書く"
              + "。型9: 保存期間・衛生（「N日／N時間」と " + "・".join(SAFETY_TYPE9_KEEP) + " が同じブロック）には、同じブロックに出典URLが要ります"
              "（適用条件の語だけでは通りません。出典を置けない場合は日数の記述を削る）"
              + "。型10: 手入れ手順・傷みやすさ（" + "・".join(SAFETY_TYPE10_WORDS)
              + "）には、同じブロックに出典URLが要ります（適用条件の語だけでは通りません。出典を置けない場合は文を削る）"
              + "。型11: 保存・衛生・安全・手入れの助言（乳児など特定の人への注意／傷みの見分け・「いつもと違えば飲まない」／"
              "「早めに飲み切る」／湿気・匂い移り・カビ・直射日光への注意／熱湯を注ぐ際の破損注意／熱い器の置き方／子ども・ペットへの注意／倒れやすさの助言）には、同じブロックに"
              "出典URLが要ります（適用条件の語だけでは通りません。出典を置けない場合は助言を削る。言い換えて残さない）"
              + "。型5の重曹・漂白剤の手入れ文も、同じブロックに出典URLが要ります")
    return 1


def run_survey_xy():
    """公開済み全記事に判定X・Yだけをかける（読み取りのみ）。型別件数と該当文（60字まで）を出す。"""
    found = []
    for path in sorted(glob.glob(os.path.join(POSTS_DIR, "*.md"))):
        if not is_published(path):
            continue
        slug = os.path.splitext(os.path.basename(path))[0]
        found.extend(check_xy(path, slug))
    # 新しい型（型4〜9）は【警告】として別に出す。週次の単独実行で、公開済みの記事の該当を見る
    warned = [v for v in found if v.get("new_type")]
    found = [v for v in found if not v.get("new_type")]
    counts = {}
    for v in found:
        key = "X" if v["categories"] == ["X"] else v["hit"].split(":")[0]
        counts[key] = counts.get(key, 0) + 1
    for key in ["X", "型1", "型2", "型3"]:
        print("XY_SURVEY_" + key + ": " + str(counts.get(key, 0)) + "件")
    shown = found[:50]
    for v in shown:
        label = "X" if v["categories"] == ["X"] else v["hit"].split(":")[0]
        sentence = re.sub(r"\s+", " ", v["sentence"]).strip()[:60]
        print(v["slug"] + " [" + label + "] " + sentence)
    if len(found) > 50:
        print("（先頭50件のみ表示。総数 " + str(len(found)) + "件）")
    print("XY_SURVEY_TOTAL: " + str(len(found)) + "件")
    warn_counts = {}
    for v in warned:
        k = v["hit"].split(":")[0]
        warn_counts[k] = warn_counts.get(k, 0) + 1
    for key in NEW_SAFETY_TYPES:
        print("【警告】XY_SURVEY_WARN_" + key + ": " + str(warn_counts.get(key, 0)) + "件"
              "（新規公開ではNG・--revise と週次は警告）")
    for v in warned[:30]:
        print("【警告】" + v["slug"] + " L" + str(v["line"]) + " [" + v["hit"].split(":")[0] + "] "
              + re.sub(r"\s+", " ", v["sentence"]).strip()[:60])
    if len(warned) > 30:
        print("【警告】（先頭30件のみ表示。総数 " + str(len(warned)) + "件）")
    return 0


def run_survey_new(limit):
    """公開済み全記事に型4〜9だけをかける読み取り専用モード（調整用）。型ごとの件数と該当文を出す。"""
    by_type = {k: [] for k in NEW_SAFETY_TYPES}
    for path in sorted(glob.glob(os.path.join(POSTS_DIR, "*.md"))):
        if not is_published(path):
            continue
        slug = os.path.splitext(os.path.basename(path))[0]
        for v in check_xy(path, slug):
            if v.get("new_type"):
                by_type[v["hit"].split(":")[0]].append(v)
    for key in NEW_SAFETY_TYPES:
        hits = by_type[key]
        print("%s: %d件 / %d記事" % (key, len(hits), len({v["slug"] for v in hits})))
        step = max(1, len(hits) // limit)
        for v in hits[::step][:limit]:
            print("  %s L%d 〔%s〕 %s" % (v["slug"], v["line"], v["hit"].split(":", 1)[1],
                                      re.sub(r"\s+", " ", v["sentence"]).strip()[:90]))
    return 0


def run_calibrate():
    paths = sorted(glob.glob(os.path.join(POSTS_DIR, "*.md")))
    targets = [p for p in paths if is_published(p)]

    per_article = []
    all_violations = []
    b_before_total = 0
    for path in targets:
        slug = os.path.splitext(os.path.basename(path))[0]
        v, b_before = check_article(path, slug)
        per_article.append((slug, len(v)))
        all_violations.extend(v)
        b_before_total += b_before

    total = len(all_violations)
    counts = [n for _, n in per_article]
    mean = (total / len(counts)) if counts else 0.0
    median = statistics.median(counts) if counts else 0.0
    zero = sum(1 for n in counts if n == 0)

    print("=== check-fact-source.py 較正結果 ===")
    print(f"対象記事数（status: published）: {len(targets)}")
    print(f"違反総数: {total}")
    print(f"1記事あたり平均: {mean:.2f}")
    print(f"中央値: {median}")
    print(f"違反0件の記事数: {zero}")
    print("")
    print("--- カテゴリ別（延べ数・1単位が複数カテゴリに該当しうる） ---")
    for key in CATEGORY_ORDER:
        hits = [v for v in all_violations if key in v["categories"]]
        articles = len({v["slug"] for v in hits})
        print(f"{key} {CATEGORY_LABELS[key]}: {len(hits)}件 / {articles}記事")

    b_hits = [v for v in all_violations if "B" in v["categories"]]
    b_in = sum(1 for v in b_hits if v["in_product_block"])
    print(
        f"  └ B例外: 例外適用前 {b_before_total}件 / 例外適用後 {len(b_hits)}件"
        f"（例外1・2で除外 {b_before_total - len(b_hits)}件）"
    )
    print(
        f"  └ B内訳: 商品リンクブロック内 {b_in}件 / 本文中 {len(b_hits) - b_in}件"
    )
    print("")
    print("--- 違反件数上位5本 ---")
    for slug, n in sorted(per_article, key=lambda x: -x[1])[:TOP_ARTICLES]:
        print(f"{n}件  {slug}")
    print("")
    print(f"--- 違反箇所の抜粋（最大{EXCERPT_LIMIT}件） ---")
    for v in all_violations[:EXCERPT_LIMIT]:
        print(f"{v['slug']} L{v['line']} [{''.join(v['categories'])}] {v['excerpt']}")
    if total > EXCERPT_LIMIT:
        print(f"他{total - EXCERPT_LIMIT}件")

    write_calibration_detail(targets, per_article, all_violations, mean, median, zero)
    print("")
    print(f"全件明細: output/fact-source-calibration.md（上書き保存）")
    return 0


def write_calibration_detail(targets, per_article, all_violations, mean, median, zero):
    lines = []
    lines.append("# check-fact-source.py 較正明細（自動生成・毎回上書き）")
    lines.append("")
    lines.append(f"- 対象記事数: {len(targets)}")
    lines.append(f"- 違反総数: {len(all_violations)}")
    lines.append(f"- 1記事あたり平均: {mean:.2f}")
    lines.append(f"- 中央値: {median}")
    lines.append(f"- 違反0件の記事数: {zero}")
    lines.append("")
    lines.append("## 記事別違反件数")
    lines.append("")
    lines.append("| 記事slug | 違反件数 |")
    lines.append("|---|---|")
    for slug, n in sorted(per_article, key=lambda x: (-x[1], x[0])):
        lines.append(f"| {slug} | {n} |")
    lines.append("")
    lines.append("## 違反箇所 全件明細")
    lines.append("")
    lines.append("| 記事slug | 行 | カテゴリ | 商品リンクブロック内 | 本文先頭40字 |")
    lines.append("|---|---|---|---|---|")
    for v in all_violations:
        mark = "○" if v["in_product_block"] else ""
        text = v["excerpt"].replace("|", "\\|")
        lines.append(
            f"| {v['slug']} | {v['line']} | {''.join(v['categories'])} | {mark} | {text} |"
        )
    with open(CALIBRATION_OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    args = sys.argv[1:]
    if len(args) == 2 and args[1] == "--revise" and not args[0].startswith("-"):
        return run_single(args[0], revise=True)
    if len(args) == 2 and args[1] == "--advice" and not args[0].startswith("-"):
        return run_advice_gate(args[0])
    if len(args) >= 5 and args[1] == "--advice-record" and not args[0].startswith("-"):
        return run_advice_record(args[0], args[2], args[3], " ".join(args[4:]))
    if args == ["--survey-advice"]:
        return run_survey_advice()
    if args[:1] == ["--survey-new"] and len(args) in (1, 2):
        return run_survey_new(int(args[1]) if len(args) == 2 else 10)
    if len(args) != 1:
        print(__doc__)
        return 1
    if args[0] == "--calibrate":
        return run_calibrate()
    if args[0] == "--survey-xy":
        return run_survey_xy()
    return run_single(args[0])


if __name__ == "__main__":
    sys.exit(main())
