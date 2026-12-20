"""Published interim accounting periods. This module does not compute quarter figures."""
from __future__ import annotations

import re

from mesa_sec_native import MAX_QUARTERS

# Verified filings only; a generic 8-K or 6-K is not a quarterly set of accounts.
# Known annexes are linked, not transformed into another set of statements.
_REVIEWED = {
    320193: (('2026-09-26','8-K','https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm',('3 y 12 meses','al cierre','12 meses acumulados; no son flujos aislados del cuarto trimestre')),),
    1648416: (
        ('2026-09-30','6-K','https://www.sec.gov/Archives/edgar/data/1648416/000162828026069195/ferrarinvinterimreport-093.htm',('3 y 9 meses','al cierre','9 meses acumulados')),
        ('2026-06-30','6-K','https://www.sec.gov/Archives/edgar/data/1648416/000164841626000107/ferrarinvinterimreport-063.htm',('3 y 6 meses','al cierre','6 meses acumulados')),
        ('2026-03-31','6-K','https://www.sec.gov/Archives/edgar/data/1648416/000162828026030266/ferrarinvinterimreport-033.htm',('3 meses','al cierre','3 meses acumulados')),
    ),
}
KINDS = ('Resultados','Balance','Flujos de caja')
_WORDS = {'three':3,'six':6,'nine':9,'twelve':12,'thirteen':13,'twenty six':26,'thirty nine':39,'fifty two':52,'fifty three':53}
_DURATION = re.compile(r'\b(3|6|9|12|13|26|39|52|53|three|six|nine|twelve|thirteen|twenty[ -]six|thirty[ -]nine|fifty[ -]two|fifty[ -]three)\s+(months?|weeks?)\s+(?:ended|ending)\b',re.I)


def quarter_choices(cik, filings):
    by_date = {f['end']:f for f in filings}
    for end,form,url,periods in _REVIEWED.get(int(cik), ()):
        by_date.setdefault(end, dict(end=end, form=form, url=url, periods=dict(zip(KINDS, periods))))
    return {end:by_date[end] for end in sorted(by_date,reverse=True)[:MAX_QUARTERS]}


def duration_caption(kind, table):
    """Translate durations only when present in the original table header."""
    if kind == 'Balance':
        return 'Balance al cierre indicado; la tabla conserva las fechas comparativas que publicó la empresa.'
    found = []
    for row in table[:7]:
        # Rendered filings may use td for headers. The pattern requires the words «ended» or «ending».
        for text,*_ in row:
            for value,unit in _DURATION.findall(' '.join(text.split())):
                key=value.lower().replace('-', ' ')
                n=int(key) if key.isdigit() else _WORDS[key]
                word='meses' if unit.lower().startswith('month') else 'semanas'
                if (n,word) not in found:
                    found.append((n,word))
    if not found:
        return 'Consulta el periodo en los encabezados originales; aquí no se ha calculado ninguna cifra trimestral.'
    periods = ' y '.join(f'{n} {word}' for n,word in found)
    if kind == 'Resultados':
        return f'Resultados publicados: {periods}. Los encabezados distinguen los periodos.'
    if all(n in {6,9,12,26,39,52,53} for n,_ in found):
        return f'Flujos acumulados del ejercicio: {periods}. No son flujos aislados del trimestre.'
    return f'Flujos publicados: {periods}. Usa el periodo indicado en cada columna; no se han restado trimestres.'
