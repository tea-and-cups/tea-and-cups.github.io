# -*- coding: utf-8 -*-
r"""動画の X・Threads 投稿（post-video-to-buffer.py）と、それに合わせた変更のテスト（D-0298）。

本物の data/video-buffer-posted.tsv・video-tmp・Buffer API には触れない。一時ディレクトリに作ったダミーの
動画md・台帳へ読み込み先を差し替え、git・公開URLの確認・Buffer の呼び出しはダミーの関数を渡す。
動画md は video-1.md（2026-10-27 時点）の固定の写し（test-video-pins-gate.py の BASE_MD_TEXT）に審査行を足したもの、
mp4 は一時ディレクトリのダミー。本物の output/videos/・output/pins/ は読まない（check_hold の読む場所と画像ピンの置き場は
実行中ずっと空の一時フォルダへ向ける。動画3相当のケースは実在しない番号 NO_SUCH_N=9）。--real だけは本物を読む。
一時ディレクトリは終了時に必ず消す。

確かめること:
  1. 投稿文の検査（2行の有無・審査行・UTM の4項目・X の文字数）
  2. createPost の入力（shareNow・assets は video だけ・AI表示の項目なし）と台帳への記録
  3. 再実行で二重投稿しない（台帳に両チャンネルあり → createPost を呼ばない）／片方だけなら残りだけ送る
  4. createPost の拒否で止まる（台帳に書かない・エラーの全文を出す）／停止スイッチで何もしない
  5. --cleanup: 送信済みでなければ消さない／送信済みなら消して404確認後に削除日／404未確認なら削除日を書かない
  6. 画像の掃除（fetch_scheduled_pin_numbers）: 動画の投稿がキューにあれば止まる側に倒れる
  7. experiments.py: 動画の postId を前・後から除き、sns-posts-7d には video: true で残す。
     動画の投稿を一覧から丸ごと抜いた場合と件数・中央値が同じ
  8. 動画2以降の安全策（D-0302）: qa.json が無い・gate に不合格・passed が不合格・qa.json の mp4_sha256 が
     現物と違う・Pinterest 用／X・Threads 用の審査行の sha256 が現物と違う・審査行に sha256 が無い、のどれでも
     createPost の前で止まる。審査行・qa.json・現物の3つが一致するときだけ送る（mp4・qa.json はダミー）
  9. 1日の上限の合算（D-0302）: 当日の画像ピン＋動画の送信が DAILY_LIMIT に達していれば、動画の公開・createPost の
     前で止まる（保留・終了コード0）。画像ピン側の count_today_posted も動画の送信を数える（日本時間の日付で）。
     画像ピンの台帳は一時ファイルへ差し替える（本物の data/buffer-posted.md は読まない）
  10. 投稿しないテストの保留（D-0308）: 保留の行・mode=test（行を手で消しても）・mode=dropped で、--md でも引数なしでも
     公開・createPost の前で止まる。release の形（行なし・mode=released）なら送る（output/videos/ は一時ディレクトリに差し替え）

使い方:
  python site/scripts/test-video-to-buffer.py
  python site/scripts/test-video-to-buffer.py --real --week-end YYYY-MM-DD
      本物の Buffer（buffer.sent_posts を1回）と本物の data/experiments.tsv・data/video-buffer-posted.tsv で、
      実行中の実験の前・後の件数を (a) 動画の postId を足す前（印なし）(b) 足した後（印あり）
      (c) 動画の投稿を一覧から抜いた場合 で比べる。書き込みはしない。週末日が未来なら、Buffer の取得の
      終わりだけ今日で切る（未来の until を受け付けないため）。
"""

import datetime as dt
import importlib.util
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))


def _load(file_name):
    spec = importlib.util.spec_from_file_location(
        file_name[:-3].replace("-", "_") + "_under_test", os.path.join(SCRIPT_DIR, file_name))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


vb = _load("post-video-to-buffer.py")
ex = _load("experiments.py")
# 動画1の md の固定の写し（test-video-pins-gate.py と共有。本物の output/videos/ は読まない）と、実在しない動画番号
_gate = _load("test-video-pins-gate.py")
BASE_MD_TEXT = _gate.BASE_MD_TEXT
NO_SUCH_N = _gate.NO_SUCH_N
ppb = vb.ppb()

FAILURES = []


def check(label, ok, detail=""):
    print("%s %s%s" % ("OK  " if ok else "NG  ", label, (" - %s" % (detail,)) if detail and not ok else ""))
    if not ok:
        FAILURES.append(label)


class FakeBuffer:
    """createPost・post のダミー。reject_service のチャンネルへの createPost を MutationError で返す。"""

    def __init__(self, reject_channel=None, statuses=None):
        self.calls = []
        self.reject_channel = reject_channel
        self.statuses = statuses or {}

    def __call__(self, document, variables=None, operation_name=None):
        self.calls.append((operation_name, variables))
        if operation_name == "CreatePost":
            payload = variables["input"]
            if payload["channelId"] == self.reject_channel:
                return {"createPost": {"__typename": "InvalidInputError", "message": "video url rejected"}}
            return {"createPost": {"__typename": "PostActionSuccess",
                                   "post": {"id": "P-%s" % payload["channelId"], "status": "sending", "dueAt": None}}}
        if operation_name == "VideoPost":
            status, sent = self.statuses.get(variables["id"], ("sending", None))
            return {"post": {"id": variables["id"], "status": status, "sentAt": sent, "assets": []}}
        raise AssertionError("想定外の呼び出し: %s" % operation_name)

    def creates(self):
        return [v["input"] for op, v in self.calls if op == "CreatePost"]


def setup(tmp, review=True, x_line=None):
    # 動画1の固定の写し（BASE_MD_TEXT）。mp4 はダミーを tmp に置き、動画ファイルの行と審査行の sha256 をそれに合わせる（本物は読まない）
    mp4 = os.path.join(tmp, "video-1.mp4")
    Path(mp4).write_bytes(b"dummy mp4 v1")
    lines = []
    for l in BASE_MD_TEXT.splitlines():
        if l.startswith("- X・Threads審査:"):   # 審査行は review で付け直す
            continue
        if l.startswith("- 動画ファイル:"):
            l = "- 動画ファイル: " + mp4.replace(os.sep, "/")
        elif l.startswith("- 審査:"):
            l = "- 審査: 公開可 2026-10-27 sha256:" + vb.pvp().file_sha256(mp4)
        lines.append(l)
    if x_line is not None:
        lines = [x_line if l.startswith("- X用説明文:") else l for l in lines]
    text = "\n".join(lines) + "\n"
    if review:
        text += "- X・Threads審査: 公開可 2026-10-27\n"
    md = os.path.join(tmp, "video-1.md")
    Path(md).write_text(text, encoding="utf-8")
    pinned = os.path.join(tmp, "video-posted.md")
    Path(pinned).write_text(vb.pvp().LEDGER_HEADER + "動画1 | iifuufu-no-hi-pair-cup-erabikata | 作成済み | "
                            "公開可 2026-10-27 | 2026-10-27 | x | 1101552390143174813\n", encoding="utf-8")
    return md, pinned


CHANNELS = {"twitter": ["CT"], "threads": ["CH"], "instagram": ["CI"]}


def run_post(md, pinned, ledger, fake, dry_run=False, stage_calls=None):
    lines = []
    stage_calls = stage_calls if stage_calls is not None else []
    rc = vb.cmd_post(md, ledger, pinned, dry_run=dry_run, out=lines.append, graphql=fake, channels=CHANNELS,
                     now=dt.datetime(2026, 10, 27, 22, 0, tzinfo=vb.JST),
                     stage=lambda fields, key, out: stage_calls.append(key),
                     wait=lambda url, size, out: "HTTP 200 / video/mp4")
    return rc, lines


def test_texts(tmp):
    md, pinned = setup(tmp, review=False)
    rc, lines = run_post(md, pinned, os.path.join(tmp, "l0.tsv"), FakeBuffer())
    check("審査行が無ければ止める", rc == 1 and any("X・Threads審査" in l for l in lines), lines)
    md, pinned = setup(tmp, x_line="- X用説明文: " + "あ" * 150)
    rc, lines = run_post(md, pinned, os.path.join(tmp, "l1.tsv"), FakeBuffer())
    check("X の本文が上限を超えれば止める", rc == 1 and any("X の本文が上限" in l for l in lines), lines)
    md, pinned = setup(tmp, x_line="（行なし）")
    rc, lines = run_post(md, pinned, os.path.join(tmp, "l2.tsv"), FakeBuffer())
    check("X用説明文の行が無ければ止める", rc == 1 and any("X用説明文" in l for l in lines), lines)


def test_post_and_rerun(tmp):
    md, pinned = setup(tmp)
    ledger = os.path.join(tmp, "ledger.tsv")
    fake = FakeBuffer()
    rc, lines = run_post(md, pinned, ledger, fake, dry_run=True)
    check("dry-run は createPost も台帳も触らない", rc == 0 and not fake.calls and not os.path.exists(ledger), lines)

    stage_calls = []
    rc, lines = run_post(md, pinned, ledger, fake, stage_calls=stage_calls)
    creates = fake.creates()
    check("X・Threads の2件を送る（Instagram は送らない）",
          rc == 0 and [c["channelId"] for c in creates] == ["CT", "CH"], (rc, lines))
    key = "iifuufu-no-hi-pair-cup-erabikata-video-1"
    url = "https://kohaku-jikan.com/video-tmp/%s.mp4" % key
    check("createPost: mode=shareNow・assets は video の url だけ・metadata なし",
          all(c["mode"] == "shareNow" and c["assets"] == [{"video": {"url": url}}] and "metadata" not in c
              and "aiAssisted" not in c for c in creates), creates)
    check("X の本文: X用説明文＋改行＋utm_source=x の URL",
          creates[0]["text"].endswith("utm_source=x&utm_medium=social&utm_campaign=iifuufu-no-hi-pair-cup-erabikata"
                                      "&utm_content=video1") and "\n" in creates[0]["text"], creates[0]["text"])
    check("Threads の本文: utm_source=threads",
          "utm_source=threads&utm_medium=social" in creates[1]["text"], creates[1]["text"])
    rows = vb.load_ledger(ledger)
    check("台帳に2行（動画キー・service・postId・投稿日時・公開URL・削除日は空）",
          [(r["動画キー"], r["service"], r["postId"], r["公開URL"], r["削除日"]) for r in rows]
          == [(key, "twitter", "P-CT", url, ""), (key, "threads", "P-CH", url, "")]
          and rows[0]["投稿日時"] == "2026-10-27T22:00:00+09:00", rows)
    check("公開（コピー・push）を1回だけ呼ぶ", stage_calls == [key], stage_calls)

    fake2, stage2 = FakeBuffer(), []
    rc, lines = run_post(md, pinned, ledger, fake2, stage_calls=stage2)
    check("再実行: 両チャンネルとも台帳にあれば createPost も公開も呼ばずにスキップ",
          rc == 0 and not fake2.calls and not stage2 and any("スキップ" in l for l in lines), lines)
    check("再実行: 台帳は2行のまま", len(vb.load_ledger(ledger)) == 2)

    # 片方（threads）だけ残っている場合は残りだけ送る
    vb._write_rows([r for r in vb.load_ledger(ledger) if r["service"] == "twitter"], ledger)
    fake3 = FakeBuffer()
    rc, lines = run_post(md, pinned, ledger, fake3)
    check("片方だけ台帳にあれば、残りの1チャンネルだけ送る",
          rc == 0 and [c["channelId"] for c in fake3.creates()] == ["CH"], lines)


def test_reject_and_switch(tmp):
    md, pinned = setup(tmp)
    ledger = os.path.join(tmp, "reject.tsv")
    fake = FakeBuffer(reject_channel="CT")
    rc, lines = run_post(md, pinned, ledger, fake)
    check("拒否: 止めて残りは送らない・台帳に書かない",
          rc == 1 and len(fake.creates()) == 1 and not vb.load_ledger(ledger), (rc, lines))
    check("拒否: エラーの全文を出す", any("video url rejected" in l and "エラーの全文" in l for l in lines), lines)

    saved = ppb.check_kill_switch
    ppb.check_kill_switch = lambda: "buffer-auto-post-off.txt"
    try:
        fake = FakeBuffer()
        rc, lines = run_post(md, pinned, os.path.join(tmp, "switch.tsv"), fake)
        check("停止スイッチ: 何もしない", rc == 0 and not fake.calls and any("停止スイッチ" in l for l in lines), lines)
    finally:
        ppb.check_kill_switch = saved


def test_cleanup(tmp):
    ledger = os.path.join(tmp, "cleanup.tsv")
    key = "s-video-1"
    url = "https://kohaku-jikan.com/video-tmp/s-video-1.mp4"
    vb._write_rows([{"動画キー": key, "service": "twitter", "postId": "A", "投稿日時": "t", "公開URL": url, "削除日": ""},
                    {"動画キー": key, "service": "threads", "postId": "B", "投稿日時": "t", "公開URL": url, "削除日": ""}],
                   ledger)
    removed, order = [], []

    def fake_prune(out, dry_run=False):
        order.append(("prune", [r["削除日"] for r in vb.load_ledger(ledger)]))
        return 0

    def fake_rebuild(out, ledger_path=None, dry_run=False):
        order.append(("rebuild", ledger_path))
        return 0

    def run(statuses, gone_result=True, wait=False):
        lines = []
        del order[:]
        rc = vb.cmd_cleanup(ledger, wait=wait, out=lines.append, graphql=FakeBuffer(statuses=statuses),
                            today=dt.date(2026, 10, 27), sleep=lambda s: None,
                            remove=lambda k, out: removed.append(k), gone=lambda u, out, sleep: gone_result,
                            prune=fake_prune, rebuild=fake_rebuild)
        return rc, lines

    rc, lines = run({"A": ("sent", "2026-10-27T13:00:00Z"), "B": ("sending", None)})
    check("掃除: 片方が送信済みでなければ消さない", not removed and all(not r["削除日"] for r in vb.load_ledger(ledger)),
          lines)
    rc, lines = run({"A": ("sent", "x"), "B": ("sent", "y")}, gone_result=False)
    check("掃除: 404 を確かめられなければ削除日を書かない",
          removed == [key] and rc == 1 and all(not r["削除日"] for r in vb.load_ledger(ledger)), lines)
    rc, lines = run({"A": ("sent", "x"), "B": ("sent", "y")})
    check("掃除: 両方送信済み → 消して404確認後に削除日",
          rc == 0 and all(r["削除日"] == "2026-10-27" for r in vb.load_ledger(ledger)), lines)
    check("掃除（D-0342）: 404 の確認と削除日の記入の後に prune、続けて履歴の作り直しを呼ぶ",
          order == [("prune", ["2026-10-27", "2026-10-27"]), ("rebuild", ledger)], order)
    removed.clear()
    rc, lines = run({"A": ("sent", "x"), "B": ("sent", "y")})
    check("掃除: 削除日のある動画は二度と消さない", not removed and any("削除待ちの動画はありません" in l for l in lines), lines)
    check("掃除（D-0342）: 削除待ちが無くても prune と作り直しの判定は呼ぶ（片付け漏れを残さない）",
          [o[0] for o in order] == ["prune", "rebuild"], order)

    # 検証用の台帳（--ledger）では、本物の prune・作り直しを呼ばない
    lines = []
    rc = vb.cmd_cleanup(ledger, out=lines.append, graphql=FakeBuffer(), today=dt.date(2026, 10, 27), sleep=lambda s: None)
    check("掃除（D-0342）: --ledger の検証用の台帳では prune・作り直しをしない（本物を触らない）",
          rc == 0 and any("検証用の台帳" in l for l in lines), lines)

    # Buffer の post を引けない（取得失敗）は送信済みに数えず、例外で止まらない
    vb._write_rows([{"動画キー": key, "service": "twitter", "postId": "A", "投稿日時": "t", "公開URL": url, "削除日": ""}], ledger)

    def broken(document, variables=None, operation_name=None):
        raise RuntimeError("not found")
    lines = []
    removed.clear()
    rc = vb.cmd_cleanup(ledger, out=lines.append, graphql=broken, today=dt.date(2026, 10, 27), sleep=lambda s: None,
                        remove=lambda k, out: removed.append(k), gone=lambda u, out, sleep: True, prune=fake_prune, rebuild=fake_rebuild)
    check("掃除（D-0342）: post を引けなければ「取得失敗」で消さない（例外で止まらない・削除日は空のまま）",
          not removed and any("取得失敗" in l for l in lines) and not vb.load_ledger(ledger)[0]["削除日"], lines)


def _git(cwd, *args):
    import subprocess
    r = subprocess.run(["git", "-C", cwd] + list(args), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise AssertionError("git %s: %s" % (args, r.stderr))
    return r.stdout.strip()


def test_rebuild_history(tmp):
    """video-tmp の履歴の作り直し（D-0342）を、一時フォルダの bare リポジトリ（origin の代わり）とクローンで実測する（本物は触らない）"""
    base = os.path.join(tmp, "rebuild")
    remote, clone = os.path.join(base, "remote.git"), os.path.join(base, "clone")
    os.makedirs(base)
    _git(base, "init", "--bare", "-b", "main", remote)
    _git(base, "clone", remote, clone)
    for k, v in (("user.name", "test"), ("user.email", "test@example.invalid"), ("commit.gpgsign", "false")):
        _git(clone, "config", k, v)
    Path(clone, "README.md").write_text("video-tmp\n", encoding="utf-8")
    _git(clone, "add", "README.md")
    _git(clone, "commit", "-m", "Initial commit")
    _git(clone, "push", "-u", "origin", "main")
    Path(clone, ".nojekyll").write_text("", encoding="utf-8")
    Path(clone, "s-video-1.mp4").write_bytes(os.urandom(200000))
    _git(clone, "add", ".nojekyll", "s-video-1.mp4")
    _git(clone, "commit", "-m", "add: s-video-1.mp4")
    blob = _git(clone, "rev-parse", "HEAD:s-video-1.mp4")
    _git(clone, "rm", "--quiet", "s-video-1.mp4")
    _git(clone, "commit", "-m", "remove: s-video-1.mp4")
    _git(clone, "push")
    ledger = os.path.join(base, "ledger.tsv")
    url = "https://kohaku-jikan.com/video-tmp/s-video-1.mp4"
    saved = vb.VIDEO_TMP_DIR
    vb.VIDEO_TMP_DIR = clone
    try:
        vb._write_rows([{"動画キー": "s-video-1", "service": "twitter", "postId": "A", "投稿日時": "t", "公開URL": url, "削除日": ""}], ledger)
        lines = []
        rc = vb.rebuild_history(lines.append, ledger_path=ledger)
        check("作り直し: 削除日が空の行があればしない（コミットはそのまま）",
              rc == 0 and _git(clone, "rev-list", "--count", "HEAD") == "3" and any("しない" in l for l in lines), lines)
        vb._write_rows([{"動画キー": "s-video-1", "service": "twitter", "postId": "A", "投稿日時": "t", "公開URL": url, "削除日": "2026-12-06"}], ledger)
        lines = []
        rc = vb.rebuild_history(lines.append, ledger_path=ledger, dry_run=True)
        check("作り直し: dry-run は見込みだけ（コミットも origin もそのまま）",
              rc == 0 and _git(clone, "rev-list", "--count", "HEAD") == "3" and any("見込み" in l for l in lines), lines)
        Path(clone, "left.mp4").write_bytes(b"x")
        _git(clone, "add", "left.mp4")
        _git(clone, "commit", "-m", "add: left.mp4")
        lines = []
        rc = vb.rebuild_history(lines.append, ledger_path=ledger)
        check("作り直し: README.md・.nojekyll 以外が残っていれば止める（終了コード1・作り直さない）",
              rc == 1 and _git(clone, "rev-list", "--count", "HEAD") == "4", lines)
        _git(clone, "rm", "--quiet", "left.mp4")
        _git(clone, "commit", "-m", "remove: left.mp4")
        lines = []
        rc = vb.rebuild_history(lines.append, ledger_path=ledger)
        files = sorted(_git(clone, "ls-tree", "--name-only", "HEAD").splitlines())
        remote_head = _git(remote, "rev-parse", "main")
        check("作り直し: 全行に削除日 → README.md・.nojekyll だけの1本の根のコミットに作り直し、origin へ強制 push",
              rc == 0 and _git(clone, "rev-list", "--count", "HEAD") == "1" and files == [".nojekyll", "README.md"]
              and remote_head == _git(clone, "rev-parse", "HEAD") and _git(remote, "rev-list", "--count", "main") == "1", lines)
        import subprocess
        gone_blob = subprocess.run(["git", "-C", clone, "cat-file", "-e", blob], capture_output=True).returncode != 0
        check("作り直し: reflog expire と gc のあと、消した mp4 の blob がクローンに残らない・reflog も空",
              gone_blob and not _git(clone, "reflog") and any("reflog expire・gc" in l for l in lines), lines)
        lines = []
        rc = vb.rebuild_history(lines.append, ledger_path=ledger)
        check("作り直し: 2回目は「要らない」で何もしない", rc == 0 and any("要らない" in l for l in lines), lines)
        # push が拒否された場合: ローカルは作り直したまま止まる → 次回は pull せずに push からやり直す
        Path(clone, "s-video-2.mp4").write_bytes(b"v2")
        _git(clone, "add", "s-video-2.mp4")
        _git(clone, "commit", "-m", "add: s-video-2.mp4")
        _git(clone, "rm", "--quiet", "s-video-2.mp4")
        _git(clone, "commit", "-m", "remove: s-video-2.mp4")
        _git(clone, "push")
        hook = os.path.join(remote, "hooks", "pre-receive")
        Path(hook).write_text("#!/bin/sh\nexit 1\n", encoding="utf-8", newline="\n")
        lines = []
        try:
            vb.rebuild_history(lines.append, ledger_path=ledger)
            stopped = False
        except vb._Stop as e:
            stopped = "push --force" in str(e)
        check("作り直し: 強制 push が拒否されたら止める（ローカルは1本に作り直したまま・origin は3本のまま）",
              stopped and _git(clone, "rev-list", "--count", "HEAD") == "1" and _git(remote, "rev-list", "--count", "main") == "3", lines)
        os.remove(hook)
        lines = []
        rc = vb.rebuild_history(lines.append, ledger_path=ledger)
        check("作り直し: 次回は pull せずに強制 push からやり直し、origin も1本になる",
              rc == 0 and _git(remote, "rev-list", "--count", "main") == "1" and _git(remote, "rev-parse", "main") == _git(clone, "rev-parse", "HEAD"),
              lines)
    finally:
        vb.VIDEO_TMP_DIR = saved


def test_prune_guard():
    def queue(nodes):
        def graphql(document, variables=None, operation_name=None):
            if operation_name == "Account":
                return {"account": {"organizations": [{"id": "org"}]}}
            return {"posts": {"pageInfo": {"hasNextPage": False}, "edges": [{"node": n} for n in nodes]}}
        return graphql

    numbers, note = ppb.fetch_scheduled_pin_numbers(queue([
        {"id": "v", "assets": [{"source": "https://kohaku-jikan.com/video-tmp/s-video-1.mp4"}]},
        {"id": "a", "assets": [{"source": "https://kohaku-jikan.com/pin-images/pin380.jpg"}]}]))
    check("画像の掃除: 動画の投稿がキューにあれば止まる（None）", numbers is None, note)


def setup_v2(tmp, name, qa=True, gate=None, passed=True, qa_sha=None, pin_sha=None, sns_sha=None, n=2):
    """動画N（既定は2）の一式（ダミーの mp4・qa.json・動画md・Pinterest 台帳）を tmp/name/ に作る。
    *_sha は既定で現物の sha256。"no" を渡すと、その審査行に sha256 を書かない。"""
    d = os.path.join(tmp, name)
    os.makedirs(d)
    mp4 = os.path.join(d, "video-%d.mp4" % n)
    Path(mp4).write_bytes(b"dummy mp4 " + name.encode())
    actual = vb.pvp().file_sha256(mp4)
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
            l = "- 機械QA: " + qa_path.replace(os.sep, "/")
        lines.append(l)
    lines.append("- 審査: 公開可 2026-10-28" + ("" if pin_sha == "no" else " sha256:" + (pin_sha or actual)))
    lines.append("- X・Threads審査: 公開可 2026-10-28" + ("" if sns_sha == "no" else " sha256:" + (sns_sha or actual)))
    md = os.path.join(d, "video-%d.md" % n)
    Path(md).write_text("\n".join(lines) + "\n", encoding="utf-8")
    pinned = os.path.join(d, "video-posted.md")
    Path(pinned).write_text(vb.pvp().LEDGER_HEADER + "動画%d | iifuufu-no-hi-pair-cup-erabikata | 作成済み | "
                            "公開可 2026-10-28 | 2026-10-28 | %s | 2\n" % (n, actual), encoding="utf-8")
    return md, pinned, actual


def test_text_overlap(tmp):
    """投稿文の重なり（D-0306）: Buffer 側の投稿も check_review の中で止まる。動画3以降だけ。画像ピンは一時フォルダのダミー。"""
    slug = "iifuufu-no-hi-pair-cup-erabikata"
    shared = next(l.split(":", 1)[1].strip() for l in BASE_MD_TEXT.splitlines()
                  if l.startswith("- X用説明文:"))
    pins = os.path.join(tmp, "overlap-pins")
    os.makedirs(pins)
    saved = vb.pvp().PINS_DIR
    vb.pvp().PINS_DIR = pins
    try:
        for label, body in (("同じ記事の画像ピンと連続16字を超えて同じ", "説明文: " + shared + " #ペアカップ"),
                            ("画像ピンとは別の言い回し", "説明文: 夜のくつろぎ時間に、湯気の立つカップを2つ並べるだけで、ふたりの食卓が少し特別になります。")):
            for f in os.listdir(pins):
                os.remove(os.path.join(pins, f))
            Path(pins, "2026-10-01-pin-100-%s-01.md" % slug).write_text("# ピン100\n\nタイトル: 別のタイトル\n" + body + "\n", encoding="utf-8")
            md, pinned, _sha = setup_v2(tmp, "ov%d" % len(label), n=NO_SUCH_N)
            fake, stage_calls = FakeBuffer(), []
            rc, lines = run_post(md, pinned, os.path.join(tmp, "ov%d.tsv" % len(label)), fake, stage_calls=stage_calls)
            if label.startswith("同じ"):
                check("動画3: %s → createPost の前で止まる" % label,
                      rc == 1 and not fake.calls and not stage_calls
                      and any(l.startswith("  [NG]") and "言い回しを共有" in l for l in lines), lines)
                md2, pinned2, _ = setup_v2(tmp, "ov-v2", n=2)
                rc2, lines2 = run_post(md2, pinned2, os.path.join(tmp, "ov-v2.tsv"), FakeBuffer(), dry_run=True)
                check("動画2: 同じ重なりでも対象外（止めない）", rc2 == 0 and not any("言い回しを共有" in l for l in lines2), lines2)
            else:
                check("動画3: %s → 通って X・Threads に送る" % label,
                      rc == 0 and [c["channelId"] for c in fake.creates()] == ["CT", "CH"]
                      and any("投稿文の重なり" in l for l in lines), lines)
    finally:
        vb.pvp().PINS_DIR = saved


def test_gate_v2(tmp):
    other = "0" * 64
    cases = [
        ("qa.json が無い", dict(qa=False), "qa.json がありません"),
        ("gate に不合格の項目がある", dict(gate={"ai_credit_visible": True, "ai_credit_text": False}), "gate に不合格"),
        ("passed が合格でない", dict(passed=False), "passed が合格ではありません"),
        ("qa.json の mp4_sha256 が現物と違う", dict(qa_sha=other), "mp4_sha256 が現物と一致しません"),
        ("Pinterest 用の審査行の sha256 が現物と違う", dict(pin_sha=other), "sha256 が一致しません"),
        ("Pinterest 用の審査行に sha256 が無い", dict(pin_sha="no"), "sha256:<64桁> がありません"),
        ("X・Threads 用の審査行の sha256 が現物と違う", dict(sns_sha=other), "X・Threads審査行の sha256 が一致しません"),
        ("X・Threads 用の審査行に sha256 が無い", dict(sns_sha="no"), "X・Threads審査:」行に sha256"),
    ]
    for i, (label, kw, expect) in enumerate(cases):
        md, pinned, _sha = setup_v2(tmp, "gate%d" % i, **kw)
        fake, stage_calls = FakeBuffer(), []
        ledger = os.path.join(tmp, "gate%d.tsv" % i)
        rc, lines = run_post(md, pinned, ledger, fake, stage_calls=stage_calls)
        check("動画2: %s → createPost の前で止まる（終了コード1・公開も台帳も無し）" % label,
              rc == 1 and not fake.calls and not stage_calls and not os.path.exists(ledger)
              and any(l.startswith("  [NG]") and expect in l for l in lines), lines)
    md, pinned, sha = setup_v2(tmp, "gate-ok")
    fake, stage_calls = FakeBuffer(), []
    rc, lines = run_post(md, pinned, os.path.join(tmp, "gate-ok.tsv"), fake, stage_calls=stage_calls)
    check("動画2: 審査行（2本）・qa.json・現物の sha256 が一致すれば送る",
          rc == 0 and [c["channelId"] for c in fake.creates()] == ["CT", "CH"]
          and any("機械QA: gate 3項目すべて合格" in l for l in lines)
          and any("X・Threads審査: 公開可 2026-10-28・sha256 が現物と一致" in l for l in lines), lines)
    md, pinned = setup(tmp)
    rc, lines = run_post(md, pinned, os.path.join(tmp, "v1.tsv"), FakeBuffer(), dry_run=True)
    check("動画1: 機械QA・X・Threads審査行の sha256 を求めない（対象外）",
          rc == 0 and not any("機械QA" in l for l in lines), lines)


def test_hold(tmp):
    """投稿しないテストの保留（D-0308）: X・Threads も check_review（post-video-pins.py と共有）で、公開・createPost の前に止まる。
    引数なし（Pinterest 台帳にある動画をすべて対象にする形）でも同じ。release の形にすると、mp4・qa.json・審査行をそのままで送る。"""
    slug = "iifuufu-no-hi-pair-cup-erabikata"
    videos = os.path.join(tmp, "hold-videos")
    md, pinned, _sha = setup_v2(videos, slug)
    text = Path(md).read_text(encoding="utf-8")
    held = text.replace("\n- 動画ファイル:", "\n- 保留: テスト（Sho の確認待ち）\n- 動画ファイル:", 1)
    build = Path(videos, "video-2", "video-2.build.json")
    build.parent.mkdir(parents=True)
    saved = vb.pvp().VIDEOS_DIR
    vb.pvp().VIDEOS_DIR = videos
    try:
        for label, body, mode, md_arg in (("保留の行（--md）", held, "test", md), ("保留の行（引数なし）", held, "test", None),
                                          ("保留の行を手で消しても mode=test", text, "test", md), ("見送り（mode=dropped）", text, "dropped", None)):
            Path(md).write_text(body, encoding="utf-8")
            build.write_text(json.dumps({"runs": [], "mode": mode}), encoding="utf-8")
            fake, stage_calls = FakeBuffer(), []
            ledger = os.path.join(tmp, "hold.tsv")
            rc, lines = run_post(md_arg, pinned, ledger, fake, stage_calls=stage_calls)
            check("保留: %s → 公開・createPost の前で止まる（終了コード1・台帳なし）" % label,
                  rc == 1 and not fake.calls and not stage_calls and not os.path.exists(ledger)
                  and any(l.startswith("  [NG]") and ("保留" in l or "見送り" in l) for l in lines), lines)
        Path(md).write_text(text, encoding="utf-8")
        build.write_text(json.dumps({"runs": [], "mode": "released"}), encoding="utf-8")
        fake = FakeBuffer()
        rc, lines = run_post(None, pinned, os.path.join(tmp, "hold-ok.tsv"), fake)
        check("保留: release の形（行なし・mode=released）なら、作り直さずに X・Threads へ送る",
              rc == 0 and [c["channelId"] for c in fake.creates()] == ["CT", "CH"] and any("保留: なし（mode=released）" in l for l in lines), lines)
    finally:
        vb.pvp().VIDEOS_DIR = saved


def _image_ledger(path, day, count, other_day_count=0):
    rows = ["投稿日: %s %d twitter" % (day, 400 + i) for i in range(count)]
    rows += ["投稿日: 2026-10-01 %d threads" % (300 + i) for i in range(other_day_count)]
    Path(path).write_text("# 台帳（テスト用）\n" + "\n".join(rows) + "\n", encoding="utf-8")


def test_daily_limit(tmp):
    day = "2026-10-27"   # run_post の now の日付（日本時間）
    image = os.path.join(tmp, "limit-image.md")
    video = os.path.join(tmp, "limit-video.tsv")
    url = "https://kohaku-jikan.com/video-tmp/x.mp4"
    vb._write_rows([
        {"動画キー": "s-video-9", "service": "twitter", "postId": "A", "投稿日時": "2026-10-27T09:00:00+09:00",
         "公開URL": url, "削除日": ""},
        {"動画キー": "s-video-9", "service": "threads", "postId": "B", "投稿日時": "2026-10-26T15:30:00+00:00",
         "公開URL": url, "削除日": ""},   # 日本時間では 10-27 00:30
        {"動画キー": "s-video-8", "service": "twitter", "postId": "C", "投稿日時": "2026-10-27T14:59:00+00:00",
         "公開URL": url, "削除日": ""}], video)   # 日本時間では 10-27 23:59
    _image_ledger(image, day, 3, other_day_count=2)
    check("合算: 画像ピン3件＋動画3件（日本時間の日付で数える）= 6",
          ppb.count_today_posted(day, path=image, video_path=video) == 6,
          ppb.count_today_posted(day, path=image, video_path=video))
    check("合算: 別の日は数えない（10-26 は動画0件）",
          ppb.count_today_posted("2026-10-26", path=image, video_path=video) == 0)

    # 画像ピン側（main は count_today_posted(today_str) を引数なしで呼ぶ）も動画の送信を数える
    saved_loader = ppb._load_post_video_to_buffer
    saved_path = ppb.LEDGER_PATH
    mod = saved_loader()
    mod.LEDGER_PATH = video
    ppb._load_post_video_to_buffer = lambda: mod
    ppb.LEDGER_PATH = image
    try:
        check("画像ピン側の既定の数え方（引数なし）にも動画の送信が入る",
              ppb.count_today_posted(day) == 6, ppb.count_today_posted(day))
        empty = os.path.join(tmp, "limit-video-empty.tsv")
        mod.LEDGER_PATH = empty
        check("当日に動画の送信が無ければ、画像ピンだけの件数と同じ（3）", ppb.count_today_posted(day) == 3,
              ppb.count_today_posted(day))
    finally:
        ppb._load_post_video_to_buffer = saved_loader

    try:
        md, pinned = setup(tmp)
        # 動画の台帳（この動画用）に別の動画の当日分1件を入れておく
        ledger = os.path.join(tmp, "limit-run.tsv")
        vb._write_rows([{"動画キー": "s-video-9", "service": "twitter", "postId": "A",
                         "投稿日時": "2026-10-27T09:00:00+09:00", "公開URL": url, "削除日": ""}], ledger)
        _image_ledger(image, day, 28)   # 28＋動画1＋この動画2 = 31 > 30
        fake, stage_calls = FakeBuffer(), []
        rc, lines = run_post(md, pinned, ledger, fake, stage_calls=stage_calls)
        check("上限: 画像28＋動画1＋今回2 = 31 > 30 → 公開・createPost の前で止まる（保留・終了コード0）",
              rc == 0 and not fake.calls and not stage_calls and any("保留" in l for l in lines)
              and any("本日すでに送信 29件" in l for l in lines), lines)
        rc, lines = run_post(md, pinned, ledger, FakeBuffer(), dry_run=True)
        check("上限: dry-run でも同じ判定を出す", rc == 0 and any("保留" in l for l in lines), lines)
        _image_ledger(image, day, 27)   # 27＋1＋2 = 30 → 上限内
        fake = FakeBuffer()
        rc, lines = run_post(md, pinned, ledger, fake)
        check("上限: ちょうど30件なら送る", rc == 0 and len(fake.creates()) == 2, lines)
    finally:
        ppb.LEDGER_PATH = saved_path


def _post(pid, day, views, service="twitter"):
    return {"entity_id": pid, "service": service, "text": "t",
            "sent_at": "%sT01:00:00Z" % day, "metrics": [{"type": "impressions", "value": views}]}


def test_measure(tmp):
    ledger = os.path.join(tmp, "video-ledger.tsv")
    vb._write_rows([{"動画キー": "s-video-1", "service": "twitter", "postId": "V1", "投稿日時": "t", "公開URL": "u",
                     "削除日": "2026-10-27"},
                    {"動画キー": "s-video-1", "service": "threads", "postId": "V2", "投稿日時": "t", "公開URL": "u",
                     "削除日": ""}], ledger)
    check("measure: 台帳の postId を読む（削除日の有無は問わない）", ex.load_video_ids(ledger) == {"V1", "V2"},
          ex.load_video_ids(ledger))
    base = [_post("P1", "2026-10-20", 100), _post("P2", "2026-10-22", 120),
            _post("P3", "2026-10-29", 200), _post("P4", "2026-10-30", 220)]
    videos = [_post("V1", "2026-10-27", 9000), _post("V3", "2026-10-29", 9000)]   # V3 は台帳に無い（印なし）
    row = {c: "" for c in ex.COLUMNS}
    row.update({"実験ID": "EX-0003", "状態": "実行中", "種別": "ルール", "対象": "x-standalone",
                "範囲": "channel=twitter", "主指標": "x-impr-7d", "開始日": "2026-10-28",
                "判定日": "2026-11-25", "延長": "0"})
    week_end = dt.date(2026, 11, 8)
    saved = ex.VIDEO_BUFFER_LEDGER, ex.X_STANDALONE_LEDGER, ex.fetch_sent_posts
    ex.VIDEO_BUFFER_LEDGER, ex.X_STANDALONE_LEDGER = ledger, os.path.join(tmp, "none-x.tsv")
    try:
        ex.fetch_sent_posts = lambda lo, hi: ([dict(p) for p in base + videos[:1]], None)
        exps, _p, _pins, posts, source, _w = ex.collect([row], week_end, os.path.join(tmp, "none.tsv"))
        ex.fetch_sent_posts = lambda lo, hi: ([dict(p) for p in base], None)
        bare, *_ = ex.collect([row], week_end, os.path.join(tmp, "none.tsv"))
        check("measure: 動画の postId は前から外れ、動画を丸ごと抜いた場合と同じ（前2件・中央値110）",
              exps[0]["before"] == bare[0]["before"] and exps[0]["before"]["count"] == 2, (exps[0]["before"], bare[0]["before"]))
        check("measure: 後も同じ（後2件・中央値210）", exps[0]["after"] == bare[0]["after"], exps[0]["after"])
        check("measure: buffer の取得元に動画の投稿の件数", source.get("video_posts") == 1, source)
        sns = ex.build_sns_posts(posts, dt.date(2026, 11, 3))
        marked = [p for p in sns["posts"] if p["video"]]
        check("sns-posts-7d: 動画の投稿を残し video: true を付ける（standalone は false）",
              len(marked) == 1 and marked[0]["post_id"] == "V1" and not marked[0]["standalone"], sns["posts"])
        ex.fetch_sent_posts = lambda lo, hi: ([dict(p) for p in base + videos[1:]], None)
        unmarked, *_ = ex.collect([row], week_end, os.path.join(tmp, "none.tsv"))
        check("measure: 台帳に無い postId は除かない（意味を変えない）", unmarked[0]["after"]["count"] == 3,
              unmarked[0]["after"])
    finally:
        ex.VIDEO_BUFFER_LEDGER, ex.X_STANDALONE_LEDGER, ex.fetch_sent_posts = saved


def real_check(week_end):
    """本物の Buffer・台帳で、動画の postId を足す前・後・動画を抜いた場合の件数を比べる（書き込みなし）。"""
    rows = ex.load_ledger()
    ids = ex.load_video_ids()
    print("台帳の動画 postId: %s" % (", ".join(sorted(ids)) or "なし"))
    fetched = {}
    real_fetch = ex.fetch_sent_posts

    def once(lo, hi):
        if "posts" not in fetched:
            # Buffer は未来の until を受け付けないため、取得の終わりだけ今日で切る（窓の判定は week_end のまま）
            until = min(hi, dt.date.today())
            print("buffer.sent_posts: %s〜%s（週末日 %s）" % (lo, until, week_end))
            fetched["posts"], fetched["problem"] = real_fetch(lo, until)
        return [dict(p) for p in fetched["posts"]], fetched["problem"]

    ex.fetch_sent_posts = once
    saved_ids = ex.load_video_ids
    try:
        ex.load_video_ids = lambda path=None: set()
        before_add, *_ = ex.collect(rows, week_end)
        ex.load_video_ids = saved_ids
        after_add, _p, _pins, posts, source, warnings = ex.collect(rows, week_end)
        present = [p for p in fetched["posts"] if p.get("entity_id") in ids]
        print("Buffer の送信済み %d件のうち動画の投稿 %d件: %s" % (len(fetched["posts"]), len(present), [
            (p.get("entity_id"), p.get("service"), p.get("sent_at")) for p in present]))
        fetched["posts"] = [p for p in fetched["posts"] if p.get("entity_id") not in ids]
        without, *_ = ex.collect(rows, week_end)
    finally:
        ex.fetch_sent_posts, ex.load_video_ids = real_fetch, saved_ids
    for a, b, c in zip(before_add, after_add, without):
        if "before" not in b:
            print("%s %s: %s（%s）" % (b["id"], b["metric"], b.get("proposal"), b.get("reason")))
            continue
        print("%s %s: 前 足す前%d件→足した後%d件（動画を抜いた場合%d件）／後 %d件→%d件（%d件）" % (
            b["id"], b["metric"], a["before"]["count"], b["before"]["count"], c["before"]["count"],
            a["after"]["count"], b["after"]["count"], c["after"]["count"]))
        check("%s: 足した後の前・後が、動画を抜いた場合と同じ" % b["id"],
              b["before"] == c["before"] and b["after"] == c["after"])
    print("buffer: posts=%s video_posts=%s standalone_posts=%s warnings=%s" % (
        source.get("posts"), source.get("video_posts"), source.get("standalone_posts"), warnings))
    check("動画の postId に印が付く（台帳の行数ぶん・送信済みのもの）", source.get("video_posts") == len(present))


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if "--real" in sys.argv:
        i = sys.argv.index("--week-end") if "--week-end" in sys.argv else -1
        if i < 0 or i + 1 >= len(sys.argv):
            print("usage: test-video-to-buffer.py --real --week-end YYYY-MM-DD")
            return 2
        real_check(dt.date.fromisoformat(sys.argv[i + 1]))
    else:
        tmp = tempfile.mkdtemp(prefix="test-video-to-buffer-")
        saved = ppb.LEDGER_PATH
        ppb.LEDGER_PATH = os.path.join(tmp, "buffer-posted.md")   # 画像ピンの台帳（当日の件数）は空の一時ファイル
        # 本物の output/videos/・output/pins/ を引かない（check_hold の build.json・画像ピンの重なり）。空の一時フォルダへ向ける
        saved_dirs = vb.pvp().VIDEOS_DIR, vb.pvp().PINS_DIR
        vb.pvp().VIDEOS_DIR = os.path.join(tmp, "no-real-videos")
        vb.pvp().PINS_DIR = os.path.join(tmp, "no-real-pins")
        try:
            test_texts(tmp)
            test_post_and_rerun(tmp)
            test_reject_and_switch(tmp)
            test_cleanup(tmp)
            test_rebuild_history(tmp)
            test_prune_guard()
            test_measure(tmp)
            test_gate_v2(tmp)
            test_text_overlap(tmp)
            test_daily_limit(tmp)
            test_hold(tmp)
        finally:
            ppb.LEDGER_PATH = saved
            vb.pvp().VIDEOS_DIR, vb.pvp().PINS_DIR = saved_dirs
            shutil.rmtree(tmp, ignore_errors=True)
    print("TEST_%s %d件NG" % ("NG" if FAILURES else "OK", len(FAILURES)))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
