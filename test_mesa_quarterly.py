from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from mesa_quarterly import duration_caption, quarter_choices
from mesa_sec_native import quarterly_filings


def filing(end, filed, number=1, form='10-Q'):
    return dict(form=form,end=end,filed=filed,accession=f'0000751365-26-{number:06}',
                root='https://www.sec.gov/Archives/edgar/data/751365/000075136526000001/',
                url='https://www.sec.gov/Archives/edgar/data/751365/000075136526000001/q.htm')


def test_only_matching_and_unduplicated_quarterly_dates():
    first=filing('2026-10-31','2026-12-07')
    amend=filing('2026-10-31','2026-12-11',2,'10-Q/A')
    wrong=filing('2026-07-31','2026-10-03',3,'10-Q/A')
    assert quarterly_filings([wrong,amend,first,first,filing('bad','2026-11-30'), filing('2026-11-30','2026-11-01')])==[dict(first,amendment=amend)]
    filings=quarterly_filings([filing(f'202{y}-03-31',f'202{y}-06-10') for y in range(9)])
    assert len(filings)==8 and filings[0]['end']=='2028-03-31'
    assert filings[-1]['end']=='2021-03-31'


def test_only_verified_exhibits_and_original_quarters_take_precedence():
    ferrari=quarter_choices('0001648416',())
    assert list(ferrari)==['2026-09-30','2026-06-30','2026-03-31']
    assert ferrari['2026-09-30']['periods']['Flujos de caja']=='9 meses acumulados'
    apple=quarter_choices(320193,())
    assert apple['2026-09-26']['form']=='8-K' and '12 meses' in apple['2026-09-26']['periods']['Flujos de caja']
    assert quarter_choices(9999,())=={}
    first=filing('2026-09-26','2026-10-29')
    assert quarter_choices(320193,[first])['2026-09-26']==first


def test_only_periods_read_from_original_columns():
    def rows(*values): return [[(value,'th',1,1) for value in values]]
    flows=duration_caption('Flujos de caja',rows('Cash Flows','9 Months Ended','9 Months Ended'))
    assert '9 meses' in flows and 'acumulados' in flows and 'No son flujos aislados' in flows
    income=duration_caption('Resultados',rows('Three Months Ended','Nine\nMonths Ended'))
    assert '3 meses y 9 meses' in income
    assert '13 semanas' in duration_caption('Resultados',rows('Thirteen Weeks Ended'))
    assert 'Balance al cierre' in duration_caption('Balance',rows())
    assert 'Consulta el periodo' in duration_caption('Flujos de caja',rows('October 31, 2026'))


def test_quarterly_selector_does_not_load_annual_ratios():
    sample=filing('2026-10-31','2026-12-07')
    at=AppTest.from_string(f"from mesa_native import _states\n_states({{'cik':'0000751365','annual':[], 'quarterly':[{sample!r}]}})")
    with patch('mesa_native.render_basic_ratios') as ratios, patch('mesa_native._published_table') as table:
        at.run(); assert not at.exception
        assert at.segmented_control[0].value=='Anual'
        assert ratios.call_count==1 and not table.called
        ratios.reset_mock()
        at.segmented_control[0].set_value('Trimestral').run()
        assert not at.exception and at.selectbox[0].value=='2026-10-31'
        assert not ratios.called
        table.assert_called_once_with(sample,'Resultados','0000751365',quarterly=True)
