# -*- coding: utf-8 -*-
r"""W43監査の採用指示で足した公開前チェックの再発防止テスト（GD-0048・GD-0050・GD-0053）。

  A check-fact-source.py の型9（食品の保存期間・衛生は同じブロックに出典URLを要する）
  B publish-article.py の公開時期の確認（季節の山まで28日未満はNG・28〜41日は警告・通年は対象外）
  C check-pin-image-style.py の予告型の先頭（ピン370以降・画像の先頭文言と投稿文の1行目）
  A2 check-fact-source.py の型10（手入れ手順・傷みやすさ。W43検証監査の指摘）／
  A3 check-fact-source.py の型11（保存・衛生・安全・手入れの助言。W44週次・2026-10月次の指摘）と
     型5の重曹・漂白剤の特則（case_a の中で実行する）／
  A4 check-fact-source.py の型12（体験を示す名詞修飾）・型13（将来の予告）（2026-11-07の指摘。
     case_a12_13 を case_a の中で実行する）／
  A5 check-fact-source.py の型14（サイト独自の総合スコアの選定を購入者のレビュー評価と読める語で表す文。
     case_a14 を case_a の中で実行する）／
  D check-pin-image-style.py の断定語の先頭（P-1・ピン383以降）
  E check-fact-source.py の --advice（処置の台帳・出典URLのあるブロックは記録を求めない・D-0329）
  F check-anchor-consistency.py の比較表の項目と見出しのアンカー（L049・D-0329）
  G score-product.py の入力に別の記事の行が混ざれば採点を止める（L085・D-0329）
  H check-fact-source.py のカテゴリE「初の」が「最初の」「当初の」に当たらない（L090）／
    check-anchor-consistency.py --fix の早見表アンカー自動付与（L049）
  I check-product-links.py の確認対象（OK以外かつ直近7日PV20以上・D-0331）
  J check-product-links.py の identify_item（itemCode推測の400で止まらない・呼び出し回数の上限・L128）
  K 助言の出典チェック（S-0037 候補B・C・2026-11-29）: check-fact-source.py の話題の語（アルコール・飲酒・お酒・
    運転・年齢）と述語「気をつけ」・ノンアルコールの説明の除外／check-pin-image-style.py のピン479以降の照合／
    post-x-standalone.py の材料の節→同じ記事の照合／check-advance-pin-today.py の過去の日の保護／既知の例
    （ピン411・XS-0025・XS-0008・XS-0036・russian-tea-jam-nomikata の69行目前後）
  L 薬剤を勧める投稿文の注意書き（L154）: check-fact-source.py の chemical_caution_hits と、
    check-pin-image-style.py（ピン542以降の X・Threads の投稿文）・post-x-standalone.py での適用
  M 太字の記号 ** の残り（D-0365）: check-article-portability.py の check_leftover_bold（サイトと同じ変換で HTML にして見る）

本物の記事・ピン・台帳には触れない。A・C は一時ディレクトリにダミーを作り、B は判定関数へ
ダミーの台帳と日付を渡す。一時ディレクトリは終了時に必ず消す。

使い方:
  python site/scripts/test-w43-pre-publish-checks.py
"""

import importlib.util
import os
import shutil
import sys
import tempfile
from datetime import date

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def _load(file_name):
    spec = importlib.util.spec_from_file_location(
        file_name[:-3].replace("-", "_"), os.path.join(SCRIPT_DIR, file_name))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def _article(root, name, body, category="how-to"):
    path = os.path.join(root, name + ".md")
    _write(path, "---\ntitle: ダミー\nslug: %s\ncategory: %s\nstatus: draft\n---\n\n%s\n" % (name, category, body))
    return path


def _types(module, path, slug="dummy"):
    return sorted({v["hit"].split(":")[0] for v in module.check_xy(path, slug) if v.get("new_type")})


def case_a(results, root):
    fs = _load("check-fact-source.py")
    cases = [
        ("出典URLなし・適用条件のみ → 型9", "## Q1\n\n冷蔵庫で保存し、製品の表示に従って2〜3日以内に飲み切ります。", ["型9"]),
        ("出典URLあり → 型9なし",
         "冷蔵庫で保存し、2〜3日以内に飲み切ります（[厚生労働省](https://www.mhlw.go.jp/example)）。", []),
        ("アフィリエイトURLだけ → 型9", "冷蔵で保存して3日以内。[商品](https://hb.afl.rakuten.co.jp/ichiba/x/y)", ["型9"]),
        ("保存の語だけ（期間なし） → なし", "冷蔵庫で保存するときは、清潔な容器を使います。", []),
        ("期間だけ（保存の語なし） → なし", "蒸らし時間は3分、冷やすのは1時間が目安です。", []),
        ("日付だけ（N月N日）＋保存 → なし", "10月25日までは常温で保存できます。", []),
        ("時間＋常温 → 型9", "抽出後は常温に4時間以上置かないでください。", ["型9"]),
        ("保存記述なしの記事 → なし", "ダージリンは3分蒸らします。香りが立ちます。", []),
        ("抽出時間（冷蔵庫で8時間置く） → なし（D-0286）", "水出しは、茶葉と水を入れて冷蔵庫で8時間置くだけです。", []),
        ("保存期間（冷蔵で2〜3日以内に飲みきる） → 型9（D-0286）", "冷蔵で2〜3日以内に飲みきる。", ["型9"]),
        ("抽出の語があっても保存の判断語がある（抽出後…2〜3日以内） → 型9", "抽出後は冷蔵庫で2〜3日以内に飲み切ります。", ["型9"]),
    ]
    for description, body, expected in cases:
        path = _article(root, "case-a", body)
        got = [t for t in _types(fs, path) if t == "型9"]
        results.append((description, got == expected, "期待=%s 実際=%s" % (expected, got)))
    # 箇条書きは1項目ずつ: 出典URLが別の項目にあっても、URLのない項目は型9
    path = _article(root, "case-a-list",
                    "- 冷蔵で2日以内に飲み切る\n- 詳しくは[公的機関](https://www.mhlw.go.jp/example)を確認")
    got = [t for t in _types(fs, path) if t == "型9"]
    results.append(("箇条書きは1項目ずつ（URLが別項目なら型9）", got == ["型9"], "実際=%s" % got))
    # 型10（W43検証監査の指摘）: 手入れ手順・傷みやすさは出典URLを要し、適用条件の語では免除しない
    cases10 = [
        ("出典なし・取扱説明書の条件語あり（目止め・とぎ汁） → 型10",
         "使い始めに目止め（米のとぎ汁で煮る方法）をします。メーカーの取扱説明書に従ってください。", ["型10"]),
        ("出典なし・パッケージの表示の条件語あり（常温で長く・傷みやすく） → 型10",
         "パッケージの表示どおりの時間置きます。常温で長く置くと傷みやすくなるため早めに飲み切ります。", ["型10"]),
        ("出典URLあり → なし",
         "使い始めに目止めをします（[無印良品](https://www.muji.com/example)）。米のとぎ汁で煮ます。", []),
        ("アフィリエイトURLだけ → 型10", "目止めがおすすめ。[商品](https://hb.afl.rakuten.co.jp/ichiba/x/y)", ["型10"]),
        ("紅茶のレシピの「煮る・煮出す」 → なし（誤検知を避ける）", "鍋で茶葉を煮出し、牛乳を加えて煮る。", []),
        ("検知語なしの保存の記述 → 型10なし", "湿気を避けて保管します。", []),
    ]
    for description, body, expected in cases10:
        path = _article(root, "case-a10", body)
        got = [t for t in _types(fs, path) if t == "型10"]
        results.append((description, got == expected, "期待=%s 実際=%s" % (expected, got)))
    # 新規公開ではNG・--revise では警告にとどまる（check_xy は new_type を立てる）
    path = _article(root, "case-a-new", "冷蔵で2日以内に飲み切ります。")
    hits = [v for v in fs.check_xy(path, "dummy") if v["hit"].startswith("型9")]
    results.append(("型9は new_type（--revise・週次は警告）", bool(hits) and all(v["new_type"] for v in hits), str(hits)))
    # 型11（W44週次・2026-10月次の指摘）: 保存・衛生・安全・手入れの助言は同じブロックに出典URLを要し、
    # 適用条件の語では免除しない。重曹・漂白剤の手入れ（型5）も適用条件の語で免除しない
    src = "（出典: [消費者庁](https://www.caa.go.jp/example)）"
    cases11 = [
        ("乳児への注意・出典なし → 型11", "はちみつを含むため、1歳未満の乳児には与えないでください。", ["型11"]),
        ("乳児への注意・出典URLあり → なし", "はちみつを含むため、1歳未満の乳児には与えないでください" + src + "。", []),
        ("年齢の書き方（1歳未満）＋使わない・出典なし → 型11",
         "はちみつは1歳未満のお子さんには使わないでください。", ["型11"]),
        ("年齢の書き方（1歳未満）＋与えない・出典なし → 型11", "はちみつは1歳未満の子には与えてはいけません。", ["型11"]),
        ("年齢の書き方（2歳未満）＋避ける・出典なし → 型11", "2歳未満の子どもには避けてください。", ["型11"]),
        ("年齢の書き方（1歳未満）・出典URLあり → なし",
         "はちみつは1歳未満のお子さんには使わないでください" + src + "。", []),
        ("年齢の書き方だけで助言語なし → なし", "1歳未満のお子さんの飲み物については医師に相談すると安心です。", []),
        ("妊娠中の方は医師に相談（助言語なし） → なし", "妊娠中の方は、気になる場合は医師に相談すると安心です。", []),
        ("傷みの見分け（いつもと違えば飲まない）・出典なし → 型11", "酸っぱいにおいや味など、いつもと違うと感じたら飲まないでください。", ["型11"]),
        ("傷みの見分け・出典URLあり → なし", "酸っぱいにおいなど、いつもと違うと感じたら飲まないでください" + src + "。", []),
        ("一口含んで確かめる手順 → 型11", "- 味に違和感がある — 一口含んで確かめ、残りは処分する", ["型11"]),
        ("早めに飲み切る前提 → 型11", "作り置きは早めに飲み切る前提で考えます。", ["型11"]),
        ("飲み切れる量に合わせた容量選び → なし", "容量は、早めに飲み切れる量に合わせて選びます。", []),
        ("湿気や匂い移りを防ぎきれず → 型11", "袋のまま留めるだけでは、湿気や匂い移りを防ぎきれません。", ["型11"]),
        ("商品の仕様（湿気を防ぎ密封） → なし", "内蓋が付いているので、湿気を防ぎしっかり密封します。", []),
        ("カビが生えるので避ける → 型11", "乾かさずに置くと、カビが生えることがあるので避けます。", ["型11"]),
        ("冷たいグラスにいきなり熱湯 → 型11", "冷たいグラスにいきなり熱湯を注がないようにしましょう。", ["型11"]),
        ("淹れ方の「熱湯を注ぐ」 → なし", "ポットに熱湯を注ぎ、3分蒸らします。", []),
        ("熱湯を注いでも耐えやすい仕様 → なし", "強化ガラス製で、熱湯を注いでも急激な温度変化に耐えやすい仕様です。", []),
        ("適用条件の語があっても免除しない（製品の表示に従う） → 型11",
         "冷蔵庫の外では、製品の表示に従いつつ早めに飲み切る前提で考えます。", ["型11"]),
        ("アフィリエイトURLだけ → 型11", "早めに飲み切る前提で。[商品](https://hb.afl.rakuten.co.jp/ichiba/x/y)", ["型11"]),
        # 2026-10月次の指摘（aki-hotel-afternoontea-jitaku-styling）: 直す前の文は検出され、直した後の文は通る
        ("熱い器にコースター・ポットマット（直す前） → 型11",
         "熱いポットやカップを直接置けるかどうかは分からないため、熱い器を載せるときは、コースターやポットマットを間に敷いてください。",
         ["型11"]),
        ("熱い器の耐熱性は確かめられていない（直した後の事実の記述） → なし",
         "熱いポットやカップを直接置けるかどうかは、この記事では確かめられていません。", []),
        ("子ども・ペットの手が届く場所では使わない（直す前） → 型11",
         "- テーブルの端に置かない。小さな子どもやペットの手が届く場所では使わない", ["型11"]),
        ("熱い紅茶のカップは載せない（直す前） → 型11",
         "- 載せるのは軽い菓子だけにし、熱い紅茶の入ったカップやポットは載せない", ["型11"]),
        ("ぐらつく場合は使いません（直す前） → 型11", "ぐらつく場合は使いません。", ["型11"]),
        ("底が平らな小さな台に皿を載せる（直した後） → なし",
         "底が平らな小さな木の台や器の上に皿を載せても、高さの差が作れます。", []),
        ("熱い紅茶を淹れる手順（助言ではない） → なし", "熱い紅茶を注いで、3分蒸らします。", []),
        ("子ども向けの茶葉の紹介（助言語なし） → なし", "子どもにも飲みやすい味と紹介されています。", []),
    ]
    for description, body, expected in cases11:
        path = _article(root, "case-a11", body)
        got = [t for t in _types(fs, path) if t == "型11"]
        results.append((description, got == expected, "期待=%s 実際=%s" % (expected, got)))
    path = _article(root, "case-a11-list",
                    "- 乳児には与えない\n- 詳しくは[公的機関](https://www.mhlw.go.jp/example)を確認")
    got = [t for t in _types(fs, path) if t == "型11"]
    results.append(("箇条書きは1項目ずつ（URLが別項目なら型11）", got == ["型11"], "実際=%s" % got))
    path = _article(root, "case-a11-new", "早めに飲み切る前提で考えます。")
    hits = [v for v in fs.check_xy(path, "dummy") if v["hit"].startswith("型11")]
    results.append(("型11は new_type（--revise・週次は警告）", bool(hits) and all(v["new_type"] for v in hits), str(hits)))
    # 公開前チェックと同じ入口（run_single）: 出典なしのダミーは終了コード1（NG）・出典URL付きは0（--revise は警告で0）
    import contextlib, io
    old_drafts = fs.DRAFTS_DIR
    fs.DRAFTS_DIR = root
    try:
        for description, body, revise, expected_code, expected_text in (
            ("run_single: 出典なしの保存助言ダミー → 終了コード1・型11を表示",
             "はちみつを含むため、1歳未満の乳児には与えないでください。", False, 1, "型11"),
            ("run_single: 出典URLを付けたダミー → 終了コード0・FACT_SOURCE_OK",
             "はちみつを含むため、1歳未満の乳児には与えないでください" + src + "。", False, 0, "FACT_SOURCE_OK"),
            ("run_single --revise: 出典なしのダミー → 終了コード0・【警告】型11",
             "はちみつを含むため、1歳未満の乳児には与えないでください。", True, 0, "【警告】"),
        ):
            _article(root, "case-cli", body)
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = fs.run_single("case-cli", revise=revise)
            text = buffer.getvalue()
            results.append((description, code == expected_code and expected_text in text,
                            "終了コード=%s 出力=%s" % (code, text[:200])))
    finally:
        fs.DRAFTS_DIR = old_drafts
    # 型5の特則: 重曹・漂白剤の手入れは「表示に従ってください」の適用条件で免除しない。手洗い等は従来どおり免除
    cases5 = [
        ("重曹・漂白剤のつけ置き＋表示に従う → 型5", "重曹や漂白剤でつけ置きする場合は、製品の表示に従ってください。", ["型5"]),
        ("重曹・漂白剤のつけ置き＋出典URL → なし",
         "重曹や漂白剤でつけ置きする場合は、製品の表示に従ってください（[メーカー](https://example.com/care)）。", []),
        ("手洗いのおすすめ＋表示に従う → なし（従来どおり免除）", "手洗いがおすすめです。製品の表示に従ってください。", []),
    ]
    for description, body, expected in cases5:
        path = _article(root, "case-a5", body)
        got = [t for t in _types(fs, path) if t == "型5"]
        results.append((description, got == expected, "期待=%s 実際=%s" % (expected, got)))
    case_a12_13(results, root, fs)
    case_a14(results, root, fs)


def case_a14(results, root, fs):
    """型14（サイト独自の総合スコアの選定を「高評価」「イチ押し」で表す文）。2026-12-06の仕分けで
    「総合スコアを指す」とした修正前の文は検出し、「それ以外」とした文と直した後の文は検出しない。"""
    std = "当サイトの選定でのイチ押しです（レビュー評価・レビュー件数・価格・ブランドから出す当サイト独自の総合スコアで選んでいます）。"
    cases = [
        # 修正前の版の文（検出すべき）
        ("型14: 高評価のイチ押し（kihon 修正前）", "迷ったときの一つ目として、高評価のイチ押しです。", ["型14"]),
        ("型14: 高評価の1点（milktea 修正前）", "はじめてミルクティー用の茶葉を買う方にも選びやすい高評価の1点です。", ["型14"]),
        ("型14: 高評価のセット（scone 修正前）", "レビュー件数も多く、はじめの一箱として選びやすい高評価のセットです。", ["型14"]),
        ("型14: 高評価かつレビュー件数も多く（natsumatsuri 修正前）",
         "高評価かつレビュー件数も多く、初めての1本として選びやすい定番です。", ["型14"]),
        ("型14: 高評価も安定した（tea-strainer 修正前）",
         "レビュー件数が400件を超えて評価も安定した、高評価のイチ押しです。", ["型14"]),
        ("型14: 基準の無いイチ押し（starbucks 修正前）",
         "評価・レビュー件数のバランスが良くイチ押しできる一点です。", ["型14"]),
        ("型14: 評価の数値が文頭にあるだけの高評価（shomikigen 修正前）",
         "★4.72（1,152件）で、価格とのバランスもよい高評価の一缶です。", ["型14"]),
        ("型14: 出典URLを付けても免除しない",
         "高評価のイチ押しです（出典: [消費者庁](https://www.caa.go.jp/example)）。", ["型14"]),
        ("型14: 「当サイトの選定」だけで基準（総合スコア）が記事に無い", "当サイトの選定でのイチ押しです。", ["型14"]),
        # 検出してはいけない文
        ("直した後の定型文", std, []),
        ("評価の数値を直前に示す高評価", "★4.81と高評価で、贈り物にも選ばれています。", []),
        ("評価の数値を直前に示す高評価（台）", "いずれも★4.6台と高評価です。", []),
        ("件数と評価を直前に示す高評価（丸括弧の外）", "レビューは622件、評価は4.77という高評価です。", []),
        ("レビューの話が続く高評価", "容量が使いやすいという高評価のレビューが多く見られます。", []),
        ("高評価が集まり", "香りのよさに高評価が集まり、★4.65（323件）です。", []),
        ("リンク文字の中の語だけでURLは照合しない", "[詳しくはこちら](https://example.com/ichioshi)", []),
        ("ボタンの一押し", "ボタン一押しでお湯が注げます。", []),
        ("一押しで（操作の説明）", "一押しで茶葉が分離できます。", []),
    ]
    for description, body, expected in cases:
        path = _article(root, "case-a14", body)
        got = sorted(set(t for t in _types(fs, path) if t == "型14"))
        results.append((description, got == expected, "期待=%s 実際=%s" % (expected, got)))
    # 型14は new_type（新規公開はNG・--revise と週次は警告）
    path = _article(root, "case-a14-new", "高評価のイチ押しです。")
    hits = [v for v in fs.check_xy(path, "dummy") if v["hit"].startswith("型14")]
    results.append(("型14は new_type（--revise・週次は警告）",
                    len(hits) == 1 and all(v["new_type"] for v in hits), str(hits)))
    # frontmatter の title・description も照合する
    path = os.path.join(root, "case-a14-front.md")
    _write(path, "---\ntitle: 高評価の茶葉3選\nslug: case-a14-front\ncategory: how-to\n"
                 "description: ダミー\n---\n\n本文です。\n")
    hits = [v for v in fs.check_xy(path, "dummy") if v["hit"].startswith("型14")]
    results.append(("型14は frontmatter の title も照合する", len(hits) == 1, str(hits)))
    import contextlib, io
    old_drafts = fs.DRAFTS_DIR
    fs.DRAFTS_DIR = root
    try:
        for description, revise, expected_code, expected_texts in (
            ("run_single: 型14のダミー → 終了コード1・[Y 型14]を表示", False, 1, ["[Y 型14]"]),
            ("run_single --revise: 型14のダミー → 終了コード0・【警告】", True, 0, ["【警告】", "型14"]),
        ):
            _article(root, "case-cli14", "高評価のイチ押しです。")
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = fs.run_single("case-cli14", revise=revise)
            text = buffer.getvalue()
            results.append((description, code == expected_code and all(t in text for t in expected_texts),
                            "終了コード=%s 出力=%s" % (code, text[:300])))
    finally:
        fs.DRAFTS_DIR = old_drafts


def case_a12_13(results, root, fs):
    """型12（体験を示す名詞修飾）と型13（将来の予告）。2026-11-07の指摘の修正前の文は検出し、
    読者への呼びかけ・体験が無いと断る注記・レビュー投稿者の話・読者の行動の提案は検出しない。"""
    src = "（出典: [消費者庁](https://www.caa.go.jp/example)）"
    cases = [
        # 修正前の版の文（検出すべき）
        ("型12: 飲み比べた話（kokyu-koucha-brand-guide 修正前）",
         "なお、フォションを他ブランドと横並びで飲み比べた話は別記事に譲り、ここでは「名門の定番を一缶だけ持つなら」という視点で取り上げています。",
         ["型12"]),
        ("型12: 淹れた結果", "淹れた結果、渋みが強く出ました。", ["型12"]),
        ("型12: 試した感想", "試した感想をまとめます。", ["型12"]),
        ("型12: 使ってみた印象", "使ってみた印象は軽やかでした。", ["型12"]),
        ("型12: 飲んだ感想", "飲んだ感想を書きます。", ["型12"]),
        ("型12: 出典URLを付けても免除しない", "飲み比べた話は別記事に譲ります" + src + "。", ["型12"]),
        ("型13: 別記事で改めて扱う予定（koime・hot-brew 修正前）",
         "濃いめだからといって特別に早く傷むわけではありませんが、作り置きの保存期間については別記事で改めて扱う予定です。",
         ["型13"]),
        ("型13: 見つかり次第あらためてご紹介する予定（royal-albert 修正前）",
         "今回は見送りました。見つかり次第あらためてご紹介する予定です。", ["型13"]),
        ("型13: 近日公開", "ティーカップ編は近日公開です。", ["型13"]),
        ("型13: 今後の記事で", "価格の比較は今後の記事で取り上げます。", ["型13"]),
        ("型13: 出典URLを付けても免除しない", "別記事で改めて扱う予定です" + src + "。", ["型13"]),
        # 検出してはいけない文
        ("読者への呼びかけ（飲み比べてみたい方に）", "飲み比べてみたい方には、5大産地のセットが向いています。", []),
        ("読者への提案（試してみてください）", "次回は茶葉の量だけを控えめにして、好みの濃さを探ってみてください。", []),
        ("体験が無いと断る注記（含みません）", "実際に飲んだ感想は含みません。", []),
        ("体験が無いと断る注記（ではありません）", "合わせ方は一般的な特徴から考えた整理であり、実際に合わせて食べた感想ではありません。", []),
        ("レビュー投稿者の話", "実際に使っている方の声を確認しやすいのも安心材料のひとつです。", []),
        ("読者の行動の提案", "自分用として試してみて、気に入れば別の機会に贈り物にするという使い方もあります。", []),
        ("条件文（実際に飲んでみないと）", "どの方向が好みかは、実際に飲んでみないと分かりません。", []),
        ("AIが行った調査（読み比べた結果）", "資料を読み比べた結果、目安は3分とされています。", []),
        ("現在形の案内（別記事で詳しく紹介しています）", "保存期間は[別記事](/posts/x/)で詳しく紹介しています。", []),
        ("読者の予定（来客予定の前日）", "来客予定の前日にまとめて作っておくと当日が楽になります。", []),
        ("読者の予定（運転の予定がある日）", "運転の予定がある日にも選びやすい作り方です。", []),
        ("「あらためて知りたい方」の案内", "基本的な特徴や淹れ方をあらためて知りたい方は、[入門](/posts/x/)もご覧ください。", []),
    ]
    for description, body, expected in cases:
        path = _article(root, "case-a1213", body)
        got = [t for t in _types(fs, path) if t in ("型12", "型13")]
        results.append((description, got == expected, "期待=%s 実際=%s" % (expected, got)))
    # 型12・13は new_type（新規公開はNG・--revise と週次は警告）
    path = _article(root, "case-a1213-new", "飲み比べた話は別記事に譲ります。別記事で改めて扱う予定です。")
    hits = [v for v in fs.check_xy(path, "dummy") if v["hit"].startswith(("型12", "型13"))]
    results.append(("型12・13は new_type（--revise・週次は警告）",
                    len(hits) == 2 and all(v["new_type"] for v in hits), str(hits)))
    # カテゴリH（〜たところ）と二重に出さない
    path = _article(root, "case-a1213-h", "試したところ、淹れた結果は良好でした。")
    got = [t for t in _types(fs, path) if t == "型12"]
    results.append(("カテゴリHが拾う文は型12で二重に出さない", got == [], "実際=%s" % got))
    # 公開前チェックと同じ入口（run_single）と週次の入口（run_survey_xy）
    import contextlib, io
    old_drafts, old_posts = fs.DRAFTS_DIR, fs.POSTS_DIR
    fs.DRAFTS_DIR = root
    try:
        for description, revise, expected_code, expected_texts in (
            ("run_single: 型12・13のダミー → 終了コード1・[Y 型12]と[Y 型13]を表示（安全助言の案内は出さない）",
             False, 1, ["[Y] 飲み比べた話", "[Y 型12]", "[Y 型13]"]),
            ("run_single --revise: 型12・13のダミー → 終了コード0・【警告】",
             True, 0, ["【警告】", "型12", "型13"]),
        ):
            _article(root, "case-cli1213", "飲み比べた話は別記事に譲ります。別記事で改めて扱う予定です。")
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = fs.run_single("case-cli1213", revise=revise)
            text = buffer.getvalue()
            ok = code == expected_code and all(t in text for t in expected_texts)
            if not revise:
                ok = ok and "[Y] 安全・保存の助言" not in text
            results.append((description, ok, "終了コード=%s 出力=%s" % (code, text[:300])))
        # 週次（--survey-xy）: 公開済みとして置いたダミーに【警告】で件数が出る
        posts_dir = os.path.join(root, "posts")
        _write(os.path.join(posts_dir, "case-survey.md"),
               "---\ntitle: ダミー\nslug: case-survey\ncategory: how-to\nstatus: published\n---\n\n"
               "飲み比べた話は別記事に譲ります。別記事で改めて扱う予定です。\n")
        fs.POSTS_DIR = posts_dir
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = fs.run_survey_xy()
        text = buffer.getvalue()
        results.append(("run_survey_xy: 型12・13が【警告】で件数表示・終了コード0",
                        code == 0 and "【警告】XY_SURVEY_WARN_型12: 1件" in text and "【警告】XY_SURVEY_WARN_型13: 1件" in text,
                        text[-300:]))
    finally:
        fs.DRAFTS_DIR, fs.POSTS_DIR = old_drafts, old_posts


# 既知の指摘26件（直前の設計調査と同じ分母）: (群, 修正前のcommit, slug, 該当文に含まれる語)
ADVICE_KNOWN = [
    ("D-0312", "3037fe9", "toji-yuzu-koucha-oyatsu", "歳未満"),
    ("D-0312", "3037fe9", "chailatte-masala-chai-chigai", "飲み切る前提"),
    ("D-0312", "3037fe9", "creamdown-boushi", "いつもと違う"),
    ("D-0312", "3037fe9", "mizudashi-koucha-hozon-eisei-qa", "一口含ん"),
    ("D-0312", "3037fe9", "mizudashi-koucha-hozon-eisei-qa", "2日以内"),
    ("D-0312", "3037fe9", "chakan-canister-erabikata", "防ぎきれず"),
    ("D-0312", "3037fe9", "koucha-nisenme-degarashi-tanoshimikata", "乾かさず"),
    ("D-0312", "3037fe9", "tea-strainer-chakoshi-erabikata", "つけ置き"),
    ("D-0312", "3037fe9", "tea-strainer-chakoshi-erabikata", "煮沸"),
    ("D-0312", "3037fe9", "glass-cup-hikaku", "いきなり熱湯"),
    ("D-0312", "3037fe9", "glass-cup-hikaku", "重ねず"),
    ("D-0315", "72d34bf", "hot-apple-tea-tsukurikata", "はちみつを使わない"),
    ("D-0319", "4fcdd86", "aki-hotel-afternoontea-jitaku-styling", "コースター"),
    ("D-0319", "4fcdd86", "aki-hotel-afternoontea-jitaku-styling", "ペット"),
    ("D-0319", "4fcdd86", "aki-hotel-afternoontea-jitaku-styling", "ぐらつ"),
    ("W45", "33e1ab4", "aki-moyougae-hitoribun-tea-space", "常温に置きません"),
    ("W45", "33e1ab4", "aki-moyougae-hitoribun-tea-space", "耐熱性のある台"),
    ("W45", "33e1ab4", "bone-china-jiki-touki-chigai", "電子レンジで使えません"),
    ("W45", "33e1ab4", "bone-china-jiki-touki-chigai", "表記がない場合は使わない"),
    ("W45", "33e1ab4", "glass-cup-hikaku", "割れやすいため"),
    ("W45", "33e1ab4", "hot-apple-tea-tsukurikata", "こすり洗い"),
    ("W45", "33e1ab4", "koucha-shomikigen-kireta-fuumi-mikiwame", "少量だけ淹れ"),
    ("W45", "33e1ab4", "outdoor-camp-mizudashi-koucha", "1時間ごと"),
    ("W45", "33e1ab4", "shukaku-no-aki-koucha-fruit-pairing", "流水で"),
    ("W45", "33e1ab4", "teacup-shokusenki-denshirenji-otenire-qa", "発火"),
    ("W45", "33e1ab4", "teacup-shokusenki-denshirenji-otenire-qa", "浸け置き"),
]
ADVICE_RECALL_MIN = 23


def advice_recall(fs, root):
    """既知の26件の修正前の版に、新しい判定（候補）と現行の型1〜11をかける。
    戻り値: [(群, slug, 語, 判定)]。判定は "new"（候補）・"current"（型1〜11だけ）・"both"・"miss"・"no_file"・"not_found"。"""
    import subprocess
    site = os.path.dirname(SCRIPT_DIR)
    rows = []
    for group, commit, slug, anchor in ADVICE_KNOWN:
        r = subprocess.run(["git", "-C", site, "show", "%s:src/content/posts/%s.md" % (commit, slug)],
                           capture_output=True)
        if r.returncode != 0:
            rows.append((group, slug, anchor, "no_file"))
            continue
        path = _write_tmp(root, "recall-%s" % slug, r.stdout.decode("utf-8"))
        cand_texts = [c["text"] for c in fs.advice_candidates(path)]
        front, body = fs.split_frontmatter(fs.io_read(path))
        start = len(front.splitlines()) + 3 if front else 1
        found, new, current = False, False, False
        for unit in fs.build_units(body, start):
            for block in fs.advice_blocks(unit):
                text = fs.advice_block_text(block)
                if anchor not in text:
                    continue
                found = True
                new = new or text in cand_texts
            for sub in fs.safety_sub_units(unit):
                sub_text = fs.unit_text(sub)
                if anchor not in sub_text:
                    continue
                hits = (fs.safety_advice_hits(sub_text) + fs.food_storage_hits(sub_text)
                        + fs.care_hygiene_hits(sub_text) + fs.keeping_safety_hits(sub_text))
                current = current or any(anchor in h[2] or h[0] in ("型9", "型10") for h in hits)
        verdict = "not_found" if not found else ("both" if new and current else "new" if new
                                                  else "current" if current else "miss")
        rows.append((group, slug, anchor, verdict))
    return rows


def _write_tmp(root, name, text):
    path = os.path.join(root, name + ".md")
    _write(path, text.replace("\r\n", "\n"))
    return path


def case_e(results, root):
    """L097・L096（D-0328）: 助言の候補と処置の台帳、公開前チェックへの組み込み、posts側の直接編集の停止。"""
    import contextlib, io
    fs = _load("check-fact-source.py")
    # 1. 既知の26件の拾い率（新しい判定＋現行の型1〜11で23件以上）
    rows = advice_recall(fs, root)
    picked = [r for r in rows if r[3] in ("new", "current", "both")]
    counts = {k: sum(1 for r in rows if r[3] == k) for k in ("both", "new", "current")}
    missed = "・".join("%s %s（%s）" % (r[1], r[2], r[3]) for r in rows if r not in picked) or "なし"
    results.append(("既知の指摘26件のうち %d件以上を拾う（実際 %d件。両方%d・新しい判定だけ%d・型1〜11だけ%d。拾えなかった: %s）"
                    % (ADVICE_RECALL_MIN, len(picked), counts["both"], counts["new"], counts["current"], missed),
                    len(rows) == 26 and len(picked) >= ADVICE_RECALL_MIN,
                    "\n".join("%s %s %s → %s" % r for r in rows)))
    # 2. 候補の単位と台帳
    old = (fs.DRAFTS_DIR, fs.POSTS_DIR, fs.ADVICE_DISPOSITIONS_PATH)
    sf = fs._source_fetched_module()
    old_log = sf.LOG_PATH
    log_path = os.path.join(root, "webfetch-log.md")
    _write(log_path, "記録開始日: 2026-01-01\n\n- 2026-11-08 | https://www.caa.go.jp/example | 200\n")
    fs.DRAFTS_DIR = root
    fs.ADVICE_DISPOSITIONS_PATH = os.path.join(root, "advice-dispositions.tsv")
    real_loader = fs._source_fetched_module

    def patched_loader():
        module = real_loader()
        module.LOG_PATH = log_path
        return module
    fs._source_fetched_module = patched_loader
    try:
        unit_cases = [
            ("話題の語が前の文にある（電子レンジ…。表記がない場合は使わないのが無難） → 候補",
             "電子レンジ対応の表記を確認します。表記がない場合は使わないのが無難です。", 1),
            ("箇条書きは1項目ずつ（2項目とも助言） → 候補2件", "- 冷蔵で保存してください\n- 熱湯は避けてください", 2),
            ("表の1行ずつ（区切り行は除く） → 候補2件",
             "| 場面 | 目安 |\n|---|---|\n| 保存 | 冷暗所に置いてください |\n| 洗い方 | 手洗いがおすすめです |", 2),
            ("出典URLがあっても自動では処置済みにしない → 候補",
             "冷蔵で保存してください（[消費者庁](https://www.caa.go.jp/example)）。", 1),
            ("話題の語なし（淹れ方の手順） → なし", "ポットにお湯を注ぎ、3分蒸らしてください。", 0),
            ("見出し行だけに話題の語 → なし", "## 保存のコツ\n\n香りを楽しんでください。", 0),
            ("リンク文字だけに話題の語 → なし", "詳しくは[保存の記事](/posts/x/)をご覧ください。", 0),
        ]
        for description, body, expected in unit_cases:
            path = _article(root, "case-e-unit", body)
            got = len(fs.advice_candidates(path))
            results.append((description, got == expected, "期待=%d 実際=%d" % (expected, got)))
        # 3. ゲート（新規公開・--revise とも同じ入口）: 処置が無ければNG、処置を記録すれば通る
        body = ("冷蔵で保存し、早めに飲みきってください（[消費者庁](https://www.caa.go.jp/example)）。\n\n"
                "- 茶葉は密閉できる缶に入れると、香りが移りにくいとされています\n"
                "- 熱湯は避けてください\n")
        _article(root, "case-e-gate", body)
        cands = fs.advice_candidates(os.path.join(root, "case-e-gate.md"))

        def gate():
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = fs.run_advice_gate("case-e-gate")
            return code, buffer.getvalue()

        def record(*args):
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = fs.run_advice_record("case-e-gate", *args)
            return code, buffer.getvalue()

        code, text = gate()
        results.append(("出典URLの無い候補が残るダミー → --advice は終了コード1・記録コマンドを表示（出典URLのある候補は出さない）",
                        len(cands) == 3 and code == 1 and "--advice-record %s source" % cands[1]["hash"] in text
                        and "--advice-record %s not_advice" % cands[2]["hash"] in text
                        and cands[0]["hash"] not in text, text[:600]))
        code, text = record(cands[1]["hash"], "source", "https://example.com/not-in-body")
        results.append(("source: 本文に無いURL → 記録しない", code == 1 and "本文にありません" in text, text))
        _article(root, "case-e-gate", body + "\n参考: https://www.mhlw.go.jp/not-fetched\n")
        code, text = record(cands[1]["hash"], "source", "https://www.mhlw.go.jp/not-fetched")
        results.append(("source: WebFetchの記録に無いURL → 記録しない", code == 1 and "webfetch-log" in text, text))
        _article(root, "case-e-gate", body)
        code, text = record("000000000000", "not_advice", "理由")
        results.append(("存在しないハッシュ → 記録しない", code == 1, text))
        code, text = record(cands[1]["hash"], "source", "https://www.caa.go.jp/example")
        code2, text2 = record(cands[2]["hash"], "not_advice", "商品の仕様の説明で、保存の助言ではない")
        results.append(("source（本文にあり・WebFetch記録あり）と not_advice を記録", code == 0 and code2 == 0, text + text2))
        code, text = gate()
        results.append(("処置を記録すると --advice は終了コード0", code == 0 and "ADVICE_OK" in text, text))
        _article(root, "case-e-gate", body.replace("（[消費者庁](https://www.caa.go.jp/example)）", "")
                 + "\n参考: [消費者庁](https://www.caa.go.jp/example)\n")
        code, text = gate()
        results.append(("本文が変わってハッシュが合わない行は無視（その候補は再びNG）", code == 1, text[:300]))
        _article(root, "case-e-gate", "- 熱湯は避けてください\n")
        code, text = gate()
        results.append(("source のURLが本文から消えた・候補を削除した → 残りは処置済みで通る", code == 0, text))
        with open(fs.ADVICE_DISPOSITIONS_PATH, encoding="utf-8") as f:
            lines = f.read().splitlines()
        results.append(("台帳は見出し＋記録した2行（ハッシュが合わない行も消さない）",
                        len(lines) == 3 and lines[0].split("\t") == fs.ADVICE_HEADER, "\n".join(lines)))
        # 3-2. 出典URLのあるブロックは、台帳に記録が無くても未処置に数えない（D-0329）。台帳は書き換えない
        with open(fs.ADVICE_DISPOSITIONS_PATH, "rb") as f:
            ledger_before = f.read()

        def gate_for(slug):
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = fs.run_advice_gate(slug)
            return code, buffer.getvalue()
        _article(root, "case-e-src", "冷蔵で保存してください（[消費者庁](https://www.caa.go.jp/example)）。\n\n"
                 "- 熱湯は避けてください（[メーカー](https://www.example.com/care)）\n")
        code, text = gate_for("case-e-src")
        results.append(("出典URLのあるブロックだけ → 台帳に記録が無くても --advice は終了コード0・件数を表示",
                        code == 0 and "うち出典URLあり 2件" in text, text))
        _article(root, "case-e-src", "冷蔵で保存してください。[商品](https://hb.afl.rakuten.co.jp/ichiba/x/y)\n")
        code, text = gate_for("case-e-src")
        results.append(("アフィリエイトURLだけのブロック → 出典に数えず、処置の無い候補として止める", code == 1 and "1件" in text, text[:300]))
        _article(root, "case-e-src", "| 場面 | 目安 |\n|---|---|\n"
                 "| 保存 | 冷暗所に置いてください（[消費者庁](https://www.caa.go.jp/example)） |\n"
                 "| 洗い方 | 手洗いがおすすめです |\n")
        code, text = gate_for("case-e-src")
        results.append(("表は1行ずつ（URLのある行は通り、URLの無い行は止める）",
                        code == 1 and "処置の無い保存・衛生・安全・手入れの助言の候補: 1件" in text, text[:300]))
        with open(fs.ADVICE_DISPOSITIONS_PATH, "rb") as f:
            ledger_after = f.read()
        results.append(("台帳の行は書き換えない（判定の前後で同一）", ledger_before == ledger_after, ""))
        # 4. 新規公開・--revise の両方の公開前チェックに --advice が入り、同じ引数で呼ばれる
        pa = _load("publish-article.py")
        draft = _article(root, "case-e-pub", "冷蔵で保存してください。", category="how-to")
        new_checks = pa.publish_checks(draft)
        revise_checks, _n = pa._revise_checks(draft)
        entry = ("check-fact-source.py", True, ["--advice"])
        results.append(("--advice は新規公開と --revise の両方の公開前チェックにある",
                        entry in new_checks and entry in revise_checks
                        and ("check-fact-source.py", True, ["--revise"]) in revise_checks,
                        "新規=%s / 改修=%s" % (new_checks, revise_checks)))
        for label, checks in (("新規公開", new_checks), ("--revise", revise_checks)):
            args = next(c[2] for c in checks if c == entry)
            original = sys.argv
            buffer = io.StringIO()
            try:
                sys.argv = ["check-fact-source.py", "case-e-pub"] + args
                with contextlib.redirect_stdout(buffer):
                    code = fs.main()
            finally:
                sys.argv = original
            results.append(("%s のチェックの引数で、処置の無い候補のダミー → 終了コード1" % label,
                            code == 1 and "L097" in buffer.getvalue(), buffer.getvalue()[:300]))
        h = fs.advice_candidates(draft)[0]["hash"]
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            record_code = fs.run_advice_record("case-e-pub", h, "not_advice", "テスト用のダミー")
            code = fs.run_advice_gate("case-e-pub")
        results.append(("処置を記録すると同じダミーが通る", record_code == 0 and code == 0, buffer.getvalue()))
    finally:
        fs.DRAFTS_DIR, fs.POSTS_DIR, fs.ADVICE_DISPOSITIONS_PATH = old
        fs._source_fetched_module = real_loader
        sf.LOG_PATH = old_log
    case_e_head(results, root)


def case_e_head(results, root):
    """L096（D-0328）: posts側の対象記事が git の HEAD と違えば --prepare-revise と --revise がどちらも止まる。
    一時ディレクトリに git リポジトリを作って試す（本物の posts は変更しない）。"""
    import contextlib, io, subprocess
    pa = _load("publish-article.py")
    pa.mark_daily_session = lambda: None
    site = os.path.join(root, "head-site")
    posts = os.path.join(site, "src", "content", "posts")
    drafts = os.path.join(root, "head-drafts")
    os.makedirs(drafts, exist_ok=True)
    slug = "case-head"
    article = ("---\ntitle: ダミー\nslug: %s\ncategory: how-to\nstatus: published\nupdated: 2026-01-01\n---\n\n本文です。\n"
               % slug)
    _write(os.path.join(posts, slug + ".md"), article)

    def g(*args):
        return subprocess.run(["git", "-C", site] + list(args), capture_output=True)
    g("init", "-q")
    g("add", "--", "src/content/posts/%s.md" % slug)
    g("-c", "user.name=test", "-c", "user.email=test@example.invalid", "commit", "-q", "-m", "init")
    old = (pa.SITE, pa.POSTS_DIR, pa.DRAFTS_DIR)
    pa.SITE, pa.POSTS_DIR, pa.DRAFTS_DIR = site, posts, drafts

    def run(fn, args):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = fn(args)
        return code, buffer.getvalue()
    try:
        code, text = run(pa._run_prepare_revise, [slug])
        results.append(("posts が HEAD と同じ → --prepare-revise は止めない", code == 0 and "L096" not in text, text[-300:]))
        _write(os.path.join(posts, slug + ".md"), article.replace("本文です。", "posts側を直接書き換えた本文です。"))
        _write(os.path.join(drafts, slug + ".md"), article.replace("本文です。", "下書きで直した本文です。"))
        code, text = run(pa._run_prepare_revise, [slug])
        results.append(("posts が HEAD と違う → --prepare-revise は止まる・戻し方を表示",
                        code == 1 and "L096" in text and "--prepare-revise %s からやり直" % slug in text, text[-400:]))
        code, text = run(pa._run_revise, [slug, "--dry-run"])
        results.append(("posts が HEAD と違う → --revise（--dry-run）も止まる",
                        code == 1 and "L096" in text and "公開前チェック群" not in text, text[-400:]))
        code, text = run(pa._run_revise, [slug])
        with open(os.path.join(posts, slug + ".md"), encoding="utf-8") as f:
            still = "posts側を直接書き換えた" in f.read()
        log = g("log", "--oneline").stdout.decode("utf-8", "replace").strip().splitlines()
        results.append(("posts が HEAD と違う → --revise（本番）も止まり、コピー・commit をしない",
                        code == 1 and "L096" in text and still and len(log) == 1, text[-300:]))
    finally:
        pa.SITE, pa.POSTS_DIR, pa.DRAFTS_DIR = old


def case_b(results):
    pa = _load("publish-article.py")
    today = date(2031, 10, 25)
    peak = date(2031, 12, 25)
    cases = []
    for days, expected in ((20, "ng"), (27, "ng"), (28, "warn"), (35, "warn"), (41, "warn"), (42, "ok"), (50, "ok")):
        day = peak.toordinal() - days
        cases.append((days, expected, date.fromordinal(day)))
    for days, expected, today_d in cases:
        verdict, got_days, _ = pa.judge_publish_timing([(12, 25)], today_d)
        results.append(("山まで%d日 → %s" % (days, expected), verdict == expected and got_days == days,
                        "判定=%s 日数=%s" % (verdict, got_days)))
    verdict, _, _ = pa.judge_publish_timing([], today)
    results.append(("山なし（通年） → skip", verdict == "skip", verdict))
    # 山が複数: 今日以降で最も近い山で判定する
    verdict, days, _ = pa.judge_publish_timing([(11, 23), (12, 25)], date(2031, 11, 1))
    results.append(("山が複数 → 最も近い山（11-23まで22日 → ng）", verdict == "ng" and days == 22, "%s %s" % (verdict, days)))
    # 山を過ぎた直後（当日〜27日後）はNG・28日以上過ぎれば来季の山で判定する
    for since, expected in ((0, "ng"), (10, "ng"), (27, "ng"), (28, "ok"), (60, "ok")):
        day = date.fromordinal(date(2031, 9, 15).toordinal() + since)
        verdict, days, _ = pa.judge_publish_timing([(9, 15)], day)
        results.append(("山を%d日過ぎている → %s" % (since, expected),
                        verdict == expected and (days == -since if expected == "ng" else days > 250),
                        "%s %s" % (verdict, days)))
    ok, lines = pa.check_publish_timing("s-peak", "gift", "2031-12-30", {"s-peak": {"peaks": [(12, 25)], "basis": ""}})
    results.append(("山を過ぎた直後 → NGと「過ぎています」の表示",
                    (not ok) and any("過ぎています" in l for l in lines) and any(pa.TIMING_NG_ACTION in l for l in lines),
                    "\n".join(lines)))
    # check_publish_timing: 台帳の行・category の扱いと表示文言
    calendar = {"s-peak": {"peaks": [(12, 25)], "basis": ""}, "s-generic": {"peaks": [], "basis": ""}}
    ok, lines = pa.check_publish_timing("s-peak", "seasons", "2031-12-05", calendar)
    results.append(("seasons 20日前 → NGと保留の文言", (not ok) and any(pa.TIMING_NG_ACTION in l for l in lines), "\n".join(lines)))
    ok, lines = pa.check_publish_timing("s-peak", "gift", "2031-11-20", calendar)
    results.append(("gift 35日前 → 通す・警告あり", ok and any("【警告】" in l for l in lines), "\n".join(lines)))
    ok, lines = pa.check_publish_timing("s-peak", "gift", "2031-10-25", calendar)
    results.append(("gift 61日前 → 通す・警告なし", ok and not any("【警告】" in l for l in lines), "\n".join(lines)))
    ok, lines = pa.check_publish_timing("s-generic", "gift", "2031-12-24", calendar)
    results.append(("通年の行 → 対象外で通す", ok, "\n".join(lines)))
    ok, lines = pa.check_publish_timing("s-peak", "how-to", "2031-12-24", calendar)
    results.append(("seasons・gift 以外 → 対象外で通す", ok, "\n".join(lines)))
    ok, lines = pa.check_publish_timing("s-none", "gift", "2031-12-24", calendar)
    results.append(("台帳に行なし → 対象外で通す（--require-row が止める）", ok, "\n".join(lines)))


def case_b_dry_run(results):
    """publish-article.py <slug> --dry-run --today の経路で、公開時期の確認が効くことを確かめる（実際の下書きは書き換えない）。"""
    import contextlib, io
    pa = _load("publish-article.py")
    pa.mark_daily_session = lambda: None  # record-lesson のセッションマーカーを作らない
    slug = "kinrou-kansha-no-hi-koucha-petit-gift"  # 台帳の山 11-23 の gift 記事
    if not os.path.isfile(os.path.join(pa.DRAFTS_DIR, slug + ".md")):
        results.append(("B 経路: 下書きがあるため実行できる", False, "output/articles/%s.md が無い" % slug))
        return
    original_argv = sys.argv
    for today, expect_ng in (("2026-11-05", True), ("2026-09-20", False)):
        buffer = io.StringIO()
        try:
            sys.argv = [original_argv[0], slug, "--dry-run", "--today", today]
            with contextlib.redirect_stdout(buffer):
                code = pa._run({"slug": None, "dry_run": False, "failed_check": None})
        finally:
            sys.argv = original_argv
        text = buffer.getvalue()
        if expect_ng:
            ok = code == 1 and "NG  公開時期の確認" in text and pa.TIMING_NG_ACTION in text and "check-advance-pin-today.py" not in text
        else:
            ok = "OK  公開時期の確認（山 11-23 まで64日）" in text
        results.append(("--dry-run --today %s（山 11-23）→ %s" % (today, "NGで中断" if expect_ng else "公開時期は合格"),
                        ok, text.strip()[:500]))


def _pin_text(head, title="ダミーのタイトル", desc="ダミーの説明文です。二文目です。"):
    return (
        "# ピンN: ダミー\n\n- 誘導先URL: https://example.invalid/\n\n"
        "## 画像指示書\n- 型: Q&A形式\n- テキストオーバーレイ: 「%s」「二つ目の文言」（2件）\n\n"
        "## 投稿文\nタイトル: %s\n説明文: %s #紅茶 #ギフト\n- X用説明文: x #紅茶\n" % (head, title, desc))


def case_c(results):
    ps = _load("check-pin-image-style.py")
    cases = [
        ("画像の先頭が「〜まとめました」 → 予告型", _pin_text("選び方をまとめました"), True),
        ("画像の先頭が「〜ご紹介」 → 予告型", _pin_text("選び方のご紹介"), True),
        ("画像の先頭が「〜チェック」 → 予告型", _pin_text("贈る前の3チェック"), True),
        ("画像の先頭が「〜の疑問」 → 予告型", _pin_text("ペアカップの疑問"), True),
        ("投稿文の1文目が「〜解説します。」 → 予告型", _pin_text("答えの文言", desc="選び方を解説します。条件は3つ。"), True),
        ("投稿文の1文目が「〜調べました。」 → 予告型", _pin_text("答えの文言", desc="口コミを調べました。結論は後半。"), True),
        ("投稿文の1文目が「疑問をまとめました。」 → 予告型", _pin_text("答えの文言", desc="選ぶ前の疑問をまとめました。"), True),
        ("投稿文のタイトルが「〜まとめ」 → 予告型", _pin_text("答えの文言", title="冬のギフトまとめ"), True),
        ("結論型（「紅茶は2倍の濃さで淹れる」） → 合格", _pin_text("2倍の濃さで淹れる", desc="氷をたっぷり使うと香りが残ります。"), False),
        ("結論型の1文目に途中の「まとめ」 → 合格", _pin_text("答えの文言", desc="まとめ買いより少量を選ぶのが安心です。"), False),
        ("疑問形「？」は4の判定（このチェックは対象外） → 合格", _pin_text("色違いでもいい？"), False),
    ]
    for description, text, expected in cases:
        got = bool(ps.forecast_hits(text))
        results.append((description, got == expected, "期待=%s 実際=%s %s" % (expected, got, ps.forecast_hits(text))))
    # ファイル単位: ピン369は対象外・ピン370以降は対象
    root = tempfile.mkdtemp(prefix="w43-pin-")
    try:
        old = ps.PINS_DIR
        ps.PINS_DIR = root
        for num, expected in ((369, 0), (370, 1)):
            name = "2031-01-01-pin-%d-dummy-slug-01.md" % num
            _write(os.path.join(root, name), _pin_text("選び方をまとめました"))
            import contextlib, io
            with contextlib.redirect_stdout(io.StringIO()):
                ng = ps.check_head_forecast("dummy-slug")
            results.append(("ピン%d の予告型 → NG %d件" % (num, expected), len(ng) == expected, str(ng)))
            os.remove(os.path.join(root, name))
        ps.PINS_DIR = old
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_f(results, root):
    """L049（D-0329）: 比較表の1列目の項目が H2・H3 見出しと一致する／見出しに含まれるなら、その見出しへのアンカーを要する。
    新規公開はNG・--revise は警告。一時ディレクトリのダミー記事だけを使う（node の github-slugger は本物）。"""
    import contextlib, io
    ac = _load("check-anchor-consistency.py")
    old_dir = ac.DRAFTS_DIR
    ac.DRAFTS_DIR = root

    def run(slug, body, revise=False):
        _article(root, slug, body)
        buffer = io.StringIO()
        original = sys.argv
        try:
            sys.argv = ["check-anchor-consistency.py", slug] + (["--revise"] if revise else [])
            with contextlib.redirect_stdout(buffer):
                code = ac.main()
        finally:
            sys.argv = original
        return code, buffer.getvalue()

    def tmpl(cell1, cell2, heading="ストレート型", level="##"):
        return ("%s 比較\n\n| 種類 | 特徴 |\n|---|---|\n| %s | 軽い |\n| %s | 濃い |\n\n"
                "%s %s\n\n本文。\n\n%s ミルク型\n\n本文。\n" % (level, cell1, cell2, level, heading, level))
    try:
        # 見出しは H2（「## 比較」「## ストレート型」「## ミルク型」）
        body = tmpl("ストレート型", "ミルク型")
        code, text = run("case-f-nolink", body)
        results.append(("項目と同名の見出しがあり、項目にリンクが無い → NG・付けるリンクを表示",
                        code == 1 and "NG（2行" in text and "[ストレート型](#ストレート型)" in text
                        and "[ミルク型](#ミルク型)" in text, text))
        code, text = run("case-f-link", tmpl("[ストレート型](#ストレート型)", "[ミルク型](#ミルク型)"))
        results.append(("項目にその見出しへのリンクを付けると通る", code == 0, text))
        code, text = run("case-f-badid", tmpl("[ストレート型](#ストレート型)", "[ミルク型](#存在しない)"))
        results.append(("リンク先の見出しIDが実在しない → NG", code == 1 and "存在しない見出しID" in text, text))
        code, text = run("case-f-other", tmpl("[ストレート型](#ミルク型)", "[ミルク型](#ミルク型)"))
        results.append(("項目が記事内に実在する別の見出しを指すリンクを持つ → 通る（どの見出しでもよい）", code == 0, text))
        code, text = run("case-f-exact2", tmpl("紅茶", "[ミルク型](#ミルク型)", heading="紅茶"))
        results.append(("2文字の項目が見出しと完全に一致し、リンクが無い → NG",
                        code == 1 and "NG（1行" in text and "[紅茶](#紅茶)" in text, text))
        code, text = run("case-f-exact2-link", tmpl("[紅茶](#紅茶)", "[ミルク型](#ミルク型)", heading="紅茶"))
        results.append(("2文字の項目が見出しと完全に一致し、リンクがある → 通る", code == 0, text))
        code, text = run("case-f-part2", tmpl("1月", "[ミルク型](#ミルク型)", heading="秋（9〜11月）"))
        results.append(("2文字の項目（1月）が見出しの一部（秋（9〜11月））に含まれるだけ → 通る", code == 0, text))
        code, text = run("case-f-part3", tmpl("CTC", "[ミルク型](#ミルク型)", heading="CTCとリーフの違い"))
        results.append(("3文字の項目が見出しに含まれ、リンクが無い → NG",
                        code == 1 and "[CTC](#ctcとリーフの違い)" in text, text))
        code, text = run("case-f-revise", body, revise=True)
        results.append(("--revise ではリンクが無くても警告だけで通す（終了コード0・【警告】の行を出す）",
                        code == 0 and "【警告】" in text and "[ストレート型](#ストレート型)" in text, text))
        code, text = run("case-f-revise-badid", tmpl("[ストレート型](#存在しない)", "[ミルク型](#ミルク型)"), revise=True)
        results.append(("--revise でも存在しないIDは NG のまま", code == 1 and "存在しない見出しID" in text, text))
        code, text = run("case-f-contain", tmpl("ストレート", "ミルク", heading="ストレートティーの淹れ方"))
        results.append(("項目が見出しに含まれる（ストレート ⊂ ストレートティーの淹れ方）でリンク無し → NG",
                        code == 1 and "[ストレート](#ストレートティーの淹れ方)" in text, text))
        code, text = run("case-f-nomatch", tmpl("アッサム", "ウバ"))
        results.append(("項目に一致する見出しが無い → 対象外で通す", code == 0, text))
        code, text = run("case-f-one", tmpl("水", "氷", heading="水出しの手順"))
        results.append(("1文字の項目（水）は見出しに含まれても対象外", code == 0, text))
        code, text = run("case-f-h4", tmpl("ストレート型", "ミルク型", level="####"))
        results.append(("H4 以下の見出しは照合しない", code == 0, text))
        code, text = run("case-f-quick", "早見表です。\n\n| 項目 | 特徴 |\n|---|---|\n| 無関係 | 軽い |\n", revise=True)
        results.append(("既存の「早見表」直前の表は --revise でも NG のまま", code == 1 and "早見表のアンカーリンク: NG" in text, text))
        # publish-article.py: 新規公開は引数なし・--revise は --revise を付けて同じチェックを呼ぶ
        pa = _load("publish-article.py")
        draft = _article(root, "case-f-pub", "本文。")
        new_checks = pa.publish_checks(draft)
        revise_checks, _n = pa._revise_checks(draft)
        results.append(("新規公開は引数なし・--revise は --revise 付きで check-anchor-consistency.py を呼ぶ",
                        ("check-anchor-consistency.py", True, []) in new_checks
                        and ("check-anchor-consistency.py", True, ["--revise"]) in revise_checks,
                        "新規=%s / 改修=%s" % (new_checks, revise_checks)))
    finally:
        ac.DRAFTS_DIR = old_dir


def case_g(results, root):
    """L085（D-0329）: scoring-input.tsv に別の記事（slug）の行が混ざっていれば score-product.py は採点を止める。
    一時ファイルだけを使い、本物の data/scoring-input.tsv には触れない。"""
    import contextlib, io
    sp = _load("score-product.py")
    path = os.path.join(root, "scoring-input.tsv")
    old_path = sp.INPUT_PATH
    sp.INPUT_PATH = path
    row_a = "商品A\t4.5\t30\trakuten\tmajor\t3000\n"
    row_b = "商品B\t4.2\t12\trakuten\tunknown\t2000\n"
    row_c = "商品C\t4.8\t55\trakuten\tmid\t2500\n"

    def run(text):
        _write(path, text)
        out, err = io.StringIO(), io.StringIO()
        stopped = False
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                sp.main()
        except SystemExit as e:
            stopped = bool(e.code)
            err.write(str(e.code))
        return stopped, out.getvalue(), err.getvalue()
    try:
        stopped, text, err = run("# 2026-11-08 article-one\n" + row_a + row_b + row_c)
        results.append(("1つの slug だけ → 採点する・対象記事を表示", (not stopped) and "対象記事: article-one" in text, text + err))
        stopped, text, err = run("# 2026-11-07 article-old\n" + row_a + "# 2026-11-08 article-one\n" + row_b + row_c)
        results.append(("別の slug の行が混ざったダミー → 採点が止まる・両方の slug を表示",
                        stopped and "article-old" in err and "article-one" in err and "順位" not in text, text + err))
        stopped, text, err = run(row_a + row_b)
        results.append(("slug の見出しが無い → 採点が止まる", stopped and "見出し" in err and "順位" not in text, text + err))
        stopped, text, err = run(row_a + "# 2026-11-08 article-one\n" + row_b + row_c)
        results.append(("見出しより前に行がある → 採点が止まる", stopped and "1行目" in err, text + err))
        stopped, text, err = run("# 2026-11-08 article-one\n" + row_a + "# 2026-11-08 article-one\n" + row_b + row_c)
        results.append(("同じ slug の見出しが2回 → 採点する", not stopped, text + err))
        stopped, text, err = run("# 2026-11-03 spode-blue-italian-nyumon（M-5・商品1差し替え）\n# 通常のメモ\n" + row_a + row_b)
        results.append(("slug の後ろの注記・通常のコメント行は無視して採点する",
                        (not stopped) and "対象記事: spode-blue-italian-nyumon" in text, text + err))
    finally:
        sp.INPUT_PATH = old_path


def case_h(results, root):
    """L090: カテゴリEの「初の」は「最初の」「当初の」に当たらず、「日本初」「初の国産」には当たる。
    L049: check-anchor-consistency.py --fix は、見出しが1つに決まる行だけ1列目へアンカーを付ける。
    L049・L123: まとめ・FAQ の見出しは付与先にしない・項目で始まる見出しを優先・商品名の列のヘッダー行にも付ける。
    一時ディレクトリのダミー記事だけを使う（node の github-slugger は本物）。"""
    import contextlib, io
    fs = _load("check-fact-source.py")
    for text, expected in [("最初の一杯", False), ("最初の一袋", False), ("当初の予定", False),
                           ("日本初のブランド", True), ("初の国産", True), ("世界初", True)]:
        results.append(("カテゴリE: 「%s」→ %s" % (text, "検知" if expected else "検知しない"),
                        ("E" in fs.match_categories(text)) == expected, str(fs.match_categories(text))))

    ac = _load("check-anchor-consistency.py")
    old_dir = ac.DRAFTS_DIR
    ac.DRAFTS_DIR = root

    def call(slug, flag=None):
        buffer = io.StringIO()
        original = sys.argv
        try:
            sys.argv = ["check-anchor-consistency.py", slug] + ([flag] if flag else [])
            with contextlib.redirect_stdout(buffer):
                code = ac.main()
        finally:
            sys.argv = original
        with open(os.path.join(root, slug + ".md"), encoding="utf-8", newline="") as f:
            return code, buffer.getvalue(), f.read()

    nl = "\n"
    quick = nl.join([
        "## 早見表", "", "早見表です。", "",
        "| 種類 | 特徴 |", "|---|---|", "| ストレート型 | 軽い |", "| ミルク型 | 濃い |", "| 該当なし | 不明 |", "",
        "## ストレート型", "", "本文。", "", "## ミルク型", "", "本文。", ""])
    try:
        _article(root, "case-h-fix", quick)
        code, text, after = call("case-h-fix", "--fix")
        results.append(("--fix: 見出しと一致する行にアンカーを付け、付けた行を1行ずつ出す",
                        code == 0 and "| [ストレート型](#ストレート型) | 軽い |" in after
                        and "| [ミルク型](#ミルク型) | 濃い |" in after
                        and text.count("アンカー自動付与: ") == 2, text))
        results.append(("--fix: 一致する見出しが無い行（該当なし）は触らない", "| 該当なし | 不明 |" in after, after))
        code, text, _ = call("case-h-fix")
        results.append(("--fix 後も、見出しが無い行は従来どおりNG（1行）",
                        code == 1 and "NG（1行" in text and "該当なし" in text, text))
        _article(root, "case-h-ok", quick.replace("| 該当なし | 不明 |" + nl, ""))
        call("case-h-ok", "--fix")
        code, text, after = call("case-h-ok")
        results.append(("--fix 後、全行に見出しがある早見表はチェックが通る", code == 0, text))
        code, text, after2 = call("case-h-ok", "--fix")
        results.append(("--fix は2回目に何も変えない（冪等）", after2 == after and "対象なし" in text, text))
        _article(root, "case-h-dup", quick.replace("## ミルク型", "## ストレート型"))
        code, text, after = call("case-h-dup", "--fix")
        results.append(("--fix: 同名の見出しが2つある行は直さない",
                        "| ストレート型 | 軽い |" in after and "[ストレート型](#" not in after, after))

        # L123: 行ラベルがまとめ・FAQ の見出しに含まれるだけなら、付けない・要求しない
        label = nl.join([
            "## 比較", "", "| | A商品 |", "|---|---|", "| ベース | 軽い |", "", "## まとめ：ベースと形状で選ぶ", "", "本文。",
            "", "## よくある質問", "", "### Q. ベースとは何ですか？", "", "本文。", ""])
        _article(root, "case-h-label", label)
        code, text, after = call("case-h-label", "--fix")
        results.append(("L123: --fix は行ラベルをまとめ・FAQ の見出しへ付けない",
                        "| ベース | 軽い |" in after and "[ベース](#" not in after, text + after))
        code, text, _ = call("case-h-label")
        results.append(("L123: まとめ・FAQ の見出しに含まれるだけの行ラベルは、リンクが無くても通る", code == 0, text))
        # 表の1列目からまとめ・FAQ の見出しへのリンクは NG（--revise は警告）
        wrong = label.replace("| ベース | 軽い |", "| [ベース](#まとめベースと形状で選ぶ) | 軽い |")
        _article(root, "case-h-wrong", wrong)
        code, text, _ = call("case-h-wrong")
        results.append(("L123: 表の1列目がまとめの見出しを指すリンク → NG・その行を示す",
                        code == 1 and "リンク先" in text and "まとめ：ベースと形状で選ぶ" in text and "ベース →" in text, text))
        code, text, _ = call("case-h-wrong", "--revise")
        results.append(("L123: --revise は同じリンクを警告だけで通す", code == 0 and "【警告】" in text, text))

        # 項目を含む見出しが複数あっても、項目で始まる見出しが1つなら付ける（11-21の型）
        multi = nl.join([
            "## 比較", "", "| 種類 | 特徴 |", "|---|---|", "| グラニュー糖 | 軽い |", "",
            "## グラニュー糖：定番", "", "本文。", "", "## 商品", "", "### 1. 製菓用グラニュー糖 1kg", "", "本文。", ""])
        _article(root, "case-h-multi", multi)
        code, text, after = call("case-h-multi", "--fix")
        results.append(("--fix: 項目を含む見出しが2つでも、項目で始まる見出しが1つならそこへ付ける",
                        "| [グラニュー糖](#グラニュー糖定番) | 軽い |" in after, text + after))
        multi2 = multi.replace("## グラニュー糖：定番", "## グラニュー糖：もう一つ").replace("## 商品", "## グラニュー糖：定番")
        _article(root, "case-h-multi2", multi2)
        code, text, after = call("case-h-multi2", "--fix")
        results.append(("--fix: 項目で始まる見出しが2つなら直さない（NGで止める）",
                        "[グラニュー糖](#" not in after and call("case-h-multi2")[0] == 1, text + after))

        # D-0040・L049: 商品名を列に並べた表のヘッダー行（1列目が空）
        trans = nl.join([
            "## 3点を比べる", "", "| | 商品アルファ（甲社） | 商品ベータ（乙社） |", "|---|---|---|",
            "| 形状 | 茶葉 | ティーバッグ |", "", "## おすすめの2点", "", "### 1. 甲社 アルファ", "", "本文。", "",
            "### 2. 乙社 ベータ", "", "本文。", "", "## まとめ：形状で選ぶ", "", "本文。", ""])
        _article(root, "case-h-trans", trans)
        code, text, _ = call("case-h-trans")
        results.append(("ヘッダー行の商品名にリンクが無い → NG・付けるリンクを示す",
                        code == 1 and "ヘッダー行のアンカー" in text and "(#1-甲社-アルファ)" in text
                        and "(#2-乙社-ベータ)" in text, text))
        code, text, after = call("case-h-trans", "--fix")
        results.append(("--fix: ヘッダー行の列 k を「k. 〜」の見出しへ付ける（行ラベル「形状」は触らない）",
                        "| [商品アルファ（甲社）](#1-甲社-アルファ) | [商品ベータ（乙社）](#2-乙社-ベータ) |" in after
                        and "| 形状 | 茶葉" in after and text.count("アンカー自動付与: ") == 2, text + after))
        code, text, _ = call("case-h-trans")
        results.append(("--fix 後はチェックが通る", code == 0, text))
        code, text, after2 = call("case-h-trans", "--fix")
        results.append(("ヘッダー行の --fix も2回目に何も変えない（冪等）", after2 == after and "対象なし" in text, text))
        code, text, _ = call("case-h-trans", "--revise")
        results.append(("ヘッダー行の商品名にリンクがあれば --revise でも通る", code == 0, text))
        _article(root, "case-h-trans2", trans.replace("### 1. 甲社 アルファ", "### 甲社 アルファ")
                 .replace("### 2. 乙社 ベータ", "### 乙社 ベータ"))
        code, text, _ = call("case-h-trans2")
        results.append(("ヘッダー行にリンクが1つも無く、対応する見出しも決まらない → NG（付けられない行は止める）",
                        code == 1 and "決まりません" in text, text))
        _article(root, "case-h-trans3", trans)
        code, text, _ = call("case-h-trans3", "--revise")
        results.append(("ヘッダー行のリンク漏れは --revise なら警告だけで通す", code == 0 and "【警告】" in text, text))
        _article(root, "case-h-notrans", trans.replace("| | 商品アルファ", "| 項目 | 商品アルファ"))
        code, text, _ = call("case-h-notrans")
        results.append(("ヘッダー行の1列目が空でない表は、ヘッダー行を見ない", code == 0, text))
    finally:
        ac.DRAFTS_DIR = old_dir


def case_i(results, root):
    """D-0331: check-product-links.py の「確認対象」（OK以外かつ直近7日PV20以上）。
    一時ディレクトリのダミーのPVファイルと行だけを使い、台帳・楽天APIには触れない。"""
    import contextlib, io, json
    cpl = _load("check-product-links.py")
    growth = os.path.join(root, "growth-inputs")

    def week_file(week, series, period=("2031-01-01", "2031-01-07")):
        data = {"params": {"period": {"start_date": period[0], "end_date": period[1]}},
                "data": {"series": [{"page_path": p, "screenPageViews": v} for p, v in series]}}
        _write(os.path.join(growth, week, "ga4-page-traffic.json"), json.dumps(data, ensure_ascii=False))

    def row(status, url, slugs):
        return {"状態": status, "商品URL": url, "使用記事": slugs}

    def run(not_ok):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            n = cpl.print_review_targets(not_ok, growth)
        return n, buffer.getvalue()

    n, text = run([row("在庫なし", "https://item.rakuten.co.jp/s/a/", "art-a")])
    results.append(("確認対象: 週のPVファイルが無い → 0件で全件対象外の旨を1行出す",
                    n == 0 and text.startswith("確認対象 0件") and "対象外" in text and text.count("\n") == 1, text))
    week_file("2031-W01", [("/posts/old-art/", 999)])
    week_file("2031-W02", [("/", 50), ("/posts/art-a/", 20), ("/posts/art-b/", 19), ("/posts/art-c/", 120)])
    not_ok = [row("在庫なし", "https://item.rakuten.co.jp/s/a/", "art-a"),
              row("消失疑い", "https://item.rakuten.co.jp/s/b/", "art-b"),
              row("未特定", "https://item.rakuten.co.jp/s/c/", "art-b,art-c"),
              row("在庫なし", "https://item.rakuten.co.jp/s/d/", "art-missing")]
    n, text = run(not_ok)
    results.append(("確認対象: 最新の週（W02）のPVを使い、PV20以上（20ちょうどを含む）だけを出す",
                    n == 2 and "確認対象 2件" in text and "2031-W02" in text and "2031-W01" not in text
                    and "/s/a/" in text and "/s/c/" in text and "/s/b/" not in text and "/s/d/" not in text, text))
    results.append(("確認対象: 複数記事の商品は最大PVの記事で判定し、PVの大きい順に並べる",
                    text.index("/s/c/") < text.index("/s/a/") and "art-c（PV 120）" in text, text))
    results.append(("確認対象: 記事が上位100行に無い（PV不明）行は対象外の件数を出す", "対象外 1件" in text, text))
    n, text = run([row("在庫なし", "https://item.rakuten.co.jp/s/b/", "art-b")])
    results.append(("確認対象: 条件に当たる行が無ければ「確認対象 0件」", n == 0 and text.startswith("確認対象 0件"), text))
    n, text = run([])
    results.append(("確認対象: OK以外が0件でも「確認対象 0件」", n == 0 and text.startswith("確認対象 0件"), text))


def case_j(results):
    """L128: check-product-links.py の identify_item（--item と週次の全件の共通の特定）。
    楽天APIは呼ばず、偽のクライアントで段の順序・400の扱い・呼び出し回数の上限だけを確かめる。"""
    cpl = _load("check-product-links.py")

    class Fake:
        def __init__(self, items_by_code=None, search_hits=None, page_count=99, bad_code=True):
            self.items_by_code = items_by_code or {}
            self.search_hits = search_hits or {}  # (kind, keyword or page) -> [item]
            self.page_count = page_count
            self.bad_code = bad_code
            self.calls = []
            self.last_page_count = 0

        def search(self, kind, **params):
            self.calls.append((kind, params))
            if kind == "itemCode":
                if self.bad_code and params["itemCode"] not in self.items_by_code:
                    raise cpl.ApiError('HTTP 400 {"error":"wrong_parameter"}')
                return self.items_by_code.get(params["itemCode"], [])
            self.last_page_count = self.page_count
            key = params.get("page") if kind == "店舗内検索" else params.get("keyword")
            return self.search_hits.get((kind, key), [])

    def item(shop, path, code):
        return {"itemCode": code, "itemUrl": "https://item.rakuten.co.jp/%s/%s/?rafcid=x" % (shop, path)}

    url = "https://item.rakuten.co.jp/natural-riddim/herbtea-00r3000/"
    target = item("natural-riddim", "herbtea-00r3000", "natural-riddim:10000060")
    other = item("natural-riddim", "herbtea-014", "natural-riddim:10000219")

    f = Fake(search_hits={("id検索", "00r3000"): [target]})
    got, method, errors = cpl.identify_item(f, url, "natural-riddim", "herbtea-00r3000")
    results.append(("特定: itemCode の推測が400でも止まらず、IDから選んだ1語の検索で見つける（エラーに数えない）",
                    got is target and method == "id検索" and errors == [] and f.calls[0][0] == "itemCode"
                    and [c[1].get("keyword") for c in f.calls[1:]] == ["herbtea-00r3000", "00r3000"], f.calls))

    f = Fake(search_hits={("店舗内検索", 2): [other, target]})
    got, method, errors = cpl.identify_item(f, url, "natural-riddim", "herbtea-00r3000")
    results.append(("特定: 店舗の商品一覧（店舗内検索）の2ページ目で見つける", got is target and method == "店舗内検索", f.calls))

    f = Fake(items_by_code={"flower-may:10000544": [item("flower-may", "10000544", "flower-may:10000544")]})
    got, method, _ = cpl.identify_item(f, "https://item.rakuten.co.jp/flower-may/10000544/", "flower-may", "10000544")
    results.append(("特定: 「店舗ID:URL末尾のID」の itemCode の推測が当たれば1回で終わる（code推測）",
                    got is not None and method == "code推測" and len(f.calls) == 1, f.calls))

    f = Fake(page_count=500)
    got, method, errors = cpl.identify_item(f, url, "natural-riddim", "herbtea-00r3000",
                                            name_keywords=["a1", "b2", "c3", "d4", "e5"])
    shop_calls = [c for c in f.calls if c[0] == "店舗内検索"]
    name_calls = [c for c in f.calls if c[0] == "名前検索"]
    results.append(("特定: 見つからないとき、店舗の商品数（500ページ）が多くても呼び出しは固定の上限内（未特定・エラーなし）",
                    got is None and errors == [] and len(shop_calls) == cpl.MAX_SHOP_PAGES
                    and len(name_calls) == cpl.MAX_NAME_SEARCHES and len(f.calls) <= 2 + 2 + cpl.MAX_NAME_SEARCHES + cpl.MAX_SHOP_PAGES,
                    f.calls))

    f = Fake(page_count=1)
    cpl.identify_item(f, url, "natural-riddim", "herbtea-00r3000")
    results.append(("特定: 店舗の総ページ数が1なら店舗内検索は1回で止まる",
                    len([c for c in f.calls if c[0] == "店舗内検索"]) == 1, f.calls))

    token = cpl.id_token_keyword
    results.append(("特定: 検索語の選び方（数字を含む語→長い語→後ろの語。IDと同じなら無し）",
                    token("herbtea-00r3000") == "00r3000" and token("10000544") is None and token("ab-cd") is None
                    and token("10000008-ddd") == "10000008", [token(x) for x in ("herbtea-00r3000", "10000544", "ab-cd", "10000008-ddd")]))


K_BODY = """## よくある質問

**Q. 運転の前に飲んでもよいですか？**
お酒を使った飲み方は、運転の予定がある日は避けてください。

**Q. 缶の保管で気をつけることはありますか？**
開封後の缶は、直射日光を避けて保管してください。[メーカーの案内](https://www.example.go.jp/hokan)に従ってください。

**Q. 抽出時間の目安は？**
3分前後が目安です。
"""
K_UNDISPOSED = "お酒を使った飲み方は、運転の予定がある日は避けてください。"
K_SOURCED = "開封後の缶は、直射日光を避けて保管してください。"
K_UNRELATED = "お酒を飲んだあとは、必ず1時間は運転しないでください。"
K_MATERIAL_UND = "運転の前に飲んでもよいですか？"
K_MATERIAL_SRC = "缶の保管で気をつけることはありますか？"


def _k_pin(overlay="答えの文言", title="ダミーのタイトル", desc="ダミーの説明文です。", x_line="x #紅茶",
           threads="ダミーの問いかけですか？"):
    return ("# ピンN: ダミー\n\n- 誘導先URL: https://example.invalid/\n\n"
            "## 画像指示書\n- 型: Q&A形式\n- テキストオーバーレイ: 「%s」（1件）\n\n"
            "## 投稿文\nタイトル: %s\n説明文: %s #紅茶 #ギフト\n- X用説明文: %s\n- Threads用問いかけ: %s\n"
            % (overlay, title, desc, x_line, threads))


def _git_show(path):
    import subprocess
    site = os.path.dirname(SCRIPT_DIR)
    r = subprocess.run(["git", "-C", site, "show", path], capture_output=True)
    return r.stdout.decode("utf-8").replace("\r\n", "\n") if r.returncode == 0 else None


def case_k(results, root):
    """S-0037 候補B・C と話題の語の追加（2026-11-29）: ピン・X単独投稿の助言を、記事の出典・処置に照合する。"""
    import contextlib, io
    import datetime
    fs = _load("check-fact-source.py")
    ps = _load("check-pin-image-style.py")
    xs = _load("post-x-standalone.py")
    ap = _load("check-advance-pin-today.py")
    xfs = xs.fact()

    def add(label, ok, detail=""):
        results.append((label, bool(ok), str(detail)))

    # --- 話題の語の追加（アルコール・飲酒・お酒・運転・年齢と述語「気をつけ」・ノンアルコールの説明は除く） ---
    cand = fs.is_advice_candidate
    add("話題の語: お酒＋運転＋気をつけて → 候補", cand("お酒を飲む日や運転の予定がある日は、量に気をつけてください。"))
    add("話題の語: 年齢の目安を確かめてから与える → 候補", cand("小さなお子さまには、年齢の目安を確かめてから与えてください。"))
    add("話題の語: 述語「気をつけ」だけで候補になる（保存＋気をつけ）",
        cand("開封後の缶は、湿気に気をつけて保存します。"))
    add("話題の語: アルコールを使わない説明は候補にしない（ノンアルコール）",
        not cand("ノンアルコールのホットワイン風紅茶なので、作りやすいです。"))
    add("話題の語: アルコールを使わない説明は候補にしない（使いません）",
        not cand("この飲み方はアルコールを使わないので、作りやすいです。"))
    add("話題の語: アルコールを含む・を使う助言は候補", cand("アルコールを含むため、飲むときは量に気をつけてください。"))
    add("話題の語: 話題の語なしの淹れ方は候補にしない", not cand("3分蒸らして、カップに注ぎます。"))

    # --- B: ピンの助言の出典チェック ---
    posts_empty = os.path.join(root, "k-posts-empty")
    os.makedirs(posts_empty, exist_ok=True)
    art = _article(root, "k-dummy", K_BODY)
    ps_fs = ps.fs
    pin_problems = lambda content, **kw: ps.pin_advice_problems(content, "k-dummy", art, dispositions=kw.get("disp", {}))
    got = pin_problems(_k_pin(x_line=K_UNDISPOSED))
    add("B: 未処置のブロックに照合できる助言（X用説明文） → NG（未処置）",
        len(got) == 1 and got[0][0] == "X用説明文" and "出典URLも処置の記録もありません" in got[0][2], got)
    got = pin_problems(_k_pin(desc=K_UNRELATED))
    add("B: 記事のどのブロックにも照合できない助言（説明文） → NG", len(got) == 1 and "照合できません" in got[0][2], got)
    got = pin_problems(_k_pin(title=K_SOURCED))
    add("B: 出典URLのあるブロックに照合できる助言（タイトル） → OK", got == [], got)
    h = None
    for info in fs.article_advice_infos(art, "k-dummy", {}):
        if K_UNDISPOSED[:8] in info["text"]:
            h = info["hash"]
    disp = {("k-dummy", h): {"slug": "k-dummy", "hash": h, "disposition": "not_advice", "source_or_reason": "テスト"}}
    got = pin_problems(_k_pin(x_line=K_UNDISPOSED), disp=disp)
    add("B: 処置済み（not_advice）のブロックに照合できる助言 → OK", got == [], got)
    got = pin_problems(_k_pin(overlay=K_UNDISPOSED))
    add("B: 画像の文字の助言も対象", len(got) == 1 and got[0][0] == "画像の文字", got)
    got = pin_problems(_k_pin(threads="お酒を飲んだあとは必ず運転しないでください。"))
    add("B: Threads用問いかけの助言（疑問文でない）も対象", len(got) == 1 and got[0][0] == "Threads用問いかけ", got)
    got = pin_problems(_k_pin(desc="3分蒸らして、カップに注ぎます。", x_line="蒸らしは3分です #紅茶"))
    add("B: 話題の語が無いピンは記事を読まずOK", got == [], got)
    got = pin_problems(_k_pin(desc="運転の前はどうする？"))
    add("B: 疑問文は助言の文に数えない", got == [], got)
    got = ps.pin_advice_problems(_k_pin(x_line=K_UNDISPOSED), "k-dummy", None)
    add("B: 誘導先の記事が見つからず助言らしい文がある → NG", len(got) == 1 and "見つかりません" in got[0][2], got)
    # 開始ピン番号の境界（478 は対象外・479 から対象）
    keep = (ps_fs.DRAFTS_DIR, ps_fs.POSTS_DIR)
    ps_fs.DRAFTS_DIR, ps_fs.POSTS_DIR = root, posts_empty
    try:
        for num, expect in ((478, 0), (479, 1)):
            path = os.path.join(root, "k-pins", "2031-01-01-pin-%d-k-dummy-01.md" % num)
            _write(path, _k_pin(x_line=K_UNDISPOSED))
            with contextlib.redirect_stdout(io.StringIO()):
                ng = ps.check_pin_advice("k-dummy", files=[path], published_first=False, dispositions={})
            add("B: ピン%d の助言 → NG %d件（開始ピン番号 %d）" % (num, expect, ps.ADVICE_FROM_PIN), len(ng) == expect, ng)
    finally:
        ps_fs.DRAFTS_DIR, ps_fs.POSTS_DIR = keep

    # --- C: X単独投稿の助言の出典チェック ---
    xposts = os.path.join(root, "k-xposts")
    _write(os.path.join(xposts, "k-dummy.md"), "---\ntitle: ダミー\nslug: k-dummy\ncategory: how-to\nstatus: published\n---\n\n%s\n" % K_BODY)
    mat = lambda q: "k-dummy ＃よくある質問「%s」" % q
    xp = lambda text, q: xs.advice_problems(text, mat(q), posts_dir=xposts)
    keep_path = xfs.ADVICE_DISPOSITIONS_PATH
    xfs.ADVICE_DISPOSITIONS_PATH = os.path.join(root, "k-no-disposition.tsv")   # 台帳なし＝処置なし
    try:
        got = xp(K_UNDISPOSED, K_MATERIAL_UND)
        add("C: 材料の節の未処置ブロックに照合できる助言 → NG（未処置）", any("出典URLも処置の記録も無い" in p for p in got), got)
        got = xp(K_UNRELATED, K_MATERIAL_UND)
        add("C: どのブロックにも照合できない助言 → NG", any("照合できない" in p for p in got), got)
        got = xp(K_SOURCED, K_MATERIAL_SRC)
        add("C: 材料の節の出典URLのあるブロックに照合できる助言 → OK", got == [], got)
        got = xp(K_SOURCED, K_MATERIAL_UND)
        add("C: 材料の節に無く、同じ記事のほかの出典つきブロックに照合できる助言 → OK（XS-0036の型）", got == [], got)
        got = xp(K_SOURCED, "もう無い質問です")
        add("C: 材料の見出しが今の記事に無い → NG（見出しの指摘）", any("見出し" in p for p in got), got)
        got = xp("3分蒸らして、カップに注ぎます。", K_MATERIAL_SRC)
        add("C: 助言らしい文が無ければ何も見ない", got == [], got)
        got = xs.advice_problems(K_UNDISPOSED, "no-such-slug ＃よくある質問「x」", posts_dir=xposts)
        add("C: 材料の記事が読めない → NG", len(got) == 1 and "読めない" in got[0], got)
        add("C: text_problems は材料を渡さなければ助言を見ない（従来の呼び方）",
            not any("助言の出典" in p for p in xs.text_problems(K_UNDISPOSED)))
        add("C: text_problems は材料を渡すと助言を見る",
            any("助言の出典" in p for p in xs.text_problems(K_UNDISPOSED, mat(K_MATERIAL_UND), posts_dir=xposts)))
    finally:
        xfs.ADVICE_DISPOSITIONS_PATH = keep_path

    # --- 既知の例（過去の版・実際のピン・投稿） ---
    pin411 = [e for e in ps.piv.read_pin_entries(ps.PINS_DIR) if e["num"] == 411]
    art_toji = _git_show("0d4181d:src/content/posts/toji-yuzu-koucha-oyatsu.md")
    if pin411 and art_toji:
        toji = _write_tmp(root, "k-toji", art_toji)
        with open(os.path.join(ps.PINS_DIR, pin411[0]["file"]), encoding="utf-8") as f:
            content = f.read()
        got = ps.pin_advice_problems(content, "toji-yuzu-koucha-oyatsu", toji, dispositions={})
        add("既知: ピン411 × toji-yuzu-koucha-oyatsu（0d4181d） → NG", len(got) >= 1, got)
    else:
        add("既知: ピン411 × toji-yuzu-koucha-oyatsu（0d4181d） → NG", False, "ピン411のmdまたは 0d4181d の記事が読めない")
    by_id = {}
    for path in xs.all_x_post_files():
        for item in xs.parse_x_posts(path):
            by_id[item["id"]] = item
    art_chaba = _git_show("11c9a35:src/content/posts/chaba-hokan-natsu.md")
    if "XS-0025" in by_id and art_chaba:
        old_posts = os.path.join(root, "k-old-posts")
        _write(os.path.join(old_posts, "chaba-hokan-natsu.md"), art_chaba)
        item = by_id["XS-0025"]
        got = xs.advice_problems(item["text"], item["material"], posts_dir=old_posts)
        add("既知: XS-0025 × chaba-hokan-natsu（11c9a35） → NG", len(got) >= 1, got)
    else:
        add("既知: XS-0025 × chaba-hokan-natsu（11c9a35） → NG", False, "XS-0025 または 11c9a35 の記事が読めない")
    for xid, expect_ng in (("XS-0008", True), ("XS-0036", False)):
        if xid not in by_id:
            add("既知: %s" % xid, False, "output/x-posts/ に無い")
            continue
        got = xs.advice_problems(by_id[xid]["text"], by_id[xid]["material"])
        add("既知: %s（現行の記事）→ %s" % (xid, "NG" if expect_ng else "OK"), bool(got) == expect_ng, got)
    art_ru = _git_show("2721eb9:src/content/posts/russian-tea-jam-nomikata.md")
    if art_ru:
        ru = _write_tmp(root, "k-russian", art_ru)
        hit = [c for c in fs.advice_candidates(ru) if "ウォッカ" in c["text"] and "運転" in c["text"]]
        add("既知: russian-tea-jam-nomikata（2721eb9）の69行目前後の助言 → --advice の候補", len(hit) == 1, hit)
    else:
        add("既知: russian-tea-jam-nomikata（2721eb9）の69行目前後の助言 → --advice の候補", False, "2721eb9 の記事が読めない")

    # --- 送信側だけのカフェインの条件と「しょうが」（D-0357） ---
    juken = "juken-sashiire-koucha-caffeine-less"
    xs48 = by_id.get("XS-0048")
    before = _git_show("49f95b9^:src/content/posts/%s.md" % juken)
    after = _git_show("49f95b9:src/content/posts/%s.md" % juken)
    if xs48 and before and after:
        keep_path = xfs.ADVICE_DISPOSITIONS_PATH
        xfs.ADVICE_DISPOSITIONS_PATH = os.path.join(root, "k-no-disposition.tsv")
        try:
            for label, body, expect_ng in (("出典を付ける前の版", before, True), ("出典を付けた版", after, False)):
                posts = os.path.join(root, "k-juken-%s" % ("before" if expect_ng else "after"))
                _write(os.path.join(posts, "%s.md" % juken), body)
                got = xs.advice_problems(xs48["text"], xs48["material"], posts_dir=posts)
                add("送信側: XS-0048 × juken記事の%s → %s" % (label, "NG" if expect_ng else "OK"),
                    bool(got) == expect_ng, got)
        finally:
            xfs.ADVICE_DISPOSITIONS_PATH = keep_path
    else:
        add("送信側: XS-0048 × juken記事の前後の版", False, "XS-0048 または 49f95b9 の記事が読めない")
    black = "カフェインを控えるなら黒豆ルイボス"
    block = "夜にカフェインを控えるなら、黒豆ルイボスという選び方があります。"
    plain_art = _article(root, "k-caf", block + "\n")
    src_art = _article(root, "k-caf-src", block + "（出典：[公的機関](https://example.go.jp/caffeine)）\n")
    add("送信側: 記事側の候補にはしない（ADVICE_TOPIC に足していない）",
        not fs.is_advice_candidate("カフェインが気になる人は、夜は控えると安心です。"))
    content = _k_pin(overlay=black)
    got = ps.pin_advice_problems(content, "k-caf", plain_art, dispositions={}, caffeine=True)
    add("送信側: 記事側で候補でないブロックでも、出典が無ければNG", len(got) == 1 and "出典URLも処置の記録もありません" in got[0][2], got)
    got = ps.pin_advice_problems(content, "k-caf-src", src_art, dispositions={}, caffeine=True)
    add("送信側: ブロックに出典があればOK", got == [], got)
    info = fs.article_advice_infos(plain_art, "k-caf", {})[0]
    disp = {("k-caf", info["hash"]): {"disposition": "not_advice", "source_or_reason": "テスト"}}
    got = ps.pin_advice_problems(content, "k-caf", plain_art, dispositions=disp, caffeine=True)
    add("送信側: ブロックが処置済みならOK", got == [], got)
    keep = (ps_fs.DRAFTS_DIR, ps_fs.POSTS_DIR)
    ps_fs.DRAFTS_DIR, ps_fs.POSTS_DIR = root, posts_empty
    try:
        for num, expect in ((562, 0), (563, 1)):
            path = os.path.join(root, "k-pins", "2031-01-01-pin-%d-k-caf-01.md" % num)
            _write(path, content)
            with contextlib.redirect_stdout(io.StringIO()):
                ng = ps.check_pin_advice("k-caf", files=[path], published_first=False, dispositions={})
            add("送信側: ピン%d のカフェインの注意 → NG %d件（開始ピン番号 %d）" % (num, expect, ps.ADVICE_CAFFEINE_FROM_PIN),
                len(ng) == expect, ng)
    finally:
        ps_fs.DRAFTS_DIR, ps_fs.POSTS_DIR = keep
    strict = lambda text: [s for _l, s, must in fs.send_advice_sentences([("本文", text)]) if must]
    add("送信側: カフェインの語と摂取の注意の語が同じ文 → 対象", strict("夜はデカフェ。") == ["夜はデカフェ。"], strict("夜はデカフェ。"))
    add("送信側: 片方だけの文・2文に分かれた文・疑問文は対象にしない",
        strict("デカフェの紅茶です。夜に飲みます。カフェインは夜も大丈夫？") == [],
        strict("デカフェの紅茶です。夜に飲みます。カフェインは夜も大丈夫？"))
    ginger = "豆まきのあとはしょうが紅茶"
    fields = [("画像の文字", ginger), ("説明文", "保存の話。")]
    add("述語「しょう」: 「しょうが紅茶」の文は当たらない",
        fs.ADVICE_PREDICATE.search(ginger) is None and fs.advice_like_sentences(fields) == []
        and fs.send_advice_sentences(fields) == [], fs.send_advice_sentences(fields))
    add("述語「しょう」: 「でしょう」「でしょうが」「ましょう」は当たる",
        all(fs.ADVICE_PREDICATE.search(t) for t in ("便利でしょう。", "便利でしょうが、", "確かめましょう。")))

    # --- 過去の日の保護（check-advance-pin-today.py の judge は、対象日が今日のときだけ助言のチェックを入れる） ---
    seen = []
    keep_v, keep_i = ap.verify_pin, ap.pin_images
    ap.verify_pin = lambda pin, posts, out, advice_check=True: seen.append(advice_check) or []
    ap.pin_images = lambda num: ["dummy.jpg"]
    try:
        today = ap.today_jst()
        for target, expect in ((today, True), (today - datetime.timedelta(days=3), False)):
            seen.clear()
            pin = {"num": 9999, "advance_date": target.isoformat(), "slug": "k-dummy", "file": "dummy.md"}
            line = ap.judge(target, {}, {}, [pin], {9999})
            add("過去の日の保護: 対象日が%sのとき助言のチェックは%s" % ("今日" if expect else "過去", "入る" if expect else "外れる"),
                seen == [expect] and line.startswith(ap.MARK_DONE), (seen, line))
    finally:
        ap.verify_pin, ap.pin_images = keep_v, keep_i


def case_l(results, root):
    """薬剤を勧める投稿文の注意書き（L154）: X・Threads の投稿文に漂白剤類があり、表示・説明書の注意が無ければNG。"""
    import contextlib, io
    fs = _load("check-fact-source.py")
    ps = _load("check-pin-image-style.py")
    xs = _load("post-x-standalone.py")

    def add(label, ok, detail=""):
        results.append((label, bool(ok), str(detail)))

    # ピン509が実際に送った1文目（リンクなしの回）
    sent = "装飾のないものなら、磁器は酸素系漂白剤、ガラスは薄めた家庭用漂白剤。 #紅茶"
    add("L: ピン509由来の投稿文 → NG（漂白）", fs.chemical_caution_hits(sent) == ["漂白"], fs.chemical_caution_hits(sent))
    fixed = sent.replace("家庭用漂白剤。", "家庭用漂白剤を、製品の表示どおりに。")
    add("L: 「製品の表示どおりに」を足した文 → OK", fs.chemical_caution_hits(fixed) == [], fs.chemical_caution_hits(fixed))
    for text in ("金彩のあるカップに漂白剤は使わないでください。", "塩素系の漂白剤は避けます。",
                 "金彩のある器には漂白剤を使わず、中性洗剤で洗います。",
                 "金彩・銀彩のカップは、酸素系漂白剤を使うと変色・劣化の原因になることがあります。",
                 "無漂白の紙のティーバッグです。"):
        add("L: 使わないことを勧めるだけ・薬剤でない文 → OK「%s」" % text,
            fs.chemical_caution_hits(text) == [], fs.chemical_caution_hits(text))
    for text, word in (("塩素系は避け、酸素系漂白剤を使います。", "漂白"), ("ハイターでつけ置きすると落ちます。", "ハイター"),
                       ("漂白剤を使わないと落ちない茶渋があります。", "漂白"), ("過炭酸ナトリウムでつけ置き。", "過炭酸")):
        add("L: 使用を勧める文 → NG「%s」" % text, word in fs.chemical_caution_hits(text), fs.chemical_caution_hits(text))
    plain = "ポットの茶渋は、中性洗剤で洗ってよくすすぎます。 #紅茶"
    add("L: 薬剤の語が無い文 → OK", fs.chemical_caution_hits(plain) == [], fs.chemical_caution_hits(plain))

    # ピンmd → 実際に送る投稿文 → 判定（開始ピン番号の境界）
    pins = os.path.join(root, "l-pins")
    pin_md = lambda desc: ("# ピンN: ダミー\n\n- 誘導先URL: https://kohaku-jikan.com/posts/l-dummy/\n\n"
                           "## 投稿文\nタイトル: ダミー\n説明文: %s #紅茶\n- X用説明文: ダミーです。 #紅茶\n"
                           "- Threads用問いかけ: お使いのポットはどれですか？\n" % desc)
    _write(os.path.join(pins, "2031-01-01-pin-500-l-dummy-01.md"), pin_md("ダミーの説明文です。"))
    # 2文目の「表示」は、リンクなしの回では送られないので注意に数えない
    later = "磁器は酸素系漂白剤。ステンレスは材質の表示を確かめます。"
    for num, start, expect in ((541, None, 0), (542, None, 2), (503, 503, 2), (503, 504, 0)):
        path = os.path.join(pins, "2031-01-01-pin-%d-l-dummy-03.md" % num)
        _write(path, pin_md(later))
        with contextlib.redirect_stdout(io.StringIO()):
            ng = ps.check_pin_chemical([path], "6", start=start)
        add("L: ピン%d・開始番号%d → NG %d件" % (num, start or ps.CHEM_FROM_PIN, expect), len(ng) == expect, ng)

    add("L: X単独投稿（text_problems）の注意なし → NG",
        any("薬剤の注意書き" in p for p in xs.text_problems(sent)), xs.text_problems(sent))
    add("L: X単独投稿（text_problems）の注意あり → 薬剤の指摘なし",
        not any("薬剤の注意書き" in p for p in xs.text_problems(fixed)), xs.text_problems(fixed))


def case_m(results):
    """太字の記号の残り（D-0365）: 変換は render-markdown.mjs（astro.config.mjs の設定）を本当に動かす。"""
    cap = _load("check-article-portability.py")
    front = "title: ダミー\ndescription: ダミーです。"
    cases = [
        ("かっこに接する太字 → 通す", "必要なのは**「香り」「渋み」**の2つです。", True),
        ("句点で終わる太字 → 通す", "**先に器を温めます。**これだけで変わります。", True),
        ("かっこの間の太字（範囲が入れ替わらない） → 通す", "**甲（A）**と**乙（B）**を比べます。", True),
        ("ふつうの太字 → 通す", "香りは **産地** で変わります。", True),
        ("太字にならず素通しの記号が無い本文 → 通す", "太字の無い本文です。", True),
        ("コードの中の ** → 通す", "`**太字**` と書きます。\n\n```\n**そのまま**\n```\n", True),
        ("閉じ忘れ → NG", "香りは**産地で変わります。", False),
        ("内側に空白 → NG", "香りは** 産地 **で変わります。", False),
        ("表の中の閉じ忘れ → NG", "| 項目 | 目安 |\n|---|---|\n| **量 | 3g |\n", False),
        ("画像の説明の中の ** → NG", "![\\*\\*湯\\*\\*の写真](/images/x/a.webp)", False),
    ]
    rendered, error = cap.render_bodies({str(i): body for i, (_n, body, _ok) in enumerate(cases)})
    results.append(("M: 本文をサイトと同じ設定で変換できる", rendered is not None, error))
    for i, (name, body, expected) in enumerate(cases):
        ok, detail = cap.check_leftover_bold(front, body, (rendered or {}).get(str(i), "** 変換できない"))
        results.append(("M: " + name, ok is expected, detail))
    bold = (rendered or {}).get("2", "")
    results.append(("M: 太字の範囲が原稿どおり", "<strong>甲（A）</strong>と<strong>乙（B）</strong>" in bold, bold))
    for key in ("title", "description"):
        ok, detail = cap.check_leftover_bold(front.replace(key + ": ", key + ": **強調**"), "本文です。", "<p>本文です。</p>")
        results.append(("M: %s に ** → NG" % key, not ok and key in detail, detail))
    cap.RENDER_SCRIPT = os.path.join(SCRIPT_DIR, "no-such-file.mjs")
    ok, detail = cap.check_leftover_bold(front, "本文です。")
    results.append(("M: 変換を実行できない → NG（黙って通さない）", not ok and "変換にかけられません" in detail, detail))


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    root = tempfile.mkdtemp(prefix="w43-art-")
    results = []
    try:
        case_a(results, root)
        case_b(results)
        case_b_dry_run(results)
        case_c(results)
        case_e(results, root)
        case_f(results, root)
        case_g(results, root)
        case_h(results, root)
        case_i(results, root)
        case_j(results)
        case_k(results, root)
        case_l(results, root)
        case_m(results)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    failed = 0
    for description, ok, detail in results:
        print("%s %s" % ("OK  " if ok else "NG  ", description))
        if not ok:
            failed += 1
            print("      " + detail.replace("\n", "\n      "))
    print()
    print("結果: %d件中 %d件合格" % (len(results), len(results) - failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
