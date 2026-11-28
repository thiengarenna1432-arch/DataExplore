"""Ứng dụng web: khám phá dữ liệu thuê xe đạp + dự đoán bằng 5 mô hình học máy (viết hoàn toàn bằng Python).

    python app.py        rồi mở  http://127.0.0.1:8050

Trang 1 "Khám phá dữ liệu"  — mô phỏng cách d3_cars hoạt động: Parallel Coordinates làm biểu đồ chính,
    kéo chuột trên một trục để lọc; hai donut, thống kê và bảng chi tiết cập nhật theo vùng lọc.
Trang 2 "Dự đoán"           — nhập giờ + thời tiết (+ biến trễ) rồi xem dự đoán của 5 mô hình trong báo cáo.
"""
from __future__ import annotations

import math
import os
import re
from datetime import timedelta

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dash import Dash, Input, Output, State, ctx, dash_table, dcc, html, no_update
from dash.exceptions import PreventUpdate

import bike_data as bd
import bike_models as bm

DATA = bd.load_all()
YEARS = {ds: sorted(DATA[ds]["dt"].dt.year.unique().tolist()) for ds in bd.DATASETS}

# ============================================================================ cấu hình trang khám phá
CALENDAR_COLS = ["hour", "day", "month", "weekday"]
FIXED_COLS = ["temp", "hum", "wind", "y"]
DIM_COLS = CALENDAR_COLS + FIXED_COLS
DIM_LABELS = {
    "hour": "Giờ", "day": "Ngày", "month": "Tháng", "weekday": "Thứ", "temp": "Nhiệt độ (°C)",
    "hum": "Độ ẩm (%)", "wind": "Gió", "y": "Lượt thuê / giờ",
}
DEFAULT_VISIBLE_COLS = DIM_COLS.copy()
MAX_LINES = 6000  # số đường tối đa vẽ trên Parallel Coordinates (số liệu bên dưới vẫn tính trên TOÀN BỘ dữ liệu)

GROUPS = {
    "season": {"label": "Mùa", "names": bd.SEASONS, "colors": ["#0a72ff", "#16be61", "#ffb209", "#ff6b3d"]},
    "daypart": {"label": "Khung giờ", "names": bd.DAYPARTS, "colors": ["#4c3fd1", "#ffb209", "#e72955", "#16be61"]},
    "daytype": {"label": "Loại ngày", "names": bd.DAYTYPES, "colors": ["#0a72ff", "#16be61", "#e72955"]},
    "weekday": {"label": "Thứ trong tuần", "names": bd.WEEKDAYS,
                "colors": ["#0a72ff", "#16be61", "#ffb209", "#ff6b3d", "#c602fe", "#e72955", "#85bfd1"]},
}
RANGES = {ds: {c: (float(df[c].min()), float(df[c].max())) for c in DIM_COLS} for ds, df in DATA.items()}
RESTYLE_KEY = re.compile(r"dimensions\[(\d+)\]\.constraintrange")

ACCENT = "#0a72ff"
MUTED = "#97a4bc"
NO_BAR = {"displayModeBar": False}


def fmt_int(x) -> str:
    return f"{int(round(float(x))):,}".replace(",", ".")


def fmt_dec(x, digits: int = 1) -> str:
    """Số thập phân kiểu Việt Nam: dấu phẩy, ví dụ 0,945."""
    return f"{float(x):.{digits}f}".replace(".", ",")


# ============================================================================ hàm dựng biểu đồ
def stepped_colorscale(colors: list[str]) -> list:
    k = len(colors)
    scale = []
    for i, c in enumerate(colors):
        scale += [[i / k, c], [(i + 1) / k, c]]
    return scale


def year_mask(df: pd.DataFrame, year: int | str | None) -> np.ndarray:
    if year in (None, "all"):
        return np.ones(len(df), dtype=bool)
    return df["dt"].dt.year.eq(int(year)).to_numpy(copy=True)


def build_pcp(dataset: str, group: str, visible_cols: list[str] | None = None,
              show_all: bool = False, ranges: dict | None = None,
              group_values: list[int] | None = None, year: int | str | None = "all") -> go.Figure:
    df = DATA[dataset]
    visible_cols = DEFAULT_VISIBLE_COLS if visible_cols is None else visible_cols
    mask = year_mask(df, year) & apply_brush(df, ranges or {})
    if group_values:
        mask &= df[f"g_{group}"].isin(group_values).to_numpy()
    df = df[mask]
    if not show_all and len(df) > MAX_LINES:
        df = df.sample(MAX_LINES, random_state=1)
    g = GROUPS[group]
    k = len(g["colors"])
    dims = []
    for col in visible_cols:
        lo, hi = RANGES[dataset][col]
        dim = dict(label=DIM_LABELS[col], values=df[col].tolist(), range=[lo, hi])
        if col == "weekday":
            dim.update(tickvals=list(range(7)), ticktext=bd.WEEKDAYS)
        elif col == "month":
            dim.update(tickvals=list(range(1, 13)))
        elif col == "hour":
            dim.update(tickvals=list(range(0, 24, 3)) + [23])
        elif col == "day":
            dim.update(tickvals=list(range(1, 32, 2)) + [31])
        dims.append(dim)
    fig = go.Figure(go.Parcoords(
        line=dict(color=df[f"g_{group}"].tolist(), colorscale=stepped_colorscale(g["colors"]),
                  cmin=-0.5, cmax=k - 0.5, showscale=False),
        dimensions=dims,
        unselected=dict(line=dict(color="#c9d3e6", opacity=0.08)),
        labelfont=dict(size=13), tickfont=dict(size=11), rangefont=dict(size=11),
    ))
    # Giữ trạng thái Plotly khi chỉ đổi danh sách cột hoặc chuyển từ mẫu sang toàn bộ dữ liệu.
    fig.update_layout(height=430, margin=dict(l=60, r=40, t=60, b=25), paper_bgcolor="white",
                      uirevision=f"{dataset}|{group}")
    return fig


def donut(labels, values, colors, center: str, selected: list[int] | None = None) -> go.Figure:
    selected = selected or []
    fig = go.Figure(go.Pie(
        labels=labels, values=values, hole=0.6, sort=False,
        marker=dict(colors=colors, line=dict(color="white", width=2)),
        pull=[0.06 if i in selected else 0 for i in range(len(labels))],
        textinfo="percent", hovertemplate="%{label}<br>%{value} giờ (%{percent})<extra></extra>"))
    fig.update_layout(showlegend=False, height=270, margin=dict(l=10, r=10, t=10, b=10),
                      annotations=[dict(text=center, x=0.5, y=0.5, showarrow=False,
                                        font=dict(size=20, color="#334155"))])
    return fig


def empty_fig(msg: str, height: int = 330) -> go.Figure:
    fig = go.Figure()
    fig.update_layout(height=height, margin=dict(l=20, r=20, t=20, b=20), plot_bgcolor="white",
                      xaxis=dict(visible=False), yaxis=dict(visible=False),
                      annotations=[dict(text=msg, x=0.5, y=0.5, xref="paper", yref="paper", showarrow=False,
                                        font=dict(size=14, color="#64748b"))])
    return fig


def filtered_data(dataset: str, group: str, brush: dict | None,
                  year: int | str | None = "all") -> pd.DataFrame:
    df = DATA[dataset]
    mask = year_mask(df, year)
    same = brush and brush.get("dataset") == dataset and brush.get("group") == group
    ranges = brush.get("ranges", {}) if same else {}
    group_values = brush.get("groups", []) if same else []
    mask &= apply_brush(df, ranges)
    if group_values:
        mask &= df[f"g_{group}"].isin(group_values).to_numpy()
    return df[mask]


def weather_trend(df: pd.DataFrame, col: str, label: str, color: str, bins: int = 20) -> go.Figure:
    if df.empty:
        summary = pd.DataFrame(columns=["x", "y", "n"])
        correlation = float("nan")
    else:
        edges = np.linspace(float(df[col].min()), float(df[col].max()), bins + 1)
        if np.allclose(edges[0], edges[-1]):
            summary = pd.DataFrame({"x": [edges[0]], "y": [df["y"].mean()], "n": [len(df)]})
        else:
            bucket = pd.cut(df[col], bins=edges, include_lowest=True, duplicates="drop")
            grouped = df.assign(_bucket=bucket).groupby("_bucket", observed=True).agg(
                x=(col, "mean"), y=("y", "mean"), n=("y", "size")
            ).reset_index(drop=True)
            summary = grouped[["x", "y", "n"]]
        correlation = df[col].corr(df["y"]) if df[col].nunique() > 1 and df["y"].nunique() > 1 else float("nan")

    fig = go.Figure()
    fig.add_scatter(
        x=summary["x"], y=summary["y"], mode="lines+markers", name="Lượt thuê trung bình",
        marker=dict(size=7, color=color), line=dict(color=color, width=2),
        customdata=summary[["n"]].to_numpy(),
        hovertemplate=f"{label}: %{{x:.2f}}<br>Lượt thuê TB: %{{y:.1f}}<br>Số giờ: %{{customdata[0]}}<extra></extra>",
    )
    corr_text = "không xác định" if np.isnan(correlation) else f"{correlation:.2f}"
    fig.update_layout(
        height=330, margin=dict(l=50, r=15, t=45, b=45), plot_bgcolor="white",
        title=dict(text=f"{label}: xu hướng lượt thuê (r = {corr_text})", font=dict(size=14)),
        xaxis=dict(title=label),
        yaxis=dict(title="Lượt thuê / giờ", gridcolor="#eef2f8"),
    )
    return fig


def normalize_ranges(val) -> list[list[float]]:
    """Plotly có thể gửi constraintrange ở nhiều dạng lồng nhau; đưa hết về [[lo, hi], ...]."""
    if val is None:
        return []
    if isinstance(val, (list, tuple)):
        if len(val) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in val):
            return [[float(val[0]), float(val[1])]]
        out: list[list[float]] = []
        for item in val:
            out.extend(normalize_ranges(item))
        return out
    return []


def apply_brush(df: pd.DataFrame, ranges: dict) -> np.ndarray:
    mask = np.ones(len(df), dtype=bool)
    for col, rs in ranges.items():
        v = df[col].to_numpy()
        m = np.zeros(len(df), dtype=bool)
        for lo, hi in rs:
            m |= (v >= lo) & (v <= hi)
        mask &= m
    return mask


# ============================================================================ bố cục
def card(title: str, *children, class_name: str = "") -> html.Div:
    return html.Div([html.H3(title), *children], className=f"card {class_name}".strip())


def field(label: str, *children) -> html.Div:
    return html.Div([html.Label(label), *children], className="field")


def slider(id: str, lo, hi, step, value) -> dcc.Slider:
    return dcc.Slider(id=id, min=lo, max=hi, step=step, value=value, marks=None,
                      tooltip={"placement": "bottom", "always_visible": True})


def lag_input(id: str, label: str) -> html.Div:
    return html.Div([html.Label(label), dcc.Input(id=id, type="number", min=0, step=1, value=0, debounce=True)],
                    className="lag")


RADIO_STYLE = {"display": "inline-block", "marginRight": "16px"}


def explore_page() -> html.Div:
    columns = [("dt_str", "Thời điểm"), ("hour", "Giờ"), ("temp", "Nhiệt độ (°C)"),
               ("hum", "Độ ẩm (%)"), ("wind", "Gió"), ("y", "Lượt thuê")]
    return html.Div(id="page-explore", className="page", children=[
        html.Div(className="controls card", children=[
            field("Bộ dữ liệu", dcc.RadioItems(
                id="ex-dataset", value="Washington", labelStyle=RADIO_STYLE,
                options=[{"label": bd.TITLES[d], "value": d} for d in bd.DATASETS])),
            field("Năm", dcc.Dropdown(
                id="ex-year", value="all", clearable=False,
                options=[{"label": "Tất cả các năm", "value": "all"}])),
            field("Tô màu & phân nhóm theo", dcc.Dropdown(
                id="ex-group", value="season", clearable=False,
                options=[{"label": g["label"], "value": k} for k, g in GROUPS.items()])),
        ]),
        html.Div(id="ex-stats", className="stats"),
        html.Div(className="row two", children=[
            card("Dữ liệu đang chọn", dcc.Graph(id="ex-donut-total", config=NO_BAR)),
            card("Phân bố theo nhóm",
                dcc.Graph(id="ex-donut-group", config=NO_BAR),
                html.P("Bấm một lát để lọc; có thể chọn nhiều lát. Bấm lại để bỏ chọn.",
                       className="hint small"),
                html.Div(id="ex-legend", className="legend")),
        ]),
        card("Parallel Coordinates Plot",
             field("Cột lịch hiển thị", dcc.Checklist(
                 id="ex-calendar-cols", value=CALENDAR_COLS,
                 options=[{"label": DIM_LABELS[col], "value": col} for col in CALENDAR_COLS],
                 inline=True, className="axis-checklist")),
             html.P("Kéo chuột dọc theo một trục để lọc (lọc được nhiều trục cùng lúc, bấm vào vùng lọc để xóa). "
                    "Kéo tiêu đề trục để đổi thứ tự. Donut, thống kê và bảng bên dưới cập nhật theo vùng lọc.",
                    className="hint"),
             dcc.Graph(id="ex-pcp", config=NO_BAR),
             html.P(f"Biểu đồ vẽ mẫu ngẫu nhiên tối đa {fmt_int(MAX_LINES)} giờ trước để tải nhanh, "
                    "sau đó tự tải toàn bộ dữ liệu; mọi con số, donut và bảng đều tính trên toàn bộ dữ liệu.",
                    className="hint small")),
        html.Div(className="auxiliary-table", children=[
            card("Chi tiết các giờ đang chọn", dash_table.DataTable(
                id="ex-table", data=[], columns=[{"name": n, "id": i} for i, n in columns],
                page_size=12, sort_action="native", sort_by=[{"column_id": "y", "direction": "desc"}],
                style_table={"overflowX": "auto"},
                style_header={"backgroundColor": "#f1f5fb", "fontWeight": "600", "border": "none"},
                style_cell={"padding": "8px 10px", "border": "none", "borderBottom": "1px solid #eef2f8",
                            "fontFamily": "inherit", "fontSize": "13px", "textAlign": "right"},
                style_cell_conditional=[{"if": {"column_id": "dt_str"}, "textAlign": "left"}],
            ))
        ]),
        html.Div(className="row three auxiliary-row", children=[
            card("Nhiệt độ và lượt thuê", dcc.Graph(id="ex-scatter-temp", config=NO_BAR)),
            card("Độ ẩm và lượt thuê", dcc.Graph(id="ex-scatter-hum", config=NO_BAR)),
            card("Gió và lượt thuê", dcc.Graph(id="ex-scatter-wind", config=NO_BAR)),
        ]),
        dcc.Store(id="ex-brush", data={}),
        dcc.Interval(id="ex-load-all", interval=500, max_intervals=1),
    ])


def predict_page() -> html.Div:
    return html.Div(id="page-predict", className="page hidden", children=[
        html.Div(className="predict-grid", children=[
            html.Div(className="card controls-col", children=[
                html.H3("Thiết lập dự đoán"),
                field("Bộ dữ liệu", dcc.RadioItems(
                    id="pr-dataset", value="Washington", labelStyle=RADIO_STYLE,
                    options=[{"label": d, "value": d} for d in bd.DATASETS])),
                field("Kiểu dự đoán", dcc.RadioItems(
                    id="pr-mode", value="lag", labelStyle={"display": "block", "marginBottom": "4px"},
                    options=[{"label": " Dự báo giờ kế tiếp (có biến trễ, chính xác hơn)", "value": "lag"},
                             {"label": " Kịch bản “nếu như…” (chỉ lịch + thời tiết)", "value": "nolag"}])),
                field("Mô hình", dcc.Dropdown(id="pr-model", value="Gradient Boosting", clearable=False,
                                              options=[{"label": n, "value": n} for n in bm.MODEL_NAMES])),
                html.Div(id="blk-lag", children=[
                    field("Ngày (trong tập kiểm tra — mô hình chưa từng thấy)", dcc.DatePickerSingle(
                        id="pr-date", display_format="DD/MM/YYYY")),
                ]),
                html.Div(id="blk-nolag", style={"display": "none"}, children=[
                    html.Div(className="two-col", children=[
                        field("Tháng", dcc.Dropdown(id="pr-month", value=7, clearable=False, options=[
                            {"label": f"Tháng {m}", "value": m} for m in range(1, 13)])),
                        field("Thứ", dcc.Dropdown(id="pr-wd", value=2, clearable=False, options=[
                            {"label": n, "value": i} for i, n in enumerate(bd.WEEKDAYS)])),
                    ]),
                ]),
                field("Giờ trong ngày", slider("pr-hour", 0, 23, 1, 8)),
                field("Nhiệt độ (°C)", slider("pr-temp", -10, 40, 0.5, 15)),
                field("Độ ẩm (%)", slider("pr-hum", 0, 100, 1, 60)),
                field("Tốc độ gió (đơn vị gốc của bộ dữ liệu)", slider("pr-wind", 0, 20, 0.5, 3)),
                dcc.Checklist(id="pr-holiday", options=[{"label": " Ngày lễ", "value": 1}], value=[],
                              className="holiday"),
                html.Div(id="blk-lags", children=[
                    html.Label("Số lượt thuê trong quá khứ (biến trễ) — tự điền từ dữ liệu thật, có thể sửa"),
                    html.Div(className="lags", children=[
                        lag_input("pr-lag1", "1 giờ trước"), lag_input("pr-lag2", "2 giờ trước"),
                        lag_input("pr-lag3", "3 giờ trước"), lag_input("pr-lag24", "Hôm qua cùng giờ"),
                        lag_input("pr-lag168", "Tuần trước cùng giờ"),
                    ]),
                ]),
            ]),
            html.Div(className="results-col", children=[
                html.Div(id="pr-result", className="card result"),
                card("So sánh 5 mô hình", dcc.Graph(id="pr-bar", config=NO_BAR)),
                card("Đường cong theo giờ", dcc.Graph(id="pr-day", config=NO_BAR)),
                card("Độ chính xác trên tập kiểm tra (20% dữ liệu cuối theo thời gian)",
                     html.Div(id="pr-metrics"),
                     html.P("R² càng gần 1 càng tốt. MAE/RMSE tính bằng lượt thuê mỗi giờ. Các dòng “Cơ sở” là cách đoán "
                            "không cần học máy — mô hình chỉ có giá trị khi vượt được chúng.", className="hint small")),
            ]),
        ]),
    ])


app = Dash(__name__, title="Dự báo thuê xe đạp công cộng")
server = app.server
app.layout = html.Div(className="app", children=[
    dcc.Location(id="url", refresh=False),
    html.Header(className="top", children=[
        html.H1("Dự báo nhu cầu thuê xe đạp công cộng"),
        html.P("Khám phá dữ liệu theo giờ và dự đoán bằng 5 mô hình học máy · Washington D.C. · Seoul · London"),
    ]),
    dcc.Tabs(id="tabs", value="explore", className="tabs", children=[
        dcc.Tab(label="1. Khám phá dữ liệu", value="explore", className="tab", selected_className="tab--selected"),
        dcc.Tab(label="2. Dự đoán bằng mô hình", value="predict", className="tab", selected_className="tab--selected"),
    ]),
    explore_page(),
    predict_page(),
    html.Footer("Dữ liệu: UCI Bike Sharing (Washington), Seoul Bike Sharing, London Bike Sharing. "
                "Bố cục trang khám phá lấy ý tưởng từ dự án d3_cars (Parallel Coordinates liên kết nhiều biểu đồ)."),
])


# ============================================================================ callback: chuyển trang
@app.callback(Output("tabs", "value"), Input("url", "search"), State("tabs", "value"))
def tab_from_url(search, current):
    """Mở thẳng trang dự đoán bằng đường dẫn  http://127.0.0.1:8050/?tab=predict"""
    tab = "predict" if "tab=predict" in (search or "") else "explore"
    if tab == current:
        raise PreventUpdate
    return tab


@app.callback(Output("url", "search"), Input("tabs", "value"), prevent_initial_call=True)
def url_from_tab(tab):
    return "?tab=predict" if tab == "predict" else ""


@app.callback(Output("page-explore", "className"), Output("page-predict", "className"), Input("tabs", "value"))
def switch_page(tab):
    return ("page", "page hidden") if tab == "explore" else ("page hidden", "page")


# ============================================================================ callback: trang khám phá
@app.callback(Output("ex-year", "options"), Input("ex-dataset", "value"))
def year_options(dataset):
    return [{"label": "Tất cả các năm", "value": "all"}] + [
        {"label": str(year), "value": year} for year in YEARS[dataset]
    ]


@app.callback(Output("ex-pcp", "figure"),
              Input("ex-dataset", "value"), Input("ex-year", "value"), Input("ex-group", "value"),
              Input("ex-calendar-cols", "value"), Input("ex-load-all", "n_intervals"),
              Input("ex-brush", "data"))
def render_pcp(dataset, year, group, calendar_cols, n_intervals, brush):
    # Render a small, deterministic sample first; the one-shot interval then replaces it
    # with the complete dataset while Plotly keeps the same uirevision/brush state.
    selected = [col for col in CALENDAR_COLS if col in (calendar_cols or [])] + FIXED_COLS
    same = (brush and brush.get("dataset") == dataset and brush.get("group") == group
            and brush.get("year", "all") == year)
    return build_pcp(dataset, group, selected, show_all=bool(n_intervals),
                     ranges=brush.get("ranges", {}) if same else {},
                     group_values=brush.get("groups", []) if same else [], year=year)


@app.callback(Output("ex-brush", "data"),
              Input("ex-pcp", "restyleData"), Input("ex-dataset", "value"), Input("ex-year", "value"),
              Input("ex-group", "value"),
              Input("ex-calendar-cols", "value"), Input("ex-donut-group", "clickData"),
              State("ex-brush", "data"))
def track_brush(restyle, dataset, year, group, calendar_cols, donut_click, brush):
    """Giữ brush trục và toggle các nhóm được chọn từ donut."""
    fresh = {"dataset": dataset, "year": year, "group": group, "ranges": {}}
    selected = [col for col in CALENDAR_COLS if col in (calendar_cols or [])] + FIXED_COLS
    if (not brush or brush.get("dataset") != dataset or brush.get("year", "all") != year
            or brush.get("group") != group):
        brush = fresh
    ranges = {col: rs for col, rs in brush.get("ranges", {}).items() if col in selected}
    groups = list(brush.get("groups", []))
    if ctx.triggered_id == "ex-donut-group":
        point = donut_click.get("points", [{}])[0] if isinstance(donut_click, dict) else {}
        point_number = point.get("pointNumber")
        if isinstance(point_number, int) and 0 <= point_number < len(GROUPS[group]["names"]):
            if point_number in groups:
                groups.remove(point_number)
            else:
                groups.append(point_number)
        return {**brush, "ranges": ranges, "groups": sorted(groups)}
    if ctx.triggered_id != "ex-pcp":
        return {**brush, "ranges": ranges, "groups": sorted(groups)}
    if isinstance(restyle, list) and restyle and isinstance(restyle[0], dict):
        for key, val in restyle[0].items():
            m = RESTYLE_KEY.fullmatch(key)
            if not m or int(m.group(1)) >= len(selected):
                continue
            col = selected[int(m.group(1))]
            rs = normalize_ranges(val)
            if rs:
                ranges[col] = rs
            else:
                ranges.pop(col, None)
    return {**brush, "ranges": ranges, "groups": sorted(groups)}


def stat(label: str, value: str) -> html.Div:
    return html.Div([html.B(value, className="value"), html.Span(label, className="info")], className="stat")


@app.callback(
    Output("ex-stats", "children"), Output("ex-donut-total", "figure"), Output("ex-donut-group", "figure"),
    Output("ex-legend", "children"), Output("ex-table", "data"),
    Input("ex-brush", "data"), Input("ex-dataset", "value"), Input("ex-year", "value"), Input("ex-group", "value"),
    Input("ex-calendar-cols", "value"))
def update_linked(brush, dataset, year, group, calendar_cols):
    df = DATA[dataset]
    visible_cols = [col for col in CALENDAR_COLS if col in (calendar_cols or [])] + FIXED_COLS
    same = (brush and brush.get("dataset") == dataset and brush.get("year", "all") == year
            and brush.get("group") == group)
    filtered_df = df[year_mask(df, year)]
    sel = filtered_data(dataset, group, brush if same else {}, year)
    group_values = brush.get("groups", []) if same else []
    n_all, n_sel = len(filtered_df), len(sel)
    pct = n_sel / n_all if n_all else 0

    stats = [
        stat("giờ trong dữ liệu", fmt_int(n_all)),
        stat("biến đang hiển thị", str(len(visible_cols))),
        stat("giờ đang chọn", f"{fmt_int(n_sel)} ({pct:.0%})"),
        stat("lượt thuê TB / giờ (đang chọn)", fmt_int(sel["y"].mean()) if n_sel else "—"),
    ]
    total = donut(["Đang chọn", "Không chọn"], [n_sel, n_all - n_sel], [MUTED, "#e8eefd"], f"{pct:.0%}")

    g = GROUPS[group]
    counts = np.bincount(sel[f"g_{group}"].to_numpy(), minlength=len(g["names"]))
    grouped = donut(g["names"], counts.tolist(), g["colors"], fmt_int(n_sel), group_values)
    legend = [html.Span([html.I(style={"background": c}), name], className="chip")
              for name, c in zip(g["names"], g["colors"])]

    table = sel[["dt_str", "hour", "temp", "hum", "wind", "y"]].round({"temp": 1, "hum": 0, "wind": 1})
    return stats, total, grouped, legend, table.to_dict("records")


@app.callback(Output("ex-scatter-temp", "figure"), Output("ex-scatter-hum", "figure"),
              Output("ex-scatter-wind", "figure"),
              Input("ex-brush", "data"), Input("ex-dataset", "value"), Input("ex-year", "value"),
              Input("ex-group", "value"))
def update_scatter(brush, dataset, year, group):
    df = filtered_data(dataset, group, brush, year)
    return (    weather_trend(df, "temp", "Nhiệt độ (°C)", "#f97316"),
    weather_trend(df, "hum", "Độ ẩm (%)", "#0ea5e9"),
    weather_trend(df, "wind", "Gió", "#16a34a"))


# ============================================================================ callback: trang dự đoán
@app.callback(Output("blk-lag", "style"), Output("blk-nolag", "style"), Output("blk-lags", "style"),
              Input("pr-mode", "value"))
def toggle_blocks(mode):
    show, hide = {}, {"display": "none"}
    return (show, hide, show) if mode == "lag" else (hide, show, hide)


@app.callback(
    Output("pr-date", "min_date_allowed"), Output("pr-date", "max_date_allowed"), Output("pr-date", "date"),
    Output("pr-date", "initial_visible_month"), Output("pr-date", "disabled_days"),
    Output("pr-temp", "min"), Output("pr-temp", "max"), Output("pr-wind", "max"),
    Input("pr-dataset", "value"))
def dataset_ranges(dataset):
    """Khi đổi bộ dữ liệu: giới hạn lịch trong tập kiểm tra, làm mờ các ngày không có số liệu, chỉnh khoảng thanh trượt."""
    days = [d.date() for d in bm.test_days(dataset)]
    have = set(days)
    missing = [(days[0] + timedelta(days=i)).isoformat() for i in range((days[-1] - days[0]).days + 1)
               if days[0] + timedelta(days=i) not in have]
    default = days[len(days) // 2].isoformat()  # ngày giữa tập kiểm tra, chắc chắn có dữ liệu
    tmin, tmax = RANGES[dataset]["temp"]
    return (days[0].isoformat(), days[-1].isoformat(), default, default, missing,
            math.floor(tmin), math.ceil(tmax), math.ceil(RANGES[dataset]["wind"][1]))


@app.callback(
    Output("pr-temp", "value"), Output("pr-hum", "value"), Output("pr-wind", "value"), Output("pr-holiday", "value"),
    Output("pr-lag1", "value"), Output("pr-lag2", "value"), Output("pr-lag3", "value"),
    Output("pr-lag24", "value"), Output("pr-lag168", "value"),
    Input("pr-dataset", "value"), Input("pr-mode", "value"), Input("pr-date", "date"), Input("pr-hour", "value"))
def fill_inputs(dataset, mode, date, hour):
    """Kiểu "có biến trễ": điền thời tiết + biến trễ thật của (ngày, giờ) đã chọn. Kiểu "nếu như": điền giá trị trung vị."""
    keep = [no_update] * 9
    if mode == "lag":
        row = bm.test_row(dataset, date, hour) if date and hour is not None else None
        if row is None:
            return keep
        return (round(float(row["temp"]), 1), round(float(row["hum"])), round(float(row["wind"]), 1),
                [1] if row["is_holiday"] else [], *[int(row[c]) for c in bm.LAG_COLS])
    if ctx.triggered_id in (None, "pr-dataset", "pr-mode"):
        df = DATA[dataset]
        return (round(float(df["temp"].median()), 1), round(float(df["hum"].median())),
                round(float(df["wind"].median()), 1), [], *[no_update] * 5)
    return keep


def metrics_table(dataset: str, mode: str, model: str) -> html.Table:
    info = bm.load_metrics().get(dataset, {})
    rows = info.get(mode, {})
    base = info.get("baseline", {}) if mode == "lag" else {}
    best = max((m["R2"] for m in rows.values()), default=None)
    body = []
    for name in bm.MODEL_NAMES:
        m = rows.get(name)
        if not m:
            continue
        cls = ("best " if m["R2"] == best else "") + ("sel" if name == model else "")
        body.append(html.Tr([html.Td(name), html.Td(fmt_dec(m["R2"], 3)), html.Td(fmt_dec(m["MAE"])),
                             html.Td(fmt_dec(m["RMSE"]))], className=cls.strip()))
    for name, m in base.items():
        body.append(html.Tr([html.Td(name), html.Td(fmt_dec(m["R2"], 3)), html.Td(fmt_dec(m["MAE"])),
                             html.Td(fmt_dec(m["RMSE"]))], className="base"))
    head = html.Thead(html.Tr([html.Th("Mô hình"), html.Th("R²"), html.Th("MAE"), html.Th("RMSE")]))
    return html.Table([head, html.Tbody(body)], className="metrics")


@app.callback(
    Output("pr-result", "children"), Output("pr-bar", "figure"), Output("pr-day", "figure"),
    Output("pr-metrics", "children"),
    Input("pr-dataset", "value"), Input("pr-mode", "value"), Input("pr-model", "value"),
    Input("pr-date", "date"), Input("pr-hour", "value"), Input("pr-month", "value"), Input("pr-wd", "value"),
    Input("pr-temp", "value"), Input("pr-hum", "value"), Input("pr-wind", "value"), Input("pr-holiday", "value"),
    Input("pr-lag1", "value"), Input("pr-lag2", "value"), Input("pr-lag3", "value"),
    Input("pr-lag24", "value"), Input("pr-lag168", "value"))
def predict(dataset, mode, model, date, hour, month, wd, temp, hum, wind, holiday, l1, l2, l3, l24, l168):
    def notice(msg):
        return html.Div(msg, className="muted"), empty_fig(msg), empty_fig(msg), no_update

    holiday = 1 if holiday else 0
    if None in (hour, temp, hum, wind):
        return notice("Hãy nhập đủ giờ và thời tiết.")

    lags, actual_row = None, None
    if mode == "lag":
        if not date:
            return notice("Hãy chọn ngày.")
        ts = pd.Timestamp(date)
        month, weekend = ts.month, int(ts.dayofweek >= 5)
        lags = dict(zip(bm.LAG_COLS, [l1, l2, l3, l24, l168]))
        if any(v is None for v in lags.values()):
            return notice("Hãy nhập đủ 5 biến trễ.")
        actual_row = bm.test_row(dataset, date, hour)
    else:
        if month is None or wd is None:
            return notice("Hãy chọn tháng và thứ.")
        weekend = int(wd >= 5)

    X = bm.build_features(hour, month, weekend, holiday, temp, hum, wind, lags)
    preds = {k: float(v[0]) for k, v in bm.predict_all(dataset, mode, X).items()}
    chosen = preds[model]
    actual = float(actual_row["y"]) if actual_row is not None else None

    # ---- thẻ kết quả
    m = bm.load_metrics().get(dataset, {}).get(mode, {}).get(model)
    lines = [html.Div(f"{bd.TITLES[dataset]} · lúc {int(hour)}:00", className="muted"),
             html.Div([html.Span(fmt_int(chosen), className="big"), html.Span(" lượt thuê / giờ", className="unit")]),
             html.Div(f"Dự đoán của {model}", className="muted")]
    if actual is not None:
        lines.append(html.Div(f"Thực tế: {fmt_int(actual)} lượt · lệch {chosen - actual:+,.0f}".replace(",", "."),
                              className="actual"))
    elif mode == "lag":
        lines.append(html.Div("Giờ này không có số liệu thật trong tập kiểm tra (giờ vắng hoặc thiếu biến trễ); "
                              "dự đoán dựa trên giá trị bạn đang nhập.", className="muted small"))
    if m:
        lines.append(html.Div(f"Độ chính xác của mô hình này trên tập kiểm tra: R² = {fmt_dec(m['R2'], 3)}, "
                              f"sai số trung bình ≈ {fmt_int(m['MAE'])} lượt/giờ.", className="muted small"))

    # ---- so sánh 5 mô hình
    names, vals = list(preds), list(preds.values())
    colors = [ACCENT if n == model else MUTED for n in names]
    if lags:
        for col, label in (("lag_1", "Giờ trước (cơ sở)"), ("lag_24", "Hôm qua (cơ sở)"), ("lag_168", "Tuần trước (cơ sở)")):
            names.append(label)
            vals.append(float(lags[col]))
            colors.append("#dbe3f1")
    bar = go.Figure(go.Bar(x=names, y=vals, marker_color=colors, text=[fmt_int(v) for v in vals],
                           textposition="outside", cliponaxis=False,
                           hovertemplate="%{x}<br>%{y:.0f} lượt / giờ<extra></extra>"))
    if actual is not None:
        bar.add_hline(y=actual, line_dash="dash", line_color="#e72955",
                      annotation_text=f"Thực tế: {fmt_int(actual)}", annotation_position="top left")
    bar.update_layout(height=330, margin=dict(l=50, r=20, t=30, b=40), plot_bgcolor="white",
                      yaxis=dict(title="lượt thuê / giờ", gridcolor="#eef2f8"), xaxis=dict(tickangle=-15))

    # ---- đường cong theo giờ
    day = go.Figure()
    if mode == "lag":
        rows = bm.test_day(dataset, date)
        if len(rows) >= 2:
            pred_day = np.clip(bm.get_model(dataset, "lag", model).predict(rows[bm.FULL_FEATS]), 0, None)
            hrs = rows.index.hour
            day.add_scatter(x=hrs, y=rows["y"], mode="lines+markers", name="Thực tế", line=dict(color="#1f2937"))
            day.add_scatter(x=hrs, y=pred_day, mode="lines+markers", name=f"Dự báo ({model})",
                            line=dict(color=ACCENT))
            day.update_layout(title=dict(text=f"Cả ngày {pd.Timestamp(date):%d/%m/%Y}: dự báo từng giờ so với thực tế",
                                         font=dict(size=14)))
        else:
            day = empty_fig("Ngày này không đủ số liệu thật trong tập kiểm tra.")
    else:
        hrs = np.arange(24)
        curves = bm.predict_all(dataset, "nolag", bm.build_features(hrs, month, weekend, holiday, temp, hum, wind))
        for name, arr in curves.items():
            day.add_scatter(x=hrs, y=arr, mode="lines", name=name,
                            line=dict(width=4 if name == model else 1.4, color=ACCENT if name == model else None))
        day.update_layout(title=dict(text=f"Dự đoán theo từng giờ trong ngày (tháng {month}, "
                                          f"{bd.WEEKDAYS[wd]}, thời tiết như bên trái)", font=dict(size=14)))
    if len(day.data):
        day.add_vline(x=int(hour), line_dash="dot", line_color="#94a3b8")
        day.update_layout(height=340, margin=dict(l=50, r=20, t=50, b=40), plot_bgcolor="white",
                          xaxis=dict(title="giờ trong ngày", dtick=3, gridcolor="#eef2f8"),
                          yaxis=dict(title="lượt thuê / giờ", gridcolor="#eef2f8"),
                          legend=dict(orientation="h", y=-0.25))

    return lines, bar, day, metrics_table(dataset, mode, model)


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Chạy ứng dụng web dự báo nhu cầu thuê xe đạp.")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8050")), help="cổng mạng (mặc định 8050)")
    ap.add_argument("--debug", action="store_true", help="bật chế độ debug của Dash (tự nạp lại khi sửa mã)")
    args = ap.parse_args()
    app.run(host="127.0.0.1", port=args.port, debug=args.debug)
