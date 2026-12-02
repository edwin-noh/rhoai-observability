#!/usr/bin/env python3
"""고객사 반입용 번들(bundle/kbl-observability/)을 만든다. 표준 라이브러리만 쓴다.

입력 (이 저장소 안)
  common/, 01-model-serving-monitoring/, 02-maas-usage-monitoring/   KBL 대시보드 (생성 파일)
  vendor/                                                             공개 대시보드 원본 (vLLM, NVIDIA DCGM, llm-d)
  bundle-src/                                                         번들 README, 사전 점검, 클러스터 설정 샘플
  docs/, scripts/                                                     문서, 쿼리 검증 도구
  ../rhoai-serving-gitops/ops/kbl-{maas,models}/60-prometheusrule-llm-serving.yaml   알림 규칙

사용
  python3 scripts/build_bundle.py [--grafana-ds-uid prometheus] [--tar]
출력
  bundle/kbl-observability/ (+ --tar 이면 bundle/kbl-observability-<날짜>.tar.gz 와 .sha256)
"""
import argparse, datetime, hashlib, json, os, re, shutil, subprocess, sys, tarfile

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
GITOPS = os.path.normpath(os.path.join(ROOT, "..", "rhoai-serving-gitops"))
OUT_PARENT = os.path.join(ROOT, "bundle")
NAME = "kbl-observability"
PERSES_NS = "kbl-observability"
GRAFANA_NS = "grafana"

ap = argparse.ArgumentParser()
ap.add_argument("--grafana-ds-uid", default="prometheus",
                help="공개 Grafana 대시보드의 ${DS_PROMETHEUS} 를 바꿀 데이터 소스 uid (고객 Grafana 의 Thanos 데이터 소스)")
ap.add_argument("--tar", action="store_true", help="tar.gz 와 sha256 도 만든다")
args = ap.parse_args()

OUT = os.path.join(OUT_PARENT, NAME)


def p(*a):
    return os.path.join(OUT, *a)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def copy(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)


def copytree(src, dst):
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"))


def kustomization(resources, extra=""):
    return ("apiVersion: kustomize.config.k8s.io/v1beta1\nkind: Kustomization\n" + extra +
            "resources:\n" + "".join(f"  - {r}\n" for r in resources))


# ── 0. 출력 디렉터리 초기화 (이 스크립트가 만든 bundle/kbl-observability 만 지운다) ──
if os.path.isdir(OUT):
    shutil.rmtree(OUT)
os.makedirs(OUT)

# ── 1. 번들 고정 파일 (README, 사전 점검, 클러스터 설정 샘플) ──
for name in os.listdir(os.path.join(ROOT, "bundle-src")):
    s = os.path.join(ROOT, "bundle-src", name)
    (copytree if os.path.isdir(s) else copy)(s, p(name))

# ── 2. Perses ──
copytree(os.path.join(ROOT, "common", "perses"), p("perses", "common"))
for src, dst in (("01-model-serving-monitoring", "kbl-model-serving"), ("02-maas-usage-monitoring", "kbl-maas-usage")):
    copytree(os.path.join(ROOT, src, "perses"), p("perses", dst))

# vLLM 공식 Perses 대시보드: Perses 자체 형식 → COO PersesDashboard CR (perses.dev/v1alpha1: spec 이 대시보드 본문)
vendor_perses = []
for fn, crname in (("perses-performance-statistics.yaml", "vllm-performance-statistics"),
                   ("perses-query-statistics.yaml", "vllm-query-statistics")):
    text = open(os.path.join(ROOT, "vendor", "vllm", fn)).read()
    body = text[text.index("\nspec:\n") + 1:]                          # kind/metadata(createdAt, version, project) 제거
    body = body.replace("spec:\n", "spec:\n  duration: 6h\n", 1)       # v1alpha1 CRD 필수 필드
    body = body.replace("accelerators-thanos-querier-datasource", "ocp-thanos-querier")  # 번들 데이터 소스 이름
    head = (f"# 원본: vendor/vllm/{fn} (vLLM examples/observability/dashboards/perses, Apache-2.0)\n"
            "# 변경: apiVersion·metadata 추가, spec.duration 추가, 데이터 소스 이름 → ocp-thanos-querier\n"
            f"apiVersion: perses.dev/v1alpha1\nkind: PersesDashboard\nmetadata:\n  name: {crname}\n  namespace: {PERSES_NS}\n")
    write(p("perses", "vendor-vllm", crname + ".yaml"), head + body)
    vendor_perses.append(crname + ".yaml")
write(p("perses", "vendor-vllm", "kustomization.yaml"), kustomization(vendor_perses))
write(p("perses", "kustomization.yaml"),
      "# Perses 전체: 공통(namespace·데이터 소스) → KBL 대시보드 2개 → vLLM 공식 대시보드 2개\n" +
      kustomization(["common", "kbl-model-serving", "kbl-maas-usage", "vendor-vllm"]))

# ── 3. Grafana ──
copytree(os.path.join(ROOT, "common", "grafana"), p("grafana", "common"))
for src, dst in (("01-model-serving-monitoring", "kbl-model-serving"), ("02-maas-usage-monitoring", "kbl-maas-usage")):
    copytree(os.path.join(ROOT, src, "grafana"), p("grafana", dst))
write(p("grafana", "kustomization.yaml"),
      "# Grafana: 공통(RHOAI Prometheus 데이터 소스) + KBL 대시보드 2개. 공개 대시보드는 vendor/ 를 따로 적용한다\n" +
      kustomization(["common", "kbl-model-serving", "kbl-maas-usage"]))

GRAFANA_VENDOR = [  # (원본 경로, 리소스 이름, Grafana 폴더)
    ("vllm/grafana-vllm-basic.json", "vendor-vllm-basic", "Vendor - vLLM"),
    ("vllm/grafana-performance-statistics.json", "vendor-vllm-performance-statistics", "Vendor - vLLM"),
    ("vllm/grafana-query-statistics.json", "vendor-vllm-query-statistics", "Vendor - vLLM"),
    ("nvidia-dcgm/grafana-dcgm-exporter-4.8.4.json", "vendor-nvidia-dcgm-exporter", "Vendor - NVIDIA"),
] + [(f"llm-d/{f}", "vendor-" + f[:-5], "Vendor - llm-d")
     for f in sorted(os.listdir(os.path.join(ROOT, "vendor", "llm-d"))) if f.endswith(".json")]

for sub in ("vllm", "nvidia-dcgm", "llm-d"):
    items = [g for g in GRAFANA_VENDOR if g[0].startswith(sub + "/")]
    cms, crs = [], []
    for src, rname, folder in items:
        g = json.load(open(os.path.join(ROOT, "vendor", src)))
        g.pop("__inputs", None)
        s = json.dumps(g, ensure_ascii=False, indent=2).replace("${DS_PROMETHEUS}", args.grafana_ds_uid)
        fname = rname + ".json"
        write(p("grafana", "vendor", sub, fname), s + "\n")
        cms.append(f"  - name: grafana-dashboard-{rname}\n    files:\n      - {fname}\n")
        crs.append(f"""---
apiVersion: grafana.integreatly.org/v1beta1
kind: GrafanaDashboard
metadata:
  name: {rname}
  namespace: {GRAFANA_NS}
spec:
  instanceSelector:
    matchLabels:
      instance: grafana
  folder: {folder}
  allowCrossNamespaceImport: false
  configMapRef:
    name: grafana-dashboard-{rname}
    key: {fname}
""")
    write(p("grafana", "vendor", sub, "grafanadashboards.yaml"),
          f"# 원본: vendor/{sub}/ (SOURCES.md). ${{DS_PROMETHEUS}} → 데이터 소스 uid \"{args.grafana_ds_uid}\" 로 바꿈\n" + "".join(crs))
    write(p("grafana", "vendor", sub, "kustomization.yaml"),
          "apiVersion: kustomize.config.k8s.io/v1beta1\nkind: Kustomization\n"
          f"namespace: {GRAFANA_NS}\ngeneratorOptions:\n  disableNameSuffixHash: true\nconfigMapGenerator:\n" + "".join(cms) +
          "resources:\n  - grafanadashboards.yaml\n")
write(p("grafana", "vendor", "kustomization.yaml"),
      "# 공개 Grafana 대시보드 (vLLM, NVIDIA DCGM 4.8.4, llm-d). 필요한 것만 하위 폴더로 적용해도 된다\n" +
      kustomization(["vllm", "nvidia-dcgm", "llm-d"]))
copytree(os.path.join(ROOT, "vendor"), p("vendor-src"))   # 가공 전 원본과 출처(SOURCES.md)

# ── 4. 알림 규칙 (rhoai-serving-gitops 사본) ──
alerts = []
for ns in ("kbl-maas", "kbl-models"):
    src = os.path.join(GITOPS, "ops", ns, "60-prometheusrule-llm-serving.yaml")
    copy(src, p("alerts", f"prometheusrule-llm-serving-{ns}.yaml"))
    alerts.append(f"prometheusrule-llm-serving-{ns}.yaml")
write(p("alerts", "kustomization.yaml"),
      "# 모델 서빙 알림 (UWM 이 평가). rhoai-serving-gitops 로 이미 관리하면 적용하지 않는다\n" + kustomization(alerts))

# ── 5. 도구 (쿼리 검증), 문서 ──
for f in ("validate_queries.py", "dashgen.py", "dash_model_serving.py", "dash_maas_usage.py"):
    copy(os.path.join(ROOT, "scripts", f), p("tools", f))
copytree(os.path.join(ROOT, "docs"), p("docs"))


# ── 6. VERSION, SHA256SUMS ──
def git_rev(path):
    try:
        return subprocess.run(["git", "-C", path, "log", "-1", "--format=%h %cs %s"],
                              capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return "unknown"


today = datetime.date.today().isoformat()
write(p("VERSION"), f"""bundle: {NAME}
built: {today}
기준: RHOAI Self-Managed 3.5, OpenShift 4.22, COO 1.5, Grafana Operator v5
alerts 출처 (rhoai-serving-gitops): {git_rev(GITOPS)}
공개 대시보드: vendor-src/SOURCES.md
Grafana 공개 대시보드 데이터 소스 uid: {args.grafana_ds_uid}
""")

files = []
for dp, _, fns in os.walk(OUT):
    for fn in fns:
        if fn != "SHA256SUMS":
            files.append(os.path.relpath(os.path.join(dp, fn), OUT))
with open(p("SHA256SUMS"), "w") as f:
    for rel in sorted(files):
        f.write(f"{hashlib.sha256(open(p(rel), 'rb').read()).hexdigest()}  {rel}\n")

if args.tar:
    tgz = os.path.join(OUT_PARENT, f"{NAME}-{today}.tar.gz")
    with tarfile.open(tgz, "w:gz") as t:
        t.add(OUT, arcname=NAME)
    h = hashlib.sha256(open(tgz, "rb").read()).hexdigest()
    write(tgz + ".sha256", f"{h}  {os.path.basename(tgz)}\n")
    print("tar:", tgz)
print("ok:", OUT, f"({len(files)} files)")
