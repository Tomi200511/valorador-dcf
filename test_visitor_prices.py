"""Validate like-for-like return levels and real exchange month ends."""
from datetime import date

import numpy as np
import pandas as pd
import pytest

from data_loader import MarketBundle
from visitor_prices import CSV_HEADER, attach_visitor_prices, exchange_calendar

CUT = date(2024,5,10)
VALID = ('2024-02-29,AAPL,100,200','2024-03-28,AAPL,105,202','2024-04-30,AAPL,98,198')


def import_prices(rows=VALID, header=CSV_HEADER, **kwargs):
    opts = dict(security_exchange='Nasdaq',as_of=CUT,total_return_confirmed=True)
    e=pd.Series(dtype=float)
    bundle=MarketBundle(e,e,pd.DataFrame(),pd.DataFrame(),None,pd.DataFrame())
    return attach_visitor_prices(bundle, ('\n'.join([header,*rows])+'\n').encode(), 'AAPL', **{**opts,**kwargs})


def test_uses_last_session_not_calendar_day_or_previous_row_and_does_not_compare_level_scales():
    out=import_prices((VALID[2],VALID[1],'2024-03-27,AAPL,10000,10000',VALID[0]))
    assert list(out.stock_returns.index.astype(str))==['2024-03','2024-04']
    assert out.stock_returns.to_numpy()==pytest.approx([.05,98/105-1])
    assert out.market_returns.to_numpy()==pytest.approx([.01,198/202-1])
    assert out.stock_prices_norm.iloc[0].tolist()==[100.,100.]
    assert out.stock_prices_norm.iloc[-1].tolist()==pytest.approx([98.,99.])
    assert 'retorno total declarado' in out.status['Precios aportados por ti']


def test_nyse_and_nasdaq_early_close_and_unscheduled_holiday():
    for ex in ('XNYS','XNAS'):
        cal=exchange_calendar(ex,2024,2025)
        assert cal.is_session('2024-11-29')  # Shortened but real session.
        assert not cal.is_session('2024-03-29')  # Good Friday.
        assert not cal.is_session('2025-01-09')  # Unscheduled mourning closure.
    got=import_prices(('2024-10-31,AAPL,100,200','2024-11-29,AAPL,101,201'),as_of=date(2024,12,1),security_exchange='NYSE')
    assert got.stock_returns.iloc[0]==pytest.approx(.01)


@pytest.mark.parametrize('rows,match',[
    ((VALID[0], '2024-03-29,AAPL,105,202', VALID[2]),'no fue una sesión'),
    ((VALID[0], '2024-03-30,AAPL,105,202', VALID[2]),'no fue una sesión'),
    ((VALID[0], '2024-03-27,AAPL,105,202', VALID[2]),'2024-03-28'),
    ((VALID[0], VALID[2]),'2024-03-28'),
    ((VALID[0], VALID[0]),'únicas y válidas'),
    ((VALID[0], VALID[1], VALID[2], '2024-05-01,AAPL,102,199'),'mes abierto'),
    ((VALID[0], '2024-3-28,AAPL,103,202'),'AAAA-MM-DD'),
    ((VALID[0], '2024-04-30,MSFT,99,198'),'ticker'),
    ((VALID[0], '2024-03-28,AAPL,-100,200'),'positivos'),
    ((VALID[0], '2024-03-28,AAPL,103,inf'),'finitos'),
    ((VALID[0], '2024-03-28,AAPL,103,202,EXTRA'),'cuatro campos'),
])
def test_bad_sessions_data_and_nonconsecutive_input_never_flow_into_models(rows,match):
    with pytest.raises(ValueError,match=match): import_prices(rows)


def test_old_prices_mismatched_index_and_unknown_exchange_fail_closed():
    with pytest.raises(ValueError,match='formato anterior'):
        import_prices(header='date,ticker,stock_adjusted_close,sp500_close')
    with pytest.raises(ValueError,match='Confirma'):
        import_prices(total_return_confirmed=False)
    with pytest.raises(ValueError,match='No se ha verificado'):
        import_prices(security_exchange=None)
