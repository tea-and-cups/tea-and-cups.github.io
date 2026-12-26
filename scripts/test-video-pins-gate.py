# -*- coding: utf-8 -*-
r"""post-video-pins.py の機械QA のゲートと、Pinterest の1日の上限の合算のテスト（D-0302）。

本物の台帳・Pinterest API には触れない。一時ディレクトリにダミーの mp4・qa.json・動画md・台帳を作り、
画像ピンの台帳（post-pins-to-pinterest.py の LEDGER_PATH）も一時ファイルへ差し替える。
動画md は video-1.md（2026-10-27 時点）を動画2に書き換えた、このファイル内の固定の写し（BASE_MD_TEXT）。
本物の output/videos/・output/pins/ は読まない（実データに依存して不合格になった 2026-11-29 の反省。
check_hold の読む場所と画像ピンの置き場は、実行中ずっと空の一時フォルダへ向ける。動画3相当のケースは実在しない番号 NO_SUCH_N=9）。
ffprobe・ボード・GET /v5/pins・誘導先URLの確認はダミーに差し替える。一時ディレクトリは終了時に必ず消す。

確かめること:
  1. 動画2以降の check_review: qa.json が無い・gate に不合格・passed が不合格・qa.json の mp4_sha256 が現物と違う・
     審査行の sha256 が現物と違う・審査行に sha256 が無い・「- 機械QA:」行が無い／qa.json 1つの形でない、のどれでも止まる。
     審査行・qa.json・現物の3つが一致するときだけ通る
  2. 動画1は対象外（本物の動画1の md と mp4 で、qa.json を見ずに通る）
  3. 止まったときの終了の仕方は既存の審査不合格と同じ（--dry-run --md で実行して終了コード1・[NG] の行）
  4. 1日の上限: count_today_posted は画像ピン（投稿日: 行）と動画ピン（台帳の作成日）を足す。
     画像ピン側の既定の数え方（引数なし）にも動画ピンが入る。当日に動画ピンが無ければ画像ピンだけの件数と同じ。
     当日の合計＋この1本が50を超えれば、GET /v5/pins の照合の前で保留（失敗に数えない）。ちょうど50なら進む
  5. 投稿しないテストの保留（D-0308）: 動画md の保留の行・build.json の mode=test（行を手で消しても）・mode=dropped で止まり、
     release の形（行なし・mode=released）なら mp4・qa.json・審査行をそのままで通る。引数なしの一括（main）でも投稿の前で止まる
     （output/videos/ は一時ディレクトリに差し替え、ffprobe はダミー）

使い方: python site/scripts/test-video-pins-gate.py
終了コード: 全件合格で0、1件でも不合格で1
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))
DAY = "2026-10-28"
NO_SUCH_N = 9   # 実在しない動画番号（本物の output/videos/video-N/ を引かないための番号）

# --- 固定の写し（実データを読まないための固定フィクスチャ） ---
# 動画1のmd（output/videos/iifuufu-no-hi-pair-cup-erabikata/video-1.md・2026-10-27 審査時点）の写し。本物は読まない。
BASE_MD_TEXT = """# 動画1: ペアカップを選ぶ鍵（誘導先: いい夫婦の日に贈り合うペアカップの選び方）

- 動画ファイル: output/videos/iifuufu-no-hi-pair-cup-erabikata/video-1.mp4
- 元の試作: output/videos/_trial-2026-10/planA-full-v2/final-H2b/iifuufu-no-hi-pair-cup-erabikata-planA-H2b.mp4（写しただけ・試作フォルダは変えない）
- 誘導先URL: https://kohaku-jikan.com/posts/iifuufu-no-hi-pair-cup-erabikata/?utm_source=pinterest&utm_medium=social&utm_campaign=iifuufu-no-hi-pair-cup-erabikata&utm_content=video1
ボード: 紅茶ギフト・贈り物
- cover_image_key_frame_time: 0
- 投稿先: Pinterest（post-video-pins.py）／X・Threads（post-video-to-buffer.py・Buffer 経由・D-0298）
- AI表示: 動画のエンドカード（画像・文・ナレーション　琥珀時間の案内人（AI））だけで担う。ai_disclosures は送らず、説明文にも書かない（D-0297）。X・Threads にも AI 表示の項目は付けない（D-0298）
- X用説明文: いい夫婦の日のペアカップは、使う場面から逆算して選ぶ。場面・手入れ・好みの3つを動画で。
- Threads用文: 夫婦で使うペアカップは、使う場面から逆算して選ぶと難しくありません。11月22日のいい夫婦の日に、ふたりで贈り合う器選びに。名入れや取り寄せの品は早めの注文が安心です。

## 投稿文
タイトル: いい夫婦の日のペアカップの選び方｜鍵は場面・手入れ・好み
説明文:
夫婦で使うペアカップは、使う場面から逆算して選ぶと難しくありません。
動画では、場面（休日の午後はソーサー付き、朝はマグ型）、手入れ（金彩やプラチナ装飾の器は電子レンジや食洗機の可否を取り扱い表示で確認）、好み（色柄をそろえるか、色違いにするか）の3つを順に見せます。
11月22日のいい夫婦の日に、ふたりで贈り合う器選びに。名入れや取り寄せの品は早めの注文が安心です。
記事では、洋食器・北欧・名入れマグの3タイプの比較と、贈り合うときの3つのコツを紹介しています。

代替テキスト: 縦長の動画。紅茶のカップの写真と画面の文字、ナレーションで、11月22日のいい夫婦の日に向けた夫婦のペアカップの選び方を紹介する。初めに「ふたりのカップ、何から決める？」と問い、選ぶ鍵として場面・手入れ・好みの3つを示す。場面では、休日の午後はソーサー付きのカップ、朝の忙しい時間は持ちやすいマグ型。手入れでは、金彩やプラチナ装飾の器は電子レンジや食洗機を使えるかを取り扱い表示で確かめる。好みでは、色柄をそろえるか、色違いにするか。最後に答えとして「使う場面から逆算する」と示し、記事への案内と「画像・文・ナレーション　琥珀時間の案内人（AI）」の表示で終わる。

## 審査に渡すもの
- 声の台本: output/videos/_trial-2026-10/rev2/v2-pair/script.json
- 画面の字: output/videos/_trial-2026-10/planA-full-v2/PLAN.md（区間の構成表）、output/videos/_trial-2026-10/planA-full-v2/final-H2b/composition/compositions/film.html
- 静止画: final-H2b/contact-sheet-0.5s.jpg・final-H2b/frame-0s-cover.png・final-H2b/stills/frame-at-49.3s.png・final-H2b/stills/frame-at-50.9s.png
- 機械QA: final-H2b/qa/qa.json・final-H2b/qa/endcard-check.json
- 記事: site/src/content/posts/iifuufu-no-hi-pair-cup-erabikata.md

## 審査
- 審査: 公開可 2026-10-27 sha256:7c375233c960388f15c4637720e851e6e3c93cf68fd520e60b4dbcf577b3d3ae
- X・Threads審査: 公開可 2026-10-27
"""

# 動画2の最終版md（2026-10-28 審査時点）の写し。本物は読まない。
V2_FINAL_MD_TEXT = """# 動画2: 紅茶のプチギフトを選ぶ視点（誘導先: 勤労感謝の日に贈る・自分へ贈る紅茶のプチギフト）

- 動画ファイル: output/videos/kinrou-kansha-no-hi-koucha-petit-gift/video-2.mp4
- 誘導先URL: https://kohaku-jikan.com/posts/kinrou-kansha-no-hi-koucha-petit-gift/?utm_source=pinterest&utm_medium=social&utm_campaign=kinrou-kansha-no-hi-koucha-petit-gift&utm_content=video2
ボード: 紅茶ギフト・贈り物
- cover_image_key_frame_time: 0
- 機械QA: output/videos/video-2/video-2.qa.json
- 投稿先: Pinterest（post-video-pins.py）／X・Threads（post-video-to-buffer.py・Buffer 経由・D-0298）
- AI表示: 動画のエンドカード（画像・文・ナレーション　琥珀時間の案内人（AI））だけで担う。ai_disclosures は送らず、説明文にも書かない（D-0297）。X・Threads にも AI 表示の項目は付けない（D-0298）
- X用説明文: 勤労感謝の日の紅茶のプチギフトは、渡しやすさで選ぶと迷いにくくなります。
- Threads用文: 勤労感謝の日の紅茶のプチギフトは、渡しやすさで選ぶと迷いにくくなります。11月23日に向けて、職場や家族へのお礼にも、頑張った自分へのごほうびにも。メール便や取り寄せの商品は早めの注文がおすすめです。発送の目安は購入前に商品ページで確かめてください。

## 投稿文
タイトル: 勤労感謝の日の紅茶プチギフト｜選ぶ視点は個包装・軽さ・種類
説明文:
勤労感謝の日の紅茶のプチギフトは、渡しやすさで選ぶと迷いにくくなります。
動画では、個包装（職場でも家族でも1袋ずつだと配りやすい）、軽さ（バッグに入る大きさ・メール便に対応していれば離れて暮らす家族にも送りやすい）、種類（飲みやすい紅茶や数種類の飲み比べ）の3つの視点を順に見せます。
11月23日に向けて、職場や家族へのお礼にも、頑張った自分へのごほうびにも。メール便や取り寄せの商品は早めの注文がおすすめです。
記事では、洋風の詰め合わせ・和紅茶・お試しセットの3タイプの比較と、渡すときの3つのコツを紹介しています。

代替テキスト: 縦長の動画。紅茶のティーバッグの画像と画面の文字、ナレーションで、11月23日の勤労感謝の日に贈る紅茶のプチギフトの選び方を紹介する。初めに「お礼の紅茶、何で選ぶ？」と問い、選ぶ視点として個包装・軽さ・種類の3つを示す。個包装では、職場でも家族でも1袋ずつだと配りやすく、もらった人は好きなタイミングで飲める。軽さでは、かさばらずバッグに入る大きさなら渡す側も受け取る側も負担にならず、メール便に対応していれば離れて暮らす家族にも送りやすい。種類では、クセの強い茶葉より、飲みやすい紅茶や数種類の飲み比べのほうが相手を選ばない。最後に答えとして「渡しやすさで選ぶ」と示し、記事への案内と「画像・文・ナレーション　琥珀時間の案内人（AI）」の表示で終わる。

## 審査に渡すもの
- 声の台本: output/videos/video-2/script.json（phrases＝声。画面の字は video-2.film.json の overlays が正本で、声の言い換えに直してある）
- 画面の字: output/videos/video-2/video-2.film.json、output/videos/video-2/composition/compositions/film.html
- 静止画: output/videos/video-2/qa/contact-sheet-0.5s.jpg・output/videos/video-2/qa/frame-0s-cover.png・output/videos/video-2/qa/frames/ の下の終わりの画面
- 審査用の測定結果（上の機械QA行と同じファイル）: video-2.qa.json
- 記事: site/src/content/posts/kinrou-kansha-no-hi-koucha-petit-gift.md

## 審査
- 審査: 公開可 2026-10-28 sha256:0d44aee4c693aaa8181f06b21ef4af2a4e6fafb4161a6a251086b7ffc1e7f172
- X・Threads審査: 公開可 2026-10-28 sha256:0d44aee4c693aaa8181f06b21ef4af2a4e6fafb4161a6a251086b7ffc1e7f172
"""

# 動画2と同じ記事の画像ピン4件（pin-346・347・348・354）の投稿文の行だけの写し。pin-385-…-05（2026-10-29 作成）は含めない。
V2_FIXED_PINS = {
    '2026-10-10-pin-346-kinrou-kansha-no-hi-koucha-petit-gift-01.md': 'タイトル: 個包装なら配りやすい\n説明文: 11月23日の勤労感謝の日に贈る紅茶のプチギフトは、個包装・渡しやすい軽さ・好みを外しにくい種類の3つで選ぶと失敗しにくくなります。職場・家族・自分用の3タイプを記事で比べました。 #勤労感謝の日 #紅茶ギフト #プチギフト #ティーバッグ\n- X用説明文: 勤労感謝の日の紅茶ギフトは、個包装・軽さ・種類で選べます。 #紅茶 #プチギフト\n- Threads用問いかけ: 職場や家族へのお礼に紅茶を贈るなら、個包装と詰め合わせのどちらを選びますか？\n',
    '2026-10-10-pin-347-kinrou-kansha-no-hi-koucha-petit-gift-02.md': 'タイトル: 職場に配るなら個包装？\n説明文: 職場に紅茶を配るなら、個包装だと手間がかからず、相手も好きなタイミングで飲めます。人数分の袋数が入っているかは、商品ページで確認を。勤労感謝の日のお礼選びを記事にまとめました。 #勤労感謝の日 #職場ギフト #紅茶 #ティーバッグ\n- X用説明文: 職場に配る紅茶は個包装が便利。人数分の袋数は商品ページで確認を。 #紅茶 #勤労感謝の日\n- Threads用問いかけ: 職場で配るお礼のお茶、ティーバッグとお菓子のどちらをよく選びますか？\n',
    '2026-10-10-pin-348-kinrou-kansha-no-hi-koucha-petit-gift-03.md': 'タイトル: 3つの基準で決まる\n説明文: 贈り先に迷う勤労感謝の日の紅茶ギフトは、「個包装」「軽さ」「種類」の3つの基準で選びやすくなります。洋風の詰め合わせ、国産の和紅茶、自分用のお試しセットを記事で紹介しています。 #勤労感謝の日 #紅茶ギフト #和紅茶 #ティーバッグ\n- X用説明文: 贈り先に迷うときは、個包装・軽さ・種類の3つで選びやすくなります。 #紅茶 #紅茶ギフト\n- Threads用問いかけ: いつもお世話になっている人へ、国産の和紅茶と洋風の詰め合わせならどちらを贈りたいですか？\n',
    '2026-10-14-pin-354-kinrou-kansha-no-hi-koucha-petit-gift-04.md': 'タイトル: 勤労感謝の日は相手から逆算\n説明文: 11月23日の勤労感謝の日に贈る紅茶のプチギフトを、相手別にまとめました。職場や友人には12種の飲み比べ、家族には国産の和紅茶、自分には気軽なお試しセット。個包装で渡しやすいタイプを比べています。内容量や納期は商品ページでご確認ください。 #勤労感謝の日 #プチギフト #紅茶ギフト #ティーバッグ #和紅茶\n- X用説明文: 勤労感謝の日の紅茶ギフトは相手から逆算。職場は飲み比べ、家族は和紅茶、自分にはお試しセット。 #紅茶 #勤労感謝の日\n- Threads用問いかけ: 勤労感謝の日、職場・家族・自分のうち一番お礼を贈りたいのはどなたですか？\n',
}


def _load(file_name):
    spec = importlib.util.spec_from_file_location(
        file_name[:-3].replace("-", "_") + "_under_test", os.path.join(SCRIPT_DIR, file_name))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


pvp = _load("post-video-pins.py")
pp = pvp._load_post_pins()

FAILURES = []


def check(label, ok, detail=""):
    print("%s %s%s" % ("OK  " if ok else "NG  ", label, (" - %s" % (detail,)) if detail and not ok else ""))
    if not ok:
        FAILURES.append(label)


def setup_v2(tmp, name, qa=True, gate=None, passed=True, qa_sha=None, pin_sha=None, qa_line=None, n=2):
    """動画N（既定は2）の一式を tmp/name/ に作る。*_sha は既定で現物の sha256（pin_sha="no" で審査行に sha256 を書かない）。
    qa_line を渡すと「- 機械QA:」行をその文字列に置き換える（"" なら行を消す）。戻り値: (md のパス, 現物の sha256)。"""
    d = os.path.join(tmp, name)
    os.makedirs(d)
    mp4 = os.path.join(d, "video-%d.mp4" % n)
    Path(mp4).write_bytes(b"dummy mp4 " + name.encode())
    actual = pvp.file_sha256(mp4)
    qa_path = os.path.join(d, "video-%d.qa.json" % n)
    if qa:
        Path(qa_path).write_text(json.dumps({
            "mp4": "video-%d.mp4" % n, "mp4_sha256": qa_sha or actual, "passed": passed,
            "gate": gate or {"ai_credit_visible": True, "ai_credit_text": True, "r7_chars": True}}), encoding="utf-8")
    lines = []
    for l in BASE_MD_TEXT.splitlines():
        if l.startswith("- 審査:") or l.startswith("- X・Threads審査:"):
            continue
        if l.startswith("- 動画ファイル:"):
            l = "- 動画ファイル: " + mp4.replace(os.sep, "/")
        elif l.startswith("- 誘導先URL:"):
            l = l.replace("utm_content=video1", "utm_content=video%d" % n)
        elif l.startswith("- 機械QA:"):
            l = "- 機械QA: " + qa_path.replace(os.sep, "/") if qa_line is None else qa_line
            if not l:
                continue
        lines.append(l)
    lines.append("- 審査: 公開可 2026-10-28" + ("" if pin_sha == "no" else " sha256:" + (pin_sha or actual)))
    lines.append("- X・Threads審査: 公開可 2026-10-28 sha256:" + actual)
    md = os.path.join(d, "video-%d.md" % n)
    Path(md).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return md, actual


def review(md):
    """parse_video_md → check_fields → check_review。戻り値: (止まった理由 or None, 結果の行)。"""
    try:
        fields = pvp.parse_video_md(md, pp)
        pvp.check_fields(fields, pp)
        return None, pvp.check_review(fields)
    except pvp._Stop as e:
        return str(e), []


def test_gate(tmp):
    other = "0" * 64
    cases = [
        ("qa.json が無い", dict(qa=False), "qa.json がありません"),
        ("gate に不合格の項目がある", dict(gate={"ai_credit_visible": True, "r7_chars": False}), "gate に不合格の項目"),
        ("gate が空", dict(gate={}), None),
        ("passed が合格でない", dict(passed=False), "passed が合格ではありません"),
        ("qa.json の mp4_sha256 が現物と違う", dict(qa_sha=other), "mp4_sha256 が現物と一致しません"),
        ("審査行の sha256 が現物と違う", dict(pin_sha=other), "sha256 が一致しません"),
        ("審査行に sha256 が無い", dict(pin_sha="no"), "sha256:<64桁> がありません"),
        ("「- 機械QA:」行が無い", dict(qa_line=""), "行なし"),
        ("「- 機械QA:」行に qa.json 以外も並ぶ", dict(qa_line="- 機械QA: a/video-2.qa.json・a/endcard.json"), "ちょうど1行"),
    ]
    for i, (label, kw, expect) in enumerate(cases):
        if label == "gate が空":
            # gate={} は setup の既定に置き換わるため、qa.json を直接書き換える
            md, sha = setup_v2(tmp, "g%d" % i)
            qa_path = os.path.join(tmp, "g%d" % i, "video-2.qa.json")
            Path(qa_path).write_text(json.dumps({"mp4_sha256": sha, "gate": {}, "passed": True}), encoding="utf-8")
            expect = "gate がありません"
        else:
            md, _sha = setup_v2(tmp, "g%d" % i, **kw)
        reason, _lines = review(md)
        check("動画2: %s → 止まる" % label, reason is not None and expect in reason, reason)
    md, sha = setup_v2(tmp, "ok")
    reason, lines = review(md)
    check("動画2: 審査行・qa.json・現物の sha256 が一致すれば通る",
          reason is None and any("機械QA: gate 3項目すべて合格" in l for l in lines), (reason, lines))

    # 動画1は固定の写し（BASE_MD_TEXT）に、ダミーの mp4 と、その sha256 の審査行を付けたもの。本物の動画1は読まない
    d1 = os.path.join(tmp, "v1")
    os.makedirs(d1)
    mp41 = os.path.join(d1, "video-1.mp4")
    Path(mp41).write_bytes(b"dummy mp4 v1")
    lines1 = []
    for l in BASE_MD_TEXT.splitlines():
        if l.startswith("- 動画ファイル:"):
            l = "- 動画ファイル: " + mp41.replace(os.sep, "/")
        elif l.startswith("- 審査:"):
            l = "- 審査: 公開可 2026-10-27 sha256:" + pvp.file_sha256(mp41)
        lines1.append(l)
    md1 = os.path.join(d1, "video-1.md")
    Path(md1).write_text("\n".join(lines1) + "\n", encoding="utf-8")
    reason, lines = review(md1)
    check("動画1: 対象外（qa.json を見ずに、既存の審査行の照合だけで通る）",
          reason is None and not any("機械QA" in l for l in lines), (reason, lines))

    # 終了の仕方: 既存の審査不合格と同じ（--dry-run --md で終了コード1・[NG] の行）
    # 別プロセスは本物の output/videos/ を引くため、実在しない番号（9）にして、実データの build.json を開かない
    md, _sha = setup_v2(tmp, "exit", qa=False, n=NO_SUCH_N)
    res = subprocess.run([sys.executable, os.path.join(SCRIPT_DIR, "post-video-pins.py"), "--dry-run",
                          "--md", md, "--ledger", os.path.join(tmp, "exit-ledger.md")],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    check("動画2: qa.json が無ければ --dry-run が終了コード1・[NG] で止まる（既存の審査不合格と同じ）",
          res.returncode == 1 and "[NG] 機械QA の qa.json がありません" in res.stdout
          and not os.path.exists(os.path.join(tmp, "exit-ledger.md")), (res.returncode, res.stdout, res.stderr))


def _image_ledger(path, count, other_day_count=0):
    rows = ["投稿日: %s %d" % (DAY, 400 + i) for i in range(count)]
    rows += ["投稿日: 2026-10-01 %d" % (300 + i) for i in range(other_day_count)]
    Path(path).write_text("# 台帳（テスト用）\n" + "\n".join(rows) + "\n", encoding="utf-8")


def _video_ledger(path, created_days):
    rows = ["動画%d | s%d | 作成済み | 公開可 %s | %s | %s | %d" % (9 + i, i, d, d, ("%x" % i) * 64, i)
            for i, d in enumerate(created_days)]
    Path(path).write_text(pvp.LEDGER_HEADER + "\n".join(rows) + "\n", encoding="utf-8")


def test_daily_limit(tmp):
    image = os.path.join(tmp, "pin-posted.md")
    video = os.path.join(tmp, "video-posted.md")
    saved = pp.LEDGER_PATH, pp._load_post_video_pins, pvp.probe_video, pvp.check_board, pp.check_url_ok
    pp.LEDGER_PATH = image
    try:
        _image_ledger(image, 3, other_day_count=2)
        _video_ledger(video, [DAY, DAY, "2026-10-27"])
        check("合算: 画像ピン3件＋動画ピン2件（作成日が当日）= 5",
              pp.count_today_posted(DAY, video_path=video) == 5, pp.count_today_posted(DAY, video_path=video))
        mod = saved[1]()
        mod.LEDGER_PATH = video
        pp._load_post_video_pins = lambda: mod
        check("画像ピン側の既定の数え方（引数なし）にも動画ピンが入る", pp.count_today_posted(DAY) == 5,
              pp.count_today_posted(DAY))
        mod.LEDGER_PATH = os.path.join(tmp, "no-video-ledger.md")
        check("当日に動画ピンが無ければ、画像ピンだけの件数と同じ（3）", pp.count_today_posted(DAY) == 3,
              pp.count_today_posted(DAY))
        pp._load_post_video_pins = saved[1]

        # process: ffprobe・ボード・誘導先URLはダミー。GET /v5/pins は空の一覧を渡す
        pvp.probe_video = lambda fields: ["動画の要件: （テストでは見ない）"]
        pvp.check_board = lambda fields, _pp, _m: ["ボード: （テストでは見ない）"]
        pp.check_url_ok = lambda url: (True, "200（テスト）")
        md, _sha = setup_v2(tmp, "limit")

        def run():
            ctx = {"dry_run": True, "token": "x", "board_id_map": {}, "ledger": pvp.load_ledger(video),
                   "ledger_path": video, "listing": [], "today": DAY}
            out = []
            return pvp.process(md, pp, ctx, out), out

        _image_ledger(image, 48)
        _video_ledger(video, [DAY, DAY])   # 48＋2＋この1本 = 51 > 50
        label, out = run()
        check("上限: 画像48＋動画2＋この1本 = 51 > 50 → GET /v5/pins の照合の前で保留（失敗に数えない）",
              label == "保留(1日の上限)" and any("本日すでに投稿 50件" in l for l in out)
              and not any("GET /v5/pins" in l for l in out), (label, out))
        _image_ledger(image, 47)          # 47＋2＋1 = 50 → 上限内
        label, out = run()
        check("上限: ちょうど50件なら進む（dry-run の成功見込み）", label == "成功見込み(dry-run)", (label, out))
    finally:
        pp.LEDGER_PATH, pp._load_post_video_pins, pvp.probe_video, pvp.check_board, pp.check_url_ok = saved


V2_SLUG = "kinrou-kansha-no-hi-koucha-petit-gift"
# 動画2の直す前の投稿文（審査の指摘2: 同じ記事の画像ピン346・348と言い回しが重なる）。前のセッションの記録から取った。置き換えの組は (最終版, 直す前)
V2_BEFORE = [
    ("- X用説明文: 勤労感謝の日の紅茶のプチギフトは、渡しやすさで選ぶと迷いにくくなります。",
     "- X用説明文: 勤労感謝の日の紅茶のプチギフトは、渡しやすさで選ぶ。個包装・軽さ・種類の3つを動画で。"),
    ("勤労感謝の日の紅茶のプチギフトは、渡しやすさで選ぶと迷いにくくなります。11月23日に向けて、職場や家族へのお礼にも、頑張った自分へのごほうびにも。メール便や取り寄せの商品は早めの注文がおすすめです。発送の目安は購入前に商品ページで確かめてください。",
     "勤労感謝の日の紅茶のプチギフトは、個包装・軽さ・種類の3つで選ぶと失敗しにくくなります。11月23日に向けて、職場や家族へのお礼にも、頑張った自分へのごほうびにも。メール便や取り寄せの商品は早めの注文がおすすめです。"),
    ("勤労感謝の日の紅茶のプチギフトは、渡しやすさで選ぶと迷いにくくなります。\n動画では、個包装（",
     "勤労感謝の日の紅茶のプチギフトは、個包装・軽さ・種類の3つで選ぶと失敗しにくくなります。\n動画では、個包装（"),
]


def _fields(text, slug="s", title="タイトル", description=""):
    return {"md_text": text, "title": title, "description": description, "slug": slug, "md_path": os.path.join("x", slug, "video-3.md")}


def _overlap(fields, pins_dir):
    try:
        return None, pvp.check_text_overlap(fields, pins_dir)
    except pvp._Stop as e:
        return str(e), []


def test_text_overlap(tmp):
    pins = os.path.join(tmp, "pins")
    os.makedirs(pins)

    def put_pin(text, name="2026-10-01-pin-100-s-01.md"):
        Path(pins, name).write_text("# ピン100\n\nタイトル: 別のタイトル\n説明文: %s\n- X用説明文: x\n" % text, encoding="utf-8")

    check("動画の線: 投稿文の重なりは動画3から・連続15字まで共有してよい",
          pvp.TEXT_OVERLAP_START == 3 and pvp.TEXT_OVERLAP_MAX_RUN == 15)
    run15, run16 = "あいうえおかきくけこさしすせそ", "あいうえおかきくけこさしすせそた"
    put_pin("前置き。" + run15 + "ヤ。#ハッシュタグ")
    reason, lines = _overlap(_fields("- X用説明文: 先頭" + run15 + "ユ"), pins)
    check("重なり: 連続ちょうど15字なら通る", reason is None and "最長の共通 15字" in lines[0], (reason, lines))
    put_pin("前置き。" + run16 + "つなぎA。")
    reason, _ = _overlap(_fields("- X用説明文: 先頭" + run16 + "つなぎB"), pins)
    check("重なり: 連続16字なら止まる（X用説明文）", reason is not None and "言い回しを共有" in reason and "X用説明文" in reason, reason)
    reason, _ = _overlap(_fields("- Threads用文: 先頭" + run16 + "つなぎB"), pins)
    check("重なり: 連続16字なら止まる（Threads用文）", reason is not None and "Threads用文" in reason, reason)
    reason, _ = _overlap(_fields("", description="頭。" + run16 + "尻。"), pins)
    check("重なり: 連続16字なら止まる（説明文）", reason is not None and "説明文" in reason, reason)
    reason, _ = _overlap(_fields("", title=run16), pins)
    check("重なり: 連続16字なら止まる（タイトル）", reason is not None and "タイトル" in reason, reason)
    reason, _ = _overlap(_fields("- X用説明文: 先頭、" + "あいうえお、かきくけこ、" + "さしすせそ" + "た"), pins)
    check("重なり: 句読点・記号を除いて比べる（読点で割っても同じ並びなら止まる）", reason is not None, reason)
    reason, _ = _overlap(_fields("- X用説明文: 全く別の言い回しの短い文です。"), pins)
    check("重なり: 別の言い回しなら通る", reason is None, reason)
    reason, lines = _overlap(_fields("- X用説明文: " + run16, slug="no-pin"), pins)
    check("重なり: 同じ slug の画像ピンが無ければ通る（0件）", reason is None and "画像ピン 0件" in lines[0], (reason, lines))

    # check_review を通る経路（動画3は見る・動画2は見ない）。画像ピンの置き場は一時フォルダ
    saved = pvp.PINS_DIR
    pvp.PINS_DIR = pins
    try:
        slug = "iifuufu-no-hi-pair-cup-erabikata"
        x_text = next(l.split(":", 1)[1].strip() for l in BASE_MD_TEXT.splitlines() if l.startswith("- X用説明文:"))
        Path(pins, "2026-10-01-pin-101-%s-01.md" % slug).write_text("説明文: " + x_text + "\n", encoding="utf-8")
        md, _ = setup_v2(tmp, "ov3", n=NO_SUCH_N)
        reason, _ = review(md)
        check("動画3: check_review が画像ピンとの重なりで止まる", reason is not None and "言い回しを共有" in reason, reason)
        md, _ = setup_v2(tmp, "ov2", n=2)
        reason, lines = review(md)
        check("動画2: 同じ重なりでも対象外（通る）", reason is None and not any("投稿文の重なり" in l for l in lines), (reason, lines))
        os.remove(os.path.join(pins, "2026-10-01-pin-101-%s-01.md" % slug))
        md, _ = setup_v2(tmp, "ov3ok", n=NO_SUCH_N)
        reason, lines = review(md)
        check("動画3: 重なりが無ければ通り、結果の行に最長の共通を出す", reason is None and any("投稿文の重なり" in l for l in lines), (reason, lines))
    finally:
        pvp.PINS_DIR = saved

    # 動画2の固定の写し: 直す前の文は止まり、最終版は通る（画像ピンは固定の4件の写しを一時フォルダへ置く。本物の output/pins/ は読まない）
    v2_pins = os.path.join(tmp, "v2-fixed-pins")
    os.makedirs(v2_pins)
    for name, body in V2_FIXED_PINS.items():
        Path(v2_pins, name).write_text(body, encoding="utf-8")
    final = V2_FINAL_MD_TEXT
    before = final
    for new, old in V2_BEFORE:
        assert new in before, new
        before = before.replace(new, old)
    for label, text, stop in (("動画2の直す前の文", before, True), ("動画2の最終版", final, False)):
        d = os.path.join(tmp, "v2real-%d" % stop)
        os.makedirs(d)
        md = os.path.join(d, "video-2.md")
        Path(md).write_text(text, encoding="utf-8")
        fields = pvp.parse_video_md(md, pp)
        fields["slug"] = V2_SLUG
        reason, lines = _overlap(fields, v2_pins)
        check("%s: 同じ記事の画像ピン（固定の写し4件）との重なりで%s" % (label, "止まる" if stop else "通る"),
              (reason is not None and "言い回しを共有" in reason) if stop else (reason is None and "画像ピン 4件" in lines[0]),
              reason or lines)


def test_hold(tmp):
    """投稿しないテストの保留（D-0308）: 動画md の保留の行・build.json の mode=test・dropped で、審査行・qa.json が揃っていても止まる。
    make-video.py release と同じ形（保留の行を消し mode=released）にすると、mp4・qa.json・審査行をそのままで通る。
    引数なしの一括（main）でも、その動画を投稿の前（ffprobe・GET /v5/pins・URL の確認より前）で止める。"""
    import contextlib
    import io
    videos = os.path.join(tmp, "videos")
    slug = "iifuufu-no-hi-pair-cup-erabikata"   # setup_v2 の誘導先URLの slug（フォルダ名と合わせる）
    md, sha = setup_v2(videos, slug, n=2)
    mvh = _load("make-video.py")
    text = Path(md).read_text(encoding="utf-8")
    Path(md).write_text(text.replace("\n- 動画ファイル:", "\n%s\n- 動画ファイル:" % mvh.HOLD_LINE, 1), encoding="utf-8")
    build = Path(videos, "video-2", "video-2.build.json")
    build.parent.mkdir(parents=True)

    def mode(m):
        build.write_text(json.dumps({"created_at": "2026-10-28T10:00:00", "runs": [], **({"mode": m} if m else {})}), encoding="utf-8")

    qa_before = Path(videos, slug, "video-2.qa.json").read_bytes()
    saved = pvp.VIDEOS_DIR
    pvp.VIDEOS_DIR = videos
    try:
        mode("test")
        reason, _ = review(md)
        check("保留: 動画md の保留の行で止まる（審査行・qa.json・現物は一致している）", reason is not None and "保留の行があります" in reason, reason)
        Path(md).write_text(text, encoding="utf-8")   # 保留の行だけを手で消す
        reason, _ = review(md)
        check("保留: 保留の行を手で消しても build.json の mode=test で止まる（書き忘れ・消し忘れの守り）",
              reason is not None and "mode=test" in reason, reason)
        mode("dropped")
        reason, _ = review(md)
        check("保留: 見送り（mode=dropped）は止まる", reason is not None and "見送り" in reason, reason)
        mode("released")
        reason, lines = review(md)
        check("保留: release の形（保留の行なし・mode=released）なら、mp4・qa.json・審査行をそのままで通る",
              reason is None and "保留: なし（mode=released）" in lines and any("機械QA: gate 3項目すべて合格" in l for l in lines)
              and pvp.file_sha256(os.path.join(videos, slug, "video-2.mp4")) == sha
              and Path(videos, slug, "video-2.qa.json").read_bytes() == qa_before, (reason, lines))

        # 引数なしの一括: 保留の行のある動画だけが output/videos/ にある状態で main を走らせる
        Path(md).write_text(text.replace("\n- 動画ファイル:", "\n%s\n- 動画ファイル:" % mvh.HOLD_LINE, 1), encoding="utf-8")
        mode("test")
        calls = []
        saved_env, saved_probe = pvp.require_env, pvp.probe_video
        pvp.require_env = lambda name: "dummy-token"
        pvp.probe_video = lambda fields: calls.append("probe") or []
        argv = sys.argv
        sys.argv = ["post-video-pins.py", "--dry-run", "--ledger", os.path.join(tmp, "hold-ledger.md")]
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                pvp.main()
            rc = 0
        except SystemExit as e:
            rc = e.code
        finally:
            sys.argv, pvp.require_env, pvp.probe_video = argv, saved_env, saved_probe
        out = buf.getvalue()
        check("保留: 引数なしの一括（--dry-run・--md なし）でも、その動画を投稿の前で止める（終了コード1・ffprobe より前）",
              rc == 1 and "video-2.md / 停止" in out and "[NG] 保留の行があります" in out and not calls, (rc, out))
    finally:
        pvp.VIDEOS_DIR = saved


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="test-video-pins-gate-")
    saved_dirs = pvp.VIDEOS_DIR, pvp.PINS_DIR
    # 本物の output/videos/・output/pins/ を引かない（check_hold の build.json・画像ピンの重なり）。空の一時フォルダへ向ける
    pvp.VIDEOS_DIR = os.path.join(tmp, "no-real-videos")
    pvp.PINS_DIR = os.path.join(tmp, "no-real-pins")
    try:
        test_gate(tmp)
        test_text_overlap(tmp)
        test_daily_limit(tmp)
        test_hold(tmp)
    finally:
        pvp.VIDEOS_DIR, pvp.PINS_DIR = saved_dirs
        shutil.rmtree(tmp, ignore_errors=True)
    print("TEST_%s %d件NG" % ("NG" if FAILURES else "OK", len(FAILURES)))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
