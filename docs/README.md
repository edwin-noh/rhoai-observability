# observability 문서

기준: RHOAI Self-Managed 3.5, OCP 4.22. 테스트 클러스터는 SNO, RTX 3060 1장이고, 운영 대상은 DGX B300 이다.

## 목차

### 1. OpenShift AI 모니터링 기능
| 문서 | 내용 |
|---|---|
| [1-1. 기능과 지원 수준](01-rhoai-monitoring/01-features-and-support.md) | OpenShift / RHOAI 관측성 구성, GA·TP 표, 필요한 Operator |
| [1-2. 메트릭 수집 활성화와 확인](01-rhoai-monitoring/02-enable-metrics.md) | UWM, RHOAI 관측성 스택(DSCI), 모델 메트릭 수집, 확인 명령 |
| [1-3. 분산 트레이싱 활성화와 확인](01-rhoai-monitoring/03-enable-tracing.md) | DSCI traces, Tempo 권한, llm-d `spec.tracing`, 트레이스 내용, MLflow |
| [1-4. 기본 대시보드와 대시보드에 없는 메트릭](01-rhoai-monitoring/04-builtin-dashboards-and-gaps.md) | RHOAI 콘솔 탭별 패널, 수집되지만 보이지 않는 메트릭 |

### 2. 커스텀 대시보드 구성
| 문서 | 내용 |
|---|---|
| [2-0. Perses 와 Grafana 중 무엇을 쓸까](02-custom-dashboards/00-which-to-use.md) | 지원 여부, 정의 형식, 권한 비교 |
| [2-1. Perses 설치·구성](02-custom-dashboards/01-perses.md) | COO `UIPlugin monitoring`, `PersesDatasource`, `PersesDashboard`, RBAC |
| [2-2. Grafana 설치·구성](02-custom-dashboards/02-grafana.md) | 커뮤니티 Grafana Operator, OAuth proxy, 데이터 소스, 공개 대시보드 주의점 |

### 3. KBL 대시보드
| 문서 | 내용 |
|---|---|
| [3-1. 적용 방법](03-kbl-dashboards/01-apply.md) | 적용 순서, 확인, 수정·재생성, 적용 현황 |
| [3-2. 모델 서빙 모니터링](03-kbl-dashboards/02-model-serving.md) | 요구사항 1: 모델별 GPU·KV cache·CPU·메모리·토큰·성능, 다중 GPU 해석, 알림 |
| [3-3. MaaS 사용량](03-kbl-dashboards/03-maas-usage.md) | 요구사항 2: 사용자·그룹·구독별 사용량, 첫 요청 토큰 보정 |
| [3-4. DGX B300 / dcgm-exporter](03-kbl-dashboards/04-dgx-b300-dcgm.md) | 4.8/4.9 이름 호환, RHOAI 대시보드 영향, B300 체크리스트 |
| [PromQL: 모델 서빙](03-kbl-dashboards/promql-model-serving.md), [PromQL: MaaS](03-kbl-dashboards/promql-maas-usage.md) | 생성 파일 (`scripts/dash_*.py` 실행 시 갱신) |

### 4. 부하 테스트
| 문서 | 내용 |
|---|---|
| [4. GuideLLM 부하 테스트 때 서버 지표 남기기](04-load-test-capture.md) | 대시보드 링크, annotation, Prometheus export → MLflow 비교와 권장안 |

### 5. 알려진 문제
| 문서 | 내용 |
|---|---|
| [5. 알려진 문제](05-known-issues.md) | RHOAI collector 의 EPP 수집 실패(Red Hat 보고용 요약 포함), MaaS Usage 첫 요청 누락, dcgm-exporter 4.9, Tempo 권한, 문서와 실제가 다른 부분 |

### 6. 고객사 반입
| 문서 | 내용 |
|---|---|
| [6. 고객사 반입 번들](06-delivery-bundle.md) | 번들 구성, 포함한 공개 대시보드, 원본에서 바꾼 것, 빌드 방법, 고객 환경에 맞출 값, 검증 상태 |

## 아직 남은 일 (2026-12-01 기준)
- **KBL 대시보드(Perses·Grafana) 적용**: 파일과 검증만 했고 클러스터에는 적용하지 않았다.
- **GPU Operator 구독과 dcgm-exporter 버전**: 구독을 `Manual` 로 바꾸고 dcgm-exporter 를 4.8.x 로 고정할지 결정해야 한다(`openshift-cluster-gitops`).
- **MaaS 그룹 집계**: Tenant `captureGroup: true` 설정
- **알림 이메일 연동**: `enableUserAlertmanagerConfig` + `AlertmanagerConfig`. 사내 SMTP 정보가 필요하다.
- **감사용 프롬프트·응답 로그**: 설계 결정이 필요하다(NeMo Guardrails content capture + Logging/SIEM).
- **부하 테스트 구간 지표 export**: `capture_window.py` (제안, [4장](04-load-test-capture.md))
- **RHOAI collector 의 EPP 수집 실패를 Red Hat 에 보고**: 보고 전에 `<secret>` 마스킹 여부를 확인한다([5-1](05-known-issues.md))
