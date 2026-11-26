import numpy as np
import pandas as pd


def derive_fuel(table):
    """Nominal EUR/l and real EUR/l at 2015 prices from national-quote prices, fx and HICP.

    Expects (city, year) index and columns petrol_price, diesel_price, price_currency
    (currency of the quote), fx_per_eur (national currency per EUR, 1 in the euro area)
    and hicp (2015 = 100). Real price = national price / (hicp / 100) / fx of 2015.
    """
    table = table.copy()
    for column in ('petrol_price', 'diesel_price', 'price_currency', 'fx_per_eur', 'hicp'):
        if column not in table:
            table[column] = np.nan
    fx = pd.to_numeric(table['fx_per_eur'], errors='coerce')
    hicp = pd.to_numeric(table['hicp'], errors='coerce')
    quoted_eur = table['price_currency'].eq('EUR')
    fx_2015 = fx.xs(2015, level='year') if 2015 in table.index.get_level_values('year') else pd.Series(dtype=float)
    fx_base = table.index.get_level_values('city').map(fx_2015).astype(float)
    for fuel in ('petrol', 'diesel'):
        price = pd.to_numeric(table[f'{fuel}_price'], errors='coerce')
        eur = price.where(quoted_eur, price / fx)
        national = price.where(~quoted_eur, price * fx)
        table[f'fuel_{fuel}_eur_l'] = eur.round(4)
        table[f'fuel_{fuel}_real'] = (national / (hicp / 100) / fx_base).round(4)
    return table.drop(columns=['petrol_price', 'diesel_price', 'price_currency', 'fx_per_eur', 'hicp'])
