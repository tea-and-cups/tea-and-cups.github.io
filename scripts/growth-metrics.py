# -*- coding: utf-8 -*-
r"""Growth Agent 用の外部数値 read-only ブローカー（GA4 / GSC / Buffer の参照のみ・親スクリプト非変更）。

Growth Agent（別セッションのサブ運用）が外部の数値を取得するときの唯一の入口。
Codex からシェル実行される前提で、標準出力に契約JSONを1個だけ出す。

方針:
  - 読み取り専用。書き込み系の引数・API・GraphQL mutation は一切持たない。
  - 呼べる操作は ALLOWED_OPERATIONS に列挙した固定クエリのみ。許可外は exit 1。
  - パラメータ範囲外（lookback-days 1..90 / limit 1..100 以外）は丸めず exit 1。
    丸めると Growth Agent 側が「要求と結果の差」に気づけなくなるため。
  - data/google-token.json は読むだけ。refresh はメモリ内のみで、ファイルへ書き戻さない
    （書き戻しは親スクリプト fetch-ga4-metrics.py の責務。ここは触らない）。
  - 出力予定の文字列は emit() 内の assert_no_secrets() を必ず通す。資格情報の実値が
    混ざっていたらマスクせず即停止し、一致文字列そのものは出力しない。

使い方:
  python site/scripts/growth-metrics.py ga4 --operation ga4.daily_traffic --lookback-days 7
  python site/scripts/growth-metrics.py gsc --operation gsc.search_analytics --lookback-days 28 --limit 28
  python site/scripts/growth-metrics.py buffer --operation buffer.account
  python site/scripts/growth-metrics.py buffer --operation buffer.sent_posts --lookback-days 7 --limit 25
  python site/scripts/growth-metrics.py buffer --operation buffer.aggregated_metrics --lookback-days 7
  python site/scripts/growth-metrics.py pins --operation pins.daily_metrics --lookback-days 30
  python site/scripts/growth-metrics.py ga4 --operation ga4.page_traffic --lookback-days 28 --limit 20
  python site/scripts/growth-metrics.py gsc --operation gsc.search_analytics_by_query --lookback-days 28 --limit 20
  python site/scripts/growth-metrics.py gsc --operation gsc.search_analytics_by_page --lookback-days 28 --limit 20
  python site/scripts/growth-metrics.py gsc --operation gsc.search_analytics_by_query_page --lookback-days 28 --limit 20
  python site/scripts/growth-metrics.py ga4 --operation ga4.page_traffic --since 2026-09-21 --until 2026-09-27 --limit 100
  python site/scripts/growth-metrics.py ga4 --operation ga4.source_landing --since 2026-10-05 --until 2026-10-11 --limit 100
  python site/scripts/growth-metrics.py pins --operation pins.daily_totals --since 2026-08-24 --until 2026-09-27 --compare-weeks 4

期間の指定（D-0265）:
  --since/--until（日本時間の日付 YYYY-MM-DD・両方必須・--lookback-days とは併用不可）で
  期間を固定できる。指定が無いときは従来どおり実行日基準の --lookback-days 窓。
  GA4・GSC・pins.daily_totals が受け付ける（他は警告つきで無視）。範囲は 1..90 日・未来日は不可。
  GSC の日付は Search Console 側の基準日（米国太平洋時間）で、日本時間の日付とは最大1日ずれうる。
  ga4.daily_traffic・gsc.search_analytics・pins.daily_totals は --compare-weeks N（1..11）で
  data.comparison（対象週=until で終わる7日・前週・N週前・直前N週の週平均）を足せる。
  窓が 7×(N+1) 日未満ならエラー。欠損日（系列に無い日・pinsは欠損フラグの日）は合計から除外し
  その日数を明示する。GA4・GSC の出力には data.totals（行数・指標の合計）が付く。
  これらは data 直下への追加のみで、data.series の行の形・既存キー・coverage は変えない。

分割取得と確定値（指定したときだけ効く。指定が無ければ挙動は変わらない）:
  --start-row N は順位付けした行の先頭 N 行を飛ばす（ga4.source_landing・gsc.search_analytics_by_query／
  _by_page／_by_query_page）。--limit の上限100を超える行を、100行ずつ取り切るために使う。
  --data-state final は gsc.search_analytics だけで、確定した日の行だけを返す（既定は all）。
  --fold-fragments は gsc.search_analytics_by_page／_by_query_page だけで、#付きURLの行を記事の行へ
  畳んでから順位付けする（表示と順位は # の行を数えず、クリックだけを足す。gsc_fragments.py・D-0373）。
  --all-rows は gsc.search_analytics_by_page だけで、--limit で切らずに全行を返す（APIの呼び出しは1回の
  まま。実験の判定が全記事の合計を出すために使う・D-0376）。

終了コード: 0=正常（status ok）/ 1=エラー（status error・許可外・範囲外・secretガード作動）
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import statistics
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))
TOKEN_PATH = os.path.join(PROJECT_ROOT, "data", "google-token.json")

if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

SCHEMA_VERSION = 1

GA4_PROPERTY_ID = "547119508"  # 「琥珀時間」・親スクリプト fetch-ga4-metrics.py と同一
GA4_SOURCE = "google_analytics_data_api_v1beta"
GA4_ENTITY_ID = "properties/%s" % GA4_PROPERTY_ID
GA4_METRICS = ("sessions", "activeUsers", "screenPageViews")
# ga4.page_traffic 専用。順序はGA4 orderBysで指定する降順ソート対象（screenPageViews）を先頭に置く。
GA4_PAGE_METRICS = ("screenPageViews", "sessions", "activeUsers")

# GSC（Search Console）・親スクリプト check-gsc-status.py の SITE_URL と同一。
# URLプレフィックス型プロパティの登録文字列（末尾スラッシュあり）。
GSC_SITE_URL = "https://kohaku-jikan.com/"
GSC_SOURCE = "google_search_console_searchanalytics_v1"
GSC_ENTITY_ID = GSC_SITE_URL
# searchanalytics.query が date 次元で返す指標。clicks/impressions は整数、
# ctr/position は小数として格納する。
GSC_INT_METRICS = ("clicks", "impressions")
GSC_FLOAT_METRICS = ("ctr", "position")
# gsc.search_analytics_by_query / by_page 専用。searchanalytics.query は query/page 次元に
# サーバー側 orderBy を持たないため、この上限まで1回で取得してから impressions 降順に
# ブローカー側でソートし、--limit 件へ切り詰める（GSCの1リクエストあたり最大値）。
GSC_DIMENSION_FETCH_ROW_LIMIT = 25000

BUFFER_SOURCE = "buffer_graphql"

# pins.daily_metrics（D-0218）: data/pin-daily-metrics.tsv（D-0217・fetch-pin-daily-metrics.py が
# 差分保存する唯一の正本）を読むだけ。外部APIは一切呼ばない。
PIN_DAILY_METRICS_TSV = os.path.join(PROJECT_ROOT, "data", "pin-daily-metrics.tsv")
PIN_EXCLUSION_REASONS = ("identity_unavailable", "aspect_ratio_not_2_3", "duplicate_detected")

# pins.daily_totals（D-0265）: 同じTSVを日別に合算し、欠損日を印する。
# duplicate_detected=true の行と data_status=DELETED の行（削除済みピン・fetch-pin-daily-metrics.py が
# 404 で書き換える）は、欠損日の判定・合計の両方から外す（比較の対象外の行）。
PINS_TOTALS_SOURCE = "pin_daily_metrics_tsv"
PINS_TOTALS_ENTITY_ID = "pinterest:account"
PIN_TOTALS_METRICS = ("impressions", "saves", "outbound_clicks", "pin_clicks")
PIN_PROCESSING_STATUS = "PROCESSING"
PIN_DELETED_STATUS = "DELETED"
# 欠損フラグ: 行数が前後 PIN_NEIGHBOR_DAYS 日ずつの行数の中央値の PIN_MISSING_RATIO 未満の日。
PIN_NEIGHBOR_DAYS = 3
PIN_MISSING_RATIO = 0.9

LOOKBACK_MIN, LOOKBACK_MAX = 1, 90
COMPARE_WEEKS_MIN, COMPARE_WEEKS_MAX = 1, 11
LIMIT_MIN, LIMIT_MAX = 1, 100
START_ROW_MAX = 100000
DEFAULT_LOOKBACK_DAYS = 7

# GA4 / GSC の HTTP リクエスト先（固定文字列）。可変部は既存の property_id / siteUrl のみ。
# 旧実装は googleapiclient(httplib2) 経由だったが、httplib2 は PySocks 未導入時に
# HTTPS の proxy 設定を黙って無視し直結してしまう（Codex managed proxy 配下で
# GA4/GSC だけが到達してしまう不整合の原因）。google-auth の requests transport
# （AuthorizedSession）へ寄せ、proxy 環境変数を尊重させる。
GA4_RUNREPORT_URL = "https://analyticsdata.googleapis.com/v1beta/%s:runReport" % GA4_ENTITY_ID
GSC_SEARCHANALYTICS_URL_TEMPLATE = (
    "https://searchconsole.googleapis.com/webmasters/v3/sites/%s/searchAnalytics/query"
)
HTTP_TIMEOUT_SECONDS = 30

# observe_buffer_readonly.py の ACCOUNT_QUERY と同一（読み取り専用・変数なし・1コール）。
BUFFER_ACCOUNT_QUERY = """
query BufferObservationAccount {
  account {
    id
    organizations { id name }
  }
}
"""

# buffer.sent_posts（D-0253）: posts(input:{organizationId}) は channelId による絞り込みが
# 無いため（実測確認済み）、全チャンネル分を新しい順（デフォルト順）に first/after でページ
# 送りしつつ、各投稿の channel.service で Threads/X だけへ絞り込む。日付での絞り込み引数は
# 無いため、lookback の開始日より古い sentAt に達したらページ送りを止める。
BUFFER_SENT_POSTS_QUERY = """
query BufferObservationSentPosts($organizationId: OrganizationId!, $first: Int, $after: String) {
  posts(input: {organizationId: $organizationId, filter: {status: sent}}, first: $first, after: $after) {
    pageInfo { hasNextPage endCursor }
    edges {
      node {
        id
        text
        sentAt
        channel { service }
        metrics { type value }
      }
    }
  }
}
"""

# buffer.aggregated_metrics（D-0253）: 実測確認済みの入力は organizationId・channelIds・
# startDateTime・endDateTime。AggregatedPostMetrics 型は metrics フィールドしか持たず
# （channel や id を要求すると GRAPHQL_VALIDATION_FAILED になることを実測確認済み）、
# channelIds に複数渡すと合算値になるため、チャネル別の内訳を得るには1チャンネルずつ呼ぶ。
BUFFER_AGGREGATED_METRICS_QUERY = """
query BufferObservationAggregatedMetrics($organizationId: OrganizationId!, $channelIds: [ChannelId!]!, $startDateTime: DateTime!, $endDateTime: DateTime!) {
  aggregatedPostMetrics(input: {organizationId: $organizationId, channelIds: $channelIds, startDateTime: $startDateTime, endDateTime: $endDateTime}) {
    metrics { type value }
  }
}
"""

# Buffer 側で「呼んでよい read クエリ」の明示リスト。buffer_api.assert_operation_allowed()
# とは別に、broker 自身がもう一段チェックする（二重チェック）。
BUFFER_READ_ALLOWED = frozenset([
    "BufferObservationAccount",
    "BufferObservationSentPosts",
    "BufferObservationAggregatedMetrics",
])

# Instagram は停止中（D-0240）のため buffer.sent_posts / buffer.aggregated_metrics の対象外。
BUFFER_SNS_SERVICES = frozenset(["threads", "twitter"])

# buffer.sent_posts の安全弁（Bufferのレート制限は24時間250リクエスト・
# https://developers.buffer.com/guides/api-limits.html）。1回の呼び出しでこれを超えて
# ページ送りし続けない。
BUFFER_SENT_POSTS_MAX_PAGES = 30

# buffer.aggregated_metrics のチャネルID源。buffer-list-channels.py --save が書く台帳
# （post-pins-to-buffer.py と同じ考え方・投稿のたびにAPIでチャンネルIDを引き直さない）。
BUFFER_CHANNELS_TSV = os.path.join(PROJECT_ROOT, "data", "buffer-channels.tsv")


class BrokerError(Exception):
    """許可外操作・範囲外パラメータ・取得失敗をまとめて表す。"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class SecretLeak(Exception):
    """出力予定の文字列に資格情報の実値が混ざっていたときに送出する。"""


def iso_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


# --- secret ガード -----------------------------------------------------------

_ISO_DATETIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]?\d{0,2}:?\d{0,2}")
_MIN_SECRET_LEN = 12


def _collect_secret_values() -> list[str]:
    """出力に現れてはいけない資格情報の実値を集める。

    - .env の値のうち、長さ十分でISO日時ではないもの（トークン・シークレット類）
    - data/google-token.json の token / refresh_token / client_secret の実値
    失敗しても握りつぶさず、取れた分だけで検査する（取得失敗自体は上位で扱う）。
    """
    values: list[str] = []

    try:
        from env_loader import load_env

        for raw in load_env().values():
            if not isinstance(raw, str):
                continue
            candidate = raw.strip()
            if len(candidate) < _MIN_SECRET_LEN:
                continue
            if _ISO_DATETIME_RE.match(candidate):
                continue
            values.append(candidate)
    except Exception:
        pass

    try:
        with open(TOKEN_PATH, "r", encoding="utf-8") as handle:
            token = json.load(handle)
        for key in ("token", "refresh_token", "client_secret"):
            candidate = token.get(key)
            if isinstance(candidate, str) and len(candidate) >= _MIN_SECRET_LEN:
                values.append(candidate.strip())
    except Exception:
        pass

    # 重複排除（順序は問わない）
    return sorted(set(v for v in values if v))


def assert_no_secrets(text: str) -> None:
    """text に資格情報の実値が部分一致で含まれていたら SecretLeak を送出する。

    例外メッセージには一致した文字列そのものを載せない（漏洩経路を作らないため）。
    """
    for secret in _collect_secret_values():
        if secret and secret in text:
            raise SecretLeak(
                "potential credential material detected in the output payload; aborting"
            )


# --- 出力 contract ---------------------------------------------------------


def _base_payload(service: str, operation: str, params: dict) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "service": service,
        "operation": operation,
        "status": "ok",
        "generated_at": iso_now(),
        "params": params,
        "coverage": {"state": "unknown", "reason": ""},
        "warnings": [],
        "data": {"series": [], "snapshot": {}},
    }


def emit(payload: dict, exit_code: int) -> None:
    """標準出力へ契約JSONを1個だけ出して終了する。唯一の出力関門。

    - assert_no_secrets() を通してから出す。
    - secretガード作動時は、資格情報を含まない固定のエラーJSONを1個だけ出して exit 1。
    - 例外経路もすべてこの関数を通す（生文字列が出るのを防ぐ）。
    """
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    try:
        assert_no_secrets(text)
    except SecretLeak:
        safe = {
            "schema_version": SCHEMA_VERSION,
            "service": payload.get("service"),
            "operation": payload.get("operation"),
            "status": "error",
            "generated_at": iso_now(),
            "params": {},
            "coverage": {
                "state": "unknown",
                "reason": "aborted before coverage could be evaluated",
            },
            "warnings": [],
            "data": {"series": [], "snapshot": {}},
            "error": {
                "code": "secret_guard_tripped",
                "message": (
                    "potential credential material detected in output; "
                    "emission aborted without disclosing the match"
                ),
            },
        }
        sys.stdout.write(json.dumps(safe, ensure_ascii=False, sort_keys=True) + "\n")
        raise SystemExit(1)
    sys.stdout.write(text + "\n")
    raise SystemExit(exit_code)


def emit_error(service, operation, params, code: str, message: str) -> None:
    payload = _base_payload(service or None, operation or None, params or {})
    payload["status"] = "error"
    payload["coverage"]["reason"] = "not evaluated because the request failed before fetch"
    payload["error"] = {"code": code, "message": message}
    emit(payload, 1)


# --- パラメータ検証 -------------------------------------------------------


def _int_in_range(label: str, value, low: int, high: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise BrokerError("param_out_of_range", "%s must be an integer" % label)
    if parsed < low or parsed > high:
        raise BrokerError(
            "param_out_of_range",
            "%s must be within %d..%d (got %s); values are not rounded" % (label, low, high, value),
        )
    return parsed


def _period_bounds(params: dict) -> tuple[dt.date, dt.date]:
    """取得期間 (start, end) を返す。--since/--until があればそれ（日本時間の日付）、
    無ければ従来どおり実行日基準の lookback_days 窓。
    """
    if params.get("since") and params.get("until"):
        return dt.date.fromisoformat(params["since"]), dt.date.fromisoformat(params["until"])
    end_date = dt.date.today()
    return end_date - dt.timedelta(days=params["lookback_days"] - 1), end_date


def _series_totals(series: list, metric_names, lower_bound: bool, scope_note: str | None = None,
                   lower_bound_note: str | None = None) -> dict:
    """data.totals: 返した行数と、整数指標の合計。lower_bound が真なら合計は下限値と明示する。"""
    sums = {name: 0 for name in metric_names}
    for record in series:
        for name in metric_names:
            value = record.get(name)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                sums[name] += value
    totals = {"row_count": len(series), "metrics": sums, "is_lower_bound": bool(lower_bound)}
    if lower_bound:
        totals["note"] = lower_bound_note or (
            "合計は下限値（取得行が --limit などの上限に達したため、これより下位の行は"
            "合計に含まれない / the sums are lower bounds: the row cap was reached)"
        )
    if scope_note:
        totals["scope"] = scope_note
    return totals


def _week_summary(daily: dict, excluded_dates, metric_names, until: dt.date, weeks_ago: int) -> dict:
    end = until - dt.timedelta(days=7 * weeks_ago)
    start = end - dt.timedelta(days=6)
    sums = {name: 0 for name in metric_names}
    used = 0
    excluded: list[str] = []
    for offset in range(7):
        day = (start + dt.timedelta(days=offset)).isoformat()
        if day in daily and day not in excluded_dates:
            used += 1
            for name in metric_names:
                sums[name] += daily[day].get(name) or 0
        else:
            excluded.append(day)
    return {
        "start": start.isoformat(), "end": end.isoformat(), "weeks_ago": weeks_ago,
        "totals": sums, "days_used": used, "excluded_days": excluded,
    }


def _build_comparison(daily: dict, excluded_dates, metric_names, until: dt.date, compare_weeks: int) -> dict:
    """data.comparison（D-0265）。対象週=until で終わる7日、前週、N週前、直前N週の週平均。

    daily: {YYYY-MM-DD: {指標名: 値}}。excluded_dates と daily に無い日は欠損日として
    合計から除外し、週ごとの excluded_days と全体の excluded_missing_days に明示する。
    欠損日を除いた分だけ週の合計は小さくなる（補完・按分はしない）。
    """
    weeks = [_week_summary(daily, excluded_dates, metric_names, until, k)
             for k in range(compare_weeks + 1)]
    prior = weeks[1:]
    averages = {
        name: round(sum(w["totals"][name] for w in prior) / len(prior), 2)
        for name in metric_names
    }
    return {
        "definition": (
            "target_week is the 7 days ending at the window end (until); previous_week is the 7 "
            "days before it; n_weeks_ago is the week compare_weeks weeks before target_week; "
            "prior_weeks_average is the mean of the weekly totals of the compare_weeks weeks "
            "before target_week. Missing days are excluded from the sums, not imputed."
        ),
        "compare_weeks": compare_weeks,
        "metrics": list(metric_names),
        "target_week": weeks[0],
        "previous_week": weeks[1],
        "n_weeks_ago": weeks[compare_weeks],
        "prior_weeks_average": {
            "weeks": compare_weeks, "averages": averages,
            "days_used": sum(w["days_used"] for w in prior),
        },
        "excluded_missing_days": sum(len(w["excluded_days"]) for w in weeks),
    }


def _daily_from_series(series: list, metric_names) -> dict:
    """date 付きで unknown_reason が無い行だけを {日付: {指標: 値}} にする（比較用）。"""
    daily: dict = {}
    for record in series:
        day = record.get("date")
        if not day or record.get("unknown_reason"):
            continue
        if all(isinstance(record.get(name), (int, float)) for name in metric_names):
            daily[day] = {name: record[name] for name in metric_names}
    return daily


def _attach_comparison_if_requested(payload: dict, params: dict, series: list, metric_names) -> None:
    compare_weeks = params.get("compare_weeks")
    if not compare_weeks:
        return
    _, end_date = _period_bounds(params)
    payload["data"]["comparison"] = _build_comparison(
        _daily_from_series(series, metric_names), set(), metric_names, end_date, compare_weeks
    )


# --- GA4 ------------------------------------------------------------------


def _format_ga4_date(raw) -> str | None:
    text = str(raw) if raw is not None else ""
    if len(text) == 8 and text.isdigit():
        return "%s-%s-%s" % (text[:4], text[4:6], text[6:])
    return None


def run_ga4_daily_traffic(params: dict) -> dict:
    from google.auth.transport.requests import AuthorizedSession, Request
    from google.oauth2.credentials import Credentials

    lookback_days = params["lookback_days"]
    limit = params["limit"]

    start_date, end_date = _period_bounds(params)
    params["period"] = {"start_date": start_date.isoformat(), "end_date": end_date.isoformat()}

    if not os.path.exists(TOKEN_PATH):
        raise BrokerError("token_missing", "data/google-token.json not found")

    try:
        creds = Credentials.from_authorized_user_file(TOKEN_PATH)
    except (OSError, ValueError) as exc:
        raise BrokerError("token_unreadable", "could not load google-token.json: %s" % exc)

    if not creds.valid:
        if creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())  # メモリ内のみ。ファイルへ書き戻さない。
            except Exception as exc:  # noqa: BLE001 - refresh 失敗は人手対応が必要
                raise BrokerError("token_refresh_failed", "OAuth refresh failed: %s" % exc)
        else:
            raise BrokerError("token_invalid", "stored credential is not usable and cannot be refreshed")

    body = {
        "dateRanges": [{"startDate": params["period"]["start_date"], "endDate": params["period"]["end_date"]}],
        "dimensions": [{"name": "date"}],
        "metrics": [{"name": name} for name in GA4_METRICS],
        "orderBys": [{"dimension": {"dimensionName": "date"}}],
        "keepEmptyRows": True,
        "limit": str(limit),
    }

    session = AuthorizedSession(creds)
    try:
        http_response = session.post(
            GA4_RUNREPORT_URL,
            params={"alt": "json"},
            json=body,
            timeout=HTTP_TIMEOUT_SECONDS,
        )
    except Exception as exc:  # noqa: BLE001 - connect / proxy / timeout failures
        raise BrokerError("ga4_transport_error", "GA4 request failed: %s" % type(exc).__name__)
    finally:
        session.close()

    if http_response.status_code >= 400:
        # レスポンス本文は出力しない（secret ガードを通す前提を崩さない）。
        raise BrokerError("ga4_api_error", "GA4 runReport failed: HTTP %s" % http_response.status_code)

    try:
        response = http_response.json()
    except ValueError as exc:
        raise BrokerError("ga4_transport_error", "GA4 request failed: %s" % type(exc).__name__)

    fetched_at = iso_now()
    rows = response.get("rows") or []
    series: list[dict] = []
    returned_dates: set[str] = set()

    for row in rows:
        dim_values = row.get("dimensionValues") or []
        metric_values = row.get("metricValues") or []
        date_str = _format_ga4_date(dim_values[0].get("value") if dim_values else None)
        reasons: list[str] = []
        record = {
            "source": GA4_SOURCE,
            "fetched_at": fetched_at,
            "entity_id": GA4_ENTITY_ID,
        }
        if date_str:
            record["date"] = date_str
            record["observed_at"] = date_str + "T00:00:00+00:00"
            returned_dates.add(date_str)
        else:
            record["observed_at"] = fetched_at
            reasons.append("GA4 row had a missing or invalid date dimension")
        for index, name in enumerate(GA4_METRICS):
            value = None
            if index < len(metric_values):
                try:
                    value = int(metric_values[index].get("value"))
                except (TypeError, ValueError, AttributeError):
                    value = None
            if value is None:
                reasons.append("%s was missing or not an integer" % name)
            else:
                record[name] = value
        record["unknown_reason"] = "; ".join(reasons) if reasons else None
        series.append(record)

    warnings: list[str] = []
    expected_dates = {
        (start_date + dt.timedelta(days=offset)).isoformat()
        for offset in range(lookback_days)
    }
    missing_dates = sorted(expected_dates - returned_dates)
    if missing_dates:
        warnings.append(
            "%d of %d requested dates were absent from the response (e.g. %s)"
            % (len(missing_dates), lookback_days, ", ".join(missing_dates[:3]))
        )
    if limit < lookback_days:
        warnings.append(
            "limit=%d is below the %d-day window; the series may be truncated by the API"
            % (limit, lookback_days)
        )

    payload = _base_payload("ga4", "ga4.daily_traffic", params)
    payload["generated_at"] = fetched_at
    payload["warnings"] = warnings
    payload["coverage"]["reason"] = (
        "GA4 Data API v1beta runReport exposes no data-finality field; the most recent "
        "day may be intraday and this is not machine-distinguishable"
    )
    payload["data"]["series"] = series
    payload["data"]["snapshot"] = {}
    payload["data"]["totals"] = _series_totals(series, GA4_METRICS, limit < lookback_days)
    _attach_comparison_if_requested(payload, params, series, GA4_METRICS)
    return payload


def run_ga4_page_traffic(params: dict) -> dict:
    return _run_ga4_dimension_report(
        params, "ga4.page_traffic", "pagePath", "page_path",
        "this is a page-level aggregate over the whole lookback window (not a per-day "
        "breakdown), ranked by screenPageViews via the API's own orderBys",
        "sum of the returned pagePath rows")


def run_ga4_source_medium(params: dict) -> dict:
    return _run_ga4_dimension_report(
        params, "ga4.source_medium", "sessionSourceMedium", "session_source_medium",
        "this is a sessionSourceMedium aggregate over the whole window (not a per-day "
        "breakdown), ranked by screenPageViews via the API's own orderBys",
        "sum of the returned sessionSourceMedium rows")


def run_ga4_source_landing(params: dict) -> dict:
    return _run_ga4_dimension_report(
        params, "ga4.source_landing", ("sessionSourceMedium", "landingPage"),
        ("session_source_medium", "landing_page"),
        "this is a sessionSourceMedium x landingPage aggregate over the whole window (not a "
        "per-day breakdown), ranked by screenPageViews via the API's own orderBys",
        "sum of the returned sessionSourceMedium x landingPage rows")


def _run_ga4_dimension_report(params: dict, operation: str, dimension, record_key,
                              coverage_text: str, totals_label: str) -> dict:
    # dimension / record_key は文字列（1次元）か、同じ長さのタプル（複数次元・ga4.source_landing）。
    dimensions = (dimension,) if isinstance(dimension, str) else tuple(dimension)
    record_keys = (record_key,) if isinstance(record_key, str) else tuple(record_key)
    from google.auth.transport.requests import AuthorizedSession, Request
    from google.oauth2.credentials import Credentials

    lookback_days = params["lookback_days"]
    limit = params["limit"]

    start_date, end_date = _period_bounds(params)
    params["period"] = {"start_date": start_date.isoformat(), "end_date": end_date.isoformat()}

    if not os.path.exists(TOKEN_PATH):
        raise BrokerError("token_missing", "data/google-token.json not found")

    try:
        creds = Credentials.from_authorized_user_file(TOKEN_PATH)
    except (OSError, ValueError) as exc:
        raise BrokerError("token_unreadable", "could not load google-token.json: %s" % exc)

    if not creds.valid:
        if creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())  # メモリ内のみ。ファイルへ書き戻さない。
            except Exception as exc:  # noqa: BLE001 - refresh 失敗は人手対応が必要
                raise BrokerError("token_refresh_failed", "OAuth refresh failed: %s" % exc)
        else:
            raise BrokerError("token_invalid", "stored credential is not usable and cannot be refreshed")

    body = {
        "dateRanges": [{"startDate": params["period"]["start_date"], "endDate": params["period"]["end_date"]}],
        "dimensions": [{"name": name} for name in dimensions],
        "metrics": [{"name": name} for name in GA4_PAGE_METRICS],
        "orderBys": [{"metric": {"metricName": "screenPageViews"}, "desc": True}],
        "limit": str(limit),
    }
    if "start_row" in params:
        # 分割取得（--start-row）。同じ PV の行の順がページをまたいで入れ替わらないよう、次元でも並べる。
        body["offset"] = str(params["start_row"])
        body["orderBys"] += [{"dimension": {"dimensionName": name}} for name in dimensions]

    session = AuthorizedSession(creds)
    try:
        http_response = session.post(
            GA4_RUNREPORT_URL,
            params={"alt": "json"},
            json=body,
            timeout=HTTP_TIMEOUT_SECONDS,
        )
    except Exception as exc:  # noqa: BLE001 - connect / proxy / timeout failures
        raise BrokerError("ga4_transport_error", "GA4 request failed: %s" % type(exc).__name__)
    finally:
        session.close()

    if http_response.status_code >= 400:
        # レスポンス本文は出力しない（secret ガードを通す前提を崩さない）。
        raise BrokerError("ga4_api_error", "GA4 runReport failed: HTTP %s" % http_response.status_code)

    try:
        response = http_response.json()
    except ValueError as exc:
        raise BrokerError("ga4_transport_error", "GA4 request failed: %s" % type(exc).__name__)

    fetched_at = iso_now()
    rows = response.get("rows") or []
    series: list[dict] = []

    for row in rows:
        dim_values = row.get("dimensionValues") or []
        metric_values = row.get("metricValues") or []
        reasons: list[str] = []
        record = {
            "source": GA4_SOURCE,
            "fetched_at": fetched_at,
            "entity_id": GA4_ENTITY_ID,
            "observed_at": fetched_at,
        }
        for dim_index, (dim_name, key) in enumerate(zip(dimensions, record_keys)):
            dim_value = dim_values[dim_index].get("value") if dim_index < len(dim_values) else None
            if dim_value:
                record[key] = dim_value
            else:
                reasons.append("GA4 row had a missing or empty %s dimension" % dim_name)
        for index, name in enumerate(GA4_PAGE_METRICS):
            value = None
            if index < len(metric_values):
                try:
                    value = int(metric_values[index].get("value"))
                except (TypeError, ValueError, AttributeError):
                    value = None
            if value is None:
                reasons.append("%s was missing or not an integer" % name)
            else:
                record[name] = value
        record["unknown_reason"] = "; ".join(reasons) if reasons else None
        series.append(record)

    warnings: list[str] = []
    if len(rows) >= limit:
        warnings.append(
            "returned row count reached limit=%d; lower-ranked pages beyond this list are not included"
            % limit
        )

    payload = _base_payload("ga4", operation, params)
    payload["generated_at"] = fetched_at
    payload["warnings"] = warnings
    payload["coverage"]["reason"] = (
        "GA4 Data API v1beta runReport exposes no data-finality field; " + coverage_text
    )
    payload["data"]["series"] = series
    payload["data"]["snapshot"] = {}
    payload["data"]["totals"] = _series_totals(
        series, GA4_PAGE_METRICS, len(rows) >= limit, totals_label)
    return payload


# --- GSC (Search Console) --------------------------------------------------


def run_gsc_search_analytics(params: dict) -> dict:
    from urllib.parse import quote

    from google.auth.transport.requests import AuthorizedSession, Request
    from google.oauth2.credentials import Credentials

    lookback_days = params["lookback_days"]
    limit = params["limit"]

    start_date, end_date = _period_bounds(params)
    params["period"] = {"start_date": start_date.isoformat(), "end_date": end_date.isoformat()}

    if not os.path.exists(TOKEN_PATH):
        raise BrokerError("token_missing", "data/google-token.json not found")

    try:
        creds = Credentials.from_authorized_user_file(TOKEN_PATH)
    except (OSError, ValueError) as exc:
        raise BrokerError("token_unreadable", "could not load google-token.json: %s" % exc)

    if not creds.valid:
        if creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())  # メモリ内のみ。ファイルへ書き戻さない。
            except Exception as exc:  # noqa: BLE001 - refresh 失敗は人手対応が必要
                raise BrokerError("token_refresh_failed", "OAuth refresh failed: %s" % exc)
        else:
            raise BrokerError("token_invalid", "stored credential is not usable and cannot be refreshed")

    body = {
        "startDate": params["period"]["start_date"],
        "endDate": params["period"]["end_date"],
        "dimensions": ["date"],
        "rowLimit": limit,
        "dataState": params.get("data_state", "all"),
    }

    url = GSC_SEARCHANALYTICS_URL_TEMPLATE % quote(GSC_SITE_URL, safe="")
    session = AuthorizedSession(creds)
    try:
        http_response = session.post(
            url,
            params={"alt": "json"},
            json=body,
            timeout=HTTP_TIMEOUT_SECONDS,
        )
    except Exception as exc:  # noqa: BLE001 - connect / proxy / timeout failures
        raise BrokerError("gsc_transport_error", "GSC request failed: %s" % type(exc).__name__)
    finally:
        session.close()

    if http_response.status_code >= 400:
        # レスポンス本文は出力しない（secret ガードを通す前提を崩さない）。
        raise BrokerError(
            "gsc_api_error",
            "GSC searchanalytics.query failed: HTTP %s" % http_response.status_code,
        )

    try:
        response = http_response.json()
    except ValueError as exc:
        raise BrokerError("gsc_transport_error", "GSC request failed: %s" % type(exc).__name__)

    fetched_at = iso_now()
    rows = response.get("rows") or []
    series: list[dict] = []
    returned_dates: set[str] = set()

    for row in rows:
        keys = row.get("keys") or []
        date_str = str(keys[0]) if keys and keys[0] else None
        # date 次元は "YYYY-MM-DD" 文字列。書式が違えば日付なし扱い。
        if date_str and not _ISO_DATETIME_RE.match(date_str):
            date_str = None
        reasons: list[str] = []
        record = {
            "source": GSC_SOURCE,
            "fetched_at": fetched_at,
            "entity_id": GSC_ENTITY_ID,
        }
        if date_str:
            record["date"] = date_str
            record["observed_at"] = date_str + "T00:00:00+00:00"
            returned_dates.add(date_str)
        else:
            record["observed_at"] = fetched_at
            reasons.append("GSC row had a missing or invalid date key")
        for name in GSC_INT_METRICS:
            raw = row.get(name)
            try:
                record[name] = int(round(float(raw)))
            except (TypeError, ValueError):
                reasons.append("%s was missing or not numeric" % name)
        for name in GSC_FLOAT_METRICS:
            raw = row.get(name)
            try:
                record[name] = float(raw)
            except (TypeError, ValueError):
                reasons.append("%s was missing or not numeric" % name)
        record["unknown_reason"] = "; ".join(reasons) if reasons else None
        series.append(record)

    warnings: list[str] = []
    expected_dates = {
        (start_date + dt.timedelta(days=offset)).isoformat()
        for offset in range(lookback_days)
    }
    missing_dates = sorted(expected_dates - returned_dates)
    if missing_dates:
        warnings.append(
            "%d of %d requested dates were absent from the response (e.g. %s); "
            "GSC omits zero-traffic days and lags the most recent 2-3 days"
            % (len(missing_dates), lookback_days, ", ".join(missing_dates[:3]))
        )
    if limit < lookback_days:
        warnings.append(
            "limit=%d is below the %d-day window; the series is truncated by rowLimit"
            % (limit, lookback_days)
        )

    payload = _base_payload("gsc", "gsc.search_analytics", params)
    payload["generated_at"] = fetched_at
    payload["warnings"] = warnings
    payload["coverage"]["reason"] = (
        "Search Console reporting is delayed by a few days and searchanalytics.query "
        "exposes no per-row finality flag; whether a given day is fully settled cannot "
        "be determined from the API (反映遅延の有無をAPIから判定できない)"
    )
    payload["data"]["series"] = series
    payload["data"]["snapshot"] = {}
    payload["data"]["totals"] = _series_totals(series, GSC_INT_METRICS, limit < lookback_days)
    _attach_comparison_if_requested(payload, params, series, GSC_INT_METRICS)
    return payload


def _gsc_impressions_sort_key(row: dict) -> float:
    try:
        return float(row.get("impressions"))
    except (TypeError, ValueError):
        return -1.0


def _fold_gsc_rows(rows: list, dimensions: list[str]) -> list:
    """API の行（keys の並び＝dimensions）を gsc_fragments.fold_fragment_rows で畳み、同じ形で返す。"""
    from gsc_fragments import fold_fragment_rows

    records = []
    for row in rows:
        rec = {name: row.get(name) for name in GSC_INT_METRICS + GSC_FLOAT_METRICS}
        rec.update(zip(dimensions, row.get("keys") or []))
        records.append(rec)
    return [dict({name: rec.get(name) for name in GSC_INT_METRICS + GSC_FLOAT_METRICS},
                 keys=[rec.get(name) for name in dimensions])
            for rec in fold_fragment_rows(records)]


def _run_gsc_dimension_report(params: dict, operation: str, dimensions: list[str]) -> dict:
    from urllib.parse import quote

    from google.auth.transport.requests import AuthorizedSession, Request
    from google.oauth2.credentials import Credentials

    lookback_days = params["lookback_days"]
    limit = params["limit"]
    dimension = "-".join(dimensions)  # 出力文言用（単一次元では従来と同一の文字列）

    start_date, end_date = _period_bounds(params)
    params["period"] = {"start_date": start_date.isoformat(), "end_date": end_date.isoformat()}

    if not os.path.exists(TOKEN_PATH):
        raise BrokerError("token_missing", "data/google-token.json not found")

    try:
        creds = Credentials.from_authorized_user_file(TOKEN_PATH)
    except (OSError, ValueError) as exc:
        raise BrokerError("token_unreadable", "could not load google-token.json: %s" % exc)

    if not creds.valid:
        if creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())  # メモリ内のみ。ファイルへ書き戻さない。
            except Exception as exc:  # noqa: BLE001 - refresh 失敗は人手対応が必要
                raise BrokerError("token_refresh_failed", "OAuth refresh failed: %s" % exc)
        else:
            raise BrokerError("token_invalid", "stored credential is not usable and cannot be refreshed")

    body = {
        "startDate": params["period"]["start_date"],
        "endDate": params["period"]["end_date"],
        "dimensions": list(dimensions),
        "rowLimit": GSC_DIMENSION_FETCH_ROW_LIMIT,
        "dataState": "all",
    }

    url = GSC_SEARCHANALYTICS_URL_TEMPLATE % quote(GSC_SITE_URL, safe="")
    session = AuthorizedSession(creds)
    try:
        http_response = session.post(
            url,
            params={"alt": "json"},
            json=body,
            timeout=HTTP_TIMEOUT_SECONDS,
        )
    except Exception as exc:  # noqa: BLE001 - connect / proxy / timeout failures
        raise BrokerError("gsc_transport_error", "GSC request failed: %s" % type(exc).__name__)
    finally:
        session.close()

    if http_response.status_code >= 400:
        # レスポンス本文は出力しない（secret ガードを通す前提を崩さない）。
        raise BrokerError(
            "gsc_api_error",
            "GSC searchanalytics.query failed: HTTP %s" % http_response.status_code,
        )

    try:
        response = http_response.json()
    except ValueError as exc:
        raise BrokerError("gsc_transport_error", "GSC request failed: %s" % type(exc).__name__)

    fetched_at = iso_now()
    all_rows = response.get("rows") or []
    fetched_count = len(all_rows)
    if params.get("fold_fragments"):
        all_rows = _fold_gsc_rows(all_rows, dimensions)
    # searchanalytics.query は query/page 次元にサーバー側 orderBy を持たないため、
    # ここで impressions 降順に並べ替えてから --limit 件へ切り詰める。
    sorted_rows = sorted(all_rows, key=_gsc_impressions_sort_key, reverse=True)
    start_row = params.get("start_row", 0)
    if "start_row" in params:
        # 分割取得（--start-row）。同じ表示回数の行は次元の値で順を固定し、ページをまたぐ重複・欠けを防ぐ。
        sorted_rows = sorted(sorted(all_rows, key=lambda r: [str(k) for k in r.get("keys") or []]),
                             key=_gsc_impressions_sort_key, reverse=True)
    if params.get("all_rows"):   # --all-rows: 取得済みの全行を返す（取り直さない）
        start_row, limit = 0, max(len(all_rows), 1)
    rows = sorted_rows[start_row:start_row + limit]
    series: list[dict] = []

    for row in rows:
        keys = row.get("keys") or []
        reasons: list[str] = []
        record = {
            "source": GSC_SOURCE,
            "fetched_at": fetched_at,
            "entity_id": GSC_ENTITY_ID,
            "observed_at": fetched_at,
        }
        for index, dim_name in enumerate(dimensions):
            key_value = str(keys[index]) if len(keys) > index and keys[index] else None
            if key_value:
                record[dim_name] = key_value
            else:
                reasons.append("GSC row had a missing or empty %s key" % dim_name)
        for name in GSC_INT_METRICS:
            raw = row.get(name)
            try:
                record[name] = int(round(float(raw)))
            except (TypeError, ValueError):
                reasons.append("%s was missing or not numeric" % name)
        for name in GSC_FLOAT_METRICS:
            raw = row.get(name)
            try:
                record[name] = float(raw)
            except (TypeError, ValueError):
                reasons.append("%s was missing or not numeric" % name)
        record["unknown_reason"] = "; ".join(reasons) if reasons else None
        series.append(record)

    warnings: list[str] = []
    if len(all_rows) > start_row + limit:
        warnings.append(
            "%d rows were fetched and ranked by impressions; %d lower-ranked %s values beyond "
            "limit=%d are not included"
            % (len(all_rows), len(all_rows) - start_row - limit, dimension, limit)
        )
    if fetched_count >= GSC_DIMENSION_FETCH_ROW_LIMIT:
        warnings.append(
            "the underlying fetch reached its own %d-row cap; the true top-%d by impressions "
            "cannot be guaranteed if more than %d %s values exist"
            % (GSC_DIMENSION_FETCH_ROW_LIMIT, limit, GSC_DIMENSION_FETCH_ROW_LIMIT, dimension)
        )

    payload = _base_payload("gsc", operation, params)
    payload["generated_at"] = fetched_at
    payload["warnings"] = warnings
    payload["coverage"]["reason"] = (
        "Search Console reporting is delayed by a few days and searchanalytics.query exposes no "
        "per-row finality flag; this is a %s-level aggregate over the whole lookback window "
        "(not a per-day breakdown), ranked by impressions by this broker (the API itself has no "
        "server-side orderBy for this dimension)" % dimension
    )
    payload["data"]["series"] = series
    payload["data"]["snapshot"] = {}
    payload["data"]["totals"] = _series_totals(
        series, GSC_INT_METRICS,
        len(all_rows) > limit or fetched_count >= GSC_DIMENSION_FETCH_ROW_LIMIT,
        "sum of the returned %s rows (queries Google withholds for privacy are not in the API rows)"
        % dimension)
    return payload


def run_gsc_search_analytics_by_query(params: dict) -> dict:
    return _run_gsc_dimension_report(params, "gsc.search_analytics_by_query", ["query"])


def run_gsc_search_analytics_by_page(params: dict) -> dict:
    return _run_gsc_dimension_report(params, "gsc.search_analytics_by_page", ["page"])


def run_gsc_search_analytics_by_query_page(params: dict) -> dict:
    return _run_gsc_dimension_report(
        params, "gsc.search_analytics_by_query_page", ["query", "page"]
    )


# --- Buffer ------------------------------------------------------------------


def run_buffer_account(params: dict) -> dict:
    try:
        from buffer_api import (
            BufferApiError,
            BufferGuardError,
            assert_operation_allowed,
            graphql,
        )
        from env_loader import EnvLoaderError
    except Exception as exc:  # noqa: BLE001
        raise BrokerError("buffer_import_error", "could not import buffer_api: %s" % exc)

    # 二重チェック: (1) broker 自身の read 許可リスト (2) buffer_api のガード
    if "BufferObservationAccount" not in BUFFER_READ_ALLOWED:
        raise BrokerError("buffer_not_allowed", "operation is not in the broker read allow-list")
    if "mutation" in BUFFER_ACCOUNT_QUERY.lower():
        raise BrokerError("buffer_not_read_only", "refusing: query text contains 'mutation'")
    try:
        assert_operation_allowed(BUFFER_ACCOUNT_QUERY)
    except BufferGuardError as exc:
        raise BrokerError("buffer_guard_error", "buffer_api rejected the query: %s" % exc)

    try:
        data = graphql(BUFFER_ACCOUNT_QUERY, {})  # API 呼び出しはこの1回のみ
    except BufferApiError as exc:
        raise BrokerError("buffer_api_error", "Buffer API call failed: %s" % exc)
    except EnvLoaderError as exc:
        raise BrokerError("buffer_env_error", "Buffer credential unavailable: %s" % exc)
    except Exception as exc:  # noqa: BLE001
        raise BrokerError("buffer_transport_error", "Buffer request failed: %s" % type(exc).__name__)

    fetched_at = iso_now()
    account = (data or {}).get("account") or {}
    account_id = account.get("id")
    organizations = [
        {"id": org.get("id"), "name": org.get("name")}
        for org in (account.get("organizations") or [])
    ]

    reasons = [
        "observed_at falls back to fetched_at because the Buffer account query exposes "
        "no server-side observation timestamp"
    ]
    if account_id is None:
        reasons.append("account id was absent from the Buffer response")

    snapshot = {
        "source": BUFFER_SOURCE,
        "fetched_at": fetched_at,
        "observed_at": fetched_at,
        "entity_id": account_id or "buffer:account",
        "unknown_reason": "; ".join(reasons),
        "account_id": account_id,
        "organization_count": len(organizations),
        "organizations": organizations,
    }

    payload = _base_payload("buffer", "buffer.account", params)
    payload["generated_at"] = fetched_at
    payload["coverage"]["reason"] = (
        "the Buffer GraphQL account query returns no coverage or completeness metadata"
    )
    payload["data"]["series"] = []
    payload["data"]["snapshot"] = snapshot
    return payload


def _buffer_read(query: str, operation_name: str, variables: dict) -> dict:
    """buffer.sent_posts / buffer.aggregated_metrics 共通の読み取り1回分。

    二重チェック: (1) broker 自身の read 許可リスト BUFFER_READ_ALLOWED
    (2) buffer_api.assert_operation_allowed()。すべての失敗を BrokerError に正規化する。
    """
    try:
        from buffer_api import (
            BufferApiError,
            BufferGuardError,
            assert_operation_allowed,
            graphql,
        )
        from env_loader import EnvLoaderError
    except Exception as exc:  # noqa: BLE001
        raise BrokerError("buffer_import_error", "could not import buffer_api: %s" % exc)

    if operation_name not in BUFFER_READ_ALLOWED:
        raise BrokerError(
            "buffer_not_allowed",
            "operation is not in the broker read allow-list: %s" % operation_name,
        )
    if "mutation" in query.lower():
        raise BrokerError("buffer_not_read_only", "refusing: query text contains 'mutation'")
    try:
        assert_operation_allowed(query)
    except BufferGuardError as exc:
        raise BrokerError("buffer_guard_error", "buffer_api rejected the query: %s" % exc)

    try:
        return graphql(query, variables, operation_name=operation_name)
    except BufferApiError as exc:
        raise BrokerError("buffer_api_error", "Buffer API call failed: %s" % exc)
    except EnvLoaderError as exc:
        raise BrokerError("buffer_env_error", "Buffer credential unavailable: %s" % exc)
    except Exception as exc:  # noqa: BLE001
        raise BrokerError("buffer_transport_error", "Buffer request failed: %s" % type(exc).__name__)


def _buffer_org_id() -> str:
    data = _buffer_read(BUFFER_ACCOUNT_QUERY, "BufferObservationAccount", {})
    organizations = ((data or {}).get("account") or {}).get("organizations") or []
    if not organizations or not organizations[0].get("id"):
        raise BrokerError("buffer_org_missing", "Buffer account query returned no organization id")
    return organizations[0]["id"]


def _read_buffer_channels_tsv() -> list[tuple[str, str, str]]:
    """data/buffer-channels.tsv を読み [(service, channel_id, name), ...] を返す（無ければ空）。

    buffer-list-channels.py --save が書く台帳と同じ書式（1行目ヘッダー・タブ区切り・
    service/channel_id/name）。post-pins-to-buffer.py の読み方に合わせる。
    """
    if not os.path.exists(BUFFER_CHANNELS_TSV):
        return []
    rows: list[tuple[str, str, str]] = []
    with open(BUFFER_CHANNELS_TSV, "r", encoding="utf-8") as handle:
        header_skipped = False
        for line in handle:
            line = line.rstrip("\n")
            if not line.strip():
                continue
            if not header_skipped:
                header_skipped = True
                continue
            parts = line.split("\t")
            if len(parts) < 3:
                continue
            service, channel_id, name = parts[0].strip().lower(), parts[1].strip(), parts[2].strip()
            if service and channel_id:
                rows.append((service, channel_id, name))
    return rows


def _buffer_window(params: dict, lookback_days: int):
    """(end, start, upper_bound) を返し、params["period"] を設定する。

    --since/--until 指定時（params に since/until がある）は、日本時間のその日の 00:00:00 から
    23:59:59.999 までを UTC に直した窓にする（upper_bound は窓の終端・送信日時の絞り込みに使う）。
    指定が無いときは従来どおり「いま」から lookback_days 日前までで、upper_bound は None。
    """
    if params.get("since") and params.get("until"):
        jst = dt.timezone(dt.timedelta(hours=9))
        since = dt.date.fromisoformat(params["since"])
        until = dt.date.fromisoformat(params["until"])
        start_date = dt.datetime.combine(since, dt.time.min, tzinfo=jst).astimezone(dt.timezone.utc)
        end_date = (dt.datetime.combine(until, dt.time.min, tzinfo=jst) + dt.timedelta(days=1)
                    - dt.timedelta(milliseconds=1)).astimezone(dt.timezone.utc)
        params["period"] = {"start_date": since.isoformat(), "end_date": until.isoformat()}
        return end_date, start_date, end_date
    end_date = dt.datetime.now(dt.timezone.utc)
    start_date = end_date - dt.timedelta(days=lookback_days)
    params["period"] = {
        "start_date": start_date.date().isoformat(),
        "end_date": end_date.date().isoformat(),
    }
    return end_date, start_date, None


def run_buffer_sent_posts(params: dict) -> dict:
    lookback_days = params["lookback_days"]
    page_size = params["limit"]
    end_date, start_date, upper_bound = _buffer_window(params, lookback_days)

    fetched_at = iso_now()
    series: list[dict] = []
    warnings: list[str] = []

    org_id = _buffer_org_id()

    after = None
    pages = 0
    reached_period_edge = False
    hit_page_cap = False
    while True:
        pages += 1
        if pages > BUFFER_SENT_POSTS_MAX_PAGES:
            hit_page_cap = True
            break
        data = _buffer_read(
            BUFFER_SENT_POSTS_QUERY,
            "BufferObservationSentPosts",
            {"organizationId": org_id, "first": page_size, "after": after},
        )
        posts = (data or {}).get("posts") or {}
        edges = posts.get("edges") or []
        for edge in edges:
            node = (edge or {}).get("node") or {}
            sent_at = node.get("sentAt")
            reasons: list[str] = []
            sent_dt = None
            if sent_at:
                try:
                    sent_dt = dt.datetime.fromisoformat(sent_at.replace("Z", "+00:00"))
                except ValueError:
                    reasons.append("sentAt could not be parsed as an ISO datetime")
            else:
                reasons.append("sentAt was missing from the Buffer response")
            if sent_dt is not None and sent_dt < start_date:
                reached_period_edge = True
                break
            if sent_dt is not None and upper_bound is not None and sent_dt > upper_bound:
                continue
            service = ((node.get("channel") or {}).get("service") or "").strip().lower()
            if service not in BUFFER_SNS_SERVICES:
                continue
            metrics = [
                {"type": m.get("type"), "value": m.get("value")}
                for m in (node.get("metrics") or [])
            ]
            series.append({
                "source": BUFFER_SOURCE,
                "fetched_at": fetched_at,
                "entity_id": node.get("id") or "buffer:post",
                "observed_at": sent_at or fetched_at,
                "service": service,
                "text": node.get("text"),
                "sent_at": sent_at,
                "metrics": metrics,
                "unknown_reason": "; ".join(reasons) if reasons else None,
            })
        if reached_period_edge:
            break
        page_info = posts.get("pageInfo") or {}
        if not page_info.get("hasNextPage"):
            break
        after = page_info.get("endCursor")
        if not after:
            break

    if hit_page_cap:
        warnings.append(
            "stopped after %d pages (BUFFER_SENT_POSTS_MAX_PAGES) before reaching the start "
            "of the requested period; the series is incomplete for lookback_days=%d"
            % (BUFFER_SENT_POSTS_MAX_PAGES, lookback_days)
        )

    payload = _base_payload("buffer", "buffer.sent_posts", params)
    payload["generated_at"] = fetched_at
    payload["warnings"] = warnings
    payload["coverage"]["reason"] = (
        "posts(input:{organizationId}) has no channelId or date filter (confirmed by probing "
        "the live schema); this operation pages newest-first and stops once a post's sentAt "
        "precedes the requested period, filtering to %s client-side (Instagram is paused, D-0240)"
        % "/".join(sorted(BUFFER_SNS_SERVICES))
    )
    payload["coverage"]["state"] = "as_of_fetch"
    payload["coverage"]["pages_fetched"] = pages
    payload["data"]["series"] = series
    payload["data"]["snapshot"] = {}
    return payload


def run_buffer_aggregated_metrics(params: dict) -> dict:
    lookback_days = params["lookback_days"]
    end_date, start_date, _upper = _buffer_window(params, lookback_days)

    channels = [row for row in _read_buffer_channels_tsv() if row[0] in BUFFER_SNS_SERVICES]
    if not channels:
        raise BrokerError(
            "buffer_channels_missing",
            "%s has no threads/twitter rows; run "
            "`python site/scripts/buffer-list-channels.py --save` first" % BUFFER_CHANNELS_TSV,
        )

    fetched_at = iso_now()
    org_id = _buffer_org_id()

    start_str = start_date.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    end_str = end_date.strftime("%Y-%m-%dT%H:%M:%S.000Z")

    series: list[dict] = []
    for service, channel_id, name in channels:
        data = _buffer_read(
            BUFFER_AGGREGATED_METRICS_QUERY,
            "BufferObservationAggregatedMetrics",
            {
                "organizationId": org_id,
                "channelIds": [channel_id],
                "startDateTime": start_str,
                "endDateTime": end_str,
            },
        )
        metrics = ((data or {}).get("aggregatedPostMetrics") or {}).get("metrics") or []
        series.append({
            "source": BUFFER_SOURCE,
            "fetched_at": fetched_at,
            "entity_id": channel_id,
            "observed_at": fetched_at,
            "service": service,
            "channel_name": name,
            "metrics": [{"type": m.get("type"), "value": m.get("value")} for m in metrics],
            "unknown_reason": (
                "aggregatedPostMetrics exposes no server-side observation timestamp; "
                "observed_at falls back to fetched_at"
            ),
        })

    payload = _base_payload("buffer", "buffer.aggregated_metrics", params)
    payload["generated_at"] = fetched_at
    payload["coverage"]["reason"] = (
        "aggregatedPostMetrics is called once per channel (its own schema has no per-channel "
        "breakdown when multiple channelIds are given; confirmed by probing the live schema); "
        "channel ids come from %s (Instagram rows are skipped, D-0240)" % BUFFER_CHANNELS_TSV
    )
    payload["coverage"]["state"] = "as_of_fetch"
    payload["coverage"]["channels_queried"] = [c[1] for c in channels]
    payload["data"]["series"] = series
    payload["data"]["snapshot"] = {}
    return payload


# --- pins.daily_metrics（TSV参照のみ）----------------------------------------


def _read_pin_daily_metrics_tsv() -> tuple[list, list[str]]:
    """data/pin-daily-metrics.tsv をそのまま読む。無ければ空リストを返す（推測で埋めない）。

    戻り値: (行のリスト（列名→文字列の辞書のまま）, 列名の順序)
    """
    if not os.path.exists(PIN_DAILY_METRICS_TSV):
        return [], []
    with open(PIN_DAILY_METRICS_TSV, "r", encoding="utf-8") as handle:
        header = None
        rows = []
        for line in handle:
            line = line.rstrip("\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            cells = line.split("\t")
            if header is None:
                header = cells
                continue
            rows.append(dict(zip(header, cells)))
    return rows, (header or [])


def run_pins_daily_metrics(params: dict) -> dict:
    lookback_days = params["lookback_days"]
    end_date = dt.date.today()
    start_date = end_date - dt.timedelta(days=lookback_days - 1)
    params["period"] = {"start_date": start_date.isoformat(), "end_date": end_date.isoformat()}

    all_rows, columns = _read_pin_daily_metrics_tsv()
    fetched_at = iso_now()

    # coverage はTSV全体（lookbackの範囲外も含む）から数える。件数の正本はTSVそのもの。
    total_pins = len(set(r.get("pin_number", "") for r in all_rows if r.get("pin_number")))
    identity_available_pins = len(set(
        r.get("pin_number", "") for r in all_rows
        if r.get("pin_number") and r.get("group_info_density") and r.get("group_cta")
    ))
    excluded: dict[str, int] = {}
    for reason in PIN_EXCLUSION_REASONS:
        pins_with_reason = set()
        for r in all_rows:
            pin_number = r.get("pin_number", "")
            if not pin_number:
                continue
            reasons = [x for x in (r.get("exclusion_reason") or "").split(";") if x]
            if reason in reasons:
                pins_with_reason.add(pin_number)
        excluded[reason] = len(pins_with_reason)

    in_window = [r for r in all_rows if start_date.isoformat() <= (r.get("date") or "") <= end_date.isoformat()]

    payload = _base_payload("pins", "pins.daily_metrics", params)
    payload["generated_at"] = fetched_at
    payload["warnings"] = [] if all_rows else [
        "data/pin-daily-metrics.tsv was not found or is empty; run "
        "site/scripts/fetch-pin-daily-metrics.py first"
    ]
    payload["coverage"]["reason"] = (
        "counts are read directly from data/pin-daily-metrics.tsv (fetch-pin-daily-metrics.py's "
        "own output); this operation performs no external API call and does not recompute them"
    )
    payload["coverage"]["state"] = "as_of_last_fetch"
    payload["coverage"]["total_pins"] = total_pins
    payload["coverage"]["identity_available"] = identity_available_pins
    payload["coverage"]["excluded"] = excluded
    payload["coverage"]["known_undercount"] = (
        "total_pins above is known to be an undercount: GET /v5/pins list pagination misses at "
        "least some pins that individually still exist on Pinterest (confirmed for pin120/128/161, "
        "all HTTP 200); the local image-based actual pin count is 264; see reports/2026-09-12-6.md "
        "and reports/2026-09-12-7.md for details. Root cause and the fetch method are not fixed yet."
    )
    payload["data"]["series"] = []
    payload["data"]["snapshot"] = {}
    payload["data"]["rows"] = in_window
    payload["data"]["columns"] = columns
    return payload


# --- pins.daily_totals（TSVの日別合算・D-0265）------------------------------------


def _int_or_zero(raw) -> int:
    try:
        return int(raw)
    except (TypeError, ValueError):
        return 0


def _neighbor_median(counts: dict, day: dt.date, first: dt.date, last: dt.date):
    """day の前後 PIN_NEIGHBOR_DAYS 日ずつ（TSVの日付範囲内）の行数の中央値。無ければ None。"""
    values = []
    for offset in range(-PIN_NEIGHBOR_DAYS, PIN_NEIGHBOR_DAYS + 1):
        if offset == 0:
            continue
        neighbor = day + dt.timedelta(days=offset)
        if first <= neighbor <= last:
            values.append(counts.get(neighbor.isoformat(), 0))
    return statistics.median(values) if values else None


def run_pins_daily_totals(params: dict) -> dict:
    start_date, end_date = _period_bounds(params)
    params["period"] = {"start_date": start_date.isoformat(), "end_date": end_date.isoformat()}

    all_rows, _columns = _read_pin_daily_metrics_tsv()
    fetched_at = iso_now()

    per_date: dict = {}
    for row in all_rows:
        day = row.get("date") or ""
        if not day:
            continue
        agg = per_date.setdefault(day, {"row_count": 0, "processing_rows": 0,
                                        **{name: 0 for name in PIN_TOTALS_METRICS}})
        # duplicate_detected=true の行は比較の対象外の行（PIN_EXCLUSION_REASONS）。
        # DELETED の行（削除済みピンの未確定の行）も同じ扱い。
        # 欠損日の判定（PROCESSING・行数）と合計の両方から外す。日付の範囲には数える。
        if (row.get("duplicate_detected") or "").lower() == "true":
            continue
        if (row.get("data_status") or "") == PIN_DELETED_STATUS:
            continue
        agg["row_count"] += 1
        if (row.get("data_status") or "") == PIN_PROCESSING_STATUS:
            agg["processing_rows"] += 1
        for name in PIN_TOTALS_METRICS:
            agg[name] += _int_or_zero(row.get(name))

    counts = {day: agg["row_count"] for day, agg in per_date.items()}
    first_day = dt.date.fromisoformat(min(per_date)) if per_date else None
    last_day = dt.date.fromisoformat(max(per_date)) if per_date else None

    series: list[dict] = []
    flagged: list[str] = []
    day = start_date
    while day <= end_date:
        key = day.isoformat()
        agg = per_date.get(key)
        reasons: list[str] = []
        if agg is None:
            agg = {"row_count": 0, "processing_rows": 0, **{name: 0 for name in PIN_TOTALS_METRICS}}
        if first_day is None or day < first_day or day > last_day:
            reasons.append("no rows: the date is outside the range of data/pin-daily-metrics.tsv")
        else:
            if agg["processing_rows"] > 0:
                reasons.append("%d rows have data_status PROCESSING (values are not final)"
                               % agg["processing_rows"])
            median = _neighbor_median(counts, day, first_day, last_day)
            if median is not None and agg["row_count"] < PIN_MISSING_RATIO * median:
                reasons.append(
                    "row_count %d is below %d%% of the median (%s) of the surrounding days"
                    % (agg["row_count"], int(PIN_MISSING_RATIO * 100), median))
        record = {
            "source": PINS_TOTALS_SOURCE,
            "fetched_at": fetched_at,
            "entity_id": PINS_TOTALS_ENTITY_ID,
            "observed_at": key + "T00:00:00+00:00",
            "date": key,
            "row_count": agg["row_count"],
            "processing_rows": agg["processing_rows"],
            "missing_flag": bool(reasons),
            "unknown_reason": "; ".join(reasons) if reasons else None,
        }
        for name in PIN_TOTALS_METRICS:
            record[name] = agg[name]
        if reasons:
            flagged.append(key)
        series.append(record)
        day += dt.timedelta(days=1)

    payload = _base_payload("pins", "pins.daily_totals", params)
    payload["generated_at"] = fetched_at
    warnings: list[str] = []
    if not all_rows:
        warnings.append(
            "data/pin-daily-metrics.tsv was not found or is empty; run "
            "site/scripts/fetch-pin-daily-metrics.py first"
        )
    if flagged:
        warnings.append(
            "%d of %d days are flagged missing_flag (PROCESSING rows, or row_count below %d%% of "
            "the surrounding days' median); their sums are partial: %s"
            % (len(flagged), len(series), int(PIN_MISSING_RATIO * 100), ", ".join(flagged))
        )
    payload["warnings"] = warnings
    payload["coverage"]["reason"] = (
        "daily sums of the pin x day rows in data/pin-daily-metrics.tsv (the Pinterest "
        "daily_metrics API via fetch-pin-daily-metrics.py); no external API call is made here. "
        "missing_flag marks days whose sums are likely incomplete; the file carries no finality "
        "flag of its own beyond data_status"
    )
    payload["data"]["series"] = series
    payload["data"]["snapshot"] = {}
    totals = _series_totals(
        series, PIN_TOTALS_METRICS, bool(flagged),
        "sum over all days in the window, including flagged days",
        "合計は下限値（missing_flag の日は PROCESSING または行の取りこぼしで、その日の値は一部のみ"
        " / the sums are lower bounds: flagged days carry partial values)")
    totals["missing_days"] = len(flagged)
    payload["data"]["totals"] = totals
    compare_weeks = params.get("compare_weeks")
    if compare_weeks:
        daily = {rec["date"]: {name: rec[name] for name in PIN_TOTALS_METRICS} for rec in series}
        payload["data"]["comparison"] = _build_comparison(
            daily, set(flagged), PIN_TOTALS_METRICS, end_date, compare_weeks)
    return payload


# --- 操作テーブル ---------------------------------------------------------

ALLOWED_OPERATIONS = {
    "ga4.daily_traffic": {
        "service": "ga4",
        "description": "GA4 daily sessions / activeUsers / screenPageViews over a trailing window",
        "accepts": frozenset(["lookback_days", "limit", "since_until", "compare_weeks"]),
        "handler": run_ga4_daily_traffic,
    },
    "gsc.search_analytics": {
        "service": "gsc",
        "description": "GSC daily clicks / impressions / ctr / position over a trailing window",
        "accepts": frozenset(["lookback_days", "limit", "since_until", "compare_weeks", "data_state"]),
        "handler": run_gsc_search_analytics,
    },
    "ga4.page_traffic": {
        "service": "ga4",
        "description": (
            "GA4 screenPageViews / sessions / activeUsers by pagePath over a trailing window, "
            "top-N by screenPageViews"
        ),
        "accepts": frozenset(["lookback_days", "limit", "since_until"]),
        "handler": run_ga4_page_traffic,
    },
    "ga4.source_medium": {
        "service": "ga4",
        "description": (
            "GA4 screenPageViews / sessions / activeUsers by sessionSourceMedium over the "
            "period (not daily), top-N by screenPageViews"
        ),
        "accepts": frozenset(["lookback_days", "limit", "since_until"]),
        "handler": run_ga4_source_medium,
    },
    "ga4.source_landing": {
        "service": "ga4",
        "description": (
            "GA4 screenPageViews / sessions / activeUsers by sessionSourceMedium x landingPage "
            "over the period (not daily), top-N by screenPageViews"
        ),
        "accepts": frozenset(["lookback_days", "limit", "since_until", "start_row"]),
        "handler": run_ga4_source_landing,
    },
    "gsc.search_analytics_by_query": {
        "service": "gsc",
        "description": (
            "GSC clicks / impressions / ctr / position by query over a trailing window (period "
            "total, not daily), top-N by impressions"
        ),
        "accepts": frozenset(["lookback_days", "limit", "since_until", "start_row"]),
        "handler": run_gsc_search_analytics_by_query,
    },
    "gsc.search_analytics_by_page": {
        "service": "gsc",
        "description": (
            "GSC clicks / impressions / ctr / position by page over a trailing window (period "
            "total, not daily), top-N by impressions"
        ),
        "accepts": frozenset(["lookback_days", "limit", "since_until", "start_row", "fold_fragments", "all_rows"]),
        "handler": run_gsc_search_analytics_by_page,
    },
    "gsc.search_analytics_by_query_page": {
        "service": "gsc",
        "description": (
            "GSC clicks / impressions / ctr / position by (query, page) pair over a trailing "
            "window (period total, not daily), top-N by impressions"
        ),
        "accepts": frozenset(["lookback_days", "limit", "since_until", "start_row", "fold_fragments"]),
        "handler": run_gsc_search_analytics_by_query_page,
    },
    "buffer.account": {
        "service": "buffer",
        "description": "Buffer account id and organizations via one read-only GraphQL call",
        "accepts": frozenset(),
        "handler": run_buffer_account,
    },
    "buffer.sent_posts": {
        "service": "buffer",
        "description": (
            "Sent Threads/X posts over a trailing window (text, sentAt, channel service, "
            "per-post metrics); Instagram excluded (D-0240). --limit controls the page size "
            "per Buffer API call, not the total row count"
        ),
        "accepts": frozenset(["lookback_days", "limit", "since_until"]),
        "handler": run_buffer_sent_posts,
    },
    "buffer.aggregated_metrics": {
        "service": "buffer",
        "description": (
            "Aggregated post metrics per Threads/X channel over a trailing window "
            "(channel ids from data/buffer-channels.tsv; Instagram excluded, D-0240)"
        ),
        "accepts": frozenset(["lookback_days", "since_until"]),
        "handler": run_buffer_aggregated_metrics,
    },
    "pins.daily_metrics": {
        "service": "pins",
        "description": (
            "Pin x day rows read verbatim from data/pin-daily-metrics.tsv "
            "(D-0217/D-0218; no external API call)"
        ),
        "accepts": frozenset(["lookback_days"]),
        "handler": run_pins_daily_metrics,
    },
    "pins.daily_totals": {
        "service": "pins",
        "description": (
            "Per-day sums (impressions / saves / outbound_clicks / pin_clicks), row counts, "
            "PROCESSING row counts and a missing_flag, aggregated from "
            "data/pin-daily-metrics.tsv (D-0265; no external API call)"
        ),
        "accepts": frozenset(["lookback_days", "since_until", "compare_weeks"]),
        "handler": run_pins_daily_totals,
    },
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Read-only broker for Growth Agent external metrics (GA4 / GSC / Buffer)."
    )
    parser.add_argument("service", help="ga4, gsc, buffer or pins")
    parser.add_argument("--operation", required=True, help="one of ALLOWED_OPERATIONS")
    parser.add_argument("--lookback-days", type=str, default=None, help="integer 1..90")
    parser.add_argument("--limit", type=str, default=None, help="integer 1..100")
    parser.add_argument("--since", type=str, default=None,
                        help="period start, YYYY-MM-DD (JST date); requires --until, excludes --lookback-days")
    parser.add_argument("--until", type=str, default=None,
                        help="period end, YYYY-MM-DD (JST date); requires --since")
    parser.add_argument("--compare-weeks", type=str, default=None,
                        help="integer 1..11; adds data.comparison to daily series operations")
    parser.add_argument("--start-row", type=str, default=None,
                        help="integer 0..100000; skip this many ranked rows (paging past --limit)")
    parser.add_argument("--data-state", type=str, default=None, choices=["all", "final"],
                        help="gsc.search_analytics only; final = finalized days only (default all)")
    parser.add_argument("--fold-fragments", action="store_true",
                        help="gsc by_page / by_query_page only; fold '#' URL rows into the page row before ranking")
    parser.add_argument("--all-rows", action="store_true",
                        help="gsc by_page only; return every fetched row (ignores --limit / --start-row)")
    return parser


def _parse_iso_date(label: str, value: str) -> dt.date:
    try:
        return dt.date.fromisoformat(value)
    except (TypeError, ValueError):
        raise BrokerError("param_out_of_range", "%s must be a date in YYYY-MM-DD form (got %s)" % (label, value))


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    args = build_parser().parse_args()
    service = args.service
    operation = args.operation

    try:
        if service not in ("ga4", "gsc", "buffer", "pins"):
            raise BrokerError("unknown_service", "service must be 'ga4', 'gsc', 'buffer' or 'pins'")

        spec = ALLOWED_OPERATIONS.get(operation)
        if spec is None:
            raise BrokerError(
                "operation_not_allowed",
                "operation '%s' is not in ALLOWED_OPERATIONS (%s)"
                % (operation, ", ".join(sorted(ALLOWED_OPERATIONS))),
            )
        if spec["service"] != service:
            raise BrokerError(
                "operation_service_mismatch",
                "operation '%s' belongs to service '%s', not '%s'"
                % (operation, spec["service"], service),
            )

        accepts = spec["accepts"]
        params: dict = {}
        warnings: list[str] = []

        if args.since is not None or args.until is not None:
            if args.since is None or args.until is None:
                raise BrokerError("param_out_of_range", "--since and --until must be given together")
            if args.lookback_days is not None:
                raise BrokerError(
                    "param_conflict", "--lookback-days cannot be combined with --since/--until")
            since = _parse_iso_date("--since", args.since)
            until = _parse_iso_date("--until", args.until)
            if since > until:
                raise BrokerError("param_out_of_range", "--since must not be after --until")
            if until > dt.date.today():
                raise BrokerError("param_out_of_range", "--until must not be in the future")
            span = _int_in_range("--since/--until span (days)", (until - since).days + 1,
                                 LOOKBACK_MIN, LOOKBACK_MAX)
            if "since_until" in accepts:
                params["since"] = since.isoformat()
                params["until"] = until.isoformat()
                params["lookback_days"] = span
            else:
                warnings.append("--since/--until are ignored by operation '%s'" % operation)

        if args.compare_weeks is not None:
            weeks_value = _int_in_range("--compare-weeks", args.compare_weeks,
                                        COMPARE_WEEKS_MIN, COMPARE_WEEKS_MAX)
            if "compare_weeks" in accepts:
                params["compare_weeks"] = weeks_value
            else:
                warnings.append("--compare-weeks is ignored by operation '%s'" % operation)

        if args.lookback_days is not None:
            value = _int_in_range("--lookback-days", args.lookback_days, LOOKBACK_MIN, LOOKBACK_MAX)
            if "lookback_days" in accepts:
                params["lookback_days"] = value
            else:
                warnings.append("--lookback-days is ignored by operation '%s'" % operation)
        if args.limit is not None:
            value = _int_in_range("--limit", args.limit, LIMIT_MIN, LIMIT_MAX)
            if "limit" in accepts:
                params["limit"] = value
            else:
                warnings.append("--limit is ignored by operation '%s'" % operation)

        if args.start_row is not None:
            value = _int_in_range("--start-row", args.start_row, 0, START_ROW_MAX)
            if "start_row" in accepts:
                params["start_row"] = value
            else:
                warnings.append("--start-row is ignored by operation '%s'" % operation)
        if args.data_state is not None:
            if "data_state" in accepts:
                params["data_state"] = args.data_state
            else:
                warnings.append("--data-state is ignored by operation '%s'" % operation)
        if args.fold_fragments:
            if "fold_fragments" in accepts:
                params["fold_fragments"] = True
            else:
                warnings.append("--fold-fragments is ignored by operation '%s'" % operation)
        if args.all_rows:
            if "all_rows" in accepts:
                params["all_rows"] = True
            else:
                warnings.append("--all-rows is ignored by operation '%s'" % operation)

        if "lookback_days" in accepts and "lookback_days" not in params:
            params["lookback_days"] = DEFAULT_LOOKBACK_DAYS
        if "limit" in accepts and "limit" not in params:
            params["limit"] = min(params.get("lookback_days", DEFAULT_LOOKBACK_DAYS), LIMIT_MAX)

        if params.get("compare_weeks") and params["lookback_days"] < 7 * (params["compare_weeks"] + 1):
            raise BrokerError(
                "param_out_of_range",
                "--compare-weeks %d needs a window of at least %d days (got %d)"
                % (params["compare_weeks"], 7 * (params["compare_weeks"] + 1), params["lookback_days"]),
            )

        payload = spec["handler"](params)
        payload["params"] = params
        payload["warnings"] = list(payload.get("warnings") or []) + warnings
        payload["status"] = "ok"
        emit(payload, 0)

    except BrokerError as exc:
        emit_error(service, operation, {}, exc.code, exc.message)
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001 - すべての例外を契約JSONに変換する
        emit_error(service, operation, {}, "unexpected_error", "%s: %s" % (type(exc).__name__, exc))


if __name__ == "__main__":
    main()
