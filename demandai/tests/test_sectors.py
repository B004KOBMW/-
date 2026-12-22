"""Направления: свои данные у каждого, обновление базы версии 5, пересчёт в тенге, готовые выборки интернет-магазинов."""
import gzip
import json
import time

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.exc import IntegrityError

from app import migrate as mg
from app.config import BASE_DIR
from app.datasets import online
from app.db import SessionLocal
from app.models import Category, MLModel, Product, Sale, Store
from app.sectors import SECTORS, use_sector
from app.services.settings_store import get_setting, set_setting

API = "/api/v1"
V5_SCHEMA = (BASE_DIR / "tests" / "schema_v5.sql").read_text(encoding="utf-8")


# ------------------------------------------------------------------ разделение данных
def _csv(client, headers, text_, dtype):
    r = client.post(f"{API}/data/import", headers=headers, data={"data_type": dtype},
                    files={"file": (f"{dtype}.csv", text_.encode(), "text/csv")})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(scope="module")
def beauty(client, analyst):
    """Небольшая история в направлении «Косметика»: 150 дней, 3 товара, без остатков, с днём без данных."""
    h = {**analyst, "X-Sector": "beauty"}
    dates = pd.date_range("2020-01-01", periods=150)
    rng = np.random.default_rng(1)
    rows = [f"{d:%Y-%m-%d},{sku},M1,{q + rng.integers(0, 3)},{(q + 1) * 100},100"
            for i, d in enumerate(dates) if i != 140 for sku, q in (("P01", 8), ("K2", 15), ("K3", 30))]
    _csv(client, h, "code,name,store_type\nM1,Магазин косметики,online\n", "stores")
    _csv(client, h, "sku,name,category,price\nP01,Крем,Уход,100\nK2,Шампунь,Волосы,100\nK3,Лак,Маникюр,100\n", "products")
    _csv(client, h, "date,sku,store,quantity,revenue,price\n" + "\n".join(rows) + "\n", "sales")
    return h


def test_sectors_list(client, manager, beauty):
    r = client.get(f"{API}/sectors", headers=manager)
    assert r.status_code == 200
    by = {s["code"]: s for s in r.json()}
    assert list(by) == list(SECTORS) == ["food", "appliances", "digital", "beauty"]
    assert by["food"]["rows"] > 40000 and by["food"]["accuracy"] > 50
    assert by["beauty"]["products"] == 3 and by["beauty"]["stores"] == 1 and by["beauty"]["date_to"] == "2020-05-29"
    assert by["digital"]["rows"] == 0 and by["digital"]["accuracy"] is None


def test_sector_sees_only_its_own_data(client, analyst, beauty):
    food = client.get(f"{API}/products", headers=analyst).json()
    mine = client.get(f"{API}/products", headers=beauty).json()
    assert {p["sku"] for p in mine} == {"P01", "K2", "K3"}
    assert not {p["id"] for p in mine} & {p["id"] for p in food}
    assert client.get(f"{API}/products?sector=beauty", headers=analyst).json() == mine
    # чужой товар не открывается по номеру
    pid = mine[0]["id"]
    assert client.get(f"{API}/analytics/products/{pid}", headers=beauty).status_code == 200
    assert client.get(f"{API}/analytics/products/{pid}", headers=analyst).status_code == 404
    assert client.get(f"{API}/data/stats", headers=beauty).json()["sales_rows"] == 149 * 3
    assert client.get(f"{API}/products", headers={**analyst, "X-Sector": "unknown"}).status_code == 400


def test_code_is_unique_only_inside_sector(client, analyst, beauty):
    with SessionLocal() as db:
        with use_sector("digital"):
            db.add(Store(code="M1", name="Другой магазин"))         # такой же код есть в «Косметике»
            db.flush()
            assert [s.name for s in db.scalars(select(Store).where(Store.code == "M1"))] == ["Другой магазин"]
        db.rollback()
        with use_sector("beauty"):
            db.add(Store(code="M1", name="Повтор"))
            with pytest.raises(IntegrityError):
                db.flush()
        db.rollback()


def test_forecast_without_stock_data(client, analyst, manager, beauty):
    h = {**manager, "X-Sector": "beauty"}
    before = client.get(f"{API}/forecasts", headers=manager).json()
    client.post(f"{API}/models/train", headers=beauty, json={"algorithm": "ensemble", "activate_if_better": True})
    for _ in range(120):
        job = client.get(f"{API}/models/jobs", headers=beauty).json()[0]
        if job["status"] in ("done", "error"):
            break
        time.sleep(0.5)
    assert job["status"] == "done", job["message"]
    model = next(m for m in client.get(f"{API}/models", headers=beauty).json() if m["is_active"])
    assert model["name"].startswith("Ансамбль") and model["wape_7d"] < 25 and model["error"] == model["wape_7d"]
    f = client.post(f"{API}/forecasts", headers=h, json={"horizon_days": 30}).json()
    assert f["status"] == "done", f
    assert client.get(f"{API}/forecasts", headers=manager).json() == before      # прогнозы «Продуктов» не изменились

    k = client.get(f"{API}/reports/kpi?days=30", headers=h).json()
    assert k["period"]["days_with_data"] == 29 and k["daily"]["quantity"].count(None) == 1
    assert k["cards"]["days_of_supply"] is None and k["cards"]["avg_price"] > 0
    assert k["cards"]["forecast_accuracy"] == pytest.approx(100 - model["wape_7d"], abs=.01)
    o = client.get(f"{API}/analytics/overview?days=30", headers=h).json()
    assert o["trends"]["counts"]["all"] == 3 and len(o["products"]) == 3
    recs = client.get(f"{API}/recommendations", headers=h).json()
    assert recs["stock_known"] is False and all(x["final_qty"] > 0 for x in recs["items"])
    s = client.post(f"{API}/analytics/scenario", headers=h, json={"price_pct": -5}).json()
    assert s["shortage"]["stock_known"] is False and s["shortage"]["base"] == 0
    # весь период истории короче двух выбранных: сравнивать не с чем
    k = client.get(f"{API}/reports/kpi?days=365", headers=h).json()
    assert k["period"]["days"] == 150 and k["cards"]["revenue_change"] is None
    for fmt in ("xlsx", "pdf", "csv"):
        assert client.get(f"{API}/reports/sales?format={fmt}", headers=h).status_code == 200


# ------------------------------------------------------------------ обновление базы версии 5
@pytest.fixture
def v5(tmp_path, monkeypatch):
    """База, созданная версией 5.0: коды уникальны во всей базе, цены в лирах."""
    monkeypatch.setattr(mg.settings, "backup_dir", tmp_path)
    engine = create_engine(f"sqlite:///{tmp_path}/v5.db")
    with engine.begin() as c:
        for stmt in filter(str.strip, V5_SCHEMA.split(";")):
            c.execute(text(stmt))
        c.execute(text("INSERT INTO categories (id, name) VALUES (3, 'Соки')"))
        c.execute(text("INSERT INTO stores (id, code, name, store_type) VALUES (5, 'S1', 'Радуга', 'grocery')"))
        c.execute(text("INSERT INTO products (id, category_id, sku, name, unit, price, lead_time_days, pack_size) "
                       "VALUES (7, 3, 'P1', 'Сок', 'шт', 4.25, 2, 1)"))
        c.execute(text("INSERT INTO sales (product_id, store_id, sale_date, quantity, revenue, price, is_promo) "
                       "VALUES (7, 5, '2019-10-31', 2, 8.5, 4.25, 0)"))
        c.execute(text("INSERT INTO settings (key, value) VALUES ('dataset', :v)"),
                  {"v": json.dumps({"code": "kaggle", "currency": "₺", "name": "Retail"})})
    return engine


def test_v5_database_is_upgraded(v5, tmp_path):
    from app.db import Base
    Base.metadata.create_all(v5)
    mg.migrate(v5)
    assert len(list(tmp_path.glob("demandai_before_6.0_*.db"))) == 1
    mg.migrate(v5)                                                     # второй запуск ничего не меняет
    assert len(list(tmp_path.glob("demandai_before_6.0_*.db"))) == 1
    uniques = {t: [u["column_names"] for u in inspect(v5).get_unique_constraints(t)]
               for t in ("categories", "stores", "products")}
    assert uniques == {"categories": [["sector", "name"]], "stores": [["sector", "code"]],
                       "products": [["sector", "sku"]]}
    with SessionLocal(bind=v5) as db:
        assert mg.convert_to_tenge(db) and not mg.convert_to_tenge(db)  # пересчёт выполняется один раз
        p, s = db.scalars(select(Product)).one(), db.scalars(select(Sale)).one()
        assert (p.id, p.category_id, p.sector) == (7, 3, "food") and p.price == round(4.25 * 67.5)
        assert s.revenue == round(8.5 * 67.5) and s.price == round(4.25 * 67.5) and s.quantity == 2
        assert get_setting(db, "dataset")["currency"] == "₸"
        with use_sector("digital"):
            assert not db.scalars(select(Product)).all()
            db.add_all([Category(name="Соки"), Product(sku="P1", name="Телефон")])
            db.commit()
        assert db.scalar(select(text("count(*)")).select_from(Product)) == 1


def test_own_data_in_other_currency_is_not_touched(v5):
    from app.db import Base
    Base.metadata.create_all(v5)
    mg.migrate(v5)
    with SessionLocal(bind=v5) as db:
        set_setting(db, "dataset", {"code": None, "currency": "₽"})
        assert not mg.convert_to_tenge(db)
        assert db.scalars(select(Product)).one().price == 4.25


# ------------------------------------------------------------------ выборки интернет-магазинов
@pytest.mark.parametrize("sector", ["appliances", "digital", "beauty"])
def test_bundled_online_dataset(sector):
    folder = BASE_DIR / "sample_data" / sector
    meta = json.loads((folder / "dataset.json").read_text(encoding="utf-8"))
    products, stores = pd.read_csv(folder / "products.csv", dtype={"sku": str}), pd.read_csv(folder / "stores.csv")
    sales = pd.read_csv(folder / "sales.csv.gz", dtype={"sku": str})
    assert meta["currency"] == "₸" and "rees46.com" in meta["license"] and meta["url"].startswith("https://www.kaggle.com/")
    assert meta["rows"] == len(sales) and meta["series"] == len(products) == products["sku"].nunique() >= 30
    assert products["name"].is_unique and not products["name"].str.contains("None|nan").any()
    assert len(stores) == 1 and set(sales["sku"]) == set(products["sku"])
    assert not sales.duplicated(["date", "sku"]).any() and (sales["quantity"] >= 0).all() and (sales["price"] > 0).all()
    assert sales["stock_left"].isna().all() if "stock_left" in sales else True


def test_online_builder(tmp_path):
    """Отбор товаров по истории без последних 28 дней, дни без данных и пропавшие из продажи товары."""
    days = pd.date_range("2019-10-01", periods=120)
    rows = []
    for i, d in enumerate(days):
        if i == 50:
            continue                                                    # в источнике нет данных за день
        for sku, brand, n in ((11, "lg", 10), (12, "beko", 6), (13, "artel", 1), (14, "bosch", 20 * (i >= 92))):
            if sku == 12 and 60 <= i < 66:
                continue                                                # шесть дней подряд без продаж: товара не было
            rows += [(d, sku, "appliances.kitchen.washer", brand, 100_000.0)] * n
    df = pd.DataFrame(rows, columns=["day", "sku", "cat", "brand", "price"])
    meta = online.build(df, "appliances", tmp_path)
    products = pd.read_csv(tmp_path / "products.csv", dtype={"sku": str})
    sales = pd.read_csv(tmp_path / "sales.csv.gz", dtype={"sku": str})
    assert set(products["sku"]) == {"11", "12"}                         # 13 – редкий, 14 появился только в последние 28 дней
    assert meta["rows"] == len(sales) == 119 + 119 - 6
    assert "2019-11-20" not in set(sales["date"])
    first = gzip.decompress((tmp_path / "sales.csv.gz").read_bytes())
    online.build(df, "appliances", tmp_path)
    assert gzip.decompress((tmp_path / "sales.csv.gz").read_bytes()) == first


def test_models_belong_to_sector(client, analyst, beauty):
    with SessionLocal() as db:
        total = db.scalars(select(MLModel).execution_options(all_sectors=True)).all()
        assert {m.sector for m in total} >= {"food"}
        assert all(m.sector == "food" for m in db.scalars(select(MLModel)))
