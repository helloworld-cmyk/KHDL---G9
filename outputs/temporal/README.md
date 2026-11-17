# Phân tích biến động giao thông theo thời gian (Team 3)

Thư mục này chứa toàn bộ đầu ra chuẩn bàn giao của **Team 3 (Phân tích biến động theo thời gian)** thuộc dự án **KHDL — Nhóm 9**.

## 1. Thông tin môi trường & Tái lập kết quả (Reproducibility)

- **Phiên bản dữ liệu (`data_version`)**: `6c4f0875dc6d`
- **Hạt giống ngẫu nhiên (`SEED`)**: `SEED = 42` (`np.random.seed(42)`)
- **Nguồn dữ liệu đầu vào**: `harmonized_traffic_data/traffic_clean.parquet` (344.193 dòng; 210.172 dòng tổng lưu lượng qua 35 thành phố, giai đoạn 2015–2025)
- **Môi trường Python**: `.venv-311` (Python 3.11+)
- **Thư viện cần cài đặt**: `pandas`, `pyarrow`, `numpy`, `scipy`, `matplotlib`, `seaborn`

### Cách chạy lại từ đầu (GĐ 1 → GĐ 4)

Chạy tuần tự 4 notebooks theo đúng thứ tự phụ thuộc từ thư mục gốc của repo:

```bash
jupyter nbconvert --to notebook --execute --inplace notebooks/03_kiem_tra_nam_va_ma_tram.ipynb
jupyter nbconvert --to notebook --execute --inplace notebooks/04_tao_tap_tram_on_dinh.ipynb
jupyter nbconvert --to notebook --execute --inplace notebooks/05_phan_tich_xu_huong_aadt_aawt.ipynb
jupyter nbconvert --to notebook --execute --inplace notebooks/06_nam_bien_dong_lon_va_anh_huong.ipynb
```

*(Bản sao đã chạy đầy đủ kết quả của 4 notebooks cũng được lưu tại `outputs/temporal/notebooks/` để đối chiếu nghiệm thu).*

---

## 2. Danh mục 4 Notebooks theo các Giai đoạn (GĐ 1 → GĐ 4)

| Thứ tự | Đường dẫn tại `notebooks/` | Bản sao tại `outputs/temporal/notebooks/` | Giai đoạn chuẩn (`Team 2 3 4.pdf`) | Nội dung chính |
|---|---|---|---|---|
| **01** | [`notebooks/03_kiem_tra_nam_va_ma_tram.ipynb`](../../notebooks/03_kiem_tra_nam_va_ma_tram.ipynb) | [`outputs/temporal/notebooks/03_kiem_tra_nam_va_ma_tram.ipynb`](notebooks/03_kiem_tra_nam_va_ma_tram.ipynb) | **GĐ 1 & GĐ 2 (Bước 2.1)** | Kiểm tra `data_version`, xác nhận thông số chuẩn từ `harmonized_traffic_data/README.md`, kiểm toán cờ chất lượng (`station_moved`, `id_not_stable_across_years`, `not_for_trend`, `partial_year_jan_nov`, `network_change`) và sàng lọc 35 thành phố theo độ dài chuỗi năm. |
| **02** | [`notebooks/04_tao_tap_tram_on_dinh.ipynb`](../../notebooks/04_tao_tap_tram_on_dinh.ipynb) | [`outputs/temporal/notebooks/04_tao_tap_tram_on_dinh.ipynb`](notebooks/04_tao_tap_tram_on_dinh.ipynb) | **GĐ 2 (Bước 2.2)** | Xây dựng tập trạm cố định (`Strict Balanced Panel`, `COVID Core 2019–2022 Balanced Panel`, `Mann–Kendall Eligible >= 8y`), đánh giá độ nhạy `Balanced` vs `Unbalanced Panel` và xuất `temporal_panel.parquet`. |
| **03** | [`notebooks/05_phan_tich_xu_huong_aadt_aawt.ipynb`](../../notebooks/05_phan_tich_xu_huong_aadt_aawt.ipynb) | [`outputs/temporal/notebooks/05_phan_tich_xu_huong_aadt_aawt.ipynb`](notebooks/05_phan_tich_xu_huong_aadt_aawt.ipynb) | **GĐ 2 (Bước 2.3)** | Chuẩn hóa chỉ số năm gốc (`2019 = 100`), kiểm định phi tham số Mann–Kendall ($\tau$, $p$, $p_{\text{adj}}$ Holm–Bonferroni), độ dốc Theil–Sen kèm khoảng tin cậy 95% (95% CI) và so sánh động học `AADT` vs `AAWT` trên cùng tập trạm. |
| **04** | [`notebooks/06_nam_bien_dong_lon_va_anh_huong.ipynb`](../../notebooks/06_nam_bien_dong_lon_va_anh_huong.ipynb) | [`outputs/temporal/notebooks/06_nam_bien_dong_lon_va_anh_huong.ipynb`](notebooks/06_nam_bien_dong_lon_va_anh_huong.ipynb) | **GĐ 2 (Bước 2.4), GĐ 3 & GĐ 4** | Phát hiện những năm biến động lớn (YoY %), lượng hóa cú sốc COVID-19 (2020–2021) và 3 quỹ đạo phục hồi (2022–2025), bóc tách biến động thực tế vs kỹ thuật (`network_change`, `provider_estimated`, `step-wise`) và xuất `temporal_summary.json` / `.csv`. |

---

## 3. Danh mục File bàn giao trong `outputs/temporal/`

| File | Quy cách chuẩn | Nội dung |
|---|---|---|
| `temporal_panel.parquet` | Bảng dữ liệu Panel cấp trạm-năm | Chứa 124.870 dòng chuỗi trạm hợp lệ kèm các cột `is_strict_balanced`, `is_covid_19_22_balanced`, `is_mk_eligible_8y`, `panel_tier`, `selection_reason`. |
| `temporal_summary.json` | JSON mã hóa UTF-8 (`data_version = "6c4f0875dc6d"`) | Gồm `by_city_year` (thống kê theo thành phố–chỉ tiêu–năm, kèm `unit`, `dominant_flow_scope`, `year_window`, chỉ số gốc `2019=100`, YoY %), `covid_and_recovery_summary`, `aadt_vs_aawt_comparison`, và mảng `tests` (đầy đủ khóa chuẩn `name`, `city`, `metric_type`, `flow_scope`, `year_window`, `statistic`, `effect_size`, `effect_size_name`, `p_adj`, `n` kèm CI 95% Theil–Sen). |
| `temporal_summary.csv` | Bảng phẳng UTF-8 | Tương ứng 1-1 với mảng `by_city_year` trong `temporal_summary.json` để Team 7 & Team 8 nạp trực tiếp. |
| `station_city_eligibility.csv` | Bảng sàng lọc 35 thành phố | Chi tiết số năm, cửa sổ năm, số trạm ổn định $\ge 5$ năm, $\ge 8$ năm và lý do chọn/loại cho cả 35 thành phố. |
| `station_mann_kendall_theil_sen.parquet` | Kết quả kiểm định cấp trạm | Hệ số $\tau$, $p\text{-value}$, $p_{\text{adj}}$, độ dốc Theil–Sen (`xe/ngày/năm` và `%/năm`) và 95% CI cho từng chuỗi trạm $\ge 8$ năm ($N = 1.903$ chuỗi). |
| `figures/*.png` | Bộ 8 biểu đồ chuẩn 160 DPI | Ghi đầy đủ 5 thông tin bắt buộc: `metric_type`, `year_window`, đơn vị `xe/ngày`, `flow_scope` và cỡ mẫu `n` (đồng bộ tại `outputs/temporal/figures/` và `figures/temporal/`). |
| `temporal_findings.md` | Báo cáo nhận xét định lượng | Tối thiểu 5 nhận xét có số liệu, giới hạn dữ liệu/phương pháp và bảng truy nguyên từng hình về đúng notebook & cell. |
