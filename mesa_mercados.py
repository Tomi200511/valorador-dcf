"""Widgets y datos públicos de la Mesa. No se usan en el valorador."""
from __future__ import annotations

from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from io import StringIO
import math
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

import requests
import streamlit as st

from market_quotes import _embed

_FRED_DATA = 'https://fred.stlouisfed.org/graph/fredgraph.csv'
_FRED_SOURCE = 'https://fred.stlouisfed.org/categories/115'
_TREASURY_DATA = 'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml'
_TREASURY_SOURCE = 'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve_rate_value'
_TENORS = (
    ('1 m', 'DGS1MO', 'BC_1MONTH'), ('3 m', 'DGS3MO', 'BC_3MONTH'), ('6 m', 'DGS6MO', 'BC_6MONTH'),
    ('1 a', 'DGS1', 'BC_1YEAR'), ('2 a', 'DGS2', 'BC_2YEAR'), ('3 a', 'DGS3', 'BC_3YEAR'),
    ('5 a', 'DGS5', 'BC_5YEAR'), ('7 a', 'DGS7', 'BC_7YEAR'), ('10 a', 'DGS10', 'BC_10YEAR'),
    ('20 a', 'DGS20', 'BC_20YEAR'), ('30 a', 'DGS30', 'BC_30YEAR'),
)
_FEEDS = (
    ('BCE', 'https://www.ecb.europa.eu/rss/press.html', 'https://www.ecb.europa.eu/home/html/rss.en.html', 'www.ecb.europa.eu'),
    ('Reserva Federal', 'https://www.federalreserve.gov/feeds/press_monetary.xml', 'https://www.federalreserve.gov/newsevents/pressreleases.htm', 'www.federalreserve.gov'),
)
_SECTIONS = {
    'indices': ('Índices', 'Benchmarks de Europa, Estados Unidos y Asia. Donde se indica, el CFD es una referencia, no el índice al contado.', (
        ('IBEX 35', 'BME:IBC', 'Índice de la bolsa española. El dato del widget puede llevar retraso.'),
        ('Euro Stoxx 50', 'STOXX:SX5E', 'Índice de la zona euro en puntos.'),
        ('S&P 500 (CFD)', 'FOREXCOM:SPXUSD', 'Referencia CFD de FOREX.com, no el índice al contado.'),
        ('Nasdaq 100', 'FRED:NDQ100', 'Cierres diarios del índice en puntos, vía FRED.'),
        ('Dow Jones (CFD)', 'BLACKBULL:US30', 'Referencia CFD de BlackBull, no el índice al contado.'),
        ('Nikkei 225', 'FRED:NIKKEI225', 'Cierres diarios del índice en puntos, vía FRED.'),
    )),
    'bonos': ('Bonos', 'Separa el rendimiento (%) de los bonos del precio de los fondos que invierten en ellos.', (
        ('EE. UU. · 10 años', 'FRED:DGS10', 'Rendimiento de referencia a 10 años en %, frecuencia diaria.'),
        ('España · 10 años', 'FRED:IRLTLT01ESM156N', 'Rendimiento de referencia a 10 años en %, frecuencia mensual. OCDE vía FRED.'),
        ('ETF TLT', 'NASDAQ:TLT', 'Precio en USD de un ETF de deuda del Tesoro a más de 20 años. No es la TIR de un bono.'),
    )),
    'materias': ('Materias primas', 'Referencias para seguir el oro y el petróleo. No son precios de entrega física.', (
        ('Oro', 'TVC:GOLD', 'Referencia del oro en USD.'),
        ('Petróleo WTI', 'TVC:USOIL', 'Referencia CFD del WTI en USD.'),
        ('Petróleo Brent', 'TVC:UKOIL', 'Referencia CFD del Brent en USD.'),
    )),
    'monetario': ('Mercado monetario', 'Tipos a corto plazo de EE. UU. y la zona euro (%). Son series publicadas, no cotizaciones en tiempo real.', (
        ('SOFR', 'FRED:SOFR', 'Tipo de financiación garantizada a un día. Diario, Fed de Nueva York vía FRED.'),
        ('Letras a 3 meses', 'FRED:DTB3', 'Rendimiento de las letras del Tesoro en el mercado secundario a 3 meses, base de descuento. Diario, vía FRED.'),
        ('IORB', 'FRED:IORB', 'Tipo de interés que la Reserva Federal paga sobre saldos de reserva elegibles. Diario, vía FRED.'),
        ('€STR', 'ECONOMICS:EUESTR', 'Tipo de financiación mayorista en euros a un día, sin garantía. Diario, publicado por el BCE.'),
    )),
    'divisas': ('Divisas', 'Principales cruces de referencia. La disponibilidad y el retraso dependen del proveedor.', (
        ('EUR/USD', 'OANDA:EURUSD', 'Dólares de EE. UU. por euro.'),
        ('USD/JPY', 'OANDA:USDJPY', 'Yenes japoneses por dólar de EE. UU.'),
    )),
    'macro': ('Contexto y macro', 'Evolución de tipos, inflación y actividad. Las series se publican con su propia frecuencia y pueden revisarse.', (
        ('Tipo efectivo de la Fed', 'FRED:FEDFUNDS', 'Media mensual en %. No es el rango objetivo del FOMC.'),
        ('Tipo de la zona euro', 'ECONOMICS:EUINTR', 'Tipo de las operaciones principales de financiación del BCE, %, según el calendario de decisiones.'),
        ('Inflación EE. UU. · interanual', 'ECONOMICS:USIRYY', 'Variación interanual del IPC (%) publicada mensualmente. No es el nivel del índice.'),
        ('PIB real EE. UU. · interanual', 'ECONOMICS:USGDPYY', 'Variación interanual del PIB real (%), trimestral. No es el crecimiento trimestral anualizado.'),
        ('Inflación zona euro · interanual', 'ECONOMICS:EUIRYY', 'Variación interanual del índice armonizado de precios de consumo (%), mensual.'),
        ('PIB real zona euro · interanual', 'ECONOMICS:EUGDPYY', 'Variación interanual del PIB real (%), trimestral.'),
    )),
}


def _get(url, params=None, limit=500_000):
    with requests.get(url, params=params, headers={'Accept': '*/*', 'User-Agent': 'Valorador-DCF/1.0'},
                      timeout=(2.5, 4), stream=True) as r:
        r.raise_for_status()
        if urlsplit(r.url).hostname != urlsplit(url).hostname:
            raise ValueError('Unexpected source redirect')
        buf = bytearray()
        for chunk in r.iter_content(chunk_size=8192):
            buf.extend(chunk)
            if len(buf) > limit:
                raise ValueError('Source response exceeds the size limit')
        return bytes(buf)


def _xml(raw):
    if b'<!doctype' in raw.lower() or b'<!entity' in raw.lower():
        raise ValueError('Untrusted XML structure')
    return ET.fromstring(raw)


def _complete(day, values, until):
    try:
        date = datetime.strptime(day, '%Y-%m-%d').date()
        if date > until or len(values) != len(_TENORS):
            return None
        vals = [float(x) for x in values]
    except (ValueError, TypeError):
        return None
    return (day, vals) if all(math.isfinite(x) and -20 < x < 30 for x in vals) else None


def _fred_rows(raw, until):
    out = []
    for row in csv.DictReader(StringIO(raw.decode('utf-8-sig'))):
        day = row.get('observation_date') or row.get('DATE') or ''
        x = _complete(day, [row.get(t[1]) for t in _TENORS], until)
        if x:
            out.append(x)
    return out


def _treasury_rows(raw, until):
    out = []
    for p in _xml(raw).iterfind('.//{*}properties'):
        day = (p.findtext('{*}NEW_DATE') or '')[:10]
        x = _complete(day, [p.findtext('{*}' + t[2]) for t in _TENORS], until)
        if x:
            out.append(x)
    return out


def _press_entries(raw, publisher, allowed_host, now):
    out = []
    for item in _xml(raw).iterfind('.//item'):
        title = ' '.join((item.findtext('title') or '').split())[:240]
        href = (item.findtext('link') or '').strip()
        try:
            link = urlsplit(href)
        except ValueError:
            continue
        if not title or link.scheme != 'https' or link.netloc != allowed_host or not link.path.lstrip('/').startswith(('press/', 'newsevents/pressreleases/')):
            continue
        if publisher == 'BCE' and not any(k in title.lower() for k in ('monetary policy', 'governing council', 'inflation', 'wage tracker', 'economic bulletin', 'economic outlook', 'projections')):
            continue
        try:
            released = parsedate_to_datetime(item.findtext('pubDate') or '')
            if not released.tzinfo or released > now:
                continue
        except (ValueError, TypeError, OverflowError):
            continue
        clean = link._replace(path='/' + link.path.lstrip('/'), fragment='').geturl()
        out.append({'title': title, 'href': clean, 'stamp': released.astimezone(timezone.utc).isoformat(), 'publisher': publisher})
    return sorted(out, key=lambda x: x['stamp'], reverse=True)[:4]


@st.cache_data(ttl=1200, show_spinner=False, max_entries=2)
def public_macro_snapshot(today_iso: str) -> dict:
    """Independent cache, public data only. A complete curve always uses one provider per chart."""
    now = datetime.now(timezone.utc)
    day = datetime.fromisoformat(today_iso).date()
    prior = day.replace(day=1) - timedelta(days=1)
    jobs = {
        'fred': lambda: _fred_rows(_get(_FRED_DATA, {'id': ','.join(x[1] for x in _TENORS),
                                                    'cosd': (day - timedelta(days=60)).isoformat()}), day),
    }
    for d in (day, prior):
        month = d.strftime('%Y%m')
        jobs['treasury-' + month] = lambda m=month: _treasury_rows(_get(_TREASURY_DATA, {
            'data': 'daily_treasury_yield_curve', 'field_tdr_date_value_month': m}), day)
    for publisher, url, _, host in _FEEDS:
        jobs[publisher] = lambda n=publisher, u=url, h=host: _press_entries(_get(u, limit=600_000), n, h, now)

    def run(fn):
        try:
            return fn()
        except (requests.RequestException, ET.ParseError, UnicodeError, ValueError, csv.Error):
            return []

    with ThreadPoolExecutor(max_workers=len(jobs)) as executor:
        result = dict(zip(jobs, executor.map(run, jobs.values()), strict=True))
    candidates = []
    treasury = [x for key, rows in result.items() if key.startswith('treasury-') for x in rows]
    for key, url, label, rows in [('fred', _FRED_SOURCE, 'Reserva Federal (H.15) vía FRED', result['fred']),
                                  ('treasury', _TREASURY_SOURCE, 'Departamento del Tesoro de EE. UU.', treasury)]:
        ordered = sorted(dict(rows).items(), reverse=True)
        if ordered:
            candidates.append((ordered[0][0], key == 'fred', ordered, url, label))
    if candidates:
        _, _, observations, href, label = max(candidates, key=lambda x: x[:2])
    else:
        observations, href, label = [], _TREASURY_SOURCE, 'Departamento del Tesoro de EE. UU.'
    news = {name: {'page': page, 'items': result[name]} for name, _, page, _ in _FEEDS}
    return {'tenors': [x[0] for x in _TENORS], 'curve': observations[:43], 'source': label,
            'source_url': href, 'news': news}


def _chart(symbol, name, section):
    settings = {'symbols': [[symbol + '|1D']], 'width': '100%', 'height': '100%', 'locale': 'es',
                'colorTheme': 'light', 'autosize': True, 'showVolume': False, 'showMA': False,
                'chartOnly': False, 'dateRanges': ['12m|1D', '60m|1W', 'all|1M']}
    if section not in ('macro', 'monetario') and not symbol.startswith('FRED:'):
        settings['dateRanges'].insert(0, '1m|30')
    target = 'https://www.tradingview.com/symbols/' + symbol.replace(':', '-') + '/'
    markup = _embed('symbol-overview', settings, name, target)
    return 'data:text/html;base64,' + b64encode(markup.encode()).decode()


@st.cache_data(show_spinner=False, max_entries=1)
def section_widgets():
    return {key: {'title': title, 'intro': intro, 'charts': [
        {'name': name, 'note': note, 'frame': _chart(symbol, name, key)} for name, symbol, note in charts]}
            for key, (title, intro, charts) in _SECTIONS.items()}


def macro_today():
    return datetime.now(ZoneInfo('America/New_York')).date().isoformat()
