"""Render the in-page watchlist; saved entries stay in the browser."""
from functools import lru_cache
from pathlib import Path

import streamlit as st


@lru_cache(maxsize=1)
def _watch():
    path = Path(__file__)
    return st.components.v2.component('mesa-watchlist-native', html='<div class="scenario-root"></div>',
                                     css=path.with_name('mesa_scenario.css').read_text(encoding='utf-8'),
                                     js=path.with_suffix('.js').read_text(encoding='utf-8'))


def watch_button(issuer, seen=None):
    _watch()(key='mn_watch_button_'+issuer['ticker'], data={'issuer':issuer,'seen':seen})


def render_watchlist(directory):
    st.subheader('Lista de seguimiento')
    key='mn_watchlist_component'

    def open_issuer():
        event = st.session_state.get(key)
        ticker = event.get('open') if event else None
        if isinstance(ticker,str) and ticker in directory:
            st.session_state.update(mn_route='Empresa', mn_company_page='Resumen', mn_selected=ticker, mn_active_ticker=ticker)

    _watch()(key=key, data={}, on_open_change=open_issuer)
