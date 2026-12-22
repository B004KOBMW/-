"""Генерация учебного набора данных: 2 года ежедневных продаж в сети из трёх типов магазинов.

* продуктовые магазины (3 шт., 12 товаров) – недельная и годовая сезонность, погода, праздники;
* магазины цифровой техники (2 шт., 8 товаров) – низкие объёмы, пики в «Чёрную пятницу», 11.11,
  перед Новым годом и к 1 сентября, выход новых моделей смартфонов, скидочные акции;
* магазины одежды (2 шт., 8 товаров) – сильная сезонность (зима/лето), выход новых коллекций
  1 марта и 1 сентября, распродажи конца сезона в январе и июле.

У каждого товара свой характер спроса (PROFILE): недельный профиль, тренд, реакция на события, зарплатные
дни, частота акций. У каждого магазина – свои покупатели (STORE_PROFILE) и свой ассортиментный перекос,
поэтому один и тот же товар в разных магазинах продаётся по-разному.

Во всех данных есть тренд, праздники Казахстана, промоакции, влияние цены и ограничение продаж
остатком (дефицит). Запуск:

    python -m scripts.generate_sample_data            # в папку sample_data/
    python -m scripts.generate_sample_data --out my_dir --days 900
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta
from pathlib import Path

import holidays
import numpy as np
import pandas as pd

# код, название, город, регион, тип магазина, масштаб спроса, (средняя t°, амплитуда)
STORES = [
    ("ALM-01", "Продукты «Алматы-Центр»", "Алматы", "Алматы", "grocery", 1.30, (10.0, 14.0)),
    ("AST-01", "Продукты «Астана-Есиль»", "Астана", "Астана", "grocery", 1.00, (3.5, 19.0)),
    ("SHY-01", "Продукты «Шымкент-Юг»", "Шымкент", "Шымкент", "grocery", 0.85, (13.5, 15.0)),
    ("ALM-E1", "Техника «Алматы Mega»", "Алматы", "Алматы", "electronics", 1.20, (10.0, 14.0)),
    ("AST-E1", "Техника «Астана Khan Shatyr»", "Астана", "Астана", "electronics", 1.00, (3.5, 19.0)),
    ("ALM-C1", "Одежда «Алматы Dostyk»", "Алматы", "Алматы", "clothing", 1.15, (10.0, 14.0)),
    ("SHY-C1", "Одежда «Шымкент Plaza»", "Шымкент", "Шымкент", "clothing", 0.90, (13.5, 15.0)),
]

# тип магазина, sku, наименование, категория, ед., цена ₸, срок годности, срок поставки, кратность,
# базовый спрос в день, профиль сезонности
PRODUCTS = [
    ("grocery", "MLK-001", "Молоко 3,2% 1 л", "Молочные продукты", "шт", 520, 7, 1, 6, 80, "dairy"),
    ("grocery", "MLK-002", "Кефир 2,5% 1 л", "Молочные продукты", "шт", 560, 10, 1, 6, 45, "dairy"),
    ("grocery", "MLK-003", "Йогурт питьевой 0,5 л", "Молочные продукты", "шт", 420, 14, 2, 12, 38, "summer_light"),
    ("grocery", "BRD-001", "Хлеб пшеничный 500 г", "Хлебобулочные изделия", "шт", 180, 3, 1, 10, 120, "flat"),
    ("grocery", "BRD-002", "Батон нарезной 400 г", "Хлебобулочные изделия", "шт", 210, 3, 1, 10, 70, "flat"),
    ("grocery", "DRK-001", "Вода питьевая 1,5 л", "Напитки", "шт", 250, 365, 3, 6, 90, "summer"),
    ("grocery", "DRK-002", "Сок яблочный 1 л", "Напитки", "шт", 690, 270, 3, 12, 40, "holiday"),
    ("grocery", "DRK-003", "Лимонад 1 л", "Напитки", "шт", 450, 180, 3, 12, 35, "summer_strong"),
    ("grocery", "GRC-001", "Рис длиннозёрный 1 кг", "Бакалея", "шт", 780, 540, 4, 10, 30, "winter"),
    ("grocery", "GRC-002", "Гречка 1 кг", "Бакалея", "шт", 650, 540, 4, 10, 26, "winter"),
    ("grocery", "GRC-003", "Сахар 1 кг", "Бакалея", "шт", 520, 720, 4, 10, 42, "holiday"),
    ("grocery", "GRC-004", "Мука пшеничная 2 кг", "Бакалея", "шт", 890, 365, 4, 5, 24, "holiday_strong"),

    ("electronics", "PHN-001", "Смартфон Galaxy A-серии 128 ГБ", "Смартфоны", "шт", 139_000, None, 5, 1, 9, "phone"),
    ("electronics", "PHN-002", "Смартфон флагман 256 ГБ", "Смартфоны", "шт", 489_000, None, 7, 1, 3, "phone_flagship"),
    ("electronics", "LPT-001", "Ноутбук 15,6\" Core i5 / 16 ГБ", "Ноутбуки", "шт", 349_000, None, 7, 1, 4, "laptop"),
    ("electronics", "TV-001", "Телевизор 55\" 4K Smart TV", "Телевизоры", "шт", 259_000, None, 7, 1, 3, "tv"),
    ("electronics", "AUD-001", "Беспроводные наушники TWS", "Аудио и аксессуары", "шт", 24_900, None, 4, 5, 22, "gadget"),
    ("electronics", "ACC-001", "Зарядное устройство USB-C 65 Вт", "Аудио и аксессуары", "шт", 9_900, None, 4, 10, 30, "accessory"),
    ("electronics", "ACC-002", "Внешний аккумулятор 20 000 мА·ч", "Аудио и аксессуары", "шт", 14_900, None, 4, 10, 16, "gadget"),
    ("electronics", "WTC-001", "Умные часы", "Умные часы", "шт", 59_000, None, 5, 2, 6, "gadget"),

    ("clothing", "TSH-001", "Футболка хлопковая базовая", "Футболки и топы", "шт", 6_900, None, 21, 10, 28, "summer_wear"),
    ("clothing", "JNS-001", "Джинсы прямого кроя", "Брюки и джинсы", "шт", 19_900, None, 21, 5, 14, "all_season"),
    ("clothing", "JKT-001", "Пуховик зимний", "Верхняя одежда", "шт", 54_900, None, 30, 5, 9, "winter_wear"),
    ("clothing", "JKT-002", "Ветровка демисезонная", "Верхняя одежда", "шт", 27_900, None, 30, 5, 8, "midseason"),
    ("clothing", "SWT-001", "Свитер шерстяной", "Трикотаж", "шт", 17_900, None, 21, 5, 12, "cold_wear"),
    ("clothing", "DRS-001", "Платье летнее", "Платья и юбки", "шт", 15_900, None, 21, 5, 10, "summer_wear"),
    ("clothing", "SNK-001", "Кроссовки беговые", "Обувь", "пара", 34_900, None, 21, 5, 11, "midseason"),
    ("clothing", "BTS-001", "Ботинки зимние", "Обувь", "пара", 39_900, None, 30, 5, 7, "winter_wear"),
]

# Характер спроса товара:
#   week   – недельный профиль пн..вс (нормируется к среднему 1);
#   growth – тренд, доля в год (+0.40 = рост на 40 % в год, −0.20 = спад);
#   event  – чувствительность к событиям и распродажам (0 – не реагирует, 1 – обычная, >1 – сильная);
#   payday – прибавка спроса в первые дни после зарплаты (10-е и 25-е числа);
#   promos – собственных промонедель в год;
#   shift  – (дата, множитель): разовое изменение уровня (новый поставщик, конкурент, мода).
PROFILE = {
    "MLK-001": dict(week=[1.15, 0.95, 0.90, 0.95, 1.00, 1.15, 0.90], growth=0.02, promos=3),
    "MLK-002": dict(week=[1.20, 1.10, 1.05, 1.00, 0.90, 0.85, 0.90], growth=-0.18, promos=5),
    "MLK-003": dict(week=[1.10, 1.15, 1.15, 1.10, 1.05, 0.75, 0.70], growth=0.40, promos=9),
    "BRD-001": dict(week=[1.02, 1.00, 0.98, 1.00, 1.05, 1.02, 0.93], growth=-0.04, promos=0),
    "BRD-002": dict(week=[0.85, 0.85, 0.90, 0.95, 1.10, 1.25, 1.10], growth=0.08, promos=2),
    "DRK-001": dict(week=[1.10, 1.15, 1.20, 1.15, 1.05, 0.70, 0.65], growth=0.15, promos=4),
    "DRK-002": dict(week=[0.70, 0.70, 0.80, 0.95, 1.30, 1.45, 1.10], growth=-0.10, promos=8),
    "DRK-003": dict(week=[0.60, 0.60, 0.70, 0.85, 1.35, 1.60, 1.30], growth=0.22, promos=10),
    "GRC-001": dict(week=[0.80, 0.80, 0.85, 0.90, 1.00, 1.25, 1.40], growth=0.05, payday=0.35, promos=4),
    "GRC-002": dict(week=[0.85, 0.90, 0.90, 0.95, 1.00, 1.15, 1.25], growth=-0.12, payday=0.45, promos=6,
                    shift=("2026-02-15", 1.35)),
    "GRC-003": dict(week=[0.95, 0.95, 1.00, 1.00, 1.05, 1.05, 1.00], growth=0.0, payday=0.50, promos=3),
    "GRC-004": dict(week=[0.70, 0.75, 0.85, 1.00, 1.25, 1.45, 1.00], growth=0.10, payday=0.20, promos=4),

    "PHN-001": dict(week=[0.85, 0.85, 0.90, 0.95, 1.05, 1.25, 1.15], growth=0.12, event=0.9, payday=0.60, promos=6),
    "PHN-002": dict(week=[0.90, 0.95, 1.00, 1.05, 1.30, 1.00, 0.80], growth=0.25, event=0.6, payday=0.30, promos=2),
    "LPT-001": dict(week=[1.15, 1.20, 1.20, 1.15, 1.00, 0.70, 0.60], growth=-0.08, event=0.5, payday=0.10, promos=4),
    "TV-001": dict(week=[0.55, 0.55, 0.60, 0.75, 1.10, 1.75, 1.70], growth=-0.20, event=1.4, payday=0.35, promos=5),
    "AUD-001": dict(week=[0.80, 0.85, 0.90, 1.00, 1.30, 1.25, 0.90], growth=0.35, event=1.2, payday=0.25, promos=8),
    "ACC-001": dict(week=[1.05, 1.05, 1.05, 1.05, 1.05, 0.95, 0.80], growth=0.18, event=0.15, promos=3),
    "ACC-002": dict(week=[0.80, 0.85, 1.00, 1.30, 1.40, 0.90, 0.75], growth=-0.15, event=0.4, promos=5),
    "WTC-001": dict(week=[0.75, 0.75, 0.80, 0.85, 0.95, 1.35, 1.55], growth=0.55, event=1.0, payday=0.40, promos=6),

    "TSH-001": dict(week=[0.85, 0.85, 0.90, 0.95, 1.10, 1.25, 1.10], growth=0.05, event=0.6, promos=8),
    "JNS-001": dict(week=[0.70, 0.70, 0.80, 0.90, 1.10, 1.50, 1.30], growth=-0.12, event=0.9, payday=0.35, promos=5),
    "JKT-001": dict(week=[0.60, 0.60, 0.65, 0.80, 1.05, 1.70, 1.60], growth=0.12, event=1.2, payday=0.30, promos=2),
    "JKT-002": dict(week=[0.80, 0.85, 0.90, 1.00, 1.20, 1.25, 1.00], growth=-0.05, event=0.7, promos=4),
    "SWT-001": dict(week=[0.95, 0.95, 1.00, 1.05, 1.15, 1.05, 0.85], growth=0.20, event=0.5, promos=6),
    "DRS-001": dict(week=[0.65, 0.70, 0.85, 1.15, 1.60, 1.25, 0.80], growth=0.15, event=0.9, promos=5),
    "SNK-001": dict(week=[1.10, 0.90, 0.90, 0.90, 0.95, 1.10, 1.15], growth=0.38, event=1.1, payday=0.25, promos=7),
    "BTS-001": dict(week=[0.70, 0.75, 0.80, 0.85, 1.00, 1.40, 1.50], growth=-0.15, event=0.8, payday=0.30, promos=3),
}

# Магазины: поправка к недельному профилю (кто покупатели), собственный тренд и разовое изменение уровня
STORE_PROFILE = {
    "ALM-01": dict(week=[1.12, 1.12, 1.12, 1.10, 1.05, 0.78, 0.71], growth=-0.03),          # деловой центр, будни
    "AST-01": dict(week=[0.95, 0.95, 0.95, 1.00, 1.05, 1.08, 1.02], growth=0.10),           # жилой район
    "SHY-01": dict(week=[0.88, 0.86, 0.90, 0.94, 1.02, 1.12, 1.28], growth=0.18,            # закупка на неделю
                   shift=("2026-05-01", 0.82)),                                             # рядом открылся конкурент
    "ALM-E1": dict(week=[0.88, 0.88, 0.90, 0.95, 1.05, 1.20, 1.14], growth=0.08),           # торговый центр
    "AST-E1": dict(week=[1.08, 1.06, 1.05, 1.02, 1.05, 0.90, 0.84], growth=-0.06),          # много корпоративных
    "ALM-C1": dict(week=[1.00, 1.00, 1.02, 1.04, 1.08, 0.98, 0.88], growth=0.10),           # центральная улица
    "SHY-C1": dict(week=[0.86, 0.86, 0.90, 0.95, 1.00, 1.18, 1.25], growth=0.0),            # торговый центр
}


def shift_mult(dates: pd.DatetimeIndex, shift: tuple[str, float] | None) -> np.ndarray:
    """Разовое изменение уровня: плавный переход за три недели."""
    if not shift:
        return np.ones(len(dates))
    days = (dates - pd.Timestamp(shift[0])).days.to_numpy()
    return 1 + (shift[1] - 1) * np.clip(days / 21, 0, 1)


def demand_character(sku: str, store: str, dates: pd.DatetimeIndex, t_years: np.ndarray) -> np.ndarray:
    """Недельный профиль × тренд × сдвиг уровня × зарплатные дни для пары «товар × магазин»."""
    p, s = PROFILE[sku], STORE_PROFILE[store]
    week = np.array(p["week"]) * np.array(s["week"])
    week = week / week.mean()
    trend = np.exp((np.log1p(p["growth"]) + np.log1p(s["growth"])) * t_years)
    dom = dates.day.to_numpy()
    payday = np.where(((dom >= 10) & (dom <= 13)) | ((dom >= 25) & (dom <= 28)), 1 + p.get("payday", 0.0), 1.0)
    return (week[dates.day_of_week.to_numpy()] * trend * payday
            * shift_mult(dates, p.get("shift")) * shift_mult(dates, s.get("shift")))


def black_friday(year: int) -> date:
    """«Чёрная пятница» – пятница после четвёртого четверга ноября."""
    d = date(year, 11, 1)
    first_thu = d + timedelta(days=(3 - d.weekday()) % 7)
    return first_thu + timedelta(days=22)


def seasonal(kind: str, dates: pd.DatetimeIndex, temp_anom: np.ndarray) -> np.ndarray:
    doy = dates.day_of_year.to_numpy()
    month, day = dates.month.to_numpy(), dates.day.to_numpy()
    winter = np.cos(2 * np.pi * (doy - 15) / 365.25)  # +1 в январе, −1 в июле
    ones = np.ones(len(dates))
    # --- продукты
    if kind == "summer":
        return 1 + 0.25 * -winter + 0.012 * temp_anom
    if kind == "summer_strong":
        return np.exp(0.40 * -winter + 0.012 * temp_anom)  # без жёсткого порога: зимой спрос мал, но не «залипает»
    if kind == "summer_light":
        return 1 + 0.12 * -winter + 0.004 * temp_anom
    if kind == "winter":
        return 1 + 0.12 * winter
    if kind == "dairy":
        return 1 + 0.05 * winter
    # --- одежда: сезон + выход коллекций 1 марта и 1 сентября (всплеск, затухающий ~3 недели)
    days_from_spring = (doy - 60) % 365
    days_from_autumn = (doy - 244) % 365
    collection = 1 + 0.35 * np.exp(-days_from_spring / 10) + 0.35 * np.exp(-days_from_autumn / 10)
    if kind == "winter_wear":
        base = np.clip(0.55 + 0.85 * winter - 0.01 * temp_anom, 0.08, None)
        return base * collection
    if kind == "cold_wear":
        return np.clip(0.7 + 0.55 * winter - 0.008 * temp_anom, 0.15, None) * collection
    if kind == "summer_wear":
        return np.clip(1 - 0.6 * winter + 0.01 * temp_anom, 0.25, None) * collection
    if kind == "midseason":  # весна и осень
        return np.clip(0.75 + 0.45 * np.cos(4 * np.pi * (doy - 105) / 365.25), 0.3, None) * collection
    if kind == "all_season":
        back_to_school = np.where((month == 8) & (day >= 15), 1.5, 1.0)
        return (1 + 0.08 * winter) * back_to_school * collection
    # --- техника: подготовка к школе, выход новых смартфонов в сентябре
    if kind == "laptop":
        return np.where(((month == 8) & (day >= 10)) | ((month == 9) & (day <= 10)), 1.8, 1.0) * ones
    if kind in ("phone", "phone_flagship"):
        launch = (doy - 258) % 365  # ~15 сентября
        amp = 0.9 if kind == "phone_flagship" else 0.3
        return 1 + amp * np.exp(-launch / 21)
    if kind == "tv":
        return 1 + 0.15 * winter
    return ones


def electronics_events(dates: pd.DatetimeIndex) -> tuple[np.ndarray, np.ndarray]:
    """Множитель спроса и признак акции для техники: Чёрная пятница, 11.11, новогодний ажиотаж."""
    mult = np.ones(len(dates))
    promo = np.zeros(len(dates), dtype=bool)
    for i, d in enumerate(dates.date):
        bf = black_friday(d.year)
        delta = (d - bf).days
        if 0 <= delta <= 3:          # Чёрная пятница + выходные + «киберпонедельник»
            mult[i] *= [3.5, 2.8, 2.4, 1.8][delta]
            promo[i] = True
        elif -7 <= delta < 0:        # отложенный спрос перед распродажей
            mult[i] *= 0.75
        if d.month == 11 and d.day == 11:  # 11.11
            mult[i] *= 1.8
            promo[i] = True
        if d.month == 12 and d.day >= 15:  # подарки к Новому году
            mult[i] *= 1.5 + 0.06 * (d.day - 15)
        if d.month == 1 and d.day <= 10:
            mult[i] *= 0.7
        if d.month == 3 and 1 <= d.day <= 7:  # 8 Марта
            mult[i] *= 1.4
    return mult, promo


def clothing_events(dates: pd.DatetimeIndex) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Распродажи конца сезона (январь, июль; скидка 30 %) и Чёрная пятница (скидка 20 %)."""
    mult = np.ones(len(dates))
    promo = np.zeros(len(dates), dtype=bool)
    discount = np.ones(len(dates))
    for i, d in enumerate(dates.date):
        if (d.month == 1 and 3 <= d.day <= 31) or (d.month == 7 and 10 <= d.day <= 31):
            mult[i] *= 1.6
            promo[i] = True
            discount[i] = 0.7
        delta = (d - black_friday(d.year)).days
        if 0 <= delta <= 2:
            mult[i] *= 2.2
            promo[i] = True
            discount[i] = 0.8
        if d.month == 12 and d.day >= 18:
            mult[i] *= 1.35
        if d.month == 3 and 1 <= d.day <= 7:
            mult[i] *= 1.3
    return mult, promo, discount


def simulate_stock(rng, demand, plan, lead, pack, shelf, days):
    """Периодический заказ до уровня S с поставкой через lead дней; продажи ограничены остатком.

    Уровень S пересчитывается по среднему спросу последних 28 дней (plan – ожидаемый спрос для старта)."""
    review = 2 if shelf and shelf <= 7 else (14 if lead >= 14 else 7)
    stock = max(plan * (review + lead) * 1.15, 3.0 * pack)
    pipeline: dict[int, float] = {}
    sold_arr, stock_arr = np.zeros(days), np.zeros(days)
    for i in range(days):
        stock += pipeline.pop(i, 0.0)
        sold = min(demand[i], stock)
        stock -= sold
        if i % review == 0:
            avg = demand[i - 27:i + 1].mean() if i >= 27 else plan
            s_level = max(avg * (review + lead) * 1.2, 3.0 * pack)
            need = max(0.0, s_level - stock - sum(pipeline.values()))
            if rng.random() < 0.04:  # сбой поставки
                need *= 0.3
            need = np.ceil(need / pack) * pack
            pipeline[i + lead] = pipeline.get(i + lead, 0.0) + need
        sold_arr[i], stock_arr[i] = sold, stock
    return sold_arr, stock_arr


def generate(out: Path, start: date, days: int, seed: int = 7) -> None:
    rng = np.random.default_rng(seed)
    out.mkdir(parents=True, exist_ok=True)
    dates = pd.date_range(start, periods=days, freq="D")
    doy = dates.day_of_year.to_numpy()
    t_years = np.arange(days) / 365.25
    kz = holidays.country_holidays("KZ", years=range(dates[0].year, dates[-1].year + 2))
    is_hol = np.array([d.date() in kz for d in dates])
    pre_hol = np.array([(d + timedelta(days=1)).date() in kz for d in dates]) & ~is_hol
    # Новогодний / наурызский ажиотаж: 5 дней до 31.12 и 21.03
    rush = np.array([(d.month == 12 and d.day >= 26) or (d.month == 3 and 16 <= d.day <= 20) for d in dates])
    el_mult, el_promo = electronics_events(dates)
    cl_mult, cl_promo, cl_disc = clothing_events(dates)

    ext_rows, sales_rows = [], []
    weather: dict[str, np.ndarray] = {}
    for code, name, city, region, stype, sf, (tmean, tamp) in STORES:
        if region in weather:
            continue
        temp = tmean - tamp * np.cos(2 * np.pi * (doy - 15) / 365.25) + rng.normal(0, 3.0, days)
        prec = np.clip(rng.gamma(0.6, 2.0, days) - 0.8, 0, None).round(1)
        weather[region] = temp
        for i, d in enumerate(dates):
            ext_rows.append((d.date().isoformat(), region, round(float(temp[i]), 1), float(prec[i]), int(is_hol[i])))

    for code, name, city, region, stype, sf, (tmean, tamp) in STORES:
        temp = weather[region]
        clim = tmean - tamp * np.cos(2 * np.pi * (doy - 15) / 365.25)
        anom = temp - clim + (clim - 12)  # отклонение от «комфортных» 12 °C
        for ptype, sku, pname, cat, unit, price, shelf, lead, pack, base, kind in PRODUCTS:
            if ptype != stype:
                continue
            prof = PROFILE[sku]
            # ассортиментный перекос магазина: одни товары здесь популярнее, другие – слабее
            base_s = base * sf * rng.lognormal(0, 0.30)
            # собственные промоакции товара, скидка 15 %; отклик на акцию у каждого ряда свой
            promo = np.zeros(days, dtype=bool)
            for s in rng.choice(days - 7, size=int(days / 365 * prof["promos"]), replace=False):
                promo[s:s + 7] = True
            price_k = np.where(promo, 0.85, 1.0)
            mult = (demand_character(sku, code, dates, t_years) * seasonal(kind, dates, anom)
                    * np.where(promo, rng.uniform(1.2, 1.7), 1.0))
            event = prof.get("event", 1.0)
            if stype == "grocery":
                prices = price * price_k * (1 + 0.04 * t_years)  # инфляция цен
                hol_eff = {"holiday": 1.35, "holiday_strong": 1.6}.get(kind, 1.12)
                mult = mult * np.where(pre_hol, hol_eff, 1.0) * np.where(is_hol, 0.85, 1.0)
                if kind.startswith("holiday"):
                    mult = mult * np.where(rush, hol_eff, 1.0)
                noise = 0.06
            elif stype == "electronics":
                promo = promo | el_promo
                price_k = np.where(el_promo, 0.8, price_k)
                prices = price * price_k * (1 - 0.05 * t_years)  # техника дешевеет со временем
                mult = mult * el_mult ** event * np.where(is_hol, 1.15, 1.0)
                noise = 0.12
            else:
                promo = promo | cl_promo
                price_k = np.minimum(price_k, cl_disc)
                prices = price * price_k * (1 + 0.05 * t_years)
                mult = mult * cl_mult ** event * np.where(is_hol, 1.2, 1.0)
                noise = 0.10
            lam = base_s * mult * rng.lognormal(0, noise, days)
            demand = rng.poisson(lam).astype(float)
            sold, stock = simulate_stock(rng, demand, (base_s * mult)[:28].mean(), lead, pack, shelf, days)
            for i in range(days):
                sales_rows.append((dates[i].date().isoformat(), sku, code, int(sold[i]),
                                   round(sold[i] * prices[i], 2), int(stock[i]), int(promo[i]), round(prices[i], 2)))

    pd.DataFrame([(c, n, ci, r, t) for c, n, ci, r, t, *_ in STORES],
                 columns=["code", "name", "city", "region", "store_type"]).to_csv(out / "stores.csv", index=False)
    pd.DataFrame([p[1:9] for p in PRODUCTS],
                 columns=["sku", "name", "category", "unit", "price", "shelf_life", "lead_time_days",
                          "pack_size"]).to_csv(out / "products.csv", index=False)
    pd.DataFrame(ext_rows, columns=["date", "region", "temperature", "precipitation", "is_holiday"]).to_csv(
        out / "external_factors.csv", index=False)
    pd.DataFrame(sales_rows, columns=["date", "sku", "store", "quantity", "revenue", "stock_left", "is_promo",
                                      "price"]).to_csv(out / "sales.csv", index=False)
    print(f"Готово: {out} – {len(sales_rows)} строк продаж, {len(PRODUCTS)} товаров, {len(STORES)} магазинов")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "sample_data"))
    ap.add_argument("--start", default="2024-12-01")
    ap.add_argument("--days", type=int, default=730)
    a = ap.parse_args()
    generate(Path(a.out), date.fromisoformat(a.start), a.days)
