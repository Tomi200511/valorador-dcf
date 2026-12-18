from datetime import date
from urllib.parse import urlsplit

import pytest

import mesa_ai_external as ext
from mesa_ai_evidence import build_packet
from mesa_groq_public import request_body

AS_OF=date(2026,12,18)


def test_pilot_sources_by_issuer_and_class():
    apple={r[0]:r for r in ext.pilot_records(320193,AS_OF)}
    race={r[0]:r for r in ext.pilot_records(1648416,AS_OF)}
    assert set(apple)=={'reported','press','analyst'}
    assert set(race)=={'reported','guidance','press','analyst'}
    assert {'ferrari'}=={s['origin'] for s in race['reported'][-1].values()}
    assert {'ferrari','cnbc'}=={s['origin'] for s in race['press'][-1].values()}
    assert 'no es consenso' in apple['analyst'][1] and 'no es consenso' in race['guidance'][1]
    assert '114.500 M USD' in apple['reported'][3] and '1.896 M EUR' in race['reported'][3]
    assert not list(ext.pilot_records(999,AS_OF))


def test_cutoff_and_staleness():
    assert not list(ext.pilot_records(320193,date(2026,11,1)))
    assert 'analyst' not in {v[0] for v in ext.pilot_records(320193,date(2026,11,4))}
    assert 'analyst' in {v[0] for v in ext.pilot_records(320193,date(2026,11,12))}
    assert not list(ext.pilot_records(1648416,date(2027,2,3)))


@pytest.mark.parametrize('url',['http://www.apple.com/article','https://www.apple.com.evil.invalid/','https://www.apple.com:444/article','https://name@www.apple.com/article','https://www.apple.com/article?x=visitor','https://www.apple.com/article#body'])
def test_explicit_link_scoping(monkeypatch,url):
    monkeypatch.setitem(ext.SOURCES,'pilot_apple_q4',(url,'Label','2026-11-02','apple'))
    with pytest.raises(ValueError):ext.public_source('pilot_apple_q4',AS_OF)
    assert 'reported' not in {r[0] for r in ext.pilot_records(320193,AS_OF)}


def test_deterministic_disclosures_and_independent_dcf():
    a={'cik':320193,'name':'Apple Inc.'}
    r={'cik':1648416,'name':'Ferrari N.V.'}
    for profile in (a,r):
        for mode,name in (('recent','recent'),('report','contexto')):
            packet=build_packet(profile,cutoff=AS_OF,mode=mode)
            req=packet['modes'][mode][name]['required']
            assert all(x in req for x in ('external_reported','external_press','external_analyst','external_consensus_nd'))
            assert packet['claims']['external_consensus_nd']['class']=='N/D'
            assert 'muestra' not in packet['claims']['external_analyst']['info']
            for source in packet['sources'].values():
                assert urlsplit(source['url']).hostname in packet['sourceHosts']
                assert date.fromisoformat(source['published'])<=AS_OF
            assert request_body(packet,mode)['response_format']['json_schema']['strict']
        no=build_packet(profile,cutoff=AS_OF,mode='financial')
        assert all(not k.startswith('external_') for k in no['claims'])
    x=build_packet({'cik':999,'name':'Sin cobertura'},cutoff=AS_OF,mode='recent')
    assert all(not k.startswith('external_') for k in x['claims'])
