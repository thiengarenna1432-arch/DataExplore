# Tổng quan dự án d3_cars

## 1. Dự án này dùng để làm gì?

`d3_cars` là một ứng dụng trực quan hóa dữ liệu ô tô bằng JavaScript thuần. Ứng dụng
đọc dữ liệu Automobile từ file CSV, sau đó hiển thị mối quan hệ giữa các thuộc tính
của xe qua nhiều biểu đồ có liên kết với nhau.

Các thành phần chính trên trang gồm:

- **Parallel Coordinates Plot**: biểu diễn từng xe bằng một đường đi qua nhiều trục.
- **Selected Data**: donut cho biết số bản ghi đang được chọn và chưa được chọn.
- **Makes Breakdown**: donut phân bố các hãng xe trong tập dữ liệu hiện tại.
- **Detailed information**: bảng dữ liệu có thể sắp xếp và rê chuột để làm nổi bật xe.
- **Legend**: màu của từng hãng xe.

Khi dữ liệu được lọc ở parallel coordinates plot, các donut và bảng cũng được cập
nhật theo.

## 2. Cách chạy

Đây là ứng dụng tĩnh, không có server backend và không có bước build. Tuy nhiên,
trình duyệt cần tải CSV qua `d3.csv`, vì vậy nên chạy qua một HTTP server thay vì
mở trực tiếp `index.html` bằng `file://`.

Ví dụ với Python:

```bash
python -m http.server 8000
```

Sau đó mở:

```text
http://localhost:8000/
```

Có thể dùng bất kỳ static server nào khác. Thư mục chạy server phải là thư mục gốc
của repository, nơi chứa `index.html` và thư mục `data`.

> Đây là code frontend cũ, sử dụng D3 v3, jQuery và SlickGrid phiên bản được
> đóng gói sẵn trong repository. Không cần `npm install`.

## 3. Cách sử dụng giao diện

1. **Lọc theo một hoặc nhiều thuộc tính**: kéo trên vùng brush của các trục trong
   parallel coordinates plot. Chỉ các xe thỏa tất cả điều kiện đang lọc được giữ
   lại.
2. **Đổi thứ tự trục**: kéo tiêu đề của một trục sang vị trí khác để so sánh các
   thuộc tính theo thứ tự mới.
3. **Xem tỷ lệ hãng xe**: di chuột lên từng phần của donut `Makes Breakdown` để
   xem hãng, số lượng và tỷ lệ; các đường của hãng tương ứng sẽ được làm nổi bật.
4. **Xem một xe cụ thể**: di chuột lên một dòng trong bảng để làm nổi bật đường
   tương ứng trong parallel coordinates plot.
5. **Sắp xếp bảng**: nhấn vào tiêu đề cột. Có thể kéo tiêu đề để đổi vị trí cột.
6. **Xem thống kê**: phần đầu trang hiển thị số xe và số thuộc tính được ứng dụng
   nạp vào.

## 4. Dữ liệu được xử lý như thế nào?

File nguồn là [`data/imports-85.csv`](data/imports-85.csv), thuộc bộ dữ liệu
Automobile của UCI. File có 26 cột gốc; ứng dụng chọn 12 trường để đưa vào mô hình
hiển thị:

| Trường | Kiểu xử lý |
|---|---|
| `make` | Phân loại, dùng để tô màu và nhóm |
| `fuel-type` | Phân loại |
| `length`, `width` | Số, đơn vị cm |
| `weight` | Đọc từ `curb-weight`, số, đơn vị lb |
| `cylinders` | Đọc từ `num-of-cylinders`, số |
| `engine-size` | Số, đơn vị cm³ |
| `fuel-system` | Phân loại, được nạp nhưng không dùng làm trục/bảng |
| `compression` | Đọc từ `compression-ratio`, số |
| `horsepower` | Số |
| `city-mpg` | Số |
| `price` | Số, đơn vị USD |

Các trục và cột bảng hiện dùng 11 trường: bỏ `fuel-system` và giữ các trường còn
lại. Giá trị số được chuyển bằng toán tử `+`; dữ liệu thiếu hoặc không phải số có
thể trở thành `NaN` và ảnh hưởng đến biểu đồ.

## 5. Luồng hoạt động của mã nguồn

1. [`index.html`](index.html) tạo các vùng chứa giao diện, nạp D3, Underscore,
   jQuery, SlickGrid và các module trong `assets/js`.
2. Cuối trang tạo `new Main()`.
3. [`Main.js`](assets/js/Main.js) gọi `d3.csv("./data/imports-85.csv", ...)`,
   ánh xạ từng dòng CSV thành object dữ liệu rút gọn rồi lưu vào `_data`.
4. `setupCharts()` khởi tạo các module:
   - `parallelCoordinatesChart`
   - `legendChart`
   - `donutChartGrouped`
   - `donutChartTotals`
   - `dataTable`
   - `stats`
5. Khi brush thay đổi, parallel coordinates plot gọi
   `callback_applyBrushFilter()`. `Main` thay `_data_selected` và gọi
   `refreshCharts()` để cập nhật các biểu đồ và bảng.
6. Khi rê chuột lên donut theo hãng hoặc một dòng bảng, module tương ứng gọi hàm
   highlight của parallel coordinates plot. Đây là thao tác làm nổi bật trực quan,
   không thay đổi tập dữ liệu đã lọc.

## 6. Cấu trúc thư mục

```text
index.html                 Trang HTML và điểm khởi động ứng dụng
README.md                  Mô tả ngắn của repository
OVERVIEW.md                Tài liệu tổng quan và hướng dẫn này
data/imports-85.csv        Dữ liệu đầu vào
assets/js/Main.js          Điều phối dữ liệu và các biểu đồ
assets/js/Stats.js         Hiển thị số xe và số trường
assets/js/ParallelCoordinatesPlot.js
                           Parallel coordinates, brush và highlight
assets/js/DonutChartGrouped.js
                           Phân nhóm theo hãng xe
assets/js/DonutChartTotals.js
                           Tỷ lệ selected/un-selected
assets/js/DataTable.js     Bảng SlickGrid
assets/js/LegendChart.js   Chú giải màu theo hãng
assets/css/                CSS giao diện và biểu đồ
lib/                       D3, Underscore, jQuery và SlickGrid đóng gói sẵn
```

## 7. Thay đổi dữ liệu hoặc giao diện

- Để đổi file CSV, cập nhật đường dẫn trong `Main.prototype.init` của
  [`Main.js`](assets/js/Main.js), đồng thời cập nhật hàm ánh xạ các cột nếu schema
  thay đổi.
- Để thêm thuộc tính vào parallel coordinates plot hoặc bảng, cần cập nhật cả
  mảng `dimensions` trong `Main.js` và cấu hình `columns2` trong `DataTable.js`.
- Nếu thêm một hãng xe, cần bổ sung màu cho hãng đó trong `self._colors`; nếu không,
  đường hoặc điểm màu của hãng có thể không hiển thị đúng.
- Sau khi sửa JavaScript hoặc CSV, tải lại trang để khởi tạo lại toàn bộ trạng thái.

## 8. Lưu ý khi phát triển

- Đường dẫn CSV là đường dẫn tương đối, nên ứng dụng phải được phục vụ từ repository
  root.
- Các thư viện frontend đã cũ và được tải cục bộ; không nên thay riêng một thư viện
  mà không kiểm tra lại API tương thích.
- Kích thước SVG của parallel coordinates plot được đặt cố định trong mã nguồn,
  nên màn hình hẹp có thể cần chỉnh thêm CSS hoặc kích thước SVG.
- Khi thêm bộ lọc mới, cần giữ nguyên quy ước: cập nhật `_data_selected` ở `Main`
  và gọi `refreshCharts()` để mọi thành phần vẫn đồng bộ.
