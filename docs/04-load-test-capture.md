# 4. GuideLLM 부하 테스트 때 서버 지표를 남기는 방법

## 1. 결론
- **Grafana·Perses 는 Prometheus 를 보여주는 화면일 뿐 데이터를 따로 저장하지 않는다.** 대시보드로 "캡처"한다는 것은 결국 **측정 구간의 시간 범위를 보는 것**이다.
- **그래서 Prometheus 보존 기간이 지나면 볼 수 없다.** 테스트 클러스터 UWM 은 기본 24h, emptyDir 이다.
- **권장: 두 가지를 함께 쓴다.**
  1. **보는 용도 — 대시보드 시간 범위 링크.** 이미 `eval/guidellm/report.py` 에 구현돼 있다. 테스트 중 실시간 관찰과 직후 분석에 쓴다.
  2. **남기는 용도 — 측정 구간 Prometheus 데이터를 export 해서 GuideLLM 결과와 같은 MLflow run 에 artifact 로 저장한다.** 보존 기간과 관계없이 테스트끼리 비교할 수 있다. **아직 구현하지 않았다**(5장 제안).

## 2. 무엇을 어디서 얻나

| 관점 | 도구 | 얻는 것 | 저장 |
|---|---|---|---|
| 클라이언트 (사용자가 느끼는 성능) | GuideLLM (EvalHub provider `kbl_guidellm`/`kbl_perf`, adapter v0.7.2) | 부하 단계별 요청/초, 토큰/초, TTFT·ITL·E2E 분포(p50/p95/p99), 오류 수 | `benchmarks.json/.csv/.html` → MLflow (workspace `kbl-eval`) |
| 서버 (왜 그 성능이 나왔나) | Prometheus (vLLM, DCGM, cAdvisor, MaaS gateway, Limitador) | 대기 요청, KV cache, 선점, prefill/decode 시간, GPU 사용률·메모리·전력, 429·5xx | Prometheus (보존 기간 동안만) |
| 요청 단위 분해 | Tempo (llm-d `spec.tracing`) | 요청별 EPP 스케줄링 → vLLM 대기·prefill·decode 시간 | Tempo (2160h, 샘플링 비율만큼) |

- **GuideLLM 자체에는 Prometheus/OTel 로 내보내는 기능이 없다**(GuideLLM README, 2026-11-29 확인). 결과는 파일로만 남는다.
- **EvalHub 의 OTel 설정(`otel`, TP)은 범위가 다르다**: EvalHub 서버 자체의 운영 메트릭·트레이스이고, 부하 테스트 결과가 아니다(*Evaluating AI systems* §2.26.4).
- **클라이언트 TTFT 와 서버 TTFT 를 비교하면 경로 오버헤드를 알 수 있다.** GuideLLM TTFT − vLLM `time_to_first_token` ≈ gateway·인증·네트워크 시간이다.

## 3. 방법 비교

| 방법 | Grafana | Perses | 장점 | 단점 |
|---|---|---|---|---|
| A. 측정 구간 링크 (`from`/`to`) | ✓ (`?from=<ms>&to=<ms>&var-…`) | 콘솔 URL 시간 파라미터 (형식 확인 필요) | 이미 구현됨 (`report.py` + `targets.yaml dashboards`) | 보존 기간이 지나면 빈 그래프 |
| B. annotation 으로 구간 표시 | ✓ (Grafana HTTP API `/api/annotations`) | 우리 CR 범위에서는 없음 (확인 필요) | 모든 패널에 테스트 구간이 표시된다 | Grafana API 토큰이 필요하다. 데이터 보존 문제는 그대로 |
| C. 대시보드 snapshot | ✓ (Grafana snapshot) | 없음 | 그 시점 그래프를 정적으로 보관 | Grafana DB 에 저장된다. Grafana 는 Red Hat 지원 대상이 아니다 |
| D. **Prometheus query_range export → MLflow** | 무관 | 무관 | 보존 기간과 무관. 테스트끼리 수치 비교. GuideLLM 결과와 한 run 에 모인다 | 스크립트가 필요하다(5장) |
| E. 보존 기간 늘리기 | — | — | A·B 의 수명이 늘어난다 | UWM 15d + PVC, RHOAI Prometheus 90d. 저장소가 든다 |

- **권장 조합**: **A + D**, 그리고 E(UWM 15d + PVC)는 기본으로 한다.
- **B 는 선택이다.** Grafana 를 계속 쓸 때 편의 기능으로 붙인다.

## 4. 지금 바로 할 수 있는 것 (A)
1. **Grafana 대시보드를 적용한다**: `kbl-model-serving`, `kbl-maas-usage`([3-1](03-kbl-dashboards/01-apply.md)).
   - 리포트 링크가 이 uid 를 가리킨다.
2. **`eval/guidellm` 으로 테스트를 실행한다.** `run.py` 는 (대상, 시나리오)를 하나씩 순서대로 돌린다.
   - `report.py` 가 시나리오마다 측정 시작·종료 시각으로 링크를 만든다.
   - 링크 형식: `{grafana}/d/kbl-model-serving/?from={from}&to={to}&var-namespace=…&var-model=…`
3. **보존 기간(UWM 기본 24h) 안에 리포트 링크로 확인한다.**
   - Perses 를 쓰려면 콘솔 **Observe → Dashboards (Perses)** 에서 같은 시간 범위를 직접 고른다.

## 5. 제안: 측정 구간 지표 export (D) — 미구현
- **스크립트 `observability/scripts/capture_window.py`**
  - 입력: 대시보드 정의(`dash_model_serving` / `dash_maas_usage`), 시작·종료 시각, 변수 값(namespace, model)
  - 동작: 정의된 **대시보드와 같은 PromQL** 을 `query_range`(step 15s)로 조회한다.
  - 출력
    - `timeseries.csv`: 패널별 시계열
    - `summary.json`: 구간 요약. 예: 최대 KV cache, 최대 대기 요청, 선점 수, 평균·최대 GPU 사용률(엔진 활성도), 서버 TTFT p90, 429 수
  - 조회 방법: `validate_queries.py` 와 같다(Thanos route + `oc` 토큰, RHOAI Prometheus 는 `oc exec`).
- **`eval/guidellm` 쪽 연동**: `run.py` 가 job 이 끝날 때마다 호출하고, 결과를 그 벤치마크의 MLflow run 에 artifact 로 올린다.
  - `summary.json` 의 몇 값은 MLflow metric 으로도 남긴다(run 간 비교 차트용).
- **효과**: "부하 X 에서 TTFT p95 가 SLA 를 넘었다"를 "그때 KV cache 98%, 대기 12건, 선점 발생"과 같은 run 에서 함께 볼 수 있다.

## 6. 측정 팁
- **부하 단계마다 측정 시간을 최소 3~5분** 둔다.
  - 수집 주기가 30s 이고 대시보드 rate/histogram 창이 5m 라 짧은 구간은 값이 흔들린다.
  - 워밍업 구간은 분석에서 뺀다.
- **시나리오를 동시에 돌리지 않는다.** 서로 부하를 간섭한다. `run.py` 는 이미 순차 실행한다.
- **MaaS 테스트는 성능 테스트 전용 구독을 쓴다.** 일반 구독 한도면 몇 초 만에 429 가 난다(`eval/guidellm` README).
- **요청 단위 분석이 필요하면** 테스트하는 동안 llm-d `spec.tracing.samplerArg` 를 높인다(예 1.0). 운영에서는 0.01~0.05 로 되돌린다.
- **GPU 활용은 데이터센터 GPU 에서 엔진 활성도(`DCGM_FI_PROF_GR_ENGINE_*`)로 본다**([3-4](03-kbl-dashboards/04-dgx-b300-dcgm.md)).
- **SLA 판정은 클라이언트 지표(GuideLLM p95)로 한다.** 서버 지표는 원인 분석에 쓴다.
