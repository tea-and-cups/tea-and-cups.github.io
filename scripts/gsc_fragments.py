#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GSC の #付きURL の行（検索結果内の見出しへのリンク）を、記事の行へ畳む（D-0373）。

同じ検索結果の表示が、記事の行と #付きの行の両方に数えられるため、表示と順位は #付きの行を数えず、
クリックだけを記事の行へ足す。ページ別・検索語×ページ別の行を使う所は、この関数だけを通す
（growth-metrics.py の --fold-fragments と codex-gateway.py の _agg_rows が呼ぶ）。
"""


def fold_fragment_rows(series):
    """GSC の行のリストから #付きの行を畳んだ新しいリストを返す（入力は変えない）。

    同じ（query, # を除いた page）を1行にする。page の無い行（日別・検索語別）はそのまま。
    表示と順位は # の無い行の値、クリックは全部の和、ctr はクリック÷表示（表示0なら 0.0）。
    # の無い行が無い組は、表示 0・順位 None でクリックだけを持つ行になる。
    並びは入力のまま（表示 0 になった行だけ末尾へ）。#付きの行が無い組は元の行と同じ値。
    """
    groups, order = {}, []
    for index, rec in enumerate(series):
        page = rec.get("page")
        if page is None:
            key = ("", index)
        else:
            key = (rec.get("query"), page.split("#")[0])
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(rec)

    shown, clicks_only = [], []
    for key in order:
        rows = groups[key]
        bases = [r for r in rows if "#" not in (r.get("page") or "")]
        if len(bases) == len(rows) == 1:
            shown.append(dict(rows[0]))
            continue
        merged = dict(bases[0] if bases else rows[0])
        merged["page"] = key[1]
        merged["clicks"] = sum(r.get("clicks") or 0 for r in rows)
        merged["impressions"] = sum(r.get("impressions") or 0 for r in bases)
        weight = sum((r.get("position") or 0) * (r.get("impressions") or 0) for r in bases)
        if len(bases) != 1:
            merged["position"] = weight / merged["impressions"] if merged["impressions"] else None
        merged["ctr"] = merged["clicks"] / merged["impressions"] if merged["impressions"] else 0.0
        (shown if bases else clicks_only).append(merged)
    return shown + clicks_only
