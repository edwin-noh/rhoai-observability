# 3-1. KBL 대시보드 적용 방법

| 대시보드 | 요구사항 | 데이터 소스 | Perses | Grafana |
|---|---|---|---|---|
| KBL 모델 서빙 모니터링 | 모델별 GPU·KV cache·CPU·메모리, 토큰, 성능 (raw + MaaS) | OpenShift Thanos Querier | `kbl-observability/kbl-model-serving` | uid `kbl-model-serving` |
| KBL MaaS 사용량 | MaaS 사용자·그룹·구독별 사용량, 모델 단위 성능 | RHOAI 관측성 스택 Prometheus | `kbl-observability/kbl-maas-usage` | uid `kbl-maas-usage` |

상세: [3-2 모델 서빙](02-model-serving.md), [3-3 MaaS 사용량](03-maas-usage.md), [3-4 DGX B300 / dcgm-exporter](04-dgx-b300-dcgm.md)

## 1. 파일 구성
```
observability/
├── common/
│   ├── perses/    # namespace kbl-observability, service-ca ConfigMap, PersesDatasource 2개
│   └── grafana/   # GrafanaDatasource rhoai-prometheus (기존 Grafana 에 추가)
├── 01-model-serving-monitoring/{perses,grafana}/   # 생성 파일
├── 02-maas-usage-monitoring/{perses,grafana}/      # 생성 파일
└── scripts/
    ├── dash_model_serving.py, dash_maas_usage.py   # 패널·쿼리 정의 (여기만 고친다)
    ├── dashgen.py                                  # Perses YAML + Grafana JSON + PromQL 문서 생성
    └── validate_queries.py                         # 모든 쿼리를 실제 Prometheus 에 조회 (읽기만 함)
```

## 2. 적용 전 확인 (대상 클러스터)

| 확인 | 명령 | 필요한 대시보드 |
|---|---|---|
| COO 1.5+ 와 `UIPlugin monitoring`(Perses) | `oc get csv -A \| grep cluster-observability; oc get uiplugin monitoring` | Perses 전체 |
| Grafana Operator 와 instance `instance=grafana` | `oc get grafana -n grafana` | Grafana 전체 |
| UWM 활성화, DCGM exporter | `oc get pods -n openshift-user-workload-monitoring` | 모델 서빙 |
| RHOAI 관측성 스택 (DSCI `spec.monitoring`) | `oc get pods -n redhat-ods-monitoring` | MaaS 사용량 |
| 모델 namespace NetworkPolicy 가 수집 허용 | [1-2](../01-rhoai-monitoring/02-enable-metrics.md) | 둘 다 |

## 3. 적용
```bash
cd observability

# Perses
oc apply -k common/perses                       # 반드시 먼저 (namespace, 데이터 소스)
oc apply -k 01-model-serving-monitoring/perses
oc apply -k 02-maas-usage-monitoring/perses

# Grafana (기존 Grafana 의 데이터 소스 uid "prometheus" 를 함께 쓴다)
oc apply -k common/grafana
oc apply -k 01-model-serving-monitoring/grafana
oc apply -k 02-maas-usage-monitoring/grafana
```

- **하나만 쓰려면** Perses 나 Grafana 중 한쪽만 적용한다. 대시보드도 하나만 적용해도 된다.
- **Grafana JSON 은 UI 에서 직접 import 해도 된다**: `01-model-serving-monitoring/grafana/kbl-model-serving.json`. import 할 때 데이터 소스 uid 를 맞춘다.
- **관리자가 아닌 사용자에게 Perses 를 보여주려면**: `kbl-observability` 에 `persesdashboard-viewer-role` RoleBinding 을 만든다([2-1](../02-custom-dashboards/01-perses.md)).

## 4. 확인
```bash
oc get persesdatasource,persesdashboard -n kbl-observability
oc get persesdashboard kbl-model-serving -n kbl-observability \
  -o jsonpath='{range .status.conditions[*]}{.type}={.status} {.message}{"\n"}{end}'   # Available=True
oc get grafanadashboard,grafanadatasource -n grafana
```

- **Perses**: 콘솔 **Observe → Dashboards (Perses)** → 프로젝트 `kbl-observability`
- **Grafana**: `grafana-route` → 폴더 **KBL Observability**
- **모델 서빙 대시보드의 데이터 소스 확인**: `ocp-thanos-querier` 의 `kubernetesAuth` 는 적용 뒤 처음 확인하는 항목이다. 패널이 비면 [2-1 §3](../02-custom-dashboards/01-perses.md) 을 본다.

## 5. 대시보드를 고칠 때
```bash
vi scripts/dash_model_serving.py                          # 패널·쿼리 수정
python3 scripts/dash_model_serving.py                     # Perses YAML, Grafana JSON, docs/03-kbl-dashboards/promql-*.md 생성
python3 scripts/validate_queries.py dash_model_serving ocp           # 쿼리 검증 (MaaS: dash_maas_usage rhoai, RANGE=24h)
oc apply -k 01-model-serving-monitoring/perses && oc apply -k 01-model-serving-monitoring/grafana
```
- 생성된 YAML·JSON 은 직접 고치지 않는다. 다음에 생성하면 덮어써진다.

## 6. 적용 현황 (테스트 클러스터, 2026-11-18 기준)
- **적용됨**: COO `UIPlugin monitoring`, 이전 대시보드 `kbl-observability/kbl-llm-service`(`manifests/perses/`)
- **적용 안 됨**: 위 두 대시보드와 `common/*`. 파일과 dry-run 검증까지만 했다.
- **이전 대시보드 정리**: `kbl-llm-service` 는 "모델 서빙 모니터링"이 대체한다. 새 대시보드를 적용한 뒤 `oc delete persesdashboard kbl-llm-service -n kbl-observability` 와 `manifests/` 삭제를 검토한다.
- **부하 테스트 리포트 연동**: `eval/guidellm/targets.yaml` 의 리포트 링크가 Grafana uid `kbl-model-serving`, `kbl-maas-usage` 를 가리킨다. Grafana 쪽도 적용해야 링크가 열린다.
