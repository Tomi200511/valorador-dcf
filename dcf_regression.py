"""Calendar-safe monthly model alignment and inference."""
from math import floor

import numpy as np
import pandas as pd
import statsmodels.api as sm


MACRO_LAG = {'CPI_Inflation_Change': 2, 'INDPRO_Growth': 2,
             'Term_Spread_Chg': 1, 'Credit_Spread_Chg': 1}


def align_macro(raw: pd.DataFrame, last_completed: pd.Period) -> pd.DataFrame:
    """Use older observation months only; not a verified real-time vintage.

    A CPI or IP observation for January is generally released in February, so
    cannot be a January regressor. The two-month lag is a conservative rule,
    not proof of specific releases or the vintage available on each date.
    """
    if raw.empty:
        return pd.DataFrame()
    raw = raw.sort_index().replace([np.inf, -np.inf], np.nan)
    idx = pd.period_range(raw.index.min(), last_completed, freq='M')
    raw = raw.reindex(idx)
    out = pd.DataFrame(index=idx)
    out['CPI_Inflation_Change'] = raw['CPI'].where(raw['CPI'] > 0).pct_change(fill_method=None).diff()
    out['INDPRO_Growth'] = raw['INDPRO'].where(raw['INDPRO'] > 0).pct_change(fill_method=None)
    out['Term_Spread_Chg'] = raw['T10Y2Y'].diff()/100.0
    out['Credit_Spread_Chg'] = raw['BAA10Y'].diff()/100.0
    for key, lag in MACRO_LAG.items():
        out[key] = out[key].shift(lag)
    return out.dropna(how='all')


def exact_finite_segments(data: pd.DataFrame, name: str, minimum: int, warnings: list[str]) -> pd.DataFrame:
    clean = data.replace([np.inf,-np.inf],np.nan).dropna().sort_index()
    if clean.index.has_duplicates or not isinstance(clean.index, pd.PeriodIndex) or clean.index.freqstr != 'M':
        raise ValueError(f'{name}: se necesitan meses únicos de calendario.')
    if len(clean):
        split = clean.groupby(np.r_[True, np.diff(clean.index.asi8) != 1].cumsum())
        _, chosen = max(split, key=lambda item: (len(item[1]), item[1].index[-1]))
    else:
        chosen = clean
    if len(chosen) < minimum:
        raise ValueError(f'Observaciones consecutivas insuficientes para {name} ({len(chosen)} meses; mínimo {minimum}). No se rellenan huecos.')
    if len(chosen) < len(clean):
        warnings.append(f'Se usa el mayor tramo consecutivo ({len(chosen)} de {len(clean)} meses completos) para que los rezagos HAC sean meses reales.')
    return chosen.copy()


def fit_hac(y: pd.Series, factors: pd.DataFrame, minimum: int):
    """OLS estimates, with HAC Bartlett/Newey-West inference for monthly residuals."""
    n,k = factors.shape
    if n < max(minimum,5*(k+1)):
        raise ValueError(f'Muestra insuficiente ({n} meses para {k} factores).')
    if y.nunique() <= 1 or not np.isfinite(y.std(ddof=0)) or y.std(ddof=0) <= 1e-12:
        raise ValueError('El retorno excedente no tiene variación suficiente.')
    std = factors.std(ddof=0)
    if (std <= 1e-12).any() or not np.isfinite(std).all():
        raise ValueError('Hay factores sin variación suficiente; no se estiman coeficientes redundantes.')
    scaled = (factors-factors.mean())/std
    for_rank = sm.add_constant(scaled,has_constant='add').to_numpy()
    sing = np.linalg.svd(for_rank, compute_uv=False)
    if np.linalg.matrix_rank(for_rank) != k+1:
        raise ValueError('Factores redundantes: la regresión no se puede identificar.')
    condition = float(sing[0]/sing[-1])
    if condition >= 100:
        raise ValueError('Factores casi redundantes: colinealidad grave (índice de condición ≥ 100).')
    x = sm.add_constant(factors,has_constant='add')
    lags = max(1,min(n-2,floor(4*(n/100)**(2/9))))
    result = sm.OLS(y,x,missing='raise').fit(cov_type='HAC',cov_kwds={'maxlags':lags,'use_correction':True},use_t=True)
    return result,lags,condition
