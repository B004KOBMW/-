"""Обзор сети, «Требует внимания», «Что если», ABC/XYZ и карточка товара."""
import numpy as np
import pandas as pd
import pytest

API = "/api/v1/analytics"


@pytest.fixture(scope="module", autouse=True)
def network_forecast(client, manager):
    r = client.post("/api/v1/forecasts", headers=manager, json={"horizon_days": 30})
    assert r.status_code == 200, r.text
    return r.json()


def test_overview_matches_kpi(client, manager):
    o = client.get(f"{API}/overview?days=90", headers=manager).json()
    k = client.get("/api/v1/reports/kpi?days=90", headers=manager).json()
    assert sum(s["revenue"] for s in o["stores"]) == pytest.approx(k["cards"]["revenue"], rel=1e-4)
    assert sum(p["revenue"] for p in o["products"]) == pytest.approx(k["cards"]["revenue"], rel=1e-4)
    f = o["forecast"]["quantity"]
    assert len(f["pred"]) == 30
    assert all(lo <= p <= hi for lo, p, hi in zip(f["lower"], f["pred"], f["upper"]))


def test_overview_filters_store(client, manager):
    sid = client.get("/api/v1/stores", headers=manager).json()[0]["id"]
    o = client.get(f"{API}/overview?store_id={sid}", headers=manager).json()
    whole = client.get(f"{API}/overview", headers=manager).json()
    assert [s["store_id"] for s in o["stores"]] == [sid]
    assert 0 < sum(o["forecast"]["quantity"]["pred"]) < sum(whole["forecast"]["quantity"]["pred"])


def test_attention_is_sorted_and_counted(client, manager):
    a = client.get(f"{API}/attention?limit=500", headers=manager).json()
    left = [x["days_left"] for x in a["running_out"]]
    assert left == sorted(left)
    assert len(left) == a["counts"]["critical"] + a["counts"]["soon"]
    assert all(x["days_left"] < x["lead"] + a["rules"]["soon"] for x in a["running_out"])
    assert all(x["days_left"] > a["rules"]["excess"] for x in a["excess"])
    assert a["extra_value"] == pytest.approx(sum(x["extra_value"] for x in a["excess"]), abs=1)


def test_scenario_without_changes_equals_forecast(client, manager):
    r = client.post(f"{API}/scenario", headers=manager, json={}).json()
    assert r["totals"]["units_pct"] == 0 and r["totals"]["revenue_pct"] == 0
    assert r["daily"]["base"] == r["daily"]["scenario"]
    o = client.get(f"{API}/overview", headers=manager).json()
    assert sum(r["daily"]["base"]) == pytest.approx(sum(o["forecast"]["quantity"]["pred"]), rel=1e-3)


def test_scenario_promo_only_on_chosen_days(client, manager):
    r = client.post(f"{API}/scenario", headers=manager, json={"promo_days": 5}).json()
    ratio = np.array(r["daily"]["scenario"]) / np.array(r["daily"]["base"])
    assert (ratio[:5] > 1).all() and np.allclose(ratio[5:], 1)
    lo, hi = r["totals"]["units_range"]
    assert lo <= r["totals"]["units_pct"] <= hi


@pytest.mark.parametrize("price", [-20, 20])
def test_scenario_range_contains_estimate(client, manager, price):
    r = client.post(f"{API}/scenario", headers=manager, json={"price_pct": price}).json()
    for k in ("units", "revenue"):
        lo, hi = r["totals"][f"{k}_range"]
        assert lo <= r["totals"][f"{k}_pct"] <= hi


def test_scenario_rejects_bad_input(client, manager):
    assert client.post(f"{API}/scenario", headers=manager, json={"price_pct": -90}).status_code == 422
    assert client.post(f"{API}/scenario", headers=manager, json={"product_id": 999999}).status_code == 400


def test_effects_recover_known_elasticity():
    """На искусственных рядах с эластичностью −1,2, акцией +50 % и общей инфляцией оценка попадает рядом."""
    from app.services.analytics import _fe_ols
    rng = np.random.default_rng(0)
    rows = []
    season = rng.normal(0, .2, 120)
    for s in range(30):
        lp, pm = rng.normal(0, .1, 120), rng.random(120) < .15
        y = 2 + s / 10 + season - 1.2 * lp + np.log(1.5) * pm + rng.normal(0, .1, 120)
        rows.append(pd.DataFrame({"s": s, "w": range(120), "y": y, "lp": lp, "pm": pm.astype(float)}))
    b, se = _fe_ols(pd.concat(rows, ignore_index=True), ["lp", "pm"])
    assert abs(b[0] + 1.2) < 4 * se[0] + 0.02
    assert abs(b[1] - np.log(1.5)) < 4 * se[1] + 0.02


@pytest.mark.parametrize("level", ["product", "series"])
def test_assortment_classes(client, manager, level):
    r = client.get(f"{API}/assortment?level={level}", headers=manager).json()
    items = r["items"]
    assert items and items[0]["abc"] == "A"
    assert sum(i["share"] for i in items) == pytest.approx(100, abs=1)
    assert sum(m["count"] for m in r["matrix"].values()) == len(items)
    a = sum(i["share"] for i in items if i["abc"] == "A")
    assert a >= 80 or len({i["abc"] for i in items}) == 1


@pytest.mark.parametrize("fmt", ["xlsx", "csv", "pdf"])
def test_assortment_export(client, director, fmt):
    r = client.get(f"{API}/assortment?format={fmt}", headers=director)
    assert r.status_code == 200 and len(r.content) > 500


def test_product_card(client, manager):
    pid = client.get("/api/v1/products", headers=manager).json()[0]["id"]
    c = client.get(f"{API}/products/{pid}", headers=manager).json()
    assert c["cards"]["units"] == pytest.approx(sum(s["units"] for s in c["stores"]), rel=1e-3)
    assert len(c["season"]) == 12 and len(c["weekday"]) == 7
    assert np.mean(c["weekday"]) == pytest.approx(100, abs=0.5)
    sid = c["stores"][0]["store_id"]
    one = client.get(f"{API}/products/{pid}?store_id={sid}", headers=manager).json()
    assert one["cards"]["units"] == pytest.approx(c["stores"][0]["units"], rel=1e-3)
    assert client.get(f"{API}/products/999999", headers=manager).status_code == 404


def test_analytics_needs_role(client, admin):
    assert client.get(f"{API}/overview").status_code == 401
    assert client.get(f"{API}/overview", headers=admin).status_code == 403


def test_first_forecast_is_ready_after_start(client):
    """После первого запуска обзор, закупки и сценарии уже заполнены: прогноз по сети строится сам и один раз."""
    from sqlalchemy import func, select

    from app.db import SessionLocal
    from app.models import ForecastRequest
    from app.seed import ensure_forecast
    with SessionLocal() as db:
        first = db.scalar(select(ForecastRequest).order_by(ForecastRequest.id).limit(1))
        assert (first.status, first.user_id, first.store_id, first.horizon_days) == ("done", None, None, 30)
        n = db.scalar(select(func.count(ForecastRequest.id)))
        assert ensure_forecast(db) is None and db.scalar(select(func.count(ForecastRequest.id))) == n


def test_failed_first_forecast_leaves_no_trace(client, monkeypatch):
    from sqlalchemy import func, select

    from app.db import SessionLocal
    from app.models import ForecastRequest
    from app.seed import ensure_forecast
    from app.services import analytics, forecasting

    def broken(db, req, with_recommendations=True):
        req.status, req.message = "error", "нет данных"
        db.commit()

    monkeypatch.setattr(analytics, "network_forecast", lambda db: None)
    monkeypatch.setattr(forecasting, "run_forecast", broken)
    with SessionLocal() as db:
        n = db.scalar(select(func.count(ForecastRequest.id)))
        assert ensure_forecast(db) is None and db.scalar(select(func.count(ForecastRequest.id))) == n
