"""API integration tests: the complete workflow over HTTP."""

from __future__ import annotations

import io
import json

import pytest

HEADERS = {"X-Workspace-Key": "pytest-api-workspace-key-0001"}


def csv_bytes(rows: int = 120) -> bytes:
    header = "order_date,region,product,qty,unit_price,cost,customer\n"
    body = []
    for i in range(rows):
        month = (i % 12) + 1
        day = (i % 27) + 1
        body.append(
            f"2024-{month:02d}-{day:02d},Region {i % 3},Product {i % 4},"
            f"{10 + (i % 40)},{5 + (i % 7)},{3 + (i % 5)},Customer {i % 12}"
        )
    return (header + "\n".join(body) + "\n").encode()


def upload(client, headers, content: bytes | None = None, filename: str = "orders.csv", name: str = "Orders test"):
    return client.post(
        "/api/datasets",
        headers=headers,
        files=[("files", (filename, io.BytesIO(content if content is not None else csv_bytes()), "text/csv"))],
        data={"name": name, "description": "integration test upload"},
    )


def test_workspace_key_is_required(client):
    assert client.get("/api/datasets").status_code == 401
    assert client.get("/api/datasets", headers={"X-Workspace-Key": "short"}).status_code == 401


def test_full_analytical_workflow(client):
    # ---- upload and profile
    response = upload(client, HEADERS)
    assert response.status_code == 200, response.text
    dataset = response.json()
    dataset_id = dataset["id"]
    assert dataset["tables"] == 1
    assert dataset["rows"] == 120
    assert dataset["domain"] == "business"
    table = dataset["table_details"][0]
    roles = {c["name"]: c["role"] for c in table["columns"]}
    assert roles["unit_price"] == "price"
    assert roles["qty"] == "quantity"
    assert roles["cost"] == "cost"
    assert roles["customer"] == "customer"
    assert table["quality"]["score"] > 50

    # ---- pagination, sorting, search
    rows = client.get(
        f"/api/datasets/{dataset_id}/tables/orders/rows",
        headers=HEADERS,
        params={"limit": 10, "sort": "qty", "order": "desc"},
    )
    assert rows.status_code == 200
    payload = rows.json()
    assert payload["total"] == 120
    assert payload["rows"][0]["qty"] >= payload["rows"][-1]["qty"]

    # ---- cell-level export
    exported = client.get(f"/api/datasets/{dataset_id}/tables/orders/export", headers=HEADERS)
    assert exported.status_code == 200
    assert exported.content.startswith(b"order_date")

    # ---- mapping override is honoured
    mapped = client.put(
        f"/api/datasets/{dataset_id}/mappings",
        headers=HEADERS,
        json={"mappings": [{"table_name": "orders", "column": "region", "role": "segment"}]},
    )
    assert mapped.status_code == 200
    column = next(c for c in mapped.json()["table_details"][0]["columns"] if c["name"] == "region")
    assert column["role"] == "segment"

    # ---- cleaning: preview then apply
    preview = client.post(
        f"/api/datasets/{dataset_id}/clean",
        headers=HEADERS,
        json={"table_name": "orders", "operation": "clip_outliers", "params": {"column": "qty"}, "preview": True},
    )
    assert preview.status_code == 200
    assert preview.json()["applied"] is False

    applied = client.post(
        f"/api/datasets/{dataset_id}/clean",
        headers=HEADERS,
        json={"table_name": "orders", "operation": "drop_duplicates", "params": {}, "preview": False},
    )
    assert applied.status_code == 200
    assert applied.json()["applied"] is True

    lineage = client.get(f"/api/datasets/{dataset_id}/lineage", headers=HEADERS)
    assert lineage.status_code == 200
    assert any(step["operation"] == "drop_duplicates" for step in lineage.json()["steps"])

    # ---- exploratory analysis
    overview = client.get(f"/api/datasets/{dataset_id}/tables/orders/eda/overview", headers=HEADERS)
    assert overview.status_code == 200
    assert overview.json()["overview"]["shape"]["rows"] == 120

    univariate = client.get(
        f"/api/datasets/{dataset_id}/tables/orders/eda/univariate",
        headers=HEADERS,
        params={"column": "qty"},
    )
    assert univariate.status_code == 200
    assert univariate.json()["analysis"]["stats"]["mean"] > 0

    correlation = client.get(f"/api/datasets/{dataset_id}/tables/orders/eda/correlation", headers=HEADERS)
    assert correlation.status_code == 200
    assert "matrix" in correlation.json()["analysis"]

    temporal = client.get(
        f"/api/datasets/{dataset_id}/tables/orders/eda/temporal",
        headers=HEADERS,
        params={"date_column": "order_date", "measure": "qty", "freq": "ME"},
    )
    assert temporal.status_code == 200
    assert len(temporal.json()["analysis"]["points"]) > 1

    # ---- statistics
    test = client.post(
        f"/api/datasets/{dataset_id}/stats/test",
        headers=HEADERS,
        json={"table_name": "orders", "test": "anova", "measure": "qty", "group": "product"},
    )
    assert test.status_code == 200
    assert 0 <= test.json()["analysis"]["p_value"] <= 1

    regression = client.post(
        f"/api/datasets/{dataset_id}/stats/regression",
        headers=HEADERS,
        json={"table_name": "orders", "target": "qty", "predictors": ["unit_price", "cost"]},
    )
    assert regression.status_code == 200
    assert 0 <= regression.json()["analysis"]["r_squared"] <= 1

    # ---- domain modules decide availability honestly
    business = client.get(f"/api/datasets/{dataset_id}/business", headers=HEADERS)
    assert business.status_code == 200
    assert business.json()["available"] is True
    assert any(k["key"] == "revenue" and k["value"] > 0 for k in business.json()["kpis"])

    agriculture = client.get(f"/api/datasets/{dataset_id}/agriculture", headers=HEADERS)
    assert agriculture.status_code == 422, "a generic sales table must not be treated as crop production"

    # ---- discoveries
    discoveries = client.get(f"/api/datasets/{dataset_id}/insights", headers=HEADERS)
    assert discoveries.status_code == 200
    assert discoveries.json()["generated"] >= 1
    assert all(i["method"] for i in discoveries.json()["insights"])

    # ---- simulation
    simulation = client.post(
        f"/api/datasets/{dataset_id}/simulate",
        headers=HEADERS,
        json={"table_name": "orders", "target_metric": "revenue", "assumptions": {"price_change_pct": 10}},
    )
    assert simulation.status_code == 200
    result = simulation.json()["analysis"]
    base = result["baseline"]["value"]
    assert result["scenario"]["value"] == pytest.approx(base * 1.1, rel=1e-6)

    # ---- machine learning
    model = client.post(
        f"/api/datasets/{dataset_id}/models",
        headers=HEADERS,
        json={
            "table_name": "orders",
            "task": "regression",
            "target": "qty",
            "features": ["unit_price", "cost", "region"],
            "algorithm": "random_forest",
        },
    )
    assert model.status_code == 200, model.text
    run = model.json()["run"]
    assert "r2" in run["metrics"]
    assert run["diagnostics"]["feature_importance"]

    prediction = client.post(
        f"/api/datasets/{dataset_id}/models/{run['id']}/predict",
        headers=HEADERS,
        json={"model_run_id": run["id"], "records": [{"unit_price": 7, "cost": 4, "region": "Region 1"}]},
    )
    assert prediction.status_code == 200
    assert prediction.json()["predictions"][0]["prediction"] > 0

    models = client.get(f"/api/datasets/{dataset_id}/models", headers=HEADERS)
    assert len(models.json()["models"]) == 1

    # ---- reports in every format
    pdf = client.get(f"/api/datasets/{dataset_id}/reports/executive", headers=HEADERS, params={"fmt": "pdf"})
    assert pdf.status_code == 200
    assert pdf.content[:4] == b"%PDF"
    assert len(pdf.content) > 5000

    xlsx = client.get(f"/api/datasets/{dataset_id}/reports/business", headers=HEADERS, params={"fmt": "xlsx"})
    assert xlsx.status_code == 200
    assert xlsx.content[:2] == b"PK"

    csv_report = client.get(f"/api/datasets/{dataset_id}/reports/data_quality", headers=HEADERS, params={"fmt": "csv"})
    assert csv_report.status_code == 200
    assert b"quality" in csv_report.content

    listed = client.get(f"/api/datasets/{dataset_id}/reports", headers=HEADERS)
    assert len(listed.json()["reports"]) >= 3

    # ---- deletion removes the dataset
    deleted = client.delete(f"/api/datasets/{dataset_id}", headers=HEADERS)
    assert deleted.status_code == 200
    assert client.get(f"/api/datasets/{dataset_id}", headers=HEADERS).status_code == 404


def test_datasets_are_isolated_between_workspaces(client):
    created = upload(client, HEADERS, name="Private dataset")
    dataset_id = created.json()["id"]
    other = {"X-Workspace-Key": "pytest-other-workspace-key-0002"}
    assert client.get(f"/api/datasets/{dataset_id}", headers=other).status_code == 404
    assert client.delete(f"/api/datasets/{dataset_id}", headers=other).status_code == 404
    listing = client.get("/api/datasets", headers=other).json()["datasets"]
    assert all(d["id"] != dataset_id for d in listing)
    client.delete(f"/api/datasets/{dataset_id}", headers=HEADERS)


def test_upload_validation(client):
    bad_type = upload(client, HEADERS, b"hello", filename="notes.txt")
    assert bad_type.status_code == 400
    empty = upload(client, HEADERS, b"", filename="empty.csv")
    assert empty.status_code == 400
    garbage = upload(client, HEADERS, b"\x00\x01\x02binary", filename="weird.csv")
    assert garbage.status_code in (400, 500)


def test_unsuitable_ml_request_is_refused(client):
    tiny = b"a,b\n" + b"".join(f"{i},{i * 2}\n".encode() for i in range(5))
    created = upload(client, HEADERS, tiny, name="Tiny")
    dataset_id = created.json()["id"]
    response = client.post(
        f"/api/datasets/{dataset_id}/models",
        headers=HEADERS,
        json={"table_name": created.json()["table_details"][0]["name"], "task": "regression", "target": "b", "features": ["a"]},
    )
    assert response.status_code == 422
    assert "at least" in response.json()["detail"]
    client.delete(f"/api/datasets/{dataset_id}", headers=HEADERS)


def test_formula_injection_is_refused(client):
    created = upload(client, HEADERS)
    dataset_id = created.json()["id"]
    response = client.post(
        f"/api/datasets/{dataset_id}/simulate",
        headers=HEADERS,
        json={"table_name": "orders", "target_metric": "revenue", "assumptions": {}, "custom_formula": "__import__('os').system('id')"},
    )
    assert response.status_code == 400
    client.delete(f"/api/datasets/{dataset_id}", headers=HEADERS)


def test_unknown_resources_and_reports(client):
    assert client.get("/api/datasets/deadbeef", headers=HEADERS).status_code == 404
    created = upload(client, HEADERS)
    dataset_id = created.json()["id"]
    assert client.get(f"/api/datasets/{dataset_id}/reports/nonsense", headers=HEADERS).status_code == 404
    assert client.get(f"/api/datasets/{dataset_id}/tables/missing/rows", headers=HEADERS).status_code == 404
    client.delete(f"/api/datasets/{dataset_id}", headers=HEADERS)


def test_demo_dataset_supports_full_agricultural_stack(client, demo):
    headers = demo["headers"]
    dataset = demo["dataset"]
    dataset_id = dataset["id"]
    assert dataset["source"] == "demo"
    assert dataset["domain"] == "agriculture"
    assert len(dataset["table_details"]) == 7

    agriculture = client.get(f"/api/datasets/{dataset_id}/agriculture", headers=headers)
    assert agriculture.status_code == 200
    body = agriculture.json()
    assert body["available"] is True
    assert any(k["key"] == "yield_per_acre" and k["value"] for k in body["kpis"])
    assert len(body["blocks"]) == 5
    assert len(body["varieties"]) == 5

    business = client.get(f"/api/datasets/{dataset_id}/business", headers=headers)
    assert business.status_code == 200
    assert business.json()["concentration"]["top1_share"] > 0

    insights = client.get(f"/api/datasets/{dataset_id}/insights", headers=headers)
    assert insights.status_code == 200
    assert insights.json()["generated"] >= 3

    forecast = client.post(
        f"/api/datasets/{dataset_id}/models",
        headers=headers,
        json={"table_name": "sales", "task": "forecast", "target": "revenue", "time_column": "invoice_date", "horizon": 6, "algorithm": "auto"},
    )
    assert forecast.status_code == 200, forecast.text
    assert len(forecast.json()["result"]["forecast"]) == 6

    report = client.get(f"/api/datasets/{dataset_id}/reports/agriculture", headers=headers, params={"fmt": "pdf"})
    assert report.status_code == 200
    assert report.content[:4] == b"%PDF"

    demo_rows = client.get(f"/api/datasets/{dataset_id}", headers=headers)
    assert json.dumps(demo_rows.json())[:1] == "{"
