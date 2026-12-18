"""Opt-in market views. Market prices never enter the DCF or the server."""
from __future__ import annotations

from base64 import b64encode
from html import escape
import json
from pathlib import Path
import re
from urllib.parse import urlencode

import streamlit as st

_BYOK = Path(__file__).with_name('market_byok.html')
_TV_EMBED = 'https://s3.tradingview.com/external-embedding/'
_WIDGET_DOC = 'https://www.tradingview.com/widget-docs/widgets/charts/symbol-overview/'
_HEAT_DOC = 'https://www.tradingview.com/widget-docs/widgets/heatmaps/'
_LICENSE = 'https://massive.com/legal/market-data-terms-of-service'
_EXCHANGES = ('NASDAQ', 'NYSE', 'AMEX', 'BME', 'LSE')
_TICKER = re.compile(r'[A-Z0-9][A-Z0-9.\-]{0,11}\Z')
_ASSETS = {
    'Materias primas': {
        'Oro (USD)': ('TVC', 'GOLD'),
        'Petróleo WTI (referencia CFD)': ('TVC', 'USOIL'),
        'Petróleo Brent (referencia CFD)': ('TVC', 'UKOIL'),
    },
    'Bonos y renta fija': {
        'EE. UU. a 10 años (rendimiento diario %)': ('FRED', 'DGS10'),
        'España a 10 años (rendimiento mensual %)': ('FRED', 'IRLTLT01ESM156N'),
        'ETF de bonos del Tesoro de EE. UU. a 20+ años (TLT, precio)': ('NASDAQ', 'TLT'),
    },
    'Divisas': {'EUR/USD (OANDA)': ('OANDA', 'EURUSD'), 'USD/JPY (OANDA)': ('OANDA', 'USDJPY')},
    'Cripto': {'Bitcoin / USD (Coinbase)': ('COINBASE', 'BTCUSD'),
               'Ethereum / USD (Coinbase)': ('COINBASE', 'ETHUSD')},
}
_ASSET_PAIRS = frozenset(pair for options in _ASSETS.values() for pair in options.values())
_MARKET_MAPS = ('Acciones · S&P 500 por sector', 'Cripto · por capitalización', 'Divisas · tabla de cruces')


def _isolated(markup: str, title: str, *, allow_popups: bool = False) -> str:
    # Neither vendor JavaScript nor the BYOK form can read the other frame or Streamlit state.
    if allow_popups:
        # The data: document has an opaque origin even with allow-same-origin.
        # The site's own cross-origin chart iframe can then keep its vendor origin.
        flags = 'allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox'
        frame_source = 'src="data:text/html;base64,' + b64encode(markup.encode()).decode() + '"'
    else:
        flags = 'allow-scripts'
        frame_source = f'srcdoc="{escape(markup, quote=True)}"'
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta name="referrer" content="no-referrer">'
            '<style>html,body,iframe{margin:0;width:100%;height:100%;border:0}iframe{display:block}</style></head>'
            f'<body><iframe title="{escape(title, quote=True)}" sandbox="{flags}" referrerpolicy="no-referrer" '
            f'{frame_source}></iframe></body></html>')


def _widget(exchange: str, ticker: str) -> str:
    if (exchange, ticker) not in _ASSET_PAIRS and (exchange not in _EXCHANGES or not _TICKER.fullmatch(ticker)):
        raise ValueError('Mercado o ticker no compatible.')
    symbol = f'{exchange}:{ticker}'
    config = {'symbols': [[ticker, symbol + '|1D']], 'chartOnly': False, 'width': '100%', 'height': '100%',
              'locale': 'es', 'colorTheme': 'light', 'autosize': True, 'showVolume': False,
              'showMA': False, 'hideDateRanges': False, 'hideMarketStatus': False,
              'hideSymbolLogo': False, 'scalePosition': 'right', 'scaleMode': 'Normal',
              'fontFamily': 'system-ui, sans-serif', 'fontSize': '11', 'noTimeScale': False,
              'valuesTracking': '1', 'changeMode': 'price-and-percent', 'chartType': 'area',
              'dateRanges': ['1d|1', '1m|30', '3m|60', '12m|1D', 'all|1M']}
    href = f'https://www.tradingview.com/symbols/{exchange}-{ticker}/'
    label = 'Rendimiento de ' if exchange == 'FRED' else 'Cotización de '
    return _embed('symbol-overview', config, label + ticker, href)


def _heatmap(choice: str) -> str:
    config = {'width': '100%', 'height': '100%', 'locale': 'es', 'colorTheme': 'light'}
    if choice == _MARKET_MAPS[0]:
        kind = 'stock-heatmap'
        href = 'https://www.tradingview.com/heatmap/stock/'
        config.update(dataSource='SPX500', exchanges=[], grouping='sector', blockSize='market_cap_basic', blockColor='change',
                      hasTopBar=True, isDataSetEnabled=True, isZoomEnabled=True, hasSymbolTooltip=True, isMonoSize=False)
        label = 'Mapa de calor de acciones'
    elif choice == _MARKET_MAPS[1]:
        kind = 'crypto-coins-heatmap'
        href = 'https://www.tradingview.com/heatmap/crypto/'
        config.update(dataSource='Crypto', blockSize='market_cap_calc', blockColor='change',
                      hasTopBar=True, isDataSetEnabled=True, isZoomEnabled=True, hasSymbolTooltip=True, isMonoSize=False)
        label = 'Mapa de calor de cripto'
    elif choice == _MARKET_MAPS[2]:
        kind = 'forex-cross-rates'
        href = 'https://www.tradingview.com/markets/currencies/rates-all/'
        config.update(currencies=['EUR', 'USD', 'JPY', 'GBP', 'CHF', 'CAD', 'AUD'], isTransparent=False)
        label = 'Tabla de cruces de divisas'
    else:
        raise ValueError('Mapa no compatible.')
    return _embed(kind, config, label, href)


def _embed(kind: str, config: dict, text: str, target: str) -> str:
    qs = urlencode({'utm_source': 'valorador-dcf', 'utm_medium': 'widget_new', 'utm_campaign': kind})
    href = escape(f'{target}?{qs}', quote=True)
    title = escape(text)
    script = f'{_TV_EMBED}embed-widget-{kind}.js'
    return f'''<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'; object-src 'none'; script-src https://s3.tradingview.com; style-src 'unsafe-inline'; frame-src https://www.tradingview-widget.com https://s.tradingview.com; connect-src https://s.tradingview.com">
<style>html,body,.tradingview-widget-container{{margin:0;width:100%;height:100%;font:13px system-ui,sans-serif}} .tradingview-widget-container__widget{{height:calc(100% - 32px);width:100%}}.tradingview-widget-copyright{{min-height:30px;display:flex;justify-content:center;align-items:center;gap:.3em;color:#455468}}a{{color:#1854ba}}</style></head><body>
<div class="tradingview-widget-container">
  <div class="tradingview-widget-container__widget"></div>
  <div class="tradingview-widget-copyright"><a href="{href}" target="_blank" rel="noopener noreferrer nofollow"><span class="blue-text">{title}</span></a><span class="trademark">por TradingView</span></div>
  <script src="{script}" async>{json.dumps(config, ensure_ascii=True, separators=(',', ':'))}</script>
</div></body></html>'''


def render_market_quotes() -> None:
    with st.expander('Cotizaciones y gráficos (opcional)', expanded=False):
        st.caption('Solo consulta. Las cotizaciones de este panel no rellenan el DCF ni alimentan sus cálculos. Para usar un precio como referencia, puedes introducirlo manualmente en el valorador.')
        mode = st.radio('Fuente de cotizaciones', ['Widget de TradingView', 'Mi clave de Massive'],
                        horizontal=True, key='market_optional_mode')
        if mode == 'Widget de TradingView':
            st.caption('No necesita clave. Al abrir un widget, tu navegador conecta con TradingView. Puede haber retraso o símbolos no disponibles según el mercado.')
            view = st.radio('Vista de TradingView', ['Gráfico por activo', 'Mapas y tabla'], horizontal=True, key='market_tv_view')
            if view == 'Gráfico por activo':
                st.session_state.pop('_market_heatmap', None)
                group = st.selectbox('Tipo de activo', ('Acciones y ETF', *_ASSETS), key='market_tv_group')
                if group == 'Bonos y renta fija':
                    st.caption('Los rendimientos a 10 años (%) son series publicadas vía FRED: EE. UU. diaria y España mensual, no en tiempo real. TLT muestra el precio de un ETF, no el de un bono individual.')
                if group == 'Materias primas':
                    st.caption('Series de referencia. WTI y Brent son CFD, no precios de entrega física.')
                with st.form('market_widget_options'):
                    if group == 'Acciones y ETF':
                        c1, c2 = st.columns(2)
                        exchange = c1.selectbox('Mercado en TradingView', _EXCHANGES)
                        ticker = c2.text_input('Ticker en TradingView', value='AAPL', max_chars=12).strip().upper()
                    else:
                        options = _ASSETS[group]
                        instrument = st.selectbox('Instrumento', tuple(options), key=f'market_tv_instrument_{group}')
                        exchange, ticker = options[instrument]
                    clicked = st.form_submit_button('Mostrar gráfico de TradingView')
                if clicked:
                    if group == 'Acciones y ETF' and not _TICKER.fullmatch(ticker):
                        st.session_state.pop('_market_widget', None)
                        st.warning('Introduce un ticker válido, por ejemplo AAPL en NASDAQ.')
                    else:
                        st.session_state['_market_widget'] = (group, exchange, ticker)
                if st.session_state.get('_market_widget') == (group, exchange, ticker):
                    st.iframe(_isolated(_widget(exchange, ticker), 'Gráfico oficial de TradingView', allow_popups=True),
                              height=402, alt='Widget de TradingView')
                st.link_button('Más información sobre el widget de TradingView', _WIDGET_DOC)
            else:
                st.session_state.pop('_market_widget', None)
                with st.form('market_heatmap_options'):
                    choice = st.selectbox('Mapa o tabla de mercado', _MARKET_MAPS)
                    show = st.form_submit_button('Mostrar mapa o tabla de TradingView')
                if show:
                    st.session_state['_market_heatmap'] = choice
                if st.session_state.get('_market_heatmap') == choice:
                    st.iframe(_isolated(_heatmap(choice), 'Mapa o tabla oficial de TradingView', allow_popups=True),
                              height=520, alt='Mapa o tabla de TradingView')
                st.link_button('Más información sobre mapas de TradingView', _HEAT_DOC)
        else:
            st.session_state.pop('_market_widget', None)
            st.session_state.pop('_market_heatmap', None)
            st.caption('Solo para uso individual y conforme a tu suscripción. No uses claves de terceros ni con permisos ajenos a esta consulta. No se requiere pagar para consultar cierres si los cubre tu plan.')
            try:
                markup = _BYOK.read_text(encoding='utf-8')
            except OSError:
                st.info('La consulta con tu clave no está disponible ahora. Puedes volver al widget o introducir tu precio manualmente.')
                return
            st.iframe(_isolated(markup, 'Consulta privada con tu clave de Massive'),
                      height=690, alt='Consulta privada de Massive')
            st.link_button('Planes y cobertura de Massive', 'https://massive.com/stocks')
            st.link_button('Términos de datos de Massive', _LICENSE)
