# 3-4. DGX B300 적용과 dcgm-exporter 버전

## 1. 결론
- **같은 대시보드 파일을 그대로 쓴다.** 테스트용·B300용으로 나누지 않는다.
  - GPU 쿼리마다 dcgm-exporter 4.8 이름과 4.9 이름을 `or` 로 묶어 두었다.
  - 클러스터에 있는 쪽이 자동으로 쓰인다.
- **B300 플랫폼 지원**
  - NVIDIA GPU Operator 지원 목록에 DGX B300 / HGX B300 이 있고, RHCOS 4.18–4.22 를 지원한다.
  - RHOAI 3.5 문서에는 Blackwell 언급이 없다 → RHOAI·RHAIIS vLLM 이미지의 B300 지원은 Red Hat 에 확인한다(3.5 미확인).
- **주의할 것은 우리 대시보드가 아니라 RHOAI 기본 대시보드다.** 2장을 본다.

## 2. dcgm-exporter 4.9 의 이름 변경
- **변경 내용**: dcgm-exporter 4.9.0 이 기본 필드 이름을 바꿨고 단위도 일부 바꿨다. 출처는 dcgm-exporter 4.9.0 release notes(GitHub)다.
- **GPU Operator 버전별 포함 버전**: **v26.7.3(2026-11-17)부터 `4.7.0-4.9.0` 을 포함한다.** v26.7.2 는 `4.6.1-4.8.4` 다.

| 용도 | 4.8.x | 4.9.x | 우리 쿼리 |
|---|---|---|---|
| GPU 사용률 | `DCGM_FI_DEV_GPU_UTIL` (%) | `DCGM_FI_DEV_GPU_UTIL_RATIO` (0~1) | `(_RATIO or _UTIL / 100)` |
| GPU 메모리 | `DCGM_FI_DEV_FB_USED`, `_FB_FREE` (MiB) | `_FB_USED_BYTES`, `_FB_FREE_BYTES` | `(_BYTES or _FB_USED * 1048576)` |
| 전력 / 온도 | `DCGM_FI_DEV_POWER_USAGE` / `_GPU_TEMP` | `_BOARD_POWER_WATTS` / `_GPU_TEMP_CELSIUS` | `or` |
| 엔진 / Tensor / DRAM | `DCGM_FI_PROF_GR_ENGINE_ACTIVE` / `_PIPE_TENSOR_ACTIVE` / `_DRAM_ACTIVE` | `_GR_ENGINE_UTIL_RATIO` / `_TENSOR_UTIL_RATIO` / `_DRAM_UTIL_RATIO` | `or` |
| NVLink | `DCGM_FI_DEV_NVLINK_BANDWIDTH_TOTAL` (MB/s) | `_NVLINK_THROUGHPUT_BYTES_PER_SECOND` | `(… or _TOTAL * 1e6)` |
| XID / row remap | `_XID_ERRORS` / `_ROW_REMAP_FAILURE` | `_XID_ERROR` / `_ROW_REMAP_FAILED` | `or` |
| 드라이버 라벨 | `DCGM_FI_DRIVER_VERSION` | `DCGM_FI_SYSTEM_DRIVER_VERSION` | 쓰지 않음 |

- **확인 결과**: 4.9 이름만 남긴 쿼리와 4.8 이름만 남긴 쿼리를 각각 실행했고 모두 파싱·실행됐다(15개씩, 오류 0).
- **이름 대조**: 4.9 이름은 4.9.0 `etc/default-counters.csv` 와 맞췄다.

## 3. 4.9 로 올리면 깨지는 것 (우리 대시보드 밖)

| 대상 | 이유 | 영향 |
|---|---|---|
| **RHOAI 기본 대시보드 GPU 패널** (Cluster, Models, llm-d Utilization) | RHOAI collector 가 DCGM 메트릭을 **4.8 이름 기준으로** 바꿔 저장한다. 예: `DCGM_FI_DEV_GPU_UTIL` → `nvidia_gpu_utilization_ratio`, `accelerator_*` | 비어 있게 된다 |
| OpenShift 콘솔 "NVIDIA DCGM Exporter Dashboard" | `openshift-cluster-gitops` 에서 4.8.4 태그 JSON 으로 고정해 두었다 | 비어 있게 된다. exporter 를 올릴 때 태그도 함께 올린다 |
| `kbl-llm-serving-alerts` | vLLM 메트릭만 쓴다 | 영향 없음 |

## 4. 권장 운영 설정 (테스트 클러스터와 B300 모두)
1. **GPU Operator 구독을 `installPlanApproval: Manual` 로 둔다.** 테스트 클러스터는 지금 `stable` + `Automatic` 이라 v26.7.3 으로 저절로 올라갈 수 있다.
2. **RHOAI 가 4.9 이름을 지원하기 전까지 dcgm-exporter 를 4.8.x 로 고정한다.**
   ```yaml
   apiVersion: nvidia.com/v1
   kind: ClusterPolicy
   spec:
     dcgmExporter:
       enabled: true
       repository: nvcr.io/nvidia/k8s
       image: dcgm-exporter
       version: 4.6.1-4.8.4-distroless
       serviceMonitor: {enabled: true}
   ```
   - 고정한 버전이 B300 을 지원하는지는 NVIDIA 문서로 확인한다.
3. **반영 위치**: `openshift-cluster-gitops` 의 `components/operators/gpu-operator-certified`. 아직 반영하지 않았고 승인을 기다린다.

## 5. B300 클러스터 적용 체크리스트
1. **어떤 이름 세트가 나오는지 확인한다.**
   ```promql
   count by (__name__) ({__name__=~"DCGM_FI_.*"})
   ```
   - `_RATIO`/`_BYTES` 이름이 보이면 4.9 다.
2. **프로파일링 필드가 나오는지 확인한다.**
   ```promql
   count(DCGM_FI_PROF_GR_ENGINE_ACTIVE or DCGM_FI_PROF_GR_ENGINE_UTIL_RATIO)
   ```
   - 결과가 노드 수 × 8 (MIG 면 인스턴스 수)이어야 한다.
3. **쿼리 검증을 돌린다**: `python3 scripts/validate_queries.py dash_model_serving ocp` 에서 오류 0건이어야 한다.
   - 장치별 패널에 노드당 8줄이 나오는지 본다.
   - TP=8 모델이 8장 평균으로 나오는지 본다.
4. **llm-d 멀티노드를 쓰면 워커 파드가 매핑에 들어오는지 확인한다.**
   ```promql
   kube_pod_labels{label_app_kubernetes_io_part_of="llminferenceservice"}
   ```
   - 워커 파드에도 `label_app_kubernetes_io_name` 이 있어야 한다.
5. **Prometheus 용량을 잡는다**: DCGM 시계열은 대략 노드 × 8 GPU × 약 30 필드다(MIG 면 더 많다).
6. **활용도 판단 기준**: GPU_UTIL 보다 **엔진 활성도**를 주 지표로 본다. GPU_UTIL 은 커널이 돈 시간 비율이라 큰 GPU 에서 과대 표시된다.
