# 1-4. 기본 대시보드와 대시보드에 없는 메트릭

## 1. RHOAI 기본 대시보드 (콘솔 Observe & monitor → Dashboard)
근거: *Managing OpenShift AI* §12.2, *llm-d* §17.5, *MaaS* §1.18.

데이터 소스는 테스트 클러스터에서 `PersesDashboard` 를 조회해 확인했다(`redhat-ods-monitoring`). 이 대시보드들은 RHOAI Operator 가 관리하므로 고쳐도 되돌아간다.

| 탭 | 보는 사람 | 패널 | 데이터 소스 | 지원 |
|---|---|---|---|---|
| Cluster | 관리자 | 노드 상태, 배포 모델 수, GPU 사용률, 요청 성공률, 클러스터 GPU/CPU/메모리/수신 트래픽, 프로젝트별 GPU·CPU·메모리 | OpenShift Thanos Querier | TP |
| Models | 접근 가능한 프로젝트 | 모델 표(총 요청, P90 E2E, 오류율, GPU 사용률, CPU, CPU 쿼터 사용률), 대기 요청, 복제본, P90 E2E, P90 TTFT, 토큰 처리량, 성공률, 응답시간 분포 | OpenShift Thanos Querier (`kserve_vllm:*`) | TP |
| Usage (MaaS) | 관리자 | 사용자·구독별 토큰, 요청, 429, 성공률, 활성 사용자, CSV export | RHOAI Prometheus | TP |
| LLM Traffic | 관리자 | 요청률, 오류율, 토큰 소비 | RHOAI Prometheus | GA |
| LLM Performance | 관리자 | TTFT 분위수, ITL, KV cache hit rate, KV cache 사용률 | RHOAI Prometheus | GA |
| LLM Utilization | 관리자 | 복제본별 GPU 사용률, 메모리, 대기열 | RHOAI Prometheus | GA |

- **문서 내용**: "기본 대시보드는 모든 메트릭을 보여주지 않는다. 나머지는 Prometheus 를 직접 조회하거나 외부 도구로 보낸다" (§12.2.1)
- **확인 필요 1 — raw 모델이 Models 탭에 보이는가**
  - Models 탭은 `kserve_vllm:*` 를 쓴다. 2026-11-14 테스트 클러스터에서 `kserve_vllm:*` 는 llm-d 모델에만 있었다(llm-d PodMonitor 가 이름에 접두사를 붙인다).
  - raw ISVC 는 `vllm:*` 로만 수집됐으므로 raw 모델이 Models 탭에 나타나는지 확인이 필요하다.
- **확인 필요 2 — Usage 탭의 첫 요청 토큰**
  - Usage 탭은 `increase()` 로 계산한다. 그래서 처음 생긴 카운터의 첫 요청 토큰이 빠진다.
  - 예: 51 토큰을 쓰고 바로 한도에 걸린 테스트가 0 으로 표시됐다.
  - 우리 MaaS 대시보드는 이 부분을 보정했다([3-3](../03-kbl-dashboards/03-maas-usage.md)).

## 2. 수집은 되지만 기본 대시보드에 없는 메트릭
테스트 클러스터에서 실제로 수집되는 것을 확인한 메트릭이다. "우리 대시보드" 열이 ✓ 이면 [03-kbl-dashboards](../03-kbl-dashboards/) 에 넣어 두었다.

| 분류 | 메트릭 | 쓰임 | 우리 대시보드 |
|---|---|---|---|
| vLLM 대기·단계 시간 | `vllm:request_queue_time_seconds`, `vllm:request_prefill_time_seconds`, `vllm:request_decode_time_seconds` | 지연이 큐 때문인지, 입력 처리 때문인지, 생성 때문인지 구분 | ✓ (모델 서빙) |
| vLLM 선점 | `vllm:num_preemptions_total` | KV cache 부족으로 밀려난 요청 | ✓ |
| vLLM 종료 사유 | `vllm:request_success_total{finished_reason}` (stop/length/abort/error/repetition) | 오류와 클라이언트 취소 구분 (기본 대시보드는 오류율만) | ✓ |
| vLLM 요청 크기 | `vllm:request_prompt_tokens`, `vllm:request_generation_tokens`, `vllm:request_params_max_tokens` (histogram) | 요청 길이 분포, 사이징 | — |
| vLLM prefix cache | `vllm:prefix_cache_hits_total`, `_queries_total` | 캐시 효율 (llm-d Performance 탭에만 있음, raw 는 없음) | — |
| ITL·P50/P99 | `vllm:inter_token_latency_seconds`, TTFT P50/P99 | Models 탭은 P90 만 | ✓ |
| 모델별 메모리 | `container_memory_working_set_bytes` | Models 표에는 CPU 만 있음 | ✓ |
| GPU 장치별 상세 | `DCGM_FI_DEV_FB_USED/FREE`, `_POWER_USAGE`, `_GPU_TEMP` | 장치별 메모리·전력·온도 | ✓ |
| GPU 프로파일링 | `DCGM_FI_PROF_GR_ENGINE_ACTIVE`, `_PIPE_TENSOR_ACTIVE`, `_DRAM_ACTIVE` | 정확한 활용도, MIG 인스턴스 사용률 (데이터센터 GPU) | ✓ |
| GPU 상태 | `DCGM_FI_DEV_XID_ERRORS`, `_ROW_REMAP_FAILURE`, `_NVLINK_BANDWIDTH_TOTAL` | 장애 징후, TP 통신 | ✓ |
| GPU 할당 | `kube_pod_container_resource_requests{resource=~"nvidia_com_gpu\|nvidia_com_mig_.*"}`, `kube_node_status_allocatable` | 모델별·노드별 할당 GPU, MIG 슬라이스 | ✓ |
| llm-d EPP | `llm_d_epp_*` (flow control, prefix indexer, 엔드포인트 큐), `inference_pool_*` | 스케줄러 내부 상태 | — |
| MaaS 그룹별 | `authorized_hits_total{group}` (Tenant `captureGroup: true` 필요) | 부서 단위 사용량 | ✓ (MaaS 사용량) |
| MaaS gateway | `istio_requests_total`, `istio_request_duration_milliseconds` (MaaS gateway → InferencePool) | 모델별 401/403/429/5xx, 게이트웨이 지연 | ✓ |
| 인증 | `auth_server_*` (Authorino) | 인증 지연·거부 | — |
| Guardrails | `trustyai_guardrails_*` (FMS, deprecated) | 탐지·요청·오류 수 | — |
| TrustyAI drift | `trustyai_meanshift` 등 | 데이터 드리프트 (bias 는 모델 상세 Model bias 탭에 있음) | — |
| 기타 플랫폼 | EvalHub, MLflow, OGX(9464), data science pipelines operator 메트릭 | 운영 상태 | — |

## 3. 직접 조회하는 곳
- **OpenShift 콘솔 Observe → Metrics**: UWM·플랫폼. 원래 라벨(`namespace`) 그대로다.
- **RHOAI Prometheus**: Route `data-science-prometheus-route`(§12.3) 또는 `oc exec ... curl`. 라벨이 `exported_namespace` 다.
- **이 저장소의 쿼리 검증 도구**: `python3 scripts/validate_queries.py <대시보드 정의> ocp|rhoai`
