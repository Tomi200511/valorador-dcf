"""CSV pricing stays in the visitor session, never in shared caches."""
from dataclasses import replace
from io import BytesIO

import numpy as np
import pandas as pd

CSV_COLUMNS = {'date','ticker','stock_adjusted_close','sp500_close'}


def attach_visitor_prices(bundle, csv_bytes: bytes, ticker: str, years: int=5):
    if not 0 < len(csv_bytes) <= 1024*1024:
        raise ValueError('El CSV debe pesar menos de 1 MB y no puede estar vacío.')
    df=pd.read_csv(BytesIO(csv_bytes),encoding='utf-8-sig',dtype=str)
    df.columns=pd.Index(str(c).strip().lower() for c in df.columns)
    if set(df.columns)!=CSV_COLUMNS or len(df.columns)!=len(CSV_COLUMNS) or not 2<=len(df)<=2000:
        raise ValueError('Usa las columnas date, ticker, stock_adjusted_close, sp500_close (2 a 2.000 filas).')
    if df['ticker'].isna().any() or not df['ticker'].str.strip().str.upper().eq(ticker).all():
        raise ValueError(f'Todas las filas deben corresponder al ticker seleccionado ({ticker}).')
    dates=pd.to_datetime(df['date'],format='%Y-%m-%d',errors='coerce')
    if dates.isna().any() or dates.duplicated().any() or (dates>pd.Timestamp.now(tz='UTC').tz_localize(None).normalize()).any():
        raise ValueError('Las fechas deben ser únicas, en formato AAAA-MM-DD y no futuras.')
    for c in ('stock_adjusted_close','sp500_close'):
        df[c]=pd.to_numeric(df[c],errors='coerce')
        if not (np.isfinite(df[c]) & (df[c]>0)).all():
            raise ValueError('Los cierres deben ser números positivos, en USD, con punto decimal.')
    px=df.set_index(dates).sort_index()[['stock_adjusted_close','sp500_close']]
    px.columns=[ticker,'S&P 500']
    px.index=px.index.to_period('M')
    px=px.groupby(level=0).last().tail(years*12+1)
    if len(px)<2 or not (np.diff(px.index.asi8)==1).all():
        raise ValueError('Incluye cierres de meses consecutivos. No se rellenan huecos en el histórico.')
    rets=px.pct_change(fill_method=None).dropna()
    norm=(px/px.iloc[0])*100.0
    norm.index=norm.index.to_timestamp()
    return replace(bundle,stock_returns=rets[ticker].rename('stock_ret'),
                   market_returns=rets['S&P 500'].rename('mkt_ret'),stock_prices_norm=norm,
                   status={**bundle.status,'Precios aportados por ti':f'{len(rets)} meses de retornos en el CSV'})
