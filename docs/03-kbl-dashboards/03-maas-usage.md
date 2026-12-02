# 3-3. KBL MaaS 사용량 (요구사항 2)

MaaS 모델의 **사용자·그룹·구독별** 사용량(토큰, 요청, 429)과 **모델 단위** 성능을 본다. MaaS 사용량 메트릭과 RHOAI Usage 탭은 TP 다.

## 1. 무엇이 되고 무엇이 안 되나

| 항목 | 가능 여부 | 근거 |
|---|---|---|
| 사용자별 토큰·요청·429 | 가능 | Limitador `authorized_hits_total`, `authorized_calls_total`, `limited_calls_total` 의 `user` 라벨 (Tenant `captureUser: true`) |
| 그룹별 | 가능 (설정 필요) | `group` 라벨은 Tenant `captureGroup: true` 일 때만 붙는다 (테스트 클러스터는 false) |
| 구독·모델별 | 가능 | `subscription`(항상), `model`(`authorized_hits_total` 에만) |
| 모델 단위 성능 | 가능 | vLLM 지연, MaaS gateway(Istio) 응답 코드·지연 |
| **사용자 단위 성능(지연)** | **불가** | 지연 메트릭과 트레이스에 사용자 정보가 없다 (테스트 클러스터 확인) |

## 2. 데이터
```
클라이언트 ─(sk-oai- 키)─▶ MaaS gateway ─ Authorino(사용자·그룹·구독 식별) ─ Limitador(토큰 한도) ─▶ EPP ─▶ vLLM
Limitador · gateway · vLLM 메트릭 ──▶ RHOAI 관측성 스택 Prometheus (redhat-ods-monitoring, 90d)
```
- **데이터 소스로 RHOAI Prometheus 를 쓰는 이유**: Limitador 사용량 메트릭은 **RHOAI Prometheus 에만** 있다(UWM 에는 `limitador_up` 뿐).
- **라벨**: vLLM 의 원래 namespace 는 `exported_namespace` 다.

## 3. 필요한 설정

| 설정 | 위치 | 테스트 클러스터 |
|---|---|---|
| RHOAI 관측성 스택 + COO | DSCI `spec.monitoring` | 완료 |
| Kuadrant 관측성 | `kuadrant` CR `spec.observability.enable: true` | 완료 |
| Tenant 텔레메트리 | MaasTenantConfig `default-tenant` `spec.telemetry` (`openshift-cluster-gitops` 관리) | `captureUser: true`, **`captureGroup: false`** |
| llm-d vLLM 수집 허용 NetworkPolicy | 모델 namespace | 완료 |

```yaml
spec:
  telemetry:
    enabled: true
    metrics: {captureOrganization: true, captureModelUsage: true, captureUser: false, captureGroup: true}   # KB Life 권장 (부서 단위)
```
- 그룹 라벨에 들어가는 값의 형식(그룹이 여러 개인 사용자)은 문서에 없다. 켠 뒤 실제 값을 확인한다.

## 4. 첫 요청 토큰 누락 보정 (중요)
- **문제**: Limitador 카운터는 (사용자, 구독, …) 조합의 **첫 요청 때 생긴다.** 처음 보이는 값에 이미 그 요청의 토큰이 들어 있다.
- **`increase()` 의 한계**: 이 첫 값을 빼먹는다. RHOAI Usage 탭도 이 방식이다.
  - 예: 51 토큰을 쓰고 바로 한도에 걸린 테스트가 0 으로 표시됐다.
- **우리 계산식**
  ```promql
  (increase(M{sel}[R]) and M{sel} offset R) or M{sel}
  ```
  - 기간 시작에 있던 시계열: `increase()` 로 계산한다. Limitador 재시작으로 카운터가 0 이 되는 경우도 처리된다.
  - 기간 안에서 새로 생긴 시계열: 현재 값 전체를 더한다.
  - 테스트 확인(`tasting`, 24h): `increase()` 150.2 → 이 식 **201** (실제 카운터와 같음)
- **정확도 한계**: showback 용이며 과금 수준의 정확도는 아니다. 정확한 과금은 Limitador 엔드포인트를 직접 쓰라는 것이 문서 권고다(*MaaS* §1.18.1).

## 5. 패널

| 행 | 패널 |
|---|---|
| 요약 (선택 기간) | 사용 토큰, 승인된 요청, 429 거절, 거절률, 활성 사용자, 활성 구독 |
| 사용자별 | 표: 사용자 × 구독 (토큰, 승인 요청, 429, 요청당 토큰), 사용자별 토큰·429 추이 |
| 그룹별 | 표: 그룹 × 구독, 그룹별 토큰 추이 (captureGroup 필요) |
| 구독·모델별 | 구독별·모델별 토큰 추이 |
| 성능 (모델 단위) | 게이트웨이 응답 코드, 게이트웨이 지연 P90, TTFT·E2E·ITL P90, 사용자별 요청당 토큰 |

- 변수: `구독`, `사용자`, `모델`. 기본 기간은 24h 다.
- PromQL 전체 목록: [promql-maas-usage.md](promql-maas-usage.md) (생성 파일)

## 6. 사용자 단위 성능이 필요할 때 (표준 기능 밖)

| 대안 | 내용 | 지원 |
|---|---|---|
| A. 모델 단위 성능으로 합의 | 같은 모델 사용자는 같은 서빙 성능을 받는다. 차이는 요청 크기(요청당 토큰)와 429 로 설명한다 | 표준 (이 대시보드) |
| B. MaaS Loki 기반 showback | 구조화 로그, 30일 보존 (*Release notes* §3.1). 지연 필드 포함 여부는 문서에 없다 | TP, Loki 필요 |
| C. gateway access log 에 사용자 식별자 | Authorino 식별 결과를 헤더로 넘겨 Envoy access log 에 남긴 뒤 Loki 에서 집계 | 문서에 없는 맞춤 구성 |

## 7. 테스트 클러스터 확인 (2026-11-14)
- 쿼리 24개 오류 0건. `tasting`(`edwin-noh`, 24h): 토큰 201, 승인 4, 429 거절 11, 요청당 토큰 50.25
- **429 응답의 라벨**: `destination_workload_namespace="unknown"` 이다. gateway 에서 바로 거절됐기 때문이다.
