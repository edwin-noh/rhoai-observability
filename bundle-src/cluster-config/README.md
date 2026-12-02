# cluster-config: 클러스터 설정 샘플 (선택, cluster-admin)

대시보드가 제대로 보이려면 필요한 클러스터 설정의 **샘플**이다. 고객 클러스터의 기존 설정을 덮어쓸 수 있으므로 **바로 `oc apply` 하지 말고**, 내용을 검토해 기존 GitOps 나 설정에 반영한다.

| 파일 | 무엇 | 언제 필요 | 근거 |
|---|---|---|---|
| `10-user-workload-monitoring.yaml` | UWM 활성화, UWM Prometheus 보존 15d + PVC | 항상 (vLLM 이력 보존) | *Managing and monitoring models* §2.6.1 |
| `20-dsci-monitoring.yaml` | RHOAI 관측성 스택 (DSCI `spec.monitoring`, TP) | MaaS 사용량 대시보드, RHOAI 콘솔 대시보드 | *Managing OpenShift AI* §12.1 |
| `30-uiplugin-monitoring.yaml` | 콘솔 Observe → Dashboards (Perses) | Perses 대시보드 | COO 1.5 (GA) |
| `31-uiplugin-distributed-tracing.yaml` | 콘솔 Observe → Traces | 트레이스를 볼 때 | COO |
| `40-tempo-traces-rbac.yaml` | RHOAI collector 의 Tempo 쓰기 권한, 조회 그룹 권한 | DSCI traces 를 켤 때 (없으면 span 이 버려진다) | docs/05-known-issues.md 5-4 |
| `41-collector-secrets-rbac.yaml` | RHOAI collector target allocator 의 Secret 조회 권한 | llm-d EPP ServiceMonitor 를 RHOAI collector 가 건너뛰지 않게 할 때 | docs/05-known-issues.md 5-1 (이것만으로 EPP 수집이 되지는 않는다) |
| `50-gpu-operator-dcgm-pin.yaml` | GPU Operator 구독 Manual, dcgm-exporter 4.8.x 고정 | RHOAI 기본 대시보드 GPU 패널을 지킬 때 | docs/03-kbl-dashboards/04-dgx-b300-dcgm.md |
| `60-model-namespace-networkpolicy.yaml` | 모델 namespace default-deny 에서 메트릭 수집·트레이스 전송 허용 | 모델 namespace 에 default-deny 가 있을 때 | docs/05-known-issues.md 5-5 |

`<…>` 로 표시한 값(스토리지 클래스, 그룹, namespace)은 고객 환경에 맞게 바꾼다.
