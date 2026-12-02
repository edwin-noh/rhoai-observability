#!/bin/bash
# 반입 대상 클러스터 사전 점검 (조회만 한다. 클러스터를 바꾸지 않는다)
# 사용: ./check-prereqs.sh            (oc login 한 상태에서)
set -u
ok(){ printf '  [OK]   %s\n' "$1"; }
ng(){ printf '  [없음] %s\n' "$1"; }
chk(){ if eval "$2" >/dev/null 2>&1; then ok "$1"; else ng "$1 → $3"; fi; }

echo "== 접속"; oc whoami >/dev/null 2>&1 && ok "oc 로그인: $(oc whoami) @ $(oc whoami --show-server)" || { ng "oc login 필요"; exit 1; }

echo "== Perses 대시보드 (필수: Perses 를 쓸 때)"
chk "Cluster Observability Operator" "oc get csv -A 2>/dev/null | grep -q cluster-observability-operator" "OperatorHub 에서 설치 (1.5 이상)"
chk "UIPlugin monitoring (Perses)" "oc get uiplugin monitoring" "cluster-config/30-uiplugin-monitoring.yaml"
chk "PersesDashboard CRD" "oc get crd persesdashboards.perses.dev" "COO 설치 시 생김"

echo "== Grafana 대시보드 (선택)"
chk "Grafana Operator (grafana.integreatly.org)" "oc get crd grafanas.grafana.integreatly.org" "Grafana 를 쓰지 않으면 무시"
chk "Grafana instance (label instance=grafana, ns grafana)" "oc get grafana -n grafana -l instance=grafana -o name | grep -q ." "docs/02-custom-dashboards/02-grafana.md"
chk "Grafana 데이터 소스 uid prometheus" "oc get grafanadatasource -n grafana -o jsonpath='{.items[*].spec.datasource.uid}' | grep -qw prometheus" "기존 Thanos 데이터 소스의 uid 를 확인하고 번들의 uid 를 맞춘다 (README 4장)"

echo "== 메트릭 수집"
chk "User Workload Monitoring 활성화" "oc get cm cluster-monitoring-config -n openshift-monitoring -o jsonpath='{.data.config\.yaml}' | grep -q 'enableUserWorkload: true'" "cluster-config/10-user-workload-monitoring.yaml"
chk "UWM Prometheus 실행 중" "oc get pods -n openshift-user-workload-monitoring | grep -q 'prometheus-user-workload.*Running'" ""
chk "RHOAI 관측성 스택 (redhat-ods-monitoring Prometheus)" "oc get pods -n redhat-ods-monitoring | grep -q 'prometheus-data-science-monitoringstack.*Running'" "cluster-config/20-dsci-monitoring.yaml (MaaS 대시보드에 필요)"
chk "DCGM exporter ServiceMonitor" "oc get servicemonitor -A | grep -q dcgm" "GPU Operator ClusterPolicy dcgmExporter.serviceMonitor.enabled"
TQ=$(oc get route thanos-querier -n openshift-monitoring -o jsonpath='{.spec.host}' 2>/dev/null)
chk "vLLM 메트릭 수집 (vllm:num_requests_running, Thanos route)" "curl -sk -H \"Authorization: Bearer \$(oc whoami -t)\" \"https://$TQ/api/v1/query?query=count(vllm:num_requests_running)\" | grep -q '\"result\":\\[{'" "모델 namespace NetworkPolicy·ServiceMonitor 확인 (docs/01-rhoai-monitoring/02-enable-metrics.md)"

echo "== dcgm-exporter 버전 (docs/03-kbl-dashboards/04-dgx-b300-dcgm.md)"
oc get ds -n nvidia-gpu-operator -o jsonpath='{range .items[*]}{.spec.template.spec.containers[0].image}{"\n"}{end}' 2>/dev/null | grep dcgm-exporter | sed 's/^/  image: /'
oc get subscription -A -o jsonpath='{range .items[?(@.spec.name=="gpu-operator-certified")]}  GPU Operator 구독: channel={.spec.channel} approval={.spec.installPlanApproval} csv={.status.installedCSV}{"\n"}{end}' 2>/dev/null
echo "  (4.9 이상이면 RHOAI 기본 대시보드 GPU 패널이 빈다. KBL 대시보드는 4.8/4.9 모두 지원)"
