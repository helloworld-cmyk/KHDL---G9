"""Design system dùng chung cho dashboard.

Một nguồn sự thật cho token màu, typography và các khối HTML lặp lại
(hero, KPI card, section, empty state). CSS nằm trong assets/style.css.
"""
from __future__ import annotations

import html
from pathlib import Path

import streamlit as st

CSS_PATH = Path(__file__).parent / "assets" / "style.css"

INK = "#0F172A"
MUTED = "#64748B"
LINE = "#E2E8F0"
PRIMARY = "#1E40AF"
ACCENT = "#D97706"
GOOD = "#0F766E"
BAD = "#B91C1C"
FONT = "'Fira Sans', 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"
MONO = "'Fira Code', 'SFMono-Regular', Consolas, monospace"


def inject_css() -> None:
    if CSS_PATH.exists():
        st.markdown(f"<style>{CSS_PATH.read_text(encoding='utf-8')}</style>",
                    unsafe_allow_html=True)


def esc(value) -> str:
    return html.escape(str(value)) if value is not None else ""


def hero(kicker: str, title: str, subtitle: str, chips: list[dict]) -> None:
    """Dark hero band. chips: [{label, value, tone}] with tone in ('good','warn','muted')."""
    chips_html = "".join(
        f'<span class="chip {esc(c.get("tone", ""))}">'
        f'<span class="chip-key">{esc(c.get("label", ""))}</span>'
        f'<span class="chip-val">{esc(c.get("value", ""))}</span></span>'
        for c in chips
    )
    st.markdown(
        f'<section class="hero">'
        f'<div class="hero-kicker">{esc(kicker)}</div>'
        f'<h1>{esc(title)}</h1>'
        f'<p>{esc(subtitle)}</p>'
        f'<div class="hero-chips">{chips_html}</div>'
        f'</section>',
        unsafe_allow_html=True,
    )


def kpis(items: list[dict]) -> None:
    """Grid of KPI cards. item: {label, value, unit?, note?, tone?}."""
    cards = []
    for it in items:
        unit = f'<span class="kpi-unit">{esc(it["unit"])}</span>' if it.get("unit") else ""
        note = f'<div class="kpi-note">{esc(it["note"])}</div>' if it.get("note") else ""
        cards.append(
            f'<article class="kpi {esc(it.get("tone", ""))}">'
            f'<div class="kpi-label">{esc(it["label"])}</div>'
            f'<div class="kpi-value">{esc(it["value"])}{unit}</div>'
            f'{note}</article>'
        )
    st.markdown(f'<div class="kpi-grid">{"".join(cards)}</div>', unsafe_allow_html=True)


def section(title: str, sub: str | None = None, aside: str | None = None) -> None:
    aside_html = f'<div class="section-aside">{aside}</div>' if aside else ""
    sub_html = f'<p class="section-sub">{esc(sub)}</p>' if sub else ""
    st.markdown(
        f'<div class="section-head"><div><h2>{esc(title)}</h2>{sub_html}</div>'
        f'{aside_html}</div>',
        unsafe_allow_html=True,
    )


def card(inner_html: str, cls: str = "") -> None:
    st.markdown(f'<div class="card {esc(cls)}">{inner_html}</div>', unsafe_allow_html=True)


def empty(title: str, body: str) -> None:
    st.markdown(
        f'<div class="empty"><strong>{esc(title)}</strong><span>{esc(body)}</span></div>',
        unsafe_allow_html=True,
    )


def chip(text: str, tone: str = "") -> str:
    return f'<span class="chip {esc(tone)}">{esc(text)}</span>'


def chart(fig, height: int = 320, key: str | None = None) -> None:
    """Apply the shared Plotly theme and render without the mode bar."""
    fig.update_layout(
        height=height,
        font=dict(family=FONT, size=12, color="#334155"),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        hoverlabel=dict(bgcolor="#0B1220", font=dict(color="#F8FAFC", family=FONT)),
        legend=dict(orientation="h", yanchor="top", y=-0.38, x=0,
                    bgcolor="rgba(0,0,0,0)"),
        title=dict(font=dict(size=14, color=INK), x=0, xanchor="left"),
        margin=dict(l=8, r=8, t=44, b=92),
    )
    fig.update_xaxes(gridcolor=LINE, linecolor=LINE, zeroline=False, tickfont=dict(size=11))
    fig.update_yaxes(gridcolor=LINE, linecolor=LINE, zeroline=False, tickfont=dict(size=11))
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key=key)
