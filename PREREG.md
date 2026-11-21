# PREREG — Đăng ký trước cách chấm điểm (Team 6)

> Viết ở Bước 2, TRƯỚC khi xây model. Người dùng tự commit. Không sửa nội dung cũ;
> nếu buộc phải đổi, thêm vào mục "Sửa đổi" ở cuối (ngày + lý do + đã thấy kết quả nào chưa).

- Ngày khóa: 2026-11-15
- Người quyết định: tranducthai11a
- Commit dữ liệu/code lúc khóa: 6848fda

## 1. Thành phố đề thi cuối
- Tên: `Barcelona`
- Lý do: 509 máy có nhãn AADT (≥ 100). Cơ cấu gần toàn bộ dữ liệu nhãn nhất: đường nhỏ 39,5% (toàn bộ 48,8%), cao tốc 13,6% (10,6%), một chiều 24,6% (18,7%); 9 năm (2017–2025). Nhãn sạch: chỉ `metric_type = 'AADT'`, không có loại modelled. Madrid (cùng nước) vẫn ở train. Bỏ ra chỉ mất 2,5% số máy. Nguồn: `outputs/buoc_02/co_cau_theo_thanh_pho.csv`. Chọn KHÔNG dựa vào điểm model theo thành phố (không mở `tn6_8_loco_theo_tp.csv`).
- Phương án đã cân nhắc: Birmingham (329 máy, cao tốc 24,6%, không có máy một chiều), Brno (589 máy, `flow_scope` toàn "unknown").
- Không được đọc/thống kê/vẽ cho đến câu lệnh "Mở đề thi cuối – Bước 10".
- Mọi code lọc bằng `src/team6/de_thi.py::loai_thanh_pho_de_thi` ngay sau khi đọc dữ liệu.

## 2. Cách chia CV
- Kiểu: ô vuông không gian, hệ tọa độ: EPSG:3035 (LAEA châu Âu)
- Kích thước ô: 5 km
  - Kết quả correlogram 21 thành phố train (`outputs/buoc_02/correlogram_trung_vi.csv`, `ket_qua_o.json`): trung vị r = 0,234 / 0,043 / 0,010 / 0,005 / −0,004 / −0,008 cho 6 khoảng → khoảng đầu tiên ≤ 0,02 là 1–2 km → max(5, 1) = 5 km.
  - Mặc định 5 km (Bước 1, Madrid: r = 0,021 ở 2–5 km, −0,030 ở 5–10 km).
  - Luật khóa trước khi chạy correlogram nhiều thành phố (Bước 2): với mỗi khoảng khoảng cách (0–0,3 / 0,3–1 / 1–2 / 2–5 / 5–10 / 10–20 km), lấy trung vị r qua các thành phố train có ≥ 100 máy; cỡ ô = mép dưới của khoảng đầu tiên có trung vị ≤ 0,02; cỡ ô cuối = max(5 km, giá trị đó).
- Số fold: 5, nhóm theo ô; cùng `osmid` (và cùng máy (city, location_id)) chung fold; seed 42
- Cách chia phụ để so: LOCO (bỏ từng thành phố)

## 3. Thước đo
- Chính: MAE trên log10(AADT)
- Phụ: MAPE (%) trên xe/ngày; MAE theo loại đường; độ phủ và độ rộng khoảng 80%

## 4. Baseline
- Median log10 theo `osm_type` × thành phố, fallback theo `osm_type` khi nhóm < 10 máy train
- Với LOCO và đề thi cuối (thành phố không có máy train) → tự động chỉ dùng `osm_type`.
- Tính lại trong từng fold, chỉ từ máy train của fold.

## 5. Nhãn
- Năm gốc: 2023 (nhiều máy nhất: 10.720 máy, 24 thành phố; nguồn `outputs/buoc_02/so_may_theo_nam.csv`)
- Chỉ số năm để quy đổi tính lại trong từng fold, chỉ từ máy train.
- AAWT: bỏ (nhãn chỉ gồm `metric_type = 'AADT'`)
- Máy một chiều không có chiều kia: giữ, gắn cờ qua `flow_scope` (dùng làm đặc trưng)
- Ngưỡng tháng: `months_covered.isna() | months_covered >= 9`
- Gộp năm: median các năm đã quy đổi

## 6. Luật "thắng" và chọn model cuối
- Một nấc được giữ nếu giảm MAE chính ≥ 1 sd giữa các fold so với nấc trước.
- Model cuối có ích nếu giảm MAE chính ≥ 5% so baseline trên spatial CV.
- Hòa → chọn model đơn giản hơn.
- Giảm > 50% so baseline, hoặc R² > 0,95 trên log10 → coi là nghi rò rỉ, kiểm tra trước khi báo (luật 10).

## 7. Những gì sẽ báo dù kết quả xấu
- Điểm baseline, điểm model, theo loại đường, độ phủ khoảng, kết quả đề thi cuối.

## Sửa đổi
<!-- - YYYY-MM-DD: đổi ... vì ... ; đã/chưa thấy kết quả test -->
- 2026-11-15 (Bước 3): **bổ sung mục 5 — máy trộn kiểu đếm qua các năm.** Máy (city, location_id) có ít nhất một năm đếm cả đường (`direction = 'both'` hoặc đã cộng hai hướng) → chỉ dùng các năm đó để gộp nhãn; bỏ các năm đếm một chiều của máy đó. `flow_scope` lấy theo năm được dùng. Máy chỉ có năm một chiều: giữ, gắn cờ như cũ. (Cách "b" trong `src/team6/nhan.py::chon_nam_theo_pham_vi`.)
  - Vì sao: 144 máy (Montpellier 92, Rennes 52) trộn năm một chiều với năm cả đường; năm một chiều ≈ 0,56 × năm "both" (median, 82 máy). Chọn b vì độ lệch log10 giữa các năm trong máy giảm 0,140 → 0,065, không mất máy nào (cách c mất 12 máy, gồm cả 3 máy Lisbon). Nguồn: `outputs/buoc_03/so_sanh_cach_abc.json`.
  - **Chưa thấy kết quả test / điểm model nào**; so sánh a/b/c chỉ bằng đặc điểm nhãn. Các mục khác không đổi.
- 2026-11-15 (Bước 4): **bổ sung mục 2 — cách gom nhóm khi `osmid` vắt qua nhiều ô.** Mỗi `osmid` gán về MỘT "ô nhà" = ô chứa nhiều máy của `osmid` đó nhất (hòa → tên ô nhỏ hơn); nhóm CV = ô nhà. Máy thiếu `osmid` dùng ô của chính nó. Ô vẫn 5 km EPSG:3035, 5 fold, seed 42; cùng `osmid` vẫn chung fold. (`src/team6/chia_de.py::gan_o_nha`.)
  - Vì sao: gom "cùng ô HOẶC cùng `osmid`" làm 37 `osmid` vắt ô ở Madrid nối 13 ô thành 1 nhóm 4.541 máy → fold 0 chỉ có 1 nhóm (toàn Madrid), số máy fold 4.541 / 3.815 ×4. Với ô nhà: 97 máy (0,5%) đổi ô, 602 nhóm, fold 3.960 ×5, `osmid` ở > 1 fold = 0.
  - **Chưa thấy kết quả test / điểm model nào**; chọn bằng số máy và cơ cấu fold. Các mục khác không đổi.
- 2026-11-15 (Bước 5): **làm rõ mục 6 — "giảm ≥ 1 sd giữa các fold".** Với 5 fold spatial, tính hiệu số theo cặp d_k = MAE_mới,k − MAE_cũ,k (cùng fold k). Nấc mới được giữ nếu −mean(d) ≥ sd(d) (sd mẫu, ddof = 1), tức mức giảm trung bình ≥ 1 sd của hiệu số. (`src/team6/cham_diem.py::giu_nac`.)
  - Vì sao: sd của chính MAE theo fold (baseline B: 0,024 = 8,4% của 0,286) lẫn cả độ khó khác nhau giữa các fold (fold 2 nhiều đường nhỏ), nên quá chặt và không so cùng fold.
  - **Chưa thấy điểm model nào**; mới có điểm baseline (Bước 5). Các mục khác không đổi.
- 2026-11-15 (Bước 6): **bổ sung mục 6 — đặc trưng hàng xóm.** Model chính KHÔNG dùng đặc trưng độ trễ không gian (trung bình log10 nhãn của máy train trong bán kính r). Bản có hàng xóm chỉ là bản phụ cho "thành phố đã có máy"; bán kính r của bản phụ chọn bằng CV lồng nhau (vòng trong chọn, vòng ngoài chấm).
  - Vì sao: đề thi cuối là thành phố mới → giống LOCO, 0% máy có hàng xóm train ở mọi r (`outputs/buoc_06/phu_hang_xom.csv`: LOCO 0% ở 0,5 / 1 / 2 / 5 km; spatial 15,3% / 37,3% / 76,5% / 99,6%). Đặc trưng này chỉ làm đẹp điểm spatial, không giúp đề thi cuối.
  - **Chưa thấy điểm model nào**; chọn bằng độ phủ hàng xóm (chỉ dùng tọa độ). Các mục khác không đổi.
- 2026-11-16 (Bước 8): **bổ sung mục 3 và 7 — báo thêm MAE có trọng số theo cơ cấu mạng đường.** Thước đo chính KHÔNG đổi (MAE log10 thường, dùng cho luật giữ nấc và luật 5%). Báo cáo cuối báo THÊM MAE log10 có trọng số (trọng số theo loại đường = tỷ lệ km mạng `drive` gộp 24 TP train / tỷ lệ máy, chặn 10, loại không có trong mạng = 0; `src/team6/co_cau.py`, `outputs/buoc_08/trong_so.csv`) như con số "sai số trên đường cần đoán". Với đề thi cuối: dùng cùng bảng trọng số này (không tính lại từ Barcelona).
  - Vì sao: đường nhỏ chiếm 64,0% km nhưng 27,7% máy → MAE thường đánh giá thấp sai số trên đường chưa có máy (nấc 3: 0,259 thường vs 0,304 có trọng số).
  - **Đã thấy điểm spatial CV** của baseline/nấc 3/P1/3w (Bước 7–8); thay đổi này chỉ THÊM con số báo cáo, không đổi thước đo chính, luật thắng hay model cuối. Chưa thấy gì của đề thi cuối.
- 2026-11-16 (Bước 9): **bổ sung mục 7 — báo cả hai tổng xe.** Giữ nguyên luật Duan (một hệ số chung 1,408 từ OOF spatial nấc 3; `outputs/buoc_09/model_chot.json`). Ở Bước 10 báo THÊM, cạnh nhau: tổng xe/ngày thật, tổng dự đoán thô (Σ10^pred) và tổng dự đoán có Duan (Σ10^pred × 1,408), kèm % lệch của mỗi cách.
  - Vì sao: trên spatial CV, thô thiếu 16,9% còn Duan dư 17,1% (`outputs/buoc_09/duan.csv`) — Duan chung bị đường nhỏ kéo lên trong khi tổng xe do đường lớn chiếm phần lớn. Báo cả hai để người đọc thấy khoảng sai của tổng xe.
  - **Đã thấy điểm spatial CV/LOCO** (Bước 7–9); thay đổi chỉ THÊM con số báo cáo, không đổi model, Duan, thước đo chính hay luật thắng. Chưa thấy gì của đề thi cuối.
