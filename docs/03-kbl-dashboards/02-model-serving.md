# 3-2. KBL 모델 서빙 모니터링 (요구사항 1)

raw(KServe RawDeployment)와 MaaS(llm-d `LLMInferenceService`) 모델의 **모델별** 리소스, 토큰, 성능을 본다. 운영의 다중 GPU·다중 노드·MIG 환경을 기준으로 설계했다. DGX B300 관련 내용은 [3-4](04-dgx-b300-dcgm.md) 에 있다.

## 1. 데이터
- **데이터 소스**: OpenShift Thanos Querier. 다음 메트릭이 원래 라벨(`namespace`, `pod`)로 한 곳에 있다.
  - vLLM: UWM
  - DCGM, cAdvisor, kube-state-metrics: 플랫폼 Prometheus
- **보존 기간**: vLLM 이력은 UWM 보존 기간(기본 24h)을 따른다. 권장 15d + PVC 는 [1-2](../01-rhoai-monitoring/02-enable-metrics.md) 를 본다.
- **RHOAI 관측성 스택 Prometheus(90d)를 쓰지 않은 이유**: cAdvisor·kube-state-metrics 가 없어 CPU·메모리·GPU 할당을 볼 수 없고, 라벨이 `exported_*` 로 바뀐다.

## 2. 모델 단위로 묶는 방법
- **파드 ↔ 모델 매핑은 파드 라벨(`kube_pod_labels`)로 한다.**
  - raw: `serving.kserve.io/inferenceservice`
  - llm-d: `app.kubernetes.io/part-of=llminferenceservice` + `app.kubernetes.io/name`. EPP(`...router-scheduler`)는 뺀다.
  - 실행 중(Pending/Running) 파드만 센다.
  - vLLM 메트릭을 내지 않는 파드(llm-d 멀티노드 LWS 워커)도 포함된다.
- **CPU·메모리·GPU 할당**: `* on (namespace, pod) group_left (model_name) <매핑>` 으로 붙인다.
- **DCGM**: GPU 를 쓰는 파드가 `exported_namespace`/`exported_pod` 에 있다. `label_replace` 로 바꾼 뒤 붙인다.
- **이름 규칙 전제**: 모델 이름(ISVC / LLMInferenceService 이름)과 vLLM 의 `model_name`(서빙 이름)이 같아야 `$model` 변수 하나로 함께 걸러진다.
  - KB Life 매니페스트는 둘을 같게 둔다.

## 3. 패널

| 행 | 패널 |
|---|---|
| 요약 | 서빙 중인 모델, 모델 파드, 할당 GPU(전체 GPU), 할당 MIG 슬라이스, GPU 평균 사용률, 요청률, 토큰 처리량, TTFT P90 |
| 모델별 현황 | 표: 모델 × (파드, GPU, MIG, GPU 사용률, KV cache, CPU, 메모리, 실행 중 요청) |
| GPU 사용량 | 모델별·장치별 사용률, 모델별 메모리, 장치별 메모리 사용률, 노드별·모델별 할당(리소스별) |
| GPU 활용 상세 | 엔진 활성도(모델별, 장치·MIG별), Tensor core, 메모리 대역폭, NVLink — 데이터센터 GPU 필요 |
| GPU 상태 | 최근 XID 코드, row remap 실패, 온도, 전력 |
| llm-d 스케줄러 (EPP) | 준비된 엔드포인트, 풀 평균 대기열·KV cache(± 표준편차), 엔드포인트별 대기열 — llm-d 모델만. UWM 데이터 ([5-1](../05-known-issues.md)) |
| KV cache · 동시 처리 | KV cache(파드별, 90% 기준선), 실행·대기 요청, 선점 |
| CPU · 메모리 | 모델별 사용량·요청량 |
| 토큰 사용량 | 입력·출력 토큰/s, 시간당 토큰, 요청률 |
| 성능 | TTFT P50/P90/P99(2s 기준선), E2E·ITL·대기·prefill/decode P90, 종료 사유 |

- 변수: `프로젝트`(namespace), `모델`(model_name). 여러 개를 고를 수 있고 기본값은 전체다.
- PromQL 전체 목록: [promql-model-serving.md](promql-model-serving.md) (생성 파일)

## 4. 다중 GPU 구성별 해석

| 구성 | 보이는 것 | 주의 |
|---|---|---|
| 파드 1개 = GPU 1장 | 모델별 사용률·메모리 정확 | — |
| 텐서 병렬(TP=N) | 모델별 사용률 = N장 평균, 메모리 = N장 합. 장치별 패널에 N줄 | — |
| 복제본 여러 개 | 모델 아래 평균·합 | 불균형은 장치별·파드별 KV cache 패널로 본다 |
| 다중 노드 | 장치별 레전드에 노드·GPU 번호 | 노드별 할당 패널로 남은 GPU 를 본다 |
| llm-d P/D 분리 | prefill+decode 합산 | 역할별로 보려면 `llm_isvc_role` 로 `by` 를 추가한다 |
| llm-d 멀티노드(LWS) | 워커 GPU·CPU·메모리도 모델에 합산. KV cache·성능은 리더 기준 | 워커 파드 라벨은 3.5 문서 미확인. `kube_pod_labels` 로 확인한다 |
| **time-slicing** (테스트 클러스터) | DCGM 이 GPU 를 파드 하나에만 매핑 → 모델별 GPU 사용률은 한 모델에만 잡힘. allocatable 이 복제 수만큼 늘어남 | 장치별 패널과 KV cache·토큰 처리량을 부하 지표로 쓴다 |
| **MIG** | 엔진 활성도 패널이 인스턴스별 사용률. 할당은 전체 GPU 와 MIG 슬라이스를 따로 센다 | `GPU_UTIL` 은 MIG 에서 나오지 않는다 |

- **GPU 메모리 해석**: vLLM 은 `--gpu-memory-utilization` 만큼 미리 잡으므로 FB_USED 는 거의 고정이다. 실제 여유는 KV cache 사용률로 본다.

## 5. 알림 (함께 배포됨)
`rhoai-serving-gitops/ops/kbl-{maas,models}/60-prometheusrule-llm-serving.yaml` 의 `kbl-llm-serving-alerts` 다. UWM 이 평가하고 결과는 콘솔 Observe → Alerting 에 나온다.

| 알림 | 조건 |
|---|---|
| `KblLlmMetricsDown` | vLLM `/metrics` 수집 실패 5분 |
| `KblLlmTtftP90High` | TTFT P90 > 2s, 10분 |
| `KblLlmRequestErrorRateHigh` | `finished_reason=error` 비율 > 5%, 10분 |
| `KblLlmQueueBacklog` | 대기 요청 > 5, 5분 |
| `KblLlmKvCacheSaturated` | KV cache > 90%, 15분 |

- 이메일 연동(AlertmanagerConfig)은 아직 하지 않았다. 사내 SMTP 정보가 필요하다.

## 6. 테스트 클러스터 확인
- **2026-12-01**: 쿼리 59개 오류 0건(EPP 패널 추가). EPP 준비된 엔드포인트 1.
- **2026-11-18**: 쿼리 53개 오류 0건. raw `qwen3-1-7b` 기준: 모델 1, GPU 1, 메모리 3.9 GB, GPU 메모리 46%
- **비어 있는 패널: 프로파일링, NVLink, XID, row remap.** RTX 3060 은 이 필드를 내지 않는다.
