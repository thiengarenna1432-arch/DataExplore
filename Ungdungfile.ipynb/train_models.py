"""Huấn luyện và lưu 5 mô hình x 3 bộ dữ liệu x 2 biến thể đặc trưng vào thư mục models/.

    python train_models.py            # chỉ huấn luyện những mô hình còn thiếu
    python train_models.py --force    # huấn luyện lại tất cả
    python train_models.py --datasets Seoul London

Mất khoảng 2–4 phút (SVR, Random Forest và Gradient Boosting chiếm phần lớn thời gian).
Kết quả đánh giá trên tập test được ghi vào models/metrics.json và hiển thị trong ứng dụng.
"""
from __future__ import annotations

import argparse
import sys
import time

from bike_data import DATASETS
from bike_models import VARIANTS, load_metrics, train_variant


def main() -> None:
    # Khi đầu ra bị chuyển hướng (pipe/file), Windows có thể dùng bảng mã cp1252 và không in được tiếng Việt.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="huấn luyện lại kể cả khi đã có file mô hình")
    ap.add_argument("--datasets", nargs="*", default=DATASETS, choices=DATASETS, help="chỉ huấn luyện các bộ này")
    args = ap.parse_args()

    t0 = time.time()
    for ds in args.datasets:
        for variant in VARIANTS:
            train_variant(ds, variant, force=args.force)

    print("\nR² trên tập test (biến thể có biến trễ):")
    metrics = load_metrics()
    for ds in args.datasets:
        row = metrics.get(ds, {}).get("lag", {})
        print(f"  {ds:<11}", "  ".join(f"{name}: {m['R2']:.3f}" for name, m in row.items()))
    print(f"\nXong trong {(time.time() - t0) / 60:.1f} phút. Mô hình nằm trong thư mục models/.")


if __name__ == "__main__":
    main()
