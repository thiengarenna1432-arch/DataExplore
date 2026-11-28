"""Đọc và chuẩn hóa 3 bộ dữ liệu thuê xe đạp theo giờ: Washington D.C., Seoul, London.

Cách làm sạch GIỐNG notebook báo cáo (baocaopython.ipynb) để số liệu khớp báo cáo:
  - Washington: nhân lại temp/hum/windspeed (file gốc đã chuẩn hóa), bỏ casual/registered
    (vì cnt = casual + registered, dùng chúng sẽ rò rỉ biến mục tiêu).
  - Seoul: file mã hóa cp1252, bỏ các dòng Functioning Day = No (hệ thống ngừng hoạt động).
  - London: dùng t1 (nhiệt độ thực) làm nhiệt độ.

Cả 3 bộ được đưa về cùng một lược đồ: dt, y (số lượt thuê), is_holiday, temp, hum, wind.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

# Mọi đường dẫn tính từ vị trí file này, nên đổi tên thư mục dự án vẫn chạy bình thường.
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

DATASETS = ["Washington", "Seoul", "London"]
FILES = {"Washington": "hour.csv", "Seoul": "SeoulBikeData.csv", "London": "london_merged.csv"}
TITLES = {
    "Washington": "Washington D.C. (2011–2012)",
    "Seoul": "Seoul (12/2017–11/2018)",
    "London": "London (2015–2017)",
}

# Nhãn các nhóm dùng để tô màu / thống kê ở trang khám phá.
SEASONS = ["Đông", "Xuân", "Hạ", "Thu"]
DAYPARTS = ["Đêm (0–5h)", "Sáng (6–11h)", "Chiều (12–17h)", "Tối (18–23h)"]
DAYTYPES = ["Ngày thường", "Cuối tuần", "Ngày lễ"]
WEEKDAYS = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]


def _csv_path(dataset: str) -> Path:
    path = DATA_DIR / FILES[dataset]
    if not path.exists():
        raise FileNotFoundError(f"Không thấy {path}. Hãy đặt file {FILES[dataset]} vào thư mục data/.")
    return path


def _finalize(d: pd.DataFrame) -> pd.DataFrame:
    d = d.sort_values("dt").reset_index(drop=True)
    d["is_holiday"] = d["is_holiday"].astype(int)
    d["date"] = d["dt"].dt.normalize()
    d["day"] = d["dt"].dt.day
    d["hour"] = d["dt"].dt.hour
    d["month"] = d["dt"].dt.month
    d["weekday"] = d["dt"].dt.dayofweek  # 0 = Thứ Hai ... 6 = Chủ Nhật
    d["is_weekend"] = (d["weekday"] >= 5).astype(int)
    return d


def load_washington() -> pd.DataFrame:
    df = pd.read_csv(_csv_path("Washington"))
    d = pd.DataFrame({
        "dt": pd.to_datetime(df["dteday"]) + pd.to_timedelta(df["hr"], unit="h"),
        "y": df["cnt"],
        "is_holiday": df["holiday"],
        "temp": df["temp"] * 41,
        "hum": df["hum"] * 100,
        "wind": df["windspeed"] * 67,
    })
    return _finalize(d)


def load_seoul() -> pd.DataFrame:
    path, df = _csv_path("Seoul"), None
    for enc in ("utf-8", "cp1252", "latin-1"):
        try:
            df = pd.read_csv(path, encoding=enc)
            break
        except UnicodeDecodeError:
            continue
    # Chọn cột THEO VỊ TRÍ để không phụ thuộc cách mã hóa ký tự (°C, m/s...).
    df.columns = ["date", "y", "hour", "temp", "hum", "wind", "vis", "dew", "solar",
                  "rain", "snow", "season", "holiday", "functioning"]
    df = df[df["functioning"] != "No"]
    d = pd.DataFrame({
        "dt": pd.to_datetime(df["date"], format="%d/%m/%Y") + pd.to_timedelta(df["hour"], unit="h"),
        "y": df["y"],
        "is_holiday": (df["holiday"] == "Holiday").astype(int),
        "temp": df["temp"],
        "hum": df["hum"],
        "wind": df["wind"],
    })
    return _finalize(d)


def load_london() -> pd.DataFrame:
    df = pd.read_csv(_csv_path("London"))
    d = pd.DataFrame({
        "dt": pd.to_datetime(df["timestamp"]),
        "y": df["cnt"],
        "is_holiday": df["is_holiday"],
        "temp": df["t1"],
        "hum": df["hum"],
        "wind": df["wind_speed"],
    })
    return _finalize(d)


def _add_groups(d: pd.DataFrame) -> pd.DataFrame:
    """Thêm các cột nhóm (mã số 0..k-1) dùng để tô màu và vẽ donut."""
    d = d.copy()
    m = d["month"]
    d["g_season"] = np.select([m.isin([12, 1, 2]), m.isin([3, 4, 5]), m.isin([6, 7, 8])], [0, 1, 2], default=3)
    d["g_daypart"] = pd.cut(d["hour"], bins=[-1, 5, 11, 17, 23], labels=False).astype(int)
    d["g_daytype"] = np.where(d["is_holiday"] == 1, 2, np.where(d["is_weekend"] == 1, 1, 0))
    d["g_weekday"] = d["weekday"]
    d["dt_str"] = d["dt"].dt.strftime("%Y-%m-%d %H:00")
    return d


@lru_cache(maxsize=1)
def load_all() -> dict[str, pd.DataFrame]:
    """Nạp cả 3 bộ (chỉ đọc file một lần). Coi kết quả là dữ liệu chỉ-đọc."""
    loaders = {"Washington": load_washington, "Seoul": load_seoul, "London": load_london}
    return {name: _add_groups(fn()) for name, fn in loaders.items()}
