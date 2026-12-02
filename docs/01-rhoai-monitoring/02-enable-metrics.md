# 1-2. 메트릭 수집 활성화와 확인

RHOAI 모델 메트릭은 두 경로로 모인다. 둘은 같은 ServiceMonitor/PodMonitor 를 읽으므로 **둘 다 켜 두는 것을 권장**한다.

| 경로 | 무엇 | 보존 | 지원 | 누가 쓰나 |
|---|---|---|---|---|
| A. OpenShift **UWM** | `openshift-user-workload-monitoring` 의 Prometheus | 기본 24h (권장 15d) | GA | OpenShift 콘솔 Observe, 알림(PrometheusRule), KEDA, Grafana |
| B. RHOAI **관측성 스택** | `redhat-ods-monitoring` 의 Prometheus (COO `MonitoringStack`) | DSCI 설정 (예 90d) | TP | RHOAI 콘솔 Observe & monitor 대시보드 |

## A. User Workload Monitoring

```yaml
# openshift-monitoring/cluster-monitoring-config
data:
  config.yaml: |
    enableUserWorkload: true
---
# openshift-user-workload-monitoring/user-workload-monitoring-config  (권장)
data:
  config.yaml: |
    prometheus:
      retention: 15d                      # Managing and monitoring models §2.6.1 권장값
      volumeClaimTemplate:                # 없으면 emptyDir: 파드가 재시작되면 이력이 지워진다
        spec:
          storageClassName: <블록 스토리지>   # NFS 는 Prometheus TSDB 에 지원되지 않는다
          resources: {requests: {storage: 50Gi}}
```

- **테스트 클러스터 반영 위치**: `openshift-cluster-gitops` 의 `components/cluster-configs/user-workload-monitoring`
- **MaaS 와의 관계**: UWM 이 꺼져 있으면 MaaS 가 Degraded 상태가 된다 (*Govern LLM access with MaaS*).

## B. RHOAI 관측성 스택 (TP)
근거: *Managing OpenShift AI* §12.1 "Enable the observability stack"

1. **필요한 Operator 를 먼저 설치한다**: COO. 트레이스까지 쓰면 Tempo Operator 와 Red Hat build of OpenTelemetry 도 필요하다.
2. **DSCInitialization 에 `spec.monitoring` 을 설정한다.**
   ```yaml
   spec:
     monitoring:
       managementState: Managed
       namespace: redhat-ods-monitoring
       metrics:
         storage: {size: 50Gi, retention: 90d}    # metrics 를 Managed 로 두면 size·retention 이 필수다
       alerting: {}                                # 기본 알림 (선택)
       traces: {...}                               # 1-3 문서
   ```
3. **RHOAI 콘솔 대시보드를 켠다**: `OdhDashboardConfig.spec.dashboardConfig.observabilityDashboard: true`(기본 true)
4. **모델 namespace 에 default-deny NetworkPolicy 가 있으면 수집 허용을 연다.**
   - 허용 대상: `redhat-ods-monitoring` 의 OTel collector 파드
   - 이게 없으면 vLLM 메트릭이 이 Prometheus 에 들어오지 않아 llm-d 대시보드가 빈다(테스트 클러스터에서 실제로 겪음).
   - 예: `rhoai-serving-gitops/ops/kbl-maas/36-netpol-ingress.yaml`
5. **Operator 가 관리하지 않는 내 워크로드를 수집하려면** 파드에 라벨 `monitoring.opendatahub.io/scrape: 'true'` 를 붙인다 (§12.3).
6. **외부로 보낼 때**: `metrics.exporters[]` 에 `otlp` 또는 `prometheusremotewrite` 를 넣는다 (§12.4).

## 모델 메트릭 수집 (자동)

| 서빙 | 만들어지는 수집 리소스 | 메트릭 포트 |
|---|---|---|
| raw (KServe RawDeployment, vLLM) | ServiceMonitor `<isvc>-metrics` | 8080 |
| llm-d vLLM | PodMonitor `kserve-llm-isvc-vllm-engine`, `-default` | 8000 (https) |
| llm-d EPP (scheduler) | ServiceMonitor `kserve-llm-isvc-scheduler`, `-default` | 9090 |
| MaaS Limitador | PodMonitor `kuadrant-limitador-monitor` (`kuadrant` CR `spec.observability.enable: true`) | — |
| GPU | ServiceMonitor `nvidia-dcgm-exporter` (GPU Operator `ClusterPolicy.spec.dcgmExporter.serviceMonitor.enabled: true`) | 9400 |

- **llm-d vLLM 은 두 번 수집된다**: PodMonitor `kserve-llm-isvc-vllm-engine` 는 이름에 `kserve_` 접두사를 붙여 `kserve_vllm:*` 로 저장한다. `-default` 는 원래 이름(`vllm:*`)으로 저장한다.
- **라벨 차이**: RHOAI 관측성 스택 Prometheus 는 OTel collector 를 거치므로 원래 `namespace` 가 `exported_namespace` 로 바뀐다. `namespace` 는 `redhat-ods-monitoring` 으로 덮어써진다.

## 확인 방법

```bash
# 1) 관측성 스택 상태
oc get dsci -o jsonpath='{range .items[0].status.conditions[?(@.type=="MonitoringReady")]}{.status} {.message}{"\n"}{end}'
oc get pods -n redhat-ods-monitoring      # prometheus-…, alertmanager-…, thanos-querier-…, data-science-collector-…
# 2) 모델 수집 리소스
oc get servicemonitor,podmonitor -n <모델 namespace>
# 3) 수집 실패 (NetworkPolicy·인증 문제는 여기서 보인다)
oc logs -n redhat-ods-monitoring data-science-collector-collector-0 --since=5m | grep 'Failed to scrape'
oc logs -n redhat-ods-monitoring deploy/data-science-collector-targetallocator | grep -i 'skipping object'
# 4) 값 조회 (RHOAI Prometheus)
oc exec -n redhat-ods-monitoring prometheus-data-science-monitoringstack-0 -c prometheus -- \
  curl -sk https://localhost:9090/api/v1/query --data-urlencode 'query=count by (exported_namespace)(vllm:num_requests_running)'
```

- **UWM 쪽 값 확인**: OpenShift 콘솔 **Observe → Metrics** 에서 `vllm:num_requests_running` 을 조회한다.
- **RHOAI 콘솔 확인**: **Observe & monitor → Dashboard** 에 Cluster(관리자)와 Models 탭이 보이면 된다.

## 테스트 클러스터에서 겪은 문제
- **default-deny NetworkPolicy 가 collector 를 막았다**: llm-d 대시보드가 비었다. 이후 collector 파드만 허용하도록 고쳤다 (`rhoai-serving-gitops` `8f97261`).
- **llm-d EPP ServiceMonitor 를 target allocator 가 건너뛰었다**: 인증 Secret 을 읽을 권한이 없었다(`unable to get secret "kserve-metrics-reader-sa-secret"`).
  - `rhoai-serving-gitops` `a919404` 로 Secret 권한을 주자 건너뛰는 문제는 풀렸다.
  - 그 뒤 EPP 가 `HTTP 500`(`invalid bearer token`)을 돌려준다. collector 가 실제 토큰을 보내지 못하는 문제로 보이며 Red Hat 보고 대상이다([5-1](../05-known-issues.md)).
  - 그동안 EPP 메트릭은 UWM 에서 본다.
- **UWM·플랫폼 Prometheus 에 PVC 가 없다**: 테스트 클러스터라 emptyDir 이다.
