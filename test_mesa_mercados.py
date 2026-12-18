import base64
from datetime import date, datetime, timezone
import unittest

import mesa_mercados as m


class TestMesaMercados(unittest.TestCase):
    def setUp(self):
        self.cutoff = date(2026, 12, 18)
        self.vals = [4.05 + i / 100 for i in range(len(m._TENORS))]

    def test_curve_requires_complete_finite_same_date(self):
        tenors = [x[1] for x in m._TENORS]
        row = ','.join(str(v) for v in self.vals)
        csv = ('observation_date,' + ','.join(tenors) + '\n' +
               '2026-12-16,' + row.replace('4.05', '.') + '\n' +
               '2026-12-17,' + row + '\n' +
               '2026-12-19,' + row + '\n').encode()
        self.assertEqual(m._fred_rows(csv, self.cutoff), [('2026-12-17', self.vals)])
        invalid = ['inf'] + self.vals[1:]
        self.assertIsNone(m._complete('2026-12-17', invalid, self.cutoff))
        self.assertIsNone(m._complete('2026-12-17', self.vals[1:], self.cutoff))

    def test_treasury_xml_uses_nominal_tenors_and_observation_date(self):
        values = ''.join(f'<d:{t[2]}>{v}</d:{t[2]}>' for t, v in zip(m._TENORS, self.vals, strict=True))
        raw = ('<feed xmlns:m="urn:meta" xmlns:d="urn:data"><m:properties>'
               '<d:NEW_DATE>2026-12-17T00:00:00</d:NEW_DATE>' + values + '</m:properties></feed>').encode()
        self.assertEqual(m._treasury_rows(raw, self.cutoff), [('2026-12-17', self.vals)])
        with self.assertRaises(ValueError):
            m._xml(b'<!DOCTYPE data [<!ENTITY name "x">]><data/>')

    def test_press_requires_official_https_and_published_economic_news(self):
        def item(title, target, day):
            return (f'<item><title>{title}</title><link>{target}</link>'
                    f'<pubDate>{day}</pubDate></item>')
        good = 'Fri, 18 Dec 2026 10:00:00 +0000'
        host = 'www.ecb.europa.eu'
        dated = item('Monetary policy decisions', f'https://{host}//press/pr/test.html', good)
        spoof = item('Monetary policy', f'https://{host}.invalid/press/test', good)
        design = item('Design for euro banknotes', f'https://{host}/press/pr/test.html', good)
        future = item('Monetary policy preview', f'https://{host}/press/pr/test.html', 'Sat, 19 Dec 2026 10:00:00 +0000')
        raw = f'<rss><channel>{dated}{spoof}{design}{future}</channel></rss>'.encode()
        results = m._press_entries(raw, 'BCE', host, datetime(2026, 12, 18, 11, tzinfo=timezone.utc))
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['href'], f'https://{host}/press/pr/test.html')

    def test_curated_widgets_are_isolated_and_attributed(self):
        configs = m.section_widgets()
        self.assertEqual(set(configs), {'indices', 'bonos', 'divisas', 'materias', 'monetario', 'macro'})
        for config in configs.values():
            for item in config['charts']:
                scheme, encoded = item['frame'].split(',', 1)
                self.assertEqual(scheme, 'data:text/html;base64')
                html = base64.b64decode(encoded).decode()
                self.assertIn('por TradingView', html)
                self.assertIn('https://s3.tradingview.com/', html)
                self.assertNotIn('api.massive.com', html)


if __name__ == '__main__':
    unittest.main()
