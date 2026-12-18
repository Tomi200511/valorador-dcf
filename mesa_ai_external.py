"""Reviewed pilot links and first-party facts, not a live feed or publisher scraper.

External commentary is linked by author/topic only. We do not store publisher
body text, estimates, fair values or their databases, or call GDELT at runtime.
"""
from datetime import date
from urllib.parse import urlsplit

HOSTS=frozenset({'www.apple.com','www.globenewswire.com','www.sec.gov','apnews.com','www.cnbc.com','www.morningstar.com','global.morningstar.com'})
PILOT=frozenset({320193,1648416})
STALE_DAYS=90
MISSING='Consenso de analistas: N/D. No se encontró aquí un consenso de fuente original publicable con fecha, periodo y metodología comprobados. Una nota individual no es consenso.'

# Source class and date are explicit. A wire distribution of a company release
# and the copy filed with SEC have the same origin; they do not corroborate one another.
SOURCES={
 'pilot_apple_q4':('https://www.apple.com/newsroom/2026/11/apple-reports-fourth-quarter-results/','Apple Newsroom · comunicado de resultados','2026-11-02','apple'),
 'pilot_apple_ap':('https://apnews.com/article/apple-earnings-profit-iphone-9698be9e0226091a537611382144eb44','Associated Press · cobertura de resultados','2026-11-02','associated-press'),
 'pilot_apple_mstar':('https://www.morningstar.com/stocks/apple-earnings-review-revenue-beats-estimates-memory-crunch-threatens-margins','Morningstar · William Kerwin, CFA','2026-11-12','morningstar'),
 'pilot_race_q3':('https://www.globenewswire.com/news-release/2026/11/03/3394014/0/en/strong-mix-and-personalizations-sustain-q3-growth-and-further-2026-guidance-upgrade.html','Ferrari N.V. · comunicado distribuido por GlobeNewswire','2026-11-03','ferrari'),
 'pilot_race_sec':('https://www.sec.gov/Archives/edgar/data/1648416/000164841626000141/fnvq32026results.htm','Ferrari · el mismo comunicado archivado en SEC','2026-11-03','ferrari'),
 'pilot_race_cnbc':('https://www.cnbc.com/2026/11/03/ferrari-race-earnings-q3-2026.html','CNBC · Michael Wayland, cobertura de resultados','2026-11-03','cnbc'),
 'pilot_race_mstar':('https://global.morningstar.com/it/azioni/trimestrale-ferrari-i-ricavi-crescono-grazie-serie-speciali-e-personalizzazioni','Morningstar · Rella Suskin, CFA (italiano)','2026-11-03','morningstar'),
}

RECORDS={
 320193:(
   ('reported','Resultado publicado por el emisor','Q4 FY2026 · cierre 26/09/2026',
    'Apple publicó ingresos trimestrales de 114.500 M USD, un 12 % más interanual, y un récord de Servicios. Es el trimestre fiscal, no el ejercicio completo.',('pilot_apple_q4',)),
   ('press','Cobertura de prensa · enlace externo','Q4 FY2026 · cierre 26/09/2026',
    'Associated Press cubrió la primera presentación de resultados con John Ternus como consejero delegado. El comunicado del emisor es la referencia para las cifras; la cobertura no es una estimación.',('pilot_apple_ap','pilot_apple_q4')),
   ('analyst','Análisis individual · no es consenso','Q4 FY2026 · cierre 26/09/2026',
    'Nota de William Kerwin (Morningstar) sobre los resultados y el riesgo de los costes de memoria sobre márgenes. Es la opinión de un analista; consulta la nota y sus supuestos.',('pilot_apple_mstar',)),
 ),
 1648416:(
   ('reported','Resultado preliminar, no auditado','Q3 2026 · cierre 30/09/2026',
    'Ferrari publicó ingresos de 1.896 M EUR (+7 % interanual) y EBIT de 563 M EUR. Son cifras preliminares no auditadas del trimestre; no son ingresos ni EBIT del ejercicio completo.',('pilot_race_q3','pilot_race_sec')),
   ('guidance','Guía de la dirección · no es consenso','Ejercicio 2026 · guía publicada 03/11/2026',
    'Ferrari revisó su guía de ingresos del ejercicio de unos 7.600 a unos 7.650 M EUR. Es una previsión de la dirección, no un dato reportado ni consenso de analistas.',('pilot_race_q3','pilot_race_sec')),
   ('press','Cobertura de prensa · enlace externo','Q3 2026 · cierre 30/09/2026',
    'CNBC cubrió la revisión de la guía y señaló que se produjo con menos entregas en los nueve primeros meses. Las cifras y el periodo se pueden comprobar en el comunicado de Ferrari.',('pilot_race_cnbc','pilot_race_q3')),
   ('analyst','Análisis individual · no es consenso','Q3 2026 · cierre 30/09/2026',
    'Nota de Rella Suskin (Morningstar) sobre la mezcla de series especiales y las personalizaciones. Es la opinión de una analista; no se reproduce su valoración ni se presenta como consenso.',('pilot_race_mstar',)),
 ),
}


def public_source(sid,cutoff):
    url,label,published,origin=SOURCES[sid]
    u=urlsplit(url)
    when=date.fromisoformat(published)
    if u.scheme!='https' or u.hostname not in HOSTS or u.username or u.password or u.port or u.query or u.fragment:
        raise ValueError('Enlace editorial no permitido')
    if when>cutoff or (cutoff-when).days>STALE_DAYS:
        raise ValueError('Fuente fuera del corte del piloto')
    return {'url':url,'label':label,'published':published,'origin':origin}


def pilot_records(cik,cutoff):
    for key,category,period,text,ids in RECORDS.get(cik,()):
        try:
            refs={sid:public_source(sid,cutoff) for sid in ids}
        except (ValueError,KeyError):
            continue
        yield key,category,period,text,refs
