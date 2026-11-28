"""Kiểm tra nhanh toàn bộ callback của ứng dụng, không cần mở trình duyệt.

    python smoke_test.py

Script gửi các yêu cầu giống hệt trình duyệt vào server Dash (qua Flask test client) rồi đối chiếu kết quả
với tính toán trực tiếp bằng pandas. In "OK" cho từng bước; có lỗi thì dừng và báo rõ.
"""
from __future__ import annotations

import sys

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

import app as webapp  # noqa: E402  (nạp bố cục + callback; không khởi động server)
import bike_models as bm  # noqa: E402

client = webapp.app.server.test_client()


def post(outputs, inputs, state=(), changed=()):
    """Gửi một yêu cầu callback. Trả về dict {"id.prop": giá trị}; trả None nếu callback PreventUpdate (HTTP 204)."""
    ids = [f"{i}.{p}" for i, p in outputs]
    payload = {
        "output": ids[0] if len(ids) == 1 else ".." + "...".join(ids) + "..",
        "outputs": ([{"id": i, "property": p} for i, p in outputs] if len(ids) > 1
                    else {"id": outputs[0][0], "property": outputs[0][1]}),
        "inputs": [{"id": i, "property": p, "value": v} for i, p, v in inputs],
        "state": [{"id": i, "property": p, "value": v} for i, p, v in state],
        "changedPropIds": list(changed),
    }
    r = client.post("/_dash-update-component", json=payload)
    if r.status_code == 204:
        return None
    assert r.status_code == 200, f"HTTP {r.status_code}: {r.get_data(as_text=True)[:600]}"
    resp = r.get_json()["response"]
    if "props" in resp:  # callback một đầu ra
        out = {f"{outputs[0][0]}.{k}": v for k, v in resp["props"].items()}
    else:
        out = {f"{cid}.{prop}": v for cid, props in resp.items() for prop, v in props.items()}
    return out or None  # không có đầu ra nào thay đổi (toàn no_update) => coi như PreventUpdate


def ok(msg):
    print("OK  ", msg)


def text_of(node) -> str:
    """Gom toàn bộ chữ trong một cây component Dash (dạng JSON)."""
    if isinstance(node, dict):
        return text_of(node.get("props", {}).get("children"))
    if isinstance(node, list):
        return " ".join(text_of(n) for n in node)
    return "" if node is None else str(node)


def main() -> None:
    client.get("/_dash-layout")
    client.get("/_dash-dependencies")

    # ------------------------------------------------------------------ trang khám phá
    for ds in webapp.bd.DATASETS:
        options = post([("ex-year", "options")], [("ex-dataset", "value", ds)])
        assert options["ex-year.options"][0] == {"label": "Tất cả các năm", "value": "all"}
        assert [item["value"] for item in options["ex-year.options"][1:]] == webapp.YEARS[ds]
    ok("Dropdown năm có đúng các năm của từng bộ dữ liệu")

    for ds in webapp.bd.DATASETS:
        for group in webapp.GROUPS:
            for n_intervals in (0, 1):
                r = post([("ex-pcp", "figure")],
                         [("ex-dataset", "value", ds), ("ex-year", "value", "all"),
                          ("ex-group", "value", group),
                          ("ex-calendar-cols", "value", webapp.CALENDAR_COLS),
                          ("ex-load-all", "n_intervals", n_intervals),
                          ("ex-brush", "data", {})])
                dims = r["ex-pcp.figure"]["data"][0]["dimensions"]
                assert len(dims) == len(webapp.DIM_COLS)
                assert dims[1]["label"] == "Ngày"
                lines = len(dims[0]["values"])
                expected = min(len(webapp.DATA[ds]), webapp.MAX_LINES) if n_intervals == 0 else len(webapp.DATA[ds])
                assert lines == expected, (ds, group, n_intervals, lines, expected)
    ok("Parallel Coordinates vẽ được cho 3 bộ dữ liệu x 4 cách tô màu")

    subset = post([("ex-pcp", "figure")],
                  [("ex-dataset", "value", "Washington"), ("ex-year", "value", "all"),
                   ("ex-group", "value", "season"),
                   ("ex-calendar-cols", "value", ["hour"]), ("ex-load-all", "n_intervals", 1),
                   ("ex-brush", "data", {})])
    subset_dims = subset["ex-pcp.figure"]["data"][0]["dimensions"]
    assert [d["label"] for d in subset_dims] == ["Giờ", "Nhiệt độ (°C)", "Độ ẩm (%)",
                                                  "Gió", "Lượt thuê / giờ"]
    ok("Checkbox chỉ giữ các trục lịch được chọn và luôn giữ trục thời tiết/lượt thuê")

    df = webapp.DATA["Washington"]
    year = webapp.YEARS["Washington"][0]
    year_result = post([("ex-stats", "children"), ("ex-donut-total", "figure"),
                        ("ex-donut-group", "figure"), ("ex-legend", "children"), ("ex-table", "data")],
                       [("ex-brush", "data", {}), ("ex-dataset", "value", "Washington"),
                        ("ex-year", "value", year), ("ex-group", "value", "season"),
                        ("ex-calendar-cols", "value", webapp.CALENDAR_COLS)])
    expected_year = df[df["dt"].dt.year == year]
    assert len(year_result["ex-table.data"]) == len(expected_year)
    year_pie = year_result["ex-donut-total.figure"]["data"][0]["values"]
    assert year_pie == [len(expected_year), 0], year_pie
    ok(f"Lọc năm {year} cập nhật đúng bảng và donut")

    brush = {"dataset": "Washington", "group": "season", "ranges": {}}

    def brush_event(restyle):
        nonlocal brush
        r = post([("ex-brush", "data")],
                 [("ex-pcp", "restyleData", restyle), ("ex-dataset", "value", "Washington"),
                  ("ex-year", "value", "all"),
                  ("ex-group", "value", "season"), ("ex-calendar-cols", "value", webapp.CALENDAR_COLS),
                  ("ex-donut-group", "clickData", None)],
                  [("ex-brush", "data", brush)], changed=["ex-pcp.restyleData"])
        brush = r["ex-brush.data"]
        return brush["ranges"]

    assert brush_event([{"dimensions[0].constraintrange": [[7, 9]]}, [0]]) == {"hour": [[7.0, 9.0]]}
    rng = brush_event([{"dimensions[7].constraintrange": [200, 500]}, [0]])  # dạng một khoảng [lo, hi]
    assert rng == {"hour": [[7.0, 9.0]], "y": [[200.0, 500.0]]}, rng
    rng = brush_event([{"dimensions[4].constraintrange": [[10, 15], [25, 30]]}, [0]])  # hai khoảng trên một trục
    assert rng["temp"] == [[10.0, 15.0], [25.0, 30.0]], rng
    ok("Đọc đúng sự kiện lọc (một khoảng, hai khoảng, nhiều trục)")

    r = post([("ex-stats", "children"), ("ex-donut-total", "figure"), ("ex-donut-group", "figure"),
              ("ex-legend", "children"), ("ex-table", "data")],
             [("ex-brush", "data", brush), ("ex-dataset", "value", "Washington"),
              ("ex-year", "value", "all"), ("ex-group", "value", "season"),
              ("ex-calendar-cols", "value", webapp.CALENDAR_COLS)])
    expected = df[df.hour.between(7, 9) & df.y.between(200, 500)
                  & (df.temp.between(10, 15) | df.temp.between(25, 30))]
    assert len(r["ex-table.data"]) == len(expected), (len(r["ex-table.data"]), len(expected))
    pie = r["ex-donut-total.figure"]["data"][0]["values"]
    assert pie == [len(expected), len(df) - len(expected)], pie
    assert sum(r["ex-donut-group.figure"]["data"][0]["values"]) == len(expected)
    ok(f"Bộ lọc nhiều trục: {len(expected)}/{len(df)} giờ — bảng, donut và thống kê khớp pandas")

    assert brush_event([{"dimensions[0].constraintrange": None}, [0]]).get("hour") is None
    assert brush_event([{"dimensions[7].constraintrange": [None]}, [0]]).get("y") is None
    ok("Xóa vùng lọc (None và [None]) hoạt động")

    r = post([("ex-brush", "data")],
             [("ex-pcp", "restyleData", None), ("ex-dataset", "value", "Seoul"),
              ("ex-year", "value", "all"),
              ("ex-group", "value", "season"), ("ex-calendar-cols", "value", webapp.CALENDAR_COLS),
              ("ex-donut-group", "clickData", None)],
             [("ex-brush", "data", brush)], changed=["ex-dataset.value"])
    assert r["ex-brush.data"] == {"dataset": "Seoul", "year": "all", "group": "season", "ranges": {}, "groups": []}
    ok("Đổi bộ dữ liệu thì xóa vùng lọc cũ")

    hidden = post([("ex-brush", "data")],
                  [("ex-pcp", "restyleData", None), ("ex-dataset", "value", "Washington"),
                   ("ex-year", "value", "all"),
                   ("ex-group", "value", "season"), ("ex-calendar-cols", "value", ["hour", "month", "weekday"]),
                   ("ex-donut-group", "clickData", None)],
                  [("ex-brush", "data", {"dataset": "Washington", "group": "season",
                                         "ranges": {"hour": [[7, 9]], "day": [[1, 10]], "y": [[200, 500]]}})],
                  changed=["ex-calendar-cols.value"])
    assert hidden["ex-brush.data"]["ranges"] == {"hour": [[7, 9]], "y": [[200, 500]]}
    ok("Ẩn trục lịch thì xóa brush của trục đó")

    def donut_event(point_number):
        nonlocal brush
        r = post([("ex-brush", "data")],
                 [("ex-pcp", "restyleData", None), ("ex-dataset", "value", "Washington"),
                  ("ex-year", "value", "all"),
                  ("ex-group", "value", "season"), ("ex-calendar-cols", "value", webapp.CALENDAR_COLS),
                  ("ex-donut-group", "clickData", {"points": [{"pointNumber": point_number}]})],
                 [("ex-brush", "data", brush)], changed=["ex-donut-group.clickData"])
        brush = r["ex-brush.data"]
        return brush

    brush = {"dataset": "Washington", "group": "season", "ranges": {}, "groups": []}
    assert donut_event(0)["groups"] == [0]
    assert donut_event(1)["groups"] == [0, 1]
    assert donut_event(0)["groups"] == [1]
    assert donut_event(1)["groups"] == []
    ok("Donut hỗ trợ chọn nhiều lát, toggle và bỏ lọc khi bỏ lựa chọn cuối")

    donut_event(0)
    donut_event(1)
    filtered = post([("ex-stats", "children"), ("ex-donut-total", "figure"), ("ex-donut-group", "figure"),
                     ("ex-legend", "children"), ("ex-table", "data")],
                    [("ex-brush", "data", brush), ("ex-dataset", "value", "Washington"),
                     ("ex-year", "value", "all"),
                     ("ex-group", "value", "season"), ("ex-calendar-cols", "value", webapp.CALENDAR_COLS)])
    expected_groups = df[df.g_season.isin([0, 1])]
    assert len(filtered["ex-table.data"]) == len(expected_groups)
    assert sum(filtered["ex-donut-group.figure"]["data"][0]["values"]) == len(expected_groups)
    filtered_pcp = post([("ex-pcp", "figure")],
                        [("ex-dataset", "value", "Washington"), ("ex-year", "value", "all"),
                         ("ex-group", "value", "season"),
                         ("ex-calendar-cols", "value", webapp.CALENDAR_COLS),
                         ("ex-load-all", "n_intervals", 1), ("ex-brush", "data", brush)])
    assert len(filtered_pcp["ex-pcp.figure"]["data"][0]["dimensions"][0]["values"]) == len(expected_groups)
    scatter = post([("ex-scatter-temp", "figure"), ("ex-scatter-hum", "figure"), ("ex-scatter-wind", "figure")],
                   [("ex-brush", "data", brush), ("ex-dataset", "value", "Washington"),
                    ("ex-year", "value", "all"),
                    ("ex-group", "value", "season")])
    assert all(len(scatter[f"ex-scatter-{suffix}.figure"]["data"]) == 1
               for suffix in ("temp", "hum", "wind"))
    assert all(1 <= len(scatter[f"ex-scatter-{suffix}.figure"]["data"][0]["x"]) <= 20
               for suffix in ("temp", "hum", "wind"))
    ok("Donut lọc đúng dữ liệu bảng và thống kê theo nhiều nhóm")

    # ------------------------------------------------------------------ trang dự đoán
    r = post([("blk-lag", "style"), ("blk-nolag", "style"), ("blk-lags", "style")], [("pr-mode", "value", "nolag")])
    assert r["blk-lag.style"] == {"display": "none"} and r["blk-nolag.style"] == {}
    ok("Chuyển kiểu dự đoán ẩn/hiện đúng các khối nhập liệu")

    print("\nDự đoán thử trên tập kiểm tra (kiểu có biến trễ) và kịch bản (không biến trễ):")
    print(f"{'bộ dữ liệu':<11}{'giờ':>4}  {'thực tế':>8}  " + "  ".join(f"{n[:9]:>9}" for n in bm.MODEL_NAMES))
    for ds in webapp.bd.DATASETS:
        r = post([("pr-date", "min_date_allowed"), ("pr-date", "max_date_allowed"), ("pr-date", "date"),
                  ("pr-date", "initial_visible_month"), ("pr-date", "disabled_days"),
                  ("pr-temp", "min"), ("pr-temp", "max"), ("pr-wind", "max")],
                 [("pr-dataset", "value", ds)])
        date = r["pr-date.date"]
        days = {d.date().isoformat() for d in bm.test_days(ds)}
        assert date in days and not (set(r["pr-date.disabled_days"]) & days), f"{ds}: lịch chọn ngày sai"
        filled = None
        for hour in (8, 17, 12, 9, 18, 14):  # tìm một giờ có số liệu thật
            filled = post([("pr-temp", "value"), ("pr-hum", "value"), ("pr-wind", "value"), ("pr-holiday", "value"),
                           ("pr-lag1", "value"), ("pr-lag2", "value"), ("pr-lag3", "value"),
                           ("pr-lag24", "value"), ("pr-lag168", "value")],
                          [("pr-dataset", "value", ds), ("pr-mode", "value", "lag"), ("pr-date", "date", date),
                           ("pr-hour", "value", hour)], changed=["pr-hour.value"])
            if filled is not None:
                break
        assert filled is not None, f"{ds}: không tìm được giờ nào có số liệu thật trong ngày {date}"
        assert "pr-temp.value" in filled, f"{ds}: callback fill_inputs trả về thiếu trường: {filled}"

        def args(mode, **kw):
            base = dict(dataset=ds, mode=mode, model="Gradient Boosting", date=date, hour=hour, month=7, wd=2,
                        temp=filled["pr-temp.value"], hum=filled["pr-hum.value"], wind=filled["pr-wind.value"],
                        holiday=filled["pr-holiday.value"], l1=filled["pr-lag1.value"], l2=filled["pr-lag2.value"],
                        l3=filled["pr-lag3.value"], l24=filled["pr-lag24.value"], l168=filled["pr-lag168.value"])
            base.update(kw)
            order = [("pr-dataset", "dataset"), ("pr-mode", "mode"), ("pr-model", "model"), ("pr-date", "date"),
                     ("pr-hour", "hour"), ("pr-month", "month"), ("pr-wd", "wd"), ("pr-temp", "temp"),
                     ("pr-hum", "hum"), ("pr-wind", "wind"), ("pr-holiday", "holiday"), ("pr-lag1", "l1"),
                     ("pr-lag2", "l2"), ("pr-lag3", "l3"), ("pr-lag24", "l24"), ("pr-lag168", "l168")]
            prop = {"pr-date": "date"}
            return [(i, prop.get(i, "value"), base[k]) for i, k in order]

        outs = [("pr-result", "children"), ("pr-bar", "figure"), ("pr-day", "figure"), ("pr-metrics", "children")]
        res = post(outs, args("lag"))
        bars = res["pr-bar.figure"]["data"][0]
        preds = bars["y"][:5]
        assert len(bars["y"]) == 8 and all(p >= 0 for p in preds)  # 5 mô hình + 3 đường cơ sở
        actual = bm.test_row(ds, date, hour)["y"]
        print(f"{ds:<11}{hour:>4}  {actual:>8.0f}  " + "  ".join(f"{p:>9.0f}" for p in preds))
        assert "Thực tế" in text_of(res["pr-result.children"])
        assert len(res["pr-day.figure"]["data"]) == 2

        res = post(outs, args("nolag"))
        assert len(res["pr-bar.figure"]["data"][0]["y"]) == 5
        assert len(res["pr-day.figure"]["data"]) == 5
        assert "R²" in text_of(res["pr-metrics.children"])

        # đổi sang mô hình khác và sửa thủ công một biến trễ => dự đoán phải đổi
        a = post(outs, args("lag", model="Ridge"))["pr-bar.figure"]["data"][0]["y"][:5]
        b = post(outs, args("lag", model="Ridge", l1=int(filled["pr-lag1.value"]) + 300))["pr-bar.figure"]["data"][0]["y"][:5]
        assert a != b
    ok("Dự đoán chạy được cho 3 bộ dữ liệu x 2 kiểu x 5 mô hình; sửa biến trễ làm dự đoán đổi")

    r = post([("page-explore", "className"), ("page-predict", "className")], [("tabs", "value", "predict")])
    assert r["page-explore.className"] == "page hidden" and r["page-predict.className"] == "page"
    r = post([("tabs", "value")], [("url", "search", "?tab=predict")], [("tabs", "value", "explore")])
    assert r == {"tabs.value": "predict"}
    assert post([("tabs", "value")], [("url", "search", "")], [("tabs", "value", "explore")]) is None
    ok("Chuyển tab và mở thẳng trang dự đoán bằng ?tab=predict")
    print("\nTất cả kiểm tra đạt.")


if __name__ == "__main__":
    main()
