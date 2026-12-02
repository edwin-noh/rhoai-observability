#!/usr/bin/env python3
"""KBL LLM 서비스 현황 Perses 대시보드(PersesDashboard CR)를 만든다.

데이터: RHOAI 관측성 스택 Prometheus (redhat-ods-monitoring, 보존 90d).
  OTel collector 가 다시 내보내는 메트릭이라 원래 라벨에 exported_ 가 붙는다
  (exported_namespace = 모델 네임스페이스, namespace 는 redhat-ods-monitoring 으로 덮어써짐).

사용:  python3 scripts/gen_llm_service_dashboard.py > manifests/perses/kbl-llm-service-dashboard.yaml
의존성 없음 (표준 라이브러리만).
"""
import json

DS = {"kind": "PrometheusDatasource", "name": "rhoai-data-science-prometheus"}

# 공통 필터. exported_job 제외는 안전장치: kbl-maas 의 PodMonitor 두 개(kserve-llm-isvc-vllm-engine,
# ...-default)가 같은 vLLM 을 긁는다. 앞의 것은 kserve_ 접두사로 바꿔 저장되므로 지금은 vllm:* 중복이 없다
F = ('exported_namespace=~"$namespace",model_name=~"$model",'
     'exported_job!="kbl-maas/kserve-llm-isvc-vllm-engine"')

# 첫 토큰 응답시간(TTFT) SLO. vLLM TTFT 버킷 경계(…1.0, 2.5…)에 맞춰 2.5s 로 둔다.
# 알림(PrometheusRule kbl-llm-serving-alerts)은 P90 2s 이다 (분위수는 버킷 사이를 보간)
TTFT_SLO_LE = "2.5"
TTFT_ALERT = 2


def q(expr, legend=None):
    spec = {"datasource": DS, "query": expr}
    if legend:
        spec["seriesNameFormat"] = legend
    return {"kind": "TimeSeriesQuery",
            "spec": {"plugin": {"kind": "PrometheusTimeSeriesQuery", "spec": spec}}}


def stat(name, desc, expr, unit, decimals=None, thresholds=None):
    fmt = {"unit": unit}
    if decimals is not None:
        fmt["decimalPlaces"] = decimals
    spec = {"calculation": "last-number", "format": fmt}
    if thresholds:
        spec["thresholds"] = thresholds
    return {"kind": "Panel",
            "spec": {"display": {"name": name, "description": desc},
                     "plugin": {"kind": "StatChart", "spec": spec},
                     "queries": [q(expr)]}}


def ts(name, desc, queries, unit, stacked=False, ymax=None, threshold=None):
    y = {"format": {"unit": unit}, "min": 0}
    if ymax is not None:
        y["max"] = ymax
    spec = {"legend": {"mode": "list", "position": "bottom", "values": []},
            "visual": {"areaOpacity": 0.3 if stacked else 0, "connectNulls": False,
                       "display": "line", "lineWidth": 1.5,
                       **({"stack": "all"} if stacked else {})},
            "yAxis": y}
    if threshold is not None:
        spec["thresholds"] = {"steps": [{"value": threshold, "color": "#e5484d", "name": "기준"}]}
    return {"kind": "Panel",
            "spec": {"display": {"name": name, "description": desc},
                     "plugin": {"kind": "TimeSeriesChart", "spec": spec},
                     "queries": queries}}


def hq(p, metric, by="model_name, exported_namespace"):
    return (f"histogram_quantile({p}, sum by (le, {by}) "
            f"(rate({metric}_bucket{{{F}}}[$__rate_interval])))")


LEG = "{{model_name}} ({{exported_namespace}})"
RED_AT = lambda v: {"steps": [{"value": v, "color": "#e5484d"}]}

panels = {
    # ── 요약 (선택한 기간 전체) ──
    "sumRequests": stat(
        "요청 수", "선택한 기간에 끝난 요청 수 (vLLM request_success_total, 모든 종료 사유)",
        f"sum(increase(vllm:request_success_total{{{F}}}[$__range]))", "decimal", 0),
    "sumErrorRate": stat(
        "오류율", "finished_reason=error 비율. abort(클라이언트 취소)는 제외",
        f'sum(increase(vllm:request_success_total{{{F},finished_reason="error"}}[$__range])) '
        f"/ sum(increase(vllm:request_success_total{{{F}}}[$__range]))",
        "percent-decimal", 2, RED_AT(0.05)),
    "sumTtftP90": stat(
        "TTFT P90", f"첫 토큰까지 걸린 시간의 90번째 백분위 (알림 기준 {TTFT_ALERT}s)",
        f"histogram_quantile(0.90, sum by (le) "
        f"(increase(vllm:time_to_first_token_seconds_bucket{{{F}}}[$__range])))",
        "seconds", 2, RED_AT(TTFT_ALERT)),
    "sumTtftSlo": stat(
        f"TTFT ≤ {TTFT_SLO_LE}s 비율", f"첫 토큰을 {TTFT_SLO_LE}초 안에 받은 요청 비율 (SLO 달성률)",
        f'sum(increase(vllm:time_to_first_token_seconds_bucket{{{F},le="{TTFT_SLO_LE}"}}[$__range])) '
        f"/ sum(increase(vllm:time_to_first_token_seconds_count{{{F}}}[$__range]))",
        "percent-decimal", 1),
    "sumPromptTokens": stat(
        "입력 토큰", "선택한 기간의 입력(prompt) 토큰 합계",
        f"sum(increase(vllm:prompt_tokens_total{{{F}}}[$__range]))", "decimal", 0),
    "sumGenTokens": stat(
        "출력 토큰", "선택한 기간의 출력(generation) 토큰 합계",
        f"sum(increase(vllm:generation_tokens_total{{{F}}}[$__range]))", "decimal", 0),

    # ── 사용량 ──
    "tokenThroughput": ts(
        "토큰 처리량 (tokens/s)", "모델별 입력·출력 토큰 처리 속도",
        [q(f"sum by (model_name, exported_namespace) (rate(vllm:prompt_tokens_total{{{F}}}[$__rate_interval]))",
           "입력 " + LEG),
         q(f"sum by (model_name, exported_namespace) (rate(vllm:generation_tokens_total{{{F}}}[$__rate_interval]))",
           "출력 " + LEG)],
        "decimal"),
    "requestRate": ts(
        "요청률 (req/s)", "모델별 끝난 요청 수/초",
        [q(f"sum by (model_name, exported_namespace) (rate(vllm:request_success_total{{{F}}}[$__rate_interval]))", LEG)],
        "decimal"),
    "tokensPerHour": ts(
        "시간당 토큰 사용량", "모델별 1시간 동안 쓴 토큰 (입력+출력)",
        [q(f"sum by (model_name, exported_namespace) (increase(vllm:prompt_tokens_total{{{F}}}[1h]) "
           f"+ increase(vllm:generation_tokens_total{{{F}}}[1h]))", LEG)],
        "decimal", stacked=True),

    # ── 응답 품질 ──
    "ttftP90": ts(
        "TTFT P90", f"첫 토큰 응답시간 90번째 백분위. 빨간 선 = 알림 기준 {TTFT_ALERT}s",
        [q(hq(0.90, "vllm:time_to_first_token_seconds"), LEG)], "seconds", threshold=TTFT_ALERT),
    "e2eP90": ts(
        "E2E 응답시간 P90", "요청 접수부터 마지막 토큰까지",
        [q(hq(0.90, "vllm:e2e_request_latency_seconds"), LEG)], "seconds"),
    "itlP90": ts(
        "토큰 간 지연 P90 (ITL)", "출력 토큰 사이 간격. 체감 생성 속도",
        [q(hq(0.90, "vllm:inter_token_latency_seconds"), LEG)], "seconds"),

    # ── 오류·포화 ──
    "finishReason": ts(
        "종료 사유별 요청 (req/s)", "stop/length=정상, abort=클라이언트 취소, error=오류",
        [q(f"sum by (finished_reason) (rate(vllm:request_success_total{{{F}}}[$__rate_interval]))",
           "{{finished_reason}}")],
        "decimal", stacked=True),
    "queue": ts(
        "실행·대기 요청", "대기(waiting)가 계속 쌓이면 동시 처리 한도나 replica 가 부족하다",
        [q(f"sum by (model_name, exported_namespace) (vllm:num_requests_running{{{F}}})", "실행 " + LEG),
         q(f"sum by (model_name, exported_namespace) (vllm:num_requests_waiting{{{F}}})", "대기 " + LEG)],
        "decimal"),
    "kvCache": ts(
        "KV cache 사용률", "90% 이상이 지속되면 선점과 지연이 늘어난다",
        [q(f"max by (model_name, exported_namespace) (vllm:kv_cache_usage_perc{{{F}}})", LEG)],
        "percent-decimal", ymax=1, threshold=0.9),
    "gpuUtil": ts(
        "GPU 사용률", "DCGM exporter (물리 GPU 단위. time-slicing 이면 여러 모델이 같은 GPU 를 쓴다)",
        [q("max by (hostname, gpu, modelName) (accelerator_gpu_utilization)", "{{hostname}} GPU{{gpu}} {{modelName}}")],
        "percent"),

    # ── MaaS (Limitador) ──
    "maasTokensBySub": ts(
        "MaaS 구독별 토큰 (1시간)", "Limitador authorized_hits_total. MaaS gateway 로 호출한 llm-d 모델만 집계된다 (showback 용)",
        [q('sum by (subscription, model) (increase(authorized_hits_total{user!=""}[1h]))', "{{subscription}} / {{model}}")],
        "decimal", stacked=True),
    "maasLimited": ts(
        "MaaS 한도 초과 거절 (1시간)", "Limitador limited_calls_total (HTTP 429)",
        [q('sum by (subscription) (increase(limited_calls_total{user!=""}[1h]))', "{{subscription}}")],
        "decimal"),
}


def grid(title, rows):
    """rows: [[(panel, width), ...], ...] (한 줄 높이: 요약 4, 차트 8)"""
    items, y = [], 0
    for row in rows:
        x, h = 0, 4 if row[0][0].startswith("sum") else 8
        for name, w in row:
            items.append({"x": x, "y": y, "width": w, "height": h,
                          "content": {"$ref": f"#/spec/panels/{name}"}})
            x += w
        y += h
    return {"kind": "Grid", "spec": {"display": {"title": title, "collapse": {"open": True}}, "items": items}}


layouts = [
    grid("요약 (선택한 기간)", [[("sumRequests", 4), ("sumErrorRate", 4), ("sumTtftP90", 4),
                               ("sumTtftSlo", 4), ("sumPromptTokens", 4), ("sumGenTokens", 4)]]),
    grid("사용량", [[("tokenThroughput", 8), ("requestRate", 8), ("tokensPerHour", 8)]]),
    grid("응답 품질", [[("ttftP90", 8), ("e2eP90", 8), ("itlP90", 8)]]),
    grid("오류·포화", [[("finishReason", 6), ("queue", 6), ("kvCache", 6), ("gpuUtil", 6)]]),
    grid("MaaS (구독별)", [[("maasTokensBySub", 12), ("maasLimited", 12)]]),
]


def label_var(name, title, label, matcher):
    return {"kind": "ListVariable",
            "spec": {"name": name, "display": {"name": title},
                     "allowAllValue": True, "allowMultiple": True,
                     "customAllValue": ".*", "defaultValue": "$__all",
                     "plugin": {"kind": "PrometheusLabelValuesVariable",
                                "spec": {"datasource": DS, "labelName": label, "matchers": [matcher]}}}}


variables = [
    label_var("namespace", "프로젝트", "exported_namespace", "vllm:num_requests_running"),
    label_var("model", "모델", "model_name", 'vllm:num_requests_running{exported_namespace=~"$namespace"}'),
]

cr = {
    "apiVersion": "perses.dev/v1alpha2",
    "kind": "PersesDashboard",
    "metadata": {"name": "kbl-llm-service", "namespace": "kbl-observability"},
    "spec": {"config": {
        "display": {"name": "KBL LLM 서비스 현황",
                    "description": "모델 서빙(raw + llm-d) 토큰 사용량, TTFT SLO, 오류율. 데이터: RHOAI 관측성 스택 Prometheus"},
        "duration": "6h",
        "refreshInterval": "1m",
        "variables": variables,
        "panels": panels,
        "layouts": layouts,
    }},
}


# ── 최소 YAML 출력기 (PyYAML 없이). 문자열은 JSON 따옴표로 써서 PromQL 의 {}·"·$ 를 안전하게 둔다 ──
def dump(o, ind=0):
    pad = "  " * ind
    out = []
    if isinstance(o, dict):
        for k, v in o.items():
            key = json.dumps(k) if not k.replace("_", "").isalnum() else k
            if isinstance(v, (dict, list)) and v:
                out.append(f"{pad}{key}:")
                out.extend(dump(v, ind + 1))
            else:
                out.append(f"{pad}{key}: {scalar(v)}")
    else:
        for v in o:
            if isinstance(v, (dict, list)) and v:
                sub = dump(v, ind + 1)
                out.append(f"{pad}- {sub[0].lstrip()}")
                out.extend(sub[1:])
            else:
                out.append(f"{pad}- {scalar(v)}")
    return out


def scalar(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return json.dumps(v)
    if isinstance(v, (dict, list)):
        return "{}" if isinstance(v, dict) else "[]"
    return json.dumps(v, ensure_ascii=False)


if __name__ == "__main__":
    print("# 생성 파일: scripts/gen_llm_service_dashboard.py 로 다시 만든다 (직접 고치지 않는다)")
    print("\n".join(dump(cr)))
