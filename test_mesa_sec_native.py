import unittest
from unittest.mock import patch
from mesa_sec_native import cik, filing_rows, financial_series, parse_table, rate, report_options, _download
from mesa_native import _literal_html


class SecNativeTests(unittest.TestCase):
    def setUp(self):
        self.filing = dict(accession='0000000001-26-000001',end='2025-12-31',filed='2026-02-14',form='20-F',url='https://www.sec.gov/x')

    def test_valid_paths_and_annual_only(self):
        year={'form':['10-K','20-F','10-Q','10-K/A'],'accessionNumber':['0000000001-26-000001']*4,
              'reportDate':['2025-12-31']*4,'filingDate':['2026-02-01']*4,
              'primaryDocument':['valid.htm','../escape.htm','q.htm','amendment.htm']}
        self.assertEqual(cik('321'), '0000000321')
        with self.assertRaises(ValueError):cik('0')
        self.assertEqual([x['form'] for x in filing_rows(year,'1',{'10-K','20-F'})],['10-K'])
        with patch('mesa_sec_native.requests.get') as http:
            with self.assertRaises(ValueError):_download('https://data.sec.gov/custom',lambda x:x)
            http.assert_not_called()

    def test_literal_table_keeps_figures_but_removes_active_content(self):
        raw=b'''<table><tr><td>wrong table</td></tr></table><table class="report"><tr>
        <th rowspan="2">Consolidated Income<br>EUR</th><th colspan="2">12 Months Ended</th></tr>
        <tr><th>2025</th><th>2024</th></tr><tr><td>Net revenue<div style="display: none"><table><tr><td>hidden</td></tr></table></div>
        <script>should-not-run</script></td><td>(1,200)&nbsp;</td><td>0</td></tr>
        <tr><td>R&amp;D &lt;script&gt;literal text&lt;/script&gt;</td><td></td><td>15</td></tr></table>'''
        rows=parse_table(raw)
        self.assertEqual(rows[0][0],('Consolidated Income\nEUR','th',1,2))
        self.assertEqual(rows[2][0][0],'Net revenue')
        self.assertEqual([c[0] for c in rows[2][1:]],['(1,200)','0'])
        html=_literal_html('SEC & filers', rows)
        self.assertIn('rowspan="2"',html); self.assertIn('&lt;script&gt;literal',html)
        self.assertNotIn('<script>',html); self.assertNotIn('hidden',html)

    def test_report_manifest_includes_named_alternatives_and_rejects_entities(self):
        raw=b'''<FilingSummary><MyReports>
        <Report><ShortName>CONSOLIDATED INCOME STATEMENT</ShortName><HtmlFileName>R3.htm</HtmlFileName><MenuCategory>Statements</MenuCategory></Report>
        <Report><ShortName>CONSOLIDATED STATEMENT OF CASH FLOWS</ShortName><HtmlFileName>R6.htm</HtmlFileName><MenuCategory>Statements</MenuCategory></Report>
        <Report><ShortName>CONSOLIDATED BALANCE SHEET</ShortName><HtmlFileName>../R9.htm</HtmlFileName><MenuCategory>Statements</MenuCategory></Report>
        <Report><ShortName>CONSOLIDATED BALANCE SHEETS (Parenthetical)</ShortName><HtmlFileName>R10.htm</HtmlFileName><MenuCategory>Statements</MenuCategory></Report>
        </MyReports></FilingSummary>'''
        r=report_options(raw)
        self.assertEqual(r['Resultados'][0][1],'R3.htm');self.assertEqual(r['Flujos de caja'][0][1],'R6.htm');self.assertFalse(r['Balance'])
        with self.assertRaises(ValueError): report_options(b'<!DOCTYPE element [<!ENTITY x "anything">]><FilingSummary/>')

    def test_ifrs_cash_flow_depreciation_is_combined_not_partial(self):
        f=self.filing
        def fact(value):
            return {'units':{'EUR':[dict(val=value,start='2025-01-01',end=f['end'],form=f['form'],accn=f['accession'],filed=f['filed'])]}}
        tags={'Revenue':fact(100),'CostOfSales':fact(55),'ProfitLossFromOperatingActivities':fact(28),
              'AdjustmentsForDepreciationAndAmortisationExpense':fact(8),'DepreciationExpense':fact(4)}
        row=financial_series({'ifrs-full':tags},[f])[0]
        self.assertEqual(row['ebitda'],36)
        self.assertEqual(row['gross'],45)
        self.assertEqual(row['gross_margin'],45)
        tags.pop('AdjustmentsForDepreciationAndAmortisationExpense')
        self.assertNotIn('ebitda',financial_series({'ifrs-full':tags},[f])[0])

    def test_exact_dates_units_and_scopes_for_growth_and_cash_flow(self):
        f=self.filing
        def p(v,**kwargs):
            return dict({'val':v,'start':'2025-01-01','end':f['end'],'form':f['form'],'accn':f['accession'],'filed':f['filed']},**kwargs)
        fact=lambda *vs,cur='EUR':{'units':{cur:list(vs)}}
        tags={'Revenue':fact(p(100),p(35,start='2025-10-01'),p(999,form='6-K')),
              'ProfitLoss':fact(p(25)), 'CashFlowsFromUsedInOperatingActivities':fact(p(31)),
              'PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities':fact(p(8),cur='USD'),
              'Assets':fact(p(130,start=None)), 'GrossProfit':fact(p(55),p(56)),
              'ProfitLossFromOperatingActivities':fact(p(33))}
        row=financial_series({'ifrs-full':tags},[f])[0]
        self.assertEqual(row['currency'],'EUR');self.assertEqual(row['revenue'],100);self.assertEqual(row['operating_margin'],33)
        self.assertEqual(row['assets'],130); self.assertNotIn('gross',row);self.assertNotIn('fcf',row)
        before=dict(row,end='2024-12-31',start='2024-01-01',revenue=80)
        self.assertEqual(rate([row,before],'revenue',1),25)
        self.assertIsNone(rate([row,dict(before,currency='USD')],'revenue',1))
        self.assertIsNone(rate([row,dict(before,end='2024-12-15')],'revenue',1))
