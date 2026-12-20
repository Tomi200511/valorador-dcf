"""Compact, responsive view for the selected company's key statistics."""
from datetime import datetime, timedelta
from html import escape
from zoneinfo import ZoneInfo

import streamlit as st

from mesa_market_stats import CSV_HEADER, US_EXCHANGES, fundamentals, market_csv, multiples, ratio
from mesa_sec_native import company_facts, finite

_IR = {
    'NVDA': 'https://investor.nvidia.com/events-and-presentations/events-and-presentations/',
    'MSFT': 'https://www.microsoft.com/en-us/investor/faq',
    'AAPL': 'https://investor.apple.com/investor-relations/faq/',
}
_STYLES = '''
<style>
.mn-market-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.8rem;margin:.25rem 0 .5rem}
.mn-market-col{background:var(--secondary-background-color,#f7f9fc);border:1px solid var(--border-color,#dce3ed);border-radius:.65rem;padding:.65rem .8rem;min-width:0}
.mn-market-col h5,.mn-market-est h5{font-size:.93rem;padding:0;margin:0 0 .48rem;font-weight:680}
.mn-market-col dl,.mn-market-est dl{margin:0;padding:0}
.mn-market-row{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:.35rem;align-items:baseline;border-top:1px solid var(--border-color,#dce3ed);padding:.43rem 0;font-size:.86rem;line-height:1.28}
.mn-market-row dt{margin:0;overflow-wrap:anywhere;font-weight:500}.mn-market-row dd{margin:0;text-align:right;max-width:12rem;font-weight:655;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.mn-market-row dd[data-missing]{opacity:.62;font-weight:450}
.mn-market-est{background:var(--secondary-background-color,#f7f9fc);border-left:3px solid #4979c4;border-radius:.35rem;padding:.72rem .9rem;margin:.15rem 0 .55rem}
@media(max-width:900px){.mn-market-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:630px){.mn-market-grid{grid-template-columns:minmax(0,1fr);gap:.58rem}}
</style>'''


def _fmt(n, suffix='', digits=2):
    if not finite(n):
        return None
    return f'{n:,.{digits}f}'.replace(',', '\0').replace('.', ',').replace('\0', '.') + suffix


def _range(pair):
    return f'{_fmt(pair[0])} a {_fmt(pair[1])}' if pair else None


def _millions(n, currency=None):
    return _fmt(n / 1e6, ' M' + (' ' + currency if currency else ''), 1) if finite(n) else None


def _pct_with_sign(n):
    return ('+' if finite(n) and n > 0 else '') + _fmt(n, ' %') if finite(n) else None


def _rows(rows):
    return '<dl>' + ''.join(f'<div class="mn-market-row"><dt>{escape(label)}</dt><dd{(" data-missing" if value is None else "")}>{escape(value or "N/D")}</dd></div>'
                           for label, value in rows) + '</dl>'


def _column(title, rows, cls='mn-market-col'):
    return f'<section class="{cls}"><h5>{escape(title)}</h5>{_rows(rows)}</section>'


def render_key_statistics(issuer, profile, series):
    ticker, today = issuer['ticker'], datetime.now(ZoneInfo('America/New_York')).date()
    listed_us = issuer['exchange'] in US_EXCHANGES
    one_listing = profile.get('tickers') == [ticker]
    row = series[0] if series else {}
    try:
        facts = company_facts(profile['cik']) if row else {}
    except ValueError:
        facts = {}
    annual = (profile.get('annual') or [{}])[0]
    market, manual_price, manual_date = {}, None, None
    with st.container(border=True, key='mn_market_stats'):
        st.subheader('Estadísticas clave')
        if annual:
            st.caption(f"Cuentas anuales al {annual['end']} · publicadas el {annual['filed']} · {annual['form']} de EDGAR. No son TTM.")
        else:
            st.caption('No se encontró un informe anual compatible. La cotización de TradingView sigue separada.')
        if listed_us:
            with st.expander('Añadir precio o histórico para las métricas de mercado'):
                st.caption('La cotización de TradingView se muestra arriba. La ficha no extrae sus datos. Usa solo datos propios o con permiso de uso; no se guardan ni se comparten con el proveedor del gráfico.')
                left, right = st.columns(2)
                manual_price = left.number_input('Precio propio (USD)', min_value=.0001, max_value=1e10, value=None, step=.01, format='%.4f', key='ms_price_'+ticker)
                manual_date = right.date_input('Fecha del precio', min_value=today-timedelta(days=31), max_value=today, value=None, key='ms_day_'+ticker)
                st.caption('Para apertura, rango, volumen, RSI, beta y variación anual, importa un CSV diario en USD del mismo ticker. Los precios deben estar ajustados por splits, no por dividendos, y el último debe coincidir con el cierre real. Para beta, incluye el cierre del S&P 500 para las mismas sesiones.')
                raw = st.file_uploader('Histórico diario propio (CSV)', type=['csv'], max_upload_size=1, key='ms_csv_'+ticker)
                st.download_button('Descargar cabecera CSV', ','.join(CSV_HEADER)+'\n', 'historico-diario.csv', mime='text/csv', key='ms_template_'+ticker)
                if raw is not None:
                    try:
                        market = market_csv(raw.getvalue(), ticker, today)
                    except ValueError as err:
                        st.warning(str(err))
                if market and manual_price is not None:
                    st.caption('El cierre del CSV tiene prioridad sobre el precio manual.')
                elif (manual_price is None) != (manual_date is None):
                    st.caption('Completa el precio y la fecha para calcular los múltiplos.')
        else:
            st.caption('Sin mercado estadounidense verificado para vincular precios en USD a este ticker.')
        price_date = market.get('date') or (manual_date if manual_price is not None else None)
        price = market.get('close') if market else (manual_price if price_date else None)
        f = fundamentals(facts, profile, row, ticker, today, price_date)
        curr = f.get('currency')
        v = multiples(f, price, price_date, today, listed_us, one_listing)
        currency_suffix = ' '+curr if curr else ''
        if price_date:
            st.caption(('Histórico aportado · último cierre: ' if market else 'Precio aportado · fecha: ') + str(price_date) + ' · USD. No modifica el DCF.')
        elif listed_us:
            st.caption('PER, precio/valor libro, VE/EBITDA y rentabilidad por dividendo requieren un precio propio en USD con fecha.')
        if price_date and not v:
            st.caption('Los múltiplos requieren un precio con hasta 31 días de antigüedad, posterior a la publicación de las cuentas y en su misma moneda (USD). No se convierte divisa.')
        if listed_us and not one_listing:
            st.caption('Hay varias clases o no se ha verificado una sola cotización: no se combinan sus precios con las acciones de todo el emisor.')
        div = _fmt(f.get('dividend'),currency_suffix,4)
        if div is not None and finite(v.get('yield_pct')):
            div += f" ({_fmt(v['yield_pct'],' %')})"
        st.html(_STYLES + '<div class="mn-market-grid">' + ''.join((
            _column('Cuentas y rentabilidad', [
                ('Acciones en circulación', _millions(f.get('shares'))), ('Ingresos', _millions(f.get('revenue'), curr)),
                ('Beneficio neto', _millions(f.get('net'), curr)), ('BPA diluido', _fmt(f.get('eps'), currency_suffix)),
                ('Margen bruto', _fmt(f.get('gross_margin'), ' %')), ('EBITDA calculado', _millions(f.get('ebitda'), curr)),
                ('Rentab. sobre activos (ROA)', _fmt(f.get('roa'),' %')), ('Rentab. sobre patrimonio (ROE)', _fmt(f.get('roe'),' %')),
            ]),
            _column('Múltiplos y dividendo', [
                ('Capitalización estimada', _millions(v.get('cap'), 'USD')), ('PER anual', _fmt(v.get('per'),'×')),
                ('Valor contable / acción', _fmt(f.get('book'),currency_suffix)), ('Precio / valor libro', _fmt(v.get('pb'),'×')),
                ('VE / EBITDA aprox.', _fmt(v.get('ev_ebitda'),'×')), ('Dividendo por acción', div),
                ('Pago de dividendos (payout)', _fmt(f.get('payout'),' %')),
            ]),
            _column('Mercado · USD', [
                ('Último cierre' if market or price is None else 'Precio de referencia', _fmt(price)),
                ('Apertura', _fmt(market.get('open'))), ('Rango de la sesión', _range(market.get('range'))),
                ('Rango 52 semanas', _range(market.get('year_range'))), ('Volumen', _millions(market.get('volume'))),
                ('Volumen medio · 3 meses', _millions(market.get('vol3'))), ('Variación 1 año', _pct_with_sign(market.get('yr_return'))),
                ('Beta · vs S&P 500', _fmt(market.get('beta'))), ('RSI · 14 sesiones', _fmt(market.get('rsi'))),
                ('Próximos resultados', None),
            ]),
        )) + '</div>')
        f_src = f.get('share_source')
        if annual:
            st.markdown(f"[Cuentas anuales en la SEC]({annual['url']})" +
                        (f" · [Acciones comunicadas al {f['shares_at']}]({f_src['url']})" if f_src else '') +
                        (f" · [Información de resultados del emisor]({_IR[ticker]})" if ticker in _IR else ''))
        st.caption('N/D: no hay un dato verificado o comparable. La fecha de próximos resultados solo debe usarse si la confirma el emisor; la ficha no la estima.')
        snapshot = st.session_state.get('mn_fair_values', {}).get(ticker, {})
        fair_amount = snapshot.get('value')
        fair = fair_amount if (finite(fair_amount) and snapshot.get('currency') == curr and snapshot.get('source') == f'https://www.sec.gov/edgar/browse/?CIK={int(profile["cik"])}') else None
        comparable_price = price if (fair is not None and curr == 'USD' and v and 0 <= (snapshot['date']-price_date).days <= 7) else None
        gap = ratio(fair, comparable_price)
        growth = f.get('historical_eps_growth')
        st.html(_column('Estimaciones propias · no son cifras publicadas', [
            ('Valor razonable por acción · DCF', _fmt(fair, currency_suffix)),
            ('Diferencia DCF frente al precio', _pct_with_sign((gap-1)*100) if gap is not None else None),
            ('Crecimiento del BPA · escenario 1 año', _pct_with_sign(growth)),
        ], cls='mn-market-est'))
        if fair is not None:
            st.caption(f"Escenario fijado en esta sesión · {snapshot['method']} · corte {snapshot['date']}. La diferencia solo compara con un precio en la misma moneda del corte o de hasta 7 días antes.")
            if st.button('Quitar el escenario DCF de este resumen', key='ms_clear_'+ticker):
                st.session_state['mn_fair_values'].pop(ticker, None)
                st.rerun()
        else:
            st.caption('El valor razonable no se asigna automáticamente. En la pestaña Valorador DCF, calcula un valor válido por acción para este ticker y elige mostrar el escenario en este resumen.')
        st.caption('Escenario de BPA: qué pasaría si el BPA creciera al mismo ritmo anual compuesto que en los dos ejercicios comparables publicados en el último informe. No es consenso ni previsión del emisor.')
        with st.expander('Cómo se calculan los ratios'):
            st.markdown('''- **PER** = precio / BPA diluido positivo. **Valor contable por acción** = patrimonio común / acciones al cierre fiscal; **P/VC** = precio / valor contable por acción. **Capitalización** ≈ precio × acciones publicadas; precio y acciones pueden tener fechas distintas. Usa precios con la misma base por acción, sin mezclar clases, ADR o cambios de base por splits.
- **VE/EBITDA** ≈ (capitalización + deuda financiera contable − efectivo y, cuando están identificadas, inversiones líquidas de corto plazo) / EBITDA positivo. No es un puente a patrimonio ni incorpora otros ajustes de VE. El **EBITDA calculado** usa EBIT más depreciación y amortización cuando las etiquetas son compatibles. No equivale al EBITDA ajustado del emisor.
- **ROA** = beneficio consolidado / activos medios; **ROE** = beneficio atribuible / patrimonio atribuible medio. Los saldos medios usan apertura y cierre de las mismas cuentas. **Payout** = dividendo declarado / BPA diluido positivo. La rentabilidad por dividendo usa el dividendo anual declarado, no una proyección.
- **RSI** usa el suavizado de Wilder. **Beta** usa la pendiente frente al índice S&P 500 sin dividendos, con cierres diarios comunes y cobertura de un año. **Variación anual** es solo de precio, sin dividendos. No se completan sesiones ni se transforman monedas automáticamente.''')
