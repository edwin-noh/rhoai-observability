# KBL 모델 서빙 모니터링: 사용 PromQL

> 생성: `scripts/dashgen.py` (`kbl-model-serving`). 변수 `$namespace` 등은 대시보드 변수, `$__range`/`$__rate_interval` 은 도구 내장 변수다.

### 요약
- **서빙 중인 모델** — 실행 중 파드가 있는 ISVC / LLMInferenceService 수
  ```promql
  count(count by (namespace, model_name) (group by (namespace, pod, model_name) ((label_replace(kube_pod_labels{namespace=~"$namespace",label_serving_kserve_io_inferenceservice!="",label_serving_kserve_io_inferenceservice=~"$model"}, "model_name", "$1", "label_serving_kserve_io_inferenceservice", "(.+)") or label_replace(kube_pod_labels{namespace=~"$namespace",label_app_kubernetes_io_part_of="llminferenceservice",label_app_kubernetes_io_name=~"$model",label_app_kubernetes_io_component!~".*router-scheduler"}, "model_name", "$1", "label_app_kubernetes_io_name", "(.+)")) * on (namespace, pod) group_left () (max by (namespace, pod) (kube_pod_status_phase{phase=~"Pending|Running"}) == 1))))
  ```
- **모델 파드** — 모델 워크로드 파드 수 (복제본, P/D, LWS 워커 포함. llm-d scheduler 제외)
  ```promql
  count(group by (namespace, pod, model_name) ((label_replace(kube_pod_labels{namespace=~"$namespace",label_serving_kserve_io_inferenceservice!="",label_serving_kserve_io_inferenceservice=~"$model"}, "model_name", "$1", "label_serving_kserve_io_inferenceservice", "(.+)") or label_replace(kube_pod_labels{namespace=~"$namespace",label_app_kubernetes_io_part_of="llminferenceservice",label_app_kubernetes_io_name=~"$model",label_app_kubernetes_io_component!~".*router-scheduler"}, "model_name", "$1", "label_app_kubernetes_io_name", "(.+)")) * on (namespace, pod) group_left () (max by (namespace, pod) (kube_pod_status_phase{phase=~"Pending|Running"}) == 1)))
  ```
- **할당 GPU (전체 GPU)** — 모델 파드가 요청한 nvidia.com/gpu 합
  ```promql
  sum(kube_pod_container_resource_requests{resource="nvidia_com_gpu"} * on (namespace, pod) group_left () group by (namespace, pod, model_name) ((label_replace(kube_pod_labels{namespace=~"$namespace",label_serving_kserve_io_inferenceservice!="",label_serving_kserve_io_inferenceservice=~"$model"}, "model_name", "$1", "label_serving_kserve_io_inferenceservice", "(.+)") or label_replace(kube_pod_labels{namespace=~"$namespace",label_app_kubernetes_io_part_of="llminferenceservice",label_app_kubernetes_io_name=~"$model",label_app_kubernetes_io_component!~".*router-scheduler"}, "model_name", "$1", "label_app_kubernetes_io_name", "(.+)")) * on (namespace, pod) group_left () (max by (namespace, pod) (kube_pod_status_phase{phase=~"Pending|Running"}) == 1))) or vector(0)
  ```
- **할당 MIG 슬라이스** — 모델 파드가 요청한 nvidia.com/mig-* 합 (GPU 장 수가 아니다)
  ```promql
  sum(kube_pod_container_resource_requests{resource=~"nvidia_com_mig_.*"} * on (namespace, pod) group_left () group by (namespace, pod, model_name) ((label_replace(kube_pod_labels{namespace=~"$namespace",label_serving_kserve_io_inferenceservice!="",label_serving_kserve_io_inferenceservice=~"$model"}, "model_name", "$1", "label_serving_kserve_io_inferenceservice", "(.+)") or label_replace(kube_pod_labels{namespace=~"$namespace",label_app_kubernetes_io_part_of="llminferenceservice",label_app_kubernetes_io_name=~"$model",label_app_kubernetes_io_component!~".*router-scheduler"}, "model_name", "$1", "label_app_kubernetes_io_name", "(.+)")) * on (namespace, pod) group_left () (max by (namespace, pod) (kube_pod_status_phase{phase=~"Pending|Running"}) == 1))) or vector(0)
  ```
- **GPU 평균 사용률** — 모델 파드에 매핑된 GPU 의 평균 (DCGM GPU_UTIL)
  ```promql
  avg(label_replace(label_replace((DCGM_FI_DEV_GPU_UTIL_RATIO or DCGM_FI_DEV_GPU_UTIL / 100), "namespace", "$1", "exported_namespace", "(.+)"), "pod", "$1", "exported_pod", "(.+)") * on (namespace, pod) group_left () group by (namespace, pod, model_name) ((label_replace(kube_pod_labels{namespace=~"$namespace",label_serving_kserve_io_inferenceservice!="",label_serving_kserve_io_inferenceservice=~"$model"}, "model_name", "$1", "label_serving_kserve_io_inferenceservice", "(.+)") or label_replace(kube_pod_labels{namespace=~"$namespace",label_app_kubernetes_io_part_of="llminferenceservice",label_app_kubernetes_io_name=~"$model",label_app_kubernetes_io_component!~".*router-scheduler"}, "model_name", "$1", "label_app_kubernetes_io_name", "(.+)")) * on (namespace, pod) group_left () (max by (namespace, pod) (kube_pod_status_phase{phase=~"Pending|Running"}) == 1)))
  ```
- **요청률 (req/s)** — 끝난 요청 수/초 (전체 모델)
  ```promql
  sum(rate(vllm:request_success_total{namespace=~"$namespace",model_name=~"$model"}[$__rate_interval]))
  ```
- **토큰 처리량 (tokens/s)** — 입력+출력 토큰/초 (전체 모델)
  ```promql
  sum(rate(vllm:prompt_tokens_total{namespace=~"$namespace",model_name=~"$model"}[$__rate_interval])) + sum(rate(vllm:generation_tokens_total{namespace=~"$namespace",model_name=~"$model"}[$__rate_interval]))
  ```
- **TTFT P90 (선택 기간)** — 첫 토큰 응답시간 90번째 백분위 (알림 기준 2s)
  ```promql
  histogram_quantile(0.90, sum by (le) (increase(vllm:time_to_first_token_seconds_bucket{namespace=~"$namespace",model_name=~"$model"}[$__range])))
  ```

### 모델별 현황
- **모델별 리소스 현황 (현재)** — 모델 하나 = 한 행. GPU 사용률은 time-slicing 이면 한 파드에만 잡힌다 (README 5장)
  - (파드)
    ```promql
    count by (namespace, model_name) (group by (namespace, pod, model_name) ((label_replace(kube_pod_labels{namespace=~"$namespace",label_serving_kserve_io_inferenceservice!="",label_serving_kserve_io_inferenceservice=~"$model"}, "model_name", "$1", "label_serving_kserve_io_inferenceservice", "(.+)") or label_replace(kube_pod_labels{namespace=~"$namespace",label_app_kubernetes_io_part_of="llminferenceservice",label_app_kubernetes_io_name=~"$model",label_app_kubernetes_io_component!~".*router-scheduler"}, "model_name", "$1", "label_app_kubernetes_io_name", "(.+)")) * on (namespace, pod) group_left () (max by (namespace, pod) (kube_pod_status_phase{phase=~"Pending|Running"}) == 1)))
    ```
  - (GPU)
    ```promql
    sum by (namespace, model_name) (kube_pod_container_resource_requests{resource="nvidia_com_gpu"} * on (namespace, pod) group_left (model_name) group by (namespace, pod, model_name) ((label_replace(kube_pod_labels{namespace=~"$namespace",label_serving_kserve_io_inferenceservice!="",label_serving_kserve_io_inferenceservice=~"$model"}, "model_name", "$1", "label_serving_kserve_io_inferenceservice", "(.+)") or label_replace(kube_pod_labels{namespace=~"$namespace",label_app_kubernetes_io_part_of="llminferenceservice",label_app_kubernetes_io_name=~"$model",label_app_kubernetes_io_component!~".*router-scheduler"}, "model_name", "$1", "label_app_kubernetes_io_name", "(.+)")) * on (namespace, pod) group_left () (max by (namespace, pod) (kube_pod_status_phase{phase=~"Pending|Running"}) == 1)))
    ```
  - (MIG 슬라이스)
    ```promql
    sum by (namespace, model_name) (kube_pod_container_resource_requests{resource=~"nvidia_com_mig_.*"} * on (namespace, pod) group_left (model_name) group by (namespace, pod, model_name) ((label_replace(kube_pod_labels{namespace=~"$namespace",label_serving_kserve_io_inferenceservice!="",label_serving_kserve_io_inferenceservice=~"$model"}, "model_name", "$1", "label_serving_kserve_io_inferenceservice", "(.+)") or label_replace(kube_pod_labels{namespace=~"$namespace",label_app_kubernetes_io_part_of="llminferenceservice",label_app_kubernetes_io_name=~"$model",label_app_kubernetes_io_component!~".*router-scheduler"}, "model_name", "$1", "label_app_kubernetes_io_name", "(.+)")) * on (namespace, pod) group_left () (max by (namespace, pod) (kube_pod_status_phase{phase=~"Pending|Running"}) == 1)))
    ```
  - (GPU 사용률)
    ```promql
    avg by (namespace, model_name) (label_replace(label_replace((DCGM_FI_DEV_GPU_UTIL_RATIO or DCGM_FI_DEV_GPU_UTIL / 100), "namespace", "$1", "exported_namespace", "(.+)"), "pod", "$1", "exported_pod", "(.+)") * on (namespace, pod) group_left (model_name) group by (namespace, pod, model_name) ((label_replace(kube_pod_labels{namespace=~"$namespace",label_serving_kserve_io_inferenceservice!="",label_serving_kserve_io_inferenceservice=~"$model"}, "model_name", "$1", "label_serving_kserve_io_inferenceservice", "(.+)") or label_replace(kube_pod_labels{namespace=~"$namespace",label_app_kubernetes_io_part_of="llminferenceservice",label_app_kubernetes_io_name=~"$model",label_app_kubernetes_io_component!~".*router-scheduler"}, "model_name", "$1", "label_app_kubernetes_io_name", "(.+)")) * on (namespace, pod) group_left () (max by (namespace, pod) (kube_pod_status_phase{phase=~"Pending|Running"}) == 1)))
    ```
  - (KV cache)
    ```promql
    max by (namespace, model_name) (vllm:kv_cache_usage_perc{namespace=~"$namespace",model_name=~"$model"})
    ```
  - (CPU(core))
    ```promql
    sum by (namespace, model_name) (rate(container_cpu_usage_seconds_total{container!="",container!="POD"}[5m]) * on (namespace, pod) group_left (model_name) group by (namespace, pod, model_name) ((label_replace(kube_pod_labels{namespace=~"$namespace",label_serving_kserve_io_inferenceservice!="",label_serving_kserve_io_inferenceservice=~"$model"}, "model_name", "$1", "label_serving_kserve_io_inferenceservice", "(.+)") or label_replace(kube_pod_labels{namespace=~"$namespace",label_app_kubernetes_io_part_of="llminferenceservice",label_app_kubernetes_io_name=~"$model",label_app_kubernetes_io_component!~".*router-scheduler"}, "model_name", "$1", "label_app_kubernetes_io_name", "(.+)")) * on (namespace, pod) group_left () (max by (namespace, pod) (kube_pod_status_phase{phase=~"Pending|Running"}) == 1)))
    ```
  - (메모리)
    ```promql
    sum by (namespace, model_name) (container_memory_working_set_bytes{container!="",container!="POD"} * on (namespace, pod) group_left (model_name) group by (namespace, pod, model_name) ((label_replace(kube_pod_labels{namespace=~"$namespace",label_serving_kserve_io_inferenceservice!="",label_serving_kserve_io_inferenceservice=~"$model"}, "model_name", "$1", "label_serving_kserve_io_inferenceservice", "(.+)") or label_replace(kube_pod_labels{namespace=~"$namespace",label_app_kubernetes_io_part_of="llminferenceservice",label_app_kubernetes_io_name=~"$model",label_app_kubernetes_io_component!~".*router-scheduler"}, "model_name", "$1", "label_app_kubernetes_io_name", "(.+)")) * on (namespace, pod) group_left () (max by (namespace, pod) (kube_pod_status_phase{phase=~"Pending|Running"}) == 1)))
    ```
  - (실행 중 요청)
    ```promql
    sum by (namespace, model_name) (vllm:num_requests_running{namespace=~"$namespace",model_name=~"$model"})
    ```

### GPU 사용량 (다중 GPU·다중 노드)
- **모델별 GPU 사용률** — 모델이 쓰는 GPU 들의 평균 (TP=8 이면 8장 평균). MIG 인스턴스에서는 이 값이 없다 → 아래 엔진 활성도
  - ({{model_name}} ({{namespace}}))
    ```promql
    avg by (namespace, model_name) (label_replace(label_replace((DCGM_FI_DEV_GPU_UTIL_RATIO or DCGM_FI_DEV_GPU_UTIL / 100), "namespace", "$1", "exported_namespace", "(.+)"), "pod", "$1", "exported_pod", "(.+)") * on (namespace, pod) group_left (model_name) group by (namespace, pod, model_name) ((label_replace(kube_pod_labels{namespace=~"$namespace",label_serving_kserve_io_inferenceservice!="",label_serving_kserve_io_inferenceservice=~"$model"}, "model_name", "$1", "label_serving_kserve_io_inferenceservice", "(.+)") or label_replace(kube_pod_labels{namespace=~"$namespace",label_app_kubernetes_io_part_of="llminferenceservice",label_app_kubernetes_io_name=~"$model",label_app_kubernetes_io_component!~".*router-scheduler"}, "model_name", "$1", "label_app_kubernetes_io_name", "(.+)")) * on (namespace, pod) group_left () (max by (namespace, pod) (kube_pod_status_phase{phase=~"Pending|Running"}) == 1)))
    ```
- **GPU 장치별 사용률** — 물리 GPU(노드·번호)별. 레전드의 파드 = DCGM 이 이 GPU 에 매핑한 파드
  - ({{hostname}}{{Hostname}} GPU{{gpu}} → {{exported_namespace}}/{{exported_pod}})
    ```promql
    max by (Hostname, hostname, gpu, modelName, exported_namespace, exported_pod) ((DCGM_FI_DEV_GPU_UTIL_RATIO or DCGM_FI_DEV_GPU_UTIL / 100))
    ```
- **모델별 GPU 메모리 사용량** — TP 면 GPU 들의 합. vLLM 은 --gpu-memory-utilization 만큼 미리 잡으므로 거의 고정값이다. 실제 여유는 KV cache 로 본다
  - ({{model_name}} ({{namespace}}))
    ```promql
    sum by (namespace, model_name) (label_replace(label_replace((DCGM_FI_DEV_FB_USED_BYTES or DCGM_FI_DEV_FB_USED * 1048576), "namespace", "$1", "exported_namespace", "(.+)"), "pod", "$1", "exported_pod", "(.+)") * on (namespace, pod) group_left (model_name) group by (namespace, pod, model_name) ((label_replace(kube_pod_labels{namespace=~"$namespace",label_serving_kserve_io_inferenceservice!="",label_serving_kserve_io_inferenceservice=~"$model"}, "model_name", "$1", "label_serving_kserve_io_inferenceservice", "(.+)") or label_replace(kube_pod_labels{namespace=~"$namespace",label_app_kubernetes_io_part_of="llminferenceservice",label_app_kubernetes_io_name=~"$model",label_app_kubernetes_io_component!~".*router-scheduler"}, "model_name", "$1", "label_app_kubernetes_io_name", "(.+)")) * on (namespace, pod) group_left () (max by (namespace, pod) (kube_pod_status_phase{phase=~"Pending|Running"}) == 1)))
    ```
- **GPU 장치별 메모리 사용률** — FB_USED / (FB_USED + FB_FREE)
  - ({{hostname}}{{Hostname}} GPU{{gpu}} {{modelName}})
    ```promql
    max by (Hostname, hostname, gpu, modelName) ((DCGM_FI_DEV_FB_USED_BYTES or DCGM_FI_DEV_FB_USED * 1048576) / ((DCGM_FI_DEV_FB_USED_BYTES or DCGM_FI_DEV_FB_USED * 1048576) + (DCGM_FI_DEV_FB_FREE_BYTES or DCGM_FI_DEV_FB_FREE * 1048576)))
    ```
- **노드별 GPU 할당** — 할당 가능(allocatable) 대비 실행 중 파드가 요청한 수. 리소스(전체 GPU / MIG 프로파일)별로 나눈다
  - (할당 가능 {{node}} {{resource}})
    ```promql
    sum by (node, resource) (kube_node_status_allocatable{resource=~"nvidia_com_gpu|nvidia_com_mig_.*"})
    ```
  - (요청 {{node}} {{resource}})
    ```promql
    sum by (node, resource) (kube_pod_container_resource_requests{resource=~"nvidia_com_gpu|nvidia_com_mig_.*"} * on (namespace, pod) group_left () (max by (namespace, pod) (kube_pod_status_phase{phase=~"Pending|Running"}) == 1))
    ```
- **모델별 할당 GPU** — kube_pod_container_resource_requests (nvidia.com/gpu, nvidia.com/mig-*). 리소스별로 나눈다
  - ({{model_name}} ({{namespace}}) {{resource}})
    ```promql
    sum by (namespace, model_name, resource) (kube_pod_container_resource_requests{resource=~"nvidia_com_gpu|nvidia_com_mig_.*"} * on (namespace, pod) group_left (model_name) group by (namespace, pod, model_name) ((label_replace(kube_pod_labels{namespace=~"$namespace",label_serving_kserve_io_inferenceservice!="",label_serving_kserve_io_inferenceservice=~"$model"}, "model_name", "$1", "label_serving_kserve_io_inferenceservice", "(.+)") or label_replace(kube_pod_labels{namespace=~"$namespace",label_app_kubernetes_io_part_of="llminferenceservice",label_app_kubernetes_io_name=~"$model",label_app_kubernetes_io_component!~".*router-scheduler"}, "model_name", "$1", "label_app_kubernetes_io_name", "(.+)")) * on (namespace, pod) group_left () (max by (namespace, pod) (kube_pod_status_phase{phase=~"Pending|Running"}) == 1)))
    ```

### GPU 활용 상세 (데이터센터 GPU 프로파일링 메트릭)
- **모델별 GPU 엔진 활성도** — GR engine active (0~1). GPU_UTIL 보다 정확한 활용도이고 MIG 인스턴스에서도 나온다. 데이터센터 GPU 필요 (B300 가능, 소비자 GPU 는 비어 있음)
  - ({{model_name}} ({{namespace}}))
    ```promql
    avg by (namespace, model_name) (label_replace(label_replace((DCGM_FI_PROF_GR_ENGINE_UTIL_RATIO or DCGM_FI_PROF_GR_ENGINE_ACTIVE), "namespace", "$1", "exported_namespace", "(.+)"), "pod", "$1", "exported_pod", "(.+)") * on (namespace, pod) group_left (model_name) group by (namespace, pod, model_name) ((label_replace(kube_pod_labels{namespace=~"$namespace",label_serving_kserve_io_inferenceservice!="",label_serving_kserve_io_inferenceservice=~"$model"}, "model_name", "$1", "label_serving_kserve_io_inferenceservice", "(.+)") or label_replace(kube_pod_labels{namespace=~"$namespace",label_app_kubernetes_io_part_of="llminferenceservice",label_app_kubernetes_io_name=~"$model",label_app_kubernetes_io_component!~".*router-scheduler"}, "model_name", "$1", "label_app_kubernetes_io_name", "(.+)")) * on (namespace, pod) group_left () (max by (namespace, pod) (kube_pod_status_phase{phase=~"Pending|Running"}) == 1)))
    ```
- **장치·MIG 인스턴스별 엔진 활성도** — MIG 면 GPU_I_ID / GPU_I_PROFILE 별로 따로 보인다
  - ({{hostname}}{{Hostname}} GPU{{gpu}} MIG{{GPU_I_ID}} {{GPU_I_PROFILE}} → {{exported_pod}})
    ```promql
    max by (Hostname, hostname, gpu, modelName, GPU_I_ID, GPU_I_PROFILE, exported_pod) ((DCGM_FI_PROF_GR_ENGINE_UTIL_RATIO or DCGM_FI_PROF_GR_ENGINE_ACTIVE))
    ```
- **Tensor core 활성도** — LLM 추론 연산이 Tensor core 를 얼마나 쓰는지
  - ({{hostname}}{{Hostname}} GPU{{gpu}} MIG{{GPU_I_ID}})
    ```promql
    max by (Hostname, hostname, gpu, modelName, GPU_I_ID) ((DCGM_FI_PROF_TENSOR_UTIL_RATIO or DCGM_FI_PROF_PIPE_TENSOR_ACTIVE))
    ```
- **GPU 메모리 대역폭 활용** — DRAM active (0~1). decode 단계는 메모리 대역폭에 묶인다
  - ({{hostname}}{{Hostname}} GPU{{gpu}} MIG{{GPU_I_ID}})
    ```promql
    max by (Hostname, hostname, gpu, modelName, GPU_I_ID) ((DCGM_FI_PROF_DRAM_UTIL_RATIO or DCGM_FI_PROF_DRAM_ACTIVE))
    ```
- **NVLink 처리량 (장치별)** — GPU 간 통신량. 텐서 병렬(TP) 모델에서 커진다. 4.8.x 는 MB/s 를 bytes/s 로 환산
  - ({{hostname}}{{Hostname}} GPU{{gpu}})
    ```promql
    sum by (Hostname, hostname, gpu, modelName) ((DCGM_FI_DEV_NVLINK_THROUGHPUT_BYTES_PER_SECOND or DCGM_FI_DEV_NVLINK_BANDWIDTH_TOTAL * 1000000))
    ```

### GPU 상태
- **최근 XID 오류 코드 (장치별)** — 0 = 없음. 값은 마지막 XID 코드다 (예: 79 = GPU 가 버스에서 떨어짐, 48·94·95 = ECC)
  - ({{hostname}}{{Hostname}} GPU{{gpu}})
    ```promql
    max by (Hostname, hostname, gpu, modelName) ((DCGM_FI_DEV_XID_ERROR or DCGM_FI_DEV_XID_ERRORS))
    ```
- **Row remap 실패** — 1 이면 GPU 메모리 교체 대상 (DCGM row remapping failure)
  - ({{hostname}}{{Hostname}} GPU{{gpu}})
    ```promql
    max by (Hostname, hostname, gpu, modelName) ((DCGM_FI_DEV_ROW_REMAP_FAILED or DCGM_FI_DEV_ROW_REMAP_FAILURE))
    ```
- **GPU 온도 (°C)** — 장치별 온도
  - ({{hostname}}{{Hostname}} GPU{{gpu}})
    ```promql
    max by (Hostname, hostname, gpu, modelName) ((DCGM_FI_DEV_GPU_TEMP_CELSIUS or DCGM_FI_DEV_GPU_TEMP))
    ```
- **GPU 전력 (W)** — 장치별 보드 전력
  - ({{hostname}}{{Hostname}} GPU{{gpu}})
    ```promql
    max by (Hostname, hostname, gpu, modelName) ((DCGM_FI_DEV_BOARD_POWER_WATTS or DCGM_FI_DEV_POWER_USAGE))
    ```

### llm-d 스케줄러 (EPP, llm-d 모델만)
- **준비된 엔드포인트** — EPP 가 요청을 보낼 수 있는 vLLM 엔드포인트 수 (llm_d_epp_ready_endpoints). 줄면 복제본 장애
  - ({{llm_isvc_name}} ({{namespace}}))
    ```promql
    max by (namespace, llm_isvc_name) (llm_d_epp_ready_endpoints{namespace=~"$namespace",llm_isvc_name=~"$model"})
    ```
- **풀 평균 대기열 (± 표준편차)** — 엔드포인트 대기열 평균과 편차. 편차가 크면 부하가 고르게 나뉘지 않는다
  - (평균 {{llm_isvc_name}} ({{namespace}}))
    ```promql
    max by (namespace, llm_isvc_name) (llm_d_epp_average_queue_size{namespace=~"$namespace",llm_isvc_name=~"$model"})
    ```
  - (표준편차 {{llm_isvc_name}} ({{namespace}}))
    ```promql
    max by (namespace, llm_isvc_name) (llm_d_epp_std_dev_queue_size{namespace=~"$namespace",llm_isvc_name=~"$model"})
    ```
- **풀 평균 KV cache (± 표준편차)** — EPP 가 본 엔드포인트 KV cache 사용률 평균과 편차
  - (평균 {{llm_isvc_name}} ({{namespace}}))
    ```promql
    max by (namespace, llm_isvc_name) (llm_d_epp_average_kv_cache_utilization{namespace=~"$namespace",llm_isvc_name=~"$model"})
    ```
  - (표준편차 {{llm_isvc_name}} ({{namespace}}))
    ```promql
    max by (namespace, llm_isvc_name) (llm_d_epp_std_dev_kv_cache_utilization{namespace=~"$namespace",llm_isvc_name=~"$model"})
    ```
- **엔드포인트별 대기열** — llm_d_epp_per_endpoint_queue_size. 특정 복제본에 요청이 몰리는지 본다
  - ({{model_server_endpoint}})
    ```promql
    max by (namespace, llm_isvc_name, model_server_endpoint) (llm_d_epp_per_endpoint_queue_size{namespace=~"$namespace",llm_isvc_name=~"$model"})
    ```

### KV cache · 동시 처리
- **KV cache 사용률 (파드별)** — 90% 이상이 지속되면 선점·지연 증가. TP/PP 엔진은 파드(리더) 단위로 보고한다
  - ({{model_name}} {{pod}})
    ```promql
    max by (namespace, model_name, pod) (vllm:kv_cache_usage_perc{namespace=~"$namespace",model_name=~"$model"})
    ```
- **실행·대기 요청** — 대기가 계속 쌓이면 max-num-seqs 나 복제본이 부족하다
  - (실행 {{model_name}} ({{namespace}}))
    ```promql
    sum by (namespace, model_name) (vllm:num_requests_running{namespace=~"$namespace",model_name=~"$model"})
    ```
  - (대기 {{model_name}} ({{namespace}}))
    ```promql
    sum by (namespace, model_name) (vllm:num_requests_waiting{namespace=~"$namespace",model_name=~"$model"})
    ```
- **선점(preemption)/초** — KV cache 부족으로 밀려난 요청
  - ({{model_name}} ({{namespace}}))
    ```promql
    sum by (namespace, model_name) (rate(vllm:num_preemptions_total{namespace=~"$namespace",model_name=~"$model"}[$__rate_interval]))
    ```

### CPU · 메모리
- **모델별 CPU 사용량 (core)** — 모델 파드의 모든 컨테이너 합 (vLLM, modelcar, kube-rbac-proxy 등). 요청량을 함께 표시
  - ({{model_name}} ({{namespace}}))
    ```promql
    sum by (namespace, model_name) (rate(container_cpu_usage_seconds_total{container!="",container!="POD"}[$__rate_interval]) * on (namespace, pod) group_left (model_name) group by (namespace, pod, model_name) ((label_replace(kube_pod_labels{namespace=~"$namespace",label_serving_kserve_io_inferenceservice!="",label_serving_kserve_io_inferenceservice=~"$model"}, "model_name", "$1", "label_serving_kserve_io_inferenceservice", "(.+)") or label_replace(kube_pod_labels{namespace=~"$namespace",label_app_kubernetes_io_part_of="llminferenceservice",label_app_kubernetes_io_name=~"$model",label_app_kubernetes_io_component!~".*router-scheduler"}, "model_name", "$1", "label_app_kubernetes_io_name", "(.+)")) * on (namespace, pod) group_left () (max by (namespace, pod) (kube_pod_status_phase{phase=~"Pending|Running"}) == 1)))
    ```
  - (요청 {{model_name}} ({{namespace}}))
    ```promql
    sum by (namespace, model_name) (kube_pod_container_resource_requests{resource="cpu"} * on (namespace, pod) group_left (model_name) group by (namespace, pod, model_name) ((label_replace(kube_pod_labels{namespace=~"$namespace",label_serving_kserve_io_inferenceservice!="",label_serving_kserve_io_inferenceservice=~"$model"}, "model_name", "$1", "label_serving_kserve_io_inferenceservice", "(.+)") or label_replace(kube_pod_labels{namespace=~"$namespace",label_app_kubernetes_io_part_of="llminferenceservice",label_app_kubernetes_io_name=~"$model",label_app_kubernetes_io_component!~".*router-scheduler"}, "model_name", "$1", "label_app_kubernetes_io_name", "(.+)")) * on (namespace, pod) group_left () (max by (namespace, pod) (kube_pod_status_phase{phase=~"Pending|Running"}) == 1)))
    ```
- **모델별 메모리 사용량 (working set)** — container_memory_working_set_bytes 합. 요청량을 함께 표시
  - ({{model_name}} ({{namespace}}))
    ```promql
    sum by (namespace, model_name) (container_memory_working_set_bytes{container!="",container!="POD"} * on (namespace, pod) group_left (model_name) group by (namespace, pod, model_name) ((label_replace(kube_pod_labels{namespace=~"$namespace",label_serving_kserve_io_inferenceservice!="",label_serving_kserve_io_inferenceservice=~"$model"}, "model_name", "$1", "label_serving_kserve_io_inferenceservice", "(.+)") or label_replace(kube_pod_labels{namespace=~"$namespace",label_app_kubernetes_io_part_of="llminferenceservice",label_app_kubernetes_io_name=~"$model",label_app_kubernetes_io_component!~".*router-scheduler"}, "model_name", "$1", "label_app_kubernetes_io_name", "(.+)")) * on (namespace, pod) group_left () (max by (namespace, pod) (kube_pod_status_phase{phase=~"Pending|Running"}) == 1)))
    ```
  - (요청 {{model_name}} ({{namespace}}))
    ```promql
    sum by (namespace, model_name) (kube_pod_container_resource_requests{resource="memory"} * on (namespace, pod) group_left (model_name) group by (namespace, pod, model_name) ((label_replace(kube_pod_labels{namespace=~"$namespace",label_serving_kserve_io_inferenceservice!="",label_serving_kserve_io_inferenceservice=~"$model"}, "model_name", "$1", "label_serving_kserve_io_inferenceservice", "(.+)") or label_replace(kube_pod_labels{namespace=~"$namespace",label_app_kubernetes_io_part_of="llminferenceservice",label_app_kubernetes_io_name=~"$model",label_app_kubernetes_io_component!~".*router-scheduler"}, "model_name", "$1", "label_app_kubernetes_io_name", "(.+)")) * on (namespace, pod) group_left () (max by (namespace, pod) (kube_pod_status_phase{phase=~"Pending|Running"}) == 1)))
    ```

### 토큰 사용량
- **토큰 처리량 (tokens/s)** — 모델별 입력·출력 토큰 속도
  - (입력 {{model_name}} ({{namespace}}))
    ```promql
    sum by (namespace, model_name) (rate(vllm:prompt_tokens_total{namespace=~"$namespace",model_name=~"$model"}[$__rate_interval]))
    ```
  - (출력 {{model_name}} ({{namespace}}))
    ```promql
    sum by (namespace, model_name) (rate(vllm:generation_tokens_total{namespace=~"$namespace",model_name=~"$model"}[$__rate_interval]))
    ```
- **시간당 토큰 (입력+출력)** — 모델별 1시간 누적
  - ({{model_name}} ({{namespace}}))
    ```promql
    sum by (namespace, model_name) (increase(vllm:prompt_tokens_total{namespace=~"$namespace",model_name=~"$model"}[1h]) + increase(vllm:generation_tokens_total{namespace=~"$namespace",model_name=~"$model"}[1h]))
    ```
- **요청률 (req/s)** — 모델별 끝난 요청/초
  - ({{model_name}} ({{namespace}}))
    ```promql
    sum by (namespace, model_name) (rate(vllm:request_success_total{namespace=~"$namespace",model_name=~"$model"}[$__rate_interval]))
    ```

### 성능
- **TTFT (P50 / P90 / P99)** — 첫 토큰 응답시간. 빨간 선 = 알림 기준 2s
  - (P50 {{model_name}} ({{namespace}}))
    ```promql
    histogram_quantile(0.5, sum by (le, namespace, model_name) (rate(vllm:time_to_first_token_seconds_bucket{namespace=~"$namespace",model_name=~"$model"}[$__rate_interval])))
    ```
  - (P90 {{model_name}} ({{namespace}}))
    ```promql
    histogram_quantile(0.9, sum by (le, namespace, model_name) (rate(vllm:time_to_first_token_seconds_bucket{namespace=~"$namespace",model_name=~"$model"}[$__rate_interval])))
    ```
  - (P99 {{model_name}} ({{namespace}}))
    ```promql
    histogram_quantile(0.99, sum by (le, namespace, model_name) (rate(vllm:time_to_first_token_seconds_bucket{namespace=~"$namespace",model_name=~"$model"}[$__rate_interval])))
    ```
- **E2E 응답시간 P90** — 요청 접수 ~ 마지막 토큰
  - ({{model_name}} ({{namespace}}))
    ```promql
    histogram_quantile(0.9, sum by (le, namespace, model_name) (rate(vllm:e2e_request_latency_seconds_bucket{namespace=~"$namespace",model_name=~"$model"}[$__rate_interval])))
    ```
- **토큰 간 지연 P90 (ITL)** — 출력 토큰 간격 = 체감 생성 속도
  - ({{model_name}} ({{namespace}}))
    ```promql
    histogram_quantile(0.9, sum by (le, namespace, model_name) (rate(vllm:inter_token_latency_seconds_bucket{namespace=~"$namespace",model_name=~"$model"}[$__rate_interval])))
    ```
- **대기 시간 P90** — 스케줄러 큐에서 기다린 시간
  - ({{model_name}} ({{namespace}}))
    ```promql
    histogram_quantile(0.9, sum by (le, namespace, model_name) (rate(vllm:request_queue_time_seconds_bucket{namespace=~"$namespace",model_name=~"$model"}[$__rate_interval])))
    ```
- **Prefill / Decode 시간 P90** — 입력 처리(prefill)와 출력 생성(decode) 구간
  - (prefill {{model_name}} ({{namespace}}))
    ```promql
    histogram_quantile(0.9, sum by (le, namespace, model_name) (rate(vllm:request_prefill_time_seconds_bucket{namespace=~"$namespace",model_name=~"$model"}[$__rate_interval])))
    ```
  - (decode {{model_name}} ({{namespace}}))
    ```promql
    histogram_quantile(0.9, sum by (le, namespace, model_name) (rate(vllm:request_decode_time_seconds_bucket{namespace=~"$namespace",model_name=~"$model"}[$__rate_interval])))
    ```
- **종료 사유별 요청 (req/s)** — stop/length = 정상, abort = 클라이언트 취소, error = 오류
  - ({{finished_reason}})
    ```promql
    sum by (finished_reason) (rate(vllm:request_success_total{namespace=~"$namespace",model_name=~"$model"}[$__rate_interval]))
    ```

### 변수
- `namespace` (프로젝트): `label_values(vllm:num_requests_running, namespace)`
- `model` (모델): `label_values(vllm:num_requests_running{namespace=~"$namespace"}, model_name)`
