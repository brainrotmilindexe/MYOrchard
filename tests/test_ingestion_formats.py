"""Upload formats and HTML reporting, exercised over the HTTP API."""

from __future__ import annotations

import io
import json

import pandas as pd
import pytest

HEADERS = {"X-Workspace-Key": "pytest-formats-workspace-0001"}


def _post(client, filename: str, content: bytes, mime: str = "application/octet-stream"):
    return client.post(
        "/api/datasets",
        headers=HEADERS,
        files=[("files", (filename, io.BytesIO(content), mime))],
        data={"name": f"Format test {filename}", "description": ""},
    )


def test_json_array_of_objects_is_ingested(client):
    records = [
        {"season": "2024-25", "variety": "Alphonso", "quantity_kg": 120.5, "price_per_kg": 3.2},
        {"season": "2024-25", "variety": "Kesar", "quantity_kg": 88.0, "price_per_kg": 2.9},
        {"season": "2025-26", "variety": "Alphonso", "quantity_kg": 140.0, "price_per_kg": 3.5},
    ]
    response = _post(client, "harvest.json", json.dumps(records).encode(), "application/json")
    assert response.status_code == 200, response.text
    dataset = response.json()
    assert dataset["rows"] == 3
    table = dataset["table_details"][0]
    assert {c["name"] for c in table["columns"]} == {"season", "variety", "quantity_kg", "price_per_kg"}
    roles = {c["name"]: c["role"] for c in table["columns"]}
    assert roles["quantity_kg"] == "quantity"


def test_json_object_of_equal_columns_is_ingested(client):
    payload = {"variety": ["Alphonso", "Kesar"], "revenue": [1000.0, 800.0]}
    response = _post(client, "revenue.json", json.dumps(payload).encode(), "application/json")
    assert response.status_code == 200, response.text
    assert response.json()["rows"] == 2


def test_json_ragged_columns_are_refused(client):
    response = _post(
        client,
        "ragged.json",
        json.dumps({"a": [1, 2], "b": [1]}).encode(),
        "application/json",
    )
    assert response.status_code == 400
    assert "different lengths" in response.json()["detail"]


def test_json_without_tabular_shape_is_refused(client):
    response = _post(client, "nested.json", json.dumps({"a": {"b": 1}}).encode(), "application/json")
    assert response.status_code == 400


def test_malformed_json_is_refused(client):
    response = _post(client, "broken.json", b"{not json", "application/json")
    assert response.status_code == 400
    assert "JSON" in response.json()["detail"]


def test_parquet_is_ingested(client):
    frame = pd.DataFrame(
        {
            "order_date": pd.date_range("2025-01-01", periods=5, freq="D"),
            "quantity_kg": [10.0, 12.5, 9.0, 11.0, 13.5],
            "price_per_kg": [2.5, 2.6, 2.4, 2.7, 2.8],
        }
    )
    buffer = io.BytesIO()
    frame.to_parquet(buffer, index=False)
    response = _post(client, "orders.parquet", buffer.getvalue())
    assert response.status_code == 200, response.text
    dataset = response.json()
    assert dataset["rows"] == 5
    roles = {c["name"]: c["role"] for c in dataset["table_details"][0]["columns"]}
    assert roles["price_per_kg"] == "price"


def test_invalid_parquet_is_refused(client):
    response = _post(client, "fake.parquet", b"not a parquet file at all")
    assert response.status_code == 400
    assert "Parquet" in response.json()["detail"]


def test_unsupported_extension_still_refused(client):
    response = _post(client, "notes.txt", b"hello")
    assert response.status_code == 400
    assert "Unsupported file type" in response.json()["detail"]


def test_html_report_is_self_contained_and_states_the_source(client):
    csv = (
        b"order_date,region,product,qty,unit_price\n"
        b"2025-01-05,North,Mango,10,3.0\n"
        b"2025-01-06,South,Mango,12,3.2\n"
        b"2025-02-07,North,Guvava,7,2.5\n"
    )
    dataset = _post(client, "sales.csv", csv, "text/csv").json()
    response = client.get(
        f"/api/datasets/{dataset['id']}/reports/executive",
        headers=HEADERS,
        params={"fmt": "html"},
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/html")
    body = response.text
    assert body.startswith("<!doctype html>")
    assert "MYOrchard" in body
    assert "Methodology and limitations" in body
    # Uploaded data must not be described as synthetic.
    assert "synthetic demonstration data" not in body.lower()


def test_html_report_marks_demo_data_as_synthetic(client):
    request_headers = {"X-Workspace-Key": "pytest-formats-demo-workspace-01"}
    demo = client.post("/api/datasets/demo", headers=request_headers)
    assert demo.status_code == 200, demo.text
    response = client.get(
        f"/api/datasets/{demo.json()['id']}/reports/data_quality",
        headers=request_headers,
        params={"fmt": "html"},
    )
    assert response.status_code == 200
    assert "synthetic demonstration data" in response.text.lower()


@pytest.mark.parametrize("fmt", ["pdf", "xlsx", "csv", "json", "html"])
def test_all_report_formats_are_available(client, fmt):
    csv = b"order_date,revenue\n2025-01-01,100\n2025-02-01,140\n"
    dataset = _post(client, f"report-{fmt}.csv", csv, "text/csv").json()
    response = client.get(
        f"/api/datasets/{dataset['id']}/reports/eda",
        headers=HEADERS,
        params={"fmt": fmt},
    )
    assert response.status_code == 200, response.text
    assert len(response.content) > 100
