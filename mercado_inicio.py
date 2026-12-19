"""Portada informativa. Las cifras y los titulares se muestran en widgets externos."""
from __future__ import annotations

from html import escape
import json
from urllib.parse import urlencode

import streamlit as st

from market_quotes import _isolated

_MARKETS = 'https://www.tradingview.com/markets/'
_NEWS = 'https://www.tradingview.com/news-flow/'
_EMBED_ORIGIN = 'https://s3.tradingview.com/external-embedding/'
_NEWS_MODULE = 'https://widgets.tradingview-widget.com/w/en/tv-news-feed.js'
_LEGACY_CSP = ('script-src https://s3.tradingview.com; '
               'frame-src https://www.tradingview-widget.com https://s3.tradingview.com; '
               'connect-src https://s3.tradingview.com')
_NEWS_CSP = ('script-src https://widgets.tradingview-widget.com; '
            'frame-src https://widgets.tradingview-widget.com; '
            'img-src https://s3-symbol-logo.tradingview.com data:; '
            'connect-src https://widgets.tradingview-widget.com https://news-mediator.tradingview.com')
_INDEXES = (
    ('S&P 500', 'Referencia CFD · FOREX.com', 'FOREXCOM:SPXUSD'),
    ('Nasdaq 100', 'Cierre diario · FRED', 'FRED:NDQ100'),
    ('Dow Jones', 'Referencia CFD · BlackBull', 'BLACKBULL:US30'),
    ('Euro Stoxx 50', 'Índice · STOXX', 'STOXX:SX5E'),
    ('Nikkei 225', 'Cierre diario · FRED', 'FRED:NIKKEI225'),
)
_EQUITIES = ('NASDAQ:AAPL', 'NASDAQ:NVDA', 'NASDAQ:TSLA', 'NASDAQ:MSFT', 'NASDAQ:AMZN', 'NASDAQ:GOOGL')
_BASE = {'width': '100%', 'height': '100%', 'locale': 'es', 'colorTheme': 'light'}

_HERO = '''<style>
 .market-hero{position:relative;display:grid;align-items:center;margin:.12rem 0 .26rem;padding:clamp(.82rem,2.4vw,1.42rem) clamp(1rem,3vw,1.85rem);
  border-radius:5px;border:1px solid #20384e;background:#142a41;color:#f9fbff;font-family:system-ui,sans-serif;}
.market-hero .market-copy{max-width:66rem;}
.market-hero .market-label{color:#bccdde;font-size:.69rem;font-weight:730;letter-spacing:.12em;text-transform:uppercase;margin:0 0 .27rem}
.market-hero h1{font-size:clamp(1.55rem,3vw,2.42rem);font-weight:750;line-height:1.11;color:#fff;margin:0 0 .44rem;padding:0;letter-spacing:-.032em;}
.market-hero p{font-size:clamp(.87rem,1.22vw,.98rem);line-height:1.42;color:#e1ebf4;margin:0;}
</style>
<section class="market-hero" aria-labelledby="market-title">
  <div class="market-copy">
    <p class="market-label">Valorador DCF &nbsp;/&nbsp; Inicio</p>
    <h1 id="market-title">El mercado de un vistazo</h1>
    <p>Sigue los principales índices y las noticias de mercado. Pasa a la <strong>Mesa de análisis</strong> para investigar una empresa, o al <strong>Valorador DCF</strong> para estimar su valor.</p>
  </div>
</section>'''

_CSS = '''*{box-sizing:border-box}html,body{margin:0;height:100%;font:14px system-ui,sans-serif;color:#15263b;background:#fff}
body{padding:2px 2px 4px;overflow:hidden}a{color:#17457d}a:focus-visible,[tabindex]:focus-visible{outline:2px solid #315d98;outline-offset:-2px}
.index-grid{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:9px;overflow:auto;padding:1px 0 5px;scroll-snap-type:x proximity}
.index-card{border:1px solid #d6dee6;border-top:2px solid #6f879f;border-radius:5px;overflow:hidden;min-width:0;padding:8px 6px 0;scroll-snap-align:start;background:#fff}
.index-card h3{margin:0 4px 3px;font-size:15px;line-height:1.1;color:#132b48}
.index-card p{font-size:11px;color:#435973;margin:0 4px 7px;line-height:1.15;min-height:25px}
.index-card .tradingview-widget-container{height:177px!important}
.tradingview-widget-container{width:100%;height:100%}
.tradingview-widget-container__widget{width:100%;height:calc(100% - 25px)}
.tradingview-widget-copyright{min-height:23px;display:flex;justify-content:center;align-items:center;gap:.3em;font-size:11px;text-align:center;color:#40516a}
.news-feed{display:block;width:100%;height:99%}
.news-fallback{margin:.75rem}
.market-wide{height:100%;border:1px solid #d6dee6;border-radius:5px;padding:4px 4px 0;overflow:hidden;background:#fff}
@media(max-width:940px){.index-grid{grid-template-columns:repeat(5,minmax(205px,1fr))}}
@media(max-width:640px){.index-grid{grid-template-columns:repeat(5,minmax(223px,60%))}}'''


def _widget(kind: str, settings: dict, link_label: str, link: str) -> str:
    config = json.dumps(settings, ensure_ascii=True, separators=(',', ':'))
    qs = urlencode({'utm_source': 'valorador-dcf', 'utm_medium': 'widget_new', 'utm_campaign': kind})
    href = escape(f'{link}?{qs}', quote=True)
    return f'''<div class="tradingview-widget-container">
<div class="tradingview-widget-container__widget"></div>
<div class="tradingview-widget-copyright"><a href="{href}" target="_blank" rel="noopener noreferrer nofollow"><span class="blue-text">{escape(link_label)}</span></a><span class="trademark">por TradingView</span></div>
<script src="{_EMBED_ORIGIN}embed-widget-{kind}.js" async>{config}</script>
</div>'''


def _document(body: str, *, csp: str = _LEGACY_CSP) -> str:
    return f'''<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'; object-src 'none'; style-src 'unsafe-inline'; {csp}">
<style>{_CSS}</style></head><body>{body}</body></html>'''


def _index_board() -> str:
    cards = []
    for name, source, symbol in _INDEXES:
        setting = {**_BASE, 'symbol': symbol, 'dateRange': '3M', 'isTransparent': False, 'autosize': True, 'largeChartUrl': ''}
        href = 'https://www.tradingview.com/symbols/' + symbol.replace(':', '-') + '/'
        chart = _widget('mini-symbol-overview', setting, name, href)
        cards.append(f'<article class="index-card"><h3>{escape(name)}</h3><p>{escape(source)}</p>{chart}</article>')
    return _document('<div class="index-grid" role="region" aria-label="Cinco referencias bursátiles" tabindex="0">'
                     + ''.join(cards) + '</div>')


def _news_board() -> str:
    # La versión oficial actual conserva enlaces válidos a artículos y atribución propia.
    return _document(f'<script type="module" src="{_NEWS_MODULE}"></script>'
                     '<div class="market-wide"><tv-news-feed class="news-feed" theme="light" '
                     'layout-mode="flow" item-size="normal" assets-type="all" news-type="top-stories">'
                     f'<p class="news-fallback"><a href="{_NEWS}" target="_blank" rel="noopener noreferrer">'
                     'Abrir las noticias en TradingView</a></p></tv-news-feed></div>', csp=_NEWS_CSP)


def _stocks_board() -> str:
    settings = {**_BASE, 'dateRange': '1M', 'showChart': True, 'showSymbolLogo': True, 'isTransparent': False,
                'tabs': [{'title': 'Acciones', 'symbols': [{'s': symbol} for symbol in _EQUITIES]}]}
    return _document('<div class="market-wide">' + _widget('market-overview', settings, 'Más mercados', _MARKETS) + '</div>')


def render_market_home(*, desk: bool = False, quick_access=None) -> None:
    hero = _HERO
    if desk:
        hero = hero.replace('Valorador DCF &nbsp;/&nbsp; Inicio','Mesa de análisis &nbsp;/&nbsp; Portada').replace(
            'Sigue los principales índices y las noticias de mercado. Pasa a la <strong>Mesa de análisis</strong> para investigar una empresa, o al <strong>Valorador DCF</strong> para estimar su valor.',
            'Antes de abrir una empresa, mira qué está pasando en el mercado. Desde aquí puedes buscar su ficha, ir a los gráficos o retomar tu seguimiento.')
    st.html(hero)
    if quick_access:
        quick_access()
    st.subheader('Principales índices')
    st.caption('Gráficos de tres meses. Las referencias marcadas CFD no son el índice al contado. Desliza para ver todos en pantallas pequeñas.')
    st.iframe(_isolated(_index_board(), 'Cinco gráficos oficiales de TradingView', allow_popups=True),
              height=252, alt='Resumen de índices de TradingView')
    news, stocks = st.columns([1.15, 1], gap='large')
    with news:
        st.subheader('Noticias de mercado')
        st.caption('Titulares del proveedor, principalmente en inglés.')
        st.iframe(_isolated(_news_board(), 'Noticias oficiales de TradingView', allow_popups=True),
                  height=558, alt='Titulares de TradingView')
    with stocks:
        st.subheader('Movimientos de acciones')
        st.caption('Seis acciones de referencia. Selecciona una para ver su gráfico.')
        st.iframe(_isolated(_stocks_board(), 'Acciones de referencia en TradingView', allow_popups=True),
                  height=558, alt='Gráfico y cambios de acciones de TradingView')
    st.caption('Cotizaciones y noticias mostradas por TradingView en tu navegador, sin clave. Los datos pueden llevar retraso y no se usan en el DCF. '
               + ('Para otros activos y mapas de calor, abre Mercados.' if desk else 'Para consultar otros activos o mapas de calor, abre Mesa de análisis → Cotizaciones y gráficos.'))
