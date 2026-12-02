# 1-1. OpenShift / RHOAI 관측성 기능과 지원 수준

기준: RHOAI Self-Managed 3.5, OCP 4.22.
- **RHOAI 근거**: 로컬 3.5 PDF
- **OCP·add-on Operator 근거**: GitHub `openshift/openshift-docs` 원본. docs.redhat.com 웹 페이지와는 대조하지 못했다(웹 미확인).

## 1. 구성 한눈에 보기

| 영역 | OpenShift 가 주는 것 (기반) | RHOAI 3.5 가 더하는 것 |
|---|---|---|
| 메트릭 | 플랫폼 모니터링, User Workload Monitoring(UWM) | 중앙 관측성 스택: DSCI `spec.monitoring` 으로 `redhat-ods-monitoring` 에 Prometheus·Alertmanager·Thanos 를 배포. llm-d·MaaS 의 ServiceMonitor/PodMonitor 자동 생성 |
| 대시보드 | 콘솔 Observe → Dashboards, COO Perses (Observe → Dashboards (Perses)) | RHOAI 콘솔 Observe & monitor → Dashboard: Cluster, Models, Usage, LLM Traffic/Performance/Utilization |
| 알림 | Alertmanager (플랫폼, UWM) | 관측성 스택의 기본 알림 (Operator 다운, crashloop 등) |
| 트레이싱 | Red Hat build of OpenTelemetry, Tempo Operator, COO `UIPlugin` DistributedTracing (Observe → Traces) | 관측성 스택의 OTel Collector + TempoMonolithic, llm-d `spec.tracing` |
| GenAI 실험·트레이스 | — | MLflow (실험 추적, GenAI 트레이스, trace archival) |
| 로깅 | OpenShift Logging 6.7 (`ClusterLogForwarder`, LokiStack) | Operator `devFlags.logLevel`, MaaS Loki showback. **OpenShift Logging 연동 절차는 RHOAI 문서에 없다** |

## 2. 지원 수준

| 기능 | 수준 | 근거 |
|---|---|---|
| UWM, 플랫폼 모니터링 | GA | OCP 4.22 Monitoring |
| **RHOAI 중앙 관측성 스택** (DSCI `spec.monitoring`: metrics, traces, 기본 알림) | **TP** | *Release notes* §3.6 "Centralized platform observability". *Managing OpenShift AI* 12장에는 TP 배너가 없지만 Release notes 를 따른다 |
| RHOAI 콘솔 Cluster / Models 대시보드 | TP | 위 관측성 스택 기능의 일부 (*Managing OpenShift AI* §12.2) |
| llm-d Perses 대시보드 (LLM Traffic / Performance / Utilization) | GA (New feature) | *Release notes* §2.1. 단, 데이터 소스는 TP 인 관측성 스택 Prometheus 다 |
| 관리자가 아닌 사용자의 Perses 대시보드 접근 | GA (Enhancement) | *Release notes* §2.2 |
| MaaS 사용량 대시보드 (Usage 탭) | TP | *Release notes* §3.4 |
| MaaS Loki 기반 showback, 사용자 범위 대시보드 | TP | *Release notes* §3.1 |
| llm-d 종단간 분산 트레이싱 | GA (New feature) | *Release notes* §2.1 |
| Gen AI Studio(playground) chat 메트릭·트레이싱 | TP | *Release notes* §3.1 |
| 메트릭 기반 오토스케일링 (KEDA) | TP | *Release notes* §3.6 |
| Workload Variant Autoscaler (llm-d) | TP | *Release notes* §3.4 |
| EvalHub OTLP 메트릭 내보내기 | TP | *Release notes* §3.1 |
| MLflow (Operator, workbench·pipeline 연동) | GA | *Release notes* §2 |
| MLflow trace archival | GA (Enhancement) | *Release notes* §2.2 |
| MLflow global prompt registry namespace | TP | *Release notes* §3.1, *Working with MLflow* §2.2.1 |
| TrustyAI bias / drift 메트릭 | Release notes 에 언급 없음 | *Monitoring your AI systems* |
| FMS Guardrails Orchestrator (메트릭·트레이스 포함) | Deprecated | *Release notes* §5.1 |
| COO Perses (`UIPlugin monitoring`) | GA (COO 1.5) | COO 1.5 release notes |
| COO DistributedTracing UIPlugin | 기능 표에 있음. GA/TP 명시 문장은 못 찾음 | COO 문서 |
| Red Hat build of OpenTelemetry 3.11, Tempo 3.11 | GA | 각 release notes. Jaeger 제품은 2025-11 지원 종료 |
| OpenShift Logging 6.7 | GA (별도 제품) | Logging 6.7 release notes |
| Grafana | **Red Hat 지원 아님** (커뮤니티 Operator) | *Managing and monitoring models* §2.7 은 예시로만 소개 |

## 3. 필요한 Operator

| 기능 | 필요한 Operator |
|---|---|
| RHOAI 관측성 스택 (메트릭) | Cluster Observability Operator (COO) |
| RHOAI 관측성 스택 (트레이스) | + Tempo Operator, Red Hat build of OpenTelemetry |
| GPU 메트릭 | NVIDIA GPU Operator (DCGM exporter) |
| MaaS 사용량 메트릭 | Red Hat Connectivity Link (Kuadrant: Limitador, Authorino) |
| 메트릭 기반 오토스케일링 | Custom Metrics Autoscaler (KEDA) |
| 로그 저장 | OpenShift Logging, Loki Operator |

## 4. 이어서 볼 문서
- [1-2. 메트릭 수집 활성화와 확인](02-enable-metrics.md)
- [1-3. 분산 트레이싱 활성화와 확인](03-enable-tracing.md)
- [1-4. 기본 대시보드와 대시보드에 없는 메트릭](04-builtin-dashboards-and-gaps.md)
