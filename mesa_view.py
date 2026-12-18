"""Pestaña pública de la Mesa, aislada del origen de la app Streamlit."""

import json
from pathlib import Path

import streamlit as st

from market_quotes import render_market_quotes
from mesa_report_ai import render_report_ai
from mesa_mercados import macro_today, public_macro_snapshot, section_widgets
from mesa_native import render_native_mesa


_ASSET = Path(__file__).resolve().parent / "mesa_publica.html"
_MARKET_JS = _ASSET.with_name("mesa_mercados.js")
_STATEMENTS_JS = _ASSET.with_name("mesa_estados.js")
_STATEMENTS_CSS = _ASSET.with_name("mesa_estados.css")

# The inner sandbox cannot read cookies, other app state, or the parent DOM.
# Only two Mesa preferences can use storage, in a separate namespace.
# The inner data: document remains opaque; allow-same-origin lets HTTPS widgets retain their own origin.
_WRAPPER = r'''
<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <style>html,body{margin:0;height:100%}iframe{display:block;border:0;width:100%;height:100%}</style>
</head>
<body>
<iframe id="mesa" title="Mesa de análisis: buscar y estudiar empresas" referrerpolicy="no-referrer"
        sandbox="allow-scripts allow-same-origin allow-downloads allow-popups allow-popups-to-escape-sandbox allow-modals"></iframe>
<script>
  const mesa = document.getElementById('mesa');
  const keys = ['mesa-escenarios-v1', 'mesa-seguimiento-v1'];
  const prefix = 'valorador-dcf:';
  const limit = 64000;
  const seed = Object.create(null);
  let persistent = false;
  try {
    localStorage.setItem(prefix + 'storage-test', '1');
    localStorage.removeItem(prefix + 'storage-test');
    for (const key of keys) {
      const value = localStorage.getItem(prefix + key);
      if (typeof value === 'string' && value.length <= limit) seed[key] = value;
    }
    persistent = true;
  } catch (_) { /* Browser settings may disallow storage. */ }
  window.addEventListener('message', event => {
    if (!persistent || event.origin !== 'null' || event.source !== mesa.contentWindow) return;
    const change = event.data;
    if (!change || change.type !== 'mesa-storage-write' || !keys.includes(change.key)) return;
    if (typeof change.value !== 'string' || change.value.length > limit) return;
    try { localStorage.setItem(prefix + change.key, change.value); } catch (_) { /* Quota exceeded. */ }
  });
  function childStorage(initial, allowed, maxLength, canSave) {
    const values = initial;
    const hasKey = key => Object.prototype.hasOwnProperty.call(values, key);
    const storage = {
      getItem: key => allowed.includes(key) && hasKey(key) ? values[key] : null,
      setItem: (key, raw) => {
        if (!allowed.includes(key)) return;
        const value = String(raw);
        if (value.length > maxLength) return;
        values[key] = value;
        if (canSave) parent.postMessage({type:'mesa-storage-write', key, value}, '*');
      },
    };
    Object.defineProperty(window, 'localStorage', {value: storage});
  }
  const asset = __MESA_ASSET__;
  const safeSeed = JSON.stringify(seed).replaceAll('<', '\\u003c');
  const markup = '<scr' + 'ipt>(' + childStorage.toString() + ')(' + safeSeed + ',' +
    JSON.stringify(keys) + ',' + limit + ',' + persistent + ');</scr' + 'ipt>';
  const doc = asset.replace('<!-- MESA_STORAGE_BOOTSTRAP -->', markup);
  // Use a small opaque-origin bootstrap. Chrome blocks data URLs over ~2 MiB.
  function loadMesa() {
    function receive(event) {
      if (event.source !== parent || event.data?.type !== 'mesa-load' || typeof event.data.html !== 'string') return;
      window.removeEventListener('message', receive);
      document.open();
      document.write(event.data.html);
      document.close();
    }
    window.addEventListener('message', receive);
    parent.postMessage({type:'mesa-ready'}, '*');
  }
  function ready(event) {
    if (event.origin !== 'null' || event.source !== mesa.contentWindow || event.data?.type !== 'mesa-ready') return;
    window.removeEventListener('message', ready);
    mesa.contentWindow.postMessage({type:'mesa-load', html:doc}, '*');
  }
  window.addEventListener('message', ready);
  const loader = '<!doctype html><scr' + 'ipt>(' + loadMesa.toString() + ')();</scr' + 'ipt>';
  mesa.src = 'data:text/html;base64,' + btoa(loader);
</script>
</body>
</html>
'''


def _render_legacy_mesa(*, ticker=None, market=None) -> None:
    """Preserve the complete existing tools while their UI migrates."""
    try:
        html = _ASSET.read_text(encoding="utf-8")
        js = _MARKET_JS.read_text(encoding="utf-8")
        statements = _STATEMENTS_JS.read_text(encoding="utf-8")
        statements_css = _STATEMENTS_CSS.read_text(encoding="utf-8")
    except OSError:
        st.error("No se pudo abrir la Mesa de análisis. El valorador sigue disponible en su pestaña.")
        return
    payload = {'widgets': section_widgets(), 'macro': public_macro_snapshot(macro_today())}
    safe_data = json.dumps(payload, ensure_ascii=True).replace('<', r'\u003c')
    html = html.replace('<!-- MESA_MARKET_BOOTSTRAP -->', '<script>const MESA_MARKET_DATA=' + safe_data + ';\n' + js + '</script>', 1)
    html = html.replace('<!-- MESA_ESTADOS_BOOTSTRAP -->', '<style>' + statements_css + '</style><script>' + statements + '</script>', 1)
    initial = json.dumps({'ticker': ticker, 'market': market}, ensure_ascii=True).replace('<', r'\u003c')
    initial_js = """<script>(()=>{const initial=__INITIAL__;
    if(initial.market){const match=Array.from(document.querySelectorAll('[data-mk]')).find(x=>x.dataset.mk===initial.market);if(match){match.click();return;}}
    if(initial.ticker && typeof ISSUERS!=='undefined'){const issuer=ISSUERS.find(x=>x.ticker===initial.ticker);const input=document.getElementById('search');if(issuer&&input){input.value=issuer.ticker;search();select(issuer);}}
    })();</script>""".replace('__INITIAL__', initial, 1)
    body, sep, tail = html.rpartition('</body></html>')
    if sep:
        html = body + initial_js + sep + tail
    asset = json.dumps(html, ensure_ascii=True).replace("<", r"\u003c")
    wrapper = _WRAPPER.replace("__MESA_ASSET__", asset, 1)
    st.iframe(wrapper, height=810, alt="Mesa de análisis de empresas")


def render_mesa() -> None:
    render_native_mesa(_render_legacy_mesa, render_market_quotes, render_report_ai)
