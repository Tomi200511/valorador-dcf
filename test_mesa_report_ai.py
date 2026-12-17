"""Run with python -m unittest test_mesa_report_ai; no network or API keys."""
from datetime import date, datetime, timezone
import json
import os
import subprocess
from secrets import token_hex
from threading import Barrier
from concurrent.futures import ThreadPoolExecutor
import unittest
from unittest.mock import patch, Mock

import mesa_report_ai as ai


def fixture():
    k = '0000000001-26-000001'; q = '0000000001-26-000002'
    sub = {'cik': '1', 'name': 'Ejemplo Inc', 'tickers': ['EXM'], 'sic': '7372', 'sicDescription': 'Software',
           'filings': {'recent': {'accessionNumber': [q, k], 'form': ['10-Q', '10-K'],
                                 'reportDate': ['2026-09-30', '2026-06-30'], 'filingDate': ['2026-10-30', '2026-08-30'],
                                 'primaryDocument': ['ejemplo-q.htm', 'ejemplo-k.htm']}}}
    usd = lambda record: {'units': {'USD': [record]}}
    a = {'accn': k, 'start': '2025-07-01', 'end': '2026-06-30', 'val': 321_400_000}
    c = {'accn': q, 'end': '2026-09-30', 'val': 20_281_000}
    return {'cik': 1, 'facts': {'us-gaap': {'RevenueFromContractWithCustomerExcludingAssessedTax': usd(a),
            'CashAndCashEquivalentsAtCarryingValue': usd(c)}}}, sub


class TestReport(unittest.TestCase):
    def setUp(self):
        with patch.object(ai,'edgar_company',return_value=fixture()), patch.object(ai,'_fred_observation',return_value=(None,'sin observación confirmada')):
            self.bundle = ai.build_facts('EXM',today=date(2026,12,17))
        self.facts = self.bundle[2]
        self.selection = {'estilo':'directo','resumen':['ventas'],'negocio':[],'mercado':[],'cifras':['caja'],'futuro':[]}

    def test_source_period_and_nd(self):
        facts = {f.id:f for f in self.facts}
        self.assertIn('321,4 M USD',facts['ventas'].value)
        self.assertEqual(facts['caja'].period,'2026-09-30')
        self.assertIn('ejemplo-q.htm',facts['caja'].sources[0][1]); self.assertIn('ejemplo-k.htm',facts['ventas'].sources[0][1])
        for field in ['gs10','cuota','beneficio','previsiones']:
            self.assertIsNone(facts[field].value)
        actual = ai.validate_selection(self.selection,self.facts)
        self.assertIn('cuota', actual['mercado']); self.assertIn('beneficio',actual['resumen'])
        self.assertEqual(ai.validate_selection(actual,self.facts),actual)

    def test_bad_output(self):
        for update in {'cifras':['precio_no_confirmado'], 'mercado':['caja'], 'futuro':['<script>'], 'estilo':'not-a-style',
                       'negocio':['clasificacion','clasificacion'], 'inventado':[], 'resumen':[{'url':'https://no.invalid/'}]}.items():
            with self.assertRaises(ai.ReportUnavailable):
                ai.validate_selection(dict(self.selection,**dict([update])),self.facts)

    def test_fred_real_observation_or_missing(self):
        s=b'observation_date,GS10\n2026-11-01,4.97\n2026-12-01,.\n2027-01-01,30\n'
        with patch.object(ai,'_download',return_value=s):
            self.assertEqual(ai._fred_observation(date(2026,12,17)),('4,97 %','2026-11'))
        with patch.object(ai,'_download',side_effect=ai.ReportUnavailable):
            self.assertIsNone(ai._fred_observation(date(2026,12,17))[0])

    def test_wire_request(self):
        with patch.object(ai,'_json_post',return_value={'stop_reason':'end_turn','content':[{'type':'text','text':json.dumps(self.selection)}]}) as post:
            ai.generate('mock-test-key',self.facts)
            url, req, headers, _ = post.call_args.args
            self.assertEqual(url,ai.ANTHROPIC); self.assertEqual(req['model'],ai.MODEL)
            self.assertNotIn('tools',req); self.assertNotIn('mock-test-key',str(req)); self.assertNotIn('http',str(req))
            self.assertEqual(req['output_config']['format']['type'],'json_schema'); self.assertIn('x-api-key',headers)
        with patch.object(ai,'_json_post',return_value={'stop_reason':'max_tokens','content':[]}):
            with self.assertRaises(ai.ReportUnavailable): ai.generate('mock-test-key',self.facts)

    def test_failure_and_cache_do_not_send_to_model(self):
        now = datetime(2026,12,17,tzinfo=timezone.utc)
        with patch.object(ai,'build_facts',return_value=self.bundle), patch.object(ai,'generate') as model:
            for state in (['limited'],['busy'],['cached','null'],None):
                settings=Mock(); settings.redis.return_value=state
                with self.assertRaises(ai.ReportUnavailable): ai.report(settings,'EXM','a'*32,now=now)
            settings=Mock(); settings.redis.return_value=['cached',json.dumps(self.selection)]
            self.assertEqual(ai.report(settings,'EXM','a'*32,now=now)[2], ai.validate_selection(self.selection,self.facts))
            model.assert_not_called()

    @unittest.skipUnless(os.environ.get('MESA_TEST_REDIS_CLI'), 'Optional local Redis integration')
    def test_real_redis_atomic_limits_and_cache(self):
        cmd = os.environ['MESA_TEST_REDIS_CLI']
        socket = os.environ['MESA_TEST_REDIS_SOCKET']
        def cli(*args):
            return subprocess.check_output([cmd,'-s',socket,'--raw',*(str(x) for x in args)],text=True).strip()
        now=datetime(2026,12,17,tzinfo=timezone.utc)
        def reserve(n, session='a'*32):
            key, command = ai._reservation(f'{n:064x}',session,now)
            return key,cli(*command).splitlines()[0]
        ns='test-mesa:'+token_hex(12)+':'
        cleanup=patch.object(ai,'KEY_NAMESPACE',ns); cleanup.start(); self.addCleanup(cleanup.stop)
        gate=Barrier(8)
        def race(_):
            gate.wait(); return reserve(1)[1]
        with ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(race,range(8)))
        self.assertEqual(results.count('reserved'),1); self.assertEqual(results.count('busy'),7)
        cache,_=reserve(1); self.assertEqual(cli('SET',cache,'{}','EX',ai.CACHE_SECONDS),'OK')
        self.assertEqual(reserve(1)[1],'cached'); self.assertEqual(reserve(2)[1],'reserved'); self.assertEqual(reserve(3)[1],'limited')
        for n in range(18): self.assertEqual(reserve(n+4,f'{n+5:032x}')[1],'reserved')
        self.assertEqual(reserve(89,'b'*32)[1],'limited')
        self.assertEqual(cli('GET',ns+'d:2026-12-17'),'20')
        self.assertEqual(cli('SET',ns+'m:2026-12','500','EX',300),'OK')
        fresh=datetime(2026,12,18,tzinfo=timezone.utc)
        _, command=ai._reservation('9'*64,'c'*32,fresh)
        self.assertEqual(cli(*command),'limited')
        self.assertEqual(cli('EXISTS',ns+'d:2026-12-18'),'0')

if __name__=='__main__': unittest.main()
