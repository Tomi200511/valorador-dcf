"""Browser-only transport. No imports or data from DCF or Mesa valuation engines."""
from base64 import b64encode
from hashlib import sha256
from html import escape
import json
import os
from pathlib import Path

ASSETS=Path(__file__).resolve().parent

def enabled():
    return os.environ.get('MESA_GROQ_BYOK_ENABLED','true').lower()=='true'


def markup(packet, mode, title, *, public_selection=None):
    b64=b64encode(json.dumps(packet,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).decode()
    selection=b64encode(json.dumps(public_selection,ensure_ascii=True,allow_nan=False).encode()).decode()
    js=f'const PACKET="{b64}"; const PUBLIC_SELECTION="{selection}";\n'+(ASSETS/'mesa_groq_byok.js').read_text(encoding='utf-8')
    fingerprint=b64encode(sha256(js.encode()).digest()).decode()
    css=(ASSETS/'mesa_groq_byok.css').read_text(encoding='utf-8')
    connect="'none'" if public_selection is not None else 'https://api.groq.com'
    csp=f"default-src 'none'; script-src 'sha256-{fingerprint}'; style-src 'unsafe-inline'; connect-src {connect}; base-uri 'none'; form-action 'none'; object-src 'none'"
    if mode not in {'business','financial','risk','recent','report','definitions'} or set(packet['modes'])!={mode}:raise ValueError('Modo de IA desconocido')
    task='Generar informe' if mode=='report' else 'Generar explicación' if mode=='definitions' else 'Completar esta sección'
    controls='' if public_selection is not None else f'''<section id="controls" class="controls" aria-label="Acceso con clave propia"><div class="form"><label>Tu clave Groq<input id="key" type="password" maxlength="184" autocomplete="off" spellcheck="false" autocapitalize="none"></label></div>
    <p class="metadata">Se envían solo referencias públicas a Groq cuando pulsas el botón. Tu clave se envía directamente a Groq, no al servidor de la Mesa, y el campo se vacía tras cada solicitud.</p>
    <button id="go" class="primary" type="button">{task}</button><button id="clear" class="secondary" type="button">Borrar clave y resultado</button>
    <p id="status" role="status" aria-live="polite">No se ha enviado información.</p></section>'''
    again='' if public_selection is not None else '<button id="again" class="secondary" type="button">Nueva consulta</button>'
    doc=f'''<!doctype html><html lang="es"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="{escape(csp,quote=True)}"><style>{css}</style></head><body><main>
    <header><p class="eyebrow">Copiloto de inversión · fuente pública</p><h1>{escape(title)}</h1><p class="subtitle">{escape(packet['issuer'])} · corte {escape(packet['cutoff'])}</p></header>
    {controls}<div id="toolbar" class="fineprint results-bar" hidden>{again}<button id="print" class="secondary" type="button" hidden>Imprimir o guardar PDF</button></div><div id="results"></div></main><script>{js}</script></body></html>'''
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8"><style>html,body,iframe{margin:0;width:100%;height:100%;border:0;display:block}</style></head>'
            '<body><iframe title="Copiloto aislado" sandbox="allow-scripts allow-modals allow-popups allow-popups-to-escape-sandbox" referrerpolicy="no-referrer" srcdoc="'+escape(doc,quote=True)+'"></iframe></body></html>')

