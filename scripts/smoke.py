"""End-to-end smoke test over the real HTTP API.

Runs the whole workflow: upload -> profile -> mapping -> cleaning -> EDA ->
statistics -> domain analytics -> insights -> simulation -> ML -> reports,
plus workspace isolation and error handling.
"""

from __future__ import annotations

import io
import json
import sys
import traceback

from fastapi.testclient import TestClient

from backend.app.main import app

KEY = "smoke-test-workspace-key-0001"
OTHER = "another-workspace-key-0000002"
HEADERS = {"X-Workspace-Key": KEY}

failures: list[str] = []
checks = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global checks
    checks += 1
    if condition:
        print(f"  ok   {name}")
    else:
        failures.append(f"{name} {detail}")
        print(f"  FAIL {name} {detail}")


def call(client, method, url, **kwargs):
    response = getattr(client, method)(url, headers=HEADERS, **kwargs)
    return response


def main() -> int:
    client = TestClient(app, raise_server_exceptions=False)

    print("health + meta")
    r = client.get("/api/health")
    check("health", r.status_code == 200 and r.json()["status"] == "ok", r.text[:200])
    r = client.get("/api/meta")
    check("meta", r.status_code == 200 and "roles" in r.json(), r.text[:200])

    print("auth isolation")
    r = client.get("/api/datasets")
    check("missing key rejected", r.status_code == 401, str(r.status_code))

    print("demo dataset")
    r = call(client, "post", "/api/datasets/demo")
    check("demo install", r.status_code == 200, r.text[:400])
    if r.status_code != 200:
        return 1
    demo = r.json()
    dataset_id = demo["id"]
    check("demo has 7 tables", len(demo["table_details"]) == 7, str(len(demo["table_details"])))
    check("demo row count", demo["rows"] > 900, str(demo["rows"]))
    harvest = next(t for t in demo["table_details"] if t["name"] == "harvest")
    sales = next(t for t in demo["table_details"] if t["name"] == "sales")
    check("harvest profiled", harvest["n_rows"] == 375, str(harvest["n_rows"]))
    check("quality score present", isinstance(harvest["quality"].get("score"), (int, float)),
          json.dumps(harvest["quality"])[:300])
    check("relationships detected", len([r_ for t in demo["table_details"] for r_ in t["relationships"]]) >= 3,
          str(len([r_ for t in demo["table_details"] for r_ in t["relationships"]])))
    check("agriculture detected", demo["domain"] == "agriculture", demo["domain"])
    roles = {c["name"]: c["role"] for c in harvest["columns"]}
    check("role inference area", roles.get("acres_allocated") == "area", str(roles))
    check("role inference quantity", roles.get("harvested_kg") == "quantity", str(roles))

    print("other workspace cannot see it")
    r = client.get(f"/api/datasets/{dataset_id}", headers={"X-Workspace-Key": OTHER})
    check("cross-workspace 404", r.status_code == 404, str(r.status_code))

    print("rows + search + sort")
    r = call(client, "get", f"/api/datasets/{dataset_id}/tables/sales/rows",
             params={"limit": 5, "offset": 0, "sort": "revenue", "order": "desc"})
    check("pagination", r.status_code == 200 and len(r.json()["rows"]) == 5, r.text[:300])
    rows = r.json()["rows"]
    check("sorted desc", rows[0]["revenue"] >= rows[-1]["revenue"])
    check("total count", r.json()["total"] == 592, str(r.json()["total"]))
    r = call(client, "get", f"/api/datasets/{dataset_id}/tables/sales/rows", params={"search": "Paid", "limit": 3})
    check("search filter", r.status_code == 200 and r.json()["total"] > 0, r.text[:300])

    print("cleaning")
    r = call(client, "post", f"/api/datasets/{dataset_id}/clean",
             json={"table_name": "sales", "operation": "fill_missing",
                   "params": {"column": "discount_amount", "strategy": "median"}, "preview": True})
    check("clean preview", r.status_code == 200 and r.json()["applied"] is False, r.text[:400])
    r = call(client, "post", f"/api/datasets/{dataset_id}/clean",
             json={"table_name": "sales", "operation": "drop_duplicates", "params": {}, "preview": False})
    check("clean apply", r.status_code == 200 and r.json()["applied"] is True, r.text[:400])
    r = call(client, "get", f"/api/datasets/{dataset_id}/lineage")
    check("lineage recorded", r.status_code == 200 and len(r.json()["steps"]) >= 2, r.text[:300])

    print("mappings")
    r = call(client, "put", f"/api/datasets/{dataset_id}/mappings",
             json={"mappings": [{"table_name": "harvest", "column": "rejected_kg", "role": "grade"}]})
    check("mapping override", r.status_code == 200, r.text[:300])

    print("EDA")
    r = call(client, "get", f"/api/datasets/{dataset_id}/tables/harvest/eda/overview")
    check("eda overview", r.status_code == 200 and r.json()["overview"]["shape"]["rows"] == 375, r.text[:400])
    r = call(client, "get", f"/api/datasets/{dataset_id}/tables/harvest/eda/univariate", params={"column": "harvested_kg"})
    check("univariate numeric", r.status_code == 200 and r.json()["analysis"]["stats"]["mean"] > 0, r.text[:300])
    r = call(client, "get", f"/api/datasets/{dataset_id}/tables/sales/eda/univariate", params={"column": "payment_status"})
    check("univariate categorical", r.status_code == 200 and r.json()["analysis"]["kind"] == "categorical", r.text[:300])
    r = call(client, "get", f"/api/datasets/{dataset_id}/tables/sales/eda/correlation")
    check("correlation", r.status_code == 200 and len(r.json()["analysis"]["columns"]) >= 2, r.text[:400])
    r = call(client, "get", f"/api/datasets/{dataset_id}/tables/sales/eda/bivariate",
             params={"x": "quantity_kg", "y": "revenue"})
    check("bivariate", r.status_code == 200 and r.json()["analysis"]["n"] > 100, r.text[:300])
    r = call(client, "get", f"/api/datasets/{dataset_id}/tables/sales/eda/temporal",
             params={"date_column": "invoice_date", "measure": "revenue", "freq": "ME"})
    check("temporal", r.status_code == 200 and len(r.json()["analysis"]["points"]) > 12, r.text[:400])
    r = call(client, "get", f"/api/datasets/{dataset_id}/tables/harvest/eda/groups",
             params={"measure": "harvested_kg", "group": "block_id"})
    check("groups", r.status_code == 200 and len(r.json()["analysis"]["groups"]) == 5, r.text[:400])
    r = call(client, "get", f"/api/datasets/{dataset_id}/tables/harvest/eda/pca")
    check("pca", r.status_code == 200 and r.json()["analysis"]["explained_variance_ratio"], r.text[:300])

    print("statistics")
    r = call(client, "post", f"/api/datasets/{dataset_id}/stats/test",
             json={"table_name": "harvest", "test": "anova", "measure": "harvested_kg", "group": "block_id"})
    check("anova", r.status_code == 200 and 0 <= r.json()["analysis"]["p_value"] <= 1, r.text[:400])
    r = call(client, "post", f"/api/datasets/{dataset_id}/stats/test",
             json={"table_name": "sales", "test": "chi_square", "group": "payment_status", "group_b": "variety_id"})
    check("chi square", r.status_code == 200 and r.json()["analysis"]["test"] == "chi_square", r.text[:400])
    r = call(client, "post", f"/api/datasets/{dataset_id}/stats/regression",
             json={"table_name": "harvest", "target": "harvested_kg",
                   "predictors": ["acres_allocated", "rejected_kg"]})
    check("regression", r.status_code == 200 and 0 <= r.json()["analysis"]["r_squared"] <= 1, r.text[:500])
    r = call(client, "post", f"/api/datasets/{dataset_id}/stats/regression",
             json={"table_name": "harvest", "target": "harvested_kg", "predictors": ["acres_allocated"]})
    reg = r.json()["analysis"]
    check("regression diagnostics", reg["diagnostics"]["durbin_watson"] is not None and reg["vif"], json.dumps(reg)[:300])

    print("domain analytics")
    r = call(client, "get", f"/api/datasets/{dataset_id}/agriculture")
    check("agriculture", r.status_code == 200 and r.json()["available"] is True, r.text[:500])
    ag = r.json()
    check("agri kpis", len(ag["kpis"]) >= 7, str(len(ag["kpis"])))
    check("agri yield computed", any(k["key"] == "yield_per_acre" and k["value"] for k in ag["kpis"]))
    check("agri varieties", len(ag["varieties"]) == 5, str(len(ag["varieties"])))
    check("agri blocks", len(ag["blocks"]) == 5, str(len(ag["blocks"])))
    r = call(client, "get", f"/api/datasets/{dataset_id}/business")
    check("business", r.status_code == 200 and r.json()["available"] is True, r.text[:500])
    biz = r.json()
    check("business revenue", next(k["value"] for k in biz["kpis"] if k["key"] == "revenue") > 0)
    check("customer concentration", biz["concentration"].get("top1_share") is not None, json.dumps(biz["concentration"])[:300])
    check("business trend", len(biz["trend"]) > 12, str(len(biz["trend"])))

    print("insights")
    r = call(client, "get", f"/api/datasets/{dataset_id}/insights")
    check("insights", r.status_code == 200 and r.json()["generated"] > 3, r.text[:500])
    ins = r.json()["insights"]
    check("insights ranked", all(ins[i]["score"] >= ins[i + 1]["score"] for i in range(len(ins) - 1)))
    check("insights grounded", all(isinstance(i["interpretation"], str) and len(i["interpretation"]) > 20 for i in ins))

    print("simulation")
    r = call(client, "post", f"/api/datasets/{dataset_id}/simulate",
             json={"table_name": "sales", "assumptions": {"price_change_pct": 10, "volume_change_pct": -5},
                   "target_metric": "revenue"})
    check("simulate", r.status_code == 200, r.text[:500])
    sim = r.json()["analysis"]
    check("simulate arithmetic", abs(sim["scenario"]["value"] - sim["baseline"]["value"] * 1.10 * 0.95) < 1.0,
          json.dumps(sim)[:400])
    check("tornado", len(sim["tornado"]) >= 3)
    r = call(client, "post", f"/api/datasets/{dataset_id}/simulate",
             json={"table_name": "sales", "assumptions": {}, "target_metric": "revenue", "custom_formula": "1+1"})
    check("formula injection refused", r.status_code == 400, str(r.status_code))

    print("machine learning")
    r = call(client, "post", f"/api/datasets/{dataset_id}/models",
             json={"table_name": "harvest", "task": "regression", "target": "harvested_kg",
                   "features": ["acres_allocated", "block_id", "variety_id"], "algorithm": "random_forest"})
    check("regression model", r.status_code == 200, r.text[:600])
    if r.status_code == 200:
        run = r.json()["run"]
        check("model metrics", "r2" in run["metrics"] and "baseline_rmse" in run["metrics"], json.dumps(run["metrics"]))
        check("feature importance", len(run["diagnostics"].get("feature_importance", [])) == 3)
        check("cv present", run["diagnostics"].get("cross_validation", {}).get("mean") is not None)
        r2 = call(client, "post", f"/api/datasets/{dataset_id}/models/{run['id']}/predict",
                  json={"model_run_id": run["id"],
                        "records": [{"acres_allocated": 1.2, "block_id": "B01", "variety_id": "V01"}]})
        check("predict", r2.status_code == 200 and r2.json()["predictions"][0]["prediction"] > 0, r2.text[:300])

    r = call(client, "post", f"/api/datasets/{dataset_id}/models",
             json={"table_name": "sales", "task": "classification", "target": "payment_status",
                   "features": ["quantity_kg", "price_per_kg", "discount_amount", "variety_id"], "algorithm": "logistic"})
    check("classification model", r.status_code == 200, r.text[:600])
    if r.status_code == 200:
        clf = r.json()["run"]
        check("confusion matrix", len(clf["diagnostics"].get("confusion_matrix", {}).get("matrix", [])) >= 2)

    r = call(client, "post", f"/api/datasets/{dataset_id}/models",
             json={"table_name": "harvest", "task": "clustering", "features": ["acres_allocated", "harvested_kg", "rejected_kg"],
                   "n_clusters": 3})
    check("clustering", r.status_code == 200 and r.json()["result"]["metrics"].get("silhouette") is not None, r.text[:400])

    r = call(client, "post", f"/api/datasets/{dataset_id}/models",
             json={"table_name": "sales", "task": "anomaly", "features": ["quantity_kg", "price_per_kg", "revenue"]})
    check("anomaly", r.status_code == 200 and r.json()["result"]["anomaly_count"] > 0, r.text[:400])

    r = call(client, "post", f"/api/datasets/{dataset_id}/models",
             json={"table_name": "sales", "task": "forecast", "target": "revenue", "time_column": "invoice_date",
                   "horizon": 6, "algorithm": "auto"})
    check("forecast", r.status_code == 200, r.text[:600])
    if r.status_code == 200:
        fc = r.json()["result"]
        check("forecast horizon", len(fc["forecast"]) == 6)
        check("forecast has baseline comparison", any(c["key"] == "naive" for c in fc["comparison"]))

    r = call(client, "post", f"/api/datasets/{dataset_id}/models",
             json={"table_name": "buyers", "task": "regression", "target": "buyer_id",
                   "features": ["buyer_name"]})
    check("unsuitable model refused", r.status_code in (400, 422), str(r.status_code))

    r = call(client, "get", f"/api/datasets/{dataset_id}/models")
    check("model list", r.status_code == 200 and len(r.json()["models"]) >= 4, r.text[:200])

    print("reports")
    for kind, fmt in (("executive", "pdf"), ("business", "xlsx"), ("data_quality", "csv"), ("insights", "json")):
        r = call(client, "get", f"/api/datasets/{dataset_id}/reports/{kind}", params={"fmt": fmt})
        ok = r.status_code == 200 and len(r.content) > 1000
        check(f"report {kind}.{fmt}", ok, f"{r.status_code} {len(r.content)}b {r.text[:200] if not ok else ''}")
    r = call(client, "get", f"/api/datasets/{dataset_id}/reports/agriculture", params={"fmt": "pdf"})
    check("agriculture pdf", r.status_code == 200 and r.content[:4] == b"%PDF", str(r.status_code))

    print("upload flow")
    csv = (
        "order_date,region,product,qty,unit_price,cost,customer\n"
        + "\n".join(
            f"2024-0{(i % 9) + 1}-1{i % 9},Region {i % 3},Product {i % 4},{10 + i},{5 + (i % 7)},"
            f"{3 + (i % 5)},Customer {i % 12}"
            for i in range(120)
        )
    )
    files = [("files", ("orders.csv", io.BytesIO(csv.encode()), "text/csv"))]
    r = client.post(
        "/api/datasets",
        headers=HEADERS,
        files=files,
        data={"name": "Smoke orders", "description": "generated upload"},
    )
    check("upload csv", r.status_code == 200, r.text[:600])
    uploaded_id = r.json().get("id") if r.status_code == 200 else None
    if uploaded_id:
        detail = r.json()
        check("upload business domain", detail["domain"] == "business", detail["domain"])
        roles = {c["name"]: c["role"] for c in detail["table_details"][0]["columns"]}
        check("upload roles", roles.get("unit_price") == "price" and roles.get("qty") in {"quantity", "measure"}, str(roles))
        r = call(client, "get", f"/api/datasets/{uploaded_id}/business")
        check("upload business analytics", r.status_code == 200 and r.json()["available"], r.text[:400])
        r = call(client, "get", f"/api/datasets/{uploaded_id}/agriculture")
        check("agri correctly unavailable", r.status_code == 422, str(r.status_code))

    r = client.post(
        "/api/datasets",
        headers=HEADERS,
        files=[("files", ("bad.txt", io.BytesIO(b"hello"), "text/plain"))],
    )
    check("bad extension rejected", r.status_code == 400, str(r.status_code))
    r = client.post(
        "/api/datasets",
        headers=HEADERS,
        files=[("files", ("empty.csv", io.BytesIO(b""), "text/csv"))],
    )
    check("empty file rejected", r.status_code == 400, str(r.status_code))

    print("deletion")
    if uploaded_id:
        r = call(client, "delete", f"/api/datasets/{uploaded_id}")
        check("delete dataset", r.status_code == 200, r.text[:200])
        r = call(client, "get", f"/api/datasets/{uploaded_id}")
        check("deleted gone", r.status_code == 404)

    print()
    print(f"{checks - len(failures)}/{checks} checks passed")
    if failures:
        print("FAILURES:")
        for f in failures:
            print(" -", f)
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        sys.exit(2)
