# -*- coding: utf-8 -*-
r"""動画の片付け待ちを出す（開始時チェック・D-0342）。読むだけで、通信もファイルの書き込みもしない。

対象: Pinterest の台帳（data/video-posted.md）に行がある動画と見送り（build.json の mode=dropped）の動画のうち、
make-video.py の prune で消すもの（prune_plan）が残っているもの。判定と理由は make-video.py の cleanup_pending が正本。
  - 台帳に載ってから（見送りは drop した日から）make-video.py の CLEANUP_WARN_DAYS 日を過ぎていれば【警告】の行
  - 過ぎていなければ VIDEO_CLEANUP_PENDING の行（件数と理由。next が自動で片付ける見込みかどうか）
片付け待ちが無ければ何も出さない（session-start-check.py は見出しごと出さない）。

使い方:
  python site/scripts/check-video-cleanup.py [--date YYYY-MM-DD]
    --date は基準日の差し替え（検証用・既定は今日）

終了コード: 常に0（引数の誤りだけ2）
"""

import datetime
import importlib.util
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def load_make_video():
    spec = importlib.util.spec_from_file_location("make_video", os.path.join(SCRIPT_DIR, "make-video.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def report_lines(items, warn_days):
    """cleanup_pending の結果から出す行。空なら []"""
    if not items:
        return []
    auto = sum(1 for x in items if x["auto"])
    lines = ["VIDEO_CLEANUP_PENDING 片付け待ちの動画 %d件（next が自動で片付ける見込み %d件・自動では片付けられない %d件）"
             % (len(items), auto, len(items) - auto)]
    for x in items:
        since = "%s %s から%s日" % (x.get("since_label", "台帳"), x["since"] or "（日付不明）",x["days"] if x["days"] is not None else "?")
        what = "%s。%s" % (x["reason"], x["auto"] or "自動では片付けられない（理由を直してから make-video.py next か post-video-to-buffer.py --cleanup）")
        if x["overdue"]:
            lines.append("【警告】動画%d の片付けが%d日を過ぎても終わっていない（%s）: %s" % (x["n"], warn_days, since, what))
        else:
            lines.append("  動画%d（%s・%d日を過ぎたら警告）: %s" % (x["n"], since, warn_days, what))
    return lines


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    argv = list(sys.argv[1:] if argv is None else argv)
    today = datetime.date.today()
    if argv:
        if len(argv) != 2 or argv[0] != "--date":
            print("usage: check-video-cleanup.py [--date YYYY-MM-DD]")
            return 2
        try:
            today = datetime.date.fromisoformat(argv[1])
        except ValueError:
            print("--date は YYYY-MM-DD: %s" % argv[1])
            return 2
    mv = load_make_video()
    for line in report_lines(mv.cleanup_pending(today), mv.CLEANUP_WARN_DAYS):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
