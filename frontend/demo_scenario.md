# Kịch bản demo dashboard (10–15 phút)

Bám theo kịch bản nghiệm thu `pipeline-v1` (phần 9 của kế hoạch v3.1). Chỉ liệt kê các bước **nhìn thấy trên dashboard**;
bước 9 (CI) và bước 10 (MinIO) không có phần hiển thị trên dashboard.

## Chuẩn bị

- `docker compose up` xong, dashboard mở ở cổng 8501; `curl http://localhost:8000/api/v1/health` trả `status: ok`.
- `runs/current` đang ở trạng thái ban đầu (dữ liệu tới 2024), mock web ở `release_0.json`.
- Có ảnh/video dự phòng trong `demo_backup/`. Đợt 3 chạy trước buổi demo (thời gian crawl chưa đo).

## Các bước


| Bước phần 9 | Thao tác trên dashboard                                                                    | Điểm cần nói                                                                                                                                                                          |
| -------------- | -------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1              | Mở dashboard; chọn Vienna, xem danh sách năm                                             | Dữ liệu tới**2024**, chưa có 2025. Thanh bên: "Cập nhật lần cuối: chưa có thông tin"                                                                                         |
| 2              | (Chuyển mock web sang đợt 1) quay lại dashboard                                          | Dashboard chưa đổi, vì pipeline chưa chạy                                                                                                                                           |
| 3              | (Chạy`python -m pipeline run`) mở tab **Tình trạng pipeline**                            | Lần chạy thành công, đủ 11 bước, thời gian từng bước                                                                                                                          |
| 4              | Bấm**Làm mới dữ liệu**; chọn Vienna/Zurich/Hamburg/Oslo; tab Bản đồ; tab Tổng quan | Mốc "Cập nhật lần cuối" (giờ VN) khớp`pipeline_run.json`; bộ lọc năm có **2025**; điểm đo 2025 trên bản đồ; chỉ số xu hướng kéo tới 2025                          |
| 5              | Tab**Dự báo AADT**: nhập hợp lệ, rồi nhập sai (năm 1999, số làn 99)                | `model_version` hiện hành; kết quả là đầu ra mô hình, không phải số đo; lỗi nhập liệu báo rõ                                                                            |
| 6              | (Chạy lại`pipeline run`) tab Tình trạng pipeline                                         | Lần chạy mới:**"không có gì mới"**, các bước sau ghi "Chưa chạy"                                                                                                              |
| 7              | (Chuyển sang đợt 2, chạy pipeline) chọn London, Madrid; bật Cluster, LISA              | Lớp cụm và LISA 2025 xuất hiện; HH ≠ ùn tắc, kết quả mô tả/tương quan, không phải nhân quả                                                                              |
| 8              | (Bật cài lỗi, chạy pipeline) mở dashboard                                               | Cảnh báo ở đầu trang; dashboard**vẫn chạy với dữ liệu lần trước**; mốc "Cập nhật lần cuối" không đổi; tab pipeline báo lỗi ở bước `quality_gate` và lý do     |
| 11             | Tab Tình trạng pipeline: chọn lần lượt các lần chạy                                 | Thành công, không có gì mới, thành công (đợt 2), lỗi ở cổng chất lượng; số liệu khớp`pipeline_history.jsonl`; MAE qua các lần train; tổng số dòng `traffic_clean` |
| 12             | (Sau đợt 3) chọn vài thành phố, so số liệu với`traffic_paper_v2_counts.csv`         | Cả 35 thành phố có mặt; số dòng khớp                                                                                                                                              |

## Hạn chế cần nói

- Mốc "Cập nhật lần cuối" là của **toàn bộ dữ liệu**, không phải từng thành phố.
- Mỗi lần tải tối đa 5000 điểm; KPI tính trên phần đã tải.
- AADT là số theo năm, không phải mức ùn tắc.
- Số liệu trong báo cáo lấy từ dữ liệu đã chốt (`harmonized_traffic_data/`), không lấy từ `runs/current/` (Q7).

## Diễn tập bằng mock (không cần backend)

```bash
USE_MOCK=1 streamlit run app.py                          # đợt 1, chạy lại, đợt 2
MOCK_PIPELINE=acceptance USE_MOCK=1 streamlit run app.py # thêm lần lỗi ở cổng chất lượng (bước 8, 11)
MOCK_PIPELINE=none USE_MOCK=1 streamlit run app.py       # chưa chạy lần nào (bước 1)
MOCK_PIPELINE=no_new_data USE_MOCK=1 streamlit run app.py
```

Mock chỉ để thử giao diện, **không dùng cho demo cuối**.
