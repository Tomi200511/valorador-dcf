from datetime import date
from urllib.parse import urlsplit

from mesa_research import CONTENT, KINDS, SOURCES, reading

CUT = date(2026,12,19)


def test_citations_are_typed_dated_and_open_only_public_https_at_valid_cut():
    for cik, sections in CONTENT.items():
        for section,data in sections.items():
            assert reading(cik,section,CUT) is data
            last=max(date.fromisoformat(SOURCES[x].published) for claim in data.claims for x in claim.refs)
            assert reading(cik,section,date(2025,1,1)) is None and last <= CUT
            for claim in data.claims:
                assert claim.kind in KINDS and claim.title and claim.period and claim.text and claim.refs
                for sid in claim.refs:
                    source=SOURCES[sid]; u=urlsplit(source.url)
                    assert (u.scheme=='https' and not u.username and u.hostname and source.origin)
    assert reading(9999,'Resumen',CUT) is None


def test_business_compares_sources_without_collapsing_income_units_or_opinion():
    apple=reading(320193,'Modelo de negocio',CUT)
    assert {'sector','sponsored','analyst','reported','press'} <= {c.kind for c in apple.claims}
    assert 'no ingresos ni comisiones' in next(c.text for c in apple.claims if c.kind=='sponsored')
    ferrari=reading(1648416,'Modelo de negocio',CUT)
    assert {'management','analyst','reported','press'} <= {c.kind for c in ferrari.claims}
    assert 'N/D' in ferrari.gap


def test_render_overview_uses_reviewed_package_and_preserves_generic_fallback():
    from unittest.mock import patch
    from mesa_dossier_view import render_overview
    with patch('mesa_dossier_view.st') as st, patch('mesa_dossier_view._render_reading') as render:
        render_overview({'cik':320193},'Resumen',CUT)
        render.assert_called_once_with(CONTENT[320193]['Resumen'])
        render_overview({'cik':320193},'Resumen',date(2025,1,1))
        st.info.assert_called_once()
