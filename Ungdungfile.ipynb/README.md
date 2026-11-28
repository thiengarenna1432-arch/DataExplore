# Ứng dụng web dự báo nhu cầu thuê xe đạp công cộng (Python / Dash)

Ứng dụng web viết **hoàn toàn bằng Python** để:

1. **Khám phá dữ liệu một cách trực quan** trên 3 bộ dữ liệu theo giờ: Washington D.C., Seoul, London.
2. **Dự đoán số lượt thuê xe** bằng đúng 5 mô hình trong báo cáo `baocaopython.ipynb`
   (Ridge, KNN, SVR, Random Forest, Gradient Boosting).

Bố cục trang khám phá lấy ý tưởng từ dự án `d3_cars` ở thư mục cha: Parallel Coordinates là biểu đồ chính,
các biểu đồ khác liên kết và cập nhật theo vùng lọc. Khác với `d3_cars` (JavaScript + D3), ở đây mọi thứ
dùng Python: Dash + Plotly cho giao diện, scikit-learn cho mô hình.

## Chạy ứng dụng

Chạy các lệnh dưới đây trong thư mục này (Windows):

```bat
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe train_models.py
.venv\Scripts\python.exe app.py
```

Sau đó mở <http://127.0.0.1:8050>.

- `train_models.py` chỉ cần chạy **một lần** (khoảng 2–4 phút). Nó huấn luyện 30 mô hình
  (5 mô hình x 3 bộ dữ liệu x 2 kiểu đặc trưng), lưu vào `models/` và ghi kết quả đánh giá vào
  `models/metrics.json`. Nếu bỏ qua bước này, ứng dụng tự huấn luyện khi cần, nhưng lần đầu dự đoán sẽ chờ vài chục giây.
- Muốn dùng cổng khác: thêm `--port 8051` sau `app.py`. Mở thẳng trang dự đoán bằng <http://127.0.0.1:8050/?tab=predict>.
- `.venv\Scripts\python.exe smoke_test.py` kiểm tra nhanh toàn bộ callback (lọc, donut, bảng, dự đoán) mà không cần mở trình duyệt.
- Gọi `.venv\Scripts\python.exe ...` (thay vì `activate`) thì vẫn chạy được sau khi bạn đổi tên thư mục này.

## Hai trang của ứng dụng

### 1. Khám phá dữ liệu

| Thành phần | Việc nó làm |
|---|---|
| Parallel Coordinates | Mỗi đường là một giờ dữ liệu, đi qua 7 trục (giờ, tháng, thứ, nhiệt độ, độ ẩm, gió, lượt thuê). Kéo chuột trên một trục để lọc, lọc được nhiều trục cùng lúc. Kéo tiêu đề trục để đổi thứ tự. |
| Dropdown “Năm” | Chọn một năm cụ thể hoặc “Tất cả các năm”. Bộ lọc áp dụng đồng thời cho Parallel Coordinates, donut, thống kê, bảng và các biểu đồ xu hướng. |
| Donut “Dữ liệu đang chọn” | Tỷ lệ số giờ đang được chọn so với toàn bộ dữ liệu. |
| Donut “Phân bố theo nhóm” | Các giờ đang chọn chia theo mùa, khung giờ, loại ngày hoặc thứ (đổi ở ô “Tô màu & phân nhóm theo”). |
| Thống kê và bảng chi tiết | Số giờ đang chọn, lượt thuê trung bình; bảng sắp xếp được theo từng cột. |

Parallel Coordinates ban đầu vẽ mẫu ngẫu nhiên tối đa 6.000 giờ để tải nhanh, rồi tự tải toàn bộ dữ liệu
ở nền (hằng số `MAX_LINES` trong `app.py`); vùng lọc đang có được giữ lại. Mọi con số, donut và bảng đều
tính trên toàn bộ dữ liệu.

Có thể chọn ẩn/hiện bốn trục lịch `Giờ`, `Ngày`, `Tháng`, `Thứ` bằng checkbox. Các trục thời tiết và
lượt thuê luôn hiển thị. `Ngày` là ngày trong tháng (1–31); nếu ẩn một trục đang được lọc, điều kiện
lọc của trục đó sẽ được xóa.

Có thể bấm vào lát của donut **Phân bố theo nhóm** để lọc; bấm thêm lát để chọn nhiều nhóm (kết hợp OR),
bấm lại lát đang chọn để bỏ. Khi bỏ lát cuối cùng, bộ lọc donut được xóa; các brush trên Parallel
Coordinates vẫn được áp dụng đồng thời.

Bên cạnh bảng chi tiết có ba biểu đồ xu hướng riêng: Nhiệt độ, Độ ẩm và Gió so với lượt thuê.
Mỗi biểu đồ chia biến thời tiết thành 20 khoảng, tính lượt thuê trung bình trong từng khoảng,
nối các điểm thành đường và hiển thị hệ số tương quan Pearson. Các biểu đồ dùng cùng bộ lọc hiện tại.

### 2. Dự đoán bằng mô hình

Có hai kiểu dự đoán, tương ứng hai bộ đặc trưng trong báo cáo:

- **Dự báo giờ kế tiếp (có biến trễ)**: chọn một ngày và một giờ trong *tập kiểm tra* (20% dữ liệu cuối theo thời gian,
  mô hình chưa từng thấy khi huấn luyện). Ứng dụng tự điền thời tiết và số lượt thuê của 1, 2, 3, 24, 168 giờ trước từ dữ liệu thật;
  bạn có thể sửa các giá trị đó để xem dự đoán thay đổi ra sao. Kết quả được so với số lượt thuê thực tế và 3 cách đoán “cơ sở”
  (giờ trước, hôm qua cùng giờ, tuần trước cùng giờ). Đây là kiểu chính xác nhất: R² trên tập kiểm tra từ 0,78 đến 0,97
  tuỳ bộ dữ liệu và mô hình, tốt nhất thường là Gradient Boosting hoặc Random Forest.
- **Kịch bản “nếu như…” (không biến trễ)**: tự chọn tháng, thứ, giờ, nhiệt độ, độ ẩm, gió, ngày lễ để xem nhu cầu thay đổi thế nào.
  Không cần biết số lượt thuê quá khứ nên kém chính xác hơn nhiều (R² từ gần 0 đến 0,91, thấp nhất ở Washington và Seoul);
  dùng để khám phá chứ không phải để dự báo vận hành.

Bên phải luôn có: dự đoán của mô hình đang chọn, biểu đồ so sánh cả 5 mô hình, đường cong theo giờ trong ngày,
và bảng R²/MAE/RMSE trên tập kiểm tra.

## Cấu trúc thư mục

```text
app.py            Giao diện Dash: bố cục và các callback liên kết biểu đồ
bike_data.py      Đọc và chuẩn hóa 3 file CSV (cách làm sạch giống báo cáo)
bike_models.py    Đặc trưng, 5 mô hình, huấn luyện/nạp mô hình, hàm dự đoán
train_models.py   Huấn luyện và lưu mô hình vào models/
requirements.txt  Thư viện cần cài
assets/style.css  CSS giao diện (Dash tự nạp thư mục assets/)
data/             hour.csv, SeoulBikeData.csv, london_merged.csv
models/           Sinh ra bởi train_models.py (mô hình .joblib và metrics.json)
lib/slick/images/ Biểu tượng của SlickGrid; ứng dụng Python này không dùng
```

## Những điểm cần nhớ

- Mô hình, cách chia 80/20 theo thời gian, siêu tham số và đặc trưng đều **giống báo cáo**, nên số liệu R²/MAE/RMSE
  trong ứng dụng khớp với bảng kết quả của notebook.
- Chia theo thời gian nên tập kiểm tra của mỗi bộ chỉ là vài tháng cuối: Washington 09/08–31/12/2012, Seoul 31/08–30/11/2018,
  London 10/08/2016–03/01/2017. Vì vậy ở kiểu “có biến trễ”, ô chọn ngày chỉ nhận các ngày trong khoảng đó
  (để dự đoán luôn là dự đoán “thật sự”, không phải trên dữ liệu mô hình đã học). Kiểu “nếu như…” thì chọn tháng tự do.
- Đơn vị gió là đơn vị gốc của từng bộ dữ liệu (không quy đổi), nên đừng so sánh trực tiếp giữa các thành phố.
- Dự đoán là ước lượng thống kê từ dữ liệu quá khứ, không phải cam kết về số xe thực tế.
