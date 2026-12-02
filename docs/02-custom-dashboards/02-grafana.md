# 2-2. Grafana 설치·구성 (커뮤니티 Grafana Operator)

> **Grafana 는 Red Hat 지원 대상이 아니다.**
> - OpenShift 에 포함되지 않고, RHOAI 문서는 예시로만 소개한다(*Managing and monitoring models* §2.7, *llm-d* §17.7).
> - 운영 표준은 Perses 로 두고 Grafana 는 보조로 쓴다([2-0](00-which-to-use.md)).
>
> 아래는 테스트 클러스터 구성이다. `openshift-cluster-gitops` 의 `components/operators/grafana-operator` 를 Argo CD 가 관리한다.

## 1. 구조
```
grafana namespace
├── Grafana Operator v5 (community-operators, OperatorGroup = grafana 만)
├── Grafana CR "grafana" (label instance=grafana)
│   ├── grafana 컨테이너 (localhost:3000)
│   └── oauth-proxy 사이드카 (9091, OpenShift 로그인) ← Route grafana-route (reencrypt)
├── SA grafana-sa + ClusterRoleBinding cluster-monitoring-view, system:auth-delegator
├── GrafanaDatasource "prometheus" → OpenShift Thanos Querier (SA 토큰)
└── GrafanaDashboard → ConfigMap 의 JSON
```

## 2. 설치 순서
1. **Operator 를 설치한다.** namespace `grafana`, OperatorGroup `targetNamespaces: [grafana]`, Subscription 을 만든다.
   ```yaml
   spec: {channel: v5, name: grafana-operator, source: community-operators, sourceNamespace: openshift-marketplace}
   ```
   - 테스트 클러스터는 `installPlanApproval: Automatic` 이다. 운영은 `Manual` 을 권장한다.
2. **ServiceAccount 와 권한을 만든다.**
   - SA `grafana-sa`. annotation `serviceaccounts.openshift.io/oauth-redirectreference.primary` 가 Route `grafana-route` 를 가리킨다.
   - ClusterRoleBinding `cluster-monitoring-view`: Thanos Querier 를 조회하기 위한 권한이다.
   - ClusterRoleBinding `system:auth-delegator`: oauth-proxy 가 사용자 권한을 검사하기 위한 권한이다.
   - Secret `grafana-sa-token`(`type: kubernetes.io/service-account-token`): 데이터 소스에 넣을 토큰이다.
3. **CA ConfigMap 을 만든다.**
   - `openshift-service-ca`: annotation `service.beta.openshift.io/inject-cabundle: "true"` (Thanos TLS 검증용)
   - `ocp-injected-certs`: label `config.openshift.io/inject-trusted-cabundle: "true"`
4. **`Grafana` CR 을 만든다.**
   - 핵심: oauth-proxy 사이드카(`ose-oauth-proxy-rhel9`, `-provider=openshift`, `-openshift-sar={"resource":"namespaces","verb":"get"}`)
   - Service 9091(https, serving cert `grafana-tls`), Route reencrypt
   - 세션 시크릿 `grafana-proxy` 는 SealedSecret 으로 둔다.
   - 결과: OpenShift 계정으로 로그인하고, namespace 를 조회할 수 있는 사용자만 들어온다.
5. **데이터 소스를 만든다.**
   ```yaml
   apiVersion: grafana.integreatly.org/v1beta1
   kind: GrafanaDatasource
   metadata: {name: prometheus, namespace: grafana}
   spec:
     instanceSelector: {matchLabels: {instance: grafana}}
     valuesFrom:
       - targetPath: secureJsonData.httpHeaderValue1
         valueFrom: {secretKeyRef: {name: grafana-sa-token, key: token}}
       - targetPath: secureJsonData.tlsCACert
         valueFrom: {configMapKeyRef: {name: openshift-service-ca, key: service-ca.crt}}
     datasource:
       name: Prometheus
       uid: prometheus
       type: prometheus
       access: proxy
       url: https://thanos-querier.openshift-monitoring.svc.cluster.local:9091
       jsonData: {httpHeaderName1: Authorization, tlsAuthWithCACert: true, timeInterval: 30s}
       secureJsonData: {httpHeaderValue1: "Bearer ${token}", tlsCACert: "${service-ca.crt}"}
   ```
   - **RHOAI 관측성 스택 Prometheus 를 추가할 때**: 인증 없는 내부 주소 `http://thanos-querier-data-science-thanos-querier.redhat-ods-monitoring.svc.cluster.local:10902` 로 하나 더 만든다(`common/grafana/datasource-rhoai-prometheus.yaml`, uid `rhoai-prometheus`).
6. **대시보드를 만든다.** JSON 을 ConfigMap 에 넣고 `GrafanaDashboard` 가 참조한다.
   ```yaml
   apiVersion: grafana.integreatly.org/v1beta1
   kind: GrafanaDashboard
   metadata: {name: vllm, namespace: grafana}
   spec:
     instanceSelector: {matchLabels: {instance: grafana}}
     folder: AI Serving
     configMapRef: {name: grafana-dashboard-vllm, key: vllm.json}
   ```
   - Grafana UI 에서 JSON 을 import 해도 된다. 다만 Operator 가 관리하지 않으므로 Grafana 파드를 다시 만들면 사라질 수 있다.

## 3. 확인
```bash
oc get grafana,grafanadatasource,grafanadashboard -n grafana    # STAGE complete / success
oc get route grafana-route -n grafana -o jsonpath='{.spec.host}'
```
- 브라우저에서 Route 로 들어가 OpenShift 로그인 → **Connections → Data sources → Prometheus → Test** 를 누른다.

## 4. 공개 대시보드를 가져올 때 주의
- **vLLM**: vLLM 저장소의 Grafana 예시 JSON 을 쓴다. 테스트 클러스터의 `vllm` 대시보드가 이것이다.
  - 데이터 소스가 UWM 이라 `namespace` 라벨을 쓰고, 이력은 UWM 보존 기간(기본 24h)까지만 볼 수 있다.
- **DCGM**: NVIDIA `dcgm-exporter` 저장소의 `grafana/dcgm-exporter-dashboard.json` 을 쓴다.
  - **반드시 설치된 exporter 버전의 태그를 쓴다.** `main` 은 4.9.0 부터 메트릭 이름이 바뀌어(`DCGM_FI_DEV_GPU_TEMP_CELSIUS` 등) 4.8.x exporter 에서는 빈 대시보드가 된다(테스트 클러스터에서 겪음).
- **llm-d**: *llm-d* §17.7 의 커뮤니티 Grafana JSON 을 import 한다(vLLM Overview, Failure and Saturation, Diagnostic Drill-Down 등).
