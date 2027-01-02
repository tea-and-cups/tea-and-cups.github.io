# -*- coding: utf-8 -*-
r"""stop-hook-check.py の固定サマリー見出し検出ロジックの再発防止テスト（D-0071・D-0081）。

D-0071で発覚したバグ: 実際の固定サマリー出力は
"## 【オーナーが今やること】" のようにMarkdown見出し記法（# の連続）を伴うが、
検出ロジックが line.strip().startswith(SUMMARY_HEADING) のみで# を除去して
いなかったため、常にFalse判定になりトークン消費量の追記（D-0066）が一度も
機能していなかった。

D-0081で発覚したバグ: D-0071の修正は#の除去にしか対応しておらず、実際のセッション
transcriptを実測したところ "**【オーナーが今やること】**" のような太字（**）記法
でも出力されていることが判明した（過去セッションで多数実測・c3e43d4eセッション等）。
装飾記号を都度列挙して剥がす方式は、未対応の記法が出るたびに同種の検知漏れを
繰り返す構造的な脆さを持つと判断し、行の中にマーカー文字列が含まれているかの
部分一致判定（has_summary_heading_in()）に置き換えた。

D-0082で追加した検証: 未commit検知（D-0080）の結果をblock()のreasonへ統合したことに
伴い、「検知が何件同時に成立してもblock()の呼び出しは1回・stdoutへ出るJSONも1つだけで、
平文が混在しない」ことを検証する（build_reason()＋block()のstdout実測）。
あわせて check_git_dirty() が「報告のみ・AIの自己判断でcommit/pushしない」旨の
行動指示を含むこと、除外パス（記事・画像）の判定が維持されていることを検証する。

D-0096で追加した検証: NO_RESUMMARY_PREFIX（「固定サマリー全体を再出力しないこと」の
前置き文）をガバナンス警告・トークン追記・未commit検知の3箇所すべてが参照している
ことを機械的に検証する。前置き文はテスト側にベタ書きせず、stop-hook-check.py側の
NO_RESUMMARY_PREFIX 定数をimportして比較する（ベタ書きすると、本体と一緒にテストも
書き換えられた場合に検知漏れが起きるため）。ガバナンス警告経路は
build_governance_reason()、トークン追記経路は build_token_reason() へそれぞれ
切り出し済みで、単体テストから直接呼べる（元はmain()内にインライン実装されており
テストできなかった）。

D-0096補強で追加した検証（main()結線テスト）: 上記2件は「切り出した関数が正しい
文字列を返すこと」までしか見ておらず、「main()がその関数を正しく呼び、複数条件が
同時成立してもblock()が1回・JSONが1本に集約されること」（D-0082の要件）は未検証
だった。切り出し時に呼び出し側の結線を間違えていても既存25件は全パスしてしまう。
run_main_integration_cases() は main() をサブプロセスとしてではなく関数として直接
呼び出し、GOVERNANCE_SCRIPT・TOKEN_USAGE_SCRIPT・GDRIVE_SYNC_SCRIPT・SITE_ROOT を
テスト用のダミースクリプト・一時gitリポジトリへ一時的に差し替えたうえで、
標準入力（stdin）にhook入力JSONを、標準出力（stdout）の捕捉にcontextlib.redirect_stdout
を使い、main()実行後は差し替えた属性をすべて元に戻す（他のテストケースやテスト
プロセス自体への副作用を残さないため）。

本テストは stop-hook-check.py の関数を直接インポートして検証する（テスト側で
ロジックを再実装しない。再実装すると、本体側だけ直してテスト側が古いロジックのまま
残る＝検知しない、という事態を招くため）。
stop-hook-check.py はハイフンを含むモジュール名のため importlib で読み込む。

D-0142で追加した検証: sync-to-gdrive.py の同期失敗をblock()のreasonへ合流させたことに
伴い、①同期失敗のみでもJSON1本のreasonが組み立てられること②そのreasonに「同期失敗」
「終了コードと出力の要点」「再認可はオーナーのブラウザ操作・AIは自己判断で実行しない」の
3要素が含まれること③ガバナンス警告と同時に成立してもblock()は1回だけであること
④stop_hook_active=true では同期失敗があってもblock()を呼ばない（継続強制が2回に
増えない）ことを検証する。GDRIVE_SYNC_SCRIPT を終了コード1のダミーへ差し替えて行い、
本物の sync-to-gdrive.py・data/google-token.json には一切触れない。

副作用のないテストのみで構成する（本物のsite/リポジトリは触らず、git検知の検証には
一時ディレクトリのテスト用リポジトリを使う。main()の全体実行は
sync-to-gdrive.py による実際のGoogleドキュメント書き込みを伴うため、ここでは行わない）。

使い方:
  python site/scripts/test-stop-hook-check.py
"""

import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(SCRIPT_DIR, "stop-hook-check.py")


def _load_module():
    spec = importlib.util.spec_from_file_location("stop_hook_check", TARGET)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _emit(module, *reason_parts):
    """main()と同じ経路（build_reason → 成立時のみblock()を1回）でstdoutへ出力し、
    その内容を捕捉して返す（D-0082）。テスト側でJSON整形を再実装しないため、
    本体のbuild_reason()・block()をそのまま呼ぶ。
    """
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        reason = module.build_reason(*reason_parts)
        if reason:
            module.block(reason)
    return buffer.getvalue()


def _assert_single_json(captured):
    """stdoutがJSON1本のみ（平文の混在なし）であることを検証し、
    (ok, 説明, パース済みオブジェクト) を返す（D-0082）。
    """
    lines = [line for line in captured.splitlines() if line.strip()]
    if len(lines) != 1:
        return False, "stdoutの行数が1ではない（実際=%d行）: %r" % (len(lines), captured[:200]), None
    try:
        obj = json.loads(lines[0])
    except Exception as exc:
        return False, "stdoutがJSONとしてパースできない（平文混在の疑い）: %s" % exc, None
    if obj.get("decision") != "block":
        return False, 'decisionが"block"ではない: %r' % obj.get("decision"), None
    return True, "stdoutはJSON1本のみ", obj


def _make_dirty_repo(tmpdir, relpath):
    """一時ディレクトリにテスト用gitリポジトリを作り、relpathへ未追跡ファイルを1つ置く。
    本物のsite/リポジトリには一切触れない（D-0082のテストは副作用を持たせない）。

    注意: relpathの親ディレクトリに追跡済みファイルを1つ作って初回commitしておく。
    `git status --porcelain` は「配下が丸ごと未追跡のディレクトリ」を親ディレクトリ1行
    （例: `?? src/`）へ畳んで報告するため、追跡済みファイルが1つも無いリポジトリでは
    フルパスが得られず、除外パス判定を実環境どおりに再現できない。本物のsite/では
    src/content/posts/・public/images/ とも追跡済みファイルを含むため、新規ファイルは
    `?? src/content/posts/xxx.md` とフルパスで報告される（実測確認済み）。
    """
    subprocess.run(
        ["git", "init", "-q", tmpdir], capture_output=True, text=True, timeout=15
    )
    target = os.path.join(tmpdir, relpath.replace("/", os.sep))
    os.makedirs(os.path.dirname(target), exist_ok=True)

    keep = os.path.join(os.path.dirname(target), ".keep")
    with open(keep, "w", encoding="utf-8") as f:
        f.write("")
    subprocess.run(
        ["git", "-C", tmpdir, "add", "-A"], capture_output=True, text=True, timeout=15
    )
    subprocess.run(
        [
            "git", "-C", tmpdir,
            "-c", "user.email=test@example.invalid",
            "-c", "user.name=test",
            "commit", "-q", "-m", "init",
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )

    with open(target, "w", encoding="utf-8") as f:
        f.write("test\n")
    return tmpdir


def run_git_and_reason_cases(module):
    """D-0082: 未commit検知の内容と、block()呼び出し・JSON出力の単一性を検証する。
    戻り値は (説明, 成否, 補足) のリスト。
    """
    results = []
    token_part = (
        "固定サマリーにトークン消費量の表示が含まれていなかったため、"
        "Stopフックが自動的に追記します。\nトークン使用量: (テスト値)"
    )

    # --- check_git_dirty(): 未commit差分の検知内容 ---
    tmpdir = tempfile.mkdtemp(prefix="stophook_test_")
    try:
        _make_dirty_repo(tmpdir, "scripts/_dummy_dirty.txt")
        warning = module.check_git_dirty(tmpdir)
        ok = bool(warning) and "_dummy_dirty.txt" in warning
        results.append(("check_git_dirty: 未commit差分を検知する", ok, ""))

        has_action = bool(warning) and (
            "【未決定事項】" in warning
            and "オーナーへ報告" in warning
            and "commit・pushを行ってはなりません" in warning
        )
        results.append(
            (
                "check_git_dirty: reasonに「【未決定事項】へ記載・報告」「AI自己判断でcommit/push禁止」が含まれる",
                has_action,
                "",
            )
        )
        git_part = warning
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

    # --- 除外パス（D-0080・今回変更しないことの確認） ---
    tmpdir2 = tempfile.mkdtemp(prefix="stophook_test_excl_")
    try:
        _make_dirty_repo(tmpdir2, "src/content/posts/dummy-article.md")
        excluded = module.check_git_dirty(tmpdir2)
        results.append(
            ("除外パス維持: 記事ファイルのみの差分は検知しない（Noneを返す）", excluded is None, "")
        )
    finally:
        shutil.rmtree(tmpdir2, ignore_errors=True)

    # --- a. 未commit差分のみ ---
    captured = _emit(module, None, None, git_part)
    ok, detail, obj = _assert_single_json(captured)
    if ok:
        ok = "未commitの変更があります" in obj["reason"] and (
            "commit・pushを行ってはなりません" in obj["reason"]
        )
        detail = "reasonに未commit警告と自動commit禁止が含まれる" if ok else "reason内容が不足"
    results.append(("a. 未commit差分のみ → block()1回・JSON1本", ok, detail))

    # --- b. トークン未出力のみ ---
    captured = _emit(module, None, token_part, None)
    ok, detail, obj = _assert_single_json(captured)
    if ok:
        ok = "トークン消費量" in obj["reason"] and "未commit" not in obj["reason"]
        detail = "reasonはトークン追記のみ" if ok else "reason内容が想定外"
    results.append(("b. トークン未出力のみ → block()1回・JSON1本", ok, detail))

    # --- c. トークン未出力＋未commit差分の同時発生 ---
    captured = _emit(module, None, token_part, git_part)
    ok, detail, obj = _assert_single_json(captured)
    if ok:
        ok = "トークン消費量" in obj["reason"] and "未commitの変更があります" in obj["reason"]
        detail = "1本のreasonに両方の内容が含まれる" if ok else "両方の内容が揃っていない"
    results.append(("c. トークン未出力＋未commit同時 → block()1回・JSON1本に両方", ok, detail))

    # --- c-2. ガバナンス警告も加えた3件同時 ---
    captured = _emit(module, "【警告】テスト用ガバナンス警告", token_part, git_part)
    ok, detail, obj = _assert_single_json(captured)
    if ok:
        ok = (
            "テスト用ガバナンス警告" in obj["reason"]
            and "トークン消費量" in obj["reason"]
            and "未commitの変更があります" in obj["reason"]
        )
        detail = "1本のreasonに3件すべてが含まれる" if ok else "3件が揃っていない"
    results.append(("c-2. 3件同時（ガバナンス＋トークン＋未commit） → JSON1本に集約", ok, detail))

    # --- d. 何も検知されない通常ケース ---
    captured = _emit(module, None, None, None)
    ok = captured == ""
    results.append(
        ("d. 検知なし → block()を呼ばずstdoutは空", ok, "stdout=%r" % captured[:100])
    )

    return results


def _write_dummy_script(path, exit_code, stdout_text=""):
    """main()が subprocess.run([sys.executable, ...]) で呼ぶ先を差し替えるための
    使い捨てダミースクリプトを書く。指定した終了コード・標準出力を返すだけの
    最小のPythonスクリプト（実際のcheck-doc-governance.py等は一切呼ばない）。
    """
    with open(path, "w", encoding="utf-8") as f:
        f.write("import sys\n")
        if stdout_text:
            f.write("print(%r)\n" % stdout_text)
        f.write("sys.exit(%d)\n" % exit_code)


def _run_main(module, payload, overrides):
    """module.main() を関数として直接呼び出し、標準出力を捕捉して返す。

    main()内部が参照する GOVERNANCE_SCRIPT・TOKEN_USAGE_SCRIPT・GDRIVE_SYNC_SCRIPT・
    SITE_ROOT 等のモジュールグローバルを overrides で一時的に差し替えたうえで実行し、
    実行後は必ず元の値へ戻す（try/finallyで保証。他のテストケースやテストプロセス
    自体に副作用を残さないため）。標準入力は payload（dict）をJSON化してio.StringIOで
    差し替える。main()はsys.exit(0)/(1)で終了するため、SystemExitを捕捉する。
    """
    # 先行ピンの検査（D-0275）は本物の docs/tasks.md と実日付を読むため、指定の無いケースでは
    # 存在しないパスへ差し替えて「日次を実施していない日」に固定する（実日付に結果を左右させない）。
    overrides = dict(overrides)
    overrides.setdefault("TASKS_MD", os.path.join(tempfile.gettempdir(), "stophook_test_no_tasks.md"))
    # 日次の実施判定は reports/ と site の git log も見る。指定の無いケースでは、存在しない
    # reports/ と、どのコミットも持たない遠い日付へ固定し、本物の reports/ や実日付に結果を左右させない。
    overrides.setdefault("REPORTS_DIR", os.path.join(tempfile.gettempdir(), "stophook_test_no_reports"))
    overrides.setdefault("ADVANCE_PIN_TODAY", "2031-01-01")

    original = {key: getattr(module, key) for key in overrides}
    for key, value in overrides.items():
        setattr(module, key, value)

    original_stdin = sys.stdin
    sys.stdin = io.StringIO(json.dumps(payload, ensure_ascii=False))

    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            try:
                module.main()
            except SystemExit:
                pass
    finally:
        sys.stdin = original_stdin
        for key, value in original.items():
            setattr(module, key, value)

    return buffer.getvalue()


def run_main_integration_cases(module):
    """D-0096補強: main()を実際に呼び出し、①block()の呼び出しが1回・出力JSONが
    1本に集約されること②reasonに3条件すべての内容が含まれること③reasonの冒頭が
    NO_RESUMMARY_PREFIXで始まり、かつ重複して2回以上現れないこと④3条件とも
    不成立の場合にblock()を呼ばず正常終了すること、を検証する。
    戻り値は (説明, 成否, 補足) のリスト。
    """
    results = []
    prefix = module.NO_RESUMMARY_PREFIX
    heading = module.SUMMARY_HEADING

    workdir = tempfile.mkdtemp(prefix="stophook_test_main_")
    try:
        governance_script = os.path.join(workdir, "dummy_governance.py")
        token_script = os.path.join(workdir, "dummy_token.py")
        sync_script = os.path.join(workdir, "dummy_sync.py")
        _write_dummy_script(sync_script, 0)

        # --- 1〜3. 3条件（ガバナンス警告・トークン追記・未commit検知）が同時成立 ---
        dirty_repo = os.path.join(workdir, "dirty_repo")
        os.makedirs(dirty_repo, exist_ok=True)
        _make_dirty_repo(dirty_repo, "scripts/_dummy_dirty_main.txt")
        _write_dummy_script(governance_script, 1, "【警告】テスト用ガバナンス警告(main結線)")
        _write_dummy_script(token_script, 0, "トークン使用量: (main結線テスト値)")

        payload = {
            "stop_hook_active": False,
            "last_assistant_message": "## %s\n本文" % heading,  # トークン出力マーカーは含めない
        }
        captured = _run_main(
            module,
            payload,
            {
                "GOVERNANCE_SCRIPT": governance_script,
                "TOKEN_USAGE_SCRIPT": token_script,
                "GDRIVE_SYNC_SCRIPT": sync_script,
                "SITE_ROOT": dirty_repo,
            },
        )

        ok, detail, obj = _assert_single_json(captured)
        results.append(("D-0096-5. main()結線: 3条件同時成立でもJSONが1本のみ", ok, detail))

        if ok:
            reason = obj["reason"]
            has_all = (
                "テスト用ガバナンス警告(main結線)" in reason
                and "main結線テスト値" in reason
                and "未commitの変更があります" in reason
            )
            results.append(
                ("D-0096-6. main()結線: reasonに3条件すべての内容が含まれる", has_all, "")
            )

            starts_ok = reason.startswith(prefix)
            # build_reason()は各条件のreasonを"\n\n"で連結する（D-0082）。3条件それぞれが
            # 自分の担当分にのみ前置きを1回付ける設計のため、連結後のreason全体には
            # 前置き文が3回（条件の数だけ）現れるのが正しい姿であり、それ自体は異常では
            # ない。ここで検知したいのは「冒頭で前置き文が連続して二重に貼られていないか」
            # （例: prefix+prefix+本文、のような結線ミス）であり、それを duplicate_at_head で見る。
            duplicate_at_head = reason.startswith(prefix + prefix)
            expected_occurrences = 3  # ガバナンス・トークン・未commitの3条件分
            occurrence_ok = reason.count(prefix) == expected_occurrences
            results.append(
                (
                    "D-0096-7. main()結線: reasonの冒頭がNO_RESUMMARY_PREFIXで始まり、冒頭で二重貼りされていない",
                    starts_ok and not duplicate_at_head,
                    "starts_ok=%s duplicate_at_head=%s" % (starts_ok, duplicate_at_head),
                )
            )
            results.append(
                (
                    "D-0096-7b. main()結線: reason全体の前置き出現回数が条件数（3）と一致（不足=結線漏れ／超過=二重付与の疑い）",
                    occurrence_ok,
                    "実際の出現回数=%d" % reason.count(prefix),
                )
            )
        else:
            results.append(("D-0096-6. main()結線: reasonに3条件すべての内容が含まれる", False, "前段が失敗したため未検証"))
            results.append(("D-0096-7. main()結線: reasonの冒頭がNO_RESUMMARY_PREFIXで始まり、冒頭で二重貼りされていない", False, "前段が失敗したため未検証"))
            results.append(("D-0096-7b. main()結線: reason全体の前置き出現回数が条件数（3）と一致（不足=結線漏れ／超過=二重付与の疑い）", False, "前段が失敗したため未検証"))

        # --- 4. 3条件とも不成立 ---
        clean_repo = os.path.join(workdir, "clean_repo")
        os.makedirs(clean_repo, exist_ok=True)
        subprocess.run(["git", "init", "-q", clean_repo], capture_output=True, text=True, timeout=15)
        _write_dummy_script(governance_script, 0, "異常なし")

        payload_clean = {
            "stop_hook_active": False,
            "last_assistant_message": "特に見出しを含まない通常の応答本文です。",
        }
        captured_clean = _run_main(
            module,
            payload_clean,
            {
                "GOVERNANCE_SCRIPT": governance_script,
                "TOKEN_USAGE_SCRIPT": token_script,
                "GDRIVE_SYNC_SCRIPT": sync_script,
                "SITE_ROOT": clean_repo,
            },
        )
        ok_clean = captured_clean == ""
        results.append(
            (
                "D-0096-8. main()結線: 3条件とも不成立ならblock()を呼ばず正常終了（stdout空）",
                ok_clean,
                "stdout=%r" % captured_clean[:200],
            )
        )

        # --- 5. 同期失敗のみ（D-0142） ---
        # sync-to-gdrive.py の代わりに終了コード1のダミーを差し替える。実際の
        # sync-to-gdrive.py・data/google-token.json には一切触れない。
        failing_sync = os.path.join(workdir, "dummy_sync_fail.py")
        _write_dummy_script(failing_sync, 1, "同期完了: 成功 0件 / 失敗 13件")
        captured_sync = _run_main(
            module,
            payload_clean,
            {
                "GOVERNANCE_SCRIPT": governance_script,   # 警告なし（exit 0）
                "TOKEN_USAGE_SCRIPT": token_script,
                "GDRIVE_SYNC_SCRIPT": failing_sync,
                "SITE_ROOT": clean_repo,
            },
        )
        ok_sync, detail_sync, obj_sync = _assert_single_json(captured_sync)
        results.append(("D-0142-1. 同期失敗のみ → block()1回・JSON1本", ok_sync, detail_sync))
        if ok_sync:
            reason_sync = obj_sync["reason"]
            has_required = (
                "Googleドキュメントへの同期が失敗" in reason_sync
                and "終了コード=1" in reason_sync
                and "失敗 13件" in reason_sync
                and "再認可" in reason_sync
                and "自己判断で実行してはなりません" in reason_sync
            )
            results.append(
                (
                    "D-0142-2. 同期失敗のreasonに「同期失敗」「終了コード/出力の要点」「再認可はオーナー操作・AIは自己判断で実行しない」が含まれる",
                    has_required,
                    "",
                )
            )
            results.append(
                (
                    "D-0142-3. 同期失敗のreasonの冒頭がNO_RESUMMARY_PREFIX・出現1回",
                    reason_sync.startswith(prefix) and reason_sync.count(prefix) == 1,
                    "出現回数=%d" % reason_sync.count(prefix),
                )
            )
        else:
            results.append(("D-0142-2. 同期失敗のreasonに必須3要素が含まれる", False, "前段が失敗したため未検証"))
            results.append(("D-0142-3. 同期失敗のreasonの冒頭がNO_RESUMMARY_PREFIX・出現1回", False, "前段が失敗したため未検証"))

        # --- 6. ガバナンス警告＋同期失敗の同時成立（D-0142・継続強制が2回にならないこと） ---
        _write_dummy_script(governance_script, 1, "【警告】テスト用ガバナンス警告(同期失敗と同時)")
        captured_both = _run_main(
            module,
            payload_clean,
            {
                "GOVERNANCE_SCRIPT": governance_script,
                "TOKEN_USAGE_SCRIPT": token_script,
                "GDRIVE_SYNC_SCRIPT": failing_sync,
                "SITE_ROOT": clean_repo,
            },
        )
        ok_both, detail_both, obj_both = _assert_single_json(captured_both)
        results.append(
            ("D-0142-4. ガバナンス警告＋同期失敗の同時成立 → block()1回・JSON1本（継続強制は1回のみ）", ok_both, detail_both)
        )
        if ok_both:
            reason_both = obj_both["reason"]
            results.append(
                (
                    "D-0142-5. 同時成立時のreasonに両方の内容が含まれ、前置きの出現回数が条件数（2）と一致",
                    "テスト用ガバナンス警告(同期失敗と同時)" in reason_both
                    and "Googleドキュメントへの同期が失敗" in reason_both
                    and reason_both.count(prefix) == 2,
                    "出現回数=%d" % reason_both.count(prefix),
                )
            )
        else:
            results.append(("D-0142-5. 同時成立時のreasonに両方の内容が含まれ、前置きの出現回数が2", False, "前段が失敗したため未検証"))

        # --- 7. stop_hook_active=true なら何もしない（継続強制が2回に増えないことの根拠） ---
        captured_active = _run_main(
            module,
            {"stop_hook_active": True, "last_assistant_message": "## %s" % heading},
            {
                "GOVERNANCE_SCRIPT": governance_script,
                "TOKEN_USAGE_SCRIPT": token_script,
                "GDRIVE_SYNC_SCRIPT": failing_sync,
                "SITE_ROOT": clean_repo,
            },
        )
        results.append(
            (
                "D-0142-6. stop_hook_active=true なら同期失敗があってもblock()を呼ばない（2回目の継続強制をしない）",
                captured_active == "",
                "stdout=%r" % captured_active[:200],
            )
        )
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    return results


def run_advance_pin_cases(module):
    """D-0275: 先行ピンの未完了による継続の強制を、実日付に依存しない形で検証する。

    docs/tasks.md・check-advance-pin-today.py・今日の日付をすべて差し替える（TASKS_MD・
    ADVANCE_PIN_SCRIPT・ADVANCE_PIN_TODAY）。本物の tasks.md・ピン・台帳には触れない。
    見るのは次の3通り:
      (A) 日次を実施した日 かつ 判定が NEXT／INCOMPLETE → block()1回・reasonに slug と節番号
      (B) (A) と同じ状態で stop_hook_active=true → 止めず、【警告】1行（systemMessage）だけ
      (C) 日次を実施していない日 → 何も出さない（持ち越しの未完了行だけの日・判定が
          DONE／NONE の日も止めない）
    戻り値は (説明, 成否, 補足) のリスト。
    """
    results = []
    fake_today = "2031-05-05"  # 実日付と無関係な日付に固定する
    next_line = "ADVANCE_PIN_NEXT slug=dummy-seasonal-slug peak=06-01 残り27日"
    incomplete_line = "ADVANCE_PIN_INCOMPLETE pin=9001 画像が未配置"

    workdir = tempfile.mkdtemp(prefix="stophook_test_advance_")
    try:
        governance_script = os.path.join(workdir, "dummy_governance.py")
        token_script = os.path.join(workdir, "dummy_token.py")
        sync_script = os.path.join(workdir, "dummy_sync.py")
        _write_dummy_script(governance_script, 0, "異常なし")
        _write_dummy_script(token_script, 0, "トークン使用量: (テスト値)")
        _write_dummy_script(sync_script, 0)
        clean_repo = os.path.join(workdir, "clean_repo")
        os.makedirs(clean_repo, exist_ok=True)
        subprocess.run(["git", "init", "-q", clean_repo], capture_output=True, text=True, timeout=15)

        def advance_script(name, line):
            path = os.path.join(workdir, name)
            _write_dummy_script(path, 0, line)
            return path

        def tasks_file(name, marker_date, task_lines):
            path = os.path.join(workdir, name)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write("# tasks.md\n\n## 今日\n<!-- date: %s -->\n%s\n\n## 今週\n- [x] [新規記事執筆] 今週節の行は判定に使わない\n"
                        % (marker_date, "\n".join(task_lines)))
            return path

        daily_new = tasks_file("tasks_daily_new.md", fake_today, ["- [x] [新規記事執筆] ダミーの新規記事"])
        daily_revise = tasks_file("tasks_daily_revise.md", fake_today, ["- [x] [M-1] [改修] ダミーの改修"])
        other_day = tasks_file("tasks_other_day.md", "2031-05-04", ["- [x] [新規記事執筆] 前日の完了行"])
        carried = tasks_file("tasks_carried.md", fake_today, ["- [ ] [新規記事執筆] 持ち越しの未完了行"])
        no_tag = tasks_file("tasks_no_tag.md", fake_today, ["- [x] タグの無い作業"])

        def run(active, tasks_path, script_path, reports_dir=None):
            overrides = {"REPORTS_DIR": reports_dir} if reports_dir else {}
            overrides.update({
                    "GOVERNANCE_SCRIPT": governance_script,
                    "TOKEN_USAGE_SCRIPT": token_script,
                    "GDRIVE_SYNC_SCRIPT": sync_script,
                    "SITE_ROOT": clean_repo,
                    "TASKS_MD": tasks_path,
                    "ADVANCE_PIN_SCRIPT": script_path,
                    "ADVANCE_PIN_TODAY": fake_today,
            })
            return _run_main(
                module,
                {"stop_hook_active": active, "last_assistant_message": "通常の応答本文です。"},
                overrides,
            )

        script_next =advance_script("advance_next.py", next_line)
        script_incomplete = advance_script("advance_incomplete.py", incomplete_line)
        script_done = advance_script("advance_done.py", "ADVANCE_PIN_DONE pin=9001")
        script_none = advance_script("advance_none.py", "ADVANCE_PIN_NONE 山が21〜60日先に来る記事がありません")

        # --- (A) 日次を実施した日 × NEXT／INCOMPLETE → 止める ---
        for label, tasks_path, script_path, expect in (
            ("新規記事の日×NEXT", daily_new, script_next, "dummy-seasonal-slug"),
            ("改修だけの日×NEXT", daily_revise, script_next, "dummy-seasonal-slug"),
            ("新規記事の日×INCOMPLETE", daily_new, script_incomplete, "pin=9001"),
        ):
            captured = run(False, tasks_path, script_path)
            ok, detail, obj = _assert_single_json(captured)
            if ok:
                reason = obj["reason"]
                ok = (expect in reason and module.ADVANCE_PIN_RULE_SECTION in reason
                      and reason.startswith(module.NO_RESUMMARY_PREFIX)
                      and reason.count(module.NO_RESUMMARY_PREFIX) == 1)
                detail = "reason=%r" % reason[:160]
            results.append(("D-0275-A. %s → block()1回・reasonに判定行と手順の節番号" % label, ok, detail))

        # --- (B) stop_hook_active=true → 止めず【警告】1行だけ ---
        captured = run(True, daily_new, script_next)
        lines = [line for line in captured.splitlines() if line.strip()]
        ok = len(lines) == 1
        detail = "stdout=%r" % captured[:200]
        if ok:
            try:
                obj = json.loads(lines[0])
                message = obj.get("systemMessage", "")
                ok = ("decision" not in obj and message.startswith("【警告】")
                      and "dummy-seasonal-slug" in message and "\n" not in message)
            except Exception as exc:
                ok = False
                detail = "JSONとして読めない: %s" % exc
        results.append(("D-0275-B. stop_hook_active=true → 止めない（decision無し）・【警告】1行だけ", ok, detail))

        # --- (C) 日次を実施していない日 → 何も出さない ---
        for label, active, tasks_path, script_path in (
            ("マーカーが別の日（NEXT）", False, other_day, script_next),
            ("マーカーが別の日（NEXT・stop_hook_active=true）", True, other_day, script_next),
            ("持ち越しの未完了行だけの日（NEXT）", False, carried, script_next),
            ("タグの無い完了行だけの日（NEXT）", False, no_tag, script_next),
            ("tasks.md が無い（NEXT）", False, os.path.join(workdir, "missing.md"), script_next),
            ("日次を実施した日×DONE", False, daily_new, script_done),
            ("日次を実施した日×NONE", False, daily_new, script_none),
            ("日次を実施した日×DONE（stop_hook_active=true）", True, daily_new, script_done),
        ):
            captured = run(active, tasks_path, script_path)
            results.append(("D-0275-C. %s → 何も出さない" % label, captured == "", "stdout=%r" % captured[:200]))

        # --- (E) 作り直し上限で持ち越した日（レポートに ADVANCE_PIN_CARRYOVER 行）→ 止めない ---
        carry_dir = os.path.join(workdir, "reports_carry")
        plain_dir = os.path.join(workdir, "reports_plain")
        for directory, body in ((carry_dir, "# r\nADVANCE_PIN_CARRYOVER 画像の作り直し上限のため翌日へ持ち越し\n"),
                                (plain_dir, "# r\n行頭でない言及: ADVANCE_PIN_CARRYOVER\n ADVANCE_PIN_CARRYOVER（先頭が空白）\n")):
            os.makedirs(directory, exist_ok=True)
            with open(os.path.join(directory, "%s-2.md" % fake_today), "w", encoding="utf-8", newline="\n") as f:
                f.write(body)
        for label, directory, script_path, expect_silent in (
            ("持ち越し行あり×NEXT", carry_dir, script_next, True),
            ("持ち越し行あり×INCOMPLETE", carry_dir, script_incomplete, True),
            ("持ち越し行なし（行頭でない）×NEXT", plain_dir, script_next, False),
        ):
            captured = run(False, daily_new, script_path, reports_dir=directory)
            ok = (captured == "") if expect_silent else ("dummy-seasonal-slug" in captured)
            results.append(("D-0275-E. %s → %s" % (label, "何も出さない" if expect_silent else "止める"),
                            ok, "stdout=%r" % captured[:160]))

        # --- daily_done_on() 単体 ---
        results.append(("D-0275-D. daily_done_on: 今日のマーカー＋タグ付き完了行 → True",
                        module.daily_done_on(daily_new, fake_today) is True, ""))
        results.append(("D-0275-D. daily_done_on: 日付が違えば False",
                        module.daily_done_on(daily_new, "2031-05-06") is False, ""))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    return results


def run_daily_signal_cases(module):
    """「日次を実施した日」の判定が、docs/tasks.md の「## 今日」節が無くても働くことの検証。

    tasks.md に「## 今日」節が無い状態（rotate-today-tasks.py が節ごと消していた頃の状態）で、
    次の (b) reports/ の日次レポート、(c) site の git log（日本時間のコミットで src/content/posts/
    を変更）だけを根拠に、先行ピンの判定が走ることを見る。本物の tasks.md・reports/・site は触らず、
    すべて一時ディレクトリの偽物に差し替える。日付は実日付と無関係な固定値を --date で渡す。
      10-13（レポート）・10-16（枝番付きレポート）・10-17（記事コミット）→ 判定が NEXT → 止める
      10-15・10-18（レポートあり）→ 判定が DONE → 止めない
      10-14（記事以外を変更したコミットだけ）・10-19（weekly だけ）→ 判定をしない
      10-20（日本時間の 00:30 のコミット）→ 10-20 の日次、前日の 10-19 には数えない
    戻り値は (説明, 成否, 補足) のリスト。
    """
    results = []
    workdir = tempfile.mkdtemp(prefix="stophook_test_daily_signal_")
    try:
        governance_script = os.path.join(workdir, "dummy_governance.py")
        token_script = os.path.join(workdir, "dummy_token.py")
        sync_script = os.path.join(workdir, "dummy_sync.py")
        _write_dummy_script(governance_script, 0, "異常なし")
        _write_dummy_script(token_script, 0, "トークン使用量: (テスト値)")
        _write_dummy_script(sync_script, 0)

        advance_script = os.path.join(workdir, "advance_by_date.py")
        with open(advance_script, "w", encoding="utf-8") as f:
            f.write(
                "import sys\n"
                "day = sys.argv[sys.argv.index('--date') + 1]\n"
                "table = {'2026-10-15': 'ADVANCE_PIN_DONE pin=355', '2026-10-18': 'ADVANCE_PIN_DONE pin=359'}\n"
                "print(table.get(day, 'ADVANCE_PIN_NEXT slug=dummy-slug-' + day + ' peak=11-23 残り41日'))\n")

        tasks_path = os.path.join(workdir, "tasks_no_today.md")
        with open(tasks_path, "w", encoding="utf-8", newline="\n") as f:
            f.write("# tasks.md\n\n## 今週\n- [ ] 今日節の無い tasks.md\n")

        reports_dir = os.path.join(workdir, "reports")
        os.makedirs(reports_dir)
        for name in ("2026-10-13.md", "2026-10-15.md", "2026-10-16-3.md", "2026-10-18.md",
                     "weekly-2026-10-19.md", "monthly-2026-10-19.md"):
            with open(os.path.join(reports_dir, name), "w", encoding="utf-8") as f:
                f.write("test\n")

        repo = os.path.join(workdir, "site_repo")
        os.makedirs(repo)
        subprocess.run(["git", "init", "-q", repo], capture_output=True, text=True, timeout=15)

        def commit(relpath, when):
            target = os.path.join(repo, relpath.replace("/", os.sep))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "w", encoding="utf-8") as f:
                f.write(when + "\n")
            env = dict(os.environ, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)
            subprocess.run(["git", "-C", repo, "add", "-A"], capture_output=True, text=True, timeout=15)
            subprocess.run(
                ["git", "-C", repo, "-c", "user.email=test@example.invalid", "-c", "user.name=test",
                 "commit", "-q", "-m", "test " + relpath],
                capture_output=True, text=True, timeout=15, env=env)

        # git log --since は日付が古いコミットで走査を止めるため、コミットは日付の昇順に積む（実際の履歴と同じ）
        commit("src/pages/b.astro", "2026-10-14 05:00:00 +0900")
        commit("src/content/posts/a.md", "2026-10-17 05:00:00 +0900")
        commit("src/content/posts/c.md", "2026-10-20 00:30:00 +0900")  # UTC では 10-19 15:30

        def run(day, active=False):
            return _run_main(
                module,
                {"stop_hook_active": active, "last_assistant_message": "通常の応答本文です。"},
                {
                    "GOVERNANCE_SCRIPT": governance_script,
                    "TOKEN_USAGE_SCRIPT": token_script,
                    "GDRIVE_SYNC_SCRIPT": sync_script,
                    "SITE_ROOT": repo,
                    "TASKS_MD": tasks_path,
                    "REPORTS_DIR": reports_dir,
                    "ADVANCE_PIN_SCRIPT": advance_script,
                    "ADVANCE_PIN_TODAY": day,
                },
            )

        for day, why in (("2026-10-13", "レポート"), ("2026-10-16", "枝番付きレポート"),
                         ("2026-10-17", "記事コミット"), ("2026-10-20", "日本時間の記事コミット")):
            captured = run(day)
            ok, detail, obj = _assert_single_json(captured)
            if ok:
                ok = ("dummy-slug-" + day) in obj["reason"] and module.ADVANCE_PIN_RULE_SECTION in obj["reason"]
                detail = "reason=%r" % obj["reason"][:120]
            results.append(("日次判定 %s（%s・今日節なし）× NEXT → 止める" % (day, why), ok, detail))

        for day in ("2026-10-15", "2026-10-18"):
            captured = run(day)
            results.append(("日次判定 %s（レポートあり・今日節なし）× DONE → 止めない" % day,
                            captured == "", "stdout=%r" % captured[:200]))

        for day, why in (("2026-10-14", "記事以外を変更したコミットだけ"),
                         ("2026-10-19", "weekly・monthly のレポートと前日 UTC のコミットだけ"),
                         ("2026-10-21", "何も無い")):
            captured = run(day)
            results.append(("日次判定 %s（%s）× NEXT → 先行ピンの判定をしない" % (day, why),
                            captured == "", "stdout=%r" % captured[:200]))

        # --- daily_done_on() 単体（日付と置き場所を引数で渡す） ---
        for day, expected in (("2026-10-13", True), ("2026-10-16", True), ("2026-10-17", True),
                              ("2026-10-15", True), ("2026-10-18", True), ("2026-10-20", True),
                              ("2026-10-14", False), ("2026-10-19", False), ("2026-10-21", False)):
            actual = module.daily_done_on(tasks_path, day, reports_dir=reports_dir, site_root=repo)
            results.append(("daily_done_on(%s) == %s" % (day, expected), actual is expected, "actual=%r" % actual))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    return results


def run_article_guard_cases(module):
    """D-0369・D-0374: 紅茶の予約実行が、記事も題材の保留も無く終わろうとしたら止める（同じターンの2回目以降は合計3回まで・D-0375）。

    会話記録・site の git・reports/・webfetch-log.md・tasks.md・ideas.md・日付をすべて一時ディレクトリの偽物に
    差し替える。戻り値は (説明, 成否, 補足) のリスト。
    """
    results = []
    workdir = tempfile.mkdtemp(prefix="stophook_test_article_")
    saved_host = os.environ.pop("CLAUDE_CODE_HOST_SESSION_ID", None)
    try:
        def write(relpath, text):
            path = os.path.join(workdir, relpath)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            return path

        dummy_ok = os.path.join(workdir, "dummy_ok.py")
        _write_dummy_script(dummy_ok, 0)
        pin_done = os.path.join(workdir, "dummy_pin_done.py")
        _write_dummy_script(pin_done, 0, "ADVANCE_PIN_DONE pin=1")
        pin_next = os.path.join(workdir, "dummy_pin_next.py")
        _write_dummy_script(pin_next, 0, "ADVANCE_PIN_NEXT slug=dummy-pin-slug peak=06-30 残り29日")

        repo = os.path.join(workdir, "repo")
        os.makedirs(repo)
        subprocess.run(["git", "init", "-q", repo], capture_output=True, timeout=15)

        def commit(relpath, text, when):
            write(os.path.join("repo", relpath), text)
            env = dict(os.environ, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)
            subprocess.run(["git", "-C", repo, "add", "-A"], capture_output=True, timeout=15)
            subprocess.run(["git", "-C", repo, "-c", "user.email=t@example.invalid", "-c", "user.name=t",
                            "commit", "-q", "-m", "x"], capture_output=True, timeout=15, env=env)

        tea = "---\ntitle: t\n---\n%s\n"
        commit("src/pages/x.astro", "x", "2031-05-31 05:00:00 +0900")
        commit("src/content/posts/tea-a.md", tea % 1, "2031-06-02 05:00:00 +0900")
        commit("src/content/posts/whisky-a.md", "---\ntitle: w\ndrink: whisky\n---\n1\n", "2031-06-03 07:00:00 +0900")
        commit("src/content/posts/tea-a.md", tea % 2, "2031-06-04 05:00:00 +0900")

        def session(name, first_text, date_text):
            entry = dict(type="user", message=dict(content=first_text), timestamp="%sT05:00:00+09:00" % date_text)
            return write("%s.jsonl" % name, json.dumps(entry, ensure_ascii=False) + "\n")

        daily_tag = '<scheduled-task name="daily-routine" file="x">\n今日の記事書いてください\n</scheduled-task>'

        def hold(date_text, url):
            return "【保留 %s→2031-07-01 %s 出典に記述が無い】" % (date_text, "url=" + url if url else "手動")

        def ideas(name, *marks):
            """候補3行のネタ帳。marks は各行の候補の印の後ろに足す保留の印。"""
            rows = ["- [ ] ダミー題材その%d | 記事(入門) | 検索 | 【候補 slug=idea-%d cat=how-to 時期=通年】%s根拠 https://example.invalid/i%d | 2031-05-31"
                    % (i, i, (marks + ("",) * 3)[i - 1], i) for i in (1, 2, 3)]
            return write(name, "# ideas.md\n\n## ストック\n%s\n\n## 使用済み・見送り\n" % "\n".join(rows))

        no_ideas = write("ideas_none.md", "# ideas.md\n\n## ストック\n\n## 使用済み・見送り\n")
        three_ideas = ideas("ideas_three.md")

        def month_tasks(name, row):
            return write(name, "# tasks.md\n\n## 今日\n<!-- date: 2031-06-01 -->\n\n## 今月\n"
                               "<!-- month: 2031-06 -->\n%s\n\n## バックログ\n" % row)

        new_row = month_tasks("tasks_new.md", "- [ ] [M-1] [新規記事執筆] 題材（new-slug・tea-leaves）")
        revise_row = month_tasks("tasks_revise.md", "- [ ] [M-1] [改修] 本文の見直し（tea-a・how-to）")
        other_revise_row = month_tasks("tasks_other.md", "- [ ] [M-1] [改修] 本文の見直し（tea-a-long・how-to）")

        def run(date_text, transcript, active=False, reports=(), log_lines=(), tasks=new_row, pin=pin_done,
                ideas_path=three_ideas):
            reports_dir = tempfile.mkdtemp(dir=workdir)
            if reports:
                with open(os.path.join(reports_dir, "%s.md" % date_text), "w", encoding="utf-8") as f:
                    f.write("\n".join(reports) + "\n")
            log_path = os.path.join(reports_dir, "webfetch-log.txt")
            with open(log_path, "w", encoding="utf-8") as f:
                f.write("\n".join(log_lines) + "\n")
            overrides = dict(
                GOVERNANCE_SCRIPT=dummy_ok, TOKEN_USAGE_SCRIPT=dummy_ok, GDRIVE_SYNC_SCRIPT=dummy_ok,
                SCRIPT_INDEX_SCRIPT=dummy_ok, RECORD_LESSON_SCRIPT=dummy_ok, SITE_ROOT=repo, TASKS_MD=tasks,
                IDEAS_MD=ideas_path,
                REPORTS_DIR=reports_dir, WEBFETCH_LOG=log_path, ADVANCE_PIN_SCRIPT=pin, ADVANCE_PIN_TODAY=date_text)
            payload = dict(stop_hook_active=active, last_assistant_message="通常の応答本文です。",
                           transcript_path=transcript)
            return _run_main(module, payload, overrides)

        def blocked(label, captured, *words):
            ok, detail, obj = _assert_single_json(captured)
            if ok:
                ok = all(word in obj.get("reason", "") for word in words)
                detail = "reason=%r" % obj.get("reason", "")[:200]
            results.append(("D-0369 %s → 止める" % label, ok, detail))

        def passed(label, captured):
            results.append(("D-0369 %s → 止めない" % label, captured == "", "stdout=%r" % captured[:200]))

        day = "2031-06-01"  # 記事のコミットが無い日
        daily = session("daily", daily_tag, day)
        actions = ("取れた出典の範囲に題材を絞って", "1題材で読むページは5件まで", "rotate-today-tasks.py --hold",
                   "その題材の行にだけ書く", "全体の決まりとして書かない")

        # a
        blocked("a. 記事の公開なし・見送り行なし（文面に次の行動）", run(day, daily), *actions)
        # b
        passed("b. 紅茶の新規記事を公開済み", run("2031-06-02", session("d2", daily_tag, "2031-06-02")))

        # 公開の直後に今月節の行が完了になり、次の行が先頭に繰り上がっても止まらない
        day2 = session("d2b", daily_tag, "2031-06-02")
        for label, next_row in (("新規記事", "- [ ] [M-2] [新規記事執筆] 次の題材（next-slug・tea-leaves）"),
                                ("改修", "- [ ] [M-2] [改修] 本文の見直し（other-slug・how-to）"),
                                ("CTR改修", "- [ ] [M-2] [CTR改修] title の変更（other-slug・how-to）")):
            moved = month_tasks("tasks_moved.md", "- [x] [M-1] [新規記事執筆] 題材（tea-a・tea-leaves）\n" + next_row)
            passed("b. 公開した行が完了になり、先頭が%sの行に繰り上がった" % label, run("2031-06-02", day2, tasks=moved))

        # c・d 題材の保留（D-0374）
        urls = ["https://example.invalid/%d" % i for i in (1, 2, 3)]
        log = ["- %s | %s | s1" % (day, url) for url in urls]
        marks = [hold(day, url) for url in urls]
        none_row = month_tasks("tasks_none.md", "- [ ] [M-9] [CTR改修] title の変更（tea-a・how-to）")
        held_row = month_tasks("tasks_held.md", "- [ ] [M-1] [新規記事執筆] %s題材（new-slug・tea-leaves）" % marks[0])
        passed("c. 今日の保留3件（候補は残っている）", run(day, daily, log_lines=log, ideas_path=ideas("i3.md", *marks)))
        passed("c. 今日の保留3件（今月節1件＋ネタ帳2件）",
               run(day, daily, log_lines=log, tasks=held_row, ideas_path=ideas("i12.md", *marks[1:])))
        passed("c. 候補が尽きて、今日の保留1件", run(day, daily, log_lines=log, tasks=held_row, ideas_path=no_ideas))
        blocked("d. 今日の保留2件で候補が残っている",
                run(day, daily, log_lines=log, ideas_path=ideas("i2.md", *marks[:2])), "今日の保留 2件・残りの候補 2件", *actions)
        blocked("d. 候補が最初から0件で、記事も保留も無い（補充を求める）",
                run(day, daily, tasks=none_row, ideas_path=no_ideas), "今日の保留 0件・残りの候補 0件", "researcher を起動して", *actions)
        blocked("d. 3件のうち1件のURLが記録に無い",
                run(day, daily, log_lines=log[:2], ideas_path=ideas("i3.md", *marks)), *actions)
        blocked("d. URLの記録が前日の日付", run(day, daily, ideas_path=ideas("i3.md", *marks),
                log_lines=log[:2] + ["- 2031-05-31 | %s | s1" % urls[2]]), *actions)
        blocked("d. 3件のうち1件が前の日の保留", run(day, daily, log_lines=log,
                ideas_path=ideas("iold.md", marks[0], marks[1], hold("2031-05-31", urls[2]))), *actions)
        blocked("d. 3件のうち1件が手動の保留", run(day, daily, log_lines=log,
                ideas_path=ideas("iman.md", marks[0], marks[1], hold(day, None))), *actions)
        blocked("d. 廃止した見送り行（ARTICLE_SKIP）をレポートに3件", run(day, daily, log_lines=log,
                reports=["ARTICLE_SKIP slug=topic-%d url=%s 理由" % (i + 1, u) for i, u in enumerate(urls)]), *actions)

        # e
        whisky_tag = '<scheduled-task name="whisky-routine" file="x">\nx\n</scheduled-task>'
        passed("e. ウイスキーの予約実行", run(day, session("whisky", whisky_tag, day)))
        passed("e. 手動のセッション", run(day, session("manual", "今日の記事を見せて", day)))
        window_text = '\n<pasted_content id="x">\n【実行環境】新セッション\n</pasted_content>'
        passed("e. 窓口の指示文のセッション", run(day, session("window", window_text, day)))
        passed("e. 前の日に始まった日次の会話の続き", run(day, session("old", daily_tag, "2031-05-31")))
        passed("e. 会話記録が無い", run(day, os.path.join(workdir, "missing.jsonl")))

        # f 同じターンの2回目以降は、記事の検査が止めた回数の合計が3回に達するまで止める（D-0375）
        other_text = "Stop hook feedback:\n【警告】教訓の記録がありません"
        article_text = json.loads(run(day, daily))["reason"]

        def stopped(name, count, *extra, **first):
            """この検査が count 回止めた後の会話記録。差し戻しは本物の文面で足す。extra は足す発言。"""
            path = session(name, first.get("text", daily_tag), first.get("start", day))
            entries = [dict(type="user", isMeta=True, uuid="u%d" % i,
                            message=dict(content="Stop hook feedback:\n" + article_text)) for i in range(count)]
            with open(path, "a", encoding="utf-8") as f:
                for entry in entries + list(extra):
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            return path

        other = dict(type="user", isMeta=True, uuid="o", message=dict(content=other_text))
        quotes = [dict(type="user", message=dict(content="Stop hook feedback:\n" + article_text)),
                  dict(type="assistant", message=dict(content=[dict(type="text", text="Stop hook feedback: " + article_text)])),
                  dict(type="user", message=dict(content=[dict(type="tool_result", content="Stop hook feedback: " + article_text)]))]
        for count in (1, 2):
            blocked("f. 2回目以降の終了・止めた合計%d回" % count, run(day, stopped("f%d" % count, count), active=True), *actions)
        for count in (3, 4):
            passed("f. 2回目以降の終了・止めた合計%d回" % count, run(day, stopped("f%d" % count, count), active=True))
        for count in (0, 3, 5):
            blocked("f. 新しいターンの最初の終了・止めた合計%d回" % count, run(day, stopped("n%d" % count, count)), *actions)
        blocked("f. 2回目以降・ほかの検査が止めた分と、会話の中の引用は数えない（記事の分は2回）",
                run(day, stopped("fo", 2, other, other, *quotes), active=True), *actions)
        blocked("f. 2回目以降・ほかの検査だけが先に止めていた（記事の分は0回）", run(day, stopped("f0", 0, other), active=True), *actions)
        passed("f. 2回目以降・止めた記録が1つも見つからない（数えられない）", run(day, daily, active=True))
        saved_count = module.article_block_count
        module.article_block_count = lambda payload: saved_count(dict(transcript_path=os.path.join(workdir, "missing.jsonl")))
        passed("f. 2回目以降・会話記録を読めない（数えられない）", run(day, stopped("fx", 1), active=True))
        module.article_block_count = saved_count
        for active in (False, True):
            label = "2回目以降" if active else "最初の終了"
            passed("f. 記事を公開した日（%s）" % label,
                   run("2031-06-02", stopped("fp", 1, start="2031-06-02"), active=active))
            passed("f. 今日の保留3件（%s）" % label,
                   run(day, stopped("fh", 1), active=active, log_lines=log, ideas_path=ideas("i3.md", *marks)))
        passed("f. ウイスキーの予約実行（2回目以降）", run(day, stopped("fw", 1, text=whisky_tag), active=True))
        captured = run(day, stopped("fg", 1), active=True, reports=["# r"], pin=pin_next)
        blocked("f. 2回目以降・先行ピンも未完了（記事の分だけで止める）", captured, *actions)
        both = json.loads(captured) if captured else {}
        results.append(("D-0375 f. その JSON に先行ピンの【警告】を systemMessage で足す（止める理由には入れない）",
                        "dummy-pin-slug" in both.get("systemMessage", "") and "dummy-pin-slug" not in both.get("reason", ""), ""))
        captured = run(day, stopped("fg3", 3), active=True, reports=["# r"], pin=pin_next)
        results.append(("D-0375 f. 合計3回の後は、今までどおり先行ピンの【警告】だけを出す",
                        list(json.loads(captured or "{}")) == ["systemMessage"], captured[:200]))

        # g
        captured = run(day, daily, reports=["# r"], pin=pin_next)
        blocked("g. 先行ピンも未完了（1つの文面に両方の理由）", captured,
                "紅茶の新規記事の公開コミットがありません", "dummy-pin-slug", module.ADVANCE_PIN_RULE_SECTION)

        # ウイスキーの公開だけの日・改修の扱い
        blocked("ウイスキーの記事だけを公開した日",
                run("2031-06-03", session("d3", daily_tag, "2031-06-03")), *actions)
        revise_day = session("d4", daily_tag, "2031-06-04")
        passed("改修が題材の日に、その記事を改修", run("2031-06-04", revise_day, tasks=revise_row))
        blocked("改修が題材の日だが、別の記事の改修だけ",
                run("2031-06-04", revise_day, tasks=other_revise_row), *actions)
        blocked("新規記事が題材の日に改修だけ", run("2031-06-04", revise_day, tasks=new_row), *actions)
        for label, path in (("候補あり", three_ideas), ("候補なし", no_ideas)):
            blocked("CTR改修だけの日（%s）" % label,
                    run("2031-06-04", revise_day, tasks=none_row, ideas_path=path), *actions)
    finally:
        if saved_host is not None:
            os.environ["CLAUDE_CODE_HOST_SESSION_ID"] = saved_host
        shutil.rmtree(workdir, ignore_errors=True)

    return results


def run_prefix_consistency_cases(module):
    """D-0096: ガバナンス警告【のみ】・トークン追記【のみ】・未commit検知【のみ】の
    それぞれで、build()されたreasonの冒頭がNO_RESUMMARY_PREFIX定数と一致することを
    検証する。定数はテスト側にベタ書きせず本体からimportして比較する（本体と
    テストが一緒に書き換えられて検知漏れが起きることを防ぐため）。
    戻り値は (説明, 成否, 補足) のリスト。
    """
    results = []
    prefix = module.NO_RESUMMARY_PREFIX

    # --- 1. ガバナンス警告のみ（警告行を特定できる経路） ---
    reason = module.build_governance_reason(1, "【警告】テスト用ガバナンス警告\n")
    ok = bool(reason) and reason.startswith(prefix)
    results.append(
        ("D-0096-1. ガバナンス警告のみ（警告行あり） → reasonの冒頭がNO_RESUMMARY_PREFIX", ok, "")
    )

    # --- 2. ガバナンス警告のみ（警告行を特定できないフォールバック経路） ---
    reason_fallback = module.build_governance_reason(1, "【警告】を含まない予期しない標準出力")
    ok = bool(reason_fallback) and reason_fallback.startswith(prefix)
    results.append(
        ("D-0096-2. ガバナンス警告のみ（フォールバック経路） → reasonの冒頭がNO_RESUMMARY_PREFIX", ok, "")
    )

    # returncode == 0（警告なし）ではNoneを返すことも併せて確認する（誤検知防止）
    ok = module.build_governance_reason(0, "異常なし") is None
    results.append(("D-0096-2b. ガバナンス警告なし（returncode=0） → build_governance_reason()はNone", ok, ""))

    # --- 3. トークン追記のみ ---
    token_reason = module.build_token_reason("トークン使用量: (テスト値)")
    ok = bool(token_reason) and token_reason.startswith(prefix)
    results.append(
        ("D-0096-3. トークン追記のみ → reasonの冒頭がNO_RESUMMARY_PREFIX", ok, "")
    )

    # --- 4. 未commit検知のみ ---
    tmpdir = tempfile.mkdtemp(prefix="stophook_test_prefix_")
    try:
        _make_dirty_repo(tmpdir, "scripts/_dummy_dirty_prefix.txt")
        git_reason = module.check_git_dirty(tmpdir)
        ok = bool(git_reason) and git_reason.startswith(prefix)
        results.append(
            ("D-0096-4. 未commit検知のみ → reasonの冒頭がNO_RESUMMARY_PREFIX", ok, "")
        )
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

    return results


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    module = _load_module()
    heading = module.SUMMARY_HEADING
    detect = module.has_summary_heading_in

    cases = [
        # (説明, 入力メッセージ, 期待結果)
        ("無装飾（D-0080指示の1）: 「- 見出し」", "- %s\n本文" % heading, True),
        ("素の見出し行（装飾なし）", "%s\n本文" % heading, True),
        ("#見出し（D-0080指示の2）: ## 見出し", "## %s\n- 項目1\n- 項目2" % heading, True),
        ("### 見出し（#の個数違い）", "### %s\n本文" % heading, True),
        ("# 見出し（1個）", "# %s" % heading, True),
        (
            "太字（D-0080指示の3・実際にc3e43d4eセッションで発生した形）: **見出し**",
            "---\n\n**%s**\n- 項目1" % heading,
            True,
        ),
        ("__見出し__（アンダースコア太字）", "__%s__\n本文" % heading, True),
        ("見出しの前後に空白を含む ##見出し", "##  %s  \n本文" % heading, True),
        ("絵文字付き見出し: ## 📋 見出し", "## 📋 %s" % heading, True),
        (
            "地の文中の言及（行内に含まれる・意図的に緩めた判定のため今はTrue）",
            "この応答には「%s」という文言を含む応答が必要です。" % heading,
            True,
        ),
        ("見出しが存在しない", "## 【AIが今日やったこと／明日やること】\n本文", False),
        ("空文字列", "", False),
    ]

    failures = []
    total = 0

    print("=== 固定サマリー見出しの検知（D-0071・D-0081） ===")
    for description, message, expected in cases:
        total += 1
        actual = detect(message)
        status = "OK" if actual == expected else "NG"
        if actual != expected:
            failures.append(description)
        print("[%s] %s (expected=%s, actual=%s)" % (status, description, expected, actual))

    print("\n=== 未commit検知とblock()出力の単一性（D-0080・D-0082） ===")
    for description, ok, detail in run_git_and_reason_cases(module):
        total += 1
        status = "OK" if ok else "NG"
        if not ok:
            failures.append(description)
        suffix = " — %s" % detail if detail else ""
        print("[%s] %s%s" % (status, description, suffix))

    print("\n=== NO_RESUMMARY_PREFIXの3箇所一致（D-0096） ===")
    for description, ok, detail in run_prefix_consistency_cases(module):
        total += 1
        status = "OK" if ok else "NG"
        if not ok:
            failures.append(description)
        suffix = " — %s" % detail if detail else ""
        print("[%s] %s%s" % (status, description, suffix))

    print("\n=== main()の結線検証（D-0096補強・block()1回集約） ===")
    for description, ok, detail in run_main_integration_cases(module):
        total += 1
        status = "OK" if ok else "NG"
        if not ok:
            failures.append(description)
        suffix = " — %s" % detail if detail else ""
        print("[%s] %s%s" % (status, description, suffix))

    print("\n=== 先行ピンの未完了による継続の強制（D-0275・実日付に依存しない） ===")
    for description, ok, detail in run_advance_pin_cases(module):
        total += 1
        status = "OK" if ok else "NG"
        if not ok:
            failures.append(description)
        suffix = " — %s" % detail if (detail and not ok) else ""
        print("[%s] %s%s" % (status, description, suffix))

    print("\n=== 日次を実施した日の判定（今日節なしでも reports/・記事コミットで働く） ===")
    for description, ok, detail in run_daily_signal_cases(module):
        total += 1
        status = "OK" if ok else "NG"
        if not ok:
            failures.append(description)
        suffix = " — %s" % detail if (detail and not ok) else ""
        print("[%s] %s%s" % (status, description, suffix))

    print("\n=== 記事なしで終わる紅茶の予約実行を止める（D-0369・D-0374） ===")
    for description, ok, detail in run_article_guard_cases(module):
        total += 1
        status = "OK" if ok else "NG"
        if not ok:
            failures.append(description)
        suffix = " — %s" % detail if (detail and not ok) else ""
        print("[%s] %s%s" % (status, description, suffix))

    if failures:
        print("\n失敗: %d件 / 全%d件" % (len(failures), total))
        for description in failures:
            print("  - %s" % description)
        sys.exit(1)
    else:
        print("\n全%d件のテストにパスしました。" % total)
        sys.exit(0)


if __name__ == "__main__":
    main()
