import numpy as np
import pandas as pd
import pytest

from assets import drivers


def _panel(n_cities=12, years=range(2015, 2026), beta=-0.3, noise=0.01, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for c in range(n_cities):
        country = f"C{c % 6}"
        level = rng.normal()
        for y in years:
            fuel = np.log(1.2 + 0.1 * rng.normal())
            rows.append({
                "city": f"city{c}", "country": country, "year": y,
                "log_fuel_real": fuel,
                "log_gdp_per_capita_real": rng.normal(),
                "log_cars_per_1000": rng.normal(),
                "log_population": rng.normal(),
                "log_index": level + beta * fuel + noise * rng.normal(),
            })
    return pd.DataFrame(rows)


def test_r2_adj_matches_formula():
    df = _panel()
    y, X = drivers._design(df, ["log_fuel_real"], year_fe=False)
    n, g = len(df), df["city"].nunique()
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    ssr = float(((y - X @ beta) ** 2).sum())
    expected = 1 - (ssr / (n - g - 1)) / (float(y @ y) / (n - g))
    assert drivers.r2_adj_within(y, X, g) == pytest.approx(expected)
    y0, X0 = drivers._design(df, [], year_fe=False)
    assert drivers.r2_adj_within(y0, X0, g) == pytest.approx(0.0)


def test_year_fe_adds_dummies():
    df = _panel()
    _, X = drivers._design(df, ["log_fuel_real"], year_fe=True)
    assert X.shape[1] == 1 + df["year"].nunique() - 1


def test_permutation_stays_within_city():
    df = _panel()
    rng = np.random.default_rng(1)
    vals = df["log_fuel_real"].to_numpy()
    for city, grp in df.groupby("city"):
        idx = grp.index.to_numpy()
        assert sorted(vals[rng.permutation(idx)]) == sorted(grp["log_fuel_real"])
    a = drivers.permutation_gains(df, "log_fuel_real", False, 50, 42)
    b = drivers.permutation_gains(df, "log_fuel_real", False, 50, 42)
    np.testing.assert_array_equal(a, b)


def test_strong_block_passes_and_noise_does_not():
    df = _panel()
    rows = pd.DataFrame(drivers.block_tests(df, "v", n_perm=200, n_boot=199, seed=42))
    main = rows.loc[rows["mo_hinh"] == "M-chinh"].set_index("khoi")
    assert main.loc["gia_nhien_lieu", "ket_luan"] == "giai_thich_duoc"
    assert main.loc["gia_nhien_lieu", "he_so"] == pytest.approx(-0.3, abs=0.05)
    assert main.loc["kinh_te", "ket_luan"] == "khong_du_chac"


def test_wild_bootstrap_coverage():
    hits = 0
    for s in range(40):
        df = _panel(seed=s)
        y, X = drivers._design(df, ["log_fuel_real"], year_fe=False)
        _, _, lo, hi = drivers.cluster_inference(y, X, df["country"].to_numpy(), 199, 42)
        hits += lo[0] < -0.3 < hi[0]
    assert hits / 40 >= 0.85


def test_minimum_sample_rule():
    df = _panel(n_cities=8)
    rows = pd.DataFrame(drivers.block_tests(df, "v", n_perm=10, n_boot=9, seed=42))
    assert set(rows["ket_luan"]) == {"khong_du_du_lieu"}
    assert rows["muc_tang"].isna().all()


def test_cluster_inference_one_regressor_cr1():
    df = _panel()
    y, X = drivers._design(df, ["log_fuel_real"], year_fe=False)
    cl = df["country"].to_numpy()
    beta, se, _, _ = drivers.cluster_inference(y, X, cl, 99, 42)
    r = y - X[:, 0] * beta[0]
    G, n = len(set(cl)), len(y)
    meat = sum((X[cl == g, 0] @ r[cl == g]) ** 2 for g in set(cl))
    expected = np.sqrt(G / (G - 1) * (n - 1) / (n - 1) * meat) / (X[:, 0] @ X[:, 0])
    assert se[0] == pytest.approx(expected)


def test_variance_decomposition_shares_sum_to_one():
    rng = np.random.default_rng(3)
    rows = []
    for c in range(3):
        shock = {y: rng.normal(scale=0.1) for y in range(2015, 2024)}
        for s in range(6):
            a = rng.normal(scale=1.0)
            for y in range(2015, 2024):
                rows.append({"city": f"c{c}", "series_id": f"{c}-{s}", "location_id": s, "year": y,
                             "log_aadt": 8 + a + shock[y] + rng.normal(scale=0.01)})
    out = drivers.variance_decomposition(pd.DataFrame(rows), "v")
    shares = out[["ty_le_giua_tram", "ty_le_thanh_pho_nam", "ty_le_con_lai"]].sum(axis=1)
    np.testing.assert_allclose(shares, 1.0, atol=1e-5)
    total = out.loc[(out["city"] == "tat_ca") & (out["mau"] == "tat_ca")].iloc[0]
    assert total["ty_le_giua_tram"] > total["ty_le_thanh_pho_nam"] > total["ty_le_con_lai"]
