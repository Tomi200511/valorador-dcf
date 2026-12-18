"""Pestaña pública de la Mesa, aislada del origen de la app Streamlit."""

import json
from pathlib import Path

import streamlit as st

from market_quotes import render_market_quotes
from mesa_report_ai import render_report_ai


_ASSET = Path(__file__).resolve().parent / "mesa_publica.html"

# The inner sandbox cannot read cookies, other app state, or the parent DOM.
# Only two Mesa preferences can use storage, in a separate namespace.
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
        sandbox="allow-scripts allow-downloads allow-popups allow-popups-to-escape-sandbox allow-modals"></iframe>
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
  mesa.srcdoc = asset.replace('<!-- MESA_STORAGE_BOOTSTRAP -->', markup);
</script>
</body>
</html>
'''


def render_mesa() -> None:
    """Open the independently running public copy only when its tab is active."""
    try:
        html = _ASSET.read_text(encoding="utf-8")
    except OSError:
        st.error("No se pudo abrir la Mesa de análisis. El valorador sigue disponible en su pestaña.")
        return
    asset = json.dumps(html, ensure_ascii=True).replace("<", r"\u003c")
    wrapper = _WRAPPER.replace("__MESA_ASSET__", asset, 1)
    st.caption("La Mesa usa sus propias fuentes y escenarios. No cambia los parámetros del valorador DCF.")
    render_report_ai()
    render_market_quotes()
    st.iframe(wrapper, height=810, alt="Mesa de análisis de empresas")
