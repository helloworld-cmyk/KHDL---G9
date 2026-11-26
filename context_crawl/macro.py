"""Derived macroeconomic indicators for city_year_context.csv (D4, D5).

Runs immediately before ``derive_fuel`` inside ``context_crawl/build.py`` so
``fx_per_eur`` and ``hicp`` are still present on the merged (city, year) table.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


INTERMEDIATE_COLUMNS = ("gdp_eur_hab_nominal", "gdp_gbp_m", "gdp_gbp_hab_nominal")


def derive_macro(table: pd.DataFrame) -> pd.DataFrame:
    """Compute real GDP per capita (2015 EUR), UK GDP in MEUR, and same-scope cars_per_1000."""
    table = table.copy()
    for column in (
        *INTERMEDIATE_COLUMNS,
        "gdp_meur",
        "gdp_per_capita_real",
        "cars_stock",
        "cars_per_1000",
        "population",
        "fx_per_eur",
        "hicp",
    ):
        if column not in table:
            table[column] = np.nan

    fx = pd.to_numeric(table["fx_per_eur"], errors="coerce")
    hicp = pd.to_numeric(table["hicp"], errors="coerce")
    fx_2015 = (
        fx.xs(2015, level="year")
        if 2015 in table.index.get_level_values("year")
        else pd.Series(dtype=float)
    )
    fx_base = table.index.get_level_values("city").map(fx_2015).astype(float)

    # Convert UK GDP from GBP million to EUR million using annual average FX.
    gdp_gbp_m = pd.to_numeric(table["gdp_gbp_m"], errors="coerce")
    gdp_meur_cur = pd.to_numeric(table["gdp_meur"], errors="coerce")
    uk_meur = gdp_gbp_m / fx.where(fx > 0)
    table["gdp_meur"] = gdp_meur_cur.combine_first(uk_meur).round(2)

    # Deflate per-capita GDP to constant 2015 EUR using national HICP and 2015 FX
    # (same deflation convention as fuel.py so nominal currency changes stay separated).
    eur_hab = pd.to_numeric(table["gdp_eur_hab_nominal"], errors="coerce")
    gbp_hab = pd.to_numeric(table["gdp_gbp_hab_nominal"], errors="coerce")
    hicp_pos = hicp.where(hicp > 0)
    fx_base_pos = fx_base.where(fx_base > 0)

    real_from_eur = (eur_hab * fx) / (hicp_pos / 100.0) / fx_base_pos
    real_from_gbp = gbp_hab / (hicp_pos / 100.0) / fx_base_pos
    gdp_real_cur = pd.to_numeric(table["gdp_per_capita_real"], errors="coerce")
    table["gdp_per_capita_real"] = (
        gdp_real_cur.combine_first(real_from_eur).combine_first(real_from_gbp).round(2)
    )

    # Derive cars_per_1000 only when both stock and population share the same boundary scope.
    cars_stock = pd.to_numeric(table["cars_stock"], errors="coerce")
    pop = pd.to_numeric(table["population"], errors="coerce")
    v_scope = (
        table["vehicles_scope"]
        if "vehicles_scope" in table
        else pd.Series("", index=table.index, dtype=object)
    )
    p_scope = (
        table["pop_scope"]
        if "pop_scope" in table
        else pd.Series("", index=table.index, dtype=object)
    )
    v_scope = v_scope.fillna("").astype(str).str.strip()
    p_scope = p_scope.fillna("").astype(str).str.strip()
    same_scope = (v_scope != "") & (v_scope == p_scope)
    derived_rate = ((cars_stock / pop.where(pop > 0)) * 1000.0).where(same_scope)
    rate_cur = pd.to_numeric(table["cars_per_1000"], errors="coerce")
    table["cars_per_1000"] = rate_cur.combine_first(derived_rate).round(2)

    return table.drop(columns=list(INTERMEDIATE_COLUMNS))
