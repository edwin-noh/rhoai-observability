# 1-3. 분산 트레이싱 활성화와 확인

## 구성
```
llm-d EPP(scheduler) ─┐
llm-d vLLM ───────────┼─ OTLP gRPC 4317 ─▶ data-science-collector (redhat-ods-monitoring) ─▶ TempoMonolithic (PV, 보존 2160h)
maas-api · Guardrails ┘                                                                         │
                                                       콘솔 Observe → Traces (COO UIPlugin DistributedTracing)
```

- **지원 수준**
  - llm-d 트레이싱: GA (*Release notes* §2.1)
  - RHOAI 관측성 스택(Collector + Tempo): TP (*Release notes* §3.6)
- **필요한 Operator**: COO, Tempo Operator, Red Hat build of OpenTelemetry

## 1. 트레이스 수집·저장 켜기 (DSCI)
근거: *Managing OpenShift AI* §12.1

```yaml
spec:
  monitoring:
    managementState: Managed
    traces:
      sampleRatio: '0.1'
      storage:
        backend: pv          # pv | s3 | gcs
        retention: 2160h
```

- **만들어지는 것**: `redhat-ods-monitoring` 에 `OpenTelemetryCollector data-science-collector`, `TempoMonolithic data-science-tempomonolithic`, `Instrumentation data-science-instrumentation`
- **받는 주소**: 실제 Service 이름은 `data-science-collector-collector` 다. 문서 §12.5 에 적힌 `data-science-collector` 는 Service 이름과 다르다.
  ```
  http://data-science-collector-collector.redhat-ods-monitoring.svc.cluster.local:4317   # gRPC (4318 = HTTP)
  ```

## 2. 꼭 필요한 추가 설정 (RHOAI 3.5 가 만들어 주지 않음)
Tempo 는 openshift 멀티테넌시 모드라 gateway 가 RBAC 를 검사한다. RHOAI 3.5 는 이 권한을 주지 않는다.

| 권한 | 대상 | 없으면 |
|---|---|---|
| `create` on `tempo.grafana.com/redhat-ods-monitoring` (resourceName `traces`) | SA `redhat-ods-monitoring/data-science-collector-collector` | collector 의 `otlp/tempo` exporter 가 `PermissionDenied` 로 span 을 모두 버린다 |
| `get` (같은 리소스) | 트레이스를 볼 그룹 (예 `rhods-admins`, `kbl-ai-ops`) | cluster-admin 만 조회할 수 있다 |

- **테스트 클러스터 반영 위치**: `openshift-cluster-gitops` 의 `components/operators/openshift-ai/instance-3.x/components/components-observability/traces-rbac.yaml`
- **조회 화면**: 같은 위치에 `UIPlugin distributed-tracing` 을 둔다(콘솔 Observe → Traces).

## 3. 워크로드에서 트레이스 보내기

| 컴포넌트 | 설정 | 근거 |
|---|---|---|
| **llm-d** (EPP + vLLM) | `LLMInferenceService.spec.tracing`: `exporter: otlp`, `exporterEndpoint: <위 주소>`, `sampler: parentbased_traceidratio`, `samplerArg` (운영 0.01~0.05) | *llm-d* §17.12.4 |
| maas-api | Deployment env `OTEL_EXPORTER_OTLP_ENDPOINT` | *MaaS* §1.18.1 |
| FMS Guardrails (deprecated) | `GuardrailsOrchestrator.spec.otelExporter` | *Guardrails* §3.6 |
| NeMo Guardrails | ConfigMap `tracing.enabled`, `span_format: opentelemetry` + `OTEL_*` env | *Guardrails* §1.2.8 |
| EvalHub | CR `otel` 필드 | *Evaluating AI systems* §2.26.4 |
| Gen AI playground | `OdhDashboardConfig genAiTracing: true` + MLflow (TP). 트레이스는 MLflow 에 저장 | *Gen AI playground* 10장 |
| raw ISVC (vLLM) | **3.5 문서에 없다** | — |

- **default-deny NetworkPolicy 를 쓰면**: 모델 namespace egress 에 collector 4317 을 연다.
  - 예: `rhoai-serving-gitops/ops/kbl-maas/35-netpol-egress.yaml`
- **llm-d 예시**: `rhoai-serving-gitops/ai/maas/qwen3-1-7b.yaml`. 테스트용으로 `samplerArg: "1.0"` 을 썼다.
- **반영 시 재시작**: `spec.tracing` 을 바꾸면 vLLM·EPP 파드가 다시 만들어진다.
  - GPU 가 빠듯하면 새 파드가 Pending 에 걸린다(테스트 클러스터에서 겪음).
  - 원인: replicas 1 + maxSurge 25% 이면 새 파드를 먼저 띄우려고 한다.

## 4. 확인 방법
```bash
# 1) 파드에 주입된 설정
oc get pod -n <ns> -l app.kubernetes.io/part-of=llminferenceservice -o yaml | grep -E 'OTEL_|otlp-traces-endpoint|--tracing'
# 2) collector 가 받고 보낸 span 수
oc exec -n redhat-ods-monitoring prometheus-data-science-monitoringstack-0 -c prometheus -- \
  curl -s http://data-science-collector-collector-monitoring:8888/metrics | grep -E 'otelcol_(receiver_accepted|exporter_sent|exporter_send_failed)_spans'
# 3) Tempo 검색 (port-forward + 토큰)
oc port-forward -n redhat-ods-monitoring svc/tempo-data-science-tempomonolithic-gateway 18080:8080 &
curl -sk -H "Authorization: Bearer $(oc whoami -t)" \
  "https://localhost:18080/api/traces/v1/redhat-ods-monitoring/tempo/api/search?tags=service.name%3Dinference-scheduler&limit=5"
```

- **콘솔에서 보기**: **Observe → Traces** 에서 `redhat-ods-monitoring / data-science-tempomonolithic` 와 tenant `redhat-ods-monitoring` 을 고른다.

## 5. 트레이스에 무엇이 있나 (테스트 클러스터 확인)

| 서비스 | span | 주요 속성 |
|---|---|---|
| `inference-scheduler` (EPP) | `gateway.request` → `run_scheduler_profile`, `filter_endpoints`, `pick_endpoints` | `gen_ai.request.model`, 선택된 엔드포인트·점수 |
| `inference-server-decode` (vLLM) | `llm_request` | `gen_ai.latency.time_to_first_token`, `.e2e`, `.time_in_queue`, `.time_in_model_prefill/decode`, `gen_ai.usage.prompt_tokens/completion_tokens`, `gen_ai.request.max_tokens/temperature/top_p` |

- **프롬프트·응답 본문과 사용자 식별자는 없다.** 감사 로그 용도로는 쓸 수 없다.
- **본문을 남기는 문서화된 방법**: NeMo Guardrails 의 `enable_content_capture: true` 뿐이다. 문서는 운영에서 false 를 권장한다.
- **Tempo 는 감사 저장소로 부적합하다**: 샘플링을 하고, 보존 기간이 있고, 변경·삭제를 막지 않는다.

## 6. MLflow 트레이스 (참고)
- **MLflow 는 GA 다.** 프로젝트 하나가 MLflow workspace 하나에 대응하고, RBAC 은 `SelfSubjectAccessReview` 로 검사한다 (*Working with MLflow*).
- **GenAI 앱 트레이스**(playground, agent)는 MLflow 에 저장된다.
- **Trace archival** 은 PostgreSQL 에 있는 span 본문을 S3 로 옮기는 CronJob 이다 (§6).
