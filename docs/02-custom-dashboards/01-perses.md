# 2-1. Perses 설치·구성 (COO)

근거: COO 문서(`standalone-coo-docs-1-latest`: Perses dashboard architecture, RBAC). **COO 1.5 부터 GA** 다.

## 1. 구조
```
Cluster Observability Operator
├── Perses Operator (COO 와 함께 자동 설치)
│   └── PersesDashboard / PersesDatasource / PersesGlobalDatasource CR 을 모든 Perses 서버에 동기화
└── UIPlugin monitoring (perses.enabled: true)
    └── 콘솔용 Perses 서버 + 메뉴 Observe → Dashboards (Perses)
```

- **namespace 와 프로젝트**: namespace 하나가 Perses 프로젝트 하나다. 대시보드와 데이터 소스는 namespace 에 만든다.
- **RHOAI 의 Perses 는 별도다**: RHOAI 관측성 스택은 `redhat-ods-monitoring` 에 자기 Perses(`data-science-perses`)를 따로 둔다. 이것이 RHOAI 콘솔 탭을 그린다.

## 2. 설치
1. **COO 를 설치한다.** OperatorHub → Cluster Observability Operator, 채널 `stable`.
   - 버전은 1.5 이상이어야 한다. OCP 4.22 에서 COO 1.4 의 logging plugin 은 화면이 깨진다(OU-1395).
2. **콘솔 플러그인을 켠다.** `UIPlugin` 이름은 COO 가 `monitoring` 으로 고정한다.
   ```yaml
   apiVersion: observability.openshift.io/v1alpha1
   kind: UIPlugin
   metadata:
     name: monitoring
   spec:
     type: Monitoring
     monitoring:
       perses:
         enabled: true
   ```
   - 테스트 클러스터 반영 위치: `openshift-cluster-gitops` 의 `components/operators/openshift-ai/instance-3.x/components/components-observability/uiplugin-monitoring.yaml`
3. **확인한다.**
   ```bash
   oc get uiplugin monitoring
   oc get perses -n openshift-cluster-observability-operator     # perses (콘솔용)
   oc get pods -n openshift-cluster-observability-operator | grep -E 'perses|monitoring'
   ```
   - 콘솔을 새로고침하면 **Observe → Dashboards (Perses)** 메뉴가 생긴다.

## 3. 데이터 소스
데이터 소스는 대시보드와 같은 namespace 에 둔다. 우리 구성은 `common/perses/` 에 있다.

| 이름 | 주소 | 인증 | 용도 |
|---|---|---|---|
| `ocp-thanos-querier` | `https://thanos-querier.openshift-monitoring.svc:9091` | `client.kubernetesAuth.enable: true` (보는 사람 토큰) + service-ca 로 TLS 검증 | 플랫폼 + UWM 메트릭 |
| `rhoai-data-science-prometheus` | `http://thanos-querier-data-science-thanos-querier.redhat-ods-monitoring.svc.cluster.local:10902` | 없음 (클러스터 내부) | RHOAI 관측성 스택 메트릭 |

- **service-ca ConfigMap**: annotation `service.beta.openshift.io/inject-cabundle: "true"` 를 단 ConfigMap 을 만들면 OpenShift 가 인증서를 채운다.
- **9091 엔드포인트 권한**: 보는 사람에게 `cluster-monitoring-view` 가 필요하다. 프로젝트 단위로 열려면 tenancy 엔드포인트 9092 와 `namespace` 쿼리 파라미터를 쓴다(RHOAI 의 `cluster-prometheus-tenancy-datasource` 참고).
- **`kubernetesAuth` 는 아직 클러스터에서 확인하지 못했다.**
  - 패널이 비거나 403 이 나면 SA 토큰 방식으로 바꾼다. RHOAI 의 `cluster-prometheus-datasource` 는 SA 토큰 Secret 을 쓴다.
  - 확인 방법: 콘솔 Perses 서버 API 로 프록시 조회를 해 본다(아래 5장).

## 4. 대시보드
```yaml
apiVersion: perses.dev/v1alpha2
kind: PersesDashboard
metadata:
  name: my-dashboard
  namespace: kbl-observability
spec:
  config:
    display: {name: "내 대시보드"}
    duration: 6h
    variables: [...]          # PrometheusLabelValuesVariable
    panels:   {...}           # TimeSeriesChart, StatChart, Table ... + PrometheusTimeSeriesQuery
    layouts:  [...]           # Grid
```

- **패널 형식 예시**: RHOAI 기본 대시보드에서 가져와 본다.
  ```bash
  oc get persesdashboard.v1alpha2.perses.dev dashboard-1-model -n redhat-ods-monitoring -o yaml
  ```
- **Grafana 대시보드 가져오기**: 콘솔 Perses 의 import 기능이나 Perses CLI `percli migrate` 로 바꿀 수 있다. heatmap 처럼 대응 패널이 없는 것은 손으로 고친다.
- **이 저장소 방식**: `scripts/dashgen.py` 로 Python 정의에서 YAML 을 생성한다([3-1](../03-kbl-dashboards/01-apply.md)).
- **단위**: `decimal`, `percent`, `percent-decimal`, `seconds`, `milliseconds`, `bytes`, `requests/sec`, `bytes/sec` 등을 쓴다. 지원하지 않는 단위를 넣으면 화면에서 패널이 깨질 수 있다.

## 5. 권한과 확인
- **COO 가 만드는 ClusterRole**: `persesdashboard-viewer-role`, `persesdashboard-editor-role`, `persesdatasource-viewer-role`, `persesdatasource-editor-role`, `persesglobaldatasource-*`
  ```bash
  # 일반 사용자가 kbl-observability 대시보드를 보게 하기
  oc create rolebinding perses-viewers -n kbl-observability \
    --clusterrole=persesdashboard-viewer-role --group=<그룹>
  ```
- **동기화 상태 확인**: `oc get persesdashboard -n <ns> -o jsonpath='{.items[*].status.conditions}'` 의 결과가 `Available=True`, `Degraded=False` 이면 된다.
- **콘솔 Perses 서버에 실제로 들어갔는지 확인**
  ```bash
  T=$(oc whoami -t)
  oc exec -n openshift-cluster-observability-operator perses-0 -- \
    curl -sk -H "Authorization: Bearer $T" https://localhost:8080/api/v1/projects/<ns>/dashboards
  oc exec -n openshift-cluster-observability-operator perses-0 -- \
    curl -sk -H "Authorization: Bearer $T" \
    "https://localhost:8080/proxy/projects/<ns>/datasources/<데이터소스>/api/v1/query?query=up"
  ```
