#!/usr/bin/env python3
"""요구사항 1: 모델별 GPU·KV cache·CPU·메모리 사용량, 토큰 사용량, 성능 (raw + llm-d/MaaS 공통).

데이터 소스: OpenShift Thanos Querier (플랫폼 Prometheus + User Workload Monitoring)
  - vLLM(UWM), DCGM(플랫폼), cAdvisor·kube-state-metrics(플랫폼)가 원래 라벨(namespace, pod)로 한 곳에 있다
다중 GPU 운영 환경(DGX B300 등) 기준:
  - dcgm-exporter 4.8.x 와 4.9.x(메트릭 이름·단위 변경) 모두에서 동작하도록 이름을 `or` 로 묶는다 (dg())
  - 모델 ↔ 파드 매핑은 kube_pod_labels(ISVC / LLMInferenceService 라벨)로 해서 vLLM 메트릭이 없는 워커 파드(LWS)도 포함한다
사용:  python3 scripts/dash_model_serving.py   (01-model-serving-monitoring/ 아래 파일과 README PromQL 갱신)
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dashgen import Dashboard, Row, Panel, Q, Var, write_all

NS = 'namespace=~"$namespace"'
SEL = f'{NS},model_name=~"$model"'

# ── dcgm-exporter 버전 호환 (4.9.0 이 기본 필드 이름·단위를 바꿈. 앞이 4.9 이름, 뒤가 4.8 이름) ──
# 모두 같은 단위로 맞춘다: 사용률 0~1, 메모리 bytes, 전력 W, NVLink bytes/s
DG = {
    "util":   "(DCGM_FI_DEV_GPU_UTIL_RATIO or DCGM_FI_DEV_GPU_UTIL / 100)",
    "fbused": "(DCGM_FI_DEV_FB_USED_BYTES or DCGM_FI_DEV_FB_USED * 1048576)",
    "fbfree": "(DCGM_FI_DEV_FB_FREE_BYTES or DCGM_FI_DEV_FB_FREE * 1048576)",
    "power":  "(DCGM_FI_DEV_BOARD_POWER_WATTS or DCGM_FI_DEV_POWER_USAGE)",
    "temp":   "(DCGM_FI_DEV_GPU_TEMP_CELSIUS or DCGM_FI_DEV_GPU_TEMP)",
    "engine": "(DCGM_FI_PROF_GR_ENGINE_UTIL_RATIO or DCGM_FI_PROF_GR_ENGINE_ACTIVE)",
    "tensor": "(DCGM_FI_PROF_TENSOR_UTIL_RATIO or DCGM_FI_PROF_PIPE_TENSOR_ACTIVE)",
    "dram":   "(DCGM_FI_PROF_DRAM_UTIL_RATIO or DCGM_FI_PROF_DRAM_ACTIVE)",
    "nvlink": "(DCGM_FI_DEV_NVLINK_THROUGHPUT_BYTES_PER_SECOND or DCGM_FI_DEV_NVLINK_BANDWIDTH_TOTAL * 1000000)",
    "xid":    "(DCGM_FI_DEV_XID_ERROR or DCGM_FI_DEV_XID_ERRORS)",
    "remapfail": "(DCGM_FI_DEV_ROW_REMAP_FAILED or DCGM_FI_DEV_ROW_REMAP_FAILURE)",
}
def dg(kind):
    return DG[kind]

# 장치(물리 GPU / MIG 인스턴스) 라벨. 호스트 라벨은 exporter 버전에 따라 Hostname 또는 hostname
DEV = "Hostname, hostname, gpu, modelName"
DEV_LEG = "{{hostname}}{{Hostname}} GPU{{gpu}}"

# DCGM 은 exporter 파드의 namespace/pod 를 갖고, GPU 를 쓰는 파드는 exported_namespace/exported_pod 로 붙는다
def dcgm(expr):
    return (f'label_replace(label_replace({expr}, "namespace", "$1", "exported_namespace", "(.+)"), '
            f'"pod", "$1", "exported_pod", "(.+)")')

# 실행 중(Pending/Running) 파드만
LIVE = '(max by (namespace, pod) (kube_pod_status_phase{phase=~"Pending|Running"}) == 1)'
# 모델 ↔ 파드 매핑 (워크로드 기준): raw = ISVC 라벨, llm-d = LLMInferenceService 라벨 (scheduler 제외, LWS 워커 포함)
# 모델 이름은 ISVC / LLMInferenceService 이름이다. vLLM 의 model_name(서빙 이름)과 같다는 KB Life 규칙을 전제로 같은 $model 변수를 쓴다
W = ("group by (namespace, pod, model_name) (("
     f'label_replace(kube_pod_labels{{{NS},label_serving_kserve_io_inferenceservice!="",label_serving_kserve_io_inferenceservice=~"$model"}}, '
     '"model_name", "$1", "label_serving_kserve_io_inferenceservice", "(.+)")'
     " or "
     f'label_replace(kube_pod_labels{{{NS},label_app_kubernetes_io_part_of="llminferenceservice",label_app_kubernetes_io_name=~"$model",'
     'label_app_kubernetes_io_component!~".*router-scheduler"}, '
     '"model_name", "$1", "label_app_kubernetes_io_name", "(.+)")'
     f") * on (namespace, pod) group_left () {LIVE})")

def by_model(expr, agg="sum"):
    return f"{agg} by (namespace, model_name) ({expr} * on (namespace, pod) group_left (model_name) {W})"

GPU_FULL = 'resource="nvidia_com_gpu"'
GPU_MIG = 'resource=~"nvidia_com_mig_.*"'
GPU_ANY = 'resource=~"nvidia_com_gpu|nvidia_com_mig_.*"'
REQ = "kube_pod_container_resource_requests"
CPU = 'rate(container_cpu_usage_seconds_total{container!="",container!="POD"}[$__rate_interval])'
MEM = 'container_memory_working_set_bytes{container!="",container!="POD"}'
def hq(p, metric, by="namespace, model_name"):
    return f"histogram_quantile({p}, sum by (le, {by}) (rate({metric}_bucket{{{SEL}}}[$__rate_interval])))"
LEG = "{{model_name}} ({{namespace}})"
# llm-d EPP(scheduler) 메트릭. UWM 이 수집한다 (RHOAI collector 는 인증 문제로 수집 못 함: docs/05-known-issues.md)
# llm_isvc_name = LLMInferenceService 이름. inference_pool_* 는 같은 값의 예전 접두사라 쓰지 않는다
EPP = 'namespace=~"$namespace",llm_isvc_name=~"$model"'
EPP_LEG = "{{llm_isvc_name}} ({{namespace}})"
TTFT_ALERT = 2

d = Dashboard(
    name="kbl-model-serving",
    title="KBL 모델 서빙 모니터링",
    desc="RHOAI 에 배포된 모델(raw, llm-d/MaaS)별 GPU·KV cache·CPU·메모리, 토큰, 성능. 데이터: OpenShift Thanos Querier. dcgm-exporter 4.8/4.9 호환",
    perses_ds="ocp-thanos-querier",
    grafana_ds="prometheus",
    variables=[
        Var("namespace", "프로젝트", "namespace", "vllm:num_requests_running"),
        Var("model", "모델", "model_name", 'vllm:num_requests_running{namespace=~"$namespace"}'),
    ],
    rows=[
        Row("요약", [
            Panel("sumModels", "서빙 중인 모델", "실행 중 파드가 있는 ISVC / LLMInferenceService 수", "stat",
                  [Q(f"count(count by (namespace, model_name) ({W}))")], "decimal", 3, 0),
            Panel("sumPods", "모델 파드", "모델 워크로드 파드 수 (복제본, P/D, LWS 워커 포함. llm-d scheduler 제외)", "stat",
                  [Q(f"count({W})")], "decimal", 3, 0),
            Panel("sumGpuReq", "할당 GPU (전체 GPU)", "모델 파드가 요청한 nvidia.com/gpu 합", "stat",
                  [Q(f"sum({REQ}{{{GPU_FULL}}} * on (namespace, pod) group_left () {W}) or vector(0)")], "decimal", 3, 0),
            Panel("sumMigReq", "할당 MIG 슬라이스", "모델 파드가 요청한 nvidia.com/mig-* 합 (GPU 장 수가 아니다)", "stat",
                  [Q(f"sum({REQ}{{{GPU_MIG}}} * on (namespace, pod) group_left () {W}) or vector(0)")], "decimal", 3, 0),
            Panel("sumGpuUtil", "GPU 평균 사용률", "모델 파드에 매핑된 GPU 의 평균 (DCGM GPU_UTIL)", "stat",
                  [Q(f"avg({dcgm(dg('util'))} * on (namespace, pod) group_left () {W})")], "percent-decimal", 3, 1),
            Panel("sumReqRate", "요청률 (req/s)", "끝난 요청 수/초 (전체 모델)", "stat",
                  [Q(f"sum(rate(vllm:request_success_total{{{SEL}}}[$__rate_interval]))")], "decimal", 3, 2),
            Panel("sumTokRate", "토큰 처리량 (tokens/s)", "입력+출력 토큰/초 (전체 모델)", "stat",
                  [Q(f"sum(rate(vllm:prompt_tokens_total{{{SEL}}}[$__rate_interval])) + sum(rate(vllm:generation_tokens_total{{{SEL}}}[$__rate_interval]))")],
                  "decimal", 3, 1),
            Panel("sumTtft", "TTFT P90 (선택 기간)", f"첫 토큰 응답시간 90번째 백분위 (알림 기준 {TTFT_ALERT}s)", "stat",
                  [Q(f"histogram_quantile(0.90, sum by (le) (increase(vllm:time_to_first_token_seconds_bucket{{{SEL}}}[$__range])))")],
                  "seconds", 3, 2, threshold=TTFT_ALERT),
        ]),
        Row("모델별 현황", [
            Panel("modelTable", "모델별 리소스 현황 (현재)", "모델 하나 = 한 행. GPU 사용률은 time-slicing 이면 한 파드에만 잡힌다 (README 5장)", "table",
                  [Q(f"count by (namespace, model_name) ({W})", "decimal", "파드"),
                   Q(f"sum by (namespace, model_name) ({REQ}{{{GPU_FULL}}} * on (namespace, pod) group_left (model_name) {W})", "decimal", "GPU"),
                   Q(f"sum by (namespace, model_name) ({REQ}{{{GPU_MIG}}} * on (namespace, pod) group_left (model_name) {W})", "decimal", "MIG 슬라이스"),
                   Q(by_model(dcgm(dg("util")), "avg"), "percent-decimal", "GPU 사용률"),
                   Q(f"max by (namespace, model_name) (vllm:kv_cache_usage_perc{{{SEL}}})", "percent-decimal", "KV cache"),
                   Q(by_model('rate(container_cpu_usage_seconds_total{container!="",container!="POD"}[5m])'), "decimal", "CPU(core)"),
                   Q(by_model(MEM), "bytes", "메모리"),
                   Q(f"sum by (namespace, model_name) (vllm:num_requests_running{{{SEL}}})", "decimal", "실행 중 요청")],
                  width=24, group_by=["namespace", "model_name"]),
        ]),
        Row("GPU 사용량 (다중 GPU·다중 노드)", [
            Panel("gpuUtilModel", "모델별 GPU 사용률", "모델이 쓰는 GPU 들의 평균 (TP=8 이면 8장 평균). MIG 인스턴스에서는 이 값이 없다 → 아래 엔진 활성도", "ts",
                  [Q(by_model(dcgm(dg("util")), "avg"), LEG)], "percent-decimal", 8, ymax=1),
            Panel("gpuUtilDevice", "GPU 장치별 사용률", "물리 GPU(노드·번호)별. 레전드의 파드 = DCGM 이 이 GPU 에 매핑한 파드", "ts",
                  [Q(f"max by ({DEV}, exported_namespace, exported_pod) ({dg('util')})",
                     DEV_LEG + " → {{exported_namespace}}/{{exported_pod}}")], "percent-decimal", 8, ymax=1),
            Panel("gpuMemModel", "모델별 GPU 메모리 사용량", "TP 면 GPU 들의 합. vLLM 은 --gpu-memory-utilization 만큼 미리 잡으므로 거의 고정값이다. 실제 여유는 KV cache 로 본다", "ts",
                  [Q(by_model(dcgm(dg("fbused"))), LEG)], "bytes", 8),
            Panel("gpuMemDevice", "GPU 장치별 메모리 사용률", "FB_USED / (FB_USED + FB_FREE)", "ts",
                  [Q(f"max by ({DEV}) ({dg('fbused')} / ({dg('fbused')} + {dg('fbfree')}))", DEV_LEG + " {{modelName}}")],
                  "percent-decimal", 8, ymax=1),
            Panel("gpuAlloc", "노드별 GPU 할당", "할당 가능(allocatable) 대비 실행 중 파드가 요청한 수. 리소스(전체 GPU / MIG 프로파일)별로 나눈다", "ts",
                  [Q(f"sum by (node, resource) (kube_node_status_allocatable{{{GPU_ANY}}})", "할당 가능 {{node}} {{resource}}"),
                   Q(f"sum by (node, resource) ({REQ}{{{GPU_ANY}}} * on (namespace, pod) group_left () {LIVE})", "요청 {{node}} {{resource}}")],
                  "decimal", 8),
            Panel("gpuReqModel", "모델별 할당 GPU", "kube_pod_container_resource_requests (nvidia.com/gpu, nvidia.com/mig-*). 리소스별로 나눈다", "ts",
                  [Q(f"sum by (namespace, model_name, resource) ({REQ}{{{GPU_ANY}}} * on (namespace, pod) group_left (model_name) {W})",
                     "{{model_name}} ({{namespace}}) {{resource}}")], "decimal", 8, stacked=True),
        ]),
        Row("GPU 활용 상세 (데이터센터 GPU 프로파일링 메트릭)", [
            Panel("engineModel", "모델별 GPU 엔진 활성도", "GR engine active (0~1). GPU_UTIL 보다 정확한 활용도이고 MIG 인스턴스에서도 나온다. 데이터센터 GPU 필요 (B300 가능, 소비자 GPU 는 비어 있음)", "ts",
                  [Q(by_model(dcgm(dg("engine")), "avg"), LEG)], "percent-decimal", 6, ymax=1),
            Panel("engineDevice", "장치·MIG 인스턴스별 엔진 활성도", "MIG 면 GPU_I_ID / GPU_I_PROFILE 별로 따로 보인다", "ts",
                  [Q(f"max by ({DEV}, GPU_I_ID, GPU_I_PROFILE, exported_pod) ({dg('engine')})",
                     DEV_LEG + " MIG{{GPU_I_ID}} {{GPU_I_PROFILE}} → {{exported_pod}}")], "percent-decimal", 6, ymax=1),
            Panel("tensorDevice", "Tensor core 활성도", "LLM 추론 연산이 Tensor core 를 얼마나 쓰는지", "ts",
                  [Q(f"max by ({DEV}, GPU_I_ID) ({dg('tensor')})", DEV_LEG + " MIG{{GPU_I_ID}}")], "percent-decimal", 6, ymax=1),
            Panel("dramDevice", "GPU 메모리 대역폭 활용", "DRAM active (0~1). decode 단계는 메모리 대역폭에 묶인다", "ts",
                  [Q(f"max by ({DEV}, GPU_I_ID) ({dg('dram')})", DEV_LEG + " MIG{{GPU_I_ID}}")], "percent-decimal", 6, ymax=1),
            Panel("nvlinkDevice", "NVLink 처리량 (장치별)", "GPU 간 통신량. 텐서 병렬(TP) 모델에서 커진다. 4.8.x 는 MB/s 를 bytes/s 로 환산", "ts",
                  [Q(f"sum by ({DEV}) ({dg('nvlink')})", DEV_LEG)], "bytes/sec", 24),
        ]),
        Row("GPU 상태", [
            Panel("xid", "최근 XID 오류 코드 (장치별)", "0 = 없음. 값은 마지막 XID 코드다 (예: 79 = GPU 가 버스에서 떨어짐, 48·94·95 = ECC)", "ts",
                  [Q(f"max by ({DEV}) ({dg('xid')})", DEV_LEG)], "decimal", 6),
            Panel("remapFail", "Row remap 실패", "1 이면 GPU 메모리 교체 대상 (DCGM row remapping failure)", "ts",
                  [Q(f"max by ({DEV}) ({dg('remapfail')})", DEV_LEG)], "decimal", 6),
            Panel("gpuTemp", "GPU 온도 (°C)", "장치별 온도", "ts",
                  [Q(f"max by ({DEV}) ({dg('temp')})", DEV_LEG)], "decimal", 6),
            Panel("gpuPower", "GPU 전력 (W)", "장치별 보드 전력", "ts",
                  [Q(f"max by ({DEV}) ({dg('power')})", DEV_LEG)], "decimal", 6),
        ]),
        Row("llm-d 스케줄러 (EPP, llm-d 모델만)", [
            Panel("eppReady", "준비된 엔드포인트", "EPP 가 요청을 보낼 수 있는 vLLM 엔드포인트 수 (llm_d_epp_ready_endpoints). 줄면 복제본 장애", "ts",
                  [Q(f"max by (namespace, llm_isvc_name) (llm_d_epp_ready_endpoints{{{EPP}}})", EPP_LEG)], "decimal", 6),
            Panel("eppQueue", "풀 평균 대기열 (± 표준편차)", "엔드포인트 대기열 평균과 편차. 편차가 크면 부하가 고르게 나뉘지 않는다", "ts",
                  [Q(f"max by (namespace, llm_isvc_name) (llm_d_epp_average_queue_size{{{EPP}}})", "평균 " + EPP_LEG),
                   Q(f"max by (namespace, llm_isvc_name) (llm_d_epp_std_dev_queue_size{{{EPP}}})", "표준편차 " + EPP_LEG)], "decimal", 6),
            Panel("eppKv", "풀 평균 KV cache (± 표준편차)", "EPP 가 본 엔드포인트 KV cache 사용률 평균과 편차", "ts",
                  [Q(f"max by (namespace, llm_isvc_name) (llm_d_epp_average_kv_cache_utilization{{{EPP}}})", "평균 " + EPP_LEG),
                   Q(f"max by (namespace, llm_isvc_name) (llm_d_epp_std_dev_kv_cache_utilization{{{EPP}}})", "표준편차 " + EPP_LEG)],
                  "percent-decimal", 6, ymax=1),
            Panel("eppEndpointQueue", "엔드포인트별 대기열", "llm_d_epp_per_endpoint_queue_size. 특정 복제본에 요청이 몰리는지 본다", "ts",
                  [Q(f"max by (namespace, llm_isvc_name, model_server_endpoint) (llm_d_epp_per_endpoint_queue_size{{{EPP}}})",
                     "{{model_server_endpoint}}")], "decimal", 6),
        ]),
        Row("KV cache · 동시 처리", [
            Panel("kvCache", "KV cache 사용률 (파드별)", "90% 이상이 지속되면 선점·지연 증가. TP/PP 엔진은 파드(리더) 단위로 보고한다", "ts",
                  [Q(f"max by (namespace, model_name, pod) (vllm:kv_cache_usage_perc{{{SEL}}})", "{{model_name}} {{pod}}")],
                  "percent-decimal", 8, ymax=1, threshold=0.9),
            Panel("queue", "실행·대기 요청", "대기가 계속 쌓이면 max-num-seqs 나 복제본이 부족하다", "ts",
                  [Q(f"sum by (namespace, model_name) (vllm:num_requests_running{{{SEL}}})", "실행 " + LEG),
                   Q(f"sum by (namespace, model_name) (vllm:num_requests_waiting{{{SEL}}})", "대기 " + LEG)], "decimal", 8),
            Panel("preempt", "선점(preemption)/초", "KV cache 부족으로 밀려난 요청", "ts",
                  [Q(f"sum by (namespace, model_name) (rate(vllm:num_preemptions_total{{{SEL}}}[$__rate_interval]))", LEG)], "decimal", 8),
        ]),
        Row("CPU · 메모리", [
            Panel("cpuModel", "모델별 CPU 사용량 (core)", "모델 파드의 모든 컨테이너 합 (vLLM, modelcar, kube-rbac-proxy 등). 요청량을 함께 표시", "ts",
                  [Q(by_model(CPU), LEG),
                   Q(by_model('kube_pod_container_resource_requests{resource="cpu"}'), "요청 " + LEG)], "decimal", 12),
            Panel("memModel", "모델별 메모리 사용량 (working set)", "container_memory_working_set_bytes 합. 요청량을 함께 표시", "ts",
                  [Q(by_model(MEM), LEG),
                   Q(by_model('kube_pod_container_resource_requests{resource="memory"}'), "요청 " + LEG)], "bytes", 12),
        ]),
        Row("토큰 사용량", [
            Panel("tokRate", "토큰 처리량 (tokens/s)", "모델별 입력·출력 토큰 속도", "ts",
                  [Q(f"sum by (namespace, model_name) (rate(vllm:prompt_tokens_total{{{SEL}}}[$__rate_interval]))", "입력 " + LEG),
                   Q(f"sum by (namespace, model_name) (rate(vllm:generation_tokens_total{{{SEL}}}[$__rate_interval]))", "출력 " + LEG)], "decimal", 8),
            Panel("tokHour", "시간당 토큰 (입력+출력)", "모델별 1시간 누적", "ts",
                  [Q(f"sum by (namespace, model_name) (increase(vllm:prompt_tokens_total{{{SEL}}}[1h]) + increase(vllm:generation_tokens_total{{{SEL}}}[1h]))", LEG)],
                  "decimal", 8, stacked=True),
            Panel("reqRate", "요청률 (req/s)", "모델별 끝난 요청/초", "ts",
                  [Q(f"sum by (namespace, model_name) (rate(vllm:request_success_total{{{SEL}}}[$__rate_interval]))", LEG)], "decimal", 8),
        ]),
        Row("성능", [
            Panel("ttft", "TTFT (P50 / P90 / P99)", f"첫 토큰 응답시간. 빨간 선 = 알림 기준 {TTFT_ALERT}s", "ts",
                  [Q(hq(0.5, "vllm:time_to_first_token_seconds"), "P50 " + LEG),
                   Q(hq(0.9, "vllm:time_to_first_token_seconds"), "P90 " + LEG),
                   Q(hq(0.99, "vllm:time_to_first_token_seconds"), "P99 " + LEG)], "seconds", 8, threshold=TTFT_ALERT),
            Panel("e2e", "E2E 응답시간 P90", "요청 접수 ~ 마지막 토큰", "ts",
                  [Q(hq(0.9, "vllm:e2e_request_latency_seconds"), LEG)], "seconds", 8),
            Panel("itl", "토큰 간 지연 P90 (ITL)", "출력 토큰 간격 = 체감 생성 속도", "ts",
                  [Q(hq(0.9, "vllm:inter_token_latency_seconds"), LEG)], "seconds", 8),
            Panel("queueTime", "대기 시간 P90", "스케줄러 큐에서 기다린 시간", "ts",
                  [Q(hq(0.9, "vllm:request_queue_time_seconds"), LEG)], "seconds", 8),
            Panel("prefillDecode", "Prefill / Decode 시간 P90", "입력 처리(prefill)와 출력 생성(decode) 구간", "ts",
                  [Q(hq(0.9, "vllm:request_prefill_time_seconds"), "prefill " + LEG),
                   Q(hq(0.9, "vllm:request_decode_time_seconds"), "decode " + LEG)], "seconds", 8),
            Panel("finish", "종료 사유별 요청 (req/s)", "stop/length = 정상, abort = 클라이언트 취소, error = 오류", "ts",
                  [Q(f"sum by (finished_reason) (rate(vllm:request_success_total{{{SEL}}}[$__rate_interval]))", "{{finished_reason}}")],
                  "decimal", 8, stacked=True),
        ]),
    ],
)

if __name__ == "__main__":
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    write_all(d, os.path.join(base, "01-model-serving-monitoring"), os.path.join(base, "docs", "03-kbl-dashboards", "promql-model-serving.md"), "KBL 모델 서빙 모니터링")
    print("ok:", os.path.normpath(os.path.join(base, "01-model-serving-monitoring")))
