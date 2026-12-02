# 5. 알려진 문제 (테스트 클러스터에서 확인)

- **환경**: OCP 4.22, RHOAI 3.5.3 (`rhods-operator.3.5.3`), COO 1.5.5, Red Hat build of OpenTelemetry 0.158.0, Tempo Operator 0.22.0, GPU Operator 26.7.2
- **표시 방법**: 🔴 영향이 크다, 🟡 우회 가능, ✅ 우리 쪽에서 해결함

## 5-1. 🔴 RHOAI collector 가 llm-d EPP 메트릭을 수집하지 못한다 (HTTP 500) — Red Hat 보고 대상
**증상**
- `data-science-collector-collector-0` 로그가 30초마다 다음을 남긴다.
  ```
  Failed to scrape Prometheus endpoint ... "error": "server returned HTTP status 500 Internal Server Error"
  target: job="qwen3-1-7b-epp-service", instance="<EPP pod>:9090", namespace="kbl-maas"
  ```
- EPP(router-scheduler) 로그
  ```
  controller-runtime.metrics  "Authentication failed"  path=/metrics  error="[invalid bearer token, token lookup failed]"
  ```
  - controller-runtime 은 인증(TokenReview) 오류를 500 으로 돌려준다.
- **같은 ServiceMonitor 를 UWM 은 정상 수집한다**: `up{job="qwen3-1-7b-epp-service", prometheus="openshift-user-workload-monitoring/user-workload"} = 1`
- 인증에 쓰는 Secret `kserve-metrics-reader-sa-secret` 은 유효하다(SA `kserve-metrics-reader-sa` 의 UID 와 일치).

**원인 (가설, 확인 필요)**
- llm-d 가 만드는 ServiceMonitor `kserve-llm-isvc-scheduler(-default)` 는 Secret 토큰으로 인증한다(`authorization.credentials`).
- OTel target allocator 는 collector 와의 mTLS 가 꺼져 있으면, collector 에 넘기는 수집 설정(`/scrape_configs`)에서 **인증 값을 `<secret>` 으로 가린다.**
- collector 는 그 문자열을 그대로 Bearer 토큰으로 보내고, EPP 의 TokenReview 가 실패한다.
- 확인 명령. 토큰 값은 출력하지 않고 가려졌는지만 보여준다.
  ```bash
  oc get --raw "/api/v1/namespaces/redhat-ods-monitoring/services/data-science-collector-targetallocator:80/proxy/scrape_configs" \
   | python3 -c 'import json,sys; d=json.load(sys.stdin); [print(k, "masked" if (v.get("authorization") or {}).get("credentials")=="<secret>" else "other") for k,v in d.items() if "scheduler" in k]'
  ```

**경과**
1. 처음에는 target allocator 가 Secret 을 읽을 권한이 없어서 ServiceMonitor 를 아예 건너뛰었다(`InvalidConfiguration`, `unable to get secret`).
2. `rhoai-serving-gitops` `a919404` 에서 Role `rhoai-monitoring-scrape-credentials`(그 Secret 하나만 get)를 추가했다. 건너뛰는 문제는 풀렸고, 지금의 500 이 드러났다.

**영향**
- RHOAI 관측성 스택 Prometheus 에 `llm_d_epp_*`, `inference_*` 가 없다.
- 그래서 RHOAI 콘솔 **LLM Traffic(오류율)·LLM Utilization(대기열)** 패널이 빈다.

**임시 대응**
- EPP 메트릭은 UWM 에서 본다.
- KBL 모델 서빙 대시보드에 "llm-d 스케줄러 (EPP)" 행을 넣었다(OpenShift Thanos Querier).
- collector CR 은 RHOAI Operator 가 관리하므로 고치지 않는다(TA mTLS 를 켜도 되돌아간다).

**Red Hat 보고용 요약**
> RHOAI 3.5.3 with DSCI `spec.monitoring` (metrics). The RHOAI-managed OpenTelemetryCollector `data-science-collector` (target allocator enabled, Prometheus CR discovery) cannot scrape the llm-d EPP ServiceMonitors `kserve-llm-isvc-scheduler(-default)`, which use `authorization.credentials` (Secret `kserve-metrics-reader-sa-secret`).
> - The target allocator first dropped the ServiceMonitors with `unable to get secret`. RBAC for the collector SA is not created by RHOAI.
> - After adding a Role, scrapes fail with HTTP 500. The EPP logs `invalid bearer token, token lookup failed`.
> - User Workload Monitoring scrapes the same ServiceMonitor successfully.
> - Suspected cause: credentials are redacted (`<secret>`) in target allocator `/scrape_configs` without TA–collector mTLS.
> - Impact: the LLM Traffic / LLM Utilization dashboards show no EPP data.

## 5-2. 🟡 MaaS Usage 탭에서 첫 요청 토큰이 빠진다
- **원인**: Limitador 카운터는 첫 요청 때 생기고, 처음 보이는 값에 이미 그 요청의 토큰이 들어 있다. Usage 탭은 `increase()` 로 계산하므로 이 첫 값이 빠진다.
- **예**: 51 토큰을 쓰고 바로 한도에 걸린 테스트가 0 으로 나왔다.
- **우회**: KBL MaaS 대시보드는 `(increase(M[R]) and M offset R) or M` 으로 보정했다([3-3](03-kbl-dashboards/03-maas-usage.md)).

## 5-3. 🔴 dcgm-exporter 4.9 로 올리면 RHOAI GPU 패널이 빈다
- **원인**: GPU Operator v26.7.3 이 포함하는 dcgm-exporter 4.9.0 이 메트릭 이름과 단위를 바꿨다. 그런데 RHOAI collector 는 4.8 이름 기준으로 변환한다(`DCGM_FI_DEV_GPU_UTIL` → `nvidia_gpu_utilization_ratio`/`accelerator_*`).
- **우회**: GPU Operator 구독을 `Manual` 로 두고 dcgm-exporter 를 4.8.x 로 고정한다. KBL 대시보드는 두 이름 모두 지원한다([3-4](03-kbl-dashboards/04-dgx-b300-dcgm.md)).

## 5-4. ✅ collector 가 Tempo 에 트레이스를 쓰지 못한다
- **원인**: Tempo 는 openshift 멀티테넌시 모드인데, RHOAI 3.5 가 collector SA 에 `tempo.grafana.com/redhat-ods-monitoring`(`traces`) `create` 권한을 주지 않는다. 그래서 span 이 `PermissionDenied` 로 모두 버려진다. 조회 권한(`get`)도 없다.
- **해결**: `openshift-cluster-gitops` 의 `components-observability/traces-rbac.yaml` 로 해결했다([1-3](01-rhoai-monitoring/03-enable-tracing.md)).

## 5-5. ✅ 모델 namespace default-deny 가 RHOAI collector 수집을 막는다
- **원인**: NetworkPolicy 가 UWM 만 허용하고 있어 llm-d 대시보드가 비었다.
- **해결**: `redhat-ods-monitoring` 의 collector 파드만 허용하도록 고쳤다(`rhoai-serving-gitops` `8f97261`).

## 5-6. 🟡 문서와 실제가 다른 부분
- **collector 주소**: *Managing OpenShift AI* §12.5 는 `data-science-collector.redhat-ods-monitoring.svc` 라고 쓰지만, 실제 Service 이름은 `data-science-collector-collector` 다.
  - RHOAI 가 만드는 `Instrumentation data-science-instrumentation` 의 endpoint 도 존재하지 않는 `data-science-collector:4317` 을 가리킨다(2026-11-13 확인). 이 CR 로 자동 계측하면 span 이 전달되지 않을 수 있다.
- **Evaluations 화면 플래그**: *Evaluating AI systems* 는 `disableEvalHub` 를 쓰라고 하지만, 3.5.3 CRD 에는 이 필드가 없어 `disableLMEval: false` 를 쓴다(`eval/guidellm` 문서).
- **raw 모델의 Models 탭 표시**: RHOAI Models 탭은 `kserve_vllm:*` 를 쓴다. 그런데 이 이름은 llm-d PodMonitor 만 만들어서, raw ISVC 가 Models 탭에 나타나는지 확인이 필요하다([1-4](01-rhoai-monitoring/04-builtin-dashboards-and-gaps.md)).

## 5-7. 작업 환경: 이 세션에서 `oc` 만 사설망에 연결되지 않음
- **증상**: `oc` 는 `dial tcp 192.168.31.230:6443: connect: no route to host` 인데, 같은 세션에서 `nc`, `/usr/bin/curl` 은 연결된다.
- **원인**: macOS "로컬 네트워크" 앱 권한이다. Apple 기본 바이너리는 예외라서 연결된다.
- **해결**: 시스템 설정 → 개인정보 보호 및 보안 → 로컬 네트워크에서 해당 터미널/IDE 앱을 켜고 다시 실행한다.
- **그 전까지**: `scripts/validate_queries.py` 는 kubeconfig 토큰과 `/usr/bin/curl` 로 조회하므로 그대로 동작한다.
