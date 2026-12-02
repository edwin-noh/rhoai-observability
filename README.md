# observability

KB Life RHOAI 관측성 작업 공간: 모니터링, 트레이싱, 대시보드, 부하 테스트 지표. 기준 버전: RHOAI 3.5, OCP 4.22.

**문서는 [docs/README.md](docs/README.md) 에서 시작한다.**
1. OpenShift AI 모니터링 기능
2. 커스텀 대시보드(Perses / Grafana) 구성
3. KBL 대시보드
4. 부하 테스트 지표

## 폴더 구성

| 폴더 | 내용 |
|---|---|
| `docs/` | 모든 설명 문서 |
| `common/` | 대시보드 공통 리소스: Perses namespace·데이터 소스, Grafana 데이터 소스 |
| `01-model-serving-monitoring/` | "KBL 모델 서빙 모니터링" Perses·Grafana 매니페스트 (생성 파일) |
| `02-maas-usage-monitoring/` | "KBL MaaS 사용량" Perses·Grafana 매니페스트 (생성 파일) |
| `scripts/` | 대시보드 정의(`dash_*.py`), 생성기(`dashgen.py`), 쿼리 검증(`validate_queries.py`), 번들 빌드(`build_bundle.py`) |
| `bundle/kbl-observability/` | 고객사 반입 번들 (생성물). 설명: [docs/06-delivery-bundle.md](docs/06-delivery-bundle.md) |
| `bundle-src/` | 번들 고정 파일: 반입 README, 사전 점검 스크립트, 클러스터 설정 샘플 |
| `vendor/` | 공개 대시보드 원본 (vLLM, NVIDIA DCGM 4.8.4, llm-d)과 출처 `SOURCES.md` |
| `manifests/perses/` | 이전 대시보드 "KBL LLM 서비스 현황" (클러스터에 적용됨). 01 로 대체 예정 |

## 다른 저장소에 있는 관련 설정

| 무엇 | 위치 |
|---|---|
| RHOAI 관측성 스택(DSCI `spec.monitoring`), UIPlugin `distributed-tracing`·`monitoring`, Tempo 권한 | `openshift-cluster-gitops` 의 `components/operators/openshift-ai/instance-3.x/components/components-observability` |
| UWM 설정, Grafana Operator·instance, GPU Operator·DCGM 콘솔 대시보드 | `openshift-cluster-gitops` 의 `components/cluster-configs/user-workload-monitoring`, `components/operators/grafana-operator`, `components/operators/gpu-operator-certified` |
| 모델 namespace NetworkPolicy, llm-d `spec.tracing`, 알림 `kbl-llm-serving-alerts` | `rhoai-serving-gitops` 의 `ops/kbl-{maas,models}/`, `ai/maas/` |
| 부하 테스트(GuideLLM)와 대시보드 링크 | `eval/guidellm/` |
