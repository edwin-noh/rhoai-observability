# 공개 대시보드 원본 (수정하지 않은 사본)

받은 날짜: 2026-12-02. 반입 번들은 이 사본으로 만든다(`scripts/build_bundle.py`). 원본을 갱신하려면 아래 URL 에서 다시 받고 이 표를 고친다.

| 파일 | 출처 | ref | sha256 |
|---|---|---|---|
| `vllm/grafana-vllm-basic.json` | github.com/vllm-project/vllm `examples/observability/prometheus_grafana/grafana.json` | main@760b17929490 | `f9de0e5032ca918f…` |
| `vllm/grafana-performance-statistics.json` | github.com/vllm-project/vllm `examples/observability/dashboards/grafana/performance_statistics.json` | main@760b17929490 | `507f481a47ed3606…` |
| `vllm/grafana-query-statistics.json` | github.com/vllm-project/vllm `examples/observability/dashboards/grafana/query_statistics.json` | main@760b17929490 | `459de6707d482b46…` |
| `vllm/perses-performance-statistics.yaml` | github.com/vllm-project/vllm `examples/observability/dashboards/perses/performance_statistics.yaml` | main@760b17929490 | `f373542151574ab4…` |
| `vllm/perses-query-statistics.yaml` | github.com/vllm-project/vllm `examples/observability/dashboards/perses/query_statistics.yaml` | main@760b17929490 | `8005ef3156c393e1…` |
| `nvidia-dcgm/grafana-dcgm-exporter-4.8.4.json` | github.com/NVIDIA/dcgm-exporter `grafana/dcgm-exporter-dashboard.json` | tag 4.8.4 (dcgm-exporter 4.8.x 메트릭 이름) | `7c2172e582524efb…` |
| `llm-d/llm-d-diagnostic-drilldown-dashboard.json` | github.com/llm-d/llm-d `guides/recipes/observability/grafana/dashboards/llm-d-diagnostic-drilldown-dashboard.json` | main@e4aaff5cfe49 | `66de658dc5cbb0e6…` |
| `llm-d/llm-d-failure-saturation-dashboard.json` | github.com/llm-d/llm-d `guides/recipes/observability/grafana/dashboards/llm-d-failure-saturation-dashboard.json` | main@e4aaff5cfe49 | `f9e5390262f8fafa…` |
| `llm-d/llm-d-pd-coordinator-metrics.json` | github.com/llm-d/llm-d `guides/recipes/observability/grafana/dashboards/llm-d-pd-coordinator-metrics.json` | main@e4aaff5cfe49 | `e5bb1279171fbc7f…` |
| `llm-d/llm-d-performance-kv-cache.json` | github.com/llm-d/llm-d `guides/recipes/observability/grafana/dashboards/llm-d-performance-kv-cache.json` | main@e4aaff5cfe49 | `0fedafd98d4a151f…` |
| `llm-d/llm-d-router.json` | github.com/llm-d/llm-d `guides/recipes/observability/grafana/dashboards/llm-d-router.json` | main@e4aaff5cfe49 | `9f8465255fb32e09…` |
| `llm-d/llm-d-vllm-overview.json` | github.com/llm-d/llm-d `guides/recipes/observability/grafana/dashboards/llm-d-vllm-overview.json` | main@e4aaff5cfe49 | `c8cf0b4088e42ddc…` |

- 라이선스: vLLM, llm-d, dcgm-exporter 모두 Apache-2.0 (각 저장소 LICENSE).
