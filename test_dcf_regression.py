"""Deterministic monthly regression controls. No network or paid series."""
from dataclasses import replace
from math import nan

import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm

from data_loader import MarketBundle
from dcf_regression import align_macro, exact_finite_segments, fit_hac
from discount_models import (FF5_COLS, _get_historical_monthly_rf,
                             estimate_historical_erp, run_apt, run_capm, run_ff5)


def fixture():
    rng = np.random.default_rng(25)
    months = pd.period_range('2019-01',periods=60,freq='M')
    risk = pd.Series(.002,index=months,name='RF')
    factors = pd.DataFrame(rng.normal(0,.04,(60,5)),index=months,columns=FF5_COLS)
    innovations = rng.normal(0,.004,60)
    errors = np.convolve(innovations,[1,.65,.3],mode='full')[:60]
    stock = .001 + 1.35*factors['Mkt-RF'] + errors + risk
    mkt = factors['Mkt-RF'] + risk
    rng = np.random.default_rng(43)
    macro = pd.DataFrame(rng.normal(0,.02,(60,4)),index=months,
        columns=['CPI_Inflation_Change','Term_Spread_Chg','INDPRO_Growth','Credit_Spread_Chg'])
    return MarketBundle(stock,mkt,pd.DataFrame(),macro,None,factors.assign(RF=risk))


def test_rf_keeps_empty_months_and_no_current_constant_fallback():
    b = fixture()
    idx = b.stock_returns.index
    ff = b.ff5_factors.copy()
    missing = [idx[0],idx[15],idx[-1]]
    ff.loc[missing,'RF'] = nan
    rf,basis = _get_historical_monthly_rf(replace(b,ff5_factors=ff),idx)
    assert rf.loc[missing].isna().all() and 'realizado' in basis
    c = replace(b,ff5_factors=pd.DataFrame(),fred_gs10=pd.Series([.03,.07],index=idx[[0,3]]))
    rf,basis = _get_historical_monthly_rf(c,idx)
    assert rf.first_valid_index()==idx[2] and rf.last_valid_index()==idx[5]
    assert rf.loc[idx[[0,1,3,4,6]]].isna().all()
    assert rf.loc[idx[2]]==pytest.approx(1.03**(1/12)-1)
    assert _get_historical_monthly_rf(replace(c,fred_gs10=None),idx)[0].isna().all()
    assert estimate_historical_erp(replace(c,fred_gs10=None)) is None


def test_calendar_lag_excludes_later_observations_and_never_crosses_macro_holes():
    idx = pd.period_range('2022-01',periods=8,freq='M')
    raw = pd.DataFrame({'CPI':[100,101,103,108,800,810,820,830],
        'INDPRO':[100,100,110,99,500,510,520,530], 'T10Y2Y':range(8),'BAA10Y':range(8)},index=idx)
    lagged = align_macro(raw, idx[5])
    assert lagged.index.max()==idx[5]
    assert lagged.loc[idx[4],'CPI_Inflation_Change']==pytest.approx(103/101-101/100)
    assert lagged.loc[idx[5],'INDPRO_Growth']==pytest.approx(99/110-1)
    assert lagged.loc[idx[2],'Credit_Spread_Chg']==pytest.approx(.01)
    hole = align_macro(raw.drop(idx[1]),idx[6])
    assert pd.isna(hole.loc[idx[4],'CPI_Inflation_Change'])
    assert pd.isna(hole.loc[idx[4],'INDPRO_Growth'])


def test_hac_matches_statsmodels_reference_and_preserves_ols_coefficients():
    b = fixture(); market = b.ff5_factors[['Mkt-RF']]; y=b.stock_returns-b.ff5_factors['RF']
    robust,lags,condition = fit_hac(y,market,24)
    ref = sm.OLS(y,sm.add_constant(market)).fit()
    assert robust.params.to_numpy()==pytest.approx(ref.params.to_numpy())
    expected = sm.OLS(y,sm.add_constant(market)).fit(cov_type='HAC',cov_kwds={'maxlags':3,'use_correction':True},use_t=True)
    assert lags==3 and condition==pytest.approx(1.)
    assert robust.bse.to_numpy()==pytest.approx(expected.bse.to_numpy())
    assert robust.bse['Mkt-RF'] != pytest.approx(ref.bse['Mkt-RF'])
    capm = run_capm(b,.04,.05,.04,0.,80.,20.)
    assert capm.available and capm.hac_lags==3 and capm.sample_period==('2019-01','2023-12')
    assert capm.coeffs_table.iloc[0]['Beta']==pytest.approx(expected.params['Mkt-RF'])


def test_incomplete_duplicate_singular_and_nearly_collinear_regressions_are_rejected():
    b=fixture(); idx=b.stock_returns.index
    actual = pd.DataFrame({'v':np.arange(60.)},index=idx)
    w=[]
    assert len(exact_finite_segments(actual.drop(idx[34]),'CAPM',24,w))==34 and w
    with pytest.raises(ValueError,match='consecutivas'):
        exact_finite_segments(actual.iloc[:22],'CAPM',24,[])
    with pytest.raises(ValueError,match='únicos'):
        exact_finite_segments(pd.concat([actual,actual.iloc[:1]]),'CAPM',24,[])
    d=b.ff5_factors.assign(HML=b.ff5_factors['SMB'])
    x=run_ff5(replace(b,ff5_factors=d),.04,dict.fromkeys(FF5_COLS,.02),.04,0.,80.,20.)
    assert not x.available and 'redundantes' in x.error_message
    d=b.ff5_factors.assign(HML=b.ff5_factors['SMB']+b.ff5_factors['CMA'].shift(1,fill_value=0)*.00001)
    x=run_ff5(replace(b,ff5_factors=d),.04,dict.fromkeys(FF5_COLS,.02),.04,0.,80.,20.)
    assert not x.available and 'colinealidad' in x.error_message
    invalid = b.stock_returns.copy(); invalid.iloc[::12]=nan
    x=run_apt(replace(b,stock_returns=invalid),.04,{},.04,0.,80.,20.)
    assert not x.available and 'consecutivas' in x.error_message


def test_apt_and_ff5_both_return_hac_and_apt_primas_are_the_manual_inputs():
    b=fixture(); pref = {'CPI_Inflation_Change':-.02,'Credit_Spread_Chg':-.03}
    apt=run_apt(b,.04,pref,.04,0.,80.,20.)
    assert apt.available and apt.hac_lags==3 and apt.n_obs==60
    t=apt.coeffs_table.set_index('Factor')
    assert t.loc['Cambio de la inflación mensual','Prima_Anual']==pytest.approx(-.02)
    assert apt.ke==pytest.approx(.04+t['Contribucion_Ke'].sum())
    assert any('manuales' in a for a in apt.warnings)
    ff=run_ff5(b,.04,dict.fromkeys(FF5_COLS,.02),.04,0.,80.,20.)
    assert ff.available and ff.hac_lags==3 and ff.r_squared>.9
