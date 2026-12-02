# KBL MaaS 사용량: 사용 PromQL

> 생성: `scripts/dashgen.py` (`kbl-maas-usage`). 변수 `$namespace` 등은 대시보드 변수, `$__range`/`$__rate_interval` 은 도구 내장 변수다.

### 요약 (선택 기간)
- **사용 토큰** — 승인된 요청이 쓴 토큰(입력+출력) 합계. Limitador authorized_hits_total
  ```promql
  sum(((increase(authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"}[$__range]) and authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"} offset $__range) or authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"})) or vector(0)
  ```
- **승인된 요청** — authorized_calls_total
  ```promql
  sum(((increase(authorized_calls_total{user!="",user=~"$user",subscription=~"$subscription"}[$__range]) and authorized_calls_total{user!="",user=~"$user",subscription=~"$subscription"} offset $__range) or authorized_calls_total{user!="",user=~"$user",subscription=~"$subscription"})) or vector(0)
  ```
- **한도 초과 거절 (429)** — limited_calls_total
  ```promql
  sum(((increase(limited_calls_total{user!="",user=~"$user",subscription=~"$subscription"}[$__range]) and limited_calls_total{user!="",user=~"$user",subscription=~"$subscription"} offset $__range) or limited_calls_total{user!="",user=~"$user",subscription=~"$subscription"})) or vector(0)
  ```
- **거절률** — 429 / (승인 + 429)
  ```promql
  sum(((increase(limited_calls_total{user!="",user=~"$user",subscription=~"$subscription"}[$__range]) and limited_calls_total{user!="",user=~"$user",subscription=~"$subscription"} offset $__range) or limited_calls_total{user!="",user=~"$user",subscription=~"$subscription"})) / (sum(((increase(authorized_calls_total{user!="",user=~"$user",subscription=~"$subscription"}[$__range]) and authorized_calls_total{user!="",user=~"$user",subscription=~"$subscription"} offset $__range) or authorized_calls_total{user!="",user=~"$user",subscription=~"$subscription"})) + sum(((increase(limited_calls_total{user!="",user=~"$user",subscription=~"$subscription"}[$__range]) and limited_calls_total{user!="",user=~"$user",subscription=~"$subscription"} offset $__range) or limited_calls_total{user!="",user=~"$user",subscription=~"$subscription"})))
  ```
- **활성 사용자** — 기간 중 토큰을 쓴 사용자 수
  ```promql
  count(sum by (user) (((increase(authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"}[$__range]) and authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"} offset $__range) or authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"})) > 0) or vector(0)
  ```
- **활성 구독** — 기간 중 토큰을 쓴 구독 수
  ```promql
  count(sum by (subscription) (((increase(authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"}[$__range]) and authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"} offset $__range) or authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"})) > 0) or vector(0)
  ```

### 사용자별
- **사용자별 사용량 (선택 기간)** — 사용자 × 구독. 요청당 토큰 = 토큰 / 승인된 요청
  - (토큰)
    ```promql
    sum by (user, subscription) (((increase(authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"}[$__range]) and authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"} offset $__range) or authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"}))
    ```
  - (승인 요청)
    ```promql
    sum by (user, subscription) (((increase(authorized_calls_total{user!="",user=~"$user",subscription=~"$subscription"}[$__range]) and authorized_calls_total{user!="",user=~"$user",subscription=~"$subscription"} offset $__range) or authorized_calls_total{user!="",user=~"$user",subscription=~"$subscription"}))
    ```
  - (429 거절)
    ```promql
    sum by (user, subscription) (((increase(limited_calls_total{user!="",user=~"$user",subscription=~"$subscription"}[$__range]) and limited_calls_total{user!="",user=~"$user",subscription=~"$subscription"} offset $__range) or limited_calls_total{user!="",user=~"$user",subscription=~"$subscription"}))
    ```
  - (요청당 토큰)
    ```promql
    sum by (user, subscription) (((increase(authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"}[$__range]) and authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"} offset $__range) or authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"})) / sum by (user, subscription) (((increase(authorized_calls_total{user!="",user=~"$user",subscription=~"$subscription"}[$__range]) and authorized_calls_total{user!="",user=~"$user",subscription=~"$subscription"} offset $__range) or authorized_calls_total{user!="",user=~"$user",subscription=~"$subscription"}))
    ```
- **사용자별 토큰 (1시간 단위)** — 각 시점의 직전 1시간 사용량
  - ({{user}})
    ```promql
    sum by (user) (((increase(authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"}[1h]) and authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"} offset 1h) or authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"}))
    ```
- **사용자별 429 거절 (1시간 단위)** — 한도에 걸린 사용자
  - ({{user}})
    ```promql
    sum by (user) (((increase(limited_calls_total{user!="",user=~"$user",subscription=~"$subscription"}[1h]) and limited_calls_total{user!="",user=~"$user",subscription=~"$subscription"} offset 1h) or limited_calls_total{user!="",user=~"$user",subscription=~"$subscription"}))
    ```

### 그룹별 (Tenant captureGroup: true 필요)
- **그룹별 사용량 (선택 기간)** — group 라벨은 MaaS Tenant spec.telemetry.metrics.captureGroup: true 일 때만 붙는다
  - (토큰)
    ```promql
    sum by (group, subscription) (((increase(authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model",group!=""}[$__range]) and authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model",group!=""} offset $__range) or authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model",group!=""}))
    ```
  - (승인 요청)
    ```promql
    sum by (group, subscription) (((increase(authorized_calls_total{user!="",user=~"$user",subscription=~"$subscription",group!=""}[$__range]) and authorized_calls_total{user!="",user=~"$user",subscription=~"$subscription",group!=""} offset $__range) or authorized_calls_total{user!="",user=~"$user",subscription=~"$subscription",group!=""}))
    ```
  - (429 거절)
    ```promql
    sum by (group, subscription) (((increase(limited_calls_total{user!="",user=~"$user",subscription=~"$subscription",group!=""}[$__range]) and limited_calls_total{user!="",user=~"$user",subscription=~"$subscription",group!=""} offset $__range) or limited_calls_total{user!="",user=~"$user",subscription=~"$subscription",group!=""}))
    ```
- **그룹별 토큰 (1시간 단위)** — captureGroup 이 꺼져 있으면 비어 있다
  - ({{group}})
    ```promql
    sum by (group) (((increase(authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model",group!=""}[1h]) and authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model",group!=""} offset 1h) or authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model",group!=""}))
    ```

### 구독·모델별
- **구독별 토큰 (1시간 단위)** — MaaSSubscription 단위 showback
  - ({{subscription}})
    ```promql
    sum by (subscription) (((increase(authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"}[1h]) and authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"} offset 1h) or authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"}))
    ```
- **모델별 토큰 (1시간 단위)** — authorized_hits_total 의 model 라벨
  - ({{model}})
    ```promql
    sum by (model) (((increase(authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"}[1h]) and authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"} offset 1h) or authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"}))
    ```

### 성능 (모델 단위 — 사용자별 지연은 제공되지 않음)
- **게이트웨이 응답 코드 (req/s)** — MaaS gateway → 모델. 401 인증 실패, 403 권한 없음, 429 한도 초과
  - ({{model}} {{response_code}})
    ```promql
    sum by (model, response_code) (label_replace(rate(istio_requests_total{source_workload=~"maas-default-gateway.*",destination_service_name=~".+-inference-pool.*"}[$__rate_interval]), "model", "$1", "destination_service_name", "(.+)-inference-pool.*"))
    ```
- **게이트웨이 지연 P90** — gateway 가 본 요청 전체 시간 (인증·한도 검사 + 모델 응답)
  - ({{model}})
    ```promql
    histogram_quantile(0.90, sum by (le, model) (label_replace(rate(istio_request_duration_milliseconds_bucket{source_workload=~"maas-default-gateway.*",destination_service_name=~".+-inference-pool.*"}[$__rate_interval]), "model", "$1", "destination_service_name", "(.+)-inference-pool.*")))
    ```
- **모델 TTFT P90** — vLLM 첫 토큰 응답시간 (MaaS 로 노출된 llm-d 모델)
  - ({{model_name}})
    ```promql
    histogram_quantile(0.90, sum by (le, model_name) (rate(vllm:time_to_first_token_seconds_bucket{llm_isvc_name!="",model_name=~"$model"}[$__rate_interval])))
    ```
- **모델 E2E 응답시간 P90** — vLLM 요청 접수 ~ 마지막 토큰
  - ({{model_name}})
    ```promql
    histogram_quantile(0.90, sum by (le, model_name) (rate(vllm:e2e_request_latency_seconds_bucket{llm_isvc_name!="",model_name=~"$model"}[$__rate_interval])))
    ```
- **모델 토큰 간 지연 P90** — vLLM inter-token latency
  - ({{model_name}})
    ```promql
    histogram_quantile(0.90, sum by (le, model_name) (rate(vllm:inter_token_latency_seconds_bucket{llm_isvc_name!="",model_name=~"$model"}[$__rate_interval])))
    ```
- **사용자별 요청당 토큰 (선택 기간)** — 사용자별 성능 대신 쓸 수 있는 부하 지표: 요청이 클수록 지연이 길다
  - ({{user}})
    ```promql
    sum by (user) (((increase(authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"}[1h]) and authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"} offset 1h) or authorized_hits_total{user!="",user=~"$user",subscription=~"$subscription",model=~"$model"})) / sum by (user) (((increase(authorized_calls_total{user!="",user=~"$user",subscription=~"$subscription"}[1h]) and authorized_calls_total{user!="",user=~"$user",subscription=~"$subscription"} offset 1h) or authorized_calls_total{user!="",user=~"$user",subscription=~"$subscription"}))
    ```

### 변수
- `subscription` (구독): `label_values(authorized_hits_total{user!=""}, subscription)`
- `user` (사용자): `label_values(authorized_hits_total{subscription=~"$subscription"}, user)`
- `model` (모델): `label_values(authorized_hits_total{subscription=~"$subscription"}, model)`
