Đã đọc `frontend/` (app, 6 component), `backend/README.md`, `ndungttrinh.md` và kiểm tra số thật trong `outputs/` + `traffic_clean.parquet`. Dưới đây là bản điền hoàn chỉnh, số liệu đều lấy từ artifact hiện có.

## 1. Chân dung người dùng

**Persona chính — "chuyên viên phân tích quy hoạch giao thông"**

| Mục | Nội dung |
|---|---|
| Vai trò | Chuyên viên phân tích ở phòng quy hoạch GTVT / đơn vị tư vấn hạ tầng, 3–5 năm kinh nghiệm |
| Việc được giao | Sàng lọc đoạn đường cần khảo sát, so sánh với thành phố tương đồng, làm hồ sơ đề xuất |
| Câu hỏi mang đến dashboard | "Đoạn này có bất thường không? So với phần còn lại của thành phố và thành phố khác thì sao? Có đáng đưa vào danh sách ưu tiên không?" |
| Công cụ quen dùng | Excel + bản đồ; **không** viết SQL, không đọc parquet, không tự chạy notebook |
| Nỗi sợ | Kết luận sai vì dữ liệu `modelled/proxy`, so lệch năm, hoặc bị cắt ở `limit` mà không biết |
| Được coi là xong việc khi | Trong ~30 phút có shortlist 5–10 đoạn kèm bằng chứng + caveat, xuất được bảng đưa sếp |

**Persona phụ:** nhà nghiên cứu/giảng viên cần bộ 35 thành phố đã chuẩn hóa, tái lập được (`data_version`, `quality_flags`). **Quản lý mạng trạm đo** (dùng `quality_flags` để phát hiện trạm di chuyển/trùng giá trị) — hiện chỉ ở mức đọc, chưa có màn hình riêng.

**Anti-persona:** kỹ sư dữ liệu/ML (họ gọi API hoặc đọc parquet trực tiếp), và lãnh đạo cần "một con số duy nhất" — dashboard cố tình không đưa ra kết luận ùn tắc.

## 2. Câu chuyện điền vào mẫu

> Bọn em hướng tới đối tượng sử dụng là **chuyên viên phân tích quy hoạch giao thông ở sở GTVT hoặc đơn vị tư vấn**, người phải trả lời câu hỏi "đoạn đường nào cần khảo sát/đầu tư tiếp theo" nhưng không có thời gian gom dữ liệu từ 35 cổng dữ liệu khác định dạng.
>
> Cụ thể, từ dashboard khi **lọc Hamburg / 2025 / AADT / whole_road** (`frontend/components/sidebar.py:8`), dải KPI hiện **290 điểm đo, median AADT 17.750 xe/ngày, OSM matched 97,6%, ml_label_ok 100%** (`frontend/components/kpi.py:13`). Trên bản đồ, khi bật **lớp Graph centrality** (`map.py:64`), họ quan sát được **một bất thường**: đoạn **Veddeler Straße (0403920, secondary, 2 làn, 50 km/h)** nằm ở **top 0,4% betweenness của mạng** nhưng AADT chỉ **15.100** — dưới trung vị thành phố; còn **Wilhelmsburger Brücke (0309920, tertiary)** có betweenness top 1% nhưng AADT chỉ **6.400** và **thiếu `osm_maxspeed`**.
>
> Họ có thao tác **click điểm để mở popup** (`map.py:117`, 26 trường) xem `data_kind`, `quality_flags`, `osm_lanes`, `flow_scope`; rồi **check thêm các figure khác**: boxplot AADT theo `osm_type` để biết 15.100 nằm ở đâu trong phân bố `secondary`, bảng EDA theo cấp đường, và **đường xu hướng theo năm** (`charts.py:62`) — thấy Hamburg giảm **−1,86…−2,09%/năm** và **2025 vẫn thấp hơn 2019 khoảng 13,8%**, trong khi Oslo đã hồi **+4,2%**.
>
> Từ đó họ **take action**: (1) đưa 2 đoạn vào **danh sách khảo sát/đặt đếm bổ sung** vì nghi thiếu cảm biến chứ không phải vắng xe; (2) **đối chiếu nguồn** với đơn vị vận hành trạm (kiểm tra `station_moved`, tính đại diện ngày); (3) với đoạn chưa có trạm, dùng **tab Dự báo AADT** (`prediction.py:73`) để ước lượng kèm cảnh báo ngoài miền — khi model bàn giao; (4) ghi rõ caveat và **đưa vào shortlist nghiên cứu chi tiết, không kết luận ùn tắc** vì AADT ≠ congestion.

**Biến thể câu chuyện 2 (so sánh liên thành phố):** lọc **London 2025** thấy KPI chỉ **32,9% `observed`, `ml_label_ok` 33,7%** → cảnh báo `provider_estimated` bật lên (`config.py:17`), nên họ **chuyển sang tab Bản đồ → LISA** thấy **87 điểm HH** (median 37.715), rồi đổi filter sang **Madrid** để thấy **418 điểm HH**, **M-30 Avenida de la Paz 90.884 xe/ngày**, Moran's I 0,299 so với 0,109 của London. Hành động: **chỉ so sánh phần `observed`**, loại Madrid `same_value_copies`/`station_moved`, và **không xếp hạng thành phố** — dùng để chọn vùng cần nghiên cứu.

## 3. Hai lỗi cần sửa trước khi thuyết trình

- **Lớp Graph đang tô màu sai thầm lặng.** `map.py:16` khai báo `["betweenness","degree","closeness","density"]` nhưng API trả `betweenness_length`, `degree_avg`, `closeness_avg`, `intersection_density_300m` (`backend/services/layers.py:34`). Không cột nào khớp → `graph_col = None` → `_color` rơi xuống nhánh AADT mà không cảnh báo. Popup cũng 4 trường này luôn "Chưa rõ" (`tables.py:5`).
- **`limit` 5.000 gây cắt dữ liệu:** London 2025 có 6.135 record, Madrid 2020 có 10.393 — KPI chỉ tính trên phần đã tải (đã có warning ở `kpi.py:10`, nhưng nên nói rõ khi demo).

Nếu cần, tôi có thể sửa lỗi ánh xạ tên cột graph để câu chuyện Hamburg chạy đúng như mô tả.

Dưới đây là 2 user story bổ sung, viết cùng văn phong và bám đúng các artifact/field đang có trong tài liệu (không bịa thêm cột). Tôi đánh số **US-4** và **US-5** để nối tiếp 3 mục trước.

---

## US-4 — Phát hiện trạm đo bất thường / trạm đo hỏng

> **Là** chuyên viên phân tích quy hoạch GTVT, **tôi muốn** rà được trạm/điểm đo nào đang cho dữ liệu đáng ngờ (trạm bị di chuyển, cảm biến kẹt, giá trị lặp, hoặc thực chất chỉ là `modelled/proxy` chứ không phải `observed`), **để** loại khỏi shortlist trước khi đưa số lên hồ sơ — tránh kết luận sai vì dữ liệu rác.

**Điểm vào dashboard:** tab **Bản đồ** → bật lớp/kiểm tra `quality_flags` trong popup (`map.py:117`, 26 trường) + đối chiếu dải KPI `ml_label_ok` và `observed %` (`kpi.py:13`).

**Dấu hiệu "trạm hỏng" mà dashboard hiện có thể chỉ ra (dùng đúng field đang có):**

| Dấu hiệu | Field / nơi thấy | Cách đọc |
|---|---|---|
| Cảm biến kẹt / lặp giá trị | `quality_flags` có `same_value_copies` | Cùng một AADT lặp ở nhiều ngày/kỳ → nghi trạm không cập nhật |
| Trạm bị di chuyển | `quality_flags` có `station_moved` | Toạ độ đổi giữa các kỳ → so sánh theo thời gian không còn ý nghĩa |
| Không phải quan trắc thật | `data_kind` ∈ {`modelled`, `proxy`, `provider_estimated`} | Với báo cáo "hiện trạng" phải tách riêng, không trộn với `observed` |
| Mất metadata | `osm_maxspeed` / `osm_lanes` = null | Như **Wilhelmsburger Brücke (0309920)** — tertiary, betweenness top 1% nhưng AADT 6.400 và thiếu `osm_maxspeed` |
| Bất thường so với vai trò mạng | AADT thấp nhưng `betweenness_length` cao | Như **Veddeler Straße (0403920)** — top 0,4% betweenness, AADT 15.100 < median 17.750 |
| Chất lượng nhãn ML | `ml_label_ok` thấp cục bộ (theo thành phố/năm) | London 2025 `ml_label_ok` 33,7%, `observed` 32,9% → cảnh báo `provider_estimated` (`config.py:17`) |

**Hành động sau khi phát hiện:** (1) gắn cờ "cần xác minh" cho đoạn đó; (2) đối chiếu với đơn vị vận hành trạm (ngày đo, vị trí, lịch hiệu chuẩn); (3) loại khỏi bảng xếp hạng/so sánh liên thành phố cho đến khi có `observed` sạch; (4) ghi caveat vào hồ sơ.

**Định nghĩa "xong việc":** trong ~30 phút lọc ra được danh sách đoạn có ≥1 cờ nghi vấn kèm lý do cụ thể từng trường, xuất được bảng "trạm cần xác minh" đưa sếp/đơn vị vận hành.

> **Lưu ý trung thực dữ liệu:** dashboard hiện **chưa có màn hình riêng** cho quản lý mạng trạm — mới ở mức đọc `quality_flags` trong popup. Nếu muốn US-4 thành một màn hình thực thụ (bảng lọc theo cờ, đếm theo thành phố/năm) thì cần thêm view; đừng hứa trước trong demo.

---

## US-5 — Đề xuất vị trí lắp cảm biến/đếm xe tiếp theo

> **Là** chuyên viên phân tích quy hoạch GTVT, **tôi muốn** thấy những đoạn đường **có vai trò quan trọng trong mạng nhưng đang thiếu trạm đo quan trắc thật** (AADT thấp bất thường / không có `observed` / thiếu metadata), **để** đề xuất danh sách ưu tiên đặt đếm bổ sung — thay vì suy luận "vắng xe" từ dữ liệu thiếu.

**Điểm vào dashboard:** tab **Bản đồ** → bật **lớp Graph centrality** (`map.py:64`) → lọc theo thành phố/năm → click từng điểm xem popup (`map.py:117`) → đối chiếu với **boxplot AADT theo `osm_type`** và **bảng EDA theo cấp đường** (`charts.py`) để biết AADT đó nằm ở đâu trong phân bố.

**Tiêu chí "ứng viên lắp cảm biến" (ghép được từ field hiện có):**

1. `betweenness_length` thuộc nhóm cao (top ~1% mạng) — đoạn có lưu lượng cấu trúc lớn;
2. nhưng AADT **dưới trung vị** cùng `osm_type`, **hoặc** không có `observed` (toàn `modelled/proxy/provider_estimated`), **hoặc** thiếu `osm_lanes`/`osm_maxspeed`;
3. `intersection_density_300m` cao (nút giao dày → dễ có nhiều luồng nhưng ít trạm phủ);
4. không nằm trong `station_moved` / `same_value_copies` (tức là thiếu trạm thật, không phải trạm hỏng — nếu trạm hỏng thì chuyển sang US-4).

**Ví dụ chạy được ngay từ dữ liệu đã có:** **Veddeler Straße (0403920)** và **Wilhelmsburger Brücke (0309920)** là 2 ứng viên điển hình — centrality top 0,4–1% nhưng AADT 15.100 / 6.400, đoạn sau còn thiếu `osm_maxspeed`. Đây chính là 2 đoạn đã được đưa vào "danh sách khảo sát/đặt đếm bổ sung" ở câu chuyện gốc.

**Hành động:** (1) xuất shortlist 5–10 đoạn kèm centrality percentile + AADT + cờ thiếu dữ liệu; (2) với đoạn chưa có trạm, dùng **tab Dự báo AADT** (`prediction.py:73`) để ước lượng **kèm cảnh báo ngoài miền** — chỉ khi model bàn giao; (3) ghi rõ **AADT ≠ congestion**, không kết luận ùn tắc; (4) chuyển danh sách cho đơn vị vận hành/khảo sát.

**Định nghĩa "xong việc":** trong ~30 phút có bảng 5–10 đoạn "centrality cao – trạm mỏng" kèm bằng chứng từng trường và caveat, sẵn sàng đưa vào hồ sơ đề xuất đặt đếm.

> **Phụ thuộc kỹ thuật — phải sửa trước khi demo US-5:** lỗi ánh xạ tên cột Graph ở mục 3 (`map.py:16` khai báo `betweenness/degree/closeness/density` nhưng API trả `betweenness_length/degree_avg/closeness_avg/intersection_density_300m` — `backend/services/layers.py:34`) khiến `graph_col = None`, lớp Graph **âm thầm tô màu theo AADT** và popup 4 trường centrality luôn "Chưa rõ". Nếu không sửa, US-5 **không thể chạy đúng như mô tả** — người xem sẽ tưởng đang xem centrality trong khi thực ra là AADT. Đây là điều kiện tiên quyết, không phải "nice-to-have".

---

### Ghi chú dùng chung cho cả 2 story (nên nói khi demo)

- **`limit` 5.000 cắt dữ liệu:** London 2025 có 6.135 record, Madrid 2020 có 10.393 → mọi kết luận "trạm hỏng" hay "thiếu trạm" chỉ đúng trên phần đã tải. Phải nói rõ để không ai hiểu nhầm là đã rà toàn bộ.
- **Ưu tiên tách `observed` vs `modelled/proxy/provider_estimated`** trong mọi bảng shortlist — đây là ranh giới giữa "phát hiện thật" và "phát hiện trên dữ liệu suy diễn".
- Cả 2 story đều **không** đưa ra kết luận ùn tắc — chỉ đề xuất khảo sát/đặt đếm, đúng với anti-persona "lãnh đạo cần một con số duy nhất".