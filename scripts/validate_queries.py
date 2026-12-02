#!/usr/bin/env python3
"""대시보드 정의의 모든 PromQL 을 실제 Prometheus 에 instant query 로 실행해 본다 (조회만 함).

사용:
  python3 scripts/validate_queries.py dash_model_serving ocp     # OpenShift Thanos Querier (route)
  python3 scripts/validate_queries.py dash_maas_usage rhoai      # RHOAI Prometheus (API 서버 Service proxy → data-science Thanos Querier)
변수는 모두 ".*", $__range=RANGE(기본 6h), $__rate_interval=5m 로 바꿔 실행한다.
결과: 쿼리마다 status / series 수 / 앞쪽 값. error 가 있으면 종료 코드 1.

접속: 현재 kubeconfig 의 토큰과 API 서버 주소를 쓴다 (`oc config view`, 네트워크 불필요).
      HTTP 요청은 /usr/bin/curl 로 보낸다. macOS 에서 터미널 앱에 "로컬 네트워크" 권한이 없으면
      oc 같은 일반 바이너리는 사설망에 못 나가지만 시스템 curl 은 나갈 수 있다.
"""
import importlib, json, os, subprocess, sys, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
mod, backend = sys.argv[1], sys.argv[2]
d = importlib.import_module(mod).d
RANGE = os.environ.get("RANGE", "6h")
CURL = "/usr/bin/curl" if os.path.exists("/usr/bin/curl") else "curl"


def kc(path):
    return subprocess.run(["oc", "config", "view", "--raw", "--minify", "-o", f"jsonpath={path}"],
                          capture_output=True, text=True, check=True).stdout.strip()


TOKEN = kc("{.users[0].user.token}")
SERVER = kc("{.clusters[0].cluster.server}")
if not TOKEN:
    sys.exit("kubeconfig 에 토큰이 없다. oc login 을 먼저 한다")


def get(url, params=None):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    out = subprocess.run([CURL, "-sk", "--max-time", "60", "-H", f"Authorization: Bearer {TOKEN}", url],
                         capture_output=True, text=True).stdout
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return {"status": "error", "error": out[:200] or "빈 응답 (연결 실패?)"}


if backend == "ocp":
    host = get(f"{SERVER}/apis/route.openshift.io/v1/namespaces/openshift-monitoring/routes/thanos-querier")["spec"]["host"]
    base = f"https://{host}/api/v1/query"
else:
    base = (f"{SERVER}/api/v1/namespaces/redhat-ods-monitoring/services/"
            "thanos-querier-data-science-thanos-querier:10902/proxy/api/v1/query")


def query(e):
    return get(base, {"query": e})


bad = 0
for r in d.rows:
    for p in r.panels:
        for q in p.queries:
            e = q.expr
            for v in d.variables:
                e = e.replace(f"${v.name}", ".*")
            e = e.replace("$__range", RANGE).replace("$__rate_interval", "5m")
            res = query(e)
            if res.get("status") != "success":
                bad += 1
                print(f"ERROR {p.id} [{q.name or q.legend}]: {res.get('error')}")
                continue
            rs = res["data"]["result"]
            vals = [x["value"][1] for x in rs][:3]
            print(f"ok    {p.id:15s} {len(rs):3d} series {vals}  {q.name or q.legend}"[:150])
sys.exit(1 if bad else 0)
