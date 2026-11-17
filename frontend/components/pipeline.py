"""Màn hình 'Tình trạng pipeline' (lấy từ GET /pipeline/runs)."""
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import api_client
from api_client import ApiError
from timeutil import fmt_duration, fmt_vn, seconds_between

STATUS_TEXT = {"success": "Thành công", "failed": "Lỗi", "no_new_data": "Không có gì mới"}
STEP_TEXT = {"success": "Thành công", "failed": "Lỗi", "skipped": "Bỏ qua", "not_run": "Chưa chạy"}
REASON_TEXT = {"first_model": "Chưa có model trước đó", "better_mae": "MAE tốt hơn model đang dùng", "not_better": "MAE không tốt hơn, giữ model cũ"}
STEP_COLORS = {"Thành công": "#2ca02c", "Lỗi": "#d62728", "Bỏ qua": "#999999", "Chưa chạy": "#cfcfcf"}


@st.cache_data(ttl=30, show_spinner=False)
def load_runs(limit, run_id):  # run_id đổi (có lần chạy mới) thì tự tải lại
    return api_client.pipeline_runs(limit)


def _status(run):
    return STATUS_TEXT.get(run.get("status"), run.get("status") or "Không rõ")


def _latest(run):
    when = fmt_vn(run.get("finished_at"))
    status = run.get("status")
    if status == "success":
        st.success(f"Lần chạy gần nhất **thành công** lúc {when}.")
    elif status == "no_new_data":
        st.info(f"Lần chạy gần nhất **không có gì mới** (lúc {when}).")
    elif status == "failed":
        st.error(f"Lần chạy gần nhất **bị lỗi** ở bước **{run.get('failed_step') or 'không rõ'}** lúc {when}.\n\n"
                 f"Lý do: {run.get('error') or 'không có thông tin'}")
    else:
        st.warning(f"Lần chạy gần nhất có trạng thái '{status}' (lúc {when}).")


def _runs_table(runs):
    df = pd.DataFrame([{"Thời điểm": fmt_vn(r.get("started_at")), "Đợt công bố": f"Đợt {r['release']}" if r.get("release") is not None else "—",
                        "Trạng thái": _status(r),
                        "Tổng thời gian": fmt_duration(seconds_between(r.get("started_at"), r.get("finished_at"))),
                        "Run ID": r.get("run_id")} for r in runs])
    st.dataframe(df, hide_index=True, width="stretch")


def _steps(run):
    steps = run.get("steps") or []
    if not steps:
        st.info("Lần chạy này không có thông tin từng bước.")
        return
    df = pd.DataFrame([{"Bước": s["name"], "Trạng thái": STEP_TEXT.get(s.get("status"), s.get("status")),
                        "Giây": s.get("seconds") or 0, "Ghi chú": s.get("message") or ""} for s in steps])
    fig = px.bar(df, x="Giây", y="Bước", color="Trạng thái", orientation="h", color_discrete_map=STEP_COLORS,
                 title="Thời gian từng bước (giây)")
    fig.update_yaxes(autorange="reversed")
    st.plotly_chart(fig, width="stretch")
    with st.expander("Trạng thái từng bước"):  # đủ 11 bước, kể cả bước chưa chạy (thời gian 0 nên không thấy trên biểu đồ)
        st.dataframe(df, hide_index=True, width="stretch")


def _quality(run):
    q = run.get("quality") or {}
    c = st.columns(2)
    c[0].metric("File đã kiểm tra", q.get("files_checked", "—"))
    c[1].metric("File bị cổng chất lượng chặn", q.get("files_rejected", "—"))
    problems = q.get("problems") or []
    if problems:
        st.dataframe(pd.DataFrame([{"File": p.get("file"), "Lý do": "; ".join(p.get("problems") or [])} for p in problems]),
                     hide_index=True, width="stretch")
    elif q:
        st.caption("Không có file nào bị chặn trong lần chạy này.")


def _trends(runs):
    chrono = sorted(runs, key=lambda r: r.get("started_at") or "")
    label = {r["run_id"]: fmt_vn(r.get("started_at")) for r in chrono}
    order = [label[r["run_id"]] for r in chrono]

    st.markdown("#### Số dòng mới theo thành phố và năm")
    rows = [{"Lần chạy": label[r["run_id"]], "Mục": f"{x['city']} {x['year']}", "Số dòng": x.get("layer1_rows")}
            for r in chrono for x in (r.get("new_data") or []) if x.get("layer1_rows") is not None]
    if rows:
        fig = px.bar(pd.DataFrame(rows), x="Lần chạy", y="Số dòng", color="Mục", category_orders={"Lần chạy": order})
        st.plotly_chart(fig, width="stretch")
    else:
        st.info("Chưa có dữ liệu mới nào được thêm.")

    st.markdown("#### MAE của model qua các lần train")
    pts = [{"Lần chạy": label[r["run_id"]], "MAE": r["model"]["mae_new"], "Thay model": bool(r["model"].get("promoted"))}
           for r in chrono if r.get("model") and r["model"].get("trained", True) and r["model"].get("mae_new") is not None]
    detail = [{"Lần chạy": label[r["run_id"]], "MAE mới": r["model"]["mae_new"], "MAE đang dùng": r["model"].get("mae_current"),
               "Thay model": "Có" if r["model"].get("promoted") else "Không",
               "Lý do": REASON_TEXT.get(r["model"].get("reason"), r["model"].get("reason") or "")}
              for r in chrono if r.get("model") and r["model"].get("trained", True) and r["model"].get("mae_new") is not None]
    if pts:
        df = pd.DataFrame(pts)
        fig = go.Figure(go.Scatter(x=df["Lần chạy"], y=df["MAE"], mode="lines", line=dict(color="#999"), showlegend=False, hoverinfo="skip"))
        for flag, name, color in ((True, "Model được thay", "#2ca02c"), (False, "Giữ model cũ", "#ff7f0e")):
            d = df[df["Thay model"] == flag]
            if not d.empty:
                fig.add_trace(go.Scatter(x=d["Lần chạy"], y=d["MAE"], mode="markers", name=name, marker=dict(size=11, color=color)))
        fig.update_layout(yaxis_title="MAE (xe/ngày)", xaxis=dict(categoryorder="array", categoryarray=order))
        st.plotly_chart(fig, width="stretch")
        with st.expander("Chi tiết các lần train"):
            st.dataframe(pd.DataFrame(detail), hide_index=True, width="stretch")
    else:
        st.info("Chưa có lần huấn luyện model nào.")

    st.markdown("#### Tổng số dòng traffic_clean")
    tot = [{"Lần chạy": label[r["run_id"]], "Số dòng": r["data"]["rows_clean"]}
           for r in chrono if r.get("data") and r["data"].get("rows_clean") is not None]
    if tot:
        fig = px.line(pd.DataFrame(tot), x="Lần chạy", y="Số dòng", markers=True, category_orders={"Lần chạy": order})
        st.plotly_chart(fig, width="stretch")
    else:
        st.info("Chưa có thông tin tổng số dòng.")


def render(health):
    st.subheader("Tình trạng pipeline")
    try:
        res = load_runs(50, health.get("pipeline_run_id"))
    except ApiError as e:
        st.error(f"Không tải được lịch sử pipeline ({e.code}): {e}")
        return
    runs, total = res["runs"], res["total"]
    if total == 0 or not runs:
        st.info("Chưa có lần chạy pipeline nào.")
        return
    if total > len(runs):
        st.caption(f"Đang hiển thị {len(runs)} trên {total} lần chạy.")
    _latest(runs[0])

    st.markdown("#### Các lần chạy")
    _runs_table(runs)
    by_id = {r["run_id"]: r for r in runs}
    chosen = st.selectbox("Xem chi tiết lần chạy", list(by_id),
                          format_func=lambda i: f"{fmt_vn(by_id[i].get('started_at'))} · {_status(by_id[i])}")
    run = by_id[chosen]
    _steps(run)
    st.markdown("#### Cổng chất lượng")
    _quality(run)
    _trends(runs)
