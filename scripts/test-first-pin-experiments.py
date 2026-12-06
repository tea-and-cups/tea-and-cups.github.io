# -*- coding: utf-8 -*-
r"""「記事の1件目」の実験2件（D-0343）の再発防止テスト。

  実験A（EX-0010）… リンク付きのX・Threadsの本文の冒頭1文を疑問文にする。定数 POST_QUESTION_LEAD_*（check-x-post-length.py）。
  実験B（EX-0011）… 1件目の画像の最初の文言とタイトル1行目を問いかけ型にする。定数 HEAD_QUESTION_EXPERIMENT_*（make-image-prompt.py）。

本物のピン・台帳には触れない。ダミーのピンmdはシステムの一時ディレクトリへ作り、終了時に必ず消す
（消えたことも確かめる）。Buffer・Pinterest・外部APIは呼ばない（本文の組み立てと検査の関数をそのまま呼ぶ）。
範囲の判定は定数から読む（テスト側に 503 を直書きしない）ため、開始ピンを動かしても通る。

確かめること:
  A1 範囲内（1件目・リンク付き）のThreadsの本文が問いかけで始まり、Xの本文が疑問文で始まる
  A2 範囲外・2件目以降の本文は従来の並び／切り替えを False にすると範囲内も従来の並びに戻る
  A3 検査 f: 範囲内で冒頭1文が疑問文でないX用説明文・Threads用問いかけはNG／範囲外・2件目・切り替えオフには当たらない
  B1 検査（GD-0036）: 範囲内の1件目の疑問形の先頭文言は通る／2件目以降・範囲外の疑問形は止まる／切り替えオフで範囲内の1件目も止まる
  B2 生成側: 範囲内の1件目のQ&A型は「最初の文言は問いかけ」の指示になり、範囲外・2件目は従来の指示のまま

使い方:
  python site/scripts/test-first-pin-experiments.py
"""

import contextlib
import importlib.util
import io
import os
import shutil
import sys
import tempfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
FAILED = []


def _load(file_name):
    spec = importlib.util.spec_from_file_location(
        file_name[:-3].replace("-", "_") + "_t", os.path.join(SCRIPT_DIR, file_name))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check(label, ok, detail=""):
    print("  [%s] %s%s" % ("OK" if ok else "NG", label, ("  -> " + detail) if detail and not ok else ""))
    if not ok:
        FAILED.append(label)


def _pin_md(root, num, slug, branch, head, x_line, threads_line, title="ダミーのタイトル"):
    name = "2031-05-05-pin-%d-%s-%02d.md" % (num, slug, branch)
    os.makedirs(os.path.join(root, "pins"), exist_ok=True)
    with open(os.path.join(root, "pins", name), "w", encoding="utf-8", newline="\n") as f:
        f.write(
            "# ピン%d: ダミー（誘導先: ダミー記事）\n\n"
            "- ステータス: 画像生成済み（ダミー）\n"
            "- 誘導先URL: https://kohaku-jikan.com/posts/%s/?utm_source=pinterest&utm_medium=social"
            "&utm_campaign=%s&utm_content=pin%d\n"
            "ボード: 紅茶ギフト・贈り物\n\n"
            "## 画像指示書\n- 型: Q&A形式\n- 記事連番: 1\n"
            "- テキストオーバーレイ: 「%s」「二つ目の文言」（2件）\n\n"
            "## 投稿文\nタイトル: %s\n"
            "説明文: ダミーの説明文です。二文目です。 #紅茶 #ギフト\n"
            "- X用説明文: %s\n"
            "- Threads用問いかけ: %s\n" % (num, slug, slug, num, head, title, x_line, threads_line))
    return name


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    mip = _load("make-image-prompt.py")
    cps = _load("check-pin-image-style.py")
    ppb = _load("post-pins-to-buffer.py")
    xcheck = ppb._load_check_x_post_length()   # 本文の組み立てと検査は同じインスタンスの定数を読む

    from_pin = xcheck.POST_QUESTION_LEAD_FROM_PIN
    in_pin, in_pin2, out_pin = from_pin + 100, from_pin + 101, from_pin - 100   # 範囲内の1件目・2件目／範囲外
    root = tempfile.mkdtemp(prefix="test-first-pin-exp-")
    try:
        print("=== A1・A2. 本文の組み立て（post-pins-to-buffer.py の build_text） ===")
        fields = {
            "description": "ダミーの説明文です。二文目です。 #紅茶 #ギフト #器選び #お茶",
            "guide_url": "https://kohaku-jikan.com/posts/zz-exp/?utm_source=pinterest&utm_medium=social&utm_campaign=zz-exp&utm_content=pin%d" % in_pin,
            "x_description": "ダミーの記事は何で選ぶと決めやすい？ 対象は判断軸で見比べます。 #紅茶",
            "x_reason": None, "threads_question": "ダミーの記事は何で選ぶと決めやすいですか？",
            "threads_reason": None, "first_pin": in_pin,
        }
        legacy = "ダミーの説明文です。二文目です。\n#紅茶 #ギフト #器選び\n\nダミーの記事は何で選ぶと決めやすいですか？\n"
        xtext, _ = ppb.build_text(in_pin, fields, "twitter")
        ttext, turl = ppb.build_text(in_pin, fields, "threads")
        check("A1 範囲内（1件目）のXの本文の冒頭1文が疑問文", xcheck.first_sentence_is_question(xtext), xtext)
        check("A1 範囲内（1件目）のThreadsの本文の冒頭1文が疑問文", xcheck.first_sentence_is_question(ttext), ttext)
        check("A1 Threadsの本文は 問いかけ→空行→説明文→タグ→空行→URL の順",
              ttext == "ダミーの記事は何で選ぶと決めやすいですか？\n\nダミーの説明文です。二文目です。\n#紅茶 #ギフト #器選び\n\n" + turl, ttext)
        out_fields = dict(fields, first_pin=out_pin)
        otext, ourl = ppb.build_text(out_pin, out_fields, "threads")
        check("A2 範囲外の1件目のThreadsの本文は従来の並び", otext == legacy + ourl, otext)
        second_text, second_url = ppb.build_text(in_pin2, dict(fields, first_pin=in_pin), "threads")
        check("A2 範囲内の2件目（リンクなしの回）は従来どおりURLなし", second_url is None and "kohaku-jikan" not in second_text, second_text)
        xout, _ = ppb.build_text(out_pin, out_fields, "twitter")
        check("A2 範囲外のXの本文は X用説明文＋URL のまま", xout.startswith(fields["x_description"] + "\n"), xout)
        xcheck.POST_QUESTION_LEAD_AUTO = False
        off_text, off_url = ppb.build_text(in_pin, fields, "threads")
        check("A2 切り替えを False にすると範囲内も従来の並びに戻る", off_text == legacy + off_url, off_text)
        xcheck.POST_QUESTION_LEAD_AUTO = True

        print("=== A3. 検査 f（check-x-post-length.py） ===")
        xcheck.PINS_DIR = os.path.join(root, "pins")
        good_x = "ダミーの記事は何で選ぶと決めやすい？ 対象は判断軸で見比べます。 #紅茶"
        bad_x = "ダミーの記事は判断軸で見比べると決めやすくなります。 #紅茶"
        good_t = "ダミーの記事は何で選ぶと決めやすいですか？"
        bad_t = "ダミーの記事は判断軸で選びますか。"
        names = {
            "in_ok": _pin_md(root, in_pin, "zz-a", 1, "答え", good_x, good_t),
            "in_bad_x": _pin_md(root, in_pin + 10, "zz-b", 1, "答え", bad_x, good_t),
            "in_bad_t": _pin_md(root, in_pin + 20, "zz-c", 1, "答え", good_x, bad_t),
            "second_bad": _pin_md(root, in_pin2, "zz-a", 2, "答え", bad_x, bad_t),
            "out_bad": _pin_md(root, out_pin, "zz-d", 1, "答え", bad_x, good_t),
        }

        def verdict(name):
            lines = []
            return xcheck.check_file(name, lines.append), lines

        ok, _ = verdict(names["in_ok"])
        check("A3 範囲内で冒頭が疑問文のX・Threadsは通る", ok)
        ok, lines = verdict(names["in_bad_x"])
        check("A3 範囲内で冒頭1文が疑問文でないX用説明文は止まる", not ok and any("X用説明文の冒頭1文" in l for l in lines), "\n".join(lines))
        ok, lines = verdict(names["in_bad_t"])
        check("A3 範囲内で疑問文でないThreads用問いかけは止まる", not ok and any("Threads用問いかけが疑問文ではありません" in l for l in lines), "\n".join(lines))
        ok, _ = verdict(names["second_bad"])
        check("A3 範囲内の2件目には当たらない", ok)
        ok, _ = verdict(names["out_bad"])
        check("A3 範囲外には当たらない", ok)
        xcheck.POST_QUESTION_LEAD_AUTO = False
        ok, _ = verdict(names["in_bad_x"])
        check("A3 切り替えを False にすると範囲内にも当たらない", ok)
        xcheck.POST_QUESTION_LEAD_AUTO = True

        print("=== B1. 疑問形の検査（check-pin-image-style.py・GD-0036） ===")
        question_head = "ダミーの記事は何で選ぶ？"
        b_first = _pin_md(root, in_pin + 30, "zz-e", 1, question_head, good_x, good_t, title="ダミーの記事は何で選ぶ？")
        b_second = _pin_md(root, in_pin + 31, "zz-e", 2, question_head, good_x, good_t)
        b_out = _pin_md(root, out_pin + 1, "zz-f", 1, question_head, good_x, good_t)
        b_plain = _pin_md(root, in_pin + 32, "zz-g", 1, "答えの文言", good_x, good_t)

        def head_ng(name):
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                result = cps.check_head_question(None, files=[os.path.join(root, "pins", name)])
            return result, buffer.getvalue()

        result, text = head_ng(b_first)
        check("B1 範囲内の1件目の疑問形の先頭文言は通る", result == [] and "実験B" in text, text)
        result, _ = head_ng(b_second)
        check("B1 範囲内の2件目以降の疑問形は止まる", len(result) == 1)
        result, _ = head_ng(b_out)
        check("B1 範囲外の疑問形は止まる", len(result) == 1)
        result, _ = head_ng(b_plain)
        check("B1 答えの言い切りは従来どおり通る", result == [])
        cps._load_make_image_prompt().HEAD_QUESTION_EXPERIMENT_AUTO = False
        result, _ = head_ng(b_first)
        check("B1 切り替えを False にすると範囲内の1件目も止まる", len(result) == 1)
        cps._load_make_image_prompt().HEAD_QUESTION_EXPERIMENT_AUTO = True

        print("=== B2. 生成側（make-image-prompt.py） ===")
        row = {"angle": "正面", "framing": "引き", "text_position": "上部", "background": "窓辺"}
        texts = [question_head, "答えの文言"]
        first_body = mip.build_pin_prompt(row, "Q&A形式", texts, question_first=True)
        plain_body = mip.build_pin_prompt(row, "Q&A形式", texts, question_first=False)
        check("B2 範囲内の1件目のQ&A型は最初の文言を問いかけにする指示", "問いかけ（文末は「？」）" in first_body and "言い切り" not in first_body, first_body)
        check("B2 2件目以降・範囲外のQ&A型は従来どおり答えの言い切りの指示", "答えの言い切り" in plain_body and "問いかけ（文末は「？」）" not in plain_body)
        photo = mip.build_pin_prompt(row, "写真ヒーロー", texts, question_first=True)
        check("B2 Q&A型以外の指示は変わらない", mip.TYPE_GUIDANCE["写真ヒーロー"] in photo)
        pins_dir = os.path.join(root, "pins")
        check("B2 4枚モードの pin1 は、次に作られるピン番号が範囲内なら1件目の実験の対象",
              mip.first_slot_question_experiment("zz-new", "pin1", pins_dir=pins_dir))
        check("B2 pin2 は対象外", not mip.first_slot_question_experiment("zz-new", "pin2", pins_dir=pins_dir))
        check("B2 既にある -01 のピン番号を優先する（範囲外なら対象外）",
              mip.new_article_first_pin_number("zz-f", pins_dir) == out_pin + 1
              and not mip.first_slot_question_experiment("zz-f", "pin1", pins_dir=pins_dir))
        mip.HEAD_QUESTION_EXPERIMENT_AUTO = False
        check("B2 切り替えを False にすると4枚モードの1件目も対象外",
              not mip.first_slot_question_experiment("zz-new", "pin1", pins_dir=pins_dir))
        mip.HEAD_QUESTION_EXPERIMENT_AUTO = True
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("=== 後始末 ===")
    check("ダミーのピンmd（一時ディレクトリ）が消えた", not os.path.exists(root))
    leaked = [n for n in os.listdir(os.path.join(os.path.dirname(os.path.dirname(SCRIPT_DIR)), "output", "pins"))
              if "-zz-" in n]
    check("本物の output/pins/ にダミーが残っていない", not leaked, "・".join(leaked))
    if FAILED:
        print("\nTEST_NG（%d件）: %s" % (len(FAILED), " / ".join(FAILED)))
        return 1
    print("\nTEST_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
