from urllib.parse import urlsplit

from streamlit.testing.v1 import AppTest

from mesa_business_lines import BUSINESS_LINES, PROFILES, _money, _share


def test_curated_scope_and_sources():
    assert set(PROFILES) == {751365, 320193, 789019, 1648416}
    for profile in PROFILES.values():
        evidence = (profile.summary, *profile.clients, *profile.agreements, *profile.mixes)
        for item in evidence:
            label, url = item.source
            parts = urlsplit(url)
            assert label and parts.scheme == 'https' and parts.hostname in {'www.sec.gov','www.ferrari.com','blog.google'}
        for mix in profile.mixes:
            assert mix.total > 0 and sum(v for _,v in mix.rows)==mix.total
            assert len({n for n,_ in mix.rows}) == len(mix.rows)
    assert not PROFILES[751365].mixes and PROFILES[751365].gap
    assert len(PROFILES[320193].mixes)==2
    assert _money(7145768,1000)=='7.145,768'
    assert _share(254098,478834)=='53,1 %'


def test_tab_order_and_independence_from_valuation_or_reports():
    from mesa_ai_evidence import PANEL_MODES
    from mesa_native import _SECTIONS
    from mesa_dossier_view import REPORT_CARDS
    idx = _SECTIONS.index('Modelo de negocio')
    assert _SECTIONS[idx+1] == BUSINESS_LINES
    assert BUSINESS_LINES not in PANEL_MODES and BUSINESS_LINES not in REPORT_CARDS.values()


def test_render_profiles_and_missing_issuer():
    for cik in (*PROFILES, 1045810):
        at=AppTest.from_string(f'from mesa_business_lines import render_business_lines\nrender_business_lines({cik})').run()
        assert not at.exception and at.subheader[0].value==BUSINESS_LINES
        if cik in PROFILES:
            text=' '.join(x.value for x in at.markdown)
            assert 'Clientes y concentración' in text and 'Acuerdos comerciales' in text
            assert len(at.table)==len(PROFILES[cik].mixes)
            if cik==751365:
                assert '65 %' in text and 'no corresponde a un cliente' in text
        else:
            assert 'Aún no hay datos verificados' in at.info[0].value and len(at.table)==0
