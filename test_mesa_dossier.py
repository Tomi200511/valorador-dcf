from datetime import date
from urllib.parse import urlsplit

from mesa_dossier import DOSSIER, MIX, SOURCES, card, mix
from mesa_dossier_view import report_with_review
from mesa_ai_view import _prepared_markup
from mesa_ai_evidence import build_packet
from mesa_native import BUSINESS_LINES, _SECTIONS


def test_all_pilot_sections_cited_and_not_before_publication():
    for cik, sections in DOSSIER.items():
        assert tuple(sections) == tuple(s for s in _SECTIONS if s != BUSINESS_LINES)
        for section in sections:
            found = card(cik, section, date(2026, 12, 18))
            assert all(found)
            for title, published, url in found[-1].values():
                assert title and (parsed := urlsplit(url)).scheme == 'https' and not parsed.username
                assert date.fromisoformat(published) <= date(2026, 12, 18)
            assert card(cik, section, date(2025, 1, 1)) is None
    assert card(123,'Modelo de negocio',date(2026,12,18)) is None


def test_recent_cards_expire_but_annual_history_is_still_available():
    for cik in DOSSIER:
        assert card(cik, 'Contexto reciente', date(2027, 4, 1)) is None
        assert card(cik, 'Evolución financiera', date(2027, 4, 1)) is not None


def test_charts_preserve_period_and_published_totals():
    for cik, chart in MIX.items():
        _, unit, dates, groups, totals, ref = chart
        assert dates[0].split()[0] == dates[1].split()[0] or dates == ('FY2025','FY2026')
        assert totals == tuple(sum(group[i] for group in groups) for i in (1,2))
        assert mix(cik, date(2026, 1, 1)) is None
        assert mix(cik, date(2026, 12, 18)) == chart and SOURCES[ref]
        assert unit == ('M USD' if cik == 320193 else 'M EUR')


def test_prepared_report_isolated_and_fallback_gaps_remain_explicit():
    for cik in DOSSIER:
        cutoff = date(2026,12,18)
        packet=report_with_review(build_packet({'cik':cik},cutoff=cutoff,mode='report'),cik,cutoff)
        sections=packet['modes']['report']
        assert len(sections)==21
        assert {'nd_finanzas','nd_relativo','nd_bpa','external_consensus_nd'} <= set(packet['claims'])
        assert set(packet['claims']['review_industria']['source']) <= set(packet['sources'])
        assert all(required in spec['allowed'] for spec in sections.values() for required in spec['required'])
        frame=_prepared_markup(packet)
        assert 'connect-src &#x27;none&#x27;' in frame or 'connect-src &amp;#x27;none&amp;#x27;' in frame
        assert 'id=&quot;key&quot;' not in frame
