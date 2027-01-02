# -*- coding: utf-8 -*-
r"""publish-article.py の記事の審査ゲートと record-article-review.py のテスト（D-0349）。

本物の記事・台帳・git には触れない。一時ディレクトリにダミーの下書き・公開済み記事・台帳を作り、
publish-article.py の置き場の定数を差し替える。公開前チェック群・週3本の確認・git はダミーにする
（git のダミーは呼ばれた引数を控えるだけで、何も実行しない）。一時ディレクトリは終了時に必ず消す。

確かめること:
  1. ゲート関数の5通り: 行なし／ハッシュ一致／ハッシュ不一致（下書きに1文字足す）／改修で記事mdに差分なし／開始日より前
  2. 公開処理に通したとき: 記録が無い・本文が変わった本番実行は、新規・--revise とも終了コード1で、コピーも git も
     しない。--dry-run は警告だけで終了コード0。記録があれば本番実行が最後まで進む
  3. 記録とゲートのハッシュが一致する: status・updated・改行コードの違いは数えない。表のアンカー付与の後の本文で取る
  4. record-article-review.py: 下書きが無ければ終了コード1で台帳に書かない

使い方: python site/scripts/test-article-review-gate.py
終了コード: 全件合格で0、1件でも不合格で1
"""

import contextlib
import importlib.util
import io
import os
import shutil
import sys
import tempfile
import types

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SLUG = "zz-test-article-review"
BEFORE, AFTER = "2026-12-12", "2026-12-14"   # 開始日（2026-12-13）の前と後
BASE = """---
title: "審査ゲートのテスト"
description: "ダミーの記事"
category: how-to
status: %s
updated: %s
---

本文の1行目です。

水の早見表です。

| 種類 | 特徴 |
|---|---|
| 軟水 | 香りが出やすい |

## 軟水

軟水の説明です。
"""

results = []


def check(label, ok, detail=""):
    results.append(ok)
    print("%s   %s%s" % ("OK" if ok else "NG", label, "" if ok else "\n%s" % detail))


def load(file_name):
    spec = importlib.util.spec_from_file_location(
        file_name[:-3].replace("-", "_"), os.path.join(SCRIPT_DIR, file_name))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def captured(func, *args, **kwargs):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = func(*args, **kwargs)
    return rc, buf.getvalue()


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    pa = load("publish-article.py")
    rec = load("record-article-review.py")
    anchor = load("check-anchor-consistency.py")
    tmp = tempfile.mkdtemp(prefix="article-review-")
    git_calls = []
    try:
        drafts, posts = os.path.join(tmp, "drafts"), os.path.join(tmp, "posts")
        os.makedirs(drafts)
        os.makedirs(posts)
        ledger = os.path.join(tmp, "article-review.tsv")
        draft, post = os.path.join(drafts, SLUG + ".md"), os.path.join(posts, SLUG + ".md")

        def fake_git(*args):
            git_calls.append(args)
            return types.SimpleNamespace(returncode=0, stdout="0\n", stderr="")

        def fake_fix(slug):
            anchor.fix_anchors(slug)

        anchor.DRAFTS_DIR = drafts
        pa.DRAFTS_DIR, pa.POSTS_DIR, pa.ARTICLE_REVIEW_LEDGER = drafts, posts, ledger
        pa.git, pa.fix_quick_table_anchors = fake_git, fake_fix
        pa.run_checks = lambda *a, **k: True
        pa._revise_checks = lambda path: ([], 1)
        pa.check_category_quota = lambda *a, **k: (True, "  OK  週3本の確認（ダミー）")
        pa.posts_head_problem = lambda slug: None
        pa.mark_daily_session = lambda: None
        pa.today_jst = lambda: AFTER
        topic_calls = []  # 題材の片付け（D-0374）は本物の docs/ を書き換えるため、呼ばれたことだけを記録する
        pa.complete_topic = lambda slug, drink: topic_calls.append(slug) or ["  題材の片付け（ダミー）"]

        ctr_calls = []  # [CTR改修] の行の完了（D-0375）も、呼ばれたことだけを記録する
        pa.complete_ctr_row = lambda slug, before, after: ctr_calls.append((slug, before, after)) or ["  CTR改修の行（ダミー）"]

        def reset(draft_text, post_text=None):
            """下書き・公開済み・台帳を作り直し、git の控えを空にする。"""
            for path in (draft, post, ledger):
                if os.path.exists(path):
                    os.remove(path)
            del git_calls[:]
            pa.write_text(draft, draft_text)
            if post_text is not None:
                pa.write_text(post, post_text)

        def publish(*flags):
            sys.argv = ["publish-article.py", SLUG] + list(flags)
            return captured(pa._run, {"slug": None, "dry_run": False, "failed_check": None})

        def revise(*flags):
            return captured(pa._run_revise, [SLUG] + list(flags))

        def gate(text, today=AFTER, dry_run=False, published=None, kind="new"):
            ok, lines = pa.check_article_review(SLUG, text, kind, dry_run, today, published, ledger)
            return ok, "\n".join(lines)

        new_text = BASE % ("draft", "2026-12-10")
        old_post = BASE % ("published", "2026-11-01")
        revised = old_post.replace("1行目です。", "1行目を直しました。")
        held = "HELD_UNREVIEWED_ARTICLE: %s" % SLUG
        next_cmd = "python site/scripts/record-article-review.py %s --kind " % SLUG

        print("--- 1. ゲート関数の5通り（一時台帳） ---")
        reset(new_text)
        ok, text = gate(new_text)
        check("行なし → 止める・次のコマンドを表示", not ok and held in text and next_cmd + "new" in text, text)
        rc, text = captured(rec.record, pa, SLUG, "new", ledger)
        recorded_text = pa.read_text(draft)
        ok, text2 = gate(recorded_text)
        check("ハッシュ一致 → 通す", rc == 0 and ok and held not in text2, text + text2)
        ok, text = gate(recorded_text + "あ")
        check("ハッシュ不一致（下書きに1文字足す） → 止める", not ok and held in text and "変わっています" in text, text)
        ok, text = gate(old_post.replace("2026-11-01", AFTER), published=old_post, kind="revise")
        check("改修で記事mdに差分なし（updated だけ違う） → 記録が無くても通す", ok and held not in text, text)
        ok, text = gate(new_text + "未審査", today=BEFORE)
        check("開始日より前 → 記録が無くても通す", ok and held not in text, text)

        print("--- 2. 公開処理に通したとき ---")
        reset(new_text)
        rc, text = publish()
        check("新規・本番・行なし → 終了コード1・コピーも git もしない",
              rc == 1 and held in text and not os.path.exists(post) and not git_calls, text)
        check("  └ 下書きの status は draft のまま", "status: draft" in pa.read_text(draft))
        reset(new_text)
        rc, text = publish("--dry-run")
        check("新規・--dry-run・行なし → 警告を出して終了コード0",
              rc == 0 and "【警告】" + held in text and not os.path.exists(post), text)
        captured(rec.record, pa, SLUG, "new")
        rc, text = publish()
        check("新規・本番・記録あり → 終了コード0・コピーまで進む",
              rc == 0 and held not in text and os.path.exists(post) and any(c[0] == "add" for c in git_calls), text)
        rc, text = publish()
        check("新規・published 化の後の再実行も、同じ記録で通る", rc == 0 and held not in text, text)
        check("題材の片付けは、新規公開が成功したときだけ呼ぶ（行なし・--dry-run では呼ばない・D-0374）",
              topic_calls == [SLUG, SLUG], repr(topic_calls))

        reset(revised, old_post)
        rc, text = revise()
        check("改修・本番・行なし → 終了コード1・公開済みを変えず git もしない",
              rc == 1 and held in text and next_cmd + "revise" in text
              and pa.read_text(post) == old_post and not git_calls, text)
        rc, text = revise("--dry-run")
        check("改修・--dry-run・行なし → 警告を出して終了コード0", rc == 0 and "【警告】" + held in text, text)
        captured(rec.record, pa, SLUG, "revise")
        pa.write_text(draft, revised + "あ")
        rc, text = revise()
        check("改修・本番・審査後に1文字足す → 終了コード1・公開済みを変えない",
              rc == 1 and held in text and pa.read_text(post) == old_post, text)
        pa.write_text(draft, revised)
        rc, text = revise()
        check("改修・本番・記録あり → 終了コード0・コピーまで進む",
              rc == 0 and held not in text and "1行目を直しました。" in pa.read_text(post), text)
        check("題材の片付けは --revise では呼ばない（D-0374）", topic_calls == [SLUG, SLUG], repr(topic_calls))
        check("[CTR改修] の行の完了は、--revise が成功したときだけ、変更前と変更後の本文を渡して呼ぶ（D-0375）",
              len(ctr_calls) == 1 and ctr_calls[0][:2] == (SLUG, old_post) and "1行目を直しました。" in ctr_calls[0][2], repr(ctr_calls))
        reset(revised.replace("ダミーの記事", "説明文だけ変更").replace("を直しました", "です"), old_post)
        rc, text = revise()
        check("改修・本番・description だけの変更も審査の対象", rc == 1 and held in text, text)
        reset(old_post, old_post)
        rc, text = revise()
        check("画像だけ（記事mdに差分なし）の --revise は、ゲートより前の「差分がありません」で従来どおり終わる",
              rc == 1 and held not in text and "差分がありません" in text, text)

        print("--- 3. ハッシュ ---")
        base = pa.article_review_hash(old_post)
        check("status・updated・改行コードの違いは数えない",
              pa.article_review_hash(BASE % ("draft", "2026-12-31")) == base
              and pa.article_review_hash(old_post.replace("\n", "\r\n")) == base)
        check("title の変更は数える", pa.article_review_hash(old_post.replace("のテスト", "の試験")) != base)
        check("本文にある「status:」の行は固定値にしない",
              pa.article_review_hash(old_post + "status: a\n") != pa.article_review_hash(old_post + "status: b\n"))
        reset(new_text)
        captured(rec.record, pa, SLUG, "new")
        check("--kind new の記録は、表のアンカー付与の後の本文で取る",
              "[軟水](#軟水)" in pa.read_text(draft)
              and pa.load_article_reviews(ledger)[-1]["sha256"] == pa.article_review_hash(pa.read_text(draft))
              != pa.article_review_hash(new_text))
        reset(revised, old_post)
        captured(rec.record, pa, SLUG, "revise")
        check("--kind revise の記録は下書きにアンカーを付けない", pa.read_text(draft) == revised)

        print("--- 4. record-article-review.py ---")
        reset(new_text)
        os.remove(draft)
        rc, text = captured(rec.record, pa, SLUG, "new")
        check("下書きが無い → 終了コード1・台帳に書かない", rc == 1 and not os.path.exists(ledger), text)
        reset(new_text)
        captured(rec.record, pa, SLUG, "new")
        captured(rec.record, pa, SLUG, "revise")
        lines = pa.read_text(ledger).splitlines()
        check("見出し＋1回の実行につき1行", len(lines) == 3 and lines[0] == "slug\tkind\tdate\tsha256"
              and lines[1].split("\t")[:3] == [SLUG, "new", AFTER], "\n".join(lines))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    check("一時ディレクトリを削除した", not os.path.exists(tmp))

    print("\n結果: %d件中 %d件合格" % (len(results), sum(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
