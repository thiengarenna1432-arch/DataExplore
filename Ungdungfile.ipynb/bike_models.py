"""Đặc trưng, 5 mô hình hồi quy và hàm dự đoán — GIỐNG notebook báo cáo (baocaopython.ipynb).

  - Bài toán: dự báo số lượt thuê của một giờ.
  - Chia train/test 80/20 THEO THỜI GIAN, siêu tham số cố định như báo cáo.
  - Hai biến thể đặc trưng:
        "lag"   : lịch + thời tiết + biến trễ 1, 2, 3, 24, 168 giờ  (dự báo giờ kế tiếp)
        "nolag" : chỉ lịch + thời tiết                                (kịch bản "nếu như...")
"""
from __future__ import annotations

import json
import threading
import time
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import TransformedTargetRegressor
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.neighbors import KNeighborsRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVR

from bike_data import BASE_DIR, load_all

MODEL_DIR = BASE_DIR / "models"
METRICS_FILE = MODEL_DIR / "metrics.json"

RANDOM_STATE = 42
TEST_RATIO = 0.20
LAGS = [1, 2, 3, 24, 168]
LAG_COLS = [f"lag_{k}" for k in LAGS]
CAL_WX = ["hour_sin", "hour_cos", "month_sin", "month_cos", "is_weekend", "is_holiday", "temp", "hum", "wind"]
FULL_FEATS = CAL_WX + LAG_COLS
FEATURES = {"lag": FULL_FEATS, "nolag": CAL_WX}
VARIANTS = ["lag", "nolag"]

MODEL_NAMES = ["Ridge", "KNN", "SVR", "Random Forest", "Gradient Boosting"]
PARAMS = {  # SIÊU THAM SỐ CỐ ĐỊNH: giống nhau ở cả 3 bộ dữ liệu (đúng như báo cáo)
    "Ridge": {"alpha": 1.0},
    "KNN": {"n_neighbors": 10},
    "SVR": {"kernel": "rbf", "C": 10, "epsilon": 0.1, "gamma": "scale"},
    "Random Forest": {"n_estimators": 100, "min_samples_leaf": 2},
    "Gradient Boosting": {"n_estimators": 200, "learning_rate": 0.1, "max_depth": 4},
}
BASELINES = {
    "lag_1": "Cơ sở: giờ trước (lag_1)",
    "lag_24": "Cơ sở: hôm qua cùng giờ (lag_24)",
    "lag_168": "Cơ sở: tuần trước cùng giờ (lag_168)",
}
MEAN_BASELINE = "Cơ sở: đoán trung bình train"

_LOCK = threading.RLock()


# --------------------------------------------------------------------------- đặc trưng
def make_supervised(d: pd.DataFrame) -> pd.DataFrame:
    """Lịch giờ ĐẦY ĐỦ -> biến trễ bằng shift -> bỏ dòng thiếu y hoặc thiếu biến trễ."""
    full = pd.date_range(d["dt"].min(), d["dt"].max(), freq="h")
    g = d.set_index("dt")[["y", "is_holiday", "temp", "hum", "wind"]].reindex(full)
    g.index.name = "dt"
    for k in LAGS:
        g[f"lag_{k}"] = g["y"].shift(k)
    hr = g.index.hour.to_numpy()
    mo = g.index.month.to_numpy()
    wd = g.index.dayofweek.to_numpy()
    g["hour_sin"] = np.sin(2 * np.pi * hr / 24)
    g["hour_cos"] = np.cos(2 * np.pi * hr / 24)
    g["month_sin"] = np.sin(2 * np.pi * (mo - 1) / 12)
    g["month_cos"] = np.cos(2 * np.pi * (mo - 1) / 12)
    g["is_weekend"] = (wd >= 5).astype(int)
    ok = g["y"].notna() & g[LAG_COLS].notna().all(axis=1)
    return g.loc[ok].copy()


@lru_cache(maxsize=None)
def supervised(dataset: str) -> tuple[pd.DataFrame, int]:
    """Trả về (bảng đặc trưng, vị trí cắt train/test). Phần sau vị trí cắt là tập test."""
    sup = make_supervised(load_all()[dataset])
    return sup, int(len(sup) * (1 - TEST_RATIO))


def build_features(hour, month, is_weekend, is_holiday, temp, hum, wind, lags: dict | None = None) -> pd.DataFrame:
    """Dựng bảng đặc trưng từ giá trị người dùng nhập. `hour` có thể là một số hoặc mảng (vd. 0..23)."""
    hour = np.atleast_1d(np.asarray(hour, dtype=float))
    n = hour.size

    def const(v):
        return np.full(n, float(v))

    data = {
        "hour_sin": np.sin(2 * np.pi * hour / 24),
        "hour_cos": np.cos(2 * np.pi * hour / 24),
        "month_sin": const(np.sin(2 * np.pi * (month - 1) / 12)),
        "month_cos": const(np.cos(2 * np.pi * (month - 1) / 12)),
        "is_weekend": const(is_weekend),
        "is_holiday": const(is_holiday),
        "temp": const(temp),
        "hum": const(hum),
        "wind": const(wind),
    }
    for col in LAG_COLS:
        data[col] = const((lags or {}).get(col, np.nan))
    return pd.DataFrame(data)


# --------------------------------------------------------------------------- mô hình
def make_model(name: str):
    p = PARAMS[name]
    if name == "Ridge":
        return make_pipeline(StandardScaler(), Ridge(**p))
    if name == "KNN":
        return make_pipeline(StandardScaler(), KNeighborsRegressor(**p))
    if name == "SVR":  # chuẩn hóa cả biến mục tiêu như báo cáo
        return TransformedTargetRegressor(regressor=make_pipeline(StandardScaler(), SVR(**p)),
                                          transformer=StandardScaler())
    if name == "Random Forest":
        return RandomForestRegressor(random_state=RANDOM_STATE, n_jobs=-1, **p)
    if name == "Gradient Boosting":
        return GradientBoostingRegressor(random_state=RANDOM_STATE, **p)
    raise ValueError(f"Mô hình không hợp lệ: {name}")


def evaluate(y_true, y_pred) -> dict:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    return {
        "MAE": float(mean_absolute_error(y_true, y_pred)),
        "RMSE": float(np.sqrt(mean_squared_error(y_true, y_pred))),
        "R2": float(r2_score(y_true, y_pred)),
    }


def _model_file(dataset: str, variant: str, name: str) -> Path:
    return MODEL_DIR / f"{dataset.lower()}_{variant}_{name.lower().replace(' ', '_')}.joblib"


def load_metrics() -> dict:
    if METRICS_FILE.exists():
        return json.loads(METRICS_FILE.read_text(encoding="utf-8"))
    return {}


def _save_metrics(metrics: dict) -> None:
    MODEL_DIR.mkdir(exist_ok=True)
    tmp = METRICS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(METRICS_FILE)


def train_variant(dataset: str, variant: str, force: bool = False, log=print) -> None:
    """Huấn luyện 5 mô hình (nếu chưa có file) cho một bộ dữ liệu + một biến thể, rồi ghi metrics.json."""
    with _LOCK:
        sup, split = supervised(dataset)
        feats = FEATURES[variant]
        tr, te = sup.iloc[:split], sup.iloc[split:]
        MODEL_DIR.mkdir(exist_ok=True)
        metrics = load_metrics()
        entry = metrics.setdefault(dataset, {})
        res = entry.setdefault(variant, {})
        for name in MODEL_NAMES:
            f = _model_file(dataset, variant, name)
            if f.exists() and name in res and not force:
                continue
            t0 = time.time()
            model = make_model(name).fit(tr[feats], tr["y"])
            pred = model.predict(te[feats])
            res[name] = {**evaluate(te["y"], pred), "sec": round(time.time() - t0, 1)}
            joblib.dump(model, f, compress=3)
            log(f"  [{dataset} · {variant}] {name:<18} R2 = {res[name]['R2']:.3f}  MAE = {res[name]['MAE']:.1f}  ({res[name]['sec']} s)")
        if variant == "lag":
            base = {MEAN_BASELINE: evaluate(te["y"], np.full(len(te), tr["y"].mean()))}
            for col, label in BASELINES.items():
                base[label] = evaluate(te["y"], te[col].to_numpy())
            entry["baseline"] = base
        entry["split"] = {
            "n_train": int(len(tr)), "n_test": int(len(te)),
            "train": [str(tr.index.min().date()), str(tr.index.max().date())],
            "test": [str(te.index.min().date()), str(te.index.max().date())],
        }
        _save_metrics(metrics)


@lru_cache(maxsize=None)
def get_model(dataset: str, variant: str, name: str):
    """Nạp mô hình từ models/; nếu chưa có thì huấn luyện (lần đầu sẽ mất vài chục giây)."""
    f = _model_file(dataset, variant, name)
    if not f.exists():
        train_variant(dataset, variant)
    return joblib.load(f)


def predict_all(dataset: str, variant: str, X: pd.DataFrame) -> dict[str, np.ndarray]:
    """Dự đoán bằng cả 5 mô hình; số lượt thuê không âm nên cắt dưới ở 0."""
    X = X[FEATURES[variant]]
    return {name: np.clip(get_model(dataset, variant, name).predict(X), 0, None) for name in MODEL_NAMES}


# --------------------------------------------------------------------------- truy vấn tập test
def test_window(dataset: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    sup, split = supervised(dataset)
    return sup.index[split], sup.index[-1]


def test_days(dataset: str) -> list[pd.Timestamp]:
    """Các ngày trong tập test có ít nhất một giờ số liệu thật (đã sắp xếp tăng dần)."""
    sup, split = supervised(dataset)
    return list(sup.index[split:].normalize().unique())


def test_row(dataset: str, date, hour: int):
    """Dòng dữ liệu thật của (ngày, giờ) trong tập test; None nếu giờ đó không có."""
    sup, split = supervised(dataset)
    ts = pd.Timestamp(date).normalize() + pd.Timedelta(hours=int(hour))
    if ts in sup.index and sup.index.get_loc(ts) >= split:
        return sup.loc[ts]
    return None


def test_day(dataset: str, date) -> pd.DataFrame:
    sup, split = supervised(dataset)
    day = sup.iloc[split:]
    d0 = pd.Timestamp(date).normalize()
    return day[(day.index >= d0) & (day.index < d0 + pd.Timedelta(days=1))]
