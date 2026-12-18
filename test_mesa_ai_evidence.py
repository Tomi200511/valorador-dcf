from base64 import b64decode
from datetime import date
from html import unescape
import hashlib,json,re

import pytest

from finance_ai_help import DEFINITIONS,packet
from groq_byok_view import markup,enabled
from mesa_ai_evidence import build_packet
from mesa_ai_filing_sections import parse_filing_sections

CUTOFF=date(2026,12,18)
A={'url':'https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm','form':'10-K',
   'end':'2026-09-26','filed':'2026-11-03','accession':'0000320193-26-000026'}
N={'url':'https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/aapl-20250927.htm','form':'10-K',
   'end':'2025-09-27','filed':'2025-10-31','accession':'0000320193-25-000079'}
P={'cik':'0000320193','name':'Apple Inc.','annual':[A,N],'recent':[A,N],'sic':'Electronic Computers'}
BASE={'currency':'USD','taxonomy':'us-gaap','basis':{'revenue':'Revenue','operating_margin':'EBIT/revenue','net':'NetIncomeLoss','operating_cash':'CFO','capex':'CapEx','fcf':'CFO - CapEx'}}
Y1={**BASE,'url':A['url'],'start':'2025-09-28','end':A['end'],'revenue':478834000000,'net':132175000000,'parent_net':132175000000,
    'operating_margin':33.01,'operating_cash':145097000000,'capex':9041000000,'fcf':136056000000}
Y0={**BASE,'url':N['url'],'start':'2024-09-29','end':N['end'],'revenue':416161000000,'net':112010000000,'parent_net':112010000000}
EPS={'us-gaap':{'WeightedAverageNumberOfDilutedSharesOutstanding':{'units':{'shares':[{'end':A['end'],'start':Y1['start'],
       'filed':A['filed'],'accn':A['accession'],'form':A['form'],'val':14_720_306_000}]}}}}


def test_report_dates_scopes_and_no_unreviewed_intrinsic():
    out=build_packet(P,[Y1,Y0],EPS,cutoff=CUTOFF,mode='report')
    spec=out['modes']['report']; claims=out['claims']
    assert len(spec)==21 and len({item['block'] for item in spec.values()})==6
    assert spec['resultados']['required']==['resultados_2','resultados_1']
    assert claims['resultados_1']['values'][0]==478834.0
    assert claims['eps_base']['values']==[0,8.98]
    assert {'eps_base','eps_optimista','eps_prudente','eps_estres'}<=set(spec['escenarios']['required'])
    assert spec['intrinseco']['required']==['nd_intrinseco'] and spec['relativo']['required']==['nd_relativo']
    assert all(k in claims for group in spec.values() for k in group['allowed'])
    assert all(sid in out['sources'] for row in claims.values() for sid in row['source'])
    older=build_packet(P,[Y1,Y0],EPS,cutoff=date(2026,10,1),mode='report')
    assert 'curated_recent' not in older['claims'] and 'eps_base' not in older['claims']
    assert all(s['published']<='2026-10-01' for s in older['sources'].values())


def test_ferrari_mode_never_adopts_apple_citations_or_currency():
    sample={**P,'cik':'1648416','name':'Ferrari N.V.'}
    for mode in ('business','financial','risk','recent','report'):
        result=build_packet(sample,[Y1,Y0],EPS,cutoff=CUTOFF,mode=mode)
        assert all('apple.com' not in x['url'] and '320193' not in x['url'] for x in result['sources'].values())
        assert all('USD' not in unit for obj in result['claims'].values() for unit in obj.get('unit',[]))
        assert 'resultados_1' not in result['claims']


FILL='The company sells hardware and provides related services to customers across different markets. These are excerpted terms from its public annual report.'
RISK='The company notes that changing foreign exchange rates can affect its pricing, reported sales, trade terms and costs across international markets.'
SNIP=('<html><body><a href="#a1">Business</a><a href="#a2">Risk Factors</a><a href="#a3">Properties</a>'
      '<div id="a1"></div><p>'+FILL+'</p><script>Secret should not leave here. '+FILL+'</script><div id="a2"></div><p>'+RISK+'</p><p>'+RISK+'</p>'
      '<div id="a3"></div><p>Not in scope '+FILL+'</p></body></html>')


def test_anchor_scoping_no_script_or_duplicate_target():
    # Enough body content to be a real block; duplicate paragraphs are removed.
    html=SNIP.replace('<div id="a2">','<p>'+FILL+'</p><div id="a2">')
    data=parse_filing_sections(html.encode(),url=A['url'],cik='320193',accession=A['accession'],form=A['form'])
    assert [q.text for q in data['business']]==[FILL]
    assert [q.text for q in data['risk']]==[RISK]
    assert data['risk'][0].url==A['url']+'#a2'
    ambiguous=html.replace('<div id="a2"></div>','<div id="a2"></div><div id="a2"></div>')
    assert not parse_filing_sections(ambiguous.encode(),url=A['url'],cik='320193',accession=A['accession'],form=A['form'])
    with pytest.raises(ValueError):parse_filing_sections(html.encode(),url=A['url'],cik='1648416',accession=A['accession'],form=A['form'])


def test_byok_markup_no_user_state_or_same_origin_and_only_groq(monkeypatch):
    x=packet('inputs','g, Gordon y flujo terminal',date(2026,12,18));out=markup(x,'definitions','Explicar variable')
    inner=unescape(re.search(r'srcdoc="(.*)"\s*>',out,re.S)[1]); script=inner.partition('<script>')[2].rpartition('</script>')[0]
    assert 'allow-same-origin' not in out and 'postMessage(' not in script
    assert 'credentials:\'omit\'' in script and 'redirect:\'error\'' in script
    assert 'connect-src https://api.groq.com' in inner and 'sha256-'+__import__('base64').b64encode(hashlib.sha256(script.encode()).digest()).decode() in inner
    frozen=json.loads(b64decode(re.search(r'PACKET="([A-Za-z0-9+/=]+)"',script)[1]));assert frozen==x
    assert 'crecimiento' not in x and 'price' not in x and 'ticker' not in x
    monkeypatch.setenv('MESA_GROQ_BYOK_ENABLED','false');assert not enabled()
