"""Visitor-only US equity total-return levels and exchange month-end checks."""
from csv import Error as CsvError, reader
from dataclasses import replace
from datetime import date
from functools import lru_cache
from io import StringIO
import re

import exchange_calendars as xcals
import numpy as np
import pandas as pd

CSV_COLUMNS = ('date','ticker','stock_total_return_level','sp500_total_return_level')
CSV_HEADER = ','.join(CSV_COLUMNS)
US_EXCHANGE_CALENDARS = {'NYSE':'XNYS','Nasdaq':'XNAS'}


@lru_cache(maxsize=12)
def exchange_calendar(name: str, first_year: int, last_year: int):
    return xcals.get_calendar(name,start=f'{first_year-1}-12-01',end=f'{last_year+1}-01-31')


def attach_visitor_prices(bundle, csv_bytes: bytes, ticker: str, *, security_exchange: str | None,
                          as_of: date, total_return_confirmed: bool, years: int=5):
    if not total_return_confirmed:
        raise ValueError('Confirma que ambas series son niveles en USD de retorno total bruto con reinversión de dividendos.')
    security_cal = US_EXCHANGE_CALENDARS.get(security_exchange)
    if security_cal is None:
        raise ValueError('No se ha verificado un calendario NYSE o Nasdaq para este ticker. El DCF manual sigue disponible.')
    if not 0 < len(csv_bytes) <= 1024*1024:
        raise ValueError('El CSV debe pesar 1 MB o menos y no puede estar vacío.')
    try:
        rows = reader(StringIO(csv_bytes.decode('utf-8-sig'),newline=''),strict=True)
        headers = tuple(c.strip().lower() for c in next(rows, ()))
        if len(headers)!=len(CSV_COLUMNS) or set(headers)!=set(CSV_COLUMNS):
            raise ValueError(f'Usa {CSV_HEADER}. El formato anterior con sp500_close no acredita reinversión de dividendos.')
        raw = []
        for r in rows:
            if len(r)!=len(headers):
                raise ValueError('Cada fila debe tener exactamente cuatro campos.')
            raw.append([v.strip() for v in r])
            if len(raw)>2000:
                raise ValueError('El archivo admite un máximo de 2.000 filas.')
    except (UnicodeError,CsvError) as exc:
        raise ValueError('CSV inválido: usa codificación UTF-8 y separador coma.') from exc
    if not 2<=len(raw):
        raise ValueError('Se necesitan al menos dos cierres mensuales consecutivos.')
    df = pd.DataFrame(raw,columns=headers)
    if not df['ticker'].str.upper().eq(ticker).all():
        raise ValueError(f'Todas las filas deben corresponder al ticker seleccionado ({ticker}).')
    if not df['date'].map(lambda s:bool(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',s))).all():
        raise ValueError('Usa fechas AAAA-MM-DD sin horas.')
    dates = pd.DatetimeIndex(pd.to_datetime(df['date'],format='%Y-%m-%d',errors='coerce'))
    if dates.hasnans or dates.has_duplicates or (dates < pd.Timestamp('1990-01-01')).any():
        raise ValueError('Usa sesiones únicas y válidas a partir de 1990.')
    month = dates.to_period('M')
    if (month >= pd.Period(as_of,freq='M')).any():
        raise ValueError('El archivo solo admite meses completos anteriores al mes de corte en Nueva York, no el mes abierto ni fechas futuras.')
    equ = exchange_calendar(security_cal, int(dates.min().year), int(dates.max().year))
    bench = exchange_calendar('XNYS', int(dates.min().year), int(dates.max().year))
    for cal in (equ,bench):
        sessions = cal.sessions_in_range(dates.min().to_period('M').start_time, dates.max().to_period('M').end_time.normalize())
        if not dates.isin(sessions).all():
            off = dates[~dates.isin(sessions)][0].date()
            raise ValueError(f'{off} no fue una sesión de negociación válida para ambos calendarios.')
    months = pd.period_range(month.min(),month.max(),freq='M')
    by_month = pd.Series(dates,index=month).groupby(level=0).max()
    for m in months:
        month_end = m.end_time.normalize()
        a = equ.date_to_session(month_end,direction='previous')
        b = bench.date_to_session(month_end,direction='previous')
        if a != b:
            raise ValueError(f'Los calendarios difieren en el cierre de {m}. No se mezclan fechas de retorno.')
        if by_month.get(m) != a:
            raise ValueError(f'Falta el cierre válido de {m}: {a.date()}. No se usa una sesión anterior ni se rellena el mes.')
    for col in CSV_COLUMNS[2:]:
        df[col] = pd.to_numeric(df[col],errors='coerce')
        if not (np.isfinite(df[col]) & (df[col]>0)).all():
            raise ValueError('Usa niveles positivos y finitos en USD, con punto decimal; no porcentajes de retorno ni precios sin ajustar.')
    px = df.set_index(dates).sort_index()[list(CSV_COLUMNS[2:])].loc[by_month.to_numpy()].tail(years*12+1)
    if len(px)<2:
        raise ValueError('Incluye al menos dos cierres mensuales consecutivos.')
    px.columns=[ticker,'S&P 500 retorno total']
    px.index=px.index.to_period('M')
    rets=px.pct_change(fill_method=None).iloc[1:]
    norm=(px/px.iloc[0])*100.0
    if not (np.isfinite(rets).all().all() and (rets > -1).all().all() and np.isfinite(norm).all().all()):
        raise ValueError('Los niveles provocan retornos no válidos. Revisa divisiones, ceros y formato numérico.')
    norm.index=norm.index.to_timestamp()
    return replace(bundle,stock_returns=rets.iloc[:,0].rename('stock_ret'),
                   market_returns=rets.iloc[:,1].rename('mkt_ret'),stock_prices_norm=norm,
                   status={**bundle.status,'Precios aportados por ti':f'{len(rets)} meses de retorno total declarado; cierres NYSE/Nasdaq comprobados.'})
