# 6. 고객사 반입 번들

고객사(폐쇄망) 클러스터에 대시보드와 관련 설정을 적용하기 위한 반입 번들을 정리한다. 적용 절차 자체는 번들 안 `README.md` 에 있다.

## 1. 산출물
- 폴더: `observability/bundle/kbl-observability/`
- 압축본: `observability/bundle/kbl-observability-<날짜>.tar.gz` + `.sha256`
  - 2026-12-02 빌드: 파일 87개, 140K
- **반입할 컨테이너 이미지는 없다.** 모두 CR 과 ConfigMap 이라 `oc apply -k` 로만 적용한다.
- 고객 클러스터에 미리 있어야 하는 Operator:

| Operator | 카탈로그 | 필요 |
|---|---|---|
| Cluster Observability Operator 1.5 이상 | `redhat-operators` | Perses |
| Grafana Operator v5 | `community-operators` | Grafana (선택) |
| NVIDIA GPU Operator | `certified-operators` | GPU 패널 |
| Tempo Operator, Red Hat build of OpenTelemetry | `redhat-operators` | 트레이스 (선택) |

## 2. 번들 구성
```
kbl-observability/
├── README.md            # 반입·적용 가이드
├── VERSION, SHA256SUMS
├── check-prereqs.sh     # 대상 클러스터 사전 점검 (조회만)
├── perses/              # oc apply -k perses
│   ├── common/          #   namespace kbl-observability, 데이터 소스 2개
│   ├── kbl-model-serving/, kbl-maas-usage/
│   └── vendor-vllm/     #   vLLM 공식 Perses 대시보드 2개 (COO 용으로 감쌈)
├── grafana/             # oc apply -k grafana (KBL 2개 + RHOAI Prometheus 데이터 소스)
│   └── vendor/{vllm,nvidia-dcgm,llm-d}/   # 공개 Grafana 대시보드 10개, 하나씩 골라 적용
├── alerts/              # 모델 서빙 알림 (GitOps 로 관리하지 않을 때만)
├── cluster-config/      # 클러스터 설정 샘플 8개 (검토 후 반영, 바로 apply 금지)
├── tools/               # validate_queries.py (쿼리 검증)
├── docs/                # 이 문서 묶음 전체
└── vendor-src/          # 공개 대시보드 원본 + 출처·라이선스 (SOURCES.md, 모두 Apache-2.0)
```

## 3. 포함한 공개 대시보드

| 제공처 | Perses | Grafana | 원본 위치 |
|---|---|---|---|
| vLLM | Performance Statistics, Query Statistics | basic, Performance Statistics, Query Statistics | `vllm-project/vllm` 의 `examples/observability/` |
| NVIDIA DCGM | — | dcgm-exporter 대시보드 (4.8.4 태그) | `NVIDIA/dcgm-exporter` 의 `grafana/` |
| llm-d | — | vLLM Overview, Failure & Saturation, Diagnostic Drill-down, Performance KV cache, P/D Coordinator, Router | `llm-d/llm-d` 의 `guides/recipes/observability/grafana/dashboards/` |

- **Perses 용 공식 대시보드는 vLLM 만 있다.** NVIDIA 와 llm-d 는 Grafana 용만 있다.
  - llm-d 의 Perses 대시보드는 RHOAI 내장 탭(LLM Traffic/Performance/Utilization)으로 제공된다.
- **Perses 커뮤니티 저장소(`perses/community-mixins`)**: Kubernetes·Prometheus·Thanos·Tempo·Istio 대시보드는 있지만 vLLM·DCGM 은 없다.
- **출처 정보**: 받은 날짜, 커밋, sha256 은 `vendor/SOURCES.md` 에 있다.

## 4. 원본에서 바꾼 것
원본은 저장소 `vendor/` 와 번들 `vendor-src/` 에 수정하지 않은 상태로 둔다.

| 대상 | 바꾼 것 | 이유 |
|---|---|---|
| vLLM Perses 대시보드 | `apiVersion: perses.dev/v1alpha1` 과 namespace 추가, `spec.duration: 6h` 추가, 데이터 소스 이름 `accelerators-thanos-querier-datasource` → `ocp-thanos-querier` | 원본은 Perses 자체 형식이라 `apiVersion` 이 없어 COO 에 그대로 적용되지 않는다. v1alpha1 CRD 는 `duration` 이 필수다 |
| Grafana 공개 JSON | `__inputs` 제거, `${DS_PROMETHEUS}` → 데이터 소스 uid `prometheus` | Grafana Operator 로 올릴 때 데이터 소스를 확실히 연결하기 위해 |
| NVIDIA DCGM | `main` 이 아니라 **4.8.4 태그** 사용 | `main` 은 dcgm-exporter 4.9 메트릭 이름이라 4.8.x exporter 에서 빈다 ([3-4](03-kbl-dashboards/04-dgx-b300-dcgm.md)) |

## 5. 번들 만들기
```bash
cd observability
python3 scripts/build_bundle.py --tar                              # 기본: Grafana 데이터 소스 uid "prometheus"
python3 scripts/build_bundle.py --grafana-ds-uid <uid> --tar       # 고객 Grafana uid 가 다를 때
```

| 입력 | 내용 |
|---|---|
| `bundle-src/` | 번들 README, `check-prereqs.sh`, `cluster-config/` 샘플 (직접 작성한 고정 파일) |
| `common/`, `01-…/`, `02-…/` | KBL 대시보드 (생성 파일) |
| `vendor/` | 공개 대시보드 원본 |
| `../rhoai-serving-gitops/ops/kbl-{maas,models}/60-prometheusrule-llm-serving.yaml` | 알림 규칙 (빌드할 때 복사) |
| `docs/`, `scripts/` | 문서, 쿼리 검증 도구 |

- 표준 라이브러리만 쓴다.
- 빌드할 때마다 `bundle/kbl-observability/` 를 지우고 새로 만든다. 번들 안 파일을 직접 고치지 않는다.
- **공개 대시보드를 갱신하려면**: 원본 URL 에서 다시 받아 `vendor/` 에 두고 `SOURCES.md` 를 고친 뒤 다시 빌드한다.

## 6. 적용할 때 고객 환경에 맞출 값

| 항목 | 기본값 | 바꾸는 곳 |
|---|---|---|
| Perses 대시보드 namespace | `kbl-observability` | `perses/**` 의 `namespace:` |
| Perses 를 볼 사용자 | cluster-admin | `persesdashboard-viewer-role` RoleBinding. 01 대시보드는 `cluster-monitoring-view` 도 필요 |
| Grafana namespace / instance 라벨 | `grafana` / `instance=grafana` | `grafana/**` |
| Grafana Thanos 데이터 소스 uid | `prometheus` | KBL JSON 은 `"uid"`, 공개 대시보드는 `--grafana-ds-uid` 로 다시 빌드 |
| 알림 대상 namespace, 임계값 | `kbl-maas`, `kbl-models` / TTFT 2s 등 | `alerts/*.yaml` |
| GPU Operator 미러 레지스트리 | `nvcr.io/nvidia/k8s` | `cluster-config/50-gpu-operator-dcgm-pin.yaml` |

- **테스트 클러스터에 적용할 때**: vLLM basic(uid `b281712d-…`)과 NVIDIA DCGM(`Oxed_c6Wz`) Grafana 대시보드가 이미 있어 uid 가 충돌한다. `grafana/vendor/vllm` 의 `vendor-vllm-basic` 과 `grafana/vendor/nvidia-dcgm` 은 빼고 적용한다.

## 7. 검증 상태 (2026-12-02)

| 확인 | 결과 |
|---|---|
| 파일 무결성 (`shasum -a 256 -c SHA256SUMS`) | 87개 모두 OK |
| kustomize 빌드 (`perses`, `grafana`, `grafana/vendor`, `alerts`) | 모두 성공. Perses: PersesDashboard 4, PersesDatasource 2. Grafana: 대시보드 12, 데이터 소스 1. PrometheusRule 2 |
| KBL 대시보드 쿼리 (`validate_queries.py`) | 모델 서빙 59, MaaS 24 모두 오류 없음 (2026-12-01, 테스트 클러스터) |
| **서버 검증 (dry-run)** | **미완료.** kubeconfig 토큰이 무효라 401. 특히 감싼 vLLM Perses CR 이 CRD 스키마를 통과하는지 다시 로그인한 뒤 확인해야 한다 |
| 공개 대시보드 화면 | 확인하지 않음 (쿼리가 테스트 클러스터 라벨과 맞는지는 적용 후 확인) |
