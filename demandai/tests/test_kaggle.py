"""Датасет Kaggle: отбор рядов, сборка файлов, готовая выборка. Сеть не используется."""
import json

import httpx
import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app import seed
from app.config import BASE_DIR
from app.datasets import kaggle
from app.datasets import kaggle_names as names
from app.db import Base
from app.ml.base import Forecaster, weekly_wape
from app.models import Category, Product, Store, store_type_name
from app.services.importer import read_table

BUNDLED = BASE_DIR / "sample_data" / "kaggle"


@pytest.fixture
def raw(tmp_path):
    """Маленькая копия датасета: хороший ряд, редкий ряд и ряд, который «оживает» только в отложенном периоде."""
    dates = pd.date_range("2017-10-04", periods=kaggle.STATS_DAYS + kaggle.TEST_DAYS)
    frames = []
    for sku, qty in (("P1", np.full(len(dates), 6.0)), ("P2", np.full(len(dates), 0.1)),
                     ("P3", np.r_[np.zeros(kaggle.STATS_DAYS), np.full(kaggle.TEST_DAYS, 500.0)])):
        frames.append(pd.DataFrame({"product_id": sku, "store_id": "S1", "date": dates, "sales": qty,
                                    "revenue": qty * 2, "stock": 9.0, "price": 2.0, "promo_type_1": "PR14",
                                    "promo_bin_1": None, "promo_type_2": "PR03", "promo_bin_2": None}))
    df = pd.concat(frames)
    df.loc[(df["product_id"] == "P1") & (df["date"] == dates[5]), "promo_bin_1"] = "low"
    df.loc[(df["product_id"] == "P1") & (df["date"] == dates[6]), ["sales", "revenue", "stock"]] = np.nan
    df.to_csv(tmp_path / "sales.csv", index=False)
    (tmp_path / "store_cities.csv").write_text("store_id,storetype_id,store_size,city_id\nS1,ST04,20,C007\n")
    (tmp_path / "product_hierarchy.csv").write_text(
        "product_id,hierarchy2_id\nP1,H0001\nP2,H0001\nP3,H0002\n")
    return tmp_path


def test_build(raw, tmp_path):
    out = tmp_path / "out"
    meta = kaggle.build(raw, out)
    assert meta["series"] == 1  # P2 – редкий спрос, P3 подходит только по отложенным дням: их брать нельзя
    df = read_table((out / "sales.csv.gz").read_bytes(), "sales.csv.gz")
    assert set(df["sku"]) == {"P1"} and len(df) == kaggle.STATS_DAYS + kaggle.TEST_DAYS - 1
    assert df["is_promo"].sum() == 1
    first = (out / "sales.csv.gz").read_bytes()
    kaggle.build(raw, out)
    assert (out / "sales.csv.gz").read_bytes() == first


def test_license_change_is_an_error(monkeypatch):
    def page(name):
        body = f'<script>{{"license":{{"@type":"CreativeWork","name":"{name}"}}}}</script>'
        monkeypatch.setattr(kaggle.httpx, "get", lambda *a, **k: httpx.Response(
            200, text=body, request=httpx.Request("GET", kaggle.DATASET_URL)))
    page("CC0: Public Domain")
    assert kaggle.check_license() == "CC0: Public Domain"
    page("Other (specified in description)")
    with pytest.raises(ValueError):
        kaggle.check_license()


def test_bundled_dataset():
    meta = json.loads((BUNDLED / "dataset.json").read_text(encoding="utf-8"))
    df = read_table((BUNDLED / "sales.csv.gz").read_bytes(), "sales.csv.gz")
    assert len(df) == meta["rows"] and df.groupby(["sku", "store"]).ngroups == meta["series"]
    assert not df.duplicated(["date", "sku", "store"]).any() and (df["quantity"] >= 0).all()
    assert set(df["store"]) == set(pd.read_csv(BUNDLED / "stores.csv")["code"])
    assert set(df["sku"]) == set(pd.read_csv(BUNDLED / "products.csv")["sku"])


def test_fallback_and_required(monkeypatch):
    def fail(_):
        raise OSError("нет сети")
    monkeypatch.setattr(seed.settings, "dataset", "kaggle")
    monkeypatch.setattr(kaggle, "prepare", fail)
    assert seed.dataset_source()[1]["synthetic"] is True
    monkeypatch.setattr(seed.settings, "dataset_required", True)
    with pytest.raises(OSError):
        seed.dataset_source()


def test_weekly_wape_and_clipping():
    a = np.array([[0, 10, 0, 0, 0, 0, 0]], float)
    shifted = np.roll(a, 1, axis=1)
    assert weekly_wape(a, shifted) == 0  # сумма за неделю та же, ошибка в один день для заказа не важна
    assert weekly_wape(a, a * 1.5) == pytest.approx(50) and weekly_wape(np.zeros((1, 7)), np.ones((1, 7))) is None

    from app.ml.dataset import SeriesData
    y = np.full((1, 200), 5.0)
    y[0, 50] = 600
    data = SeriesData([(1, 1)], pd.date_range("2024-01-01", periods=200), y, y * 0, y * 0 + 1, y[:, -1],
                      y < 0, np.array([1]), ["r"], pd.DataFrame(), "ref")
    model = Forecaster({"clip_quantile": 0.99})
    assert model.clean(data, 200).Y.max() < 20 and data.Y.max() == 600
    assert Forecaster().clean(data, 200) is data


def test_store_type_names():
    assert store_type_name("st03") == "Минимаркет" and store_type_name("grocery") == "Продукты"
    assert store_type_name("st05") == "Формат 5"  # формата нет в справочнике названий
    assert store_type_name("другой") == "другой"


def test_every_bundled_code_has_a_unique_name():
    products, stores = (read_table((BUNDLED / f"{n}.csv").read_bytes(), f"{n}.csv") for n in ("products", "stores"))
    for df, code in ((products, "sku"), (stores, "code")):
        assert df["name"].is_unique
        assert not [n for n, c in zip(df["name"], df[code]) if c in n], "название должно быть словом, а не кодом"
    assert list(products["name"]) == [names.product_name(s) for s in products["sku"]]
    assert list(stores["name"]) == [names.store_name(c) for c in stores["code"]]
    assert set(products["category"]) <= set(names.CATEGORIES.values())
    assert names.product_name("P9999") == "Товар P9999"  # код без названия не теряется


def test_old_database_gets_names_once():
    """База версии 4 получает названия без потери идентификаторов; то, что переименовал пользователь, не трогаем."""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        cat = Category(name="Группа H0000")
        db.add(cat)
        db.flush()
        db.add_all([Product(id=7, sku="P0103", name="Товар P0103", category_id=cat.id), Product(id=8, sku="P0536", name="Мой лимонад"),
                    Product(id=9, sku="X1", name="Товар X1"), Store(id=3, code="S0085", name="Магазин S0085 (формат 1)")])
        seed.set_setting(db, "dataset", {"code": "demo"})
        assert seed.apply_names(db) == 0  # чужие данные не переименовываются
        seed.set_setting(db, "dataset", {"code": "kaggle", "name": "Retail Sales Data"})
        assert seed.apply_names(db) == 3
        assert {p.id: p.name for p in db.scalars(select(Product))} == {7: "Сок апельсиновый", 8: "Мой лимонад", 9: "Товар X1"}
        assert db.get(Store, 3).name == "Центральный" and db.get(Category, cat.id).name == "Напитки"
        assert "условные" in seed.get_setting(db, "dataset")["note"]
        assert seed.apply_names(db) == 0


def test_nan_metrics_do_not_break_json():
    """Ряд без продаж в проверочном периоде даёт MAPE = NaN; карточка модели должна открываться."""
    from app.ml.base import metrics
    from app.ml.registry import _no_nan
    m = metrics(np.zeros(7), np.ones(7))
    json.dumps(_no_nan({"per_series": [m]}), allow_nan=False)
    assert _no_nan(m)["mape"] is None and _no_nan(m)["mae"] == 1
