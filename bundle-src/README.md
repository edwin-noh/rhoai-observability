# kbl-observability 반입 번들

KB Life RHOAI 모델 서빙 관측성 대시보드와 관련 설정 샘플이다. 인터넷이 없는 고객 클러스터에서 `oc` 만으로 적용할 수 있게 필요한 파일을 모두 넣었다.

- 기준: RHOAI Self-Managed 3.5, OpenShift 4.22. 빌드 정보는 `VERSION` 에 있다.
- 상세 설명: [docs/README.md](docs/README.md)

## 1. 구성

| 폴더 | 내용 | 적용 |
|---|---|---|
| `check-prereqs.sh` | 대상 클러스터 사전 점검 (조회만 함) | 맨 먼저 실행 |
| `perses/` | **Perses (권장, Red Hat 지원)**: 공통(namespace `kbl-observability`, 데이터 소스 2개), KBL 대시보드 2개, vLLM 공식 대시보드 2개 | `oc apply -k perses` |
| `grafana/` | Grafana (선택, Red Hat 지원 아님): RHOAI Prometheus 데이터 소스, KBL 대시보드 2개 | `oc apply -k grafana` |
| `grafana/vendor/` | 공개 Grafana 대시보드: vLLM 3, NVIDIA DCGM(4.8.4) 1, llm-d 6 | 필요한 것만 `oc apply -k grafana/vendor/<이름>` |
| `alerts/` | 모델 서빙 알림 PrometheusRule (`kbl-maas`, `kbl-models`) | GitOps(`rhoai-serving-gitops`)로 관리하지 않을 때만 |
| `cluster-config/` | 클러스터 설정 **샘플** (UWM 보존, RHOAI 관측성 스택, UIPlugin, Tempo 권한, GPU Operator 고정, NetworkPolicy) | 검토 후 기존 설정에 반영 ([cluster-config/README.md](cluster-config/README.md)) |
| `tools/` | 대시보드 쿼리 검증 (`validate_queries.py`, Python 3 표준 라이브러리) | 적용 전후 확인 |
| `docs/` | 설명 문서 | — |
| `vendor-src/` | 공개 대시보드 원본과 출처·라이선스 (`SOURCES.md`, Apache-2.0) | 참고 |
| `SHA256SUMS` | 파일 무결성 목록 | 반입 직후 확인 |

**대시보드**

| 대시보드 | 형식 | 데이터 소스 | 내용 |
|---|---|---|---|
| KBL 모델 서빙 모니터링 (`kbl-model-serving`) | Perses + Grafana | OpenShift Thanos Querier | 모델별(raw + llm-d) GPU·KV cache·CPU·메모리, 토큰, TTFT/E2E/ITL, EPP, GPU 상태 |
| KBL MaaS 사용량 (`kbl-maas-usage`) | Perses + Grafana | RHOAI 관측성 스택 Prometheus | MaaS 사용자·그룹·구독별 토큰·요청·429, 모델 단위 성능 |
| vLLM Performance / Query Statistics | Perses + Grafana | OpenShift Thanos Querier | vLLM 공식 대시보드 |
| vLLM basic, NVIDIA DCGM, llm-d (vLLM Overview, Failure & Saturation, Diagnostic Drill-down, Performance KV cache, P/D Coordinator, Router) | Grafana | OpenShift Thanos Querier | 공개 대시보드 |

## 2. 반입
```bash
# 반출 쪽 (인터넷 환경, 이 저장소에서)
python3 scripts/build_bundle.py --tar     # bundle/kbl-observability-<날짜>.tar.gz + .sha256

# 반입 쪽
shasum -a 256 -c kbl-observability-<날짜>.tar.gz.sha256      # 또는 sha256sum -c
tar xzf kbl-observability-<날짜>.tar.gz && cd kbl-observability
shasum -a 256 -c SHA256SUMS | grep -v ': OK$' || echo "모든 파일 OK"
```

- **반입할 컨테이너 이미지는 없다.** 모두 Kubernetes 리소스(CR, ConfigMap)다.
- **다만 아래 Operator 는 고객 클러스터에 있어야 한다.** 폐쇄망이면 각 카탈로그를 미러링한다.

| Operator | 카탈로그 | 필요 |
|---|---|---|
| Cluster Observability Operator (1.5 이상) | `redhat-operators` | Perses |
| Grafana Operator v5 | `community-operators` | Grafana (선택) |
| NVIDIA GPU Operator | `certified-operators` | GPU 패널 |
| Tempo Operator, Red Hat build of OpenTelemetry | `redhat-operators` | 트레이스 (선택) |

## 3. 적용 순서
```bash
oc login ...                                 # cluster-admin 또는 해당 namespace 권한
./check-prereqs.sh                           # 0) 사전 점검. [없음] 항목은 cluster-config/ 와 docs 를 보고 준비

# 1) (선택) 클러스터 설정: cluster-config/README.md 를 보고 검토 후 반영. 바로 apply 하지 않는다

# 2) Perses (권장)
oc apply -k perses --dry-run=server          # 먼저 서버 검증
oc apply -k perses

# 3) Grafana (선택)
oc apply -k grafana --dry-run=server && oc apply -k grafana
oc apply -k grafana/vendor/vllm              # 공개 대시보드: 필요한 것만
oc apply -k grafana/vendor/nvidia-dcgm
oc apply -k grafana/vendor/llm-d

# 4) (선택) 알림: GitOps 로 관리하지 않을 때만
oc apply -k alerts
```

## 4. 환경에 맞게 바꿀 것

| 항목 | 기본값 | 바꾸는 곳 |
|---|---|---|
| Perses 대시보드 namespace | `kbl-observability` | `perses/**` 의 `namespace:`. 바꾸면 모든 파일에서 함께 바꾼다 |
| Perses 를 볼 사용자 | cluster-admin | `oc create rolebinding perses-viewers -n kbl-observability --clusterrole=persesdashboard-viewer-role --group=<그룹>`. 01 대시보드는 보는 사람에게 `cluster-monitoring-view` 도 필요하다 |
| Grafana namespace / instance 라벨 | `grafana` / `instance=grafana` | `grafana/**` 의 `namespace:`, `instanceSelector` |
| Grafana Thanos 데이터 소스 uid | `prometheus` | KBL JSON 의 `"uid": "prometheus"`, 공개 대시보드는 `python3 scripts/build_bundle.py --grafana-ds-uid <uid>` 로 다시 빌드 |
| 알림 대상 모델 namespace | `kbl-maas`, `kbl-models` | `alerts/*.yaml` 의 `namespace:`. 임계값(TTFT 2s, 오류율 5% 등)은 SLO 에 맞춘다 |
| GPU Operator 미러 레지스트리 | `nvcr.io/nvidia/k8s` | `cluster-config/50-gpu-operator-dcgm-pin.yaml` |

- **이미 같은 대시보드가 있는 클러스터**: 테스트 클러스터에는 vLLM basic(uid `b281712d-…`)과 DCGM(`Oxed_c6Wz`)이 이미 있다. 이 경우 `grafana/vendor/vllm/` 의 `vendor-vllm-basic` 과 `grafana/vendor/nvidia-dcgm/` 은 적용하지 않는다(uid 충돌).

## 5. 확인
```bash
oc get persesdatasource,persesdashboard -n kbl-observability
oc get persesdashboard -n kbl-observability -o custom-columns=NAME:.metadata.name,STATUS:.status.conditions[0].type,OK:.status.conditions[0].status
oc get grafanadashboard,grafanadatasource -n grafana
python3 tools/validate_queries.py dash_model_serving ocp           # 쿼리 검증 (조회만). 오류 0 이어야 한다
RANGE=24h python3 tools/validate_queries.py dash_maas_usage rhoai
```
- **Perses**: 콘솔 **Observe → Dashboards (Perses)** → 프로젝트 `kbl-observability`
- **Grafana**: Grafana Route → 폴더 **KBL Observability**, **Vendor - vLLM / NVIDIA / llm-d**
- **패널이 비면**: [docs/05-known-issues.md](docs/05-known-issues.md), [docs/03-kbl-dashboards/01-apply.md](docs/03-kbl-dashboards/01-apply.md) §4 를 본다.
  - 01 데이터 소스 `ocp-thanos-querier` 의 사용자 토큰 인증(`kubernetesAuth`)
  - UWM 보존 기간
  - 모델 namespace NetworkPolicy

## 6. 제거
```bash
oc delete -k grafana/vendor/llm-d -k grafana/vendor/nvidia-dcgm -k grafana/vendor/vllm --ignore-not-found
oc delete -k grafana --ignore-not-found
oc delete -k perses --ignore-not-found       # namespace kbl-observability 도 지워진다
oc delete -k alerts --ignore-not-found       # 적용했을 때만
```

## 7. 알아둘 제한
- **KBL MaaS 사용량 대시보드**는 RHOAI 관측성 스택(Technology Preview)이 필요하다.
- **llm-d EPP 메트릭**은 RHOAI 관측성 스택이 수집하지 못한다(Red Hat 보고 대상). KBL 대시보드는 UWM 의 EPP 메트릭을 쓴다([docs/05-known-issues.md](docs/05-known-issues.md) 5-1).
- **dcgm-exporter 4.9 이상(GPU Operator v26.7.3 이상)** 에서는 RHOAI 기본 대시보드와 NVIDIA DCGM 4.8.4 대시보드의 GPU 패널이 빈다. KBL 대시보드는 4.8/4.9 모두 지원한다.
- **vLLM 공식 Perses 대시보드**는 원본에 없는 `apiVersion`·`duration` 을 붙이고 데이터 소스 이름을 `ocp-thanos-querier` 로 바꿔 감쌌다. 원본은 `vendor-src/vllm/` 에 있다.
