#!/usr/bin/env python3
"""요구사항 2: MaaS 모델의 사용자별·그룹별·구독별 사용량과 모델 단위 성능.

데이터 소스: RHOAI 관측성 스택 Prometheus (redhat-ods-monitoring, 보존 90d)
  - Limitador 사용량 메트릭(authorized_hits_total 등)은 이 Prometheus 에만 있다 (UWM 에는 limitador_up 뿐)
  - OTel collector 를 거친 메트릭이라 원래 namespace 는 exported_namespace 다
사용:  python3 scripts/dash_maas_usage.py   (02-maas-usage-monitoring/ 아래 파일과 README PromQL 갱신)
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dashgen import Dashboard, Row, Panel, Q, Var, write_all

# Limitador 라벨: user(captureUser), group(captureGroup), subscription(항상), model(authorized_hits_total 에만)
U = 'user!="",user=~"$user",subscription=~"$subscription"'
UM = U + ',model=~"$model"'


def total(metric, sel, window="$__range"):
    """기간 사용량. increase() 는 기간 안에서 새로 생긴 카운터의 첫 값을 빼먹으므로
    (Limitador 카운터는 첫 요청 때 생성) 기간 시작에 없던 시계열은 현재 값을 그대로 더한다.
    기간 시작에 있던 시계열은 increase() 로 계산해 Limitador 재시작(카운터 리셋)도 처리한다."""
    return f"((increase({metric}{{{sel}}}[{window}]) and {metric}{{{sel}}} offset {window}) or {metric}{{{sel}}})"


# MaaS 로 노출된 llm-d vLLM (llm_isvc_name 라벨이 있는 것)
V = 'llm_isvc_name!="",model_name=~"$model"'
# MaaS gateway → 모델(InferencePool) 요청. 서비스 이름 <모델>-inference-pool-... 에서 모델 이름을 뽑는다
GW = 'source_workload=~"maas-default-gateway.*",destination_service_name=~".+-inference-pool.*"'
def gw_model(expr):
    return f'label_replace({expr}, "model", "$1", "destination_service_name", "(.+)-inference-pool.*")'

d = Dashboard(
    name="kbl-maas-usage",
    title="KBL MaaS 사용량 (사용자·그룹·구독)",
    desc="MaaS 사용자별·그룹별·구독별 토큰/요청/한도 초과와 모델 단위 성능. 데이터: RHOAI 관측성 스택 Prometheus (Limitador, vLLM, MaaS gateway)",
    perses_ds="rhoai-data-science-prometheus",
    grafana_ds="rhoai-prometheus",
    duration="24h",
    variables=[
        Var("subscription", "구독", "subscription", 'authorized_hits_total{user!=""}'),
        Var("user", "사용자", "user", 'authorized_hits_total{subscription=~"$subscription"}'),
        Var("model", "모델", "model", 'authorized_hits_total{subscription=~"$subscription"}'),
    ],
    rows=[
        Row("요약 (선택 기간)", [
            Panel("sumTokens", "사용 토큰", "승인된 요청이 쓴 토큰(입력+출력) 합계. Limitador authorized_hits_total", "stat",
                  [Q(f"sum({total('authorized_hits_total', UM)}) or vector(0)")], "decimal", 4, 0),
            Panel("sumCalls", "승인된 요청", "authorized_calls_total", "stat",
                  [Q(f"sum({total('authorized_calls_total', U)}) or vector(0)")], "decimal", 4, 0),
            Panel("sumLimited", "한도 초과 거절 (429)", "limited_calls_total", "stat",
                  [Q(f"sum({total('limited_calls_total', U)}) or vector(0)")], "decimal", 4, 0, threshold=1),
            Panel("sumLimitedRatio", "거절률", "429 / (승인 + 429)", "stat",
                  [Q(f"sum({total('limited_calls_total', U)}) / (sum({total('authorized_calls_total', U)}) + sum({total('limited_calls_total', U)}))")],
                  "percent-decimal", 4, 1, threshold=0.05),
            Panel("sumUsers", "활성 사용자", "기간 중 토큰을 쓴 사용자 수", "stat",
                  [Q(f"count(sum by (user) ({total('authorized_hits_total', UM)}) > 0) or vector(0)")], "decimal", 4, 0),
            Panel("sumSubs", "활성 구독", "기간 중 토큰을 쓴 구독 수", "stat",
                  [Q(f"count(sum by (subscription) ({total('authorized_hits_total', UM)}) > 0) or vector(0)")], "decimal", 4, 0),
        ]),
        Row("사용자별", [
            Panel("userTable", "사용자별 사용량 (선택 기간)", "사용자 × 구독. 요청당 토큰 = 토큰 / 승인된 요청", "table",
                  [Q(f"sum by (user, subscription) ({total('authorized_hits_total', UM)})", "decimal", "토큰"),
                   Q(f"sum by (user, subscription) ({total('authorized_calls_total', U)})", "decimal", "승인 요청"),
                   Q(f"sum by (user, subscription) ({total('limited_calls_total', U)})", "decimal", "429 거절"),
                   Q(f"sum by (user, subscription) ({total('authorized_hits_total', UM)}) / sum by (user, subscription) ({total('authorized_calls_total', U)})",
                     "decimal", "요청당 토큰")],
                  width=24, group_by=["user", "subscription"]),
            Panel("userTokens", "사용자별 토큰 (1시간 단위)", "각 시점의 직전 1시간 사용량", "ts",
                  [Q(f"sum by (user) ({total('authorized_hits_total', UM, '1h')})", "{{user}}")], "decimal", 12, stacked=True),
            Panel("userLimited", "사용자별 429 거절 (1시간 단위)", "한도에 걸린 사용자", "ts",
                  [Q(f"sum by (user) ({total('limited_calls_total', U, '1h')})", "{{user}}")], "decimal", 12, stacked=True),
        ]),
        Row("그룹별 (Tenant captureGroup: true 필요)", [
            Panel("groupTable", "그룹별 사용량 (선택 기간)", "group 라벨은 MaaS Tenant spec.telemetry.metrics.captureGroup: true 일 때만 붙는다", "table",
                  [Q(f"sum by (group, subscription) ({total('authorized_hits_total', UM + ',group!=""')})", "decimal", "토큰"),
                   Q(f"sum by (group, subscription) ({total('authorized_calls_total', U + ',group!=""')})", "decimal", "승인 요청"),
                   Q(f"sum by (group, subscription) ({total('limited_calls_total', U + ',group!=""')})", "decimal", "429 거절")],
                  width=12, group_by=["group", "subscription"]),
            Panel("groupTokens", "그룹별 토큰 (1시간 단위)", "captureGroup 이 꺼져 있으면 비어 있다", "ts",
                  [Q(f'sum by (group) ({total("authorized_hits_total", UM + ",group!=\"\"", "1h")})', "{{group}}")],
                  "decimal", 12, stacked=True),
        ]),
        Row("구독·모델별", [
            Panel("subTokens", "구독별 토큰 (1시간 단위)", "MaaSSubscription 단위 showback", "ts",
                  [Q(f"sum by (subscription) ({total('authorized_hits_total', UM, '1h')})", "{{subscription}}")], "decimal", 12, stacked=True),
            Panel("modelTokens", "모델별 토큰 (1시간 단위)", "authorized_hits_total 의 model 라벨", "ts",
                  [Q(f"sum by (model) ({total('authorized_hits_total', UM, '1h')})", "{{model}}")], "decimal", 12, stacked=True),
        ]),
        Row("성능 (모델 단위 — 사용자별 지연은 제공되지 않음)", [
            Panel("gwCodes", "게이트웨이 응답 코드 (req/s)", "MaaS gateway → 모델. 401 인증 실패, 403 권한 없음, 429 한도 초과", "ts",
                  [Q(f"sum by (model, response_code) ({gw_model(f'rate(istio_requests_total{{{GW}}}[$__rate_interval])')})",
                     "{{model}} {{response_code}}")], "decimal", 8, stacked=True),
            Panel("gwLatency", "게이트웨이 지연 P90", "gateway 가 본 요청 전체 시간 (인증·한도 검사 + 모델 응답)", "ts",
                  [Q(f"histogram_quantile(0.90, sum by (le, model) ({gw_model(f'rate(istio_request_duration_milliseconds_bucket{{{GW}}}[$__rate_interval])')}))",
                     "{{model}}")], "milliseconds", 8),
            Panel("ttft", "모델 TTFT P90", "vLLM 첫 토큰 응답시간 (MaaS 로 노출된 llm-d 모델)", "ts",
                  [Q(f"histogram_quantile(0.90, sum by (le, model_name) (rate(vllm:time_to_first_token_seconds_bucket{{{V}}}[$__rate_interval])))",
                     "{{model_name}}")], "seconds", 8, threshold=2),
            Panel("e2e", "모델 E2E 응답시간 P90", "vLLM 요청 접수 ~ 마지막 토큰", "ts",
                  [Q(f"histogram_quantile(0.90, sum by (le, model_name) (rate(vllm:e2e_request_latency_seconds_bucket{{{V}}}[$__rate_interval])))",
                     "{{model_name}}")], "seconds", 8),
            Panel("itl", "모델 토큰 간 지연 P90", "vLLM inter-token latency", "ts",
                  [Q(f"histogram_quantile(0.90, sum by (le, model_name) (rate(vllm:inter_token_latency_seconds_bucket{{{V}}}[$__rate_interval])))",
                     "{{model_name}}")], "seconds", 8),
            Panel("tokPerReq", "사용자별 요청당 토큰 (선택 기간)", "사용자별 성능 대신 쓸 수 있는 부하 지표: 요청이 클수록 지연이 길다", "ts",
                  [Q(f"sum by (user) ({total('authorized_hits_total', UM, '1h')}) / sum by (user) ({total('authorized_calls_total', U, '1h')})",
                     "{{user}}")], "decimal", 8),
        ]),
    ],
)

if __name__ == "__main__":
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    write_all(d, os.path.join(base, "02-maas-usage-monitoring"), os.path.join(base, "docs", "03-kbl-dashboards", "promql-maas-usage.md"), "KBL MaaS 사용량")
    print("ok:", os.path.normpath(os.path.join(base, "02-maas-usage-monitoring")))
