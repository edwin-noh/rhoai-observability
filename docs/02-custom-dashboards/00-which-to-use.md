# 2-0. Perses 와 Grafana 중 무엇을 쓸까

둘 다 Prometheus 에 PromQL 로 질의해 패널을 그린다. 쿼리는 그대로 옮길 수 있다. 차이는 **지원 여부, 정의 형식, 권한 모델**이다.

| | Perses | Grafana |
|---|---|---|
| OpenShift 에서의 위치 | Cluster Observability Operator(COO) `UIPlugin monitoring` → 콘솔 **Observe → Dashboards (Perses)** | OpenShift 에 포함되지 않음. 커뮤니티 Grafana Operator 로 직접 설치 |
| Red Hat 지원 | **GA (COO 1.5)** | **지원 아님** (*Managing and monitoring models* §2.7 은 예시로만 소개) |
| RHOAI 와의 관계 | RHOAI 기본 대시보드(Cluster/Models/Usage/llm-d)가 모두 Perses | llm-d 커뮤니티 대시보드 JSON 을 import 하는 예시만 있음 (*llm-d* §17.7) |
| 대시보드 정의 | Kubernetes CR `PersesDashboard` (YAML) | Grafana JSON (ConfigMap + `GrafanaDashboard` CR, 또는 UI import) |
| 데이터 소스 | CR `PersesDatasource` (프로젝트 단위), `PersesGlobalDatasource` | CR `GrafanaDatasource` |
| 접근 권한 | OpenShift RBAC (`persesdashboard-viewer-role` 등). 프로젝트를 볼 수 있는 사람만 본다 | Grafana 자체 사용자·폴더 권한 (테스트 클러스터는 OpenShift OAuth proxy 로 로그인) |
| 화면 | OpenShift 콘솔 안 | 별도 URL (Route) |
| 패널 종류 | 기본 패널 위주 (시계열, Stat, 표, 게이지 등) | 플러그인이 많다. heatmap, annotation, snapshot 등 |
| 시간 구간 표시 | 시간 범위 선택 | 시간 범위 + **annotation**(부하 테스트 구간 표시) |

## 권장
- **운영 표준은 Perses** 로 둔다. Red Hat 지원 대상이고, RHOAI 기본 대시보드와 같은 화면·같은 권한 모델을 쓴다.
- **Grafana 는 보조로 쓴다.**
  - 이미 Grafana 를 쓰는 조직
  - vLLM·DCGM·llm-d 가 공개한 상세 대시보드를 그대로 볼 때
  - annotation·snapshot 이 필요한 분석(부하 테스트 등, [4. 부하 테스트 데이터](../04-load-test-capture.md))
- **이 저장소의 커스텀 대시보드는 같은 정의로 두 형식을 함께 만든다**([3-1](../03-kbl-dashboards/01-apply.md)). 그래서 어느 쪽을 골라도 쿼리가 같다.

## 이어서 볼 문서
- [2-1. Perses 설치·구성](01-perses.md)
- [2-2. Grafana 설치·구성](02-grafana.md)
