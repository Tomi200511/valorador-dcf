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
_WIDGET_SCRIPT = 'https://s3.tradingview.com/external-embedding/embed-widget-symbol-overview.js'
_WIDGET_DOC = 'https://www.tradingview.com/widget-docs/widgets/charts/symbol-overview/'
_LICENSE = 'https://massive.com/legal/market-data-terms-of-service'
_EXCHANGES = ('NASDAQ', 'NYSE', 'AMEX', 'BME', 'LSE')
_TICKER = re.compile(r'[A-Z0-9][A-Z0-9.\-]{0,11}\Z')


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
    if exchange not in _EXCHANGES or not _TICKER.fullmatch(ticker):
        raise ValueError('Mercado o ticker no compatible.')
    symbol = f'{exchange}:{ticker}'
    config = {'symbols': [[ticker, symbol + '|1D']], 'chartOnly': False, 'width': '100%', 'height': '100%',
              'locale': 'es', 'colorTheme': 'light', 'autosize': True, 'showVolume': False,
              'showMA': False, 'hideDateRanges': False, 'hideMarketStatus': False,
              'hideSymbolLogo': False, 'scalePosition': 'right', 'scaleMode': 'Normal',
              'fontFamily': 'system-ui, sans-serif', 'fontSize': '11', 'noTimeScale': False,
              'valuesTracking': '1', 'changeMode': 'price-and-percent', 'chartType': 'area',
              'dateRanges': ['1d|1', '1m|30', '3m|60', '12m|1D', 'all|1M']}
    qs = urlencode({'utm_source': 'valorador-dcf', 'utm_medium': 'widget_new', 'utm_campaign': 'symbol-overview'})
    href = escape(f'https://www.tradingview.com/symbols/{exchange}-{ticker}/?{qs}', quote=True)
    title = escape(ticker)
    return f'''<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'; object-src 'none'; script-src https://s3.tradingview.com; style-src 'unsafe-inline'; frame-src https://www.tradingview-widget.com https://s.tradingview.com; connect-src https://s.tradingview.com">
<style>html,body,.tradingview-widget-container{{margin:0;width:100%;height:100%;font:13px system-ui,sans-serif}} .tradingview-widget-container__widget{{height:calc(100% - 32px);width:100%}}.tradingview-widget-copyright{{min-height:30px;display:flex;justify-content:center;align-items:center;gap:.3em;color:#455468}}a{{color:#1854ba}}</style></head><body>
<div class="tradingview-widget-container">
  <div class="tradingview-widget-container__widget"></div>
  <div class="tradingview-widget-copyright"><a href="{href}" target="_blank" rel="noopener noreferrer nofollow"><span class="blue-text">Cotización de {title}</span></a><span class="trademark">por TradingView</span></div>
  <script src="{_WIDGET_SCRIPT}" async>{json.dumps(config, ensure_ascii=True, separators=(',', ':'))}</script>
</div></body></html>'''


def render_market_quotes() -> None:
    with st.expander('Cotizaciones y gráficos (opcional)', expanded=False):
        st.caption('Solo consulta. Las cotizaciones de este panel no rellenan el DCF ni alimentan sus cálculos. Para usar un precio como referencia, puedes introducirlo manualmente en el valorador.')
        mode = st.radio('Fuente de cotizaciones', ['Widget de TradingView', 'Mi clave de Massive'],
                        horizontal=True, key='market_optional_mode')
        if mode == 'Widget de TradingView':
            st.caption('No necesita clave. Al abrir el gráfico, tu navegador conecta con TradingView. Puede haber retraso o símbolos no disponibles según el mercado.')
            with st.form('market_widget_options'):
                c1, c2 = st.columns(2)
                exchange = c1.selectbox('Mercado en TradingView', _EXCHANGES)
                ticker = c2.text_input('Ticker en TradingView', value='AAPL', max_chars=12).strip().upper()
                clicked = st.form_submit_button('Mostrar gráfico de TradingView')
            if clicked:
                if not _TICKER.fullmatch(ticker):
                    st.session_state.pop('_market_widget', None)
                    st.warning('Introduce un ticker válido, por ejemplo AAPL en NASDAQ.')
                else:
                    st.session_state['_market_widget'] = (exchange, ticker)
            symbol = st.session_state.get('_market_widget')
            if symbol and symbol == (exchange, ticker):
                st.iframe(_isolated(_widget(*symbol), 'Gráfico oficial de TradingView', allow_popups=True),
                          height=402, alt='Widget de TradingView')
            st.link_button('Más información sobre el widget de TradingView', _WIDGET_DOC)
        else:
            st.session_state.pop('_market_widget', None)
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
