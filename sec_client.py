"""Bounded EDGAR requests; no visitors' prices or credentials leave the app."""
import json
import os
import re
import threading
import time

import requests

_lock = threading.Lock()
_prev_request = 0.0
_max_bytes = 20 * 1024 * 1024


def _fetch(url: str) -> dict:
    global _prev_request
    contact = os.environ.get('SEC_CONTACT_EMAIL', '').strip()
    if not re.fullmatch(r'[A-Za-z0-9._+%\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}', contact):
        raise ValueError('Falta configurar SEC_CONTACT_EMAIL en los secretos de la app (consulta el README).')
    with _lock:
        time.sleep(max(0.0, 0.25 - (time.monotonic() - _prev_request)))
        _prev_request = time.monotonic()
    try:
        with requests.get(url, headers={'User-Agent': 'Valorador DCF ' + contact, 'Accept':'application/json'},
                          timeout=(5, 15), stream=True, allow_redirects=False) as response:
            if response.status_code != 200:
                raise ValueError(f'EDGAR no devolvió datos (HTTP {response.status_code}).')
            buf=bytearray()
            for chunk in response.iter_content(chunk_size=65536):
                buf.extend(chunk)
                if len(buf)>_max_bytes:
                    raise ValueError('El documento EDGAR supera el tamaño admitido.')
            result=json.loads(buf)
    except requests.RequestException as exc:
        raise ValueError('No se pudo conectar con EDGAR. Inténtalo en unos minutos.') from exc
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError('EDGAR no devolvió un documento JSON compatible.') from exc
    if not isinstance(result,dict):
        raise ValueError('Formato EDGAR incompatible.')
    return result


def edgar_company(ticker: str) -> tuple[dict,dict]:
    key=ticker.strip().upper()
    if not re.fullmatch(r'[A-Z][A-Z0-9.-]{0,11}',key):
        raise ValueError('Introduce un ticker SEC válido, por ejemplo AAPL.')
    directory=_fetch('https://www.sec.gov/files/company_tickers.json')
    matches={int(x['cik_str']) for x in directory.values() if isinstance(x,dict) and x.get('ticker')==key}
    if len(matches)!=1:
        raise ValueError(f'No hay un emisor SEC inequívoco para {key}. Usa el ticker de la cotización de EE. UU.')
    cik=matches.pop()
    if not 0<cik<10**10: raise ValueError('Identificador SEC incompatible.')
    return (_fetch(f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json'),
            _fetch(f'https://data.sec.gov/submissions/CIK{cik:010d}.json'))
