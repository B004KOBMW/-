import math
import time

import numpy as np
import pytest

API = "/api/v1"


def test_login_fail(client):
    r = client.post(f"{API}/auth/login", json={"username": "manager", "password": "wrong"})
    assert r.status_code == 401


def test_unauthorized(client):
    assert client.get(f"{API}/products").status_code == 401


@pytest.mark.parametrize("who,method,path,code", [
    ("director", "post", "/forecasts", 403),        # руководитель – только чтение
    ("admin", "get", "/reports/kpi", 403),           # администратор – без коммерческих данных
    ("manager", "get", "/data/quality", 403),        # менеджер не управляет данными
    ("manager", "get", "/admin/users", 403),
    ("analyst", "get", "/admin/users", 403),
])
def test_rbac(client, request, who, method, path, code):
    headers = request.getfixturevalue(who)
    r = getattr(client, method)(API + path, headers=headers, **({"json": {}} if method == "post" else {}))
    assert r.status_code == code


def test_seeded_data_and_model(client, analyst):
    stats = client.get(f"{API}/data/stats", headers=analyst).json()
    assert stats["sales_rows"] > 40000 and stats["products"] == 28 and stats["stores"] == 7
    models = client.get(f"{API}/models", headers=analyst).json()
    assert any(m["is_active"] for m in models)
    assert all(m["mape"] is not None for m in models)


def test_quality_report(client, analyst):
    q = client.get(f"{API}/data/quality", headers=analyst).json()
    assert q["series"] == 68 and "outliers" in q["summary"]


def test_import_cleaning(client, analyst):
    csv = ("date,sku,store,quantity,stock_left\n"
           "2026-11-30,MLK-001,ALM-01,10,5\n"
           "2026-11-30,MLK-001,ALM-01,5,5\n"      # дубликат – суммируется
           "2026-11-29,MLK-001,ALM-01,-3,5\n"     # отрицательное – отклоняется
           "bad-date,MLK-001,ALM-01,4,1\n")       # ошибка формата
    r = client.post(f"{API}/data/import", headers=analyst, files={"file": ("s.csv", csv.encode(), "text/csv")})
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["data_type"] == "sales" and res["rows_loaded"] == 1 and res["rows_rejected"] == 2
    log = client.get(f"{API}/data/imports", headers=analyst).json()
    assert log[0]["source"] == "s.csv"


def test_import_bad_file(client, analyst):
    r = client.post(f"{API}/data/import", headers=analyst, files={"file": ("x.csv", b"a,b\n1,2\n", "text/csv")})
    assert r.status_code == 400


@pytest.mark.parametrize("horizon", [7, 14, 30, 90])
def test_forecast_horizons(client, manager, horizon):
    r = client.post(f"{API}/forecasts", headers=manager, json={"horizon_days": horizon, "store_id": 1})
    assert r.status_code == 200, r.text
    fid = r.json()["id"]
    f = client.get(f"{API}/forecasts/{fid}?product_id=1&store_id=1", headers=manager).json()
    c = f["chart"]
    assert len(c["dates"]) == horizon
    for i in range(horizon):
        assert c["lower_95"][i] <= c["lower_80"][i] <= c["pred"][i] <= c["upper_80"][i] <= c["upper_95"][i]
    row = f["series"][0]
    assert len(row["daily"]) == horizon and len(row["history"]) == horizon and row["change_pct"] is not None
    assert f["backtest"] is not None and len(f["series"]) == 12  # магазин 1 – продуктовый, 12 товаров


def test_forecast_speed_all_series(client, manager):
    t = time.time()
    r = client.post(f"{API}/forecasts", headers=manager, json={"horizon_days": 30})
    assert r.status_code == 200
    assert time.time() - t < 60


def test_recommendations_formula(client, manager):
    data = client.get(f"{API}/recommendations", headers=manager).json()
    products = {p["id"]: p for p in client.get(f"{API}/products", headers=manager).json()}
    assert data["items"]
    for x in data["items"]:
        pack = products[x["product_id"]]["pack_size"]
        raw = max(0.0, x["forecast_demand"] + x["safety_stock"] - x["current_stock"])
        expected = math.ceil(round(raw, 6) / pack) * pack if raw > 0 else 0
        assert abs(x["recommended_qty"] - expected) <= pack  # с учётом округления промежуточных величин
        shelf = products[x["product_id"]]["shelf_life"]
        if shelf:
            assert x["coverage_days"] <= shelf


def test_approve_and_send_to_erp(client, manager, director):
    items = client.get(f"{API}/recommendations", headers=manager).json()["items"]
    rid = next(x["id"] for x in items if x["recommended_qty"] > 0)
    assert client.patch(f"{API}/recommendations/{rid}", headers=director, json={"status": "approved"}).status_code == 403
    r = client.patch(f"{API}/recommendations/{rid}", headers=manager, json={"status": "approved", "final_qty": 123})
    assert r.json()["status"] == "approved" and r.json()["final_qty"] == 123
    s = client.post(f"{API}/recommendations/send", headers=manager, json={"ids": [rid]})
    assert s.status_code == 200 and s.json()["sent"] == 1
    assert client.patch(f"{API}/recommendations/{rid}", headers=manager, json={"final_qty": 1}).status_code == 400


@pytest.mark.parametrize("fmt", ["xlsx", "pdf", "csv"])
@pytest.mark.parametrize("rtype", ["sales", "kpi", "recommendations", "models"])
def test_reports_export(client, director, rtype, fmt):
    r = client.get(f"{API}/reports/{rtype}?format={fmt}", headers=director)
    assert r.status_code == 200 and len(r.content) > 100


def test_kpi(client, director):
    k = client.get(f"{API}/reports/kpi", headers=director).json()
    assert k["cards"]["forecast_accuracy"] > 0 and k["cards"]["stockout_rate"] is not None
    s = client.get(f"{API}/reports/summary?group_by=store", headers=director).json()
    assert s["rows"]


def test_train_job_and_activate(client, analyst):
    r = client.post(f"{API}/models/train", headers=analyst,
                    json={"algorithm": "lightgbm", "hyperparams": {"n_estimators": 50}})
    job_id = r.json()["job_id"]
    for _ in range(120):
        job = next(j for j in client.get(f"{API}/models/jobs", headers=analyst).json() if j["id"] == job_id)
        if job["status"] in ("done", "error"):
            break
        time.sleep(0.5)
    assert job["status"] == "done", job["message"]
    a = client.patch(f"{API}/models/{job['model_id']}/activate", headers=analyst).json()
    assert a["is_active"]
    d = client.get(f"{API}/models/{job['model_id']}", headers=analyst).json()
    assert d["feature_importance"] and d["per_series"]


def test_bad_algorithm(client, analyst):
    assert client.post(f"{API}/models/train", headers=analyst, json={"algorithm": "xgb"}).status_code == 400


def test_settings(client, analyst):
    f = client.get(f"{API}/models/settings/features", headers=analyst).json()
    assert client.put(f"{API}/models/settings/features", headers=analyst, json=f).status_code == 200
    s = client.get(f"{API}/models/settings/schedule", headers=analyst).json()
    s.pop("status")
    assert client.put(f"{API}/models/settings/schedule", headers=analyst, json=s).status_code == 200


def test_admin_users_and_api_key(client, admin):
    r = client.post(f"{API}/admin/users", headers=admin,
                    json={"username": "test_mgr", "password": "secret1", "role": "manager"})
    uid = r.json()["id"]
    assert client.patch(f"{API}/admin/users/{uid}", headers=admin, json={"is_active": False}).json()["is_active"] is False
    assert client.post(f"{API}/auth/login", json={"username": "test_mgr", "password": "secret1"}).status_code == 403
    assert client.delete(f"{API}/admin/users/{uid}", headers=admin).status_code == 200
    key = client.post(f"{API}/admin/api-keys", headers=admin, json={"name": "ERP"}).json()["key"]
    h = {"X-API-Key": key}
    assert client.get(f"{API}/products", headers=h).status_code == 200
    assert client.get(f"{API}/admin/users", headers=h).status_code == 403
    erp = client.post(f"{API}/data/import/erp", headers=h, json={"data_type": "sales", "rows": [
        {"date": "2026-11-30", "sku": "BRD-001", "store": "AST-01", "quantity": 100}]})
    assert erp.status_code == 200 and erp.json()["rows_loaded"] == 1
    assert client.get(f"{API}/admin/audit", headers=admin).json()
    assert client.get(f"{API}/admin/health", headers=admin).json()["database"] == "ok"
    assert client.post(f"{API}/admin/backup", headers=admin).status_code == 200


def test_password_flow(client, admin):
    client.post(f"{API}/admin/users", headers=admin, json={"username": "pw_user", "password": "secret1", "role": "executive"})
    login = client.post(f"{API}/auth/login", json={"username": "pw_user", "password": "secret1"}).json()
    h = {"Authorization": f"Bearer {login['access_token']}"}
    assert client.post(f"{API}/auth/change-password", headers=h,
                       json={"old_password": "secret1", "new_password": "secret2"}).status_code == 200
    tok = client.post(f"{API}/auth/forgot", json={"username": "pw_user"}).json()["dev_token"]
    assert client.post(f"{API}/auth/reset", json={"token": tok, "new_password": "secret3"}).status_code == 200
    assert client.post(f"{API}/auth/login", json={"username": "pw_user", "password": "secret3"}).status_code == 200
    assert client.patch(f"{API}/auth/me", headers=h, json={"full_name": "Тест"}).json()["full_name"] == "Тест"


def test_store_types_filters(client, manager, director):
    types = {t["code"] for t in client.get(f"{API}/store-types", headers=manager).json()}
    assert types == {"grocery", "electronics", "clothing"}
    cats = client.get(f"{API}/categories?store_type=electronics", headers=manager).json()
    assert cats and all("electronics" in c["store_types"] for c in cats)
    prods = client.get(f"{API}/products?store_type=clothing", headers=manager).json()
    assert len(prods) == 8
    r = client.post(f"{API}/forecasts", headers=manager, json={"horizon_days": 14, "store_type": "electronics"})
    assert r.status_code == 200, r.text
    f = client.get(f"{API}/forecasts/{r.json()['id']}", headers=manager).json()
    assert len(f["series"]) == 16 and all(s["sku"][:3] in {"PHN", "LPT", "TV-", "AUD", "ACC", "WTC"} for s in f["series"])
    recs = client.get(f"{API}/recommendations?store_type=electronics", headers=manager).json()["items"]
    assert recs and all(x["store_type"] == "electronics" for x in recs)
    k = client.get(f"{API}/reports/kpi?store_type=clothing", headers=director).json()
    assert [x["store_type"] for x in k["by_store_type"]] == ["Одежда и обувь"]
    s = client.get(f"{API}/reports/summary?group_by=store_type", headers=director).json()
    assert {row[1] for row in s["rows"]} == {"Продукты", "Цифровая техника", "Одежда и обувь"}


def test_model_metrics_by_store_type(client, analyst):
    m = next(x for x in client.get(f"{API}/models", headers=analyst).json() if x["is_active"])
    d = client.get(f"{API}/models/{m['id']}", headers=analyst).json()
    assert set(d["by_store_type"]) == {"grocery", "electronics", "clothing"}
    assert d["regular_series"] + d["rare_series"] == 68


def test_static_assets_versioned_and_not_cached(client):
    r = client.get("/")
    assert r.status_code == 200 and "no-store" in r.headers["cache-control"]
    assert "__V__" not in r.text and "/static/app.js?v=" in r.text
    js = client.get("/static/app.js")
    assert js.headers["content-type"].startswith("text/javascript") and js.headers["cache-control"] == "no-cache"
    css = client.get("/static/style.css")
    assert css.headers["content-type"].startswith("text/css")
    assert client.get("/api/v1/health").json()["version"] == "4.0"
