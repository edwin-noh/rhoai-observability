#!/usr/bin/env python3
"""패널 정의 하나로 Perses(PersesDashboard CR YAML)와 Grafana(dashboard JSON)를 함께 만드는 작은 생성기.

- 두 도구의 PromQL 이 항상 같도록 패널·쿼리는 한 곳(각 dashboards/*.py)에서만 정의한다
- README.md 의 <!-- PROMQL:BEGIN --> ~ <!-- PROMQL:END --> 사이에 사용 PromQL 목록을 채운다
- 표준 라이브러리만 쓴다 (PyYAML 없음)
"""
import json
import re
from dataclasses import dataclass, field

# Perses 단위 → Grafana 단위
UNIT_GRAFANA = {
    "decimal": "short", "percent-decimal": "percentunit", "percent": "percent",
    "seconds": "s", "milliseconds": "ms", "bytes": "bytes", "bytes/sec": "Bps",
}


@dataclass
class Q:
    expr: str
    legend: str = ""
    name: str = ""          # 표(table)에서 열 이름


@dataclass
class Panel:
    id: str
    title: str
    desc: str
    kind: str               # stat | ts | table
    queries: list
    unit: str = "decimal"
    width: int = 6
    decimals: int = None
    stacked: bool = False
    ymax: float = None
    threshold: float = None  # 빨간 기준선 / stat 의 빨간 임계값
    group_by: list = field(default_factory=list)  # table: 행을 구분하는 라벨


@dataclass
class Row:
    title: str
    panels: list


@dataclass
class Var:
    name: str
    title: str
    label: str
    matcher: str


@dataclass
class Dashboard:
    name: str               # Perses 이름 / Grafana uid
    title: str
    desc: str
    perses_ds: str          # PersesDatasource 이름
    grafana_ds: str         # Grafana datasource uid
    variables: list
    rows: list
    duration: str = "6h"


# ───────────────────────── Perses ─────────────────────────
def _pq(d, q):
    spec = {"datasource": {"kind": "PrometheusDatasource", "name": d.perses_ds}, "query": q.expr}
    if q.legend:
        spec["seriesNameFormat"] = q.legend
    return {"kind": "TimeSeriesQuery", "spec": {"plugin": {"kind": "PrometheusTimeSeriesQuery", "spec": spec}}}


def _perses_panel(d, p):
    disp = {"name": p.title, "description": p.desc}
    if p.kind == "stat":
        fmt = {"unit": p.unit}
        if p.decimals is not None:
            fmt["decimalPlaces"] = p.decimals
        spec = {"calculation": "last-number", "format": fmt}
        if p.threshold is not None:
            spec["thresholds"] = {"steps": [{"value": p.threshold, "color": "#e5484d"}]}
        plugin = {"kind": "StatChart", "spec": spec}
    elif p.kind == "ts":
        y = {"format": {"unit": p.unit}, "min": 0}
        if p.ymax is not None:
            y["max"] = p.ymax
        visual = {"areaOpacity": 0.3 if p.stacked else 0, "connectNulls": False, "display": "line", "lineWidth": 1.5}
        if p.stacked:
            visual["stack"] = "all"
        spec = {"legend": {"mode": "list", "position": "bottom", "values": []}, "visual": visual, "yAxis": y}
        if p.threshold is not None:
            spec["thresholds"] = {"steps": [{"value": p.threshold, "color": "#e5484d", "name": "기준"}]}
        plugin = {"kind": "TimeSeriesChart", "spec": spec}
    else:  # table: 쿼리 i 의 값 열 이름은 "value #i"
        cols = [{"name": "timestamp", "hide": True}]
        cols += [{"name": l, "header": l, "enableSorting": True} for l in p.group_by]
        for i, q in enumerate(p.queries, 1):
            unit = q.legend or p.unit   # table 은 legend 자리에 열 단위를 둔다
            cols.append({"name": f"value #{i}", "header": q.name, "enableSorting": True,
                         "format": {"unit": unit, "decimalPlaces": 2}})
        plugin = {"kind": "Table", "spec": {"columnSettings": cols, "defaultColumnHidden": True}}
    queries = [_pq(d, Q(q.expr)) if p.kind == "table" else _pq(d, q) for q in p.queries]
    return {"kind": "Panel", "spec": {"display": disp, "plugin": plugin, "queries": queries}}


def _height(p):
    return {"stat": 4, "ts": 8, "table": 9}[p.kind]


def perses(d):
    panels, layouts = {}, []
    for r in d.rows:
        items, x, y, rowh = [], 0, 0, 0
        for p in r.panels:
            panels[p.id] = _perses_panel(d, p)
            if x + p.width > 24:
                x, y, rowh = 0, y + rowh, 0
            items.append({"x": x, "y": y, "width": p.width, "height": _height(p),
                          "content": {"$ref": f"#/spec/panels/{p.id}"}})
            x += p.width
            rowh = max(rowh, _height(p))
        layouts.append({"kind": "Grid", "spec": {"display": {"title": r.title, "collapse": {"open": True}}, "items": items}})
    variables = [{"kind": "ListVariable", "spec": {
        "name": v.name, "display": {"name": v.title},
        "allowAllValue": True, "allowMultiple": True, "customAllValue": ".*", "defaultValue": "$__all",
        "plugin": {"kind": "PrometheusLabelValuesVariable", "spec": {
            "datasource": {"kind": "PrometheusDatasource", "name": d.perses_ds},
            "labelName": v.label, "matchers": [v.matcher]}}}} for v in d.variables]
    return {"apiVersion": "perses.dev/v1alpha2", "kind": "PersesDashboard",
            "metadata": {"name": d.name, "namespace": "kbl-observability"},
            "spec": {"config": {"display": {"name": d.title, "description": d.desc},
                                "duration": d.duration, "refreshInterval": "1m",
                                "variables": variables, "panels": panels, "layouts": layouts}}}


# ───────────────────────── Grafana ─────────────────────────
def grafana(d):
    ds = {"type": "prometheus", "uid": d.grafana_ds}
    out, gid, y = [], 1, 0
    for r in d.rows:
        out.append({"type": "row", "title": r.title, "collapsed": False, "id": gid,
                    "gridPos": {"h": 1, "w": 24, "x": 0, "y": y}, "panels": []})
        gid, y = gid + 1, y + 1
        x, rowh = 0, 0
        for p in r.panels:
            if x + p.width > 24:
                x, y, rowh = 0, y + rowh, 0
            h = _height(p)
            gp = {"h": h, "w": p.width, "x": x, "y": y}
            x += p.width
            rowh = max(rowh, h)
            refs = [chr(65 + i) for i in range(len(p.queries))]
            base = {"id": gid, "title": p.title, "description": p.desc, "datasource": ds, "gridPos": gp}
            gid += 1
            unit = UNIT_GRAFANA.get(p.unit, p.unit)
            if p.kind == "table":
                targets = [{"refId": rf, "datasource": ds, "expr": q.expr, "instant": True,
                            "range": False, "format": "table"} for rf, q in zip(refs, p.queries)]
                rename = {f"Value #{rf}": q.name for rf, q in zip(refs, p.queries)}
                overrides = [{"matcher": {"id": "byName", "options": q.name},
                              "properties": [{"id": "unit", "value": UNIT_GRAFANA.get(q.legend or p.unit, q.legend or p.unit)},
                                             {"id": "decimals", "value": 2}]} for q in p.queries]
                keep = set(p.group_by) | set(rename)
                out.append({**base, "type": "table", "targets": targets,
                            "fieldConfig": {"defaults": {}, "overrides": overrides},
                            "transformations": [
                                {"id": "merge", "options": {}},
                                {"id": "filterFieldsByName", "options": {"include": {"names": sorted(keep)}}},
                                {"id": "organize", "options": {"renameByName": rename,
                                                               "indexByName": {n: i for i, n in enumerate(p.group_by + list(rename))}}}]})
                continue
            targets = [{"refId": rf, "datasource": ds, "expr": q.expr, "legendFormat": q.legend or "__auto",
                        "range": True} for rf, q in zip(refs, p.queries)]
            steps = [{"color": "green", "value": None}]
            if p.threshold is not None:
                steps.append({"color": "red", "value": p.threshold})
            defaults = {"unit": unit, "min": 0, "thresholds": {"mode": "absolute", "steps": steps}}
            if p.decimals is not None:
                defaults["decimals"] = p.decimals
            if p.kind == "stat":
                out.append({**base, "type": "stat", "targets": targets,
                            "fieldConfig": {"defaults": defaults, "overrides": []},
                            "options": {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
                                        "colorMode": "value", "graphMode": "none", "textMode": "value"}})
            else:
                if p.ymax is not None:
                    defaults["max"] = p.ymax
                custom = {"drawStyle": "line", "lineWidth": 1, "fillOpacity": 30 if p.stacked else 0,
                          "stacking": {"mode": "normal" if p.stacked else "none"}, "showPoints": "never",
                          "thresholdsStyle": {"mode": "line" if p.threshold is not None else "off"}}
                defaults["custom"] = custom
                out.append({**base, "type": "timeseries", "targets": targets,
                            "fieldConfig": {"defaults": defaults, "overrides": []},
                            "options": {"legend": {"displayMode": "list", "placement": "bottom"},
                                        "tooltip": {"mode": "multi"}}})
        y += rowh
    templ = [{"name": v.name, "label": v.title, "type": "query", "datasource": ds,
              "query": {"query": f"label_values({v.matcher}, {v.label})", "refId": "V"},
              "definition": f"label_values({v.matcher}, {v.label})",
              "includeAll": True, "multi": True, "allValue": ".*", "refresh": 2, "sort": 1,
              "current": {"selected": True, "text": "All", "value": "$__all"}} for v in d.variables]
    return {"uid": d.name, "title": d.title, "description": d.desc, "editable": True,
            "schemaVersion": 39, "tags": ["kbl", "rhoai"], "time": {"from": f"now-{d.duration}", "to": "now"},
            "refresh": "1m", "templating": {"list": templ}, "panels": out}


# ───────────────────────── 출력 ─────────────────────────
def _scalar(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if v is None:
        return "null"
    if isinstance(v, (int, float)):
        return json.dumps(v)
    if isinstance(v, (dict, list)):
        return "{}" if isinstance(v, dict) else "[]"
    return json.dumps(v, ensure_ascii=False)


def to_yaml(o, ind=0):
    pad, out = "  " * ind, []
    if isinstance(o, dict):
        for k, v in o.items():
            key = k if re.fullmatch(r"[A-Za-z0-9_.\-]+", k) else json.dumps(k, ensure_ascii=False)
            if isinstance(v, (dict, list)) and v:
                out.append(f"{pad}{key}:")
                out += to_yaml(v, ind + 1)
            else:
                out.append(f"{pad}{key}: {_scalar(v)}")
    else:
        for v in o:
            if isinstance(v, (dict, list)) and v:
                sub = to_yaml(v, ind + 1)
                out.append(f"{pad}- {sub[0].lstrip()}")
                out += sub[1:]
            else:
                out.append(f"{pad}- {_scalar(v)}")
    return out


def promql_md(d):
    lines = [f"> 생성: `scripts/dashgen.py` (`{d.name}`). 변수 `$namespace` 등은 대시보드 변수, `$__range`/`$__rate_interval` 은 도구 내장 변수다.", ""]
    for r in d.rows:
        lines.append(f"### {r.title}")
        for p in r.panels:
            lines.append(f"- **{p.title}** — {p.desc}")
            for q in p.queries:
                tag = f" ({q.name})" if q.name else (f" ({q.legend})" if q.legend and p.kind != 'table' else "")
                if tag:
                    lines += [f"  -{tag}", "    ```promql", "    " + q.expr.strip().replace("\n", "\n    "), "    ```"]
                else:
                    lines += ["  ```promql", "  " + q.expr.strip().replace("\n", "\n  "), "  ```"]
        lines.append("")
    lines.append("### 변수")
    for v in d.variables:
        lines.append(f"- `{v.name}` ({v.title}): `label_values({v.matcher}, {v.label})`")
    return "\n".join(lines)


def write_all(d, folder, promql_doc, title):
    """folder/perses/dashboard.yaml, folder/grafana/<name>.json, promql_doc(PromQL 목록 문서)를 쓴다."""
    import os
    os.makedirs(f"{folder}/perses", exist_ok=True)
    os.makedirs(f"{folder}/grafana", exist_ok=True)
    head = f"# 생성 파일: scripts/dashgen.py ({d.name}). 직접 고치지 않는다\n"
    with open(f"{folder}/perses/dashboard.yaml", "w") as f:
        f.write(head + "\n".join(to_yaml(perses(d))) + "\n")
    with open(f"{folder}/grafana/{d.name}.json", "w") as f:
        json.dump(grafana(d), f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.makedirs(os.path.dirname(promql_doc), exist_ok=True)
    with open(promql_doc, "w") as f:
        f.write(f"# {title}: 사용 PromQL\n\n" + promql_md(d) + "\n")
