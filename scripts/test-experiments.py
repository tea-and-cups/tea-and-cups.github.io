# -*- coding: utf-8 -*-
r"""実験の台帳（experiments.py）と、週次 gateway の実験入力のテスト（S-0027 ①）。

本物の data/experiments.tsv・data/pin-daily-metrics.tsv・growth/・外部API・Codex には触れない。
一時ディレクトリに作ったダミーの台帳・提案ブロック（audit.md）・ピン日次 TSV へ experiments.py の
読み込み先を差し替え、Buffer の取得（fetch_sent_posts）をダミーの投稿を返す関数へ差し替えて、
experiments.py の関数をそのまま呼ぶ（テスト側で判定を再実装しない）。一時ディレクトリは終了時に必ず消す。

確かめること:
  1. 採用 → 実行中 → 集計 → 判定案（継続／戻し／延長）→ 戻しで設定値が既定に戻る／標準で設定値が残る
     （標準は、種別「設定」の継続判定のほか、種別「ルール」の継続判定のあと standardize でも入る）
  2. 判定までの日数の下限・KEYS に無い設定キーの拒否（台帳は書き換わらない）
  3. 範囲の当てはめ（pin>=・channel=・slug=）
  4. 延長の上限（1回）
  5. adopt --dry-run が台帳を書き換えないこと
  6. measure が Buffer を1回だけ取得し、pin-14d.json・sns-posts-7d.json の対象を正しく選ぶこと
  7. codex-gateway.py: measure が失敗したら3つの JSON を空の形で置いて続行する
  8. judge-due: 判定日が来た実験に判定案を記録する（設定の戻しで active_setting が既定に戻る・ルールの戻しは
     RULE_REVERT_NEEDED・同じ週末日の再実行で記録し直さない）／adopt の同じ対象の重複拒否（S-0027 ②）
  9. codex-gateway.py: 新しい必須節（足りない節があれば無効）・遵守確認の除去・judge-due の結果の受け取り
 10. search-ctr は記事単位（同じ記事は1つ）・1提案2本まで・同じ週の合計2本まで・EX-IL1 の7本は 2026-12-09 まで
     拒否（D-0332）／ほかの対象は今のまま／gateway の _busy_slugs が pending_rules（実験ID）の slug を台帳から拾う
 11. correct: 判定の訂正（元の判定と訂正日が根拠に残る・理由なし／無い番号／標準は拒否）
 12. codex-gateway.py の growth-audit: 全区切り・1区切り・まとめの失敗は status error と終了コード5、全成功は ok と0
 13. モデルを一覧から選んだときは【注意】なし・非対応で再試行したときは【注意】あり
 14. dist が古い・新しい・ビルド失敗の3通り
 15. gsc-ctr-28d は比較の相手つきで判定する（D-0376）: 継続／戻し／相手が取れない／変更前のクリックが0件の4例、
     相手から外す条件、率は合計どうしで出すこと

使い方:
  python site/scripts/test-experiments.py
"""

import contextlib
import datetime as dt
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ADOPT_DAY = dt.date(2026, 9, 1)     # 採用日（開始日は翌日 09-02）
WEEK_END = dt.date(2026, 9, 30)     # 判定日（09-23）を過ぎた週末日
KEY = "pin-hook-style"


def _load(file_name):
    spec = importlib.util.spec_from_file_location(
        file_name[:-3].replace("-", "_") + "_under_test", os.path.join(SCRIPT_DIR, file_name))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ex = _load("experiments.py")
gw = _load("codex-gateway.py")

FAILURES = []


def check(label, ok, detail=""):
    print("%s %s%s" % ("OK  " if ok else "NG  ", label, (" - %s" % detail) if detail and not ok else ""))
    if not ok:
        FAILURES.append(label)


def run(fn, *args, **kwargs):
    """experiments.py の cmd_* を呼び、拒否（ExperimentError）なら 1 を返す。標準出力は捨てる。"""
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            return fn(*args, **kwargs)
        except ex.ExperimentError:
            return 1


def _main_exit(argv):
    """ex.main(argv) の終了コード。引数エラー（argparse の SystemExit）は 2 を返す。標準出力・標準エラーは捨てる。"""
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        try:
            return ex.main(argv)
        except SystemExit as exc:
            return exc.code


PROPOSALS = [
    # 提案番号 種別 対象 内容 設定キー 設定値 範囲 主指標 判定までの日数
    ("P-1", "設定", "pin-hook", "先頭の一言を問いかけにする", KEY, "問いかけ", "pin>=200", "pin-impr-14d", "21"),
    ("P-2", "設定", "pin-hook", "下限未満", KEY, "x", "pin>=200", "pin-impr-14d", "20"),
    ("P-3", "設定", "pin-hook", "未登録キー", "no-such-key", "x", "pin>=200", "pin-impr-14d", "21"),
    ("P-4", "ルール", "post-text", "Xの投稿文を短くする", "", "", "channel=twitter", "x-impr-7d", "14"),
    ("P-5", "設定", "image-style", "記事を絞った一言", KEY, "B", "slug=s-a,s-b", "pin-impr-14d", "21"),
    ("P-6", "設定", "x-standalone", "対象0件", KEY, "C", "pin>=900", "pin-impr-14d", "21"),
    ("P-7", "ルール", "post-text", "X下限未満", "", "", "channel=twitter", "x-impr-7d", "13"),
    ("P-8", "ルール", "search-ctr", "descriptionを書き直す", "-", "-", "slug=s-a", "gsc-ctr-28d", "28"),
    # S-0027 ②: 同じ対象の重複拒否
    ("P-10", "設定", "pin-hook", "同じ対象の別案", KEY, "D", "pin>=300", "pin-impr-14d", "21"),
    ("P-11", "ルール", "pin-hook", "同じ対象の別案（ルール）", "-", "-", "全体", "pin-impr-14d", "21"),
    ("P-12", "ルール", "post-text", "継続判定済みの対象への新案", "-", "-", "channel=twitter", "x-impr-7d", "14"),
]


def write_audit(path):
    lines = ["# 監査", "", "## 要約", "- ダミー", "", "## 新しい実験の提案", "", "```tsv",
             "\t".join(ex.PROPOSAL_COLUMNS)]
    lines += ["\t".join(p) for p in PROPOSALS]
    lines += ["```", "", "## 改善指示", "- なし", ""]
    Path(path).write_text("\n".join(lines), encoding="utf-8")


PIN_COLUMNS = ("pin_id", "pin_number", "created_at", "date", "data_status", "impressions", "article_slug",
               "duplicate_detected")


def write_pins(path):
    """開始日前のピン 190〜199（毎日10imp）／開始後のピン 200〜204（slug s-x・毎日20imp）／
    205・206（slug s-a・毎日5imp）／207（14日の途中に PROCESSING）／208（DELETED）。"""
    rows = []

    def pin(number, created, slug, imp, status_of=lambda i: "READY"):
        for i in range(20):
            day = created + dt.timedelta(days=i)
            rows.append(("id%d" % number, str(number), created.isoformat(), day.isoformat(), status_of(i),
                         str(imp), slug, "false"))

    for k, number in enumerate(range(190, 200)):
        pin(number, dt.date(2026, 8, 10) + dt.timedelta(days=k), "s-old", 10)
    for k, number in enumerate(range(200, 205)):
        pin(number, dt.date(2026, 9, 2) + dt.timedelta(days=k), "s-x", 20)
    pin(205, dt.date(2026, 9, 3), "s-a", 5)
    pin(206, dt.date(2026, 9, 3), "s-a", 5)
    pin(207, dt.date(2026, 9, 10), "s-y", 50, lambda i: "PROCESSING" if i == 5 else "READY")
    pin(208, dt.date(2026, 9, 10), "s-y", 50, lambda i: "DELETED" if i == 0 else "READY")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\t".join(PIN_COLUMNS) + "\n")
        for r in rows:
            f.write("\t".join(r) + "\n")


def _post(service, day, value, text="本文"):
    sent = dt.datetime.combine(day, dt.time(10, 0), tzinfo=ex.JST).astimezone(dt.timezone.utc)
    metric = "impressions" if service == "twitter" else "views"
    return {"service": service, "sent_at": sent.isoformat().replace("+00:00", "Z"), "text": text,
            "metrics": [{"type": metric, "value": value}, {"type": "reactions", "value": 1},
                        {"type": "clicks", "value": 2}]}


POSTS = ([_post("twitter", dt.date(2026, 8, 19) + dt.timedelta(days=i), 10) for i in range(0, 14, 2)]
         + [_post("twitter", dt.date(2026, 9, 2) + dt.timedelta(days=i), 30, "X投稿%d\n改行" % i) for i in range(0, 22, 3)]
         + [_post("threads", dt.date(2026, 9, 18), 4)])
FETCH_CALLS = []


def fake_fetch(since, until):
    FETCH_CALLS.append((since, until))
    return list(POSTS), None


def by_id(rows, ex_id):
    return next(r for r in rows if r["実験ID"] == ex_id)


def measure(out):
    FETCH_CALLS.clear()
    rc = run(ex.cmd_measure, WEEK_END, out)
    status = json.loads((Path(out) / "experiments-status.json").read_text(encoding="utf-8"))
    return rc, {e["id"]: e for e in status["experiments"]}, status


SC_PROPOSALS = [
    ("P-21", "ルール", "search-ctr", "記事Aのtitle", "-", "-", "slug=dummy-a", "gsc-ctr-28d", "28"),
    ("P-22", "ルール", "search-ctr", "記事Bのtitle", "-", "-", "slug=dummy-b", "gsc-ctr-28d", "28"),
    ("P-23", "ルール", "search-ctr", "3本まとめて", "-", "-", "slug=dummy-a,dummy-b,dummy-c", "gsc-ctr-28d", "28"),
    ("P-24", "ルール", "search-ctr", "記事Cのtitle", "-", "-", "slug=dummy-c", "gsc-ctr-28d", "28"),
    ("P-25", "ルール", "search-ctr", "EX-IL1の対象", "-", "-", "slug=mizudashi-koucha-hozon-eisei-qa", "gsc-ctr-28d", "28"),
    ("P-26", "ルール", "search-ctr", "茶こし記事", "-", "-", "slug=tea-strainer-chakoshi-erabikata", "gsc-ctr-28d", "28"),
    ("P-27", "ルール", "pin-hook", "ピンの別案", "-", "-", "pin>=500", "pin-impr-14d", "21"),
    ("P-28", "ルール", "search-ctr", "slugなし", "-", "-", "全体", "gsc-ctr-28d", "28"),
    ("P-29", "ルール", "search-ctr", "2本", "-", "-", "slug=dummy-d,dummy-e", "gsc-ctr-28d", "28"),
]


def _sc_row(ex_id, state, target, rng, adopted, metric="gsc-ctr-28d"):
    row = {c: "" for c in ex.COLUMNS}
    row.update({"実験ID": ex_id, "状態": state, "種別": "ルール", "対象": target, "内容": "x", "範囲": rng,
                "主指標": metric, "開始日": (adopted + dt.timedelta(days=1)).isoformat(),
                "判定日": (adopted + dt.timedelta(days=29)).isoformat(), "延長": "0",
                "根拠": "採用: growth/outputs/x/audit.md P-9（%s採用）" % adopted.isoformat()})
    return row


def _adopt_msg(audit, numbers, today):
    """dry-run の adopt。(終了コード, 拒否のメッセージ) を返す。"""
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            return ex.cmd_adopt(audit, numbers, dry_run=True, today=today), ""
        except ex.ExperimentError as exc:
            return 1, str(exc)


def search_ctr_cases(tmp):
    audit = os.path.join(tmp, "audit-sc.md")
    lines = ["# 監査", "", "## 新しい実験の提案", "", "```tsv", "\t".join(ex.PROPOSAL_COLUMNS)]
    lines += ["\t".join(p) for p in SC_PROPOSALS] + ["```", ""]
    Path(audit).write_text("\n".join(lines), encoding="utf-8")
    sun = dt.date(2026, 11, 15)          # 日曜。同じ週は 11-09（月）〜11-15（日）
    after_freeze = dt.date(2026, 12, 16)
    # 実台帳と同じ形（EX-0001 pin-hook・EX-0002 search-ctr 茶こし記事）
    base = [_sc_row("EX-0001", "実行中", "pin-hook", "pin>=361", dt.date(2026, 10, 27), "pin-impr-14d"),
            _sc_row("EX-0002", "実行中", "search-ctr", "slug=tea-strainer-chakoshi-erabikata", dt.date(2026, 10, 27))]
    ex.save_ledger(base)
    before = Path(ex.LEDGER).read_bytes()
    check("[A] 実台帳型 + P(slug=dummy-a) は採用できる（EX-0002 とは別の記事）",
          _adopt_msg(audit, ["P-21"], sun)[0] == 0)
    rc, msg = _adopt_msg(audit, ["P-26"], sun)
    check("[A2] 実台帳型 + P(slug=tea-strainer-chakoshi-erabikata) は拒否（同じ記事・理由と slug を出す）",
          rc == 1 and "同じ記事" in msg and "EX-0002" in msg and "tea-strainer-chakoshi-erabikata" in msg, msg)
    rc, msg = _adopt_msg(audit, ["P-27"], sun)
    check("[F] pin-hook の新しい提案は今のまま拒否（対象 pin-hook に実行中の EX-0001）",
          rc == 1 and "対象 pin-hook" in msg and "EX-0001" in msg, msg)
    check("busy_targets: search-ctr は「search-ctr:<slug>」・ほかは対象名",
          ex.busy_targets(base) == {"pin-hook": ["EX-0001"],
                                    "search-ctr:tea-strainer-chakoshi-erabikata": ["EX-0002"]}, str(ex.busy_targets(base)))
    check("dry-run の拒否・採用で台帳は変わらない", Path(ex.LEDGER).read_bytes() == before)

    ex.save_ledger([])
    check("[B] 空の台帳 + 1回の adopt で P-21（dummy-a）・P-22（dummy-b）→ 両方採用できる",
          _adopt_msg(audit, ["P-21", "P-22"], sun)[0] == 0)
    rc, msg = _adopt_msg(audit, ["P-21", "P-21"], sun)
    check("同じ adopt で同じ記事を2回 → 2件目は拒否（new_rows も照合）", rc == 1 and "同じ記事" in msg and "dummy-a" in msg, msg)
    rc, msg = _adopt_msg(audit, ["P-21", "P-22", "P-24"], sun)
    check("同じ adopt で3本目（dummy-c）→ 週の合計オーバーで拒否", rc == 1 and "週" in msg and "dummy-c" in msg, msg)
    rc, msg = _adopt_msg(audit, ["P-23"], sun)
    check("[C] 空の台帳 + P(slug 3本) → 拒否（1提案で3本以上）", rc == 1 and "1提案" in msg and "dummy-c" in msg, msg)
    rc, msg = _adopt_msg(audit, ["P-28"], sun)
    check("search-ctr で slug の無い提案は拒否", rc == 1 and "slug=" in msg, msg)
    check("P(slug 2本) は1提案で採用できる", _adopt_msg(audit, ["P-29"], sun)[0] == 0)

    week = [_sc_row("EX-0001", "実装待ち", "search-ctr", "slug=w-a", dt.date(2026, 11, 9)),     # 月曜（同じ週の初日）
            _sc_row("EX-0002", "戻し", "search-ctr", "slug=w-b", dt.date(2026, 11, 12))]
    ex.save_ledger(week)
    rc, msg = _adopt_msg(audit, ["P-24"], sun)
    check("[D1] 今週（月曜・戻し含む）採用の search-ctr が2本 + P(slug 1本) → 拒否（週の合計オーバー）",
          rc == 1 and "週" in msg and "2026-11-09〜2026-11-15" in msg and "w-a" in msg and "dummy-c" in msg, msg)
    ex.save_ledger([dict(week[0], 状態="不採用"), week[1]])
    check("不採用の行は週の合計に数えない", _adopt_msg(audit, ["P-24"], sun)[0] == 0)
    ex.save_ledger([_sc_row("EX-0001", "実行中", "search-ctr", "slug=w-a,w-b", dt.date(2026, 11, 8))])  # 前の週の日曜
    check("[D2] 先週採用の search-ctr が2本 + P(slug 1本) → 採用できる", _adopt_msg(audit, ["P-24"], sun)[0] == 0)
    bad = _sc_row("EX-0001", "実行中", "search-ctr", "slug=w-a", dt.date(2026, 11, 8))
    bad["根拠"] = "手書きの根拠"
    ex.save_ledger([bad])
    rc, msg = _adopt_msg(audit, ["P-24"], sun)
    check("採用日の読めない search-ctr の行があれば拒否（週の合計を確かめられない）", rc == 1 and "採用日" in msg, msg)

    ex.save_ledger([])
    rc, msg = _adopt_msg(audit, ["P-25"], sun)
    check("[E1] 基準日 2026-11-15 + P(slug=mizudashi-koucha-hozon-eisei-qa) → 拒否（EX-IL1 の凍結）",
          rc == 1 and "EX-IL1" in msg and "mizudashi-koucha-hozon-eisei-qa" in msg and "2026-12-09" in msg, msg)
    check("基準日 2026-12-09（期限の当日）も拒否", _adopt_msg(audit, ["P-25"], dt.date(2026, 12, 9))[0] == 1)
    check("[E2] 基準日 2026-12-10 + 同じ提案 → 採用できる", _adopt_msg(audit, ["P-25"], dt.date(2026, 12, 10))[0] == 0)
    check("FROZEN_SLUGS は EX-IL1 の7本・期限 2026-12-09",
          len(ex.FROZEN_SLUGS) == 7 and set(ex.FROZEN_SLUGS.values()) == {dt.date(2026, 12, 9)})
    check("凍結が明けたあとも週の合計は効く（after_freeze で 3本 → 拒否）",
          _adopt_msg(audit, ["P-21", "P-22", "P-24"], after_freeze)[0] == 1)

    # [G] gateway: pending_rules（実験IDの文字列）から台帳の範囲を引いて slug を拾う
    g_dir = Path(tmp) / "gw-busy"
    g_dir.mkdir()
    g_ledger = Path(tmp) / "gw-ledger.tsv"
    ex.save_ledger([_sc_row("EX-0003", "実装待ち", "search-ctr", "slug=p-a,p-b", dt.date(2026, 11, 10)),
                    _sc_row("EX-0004", "実行中", "pin-hook", "pin>=1", dt.date(2026, 11, 10))], str(g_ledger))
    (g_dir / "experiments-status.json").write_text(json.dumps(
        {"experiments": [{"id": "EX-0002", "range": "slug=r-a"}], "pending_rules": ["EX-0003", "EX-9999"]},
        ensure_ascii=False), encoding="utf-8")
    got = gw._busy_slugs(g_dir, g_ledger)
    check("[G] gateway: _busy_slugs が実装待ちの search-ctr の slug（台帳から）と実行中の range の slug を拾う",
          got == {"p-a", "p-b", "r-a"}, str(got))


def correct_cases(tmp):
    """11. correct（判定の訂正）。"""
    def row(ex_id, state, kind, verdict):
        r = dict.fromkeys(ex.COLUMNS, "")
        r.update({"実験ID": ex_id, "状態": state, "種別": kind, "対象": "pin-hook", "範囲": "pin>=503",
                  "主指標": "pin-impr-14d", "開始日": "2026-12-07", "判定日": "2026-12-28", "延長": "0",
                  "判定": verdict, "根拠": "元の根拠", "D番号": "D-0001"})
        return r

    ex.save_ledger([row("EX-0001", "戻し", "ルール", "戻し 2027-01-02"),
                    row("EX-0002", "標準", "設定", "継続 2027-01-02"),
                    row("EX-0003", "実行中", "ルール", ""),
                    row("EX-0004", "戻し", "設定", "戻し 2027-01-02")])
    ledger_bytes = lambda: Path(ex.LEDGER).read_bytes()
    day = dt.date(2027, 1, 2)
    before = ledger_bytes()
    for label, args in (("理由が空", ("EX-0001", "継続", "  ")), ("台帳に無い実験ID", ("EX-0099", "継続", "理由")),
                        ("標準の実験", ("EX-0002", "戻し", "理由")), ("判定の無い実験", ("EX-0003", "継続", "理由")),
                        ("今の判定と同じ", ("EX-0001", "戻し", "理由"))):
        check("correct 拒否: %s（台帳は変わらない）" % label,
              run(ex.cmd_correct, *args, today=day) == 1 and ledger_bytes() == before)
    check("main: correct は --reason が無ければ引数エラー", _main_exit(["correct", "EX-0001", "継続"]) == 2)
    check("correct EX-0001 継続 は終了コード0", run(ex.cmd_correct, "EX-0001", "継続", "比較の範囲が違った", today=day) == 0)
    r1 = by_id(ex.load_ledger(), "EX-0001")
    check("訂正（ルール）: 実行中・判定は継続・根拠に元の判定と訂正日と理由・列は増えない",
          (r1["状態"], r1["判定"]) == ("実行中", "継続 2027-01-02")
          and r1["根拠"] == "元の根拠；訂正: 元の判定 戻し 2027-01-02 → 継続（訂正日 2027-01-02）: 比較の範囲が違った"
          and tuple(r1) == ex.COLUMNS, str(r1))
    check("訂正した行は standardize できる", run(ex.cmd_standardize, "EX-0001", "D-9999", today=day) == 0
          and by_id(ex.load_ledger(), "EX-0001")["状態"] == "標準")
    before = ledger_bytes()
    check("標準になったら訂正できない", run(ex.cmd_correct, "EX-0001", "戻し", "再", today=day) == 1
          and ledger_bytes() == before)
    check("訂正（設定の戻し→継続）は標準になる", run(ex.cmd_correct, "EX-0004", "継続", "理由", today=day) == 0
          and by_id(ex.load_ledger(), "EX-0004")["状態"] == "標準")


def _fake_codex(outcomes, calls):
    """gw._run_codex_exec の代役。outcomes は出力先ファイル名（拡張子なし）→ "ok"／"turn_failed"／"no_output"。
    codex は起動せず、-o の出力先へ必須節のあるダミーを書くかどうかだけを切り替える。"""
    def fake(cmd, env, timeout, input_text=None):
        path = Path(cmd[cmd.index("-o") + 1])
        calls.append(path.stem)
        outcome = outcomes.get(path.stem, "ok")
        if outcome == "turn_failed":
            return json.dumps({"type": "turn.failed", "error": {"message": "boom"}}), "", 1, False
        if outcome == "ok":
            sections = gw.REQUIRED_PART_SECTIONS + gw.REQUIRED_SUMMARY_SECTIONS
            path.write_text("\n".join("%s\n- ダミー\n" % h for h in sections), encoding="utf-8")
        return json.dumps({"type": "thread.started", "thread_id": "dummy"}), "", 0, False
    return fake


def gateway_cases(tmp):
    """12〜14. growth-audit の成否・モデルの出力・dist の鮮度。codex・ビルド・外部APIは起動しない。"""
    base = Path(tmp) / "gw-audit"
    base.mkdir()
    names = ("_run_codex_exec", "_read_prompt", "_codex_real_exe", "ensure_models_cache_consistent",
             "_codex_child_env", "_config_model", "_available_models", "_codex_cli_version", "_scan_rollout",
             "_rollout_last_token_usage", "_prepare_monthly_inputs", "_build_partitions", "_ensure_dist_fresh",
             "_build_site_for_audit", "_permanent_asset_changes", "_top_category_page", "_run_metrics",
             "_prepare_experiment_inputs", "_pick_dist_pages", "LOG_DIR", "AUDIT_OUTPUTS_DIR", "SITE_DIR",
             "SITE_DIST_DIR")
    saved = {n: getattr(gw, n) for n in names}
    real_ensure = gw._ensure_dist_fresh
    try:
        gw.LOG_DIR = base / "logs"
        gw.LOG_DIR.mkdir()
        gw.AUDIT_OUTPUTS_DIR = base / "outputs"
        gw._read_prompt = lambda *a: ("まとめ {{TARGETS}}", None)
        gw._codex_real_exe = lambda: "codex-not-launched"
        gw.ensure_models_cache_consistent = lambda: None
        gw._codex_child_env = lambda: None
        gw._config_model = lambda: "m-config"
        gw._available_models = lambda: [{"slug": "m-config"}, {"slug": "m-other"}]
        gw._codex_cli_version = lambda: "0.0.0"
        gw._scan_rollout = lambda thread_id: {"truncated": 0, "view_image": 0}
        gw._rollout_last_token_usage = lambda thread_id: None
        gw._prepare_monthly_inputs = lambda *a: []
        gw._ensure_dist_fresh = lambda: {"ok": True, "built": False, "elapsed": 0, "reason": None}
        gw._build_partitions = lambda *a: [{"name": n, "chars": 1, "images": 0, "lines": ["- x"], "count": 1}
                                           for n in ("A-1", "A-2", "A-3")]

        def audit(label, outcomes):
            calls, out = [], io.StringIO()
            gw._run_codex_exec = _fake_codex(outcomes, calls)
            target = gw.AUDIT_OUTPUTS_DIR / label / "audit.md"
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                code = gw.run_growth_audit("growth-audit", "unused.md", str(target), mode="monthly",
                                           month="2026-12")
            last = json.loads(out.getvalue().strip().splitlines()[-1])
            return code, last["status"], calls

        for failure in ("turn_failed", "no_output"):
            code, status, calls = audit("all-" + failure, {n: failure for n in ("A-1", "A-2", "A-3", "audit")})
            check("growth-audit: 全区切りが失敗（%s）→ status error・終了コード5・まとめは実行しない" % failure,
                  (code, status) == (5, "error") and "audit" not in calls, str((code, status, calls)))
        code, status, calls = audit("one", {"A-2": "no_output"})
        check("growth-audit: 1区切りだけ失敗 → status error・終了コード5・まとめは実行しない",
              (code, status, calls) == (5, "error", ["A-1", "A-2"]), str((code, status, calls)))
        code, status, calls = audit("summary", {"audit": "turn_failed"})
        check("growth-audit: まとめだけ失敗 → status error・終了コード5",
              (code, status, calls) == (5, "error", ["A-1", "A-2", "A-3", "audit"]), str((code, status, calls)))
        code, status, calls = audit("ok", {})
        check("growth-audit: 全成功 → status ok・終了コード0",
              (code, status, calls) == (0, "ok", ["A-1", "A-2", "A-3", "audit"]), str((code, status, calls)))

        # 13. モデル
        gw._config_model = lambda: "m-gone"
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            picked = gw._select_model(None, "m-gone")
        check("一覧から選んだときは1行出し、【注意】は付けない",
              picked == "m-config" and len(out.getvalue().strip().splitlines()) == 1
              and "【注意】" not in out.getvalue(), out.getvalue())
        replies = iter(["The 'm-config' model is not supported when using Codex with a ChatGPT account.", ""])
        gw._run_codex_exec = lambda cmd, env, timeout, input_text=None: (next(replies), "", 1, False)
        results = iter([(False, None), (True, None)])
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            result = gw._exec_with_model_fallback(lambda m: ["x"], None, "m-config", None,
                                                  gw.LOG_DIR / "retry.jsonl", 1, lambda s: next(results))
        check("非対応で再試行したときは【注意】を出し、ok は2回目の結果",
              result["ok"] and result["retried"] and "【注意】" in out.getvalue(), out.getvalue())

        # 14. dist の鮮度
        gw._ensure_dist_fresh = real_ensure
        gw.SITE_DIR = base / "site"
        gw.SITE_DIST_DIR = gw.SITE_DIR / "dist"
        (gw.SITE_DIR / "src" / "content").mkdir(parents=True)
        gw.SITE_DIST_DIR.mkdir()
        source = gw.SITE_DIR / "src" / "content" / "a.md"
        source.write_text("a", encoding="utf-8")
        index = gw.SITE_DIST_DIR / "index.html"
        index.write_text("x", encoding="utf-8")
        builds = []
        outcome = {"ok": True}

        def fake_build():
            builds.append(1)
            return {"ok": outcome["ok"], "elapsed": 1, "reason": None if outcome["ok"] else "rc=1 boom"}

        gw._build_site_for_audit = fake_build
        now = time.time()
        stamp = lambda p, t: os.utime(p, (t, t))
        for p in (source, source.parent, source.parent.parent):
            stamp(p, now - 100)
        stamp(index, now)
        state = gw._ensure_dist_fresh()
        check("dist が新しい → ビルドしない", state["ok"] and not state["built"] and not builds, str(state))
        stamp(source, now + 100)
        with contextlib.redirect_stderr(io.StringIO()) as err:
            state = gw._ensure_dist_fresh()
        check("dist が古い → ビルドする", state["ok"] and state["built"] and len(builds) == 1
              and "【注意】" not in err.getvalue(), str(state))
        outcome["ok"] = False
        with contextlib.redirect_stderr(io.StringIO()) as err:
            state = gw._ensure_dist_fresh()
        check("ビルド失敗 → 止めずに【注意】を出す", not state["ok"] and "【注意】" in err.getvalue(), str(state))

        gw._permanent_asset_changes = lambda *a: []
        gw._top_category_page = lambda d: (None, "x")
        lines = [l for i in gw._monthly_s_items(gw.AUDIT_OUTPUTS_DIR / "m" / "audit.md", "2026-12", state)
                 for l in i["lines"]]
        check("ビルド失敗 → 月次の区切りの入力に「dist は古い」の1行", len(lines) == 1 and "dist は古い" in lines[0],
              str(lines))
        gw._run_metrics = lambda args: (None, "", "dummy")
        gw._prepare_experiment_inputs = lambda *a: []
        gw._pick_dist_pages = lambda *a: (None, None, "x")
        with contextlib.redirect_stderr(io.StringIO()):
            weekly = gw._prepare_weekly_inputs(base / "weekly-inputs", "2026-12-21", "2026-12-27")
        lines = [l for i in weekly["items"] for l in i["lines"] if "dist は古い" in l]
        check("ビルド失敗 → 週次の区切りの入力に「dist は古い」の1行", len(lines) == 1, str(lines))
    finally:
        for n, value in saved.items():
            setattr(gw, n, value)


def search_mom_cases(tmp):
    """15. 月次の「検索の前月比」と記事着地（2027-01-02）。小さなダミーの値だけで、外部APIは起動しない。"""
    st = lambda i, c, p=5.0: {"i": i, "c": c, "pw": p * i}
    # クリックの増減の内訳: 前月が無い記事・表示が0の記事・対象月に公開した記事があっても、合計が全体の増減と合う
    prev = {"a": st(100, 10), "b": st(50, 5), "zero": st(0, 0), "gone": st(20, 2)}
    cur = {"a": st(200, 8), "b": st(0, 0), "zero": st(30, 1), "late": st(10, 1), "new": st(40, 4)}
    got = gw._click_breakdown(prev, cur, {"new"}, 20, 17, 2, 1)
    parts = got["impression"] + got["ctr"] + got["new"] + got["other"] + got["unknown"]
    check("検索の前月比: クリックの内訳の合計が全体の増減と合う（合わない分は不明）",
          got["total"] == -3 and abs(parts - got["total"]) < 0.051 and got["new"] == 4 and got["other"] == -1,
          str(got))
    got = gw._click_breakdown({"a": st(100, 10)}, {"a": st(200, 12)}, set(), 10, 12, 0, 0)
    check("検索の前月比: 表示の分=表示の差×前月のクリック率・率の分=率の差×対象月の表示",
          (got["impression"], got["ctr"], got["unknown"]) == (10.0, -8.0, 0.0), str(got))
    got = gw._click_breakdown(prev, cur, {"new"}, None, None, 0, 0)
    check("検索の前月比: 全体の値が無ければ全体の増減と不明は出さない", got["total"] is None and got["unknown"] is None,
          str(got))

    base = "https://kohaku-jikan.com/posts/a/"
    agg = gw._agg_rows([{"page": base, "impressions": 100, "clicks": 3, "position": 6.0},
                        {"page": base + "#q1", "impressions": 40, "clicks": 1, "position": 2.0}],
                       lambda r: gw._page_key(r["page"]))
    got = agg[("記事", "a")]
    check("検索の前月比: #付きURLの行は表示と順位を数えず、クリックだけを記事に足す",
          len(agg) == 1 and (got["i"], got["c"], got["pw"]) == (100, 4, 600.0), str(agg))

    groups_p = {"old": st(100, 10), "other": st(0, 0)}
    groups_c = {"old": st(150, 9), "new": st(50, 1), "other": st(0, 0)}
    mix = gw._mix_decompose(groups_p, groups_c)
    check("検索の前月比: クリック率の内訳の合計が全体の変化と合う（前月の無い群・表示0の群を含む）",
          abs(sum(a + b for a, b in mix.values()) - (10 / 200 - 10 / 100)) < 1e-9, str(mix))
    check("検索の前月比: 前月の表示が0なら内訳を出さない", gw._mix_decompose({"x": st(0, 0)}, groups_c) is None)

    def data(pages_prev, pages_cur, **over):
        base = {"prev_ym": "2031-04", "cur_ym": "2031-05", "days": 30, "day_counts": "x",
                "total_prev": st(1000, 30), "total_cur": st(1500, 20), "pages_prev": pages_prev,
                "pages_cur": pages_cur, "queries_prev": {"q1": st(10, 1), "q2": st(0, 0)},
                "queries_cur": {"q1": st(20, 0, 12.0), "q3": st(5, 1, 30.0)},
                "qp_prev": {("s000", "q1"): st(10, 1)}, "qp_cur": {("s000", "q1"): st(20, 0)},
                "published": {"new": "2031-05-02"}, "marks": lambda s: "", "notes": []}
        base.update(over)
        return base

    few = data({("記事", "s000"): st(10, 3), ("記事", "z"): st(0, 0)},
               {("記事", "s000"): st(0, 0), ("記事", "new"): st(9, 2), ("他", "u"): st(3, 0)})
    text = gw._search_mom_text(few)
    check("検索の前月比: 表示0の記事・前月の無い記事があっても本文ができる",
          "| s000 | 10→0 | 3→0 |" in text and "| new | 0→9 | 0→2 |" in text and "不明" in text, text)

    def many(n):
        pages_prev = {("記事", "s%03d-%s" % (i, "x" * 30)): st(100 + i, 20) for i in range(n)}
        pages_cur = {k: st(v["i"], 1 if i % 2 else 40) for i, (k, v) in enumerate(pages_prev.items())}
        words = {(k[1], "検索語%d %s" % (j, "あ" * 60)): st(9, 1) for k in pages_prev for j in range(8)}
        return data(pages_prev, pages_cur, qp_prev=words, qp_cur=words)

    small, large = gw._search_mom_text(many(30)), gw._search_mom_text(many(400))
    check("検索の前月比: 記事が増えても行数は増えない", small.count("\n") == large.count("\n"),
          "%d %d" % (small.count("\n"), large.count("\n")))
    empty = gw._search_mom_text(data(None, None, total_prev=None, total_cur=None, queries_prev=None,
                                     queries_cur=None, qp_prev=None, qp_cur=None))
    check("検索の前月比: 全部取れなくても止まらず「取得できなかった」を書く", "取得できなかった" in empty, empty)

    saved = {n: getattr(gw, n) for n in ("_run_metrics", "_prepare_experiment_inputs", "_write_article_diffs",
                                         "_latest_weekly_sns", "_build_reach_channels", "_build_ctr_candidates",
                                         "_build_query_gaps", "_build_prev_queue_results", "_search_mom_data")}
    try:
        calls = []

        def paged(args):
            start = int(args[args.index("--start-row") + 1])
            calls.append(start)
            rows = [{"n": i} for i in range(250)][start:start + 100]
            return {"status": "ok", "data": {"series": rows}}, "", None

        gw._run_metrics = paged
        rows, problem, capped = gw._fetch_all_rows(["x"])
        check("分割取得: 100行ずつ取り切る", len(rows) == 250 and problem is None and not capped
              and calls == [0, 100, 200], str((len(rows), calls)))

        def broken(service):
            def run_metrics(args):
                if args[0] == service:
                    return None, "", "boom-%s" % service
                return {"status": "ok", "data": {"series": []}}, "{}", None
            return run_metrics

        gw._prepare_experiment_inputs = lambda *a: []
        gw._write_article_diffs = lambda *a: None
        gw._latest_weekly_sns = lambda *a: None
        gw._build_reach_channels = lambda *a: "x\n"
        gw._build_ctr_candidates = lambda *a: "x\n"
        gw._build_query_gaps = lambda *a: "x\n"
        gw._build_prev_queue_results = lambda *a: "x\n"
        for service, name in (("gsc", "search-mom.md"), ("ga4", "reach-pages.md")):
            gw._run_metrics = broken(service)
            out_dir = Path(tmp) / ("mom-%s" % service)
            with contextlib.redirect_stderr(io.StringIO()):
                files = gw._prepare_monthly_inputs(out_dir, "2026-12")
            body = (out_dir / name).read_text(encoding="utf-8")
            check("月次の入力: %s の取得が失敗しても全体は止まらず、%s に「取得できなかった」と書く" % (service, name),
                  len(files) >= len(gw.MONTHLY_INPUT_FILES) and "取得できなかった" in body, body)

        def crash(ym):
            raise KeyError("boom")

        gw._search_mom_data = crash
        with contextlib.redirect_stderr(io.StringIO()):
            body = gw._build_search_mom("2026-12")
        check("月次の入力: 集計が例外でも止まらず「取得できなかった」と書く", "取得できなかった" in body, body)
    finally:
        for n, value in saved.items():
            setattr(gw, n, value)


def _gsc(**pages):
    """{slug: (クリック, 表示)} を fetch_gsc_by_page の戻り値の形にする（slug の _ は - にする）。"""
    return {k.replace("_", "-"): {"clicks": c, "impressions": i} for k, (c, i) in pages.items()}


def ctr_compare_cases(tmp):
    """15. gsc-ctr-28d の判定（比較の相手つき・D-0376）。GSC・公開日・title の変更は差し替え、通信も git も呼ばない。"""
    saved = (ex.fetch_gsc_by_page, ex.load_published_dates, ex.changed_title_desc_slugs)
    old_day, week_end = dt.date(2026, 8, 1), dt.date(2026, 10, 1)
    start = dt.date(2026, 9, 2)      # 前 08-05〜09-01／後 09-02〜09-29

    def led(ex_id, rng, state="実行中", verdict="", begin=start, target="search-ctr"):
        r = dict.fromkeys(ex.COLUMNS, "")
        r.update({"実験ID": ex_id, "状態": state, "種別": "ルール", "対象": target, "範囲": rng, "主指標": "gsc-ctr-28d",
                  "開始日": begin.isoformat(), "判定日": (begin + dt.timedelta(days=28)).isoformat(), "延長": "0",
                  "判定": verdict, "根拠": "後が前より上なら継続（古い比べ方の基準の文）"})
        return r

    def judge(before, after, rows=None, dates=None, changed=()):
        ex.fetch_gsc_by_page = lambda lo, hi: (before if hi < start else after, None)
        ex.load_published_dates = lambda posts_dir=None: dict(dates if dates is not None
                                                              else {s: old_day for s in before})
        ex.changed_title_desc_slugs = lambda lo, hi: set(changed)
        ex.save_ledger(rows or [led("EX-0001", "slug=t-a")])
        ledger = Path(ex.LEDGER).read_bytes()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = ex.cmd_judge_due(week_end, today=week_end)
        return rc, out.getvalue(), ex.load_ledger()[0], Path(ex.LEDGER).read_bytes() == ledger

    try:
        # 相手は 10% → 7%（後÷前 0.70）。率の平均ではなく合計どうし（o-small の 100% は重くならない）
        before = _gsc(t_a=(10, 1000), o_big=(99, 999), o_small=(1, 1))
        after = _gsc(t_a=(9, 1000), o_big=(70, 999), o_small=(0, 1))
        rc, out, row, _same = judge(before, after)
        check("比較の相手つき・継続: 対象 0.90（前後だけなら下がっている）÷相手 0.70 = 1.286 → 継続",
              rc == 0 and row["判定"] == "継続 2026-10-01" and "対象0.900・相手0.700・比1.286 → 継続" in out, out)
        check("判定の行に、対象の前後のクリック・表示・率と相手の本数・値、D番号が出る（根拠にも残り、列は増えない）",
              all(w in row["根拠"] for w in ("比較の相手つきで判定（D-0376）", "対象 前[クリック10・表示1000・CTR 1.00%]",
                                              "後[クリック9・表示1000・CTR 0.90%]",
                                              "相手2本 前[クリック100・表示1000・CTR 10.00%]",
                                              "後[クリック70・表示1000・CTR 7.00%]"))
              and tuple(row) == ex.COLUMNS, row["根拠"])

        rc, out, row, _same = judge(before, _gsc(t_a=(5, 1000), o_big=(70, 999), o_small=(0, 1)))
        check("比較の相手つき・戻し: 対象 0.50 ÷相手 0.70 = 0.714 → 戻し・RULE_REVERT_NEEDED",
              rc == 0 and row["状態"] == "戻し" and "比0.714 → 戻し" in out and "RULE_REVERT_NEEDED EX-0001" in out, out)

        rc, out, row, _same = judge(before, _gsc(t_a=(7, 1000), o_big=(70, 999), o_small=(0, 1)))
        check("比がちょうど 1.0 は継続", row["判定"] == "継続 2026-10-01" and "比1.000 → 継続" in out, out)

        rc, out, row, same = judge(before, after, changed=("o-big", "o-small"))
        check("相手が取れない → 判定できない・理由が出る・台帳は変わらない",
              rc == 0 and same and "JUDGE_DUE_SKIP EX-0001（判定できない: 比較の相手が取れない（条件に当てはまる記事が0本））" in out
              and "judged=0" in out, out)

        rc, out, row, same = judge(_gsc(t_a=(0, 1000), o_big=(99, 999)), _gsc(t_a=(9, 1000), o_big=(70, 999)))
        check("変更前のクリックが0件 → 判定できない・理由が出る・台帳は変わらない",
              rc == 0 and same and "判定できない: 対象の変更前のクリックが0件" in out
              and "継続" not in out and "戻し" not in out, out)

        rc, out, row, same = judge(before, _gsc(o_big=(70, 999)))
        check("後の期間に対象の表示が無い → 判定できない", same and "前と後の両方の検索の表示が無い" in out, out)
        rc, out, row, same = judge(before, _gsc(t_a=(9, 1000), o_big=(0, 999)))
        check("相手の後のクリックが0件 → 判定できない", same and "相手の後のクリックが0件" in out, out)

        # 相手から外すもの: 公開日が前の初日以降／title・description を変えた／期間が重なる search-ctr の実験の対象／
        # 片方の期間にしか表示が無い／公開中でない（dates に無い）
        names = dict(t_a=(10, 1000), o_ok=(100, 1000), o_new=(50, 100), o_edit=(50, 100), o_ex=(50, 100),
                     o_done=(50, 100), o_rej=(100, 1000), o_past=(100, 1000), o_one=(50, 100), o_draft=(50, 100))
        before_all = _gsc(**names)
        after_all = _gsc(**{k: v for k, v in names.items() if k != "o_one"})
        dates = {s: old_day for s in before_all if s != "o-draft"}
        dates["o-new"] = dt.date(2026, 8, 5)          # 前の期間の初日（08-05）は「より前」ではない
        rows = [led("EX-0001", "slug=t-a"),
                led("EX-0002", "slug=o-ex", begin=dt.date(2026, 9, 20)),
                led("EX-0003", "slug=o-done", state="標準", verdict="継続 2026-08-10", begin=dt.date(2026, 7, 10)),
                led("EX-0004", "slug=o-rej", state="不採用"),
                led("EX-0005", "slug=o-past", state="標準", verdict="継続 2026-08-01", begin=dt.date(2026, 7, 1))]
        ex.fetch_gsc_by_page = lambda lo, hi: (before_all if hi < start else after_all, None)
        ex.load_published_dates = lambda posts_dir=None: dict(dates)
        ex.changed_title_desc_slugs = lambda lo, hi: {"o-edit"}
        entry = ex.build_status(rows, week_end, {}, [], [])[0][0]
        check("相手は条件をすべて満たす記事だけ（不採用の実験と、前の期間より前に終わった実験の記事は含める）",
              entry["comparison"]["before"]["count"] == 3
              and entry["comparison"]["before"]["impressions"] == 3000
              and entry["comparison"]["pages"] == ["o-ok", "o-past", "o-rej"], str(entry["comparison"]))

        ex.fetch_gsc_by_page = lambda lo, hi: ({}, "timeout")
        ex.save_ledger([led("EX-0001", "slug=t-a")])
        warnings = []
        entry = ex.build_status(ex.load_ledger(), week_end, {}, [], warnings)[0][0]
        check("GSC が取れないときは 延長・戻し にせず 判定できない（理由と警告が出る）",
              entry["proposal"] == "判定できない" and "取得できなかった" in entry["reason"] and len(warnings) == 2, str(entry))
        ex.fetch_gsc_by_page = lambda lo, hi: (before if hi < start else after, None)
        ex.load_published_dates = lambda posts_dir=None: {s: old_day for s in before}

        def broken(lo, hi):
            raise RuntimeError("git log: boom")

        ex.changed_title_desc_slugs = broken
        entry = ex.build_status(ex.load_ledger(), week_end, {}, [], [])[0][0]
        check("title の変更を調べられないときは 判定できない", entry["proposal"] == "判定できない"
              and "boom" in entry["reason"], str(entry))
        ex.changed_title_desc_slugs = lambda lo, hi: set()
        entry = ex.build_status(ex.load_ledger(), dt.date(2026, 9, 20), {}, [], [])[0][0]
        check("判定日の前は 途中（向きを確定させない）", entry["proposal"] == "途中", str(entry))
    finally:
        ex.fetch_gsc_by_page, ex.load_published_dates, ex.changed_title_desc_slugs = saved

    posts = Path(tmp) / "posts-dates"
    posts.mkdir()
    for name, status in (("p-a", "published"), ("p-b", "draft")):
        (posts / (name + ".md")).write_text("---\ntitle: x\ndate: 2026-08-01\nstatus: %s\n---\n本文\ndate: 2020-01-01\n"
                                            % status, encoding="utf-8")
    real = _load("experiments.py")   # 前のテストが ex.load_published_dates を差し替えたままなので読み直す
    got = real.load_published_dates(str(posts))
    check("公開日は status: published の記事の frontmatter から読む", list(got.items()) == [("p-a", old_day)], str(got))


def fragment_cases():
    """#付きURL の行がある場合の数え方（D-0373）。取得は差し替え、通信しない。"""
    gm = _load("growth-metrics.py")
    base = "https://kohaku-jikan.com/posts/a/"

    def row(page, i, c, pos, query=None):
        rec = {"page": page, "impressions": i, "clicks": c, "position": pos, "ctr": c / i}
        return dict(rec, query=query) if query else rec

    series = [row(base, 100, 3, 6.0, "q"), row(base + "#h1", 40, 1, 2.0, "q"), row(base + "#h2", 10, 0, 1.0, "q"),
              row(base + "#h1", 5, 2, 3.0, "only-fragment"), {"date": "2026-11-01", "impressions": 7, "clicks": 1}]
    original = json.dumps(series)
    folded = gw.fold_fragment_rows(series)
    by_key = {(r.get("query"), r.get("page")): r for r in folded}
    got = by_key[("q", base)]
    check("畳み込み: 表示と順位は#の行を数えず、クリックだけを足し、ctrを出し直す",
          (got["impressions"], got["clicks"], got["position"], got["ctr"]) == (100, 4, 6.0, 0.04), str(got))
    got = by_key[("only-fragment", base)]
    check("畳み込み: 記事の行が無い組は表示0・クリックだけを持ち末尾に置く",
          (got["impressions"], got["clicks"], got["position"]) == (0, 2, None) and folded[-1] is got, str(folded))
    check("畳み込み: ページの無い行はそのまま・入力は書き換えない・2回かけても同じ",
          by_key[(None, None)] == series[-1] and json.dumps(series) == original
          and gw.fold_fragment_rows(folded) == folded, str(folded))

    api = [dict(keys=[base], impressions=10, clicks=1, ctr=0.1, position=5.0),
           dict(keys=[base + "#h"], impressions=30, clicks=1, ctr=0.03, position=1.0)]
    got = gm._fold_gsc_rows(api, ["page"])
    check("broker: API の行（keys）のまま畳み、#の行の表示が記事の行より多くても記事の値を保つ",
          got == [dict(keys=[base], impressions=10, clicks=2, ctr=0.2, position=5.0)], str(got))
    check("broker: --fold-fragments はページ別と検索語×ページ別だけが受け付ける",
          [op for op, spec in gm.ALLOWED_OPERATIONS.items() if "fold_fragments" in spec["accepts"]]
          == ["gsc.search_analytics_by_page", "gsc.search_analytics_by_query_page"])

    exp = _load("experiments.py")  # 前のテストが ex.fetch_gsc_by_page を差し替えたままなので読み直す
    saved = gw._run_metrics
    calls = []

    def ex_metrics(args):
        calls.append(args)
        return dict(data=dict(series=[])), None

    def gw_metrics(args):
        calls.append(args)
        return dict(status="ok", data=dict(series=[])), "", None

    try:
        exp._run_metrics, gw._run_metrics = ex_metrics, gw_metrics
        exp.fetch_gsc_by_page(dt.date(2026, 11, 1), dt.date(2026, 11, 28))
        gw._gsc_by_page("2026-11-01", "2026-11-28")
        gw._build_query_gaps(("2026-11-01", "2026-11-28"), 0)
    finally:
        gw._run_metrics = saved
    check("実験の測定・監査の入力は --fold-fragments を付けて取る",
          len(calls) == 3 and all("--fold-fragments" in c for c in calls), str(calls))
    check("実験の測定は全行を1回で取る（--all-rows・受け付けるのはページ別だけ）",
          "--all-rows" in calls[0] and "--limit" not in calls[0]
          and [op for op, spec in gm.ALLOWED_OPERATIONS.items() if "all_rows" in spec["accepts"]]
          == ["gsc.search_analytics_by_page"], str(calls[0]))


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="test-experiments-")
    try:
        ex.LEDGER = os.path.join(tmp, "experiments.tsv")
        ex.PIN_DAILY_METRICS_TSV = os.path.join(tmp, "pins.tsv")
        ex.PINS_DIR = os.path.join(tmp, "no-pins")
        ex.KEYS = (KEY,)
        real_narrow = ex.NARROW_EXPERIMENTS
        ex.NARROW_EXPERIMENTS = {}   # 以下の台帳の EX-0004/0005 は試験用の行。本物の絞り込み対象と取り違えない
        ex.fetch_sent_posts = fake_fetch
        ex.save_ledger([])
        audit = os.path.join(tmp, "audit.md")
        write_audit(audit)
        write_pins(ex.PIN_DAILY_METRICS_TSV)
        ledger_bytes = lambda: Path(ex.LEDGER).read_bytes()

        # --- 5. dry-run は台帳を書き換えない ---
        before = ledger_bytes()
        check("adopt --dry-run は終了コード0", run(ex.cmd_adopt, audit, ["P-1"], dry_run=True, today=ADOPT_DAY) == 0)
        check("adopt --dry-run は台帳を書き換えない", ledger_bytes() == before)

        # --- 2. 下限日数・未登録キーの拒否 ---
        check("pin-impr-14d の判定まで20日（下限21）は拒否", run(ex.cmd_adopt, audit, ["P-2"], today=ADOPT_DAY) == 1)
        check("x-impr-7d の判定まで13日（下限14）は拒否", run(ex.cmd_adopt, audit, ["P-7"], today=ADOPT_DAY) == 1)
        check("KEYS に無い設定キーは拒否", run(ex.cmd_adopt, audit, ["P-3"], today=ADOPT_DAY) == 1)
        check("拒否のあとも台帳は空のまま", ledger_bytes() == before)
        check("ブロックに無い提案番号は拒否", run(ex.cmd_adopt, audit, ["P-99"], today=ADOPT_DAY) == 1)

        # --- 1. 採用 → 実行中 ---
        check("adopt P-1 P-4 P-5 P-6 は終了コード0",
              run(ex.cmd_adopt, audit, ["P-1", "P-4", "P-5", "P-6"], today=ADOPT_DAY) == 0)
        rows = ex.load_ledger()
        check("採番は EX-0001〜EX-0004", [r["実験ID"] for r in rows] == ["EX-0001", "EX-0002", "EX-0003", "EX-0004"])
        r1 = by_id(rows, "EX-0001")
        check("設定は実行中で入り、開始日=採用日の翌日・判定日=開始日+21日",
              (r1["状態"], r1["開始日"], r1["判定日"], r1["延長"]) == ("実行中", "2026-09-02", "2026-09-23", "0"))
        check("ルールは実装待ちで入る", by_id(rows, "EX-0002")["状態"] == "実装待ち")
        check("同じ提案の二重採用は拒否", run(ex.cmd_adopt, audit, ["P-1"], today=ADOPT_DAY) == 1)
        check("start: 実装待ち→実行中（判定日は開始日+14日）",
              run(ex.cmd_start, "EX-0002", today=ADOPT_DAY) == 0
              and (by_id(ex.load_ledger(), "EX-0002")["状態"], by_id(ex.load_ledger(), "EX-0002")["判定日"])
              == ("実行中", "2026-09-16"))
        check("start: 実行中の行には使えない", run(ex.cmd_start, "EX-0001", today=ADOPT_DAY) == 1)

        # --- 3. 範囲の当てはめ ---
        check("pin>=200: 200 は当てはまる", ex.range_matches("pin>=200", pin=200))
        check("pin>=200: 199 は当てはまらない", not ex.range_matches("pin>=200", pin=199))
        check("pin>=200＋channel=twitter: twitter は当てはまる",
              ex.range_matches("pin>=200＋channel=twitter", pin=250, channel="twitter"))
        check("pin>=200＋channel=twitter: threads は当てはまらない",
              not ex.range_matches("pin>=200＋channel=twitter", pin=250, channel="threads"))
        check("slug=s-a,s-b: s-b は当てはまる", ex.range_matches("slug=s-a,s-b", slug="s-b"))
        check("slug=s-a,s-b: s-c は当てはまらない", not ex.range_matches("slug=s-a,s-b", slug="s-c"))
        check("値の無い次元の条件は当てはまらない（設定の適用）", not ex.range_matches("channel=twitter", pin=1))
        try:
            ex.parse_range("foo=1")
            check("不正な範囲は拒否", False)
        except ex.ExperimentError:
            check("不正な範囲は拒否", True)
        check("active_setting: pin=201 は EX-0001 の値", ex.active_setting(KEY, pin=201, default="既定") == "問いかけ")
        check("active_setting: pin=150 は既定", ex.active_setting(KEY, pin=150, default="既定") == "既定")
        check("active_setting: slug=s-a は新しい EX-0003 の値",
              ex.active_setting(KEY, pin=201, slug="s-a", default="既定") == "B")

        # --- 1. 集計 → 判定案 ---
        out = os.path.join(tmp, "out")
        rc, st, status = measure(out)
        check("measure は終了コード0で3つの JSON を書く",
              rc == 0 and all((Path(out) / n).is_file() for n in ("experiments-status.json", "pin-14d.json", "sns-posts-7d.json")))
        check("Buffer の取得は1回だけ", len(FETCH_CALLS) == 1, str(FETCH_CALLS))
        e1 = st.get("EX-0001", {})
        check("EX-0001（pin>=200 の確定7枚・後 280 ＞ 前 140）の判定案は継続",
              (e1.get("proposal"), e1.get("after", {}).get("median"), e1.get("before", {}).get("median"),
               e1.get("after", {}).get("count"), e1.get("before", {}).get("count"), e1.get("after", {}).get("pending"))
              == ("継続", 280, 140, 7, 7, 2), str(e1))
        e3 = st.get("EX-0003", {})
        check("EX-0003（slug=s-a・後 70 ≦ 前 140）の判定案は戻し",
              (e3.get("proposal"), e3.get("after", {}).get("count"), e3.get("before", {}).get("pins")) == ("戻し", 2, [198, 199]), str(e3))
        e2 = st.get("EX-0002", {})
        check("EX-0002（X・後 30 ＞ 前 10）の判定案は継続",
              (e2.get("proposal"), e2.get("before", {}).get("median"), e2.get("after", {}).get("median")) == ("継続", 10, 30), str(e2))
        e4 = st.get("EX-0004", {})
        check("EX-0004（対象0件・延長0）の判定案は延長", e4.get("proposal") == "延長", str(e4))
        pin14 = json.loads((Path(out) / "pin-14d.json").read_text(encoding="utf-8"))
        confirmed = {p["pin_number"]: p["impressions_14d"] for p in pin14["pins"]}
        pending = {p["pin_number"]: p["reason"] for p in pin14["pending"]}
        check("pin-14d.json: 直近4週（09-03〜）作成・14日確定のピンだけ",
              sorted(confirmed) == [201, 202, 203, 204, 205, 206] and confirmed[205] == 70, str(confirmed))
        check("pin-14d.json: PROCESSING・DELETED のピンは pending",
              pending.get(207, "").startswith("14日分に") and pending.get(208) == "DELETED", str(pending))
        sns = json.loads((Path(out) / "sns-posts-7d.json").read_text(encoding="utf-8"))
        check("sns-posts-7d.json: 送信日が週末日の13〜7日前（09-17〜09-23）の投稿だけ",
              sns["sent_window"] == ["2026-09-17", "2026-09-23"]
              and sorted((p["service"], p["views"]) for p in sns["posts"]) == [("threads", 4), ("twitter", 30), ("twitter", 30), ("twitter", 30)]
              and all("\n" not in p["text_head"] and p["reactions"] == 1 and p["clicks"] == 2 for p in sns["posts"]), str(sns))

        # --- 4. 延長の上限 ---
        check("judge 延長（1回目）は通り、判定日が7日延びる",
              run(ex.cmd_judge, "EX-0004", "延長", "対象0件", today=WEEK_END) == 0
              and (by_id(ex.load_ledger(), "EX-0004")["延長"], by_id(ex.load_ledger(), "EX-0004")["判定日"]) == ("1", "2026-09-30"))
        _rc, st, _s = measure(out)
        check("延長1でも0件なら判定案は戻し", st.get("EX-0004", {}).get("proposal") == "戻し", str(st.get("EX-0004")))
        check("judge 延長（2回目）は拒否", run(ex.cmd_judge, "EX-0004", "延長", "再延長", today=WEEK_END) == 1)

        # --- 1. 戻し・標準 ---
        check("judge EX-0001 戻し", run(ex.cmd_judge, "EX-0001", "戻し", "テスト", today=WEEK_END) == 0)
        check("戻しで設定値は既定に戻る", ex.active_setting(KEY, pin=201, default="既定") == "既定")
        check("judge EX-0003 継続（設定）→ 標準", run(ex.cmd_judge, "EX-0003", "継続", "テスト", today=WEEK_END) == 0
              and by_id(ex.load_ledger(), "EX-0003")["状態"] == "標準")
        check("標準で設定値は残る", ex.active_setting(KEY, slug="s-a", default="既定") == "B")
        check("judge EX-0002 継続（ルール）は判定欄に継続と記録し、状態は実行中のまま",
              run(ex.cmd_judge, "EX-0002", "継続", "テスト", today=WEEK_END) == 0
              and (by_id(ex.load_ledger(), "EX-0002")["状態"], by_id(ex.load_ledger(), "EX-0002")["判定"])
              == ("実行中", "継続 2026-09-30"))
        _rc, st, _s = measure(out)
        check("判定済み（戻し・標準・継続）の実験は集計しない", sorted(st) == ["EX-0004"], str(sorted(st)))
        check("判定済みの行への再判定は拒否", run(ex.cmd_judge, "EX-0001", "継続", "再", today=WEEK_END) == 1)
        # --- CTR（同じページの開始前28日と開始後28日） ---
        gsc_calls = []

        def fake_gsc(since, until):
            gsc_calls.append((since.isoformat(), until.isoformat()))
            before_window = until < dt.date(2026, 9, 2)
            return (_gsc(s_a=(2 if before_window else 4, 100), s_z=(5 if before_window else 1, 100)), None)

        ex.fetch_gsc_by_page = fake_gsc
        ex.load_published_dates = lambda posts_dir=None: {"s-a": dt.date(2026, 7, 1), "s-z": dt.date(2026, 7, 1)}
        ex.changed_title_desc_slugs = lambda since, until: set()
        check("adopt P-8（search-ctr）→ start", run(ex.cmd_adopt, audit, ["P-8"], today=ADOPT_DAY) == 0
              and run(ex.cmd_start, "EX-0005", today=ADOPT_DAY) == 0)
        _rc, st, _s = measure(out)
        e5 = st.get("EX-0005", {})
        check("CTR: slug=s-a の前後（2%→4%）を相手 s-z（5%→1%）と比べ、判定案は継続・GSC は2回だけ",
              (e5.get("proposal"), e5.get("before", {}).get("ctr"), e5.get("after", {}).get("ctr"),
               e5.get("after", {}).get("pages")) == ("継続", 0.02, 0.04, ["s-a"])
              and gsc_calls == [("2026-08-05", "2026-09-01"), ("2026-09-02", "2026-09-29")], "%s %s" % (e5, gsc_calls))
        check("台帳は LF・ヘッダーつき",
              b"\r\n" not in ledger_bytes() and ledger_bytes().decode("utf-8").startswith("\t".join(ex.COLUMNS) + "\n"))

        # --- 7. gateway: measure の失敗で空の形を置く ---
        gw_dir = Path(tmp) / "gw-inputs"
        gw_dir.mkdir()
        gw.EXPERIMENTS_SCRIPT = Path(tmp) / "no-such-experiments.py"
        with contextlib.redirect_stderr(io.StringIO()) as err:
            result = gw._prepare_experiment_inputs(gw_dir, "2026-09-30")
        empties = [json.loads((gw_dir / n).read_text(encoding="utf-8")) for n, _note in result]
        check("gateway: measure 失敗でも3つの JSON を空の形で置く",
              [n for n, _ in result] == ["experiments-status.json", "pin-14d.json", "sns-posts-7d.json"]
              and all(d.get("status") == "unavailable" for d in empties)
              and empties[0]["experiments"] == [] and empties[1]["pins"] == [] and empties[2]["posts"] == [])
        check("gateway: 【注意】を出す", err.getvalue().count("【注意】") == 3)

        # --- 8. judge-due（判定日が来た実験の自動記録）と同じ対象の重複拒否（S-0027 ②） ---
        ex.save_ledger([])
        ex.fetch_gsc_by_page = lambda since, until: (
            _gsc(s_a=(4 if until < dt.date(2026, 9, 2) else 2, 100), s_z=(5, 100)), None)
        check("重複拒否: 対象がすべて違う adopt P-1 P-5 P-6 P-8 P-4 は終了コード0",
              run(ex.cmd_adopt, audit, ["P-1", "P-5", "P-6", "P-8", "P-4"], today=ADOPT_DAY) == 0)
        rows = ex.load_ledger()
        check("ルールの設定キー・設定値の「-」は空欄で入る",
              (by_id(rows, "EX-0004")["設定キー"], by_id(rows, "EX-0004")["設定値"]) == ("", ""))
        before = ledger_bytes()
        check("重複拒否: 実行中の同じ対象（pin-hook・EX-0001）への adopt P-10 は終了コード1",
              run(ex.cmd_adopt, audit, ["P-10"], today=ADOPT_DAY) == 1)
        check("重複拒否: 実装待ちの同じ対象（post-text・EX-0005）への adopt P-12 は終了コード1",
              run(ex.cmd_adopt, audit, ["P-12"], today=ADOPT_DAY) == 1)
        check("重複拒否のあと台帳は変わらない", ledger_bytes() == before)
        run(ex.cmd_start, "EX-0004", today=ADOPT_DAY)
        run(ex.cmd_start, "EX-0005", today=ADOPT_DAY)
        check("judge-due 前: slug=s-a の設定値は実行中の EX-0002 の B",
              ex.active_setting(KEY, slug="s-a", default="既定") == "B")
        out_due = os.path.join(tmp, "out-due")
        _rc, _st, status = measure(out_due)
        status_path = os.path.join(out_due, "experiments-status.json")
        check("experiments-status.json に busy_targets（提案できない対象）が載る（search-ctr は記事単位のキー・D-0332）",
              sorted(status.get("busy_targets", {})) == sorted(["pin-hook", "image-style", "x-standalone",
                                                               "search-ctr:s-a", "post-text"]), str(status.get("busy_targets")))
        before = ledger_bytes()
        check("judge-due: status の週末日と --week-end が違えば拒否（台帳は変わらない）",
              run(ex.cmd_judge_due, dt.date(2026, 10, 1), status_path, today=WEEK_END) == 1 and ledger_bytes() == before)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = ex.cmd_judge_due(WEEK_END, status_path, today=WEEK_END)
        text = buf.getvalue()
        rows = ex.load_ledger()
        r1, r2, r3, r4, r5 = (by_id(rows, "EX-000%d" % i) for i in range(1, 6))
        check("judge-due は終了コード0で5件を記録する",
              rc == 0 and "JUDGE_DUE_DONE week_end=2026-09-30 judged=5 rule_revert_needed=1 errors=0" in text, text)
        check("継続（設定）→ 標準・根拠は「中央値 前140 後280 件数7/7」",
              (r1["状態"], r1["判定"]) == ("標準", "継続 2026-09-30")
              and "judge-due（週末日 2026-09-30）: 中央値 前140 後280 件数7/7" in r1["根拠"], r1["根拠"])
        check("戻し（設定）→ 状態は戻し", r2["状態"] == "戻し", str(r2))
        check("設定型の戻しで active_setting は既定に戻る", ex.active_setting(KEY, slug="s-a", default="既定") == "既定")
        check("延長 → 延長1・判定日が7日延びる・根拠に件数0と理由",
              (r3["状態"], r3["延長"], r3["判定日"]) == ("実行中", "1", "2026-09-30")
              and "件数0/0（対象が0件" in r3["根拠"], str(r3))
        check("ルール型の戻し → 状態は戻し・RULE_REVERT_NEEDED EX-0004 を出す",
              r4["状態"] == "戻し" and "RULE_REVERT_NEEDED EX-0004" in text, text)
        check("ルール型の継続 → 実行中のまま判定欄に継続（RULE_REVERT_NEEDED は出さない）",
              (r5["状態"], r5["判定"]) == ("実行中", "継続 2026-09-30") and "RULE_REVERT_NEEDED EX-0005" not in text)
        before = ledger_bytes()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = ex.cmd_judge_due(WEEK_END, None, today=WEEK_END)
        check("同じ週末日の再実行（--status なし）は記録し直さない（延長後も判定日が週末日以前の EX-0003 を飛ばす）",
              rc == 0 and ledger_bytes() == before and "JUDGE_DUE_SKIP EX-0003" in buf.getvalue(), buf.getvalue())
        check("1回の adopt で同じ対象（pin-hook）が2件なら拒否", run(ex.cmd_adopt, audit, ["P-10", "P-11"], today=ADOPT_DAY) == 1
              and ledger_bytes() == before)
        check("標準になった対象（pin-hook）には新しい実験を採用できる", run(ex.cmd_adopt, audit, ["P-10"], today=ADOPT_DAY) == 0)
        check("継続判定済み（標準化待ち）のルールの対象（post-text）には新しい実験を採用できる",
              run(ex.cmd_adopt, audit, ["P-12"], today=ADOPT_DAY) == 0)

        # --- standardize（継続判定済みのルールを「標準」にして台帳を閉じる） ---
        out_std = os.path.join(tmp, "out-std")
        _rc, _st, status = measure(out_std)
        check("standardize 前: EX-0005（ルール・継続判定済み）は standardization_pending にある・list に標準化待ちで出る",
              "EX-0005" in status["standardization_pending"], str(status["standardization_pending"]))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            ex.cmd_list(today=WEEK_END)
        check("standardize 前: list に EX-0005 が「継続判定済み・標準化待ち」で出る",
              "EX-0005\t継続判定済み・標準化待ち" in buf.getvalue(), buf.getvalue())
        before = ledger_bytes()
        for label, args in (("D番号なし", ("EX-0005", "")), ("D番号の形が違う", ("EX-0005", "D-12")),
                            ("台帳に無い実験ID", ("EX-0099", "D-9999")),
                            ("継続判定前（延長中の実行中）", ("EX-0003", "D-9999")),
                            ("すでに標準（設定の継続）", ("EX-0001", "D-9999")),
                            ("戻し", ("EX-0002", "D-9999")), ("戻し（ルール）", ("EX-0004", "D-9999"))):
            check("standardize 拒否: %s（台帳は変わらない）" % label,
                  run(ex.cmd_standardize, *args, today=WEEK_END) == 1 and ledger_bytes() == before)
        setting_before = ex.active_setting(KEY, slug="s-a", default="既定")
        check("standardize EX-0005 --d D-9999 → 終了コード0",
              run(ex.cmd_standardize, "EX-0005", "D-9999", today=WEEK_END) == 0)
        r5 = by_id(ex.load_ledger(), "EX-0005")
        check("標準化: 状態は標準・判定は継続のまま・根拠と D番号に追記",
              (r5["状態"], r5["判定"]) == ("標準", "継続 2026-09-30")
              and r5["根拠"].endswith("；標準化: D-9999（2026-09-30）") and r5["D番号"].endswith("D-9999"), str(r5))
        check("標準化: 種別はルールのまま（設定値の取得には影響しない）",
              r5["種別"] == "ルール" and ex.active_setting(KEY, slug="s-a", default="既定") == setting_before)
        _rc, _st, status = measure(out_std)
        check("standardize 後: standardization_pending から EX-0005 が外れ、実行中の実験にも出ない",
              "EX-0005" not in status["standardization_pending"] and "EX-0005" not in {e["id"] for e in status["experiments"]},
              str(status["standardization_pending"]))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            ex.cmd_list(today=WEEK_END)
        check("standardize 後: list に EX-0005 が出ない", "EX-0005" not in buf.getvalue(), buf.getvalue())
        check("標準化済みの行を、もう一度 standardize・judge するのは拒否",
              run(ex.cmd_standardize, "EX-0005", "D-9999", today=WEEK_END) == 1
              and run(ex.cmd_judge, "EX-0005", "戻し", "再", today=WEEK_END) == 1)
        check("標準化後も、同じ対象に新しい実験を採用できる（busy_targets に入らない）",
              "EX-0005" not in {i for ids in status["busy_targets"].values() for i in ids})
        check("main: standardize は --d が無ければ引数エラー（台帳は変わらない）",
              _main_exit(["standardize", "EX-0006"]) == 2)

        # --- 9. gateway: 新しい必須節（足りない節があれば無効）と judge-due の呼び出し（S-0027 ②） ---
        def section_check(headers, required):
            path = Path(tmp) / "audit-check.md"
            path.write_text("\n\n".join("%s\n- ダミー" % h for h in headers) + "\n", encoding="utf-8")
            ok, info = gw._make_check(path, time.time() - 5, required, {"written_by": None})("")
            return ok, info.get("reason")

        weekly = gw.REQUIRED_SUMMARY_SECTIONS_BY_MODE["weekly"]
        monthly = gw.REQUIRED_SUMMARY_SECTIONS_BY_MODE["monthly"]
        check("gateway: 週次まとめの必須節は 要約・実験の判定・新しい実験の提案・誠実さの重大な指摘・評価できなかったもの",
              weekly == ("## 要約", "## 実験の判定", "## 新しい実験の提案", "## 誠実さの重大な指摘", "## 評価できなかったもの"))
        check("gateway: 月次まとめは週次の5節＋到達数の振り返り・検索の前月比・来月のチャネル配分・前月の作業キューの結果・"
              "来月の作業キュー案・サイト改善の提案・監査範囲（この順・2026-11-01）",
              monthly == weekly + ("## 到達数の振り返り", "## 検索の前月比", "## 来月のチャネル配分", "## 前月の作業キューの結果",
                                   "## 来月の作業キュー案", "## サイト改善の提案", "## 監査範囲"))
        check("gateway: 区切りの必須節は 所見・部分監査範囲 だけ（遵守確認（部分）は無い）",
              gw.REQUIRED_PART_SECTIONS_BY_MODE == {"weekly": ("## 所見", "## 部分監査範囲"),
                                                    "monthly": ("## 所見", "## 部分監査範囲")})
        check("gateway: 週次の5節がそろったダミーは有効", section_check(weekly, weekly) == (True, "ok"))
        for missing in weekly:
            check("gateway: 週次で %s が無いダミーは無効" % missing,
                  section_check([h for h in weekly if h != missing], weekly) == (False, "missing_sections"))
        check("gateway: 旧形式（改善指示・遵守確認）の週次ダミーは無効",
              section_check(("## 要約", "## 改善指示", "## 前回採用した指示の遵守確認", "## 評価できなかったもの",
                             "## 成長の判断に足りなかった情報"), weekly) == (False, "missing_sections"))
        check("gateway: 月次の12節がそろったダミーは有効", section_check(monthly, monthly) == (True, "ok"))
        for missing in monthly[len(weekly):]:
            check("gateway: 月次で %s が無いダミーは無効" % missing,
                  section_check([h for h in monthly if h != missing], monthly) == (False, "missing_sections"))
        mprompt = (Path(gw.PROJECT_ROOT) / "growth" / "prompts" / "monthly-audit.md").read_text(encoding="utf-8")
        check("gateway: 月次まとめのプロンプトは12節をこの順で指示し、作業キューのタグを CTR改修・新規記事執筆 に限る",
              "要約・実験の判定・新しい実験の提案・誠実さの重大な指摘・評価できなかったもの・到達数の振り返り・検索の前月比・" in mprompt
              and "## 検索の前月比（月次だけ）" in mprompt and "search-mom.md" in mprompt
              and "来月のチャネル配分・前月の作業キューの結果・来月の作業キュー案・サイト改善の提案・監査範囲" in mprompt
              and "CTR改修 か 新規記事執筆 のどちらか" in mprompt and "誠実さの修正は、この表に入れない" in mprompt
              and "Q番号\tタグ\tslug\tcategory\tGD番号\t内容\t対象指標\t根拠" in mprompt)
        check("gateway: 遵守確認の台帳を読む定数・関数が残っていない",
              not any(hasattr(gw, n) for n in ("GROWTH_LEDGER_PATH", "_ledger_adopted_rows", "_check_compliance",
                                               "_weekly_compliance_plan")))
        prompt = (Path(gw.PROJECT_ROOT) / "growth" / "prompts" / "weekly-audit.md").read_text(encoding="utf-8")
        built = gw._build_summary_prompt(prompt, Path(tmp) / "parts", [{"name": "R-1"}], "2026-10-12", "2026-10-18")
        check("gateway: 週次まとめのプロンプトに期間が入り、{{COMPLIANCE}} が残らず、3つの JSON を案内する",
              "2026-10-12〜2026-10-18" in built and "{{" not in built.replace("{{WEEK}}", "").replace("{{INPUT_DIR}}", "")
              and all(n in built for n in ("experiments-status.json", "pin-14d.json", "sns-posts-7d.json",
                                           "gsc-page-28d.json")))
        fake = Path(tmp) / "fake-experiments.py"
        fake.write_text("import sys\nprint('JUDGED EX-0009 戻し\\tx')\nprint('RULE_REVERT_NEEDED EX-0009')\n"
                        "sys.exit(int(sys.argv[-1] == 'fail'))\n", encoding="utf-8")
        gw.EXPERIMENTS_SCRIPT = fake
        result = gw._run_judge_due("2026-09-30", Path(tmp) / "no-status.json")
        check("gateway: judge-due の結果（RULE_REVERT_NEEDED の実験ID）を judge_due に載せる",
              result["ok"] and result["rule_revert_needed"] == ["EX-0009"] and len(result["lines"]) == 2, str(result))
        fake.write_text("import sys\nsys.stderr.write('boom')\nsys.exit(1)\n", encoding="utf-8")
        with contextlib.redirect_stderr(io.StringIO()) as err:
            result = gw._run_judge_due("2026-09-30", Path(tmp) / "no-status.json")
        check("gateway: judge-due が失敗しても例外にせず ok=false と【注意】を返す",
              not result["ok"] and result["returncode"] == 1 and "【注意】" in err.getvalue(), str(result))

        # --- judge-due の基準日（D-0346）: 週次を実行した日。判定日の前日は対象0件・当日は対象に出る ---
        saved_ledger = ledger_bytes()
        due_row = dict.fromkeys(ex.COLUMNS, "")
        due_row.update({"実験ID": "EX-0001", "状態": "実行中", "種別": "ルール", "対象": "search-ctr",
                        "範囲": "slug=s-due", "主指標": "gsc-ctr-28d", "開始日": "2026-11-23", "判定日": "2026-12-21",
                        "延長": "0"})
        ex.save_ledger([due_row])
        before = ledger_bytes()
        outs = {}
        for day in ("2026-12-20", "2026-12-21"):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = ex.cmd_judge_due(dt.date.fromisoformat(day), None, dry_run=True)
            outs[day] = (rc, buf.getvalue())
        check("judge-due --dry-run: 基準日が判定日の前日（12-20）なら対象0件",
              outs["2026-12-20"][0] == 0 and "JUDGE_DUE_NONE" in outs["2026-12-20"][1]
              and "JUDGE_DUE_TARGET" not in outs["2026-12-20"][1], outs["2026-12-20"][1])
        check("judge-due --dry-run: 基準日が判定日の当日（12-21）なら EX-0001 が対象に出る・台帳は変わらない",
              outs["2026-12-21"][0] == 0 and "JUDGE_DUE_TARGET EX-0001" in outs["2026-12-21"][1]
              and "JUDGE_DUE_DRY_RUN week_end=2026-12-21 targets=1" in outs["2026-12-21"][1] and ledger_bytes() == before,
              outs["2026-12-21"][1])
        Path(ex.LEDGER).write_bytes(saved_ledger)
        jst = dt.timezone(dt.timedelta(hours=9))
        check("gateway: 判定した日は実行日（日本時間）。対象週の末日より前にはしない",
              gw._judge_due_date("2026-12-20", dt.datetime(2026, 12, 27, 8, 0, tzinfo=jst)) == "2026-12-27"
              and gw._judge_due_date("2026-12-20", dt.datetime(2026, 12, 26, 23, 30, tzinfo=dt.timezone.utc))
              == "2026-12-27"
              and gw._judge_due_date("2026-12-20", dt.datetime(2026, 12, 19, 8, 0, tzinfo=jst)) == "2026-12-20")

        # --- 絞り込んだ値（EX-0004 の image-style・EX-0005 の post-text・D-0317） ---
        ex.NARROW_EXPERIMENTS = real_narrow
        md_dir = Path(tmp) / "pins-md"
        md_dir.mkdir()

        def put_md(number, style, count):
            text = "# ピン%d\n- 型: %s\n- テキストオーバーレイ: 「a」「b」（%s件）\n" % (number, style, count)
            (md_dir / ("2026-09-01-pin-%d-s-x-01.md" % number)).write_text(text, encoding="utf-8")

        for number, style, count in ((195, "比較グリッド", 2), (196, "比較グリッド", 3), (197, "写真ヒーロー", 1),
                                     (200, "比較グリッド", 3), (201, "比較グリッド", 2), (202, "チェックリスト", 3),
                                     (203, "比較グリッド", 3)):
            put_md(number, style, count)
        ex.PINS_DIR = str(md_dir)
        md = ex.load_pin_md_info()
        check("ピンmdの「- 型:」と「（N件」を読む", md.get(196) == ("比較グリッド", 3) and md.get(197) == ("写真ヒーロー", 1), str(md))
        pins = ex.load_pins(ex.PIN_DAILY_METRICS_TSV)
        row_pin = {"実験ID": "EX-0004", "対象": "image-style", "範囲": "pin>=200", "開始日": "2026-09-02", "判定日": "2026-09-23", "延長": "0"}
        n = ex._narrow_pin(row_pin, pins, WEEK_END, md)
        check("EX-0004: 後は比較グリッドかつ3件のピン（200・203）だけ・前は開始前の比較グリッドのピン",
              (n["after"]["pins"], n["after"]["median"], n["before"]["pins"], n["before"]["median"], n["basis_before"])
              == ([200, 203], 280, [195, 196], 140, "比較グリッドのピン"), str(n))
        md_no_grid = {k: v for k, v in md.items() if k < 200}
        md_no_grid = {k: ("写真ヒーロー", 1) for k in md_no_grid}
        md_no_grid.update({200: ("比較グリッド", 3), 203: ("比較グリッド", 3)})
        n2 = ex._narrow_pin(row_pin, pins, WEEK_END, md_no_grid)
        check("EX-0004: 開始前に比較グリッドのピンが無ければ直近の全ピンを前にする",
              (n2["before"]["pins"], n2["basis_before"].startswith("直近の全ピン")) == ([198, 199], True), str(n2))
        check("EX-0004: 条件の文に pin>=200・比較グリッド・3件が出る",
              all(w in n["condition"] for w in ("pin>=200", "比較グリッド", "3件")), n["condition"])
        row_post = {"実験ID": "EX-0005", "対象": "post-text", "範囲": "channel=twitter＋pin>=398", "主指標": "x-impr-7d", "開始日": "2026-09-02",
                    "判定日": "2026-09-16", "延長": "0"}
        url = "\nhttps://k.example/posts/s/?utm_source=x&utm_content=pin%d"
        sample = [_post("twitter", dt.date(2026, 9, 3), 40, "新型" + url % 398),
                  _post("twitter", dt.date(2026, 9, 4), 99, "旧型" + url % 397),
                  _post("twitter", dt.date(2026, 9, 5), 60, "新型" + url % 400),
                  _post("twitter", dt.date(2026, 9, 6), 77, "リンクなし #タグ"),
                  _post("threads", dt.date(2026, 9, 5), 88, "x" + url % 500)]
        np = ex._narrow_posts(row_post, sample, WEEK_END, [10, 10])
        check("EX-0005: 後は utm_content が pin398 以上の X 投稿だけ（40・60 → 中央値50）",
              (np["after"]["count"], np["after"]["median"], np["before"]["median"]) == (2, 50, 10), str(np))
        empty = ex._empty_narrowed(row_post, "開始日前")
        check("開始前でも絞り込み条件が出る（後0件・pin398 を含む）",
              empty["after"]["count"] == 0 and "pin398" in empty["condition"], str(empty))
        entry = {"proposal": "継続", "reason": "r", "before": {"median": 10, "count": 2}, "after": {"median": 30, "count": 3},
                 "narrowed": {"before": {"median": 10, "count": 2}, "after": {"median": 50, "count": 2}}}
        text = ex._due_reason(entry, dt.date(2026, 9, 30))
        check("judge-due の根拠は絞り込んだ値が本体・全体の値が「参考」",
              "中央値 前10 後50 件数2/2" in text and text.endswith("；参考: 全体 中央値 前10 後30"), text)

        # --- 判定案は絞り込んだ前後で決める（EX-0004・EX-0005）。EX-0001〜0003 型の行は全体の値のまま ---
        def synth_pin(number, created, imp, style=None, count=3):
            days = {created + dt.timedelta(days=i): ("READY", imp) for i in range(20)}
            if style:
                put_md(number, style, count)
            return {"pin_id": "i%d" % number, "slug": "s-n", "created": created, "created_source": "created_at",
                    "days": days, "deleted": False, "duplicate": False}

        sp = {}
        for k, number in enumerate((601, 602)):    # 開始前の比較グリッド（100）
            sp[number] = synth_pin(number, dt.date(2026, 8, 20) + dt.timedelta(days=k), 100, "比較グリッド", 2)
        for k, number in enumerate((603, 604, 605, 606)):    # 開始前のほかの型（200）
            sp[number] = synth_pin(number, dt.date(2026, 8, 22) + dt.timedelta(days=k), 200, "チェックリスト")
        for k, number in enumerate((610, 611)):    # 開始後の比較グリッド3件（300）
            sp[number] = synth_pin(number, dt.date(2026, 9, 2) + dt.timedelta(days=k), 300, "比較グリッド", 3)
        for k, number in enumerate((612, 613, 614, 615)):    # 開始後のほかの型（10）
            sp[number] = synth_pin(number, dt.date(2026, 9, 2) + dt.timedelta(days=k), 10, "チェックリスト")

        def led(ex_id, target, rng, metric):
            r = {c: "" for c in ex.COLUMNS}
            r.update({"実験ID": ex_id, "状態": "実行中", "種別": "ルール", "対象": target, "範囲": rng, "主指標": metric,
                      "開始日": "2026-09-02", "判定日": "2026-09-16", "延長": "0"})
            return r

        sp_posts = ([_post("twitter", dt.date(2026, 8, 20) + dt.timedelta(days=i), 100, "旧") for i in range(3)]
                    + [_post("twitter", dt.date(2026, 9, 3), 300, "新型" + url % 400),
                       _post("twitter", dt.date(2026, 9, 4), 300, "新型" + url % 401)]
                    + [_post("twitter", dt.date(2026, 9, 5) + dt.timedelta(days=i), 5, "旧型" + url % 397) for i in range(3)]
                    + [_post("twitter", dt.date(2026, 9, 8) + dt.timedelta(days=i), 5, "リンクなし") for i in range(2)])
        rows_n = [led("EX-0004", "image-style", "pin>=610", "pin-impr-14d"),
                  led("EX-0005", "post-text", "channel=twitter＋pin>=398", "x-impr-7d"),
                  led("EX-0007", "pin-hook", "pin>=610", "pin-impr-14d"),
                  led("EX-0008", "x-standalone", "channel=twitter", "x-impr-7d")]
        exps, _pending = ex.build_status(rows_n, WEEK_END, sp, sp_posts, [])
        st_n = {e["id"]: e for e in exps}
        a = st_n["EX-0004"]
        check("全体が戻し・絞り込みが継続 → EX-0004 の判定案は継続（全体の案は whole_proposal に残る）",
              (a["whole_proposal"]["proposal"], a["narrowed"]["proposal"], a["proposal"]) == ("戻し", "継続", "継続"), str(a))
        check("EX-0004: 絞り込みの前後は 1400／4200（ピンの14日合計。全体は 2800／140）",
              (a["narrowed"]["before"]["median"], a["narrowed"]["after"]["median"], a["before"]["median"], a["after"]["median"])
              == (1400, 4200, 2800, 140), str(a))
        b = st_n["EX-0005"]
        check("全体が戻し・絞り込みが継続 → EX-0005 の判定案は継続",
              (b["whole_proposal"]["proposal"], b["proposal"], b["narrowed"]["after"]["median"], b["after"]["median"])
              == ("戻し", "継続", 300, 5), str(b))
        row_zero = led("EX-0004", "image-style", "pin>=612", "pin-impr-14d")
        exps_z, _p = ex.build_status([row_zero], WEEK_END, sp, sp_posts, [])
        c = exps_z[0]
        check("絞り込んだ「後」が0件（全体の後には4枚ある）→ 既存の0件の扱い（延長）",
              (c["after"]["count"], c["narrowed"]["after"]["count"], c["whole_proposal"]["proposal"], c["proposal"])
              == (4, 0, "戻し", "延長"), str(c))
        row_zero2 = dict(row_zero, 延長="1")
        c2 = ex.build_status([row_zero2], WEEK_END, sp, sp_posts, [])[0][0]
        check("延長済みで絞り込んだ「後」が0件 → 既存の扱い（戻し）", c2["proposal"] == "戻し", str(c2))
        d = st_n["EX-0007"]
        check("EX-0001〜0003 型（pin-hook）の判定案は全体の値のまま・項目も増えない",
              (d["proposal"], "narrowed" not in d, "whole_proposal" not in d) == ("戻し", True, True), str(d))
        d2 = st_n["EX-0008"]
        check("EX-0001〜0003 型（x-standalone）は絞り込みの項目が増えない・記事なし投稿が無ければ0件の扱い（延長）",
              (d2["proposal"], "narrowed" not in d2, "whole_proposal" not in d2) == ("延長", True, True), str(d2))
        check("実験IDと対象が合わない行（EX-0004 の対象が x-standalone）は絞り込まない",
              ex._narrow_condition(dict(row_zero, 対象="x-standalone")) is None)
        # --- 対象 x-standalone だけ記事なし投稿を数える（ほかの対象は今までどおり除く・動画はどちらでも除く） ---
        def flagged(post, **flags):
            return dict(post, **flags)

        sa_posts = ([_post("twitter", dt.date(2026, 8, 20), 100, "リンク前1"), _post("twitter", dt.date(2026, 8, 21), 100, "リンク前2")]
                    + [flagged(_post("twitter", dt.date(2026, 8, 22), 6, "単独前1"), standalone=True),
                       flagged(_post("twitter", dt.date(2026, 8, 23), 8, "単独前2"), standalone=True),
                       flagged(_post("twitter", dt.date(2026, 8, 24), 7, "単独前3"), standalone=True)]
                    + [_post("twitter", dt.date(2026, 9, 3), 300, "リンク後1"), _post("twitter", dt.date(2026, 9, 4), 500, "リンク後2")]
                    + [flagged(_post("twitter", dt.date(2026, 9, 5), 20, "単独後1"), standalone=True),
                       flagged(_post("twitter", dt.date(2026, 9, 6), 40, "単独後2"), standalone=True),
                       flagged(_post("twitter", dt.date(2026, 9, 7), 90, "単独後3"), standalone=True),
                       flagged(_post("twitter", dt.date(2026, 9, 30), 999, "単独・7日未満"), standalone=True)]
                    + [flagged(_post("twitter", dt.date(2026, 8, 25), 777, "動画前"), video=True),
                       flagged(_post("twitter", dt.date(2026, 9, 8), 888, "動画後"), video=True)]
                    + [flagged(_post("threads", dt.date(2026, 9, 5), 555, "threads単独扱い"), standalone=True)])
        d_sa, _b, _a = ex._measure_posts(led("EX-0020", "x-standalone", "channel=twitter", "x-impr-7d"), sa_posts, WEEK_END)
        check("x-standalone: 前・後とも記事なし投稿だけ（前 6・7・8 → 中央値7／後 20・40・90 → 中央値40。リンク付き・動画・7日未満・threads は入らない）",
              (d_sa["before"]["count"], d_sa["before"]["median"], d_sa["after"]["count"], d_sa["after"]["median"])
              == (3, 7, 3, 40), str(d_sa))
        check("x-standalone: 期間の決め方は同じ（前=開始前14日・後=開始日〜週末日の7日前）・単位に「記事なし投稿」が出る",
              (d_sa["before"]["window"], d_sa["after"]["window"]) == (["2026-08-19", "2026-09-01"], ["2026-09-02", "2026-09-23"])
              and "記事なし投稿" in d_sa["unit"], str(d_sa))
        d_link, _b, _a = ex._measure_posts(led("EX-0021", "post-text", "channel=twitter", "x-impr-7d"), sa_posts, WEEK_END)
        check("x-standalone 以外（post-text）は今までどおり記事なし投稿・動画を除く（前 100・100／後 300・500）",
              (d_link["before"]["count"], d_link["before"]["median"], d_link["after"]["count"], d_link["after"]["median"])
              == (2, 100, 2, 400) and "記事なし投稿" not in d_link["unit"], str(d_link))
        check("x-standalone の実験は絞り込みの対象にならず、判定案は記事なし投稿の前後（後40＞前7 → 継続）で決まる",
              ex.build_status([led("EX-0020", "x-standalone", "channel=twitter", "x-impr-7d")], WEEK_END, {}, sa_posts, [])[0][0]
              ["proposal"] == "継続")

        due = ex._due_reason(a, WEEK_END)
        check("judge-due の根拠: 絞り込んだ値が本体・「；参考: 全体 中央値 前2800 後140」が残る",
              "中央値 前1400 後4200 件数2/2" in due and due.endswith("；参考: 全体 中央値 前2800 後140"), due)

        # --- 10. search-ctr は記事単位・週2本・EX-IL1 の凍結（D-0332） ---
        search_ctr_cases(tmp)

        # --- 15. gsc-ctr-28d の判定（比較の相手つき・D-0376） ---
        ctr_compare_cases(tmp)

        # --- 11〜14. 判定の訂正と gateway の監査 ---
        correct_cases(tmp)
        gateway_cases(tmp)
        search_mom_cases(tmp)
        fragment_cases()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("")
    if FAILURES:
        print("FAILED %d: %s" % (len(FAILURES), " / ".join(FAILURES)))
        return 1
    print("ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
