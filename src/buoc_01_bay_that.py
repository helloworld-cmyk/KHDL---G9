"""Bước 1 — Lập outputs/buoc_01/bay_that.csv và so_bat_buoc.csv từ kết quả chạy toàn bộ.

Cột so_that được đọc TỰ ĐỘNG từ outputs/buoc_01/toan_bo/*.csv (luật 9: không gõ số bằng tay).
so_sandbox chép từ output đã lưu trong notebook sandbox. co_that_khong / anh_huong_toi_model là nhận định.

    python src/buoc_01_bay_that.py
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
TB = ROOT / "outputs" / "buoc_01" / "toan_bo"
OUT = ROOT / "outputs" / "buoc_01"
NHO = ["tertiary", "residential", "unclassified", "living_street", "service"]   # "đường nhỏ" đã duyệt Bước 0


def s(ten):   # Series lưu từ dict
    return pd.read_csv(TB / f"{ten}.csv", index_col=0).iloc[:, 0]


def t(ten):   # bảng
    return pd.read_csv(TB / f"{ten}.csv", index_col=0)


def in_ra(o):
    """Chữ in ra của ô code thứ o trong notebook đã chạy (cho TN không lưu CSV)."""
    import json
    nb = json.loads((TB / "thi_nghiem_toan_bo.ipynb").read_text(encoding="utf-8"))
    c = [c for c in nb["cells"] if c["cell_type"] == "code"][o]
    txt = "".join("".join(x.get("text", "")) for x in c["outputs"] if x.get("output_type") == "stream")
    return " | ".join(ln.strip() for ln in txt.splitlines() if ln.strip())


def f(x, n=2):
    return f"{float(x):.{n}f}"


def pct(x, n=1):
    return f"{100 * float(x):.{n}f}%"


def so_that():
    g, r12, a13 = s("tn0_grain"), t("tn1_2_loc_do_phu"), t("tn1_3_audit")
    mat_tp = int(((r12["lọc_sai"] == 0) & (r12["gốc"] > 0)).sum())
    ok_max = a13.groupby(level=0).share_ml_ok.max()
    mod = ok_max[ok_max == 0].index.tolist()                       # TP không có dòng nào dùng làm nhãn
    lan = sorted(set(a13[a13.share_ml_ok == 0].index) - set(mod))   # TP có lẫn dòng không làm nhãn
    c23 = t("tn2_3_co_cau")
    nho = c23[[c for c in NHO if c in c23]].sum(axis=1)
    r24 = pd.read_csv(TB / "tn2_4_ty_le.csv").dropna(subset=["tỷ_lệ_one/whole"])
    l26 = s("tn2_5_thieu_lanes_theo_loai")
    i31, n31, loi31 = t("tn3_1_chi_so_gop"), s("tn3_1_n_bal"), s("tn3_1_loi")
    w32 = t("tn3_2_cua_so")
    k52 = t("tn5_2_correlogram").set_index("km").tuong_quan
    l6 = t("tn6_0_thieu_lanes_theo_loai")
    L = t("tn6_1_thang_ro_ri").R2_log
    B = t("tn6_2_kich_thuoc_o").R2_log
    M = t("tn6_3_bac_thang_model")["giảm_MAE_vs_baseline_%"]
    s64, s65, s66, s67 = s("tn6_4"), s("tn6_5"), s("tn6_6"), s("tn6_7")
    loco = t("tn6_8_loco_theo_tp")
    imp = s("tn6_10_importance")
    return {
        "TN 0": f"{int(g.iloc[0]):,} dòng; {int(g.iloc[1]):,} máy; {int(g.iloc[2]):,} máy–chiều; khóa KHÔNG duy nhất",
        "TN 1.1": "không có dữ liệu giờ thật → không chạy",
        "TN 1.2": f"lọc sai (months_covered rỗng = thiếu) làm mất trọn {mat_tp}/{len(r12)} thành phố",
        "TN 1.3": f"TP không có nhãn nào (toàn bộ share_ml_ok=0): {', '.join(mod)}; TP có lẫn nhóm dòng không làm nhãn (modelled/provider_estimated): {', '.join(lan)}",
        "TN 2.1": f"mean/median={f(s('tn2_1')['mean_over_median'])}; skew={f(s('tn2_1')['skew'])} → log10 {f(s('tn2_1')['skew_log10'])}; top1% máy={pct(s('tn2_1')['top1pct_share'])} tổng",
        "TN 2.2": f"dương tính giả theo dòng {pct(s('tn2_2')['fp_rows'])} vs theo máy {pct(s('tn2_2')['fp_loc'])} (Madrid)",
        "TN 2.3": "tỷ lệ đường nhỏ: " + ", ".join(f"{c} {pct(v, 0)}" for c, v in nho.sort_values().items())
                  + " (chỉ 5 TP trong notebook)",
        "TN 2.4": "chỉ Oslo có cả 2 loại: " + ", ".join(f"{o} {f(v)}" for (_, o), v in
                  r24.set_index(["city", "osm_type"])["tỷ_lệ_one/whole"].items())
                  + f"; chỉ {int(s('tn2_4_cong_hai_chieu').iloc[0])} máy–năm có đủ 2 chiều",
        "TN 2.5": f"Madrid ε²={f(s('tn2_5')['eps2'])}, p≈0; Spearman(lanes,value)={f(s('tn2_5')['rho'])} "
                  f"CI [{f(s('tn2_5')['ci_lo'])}, {f(s('tn2_5')['ci_hi'])}]; thiếu lanes residential {pct(l26['residential'], 0)}",
        "TN 3.0": f"tỷ lệ máy đường nhỏ theo năm {pct(s('tn3_0_ty_le_duong_nho').min(), 0)}–{pct(s('tn3_0_ty_le_duong_nho').max(), 0)}",
        "TN 3.1": f"2020: thô {f(i31.loc[2020, 'a_thô'], 1)}, balanced {f(i31.loc[2020, 'b_balanced'], 1)}, FE {f(i31.loc[2020, 'c_FE'], 1)}; "
                  f"2024: thô {f(i31.loc[2024, 'a_thô'], 1)}, FE {f(i31.loc[2024, 'c_FE'], 1)}; balanced {n31.get('(gộp 4 TP)')} máy; "
                  + "; ".join(f"{c} {v}" for c, v in loi31.items()),
        "TN 3.2": "máy đủ năm: " + ", ".join(f"{w} {int(w32.loc[w].sum())}" for w in [w32.index[0], w32.index[-1]]),
        "TN 3.3": f"công suất 5 năm {pct(s('tn3_3')['hits5'], 0)}, 11 năm {pct(s('tn3_3')['hits11'], 0)} (mô phỏng)",
        "TN 4.1": f"Spearman gộp {f(s('tn4_1').iloc[0])} — đồ thị lưới mô phỏng, trùng sandbox",
        "TN 4.2": "đồ thị mô phỏng — chỉ khác thời gian",
        "TN 4.3": "mép " + f(t("tn4_3").iloc[0, 0]) + " / sâu " + f(t("tn4_3").iloc[-1, 0]) + " (mô phỏng)",
        "TN 4.4": f"thời gian ~ n^{f(s('tn4_4').iloc[0])} (mô phỏng)",
        "TN 5.1": f"Madrid n={int(s('tn5_1')['n'])} (bỏ {int(s('tn5_1')['n_bo_thieu_osm_type'])} máy thiếu osm_type): " + in_ra(21),
        "TN 5.2": "tương quan phần dư: " + ", ".join(f"{k} km {f(v, 3)}" for k, v in k52.items()),
        "TN 5.3": f"điểm trùng tọa độ {pct(s('tn5_3')['share0'], 0)}; I {f(s('tn5_3')['I_khong_gop'], 3)} → {f(s('tn5_3')['I_da_gop'], 3)}",
        "TN 6.0": "thiếu osm_lanes: " + ", ".join(f"{o} {pct(l6.loc[o, 'thieu'], 0)} (n={int(l6.loc[o, 'n'])})"
                  for o in ["motorway", "trunk", "primary", "secondary", "tertiary", "residential", "unclassified"]),
        "TN 6.1": "R² log: " + " → ".join(f(v, 3) for v in L.values),
        "TN 6.2": f"R² theo ô: {B.index[0]} {f(B.iloc[0], 3)} … {B.index[-1]} {f(B.iloc[-1], 3)} (giảm đều)",
        "TN 6.3": "giảm MAE vs baseline: " + ", ".join(f"{m} {f(v, 1)}%" for m, v in M.iloc[1:].items()),
        "TN 6.4": " / ".join(f(v, 3) for v in s64.values) + " (MAE log)",
        "TN 6.5": f"thật/expm1 {f(s65['tong_that_over_expm1'], 3)}; smear {f(s65['smear'], 3)}; thật/smear {f(s65['tong_that_over_smear'], 3)}",
        "TN 6.6": "MAE log: " + ", ".join(f"{k} {f(v, 3)}" for k, v in s66.items()),
        "TN 6.7": f"phủ 80%: thô {pct(s67['phu_tho'])}, CQR {pct(s67['phu_cqr'])}",
        "TN 6.8": f"LOCO MAE log theo TP {f(loco.err_loco.min())}–{f(loco.err_loco.max())}; "
                  f"TP < 10 máy: {', '.join(loco.index[loco.n_may < 10])} (ít máy, không đáng tin)",
        "TN 6.9": in_ra(33),
        "TN 6.10": "xếp hạng: " + ", ".join(f"{k} {f(v, 3)}" for k, v in imp.head(4).items()),
        "TN 7.1": "dữ liệu giờ mô phỏng — chỉ đo tốc độ máy này",
        "TN 7.2": "dữ liệu giờ mô phỏng", "TN 7.3": "dữ liệu giờ mô phỏng", "TN 7.4": "dữ liệu giờ mô phỏng",
        "TN 7.5": "dữ liệu giờ mô phỏng",
    }


# (thi_nghiem, bay, so_sandbox, co_that_khong, anh_huong_toi_model)
META = [
    ("TN 0", "một dòng ≠ một máy (trùng khóa)", "35.900 dòng, 4.000 máy, 340 dòng trùng khóa", "có, lớn",
     "đơn vị mẫu = máy (city, location_id); bỏ duplicate_key trước khi đếm"),
    ("TN 1.1", "khoảng trống giờ làm sai AADT", "lỗi 0,4% → 3,6% khi hỏng dài", "không áp dụng",
     "không có dữ liệu giờ thật; tin vào AADT nhà cung cấp"),
    ("TN 1.2", "lọc độ phủ làm mất cả thành phố", "mất 1/7 TP", "có, lớn",
     "months_covered rỗng ≠ thiếu tháng; không lọc cứng theo cột này (Bước 3)"),
    ("TN 1.3", "nhãn modelled/ước lượng lẫn với quan sát", "Esparra share_ml_ok 0,96", "có, lớn",
     "chỉ dùng ml_label_ok; Amsterdam, Marseille không có nhãn; dòng provider_estimated (Anh) không làm nhãn"),
    ("TN 2.1", "lệch phải → phải dùng log", "mean/median 1,44; skew 5,11", "có", "mục tiêu log10; báo cả MAE log"),
    ("TN 2.2", "giả lặp: kiểm định theo dòng", "49,3% vs 5,7%", "có, lớn",
     "kiểm định/khoảng tin cậy theo máy, không theo dòng"),
    ("TN 2.3", "cơ cấu loại đường khác nhau giữa TP", "đường nhỏ 14–56%", "có, lớn",
     "trung vị thô không so được giữa TP; cần đặc trưng loại đường + Bước 8 sửa cơ cấu"),
    ("TN 2.4", "one_direction ≈ nửa whole_road", "tỷ số 0,36–0,68", "chưa rõ (ít máy, không đáng tin)",
     "không cộng chiều được; giữ flow_scope làm đặc trưng (Bước 3)"),
    ("TN 2.5", "p nhỏ ≠ hiệu ứng lớn; thiếu lanes", "ε² 0,74; ρ 0,66; thiếu lanes tertiary 62%", "có",
     "báo cỡ hiệu ứng + CI theo máy"),
    ("TN 3.0", "tập máy đổi theo năm", "đường nhỏ 17% → tăng dần", "có, lớn",
     "không so trung bình thô giữa năm"),
    ("TN 3.1", "chỉ số năm thô bị cơ cấu làm sai", "thô 2024 = 88 vs thật 99", "có, rất lớn",
     "dùng chỉ số FE để quy về năm chuẩn (Bước 3); Madrid không có 2019 → không vào chỉ số"),
    ("TN 3.2", "cửa sổ dài ↔ ít máy", "2019–22: 1.295 → 2015–25: 380", "có, lớn",
     "không đòi máy đủ mọi năm; dùng FE"),
    ("TN 3.3", "chuỗi ngắn thiếu công suất", "8% vs 98%", "có (cơ chế)", "không kết luận xu hướng từ 3–5 năm"),
    ("TN 4.1", "tương quan gộp vs trong nhóm", "0,65 / 0,52 / 0,48", "không áp dụng (đồ thị mô phỏng)",
     "chưa có mạng đường thật — quyết ở Bước 8"),
    ("TN 4.2", "xấp xỉ k nút nguồn", "k=200 ×7 nhanh, ρ 0,94", "không áp dụng (đồ thị mô phỏng)", "—"),
    ("TN 4.3", "hiệu ứng biên khi cắt vùng", "0,72 mép / 0,98 sâu", "không áp dụng (đồ thị mô phỏng)",
     "nếu tải OSM ở Bước 8: đệm biên"),
    ("TN 4.4", "chi phí ~ n²", "n^2,19", "không áp dụng (đồ thị mô phỏng)", "—"),
    ("TN 5.1", "Moran's I đổi theo k", "I phần dư 0,44 (k=4)", "có",
     "có tự tương quan không gian → chia theo không gian"),
    ("TN 5.2", "tương quan phần dư tắt ở thang nào", "0,52 → 0,20 (2–5 km) → ~0 (5–10 km)", "có, ngắn hơn sandbox",
     "kích thước ô spatial CV chọn ở Bước 2 từ số này (chỉ Madrid)"),
    ("TN 5.3", "điểm trùng tọa độ thổi phồng I", "43% điểm trùng; I 0,34 → 0,28", "không (4%, gộp không đổi)",
     "nhỏ; vẫn giữ máy cùng tọa độ chung một phía"),
    ("TN 6.0", "thiếu osm_lanes không ngẫu nhiên", "nhỏ ~60%, lớn 11–21%", "có, lớn",
     "thêm cờ osm_lanes_missing; không xóa dòng thiếu (Bước 6)"),
    ("TN 6.1", "thang rò rỉ theo cách chia", "0,992 → 0,920 → 0,815 → 0,793 → 0,750", "có, rất lớn",
     "báo điểm theo máy/ô/LOCO; bậc (1) R² 0,975 là bậc CỐ Ý rò rỉ (luật 10: đúng kỳ vọng)"),
    ("TN 6.2", "kích thước ô ảnh hưởng điểm", "R² 0,80 (0,5 km) → 0,75 (10 km)", "có",
     "điểm giảm đều theo ô; chọn ô ở Bước 2, không chọn theo điểm"),
    ("TN 6.3", "model nào thắng", "ridge −17,5% > gbm −14,5%", "có, NGƯỢC sandbox",
     "gbm thắng ridge; dữ liệu thật không tuyến tính (không dùng để chọn model — luật Bước 2)"),
    ("TN 6.4", "đơn vị mẫu: mọi năm hay 1 nhãn/máy", "0,379 / 0,380 / 0,376", "không (chênh < 0,01)",
     "một nhãn/máy là đủ, đơn giản hơn (Bước 3)"),
    ("TN 6.5", "log → xe/ngày thiếu tổng", "thiếu 11%, Duan còn 2%", "có, lớn hơn sandbox",
     "expm1 dự đoán thiếu, Duan lại dự đoán thừa (thật/smear < 1) → cần cách khác ở Bước 9"),
    ("TN 6.6", "rò rỉ từ nhãn cụm/độ trễ tính từ value", "0,376 → 0,370 / 0,359", "có, rất lớn",
     "đặc trưng từ value phải tính trong fold (luật 5)"),
    ("TN 6.7", "khoảng dự đoán thô phủ thiếu", "65% → CQR 83%", "có, nhỏ hơn sandbox", "dùng CQR ở Bước 9"),
    ("TN 6.8", "AOA: DI báo khi nào đừng tin", "lỗi không tăng theo DI", "không (DI không báo được lỗi)",
     "không dựa vào DI để cảnh báo"),
    ("TN 6.9", "phần dư còn cấu trúc không gian", "I 0,40 → 0,35", "có",
     "tọa độ chỉ giúp ít; cân nhắc độ trễ không gian trong fold (Bước 6)"),
    ("TN 6.10", "tầm quan trọng ≠ nhân quả", "osm_type 0,53, lanes 0,05", "có",
     "flow_scope đứng thứ 2 → phạm vi đếm phải xử lý ở Bước 3"),
    ("TN 7.1", "CSV vs Parquet", "×26 nhanh", "không áp dụng (dữ liệu mô phỏng)", "dùng Parquet đọc theo cột"),
    ("TN 7.2", "partition pruning", "1/24 file", "không áp dụng (dữ liệu mô phỏng)", "—"),
    ("TN 7.3", "SQL khớp pandas", "khớp", "không áp dụng (dữ liệu mô phỏng)", "—"),
    ("TN 7.4", "quantile xấp xỉ", "chênh 0,2%", "không áp dụng (dữ liệu mô phỏng)", "—"),
    ("TN 7.5", "lấy mẫu theo dòng vs theo trạm", "SE tự báo thấp 10 lần", "không áp dụng (dữ liệu mô phỏng)",
     "đã áp dụng: mẫu thử 10% chọn theo máy"),
]


def main():
    st = so_that()
    df = pd.DataFrame(META, columns=["thi_nghiem", "bay", "so_sandbox", "co_that_khong", "anh_huong_toi_model"])
    df.insert(3, "so_that", df.thi_nghiem.map(st))
    assert df.so_that.notna().all(), df[df.so_that.isna()]
    df.to_csv(OUT / "bay_that.csv", index=False, encoding="utf-8-sig")

    k52 = t("tn5_2_correlogram").set_index("km").tuong_quan
    l6 = t("tn6_0_thieu_lanes_theo_loai")
    c23 = t("tn2_3_co_cau")
    i31 = t("tn3_1_chi_so_gop").c_FE
    r24 = pd.read_csv(TB / "tn2_4_ty_le.csv").dropna(subset=["tỷ_lệ_one/whole"])
    bb = pd.DataFrame([
        ("Khoảng cách tương quan phần dư tắt", "5.2", "; ".join(f"{k} km: {f(v, 3)}" for k, v in k52.items()), "chỉ Madrid"),
        ("Tỷ lệ thiếu osm_lanes theo loại đường", "6.0",
         "; ".join(f"{o}: {pct(r.thieu, 0)}" for o, r in l6[l6.n >= 100].iterrows()), "loại có ≥ 100 máy–chiều"),
        ("Cơ cấu loại đường theo thành phố (tỷ lệ đường nhỏ)", "2.3",
         "; ".join(f"{c}: {pct(v, 0)}" for c, v in c23[[c for c in NHO if c in c23]].sum(axis=1).items()), "chỉ 5 TP"),
        ("Tỷ số một chiều / cả đường", "2.4",
         "; ".join(f"Oslo {o}: {f(v)}" for o, v in zip(r24.osm_type, r24["tỷ_lệ_one/whole"])),
         "ít máy, không đáng tin"),
        ("Chỉ số năm FE (2019=100)", "3.1", "; ".join(f"{y}: {f(v, 1)}" for y, v in i31.items()), "gộp 4 TP London, Oslo, Hamburg, Madrid; chỉ số RIÊNG Madrid bị bỏ (không có 2019)"),
        ("R² log theo cách chia", "6.1",
         "; ".join(f"{k}: {f(v, 3)}" for k, v in t("tn6_1_thang_ro_ri").R2_log.items()), ""),
    ], columns=["so", "tu_tn", "gia_tri", "ghi_chu"])
    bb.to_csv(OUT / "so_bat_buoc.csv", index=False, encoding="utf-8-sig")
    print(f"bay_that.csv: {len(df)} dòng · so_bat_buoc.csv: {len(bb)} dòng")
    print(df.co_that_khong.value_counts().to_string())


if __name__ == "__main__":
    main()
