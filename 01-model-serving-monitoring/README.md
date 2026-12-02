# 01-model-serving-monitoring — KBL 모델 서빙 모니터링 대시보드 매니페스트

이 폴더에는 **생성된 매니페스트만** 둔다. 설명 문서는 `docs/` 에 있다.

- 상세: [docs/03-kbl-dashboards/02-model-serving.md](../docs/03-kbl-dashboards/02-model-serving.md)
- 적용 방법: [docs/03-kbl-dashboards/01-apply.md](../docs/03-kbl-dashboards/01-apply.md)
- 사용 PromQL: [docs/03-kbl-dashboards/promql-model-serving.md](../docs/03-kbl-dashboards/promql-model-serving.md)

| 경로 | 내용 |
|---|---|
| `perses/dashboard.yaml` | PersesDashboard (생성 파일) |
| `grafana/*.json` | Grafana 대시보드 JSON (생성 파일) |
| `grafana/grafanadashboard.yaml`, `*/kustomization.yaml` | 배포용 |

생성: `python3 scripts/dash_model_serving.py` (패널·쿼리는 `scripts/dash_model_serving.py` 에서만 고친다)
