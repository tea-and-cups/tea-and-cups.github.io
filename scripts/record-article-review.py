# -*- coding: utf-8 -*-
r"""quality-reviewer が記事に「公開可」を返したあとに実行し、審査の記録を台帳へ1行足す（D-0349）。

「要修正」「公開不可」のとき・審査の前には実行しない。公開可のあとに記事を直したら、
もう一度 quality-reviewer にかけてから実行し直す。

output/articles/<slug>.md のハッシュを data/article-review.tsv（slug・kind・date・sha256。
手で編集しない）へ追記する。publish-article.py は、今の本文と一致する記録が無いと公開・改修を止める。
ハッシュの計算・台帳の列は publish-article.py の article_review_hash・ARTICLE_REVIEW_COLUMNS が正本で、
ここには書き写さない。公開時と同じ本文で計算するため、先に CRLF を LF にそろえ、--kind new のときは
表のアンカーの自動付与も行う（公開時に付くものと同じ。--revise では付かないため --kind revise では行わない）。

限界: quality-reviewer を実際に呼んだかどうかまでは確かめない。

使い方:
  python site/scripts/record-article-review.py <slug> --kind new       新規公開
  python site/scripts/record-article-review.py <slug> --kind revise    改修（--revise）

終了コード: 0=記録した / 1=下書きが無い / 2=引数の誤り
"""

import argparse
import importlib.util
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def load_publish_article():
    spec = importlib.util.spec_from_file_location(
        "publish_article", os.path.join(SCRIPT_DIR, "publish-article.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def record(pa, slug, kind, ledger=None):
    """下書きのハッシュを台帳へ1行足す。戻り値は終了コード。"""
    draft_path = os.path.join(pa.DRAFTS_DIR, "%s.md" % slug)
    if not os.path.isfile(draft_path):
        print("エラー: output/articles/%s.md が見つかりません。記録していません" % slug)
        return 1
    pa.normalize_line_endings(draft_path, slug)
    if kind == "new":
        pa.fix_quick_table_anchors(slug)
    row = (slug, kind, pa.today_jst(), pa.article_review_hash(pa.read_text(draft_path)))
    path = ledger or pa.ARTICLE_REVIEW_LEDGER
    is_new = not os.path.isfile(path) or os.path.getsize(path) == 0
    with open(path, "a", encoding="utf-8", newline="") as f:
        if is_new:
            f.write("\t".join(pa.ARTICLE_REVIEW_COLUMNS) + "\n")
        f.write("\t".join(row) + "\n")
    print("審査を記録しました: %s" % "・".join(row))
    return 0


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="quality-reviewer の「公開可」のあとに審査を記録する")
    parser.add_argument("slug")
    parser.add_argument("--kind", required=True, choices=("new", "revise"))
    args = parser.parse_args()
    return record(load_publish_article(), args.slug, args.kind)


if __name__ == "__main__":
    sys.exit(main())
