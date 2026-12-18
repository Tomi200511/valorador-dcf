"""Tests for quote-view configuration. Does not contact either provider."""
from base64 import b64decode
from html.parser import HTMLParser
import unittest

from market_quotes import _ASSETS, _BYOK, _MARKET_MAPS, _heatmap, _isolated, _widget


class Frame(HTMLParser):
    attrs = None

    def handle_starttag(self, tag, attrs):
        if tag == 'iframe':
            self.attrs = dict(attrs)


class TestMarketQuotes(unittest.TestCase):
    def test_valid_widget(self):
        markup = _widget('NASDAQ', 'AAPL')
        self.assertIn('NASDAQ:AAPL|1D', markup)
        self.assertIn('por TradingView', markup)
        self.assertIn('https://s3.tradingview.com/external-embedding/embed-widget-symbol-overview.js', markup)
        for exchange, symbol in [('OTC', 'AAPL'), ('NASDAQ', '<img>'), ('NASDAQ', 'AAPL/../../'), ('NASDAQ', 'AAPL&url=x')]:
            with self.assertRaises(ValueError):
                _widget(exchange, symbol)

    def test_preset_symbols_and_historical_yield(self):
        for group, options in _ASSETS.items():
            for exchange, ticker in options.values():
                self.assertIn(f'{exchange}:{ticker}|1D', _widget(exchange, ticker))
        self.assertIn('Rendimiento de IRLTLT01ESM156N', _widget('FRED','IRLTLT01ESM156N'))
        with self.assertRaises(ValueError):
            _widget('FRED', 'NOT_AN_APPROVED_PRESET')

    def test_maps_use_only_curated_widgets_with_attribution(self):
        for key, script in zip(_MARKET_MAPS, ('stock-heatmap', 'crypto-coins-heatmap', 'forex-cross-rates'), strict=True):
            markup = _heatmap(key)
            self.assertIn(f'embed-widget-{script}.js', markup)
            self.assertIn('por TradingView', markup)
            self.assertNotIn('api.massive.com', markup)
        with self.assertRaises(ValueError):
            _heatmap('Unknown')

    def test_vendor_document_isolated(self):
        t = Frame()
        t.feed(_isolated(_widget('NASDAQ','AAPL'), 'TradingView', allow_popups=True))
        self.assertTrue(t.attrs['src'].startswith('data:text/html;base64,'))
        self.assertNotIn('srcdoc', t.attrs)
        self.assertIn('frame-src https://www.tradingview-widget.com', b64decode(t.attrs['src'].split(',',1)[1]).decode())
        self.assertNotIn('allow-top-navigation', t.attrs['sandbox'])
        self.assertEqual(t.attrs['referrerpolicy'], 'no-referrer')

    def test_key_form_cannot_load_widget_or_use_same_origin(self):
        markup = _BYOK.read_text(encoding='utf-8')
        t = Frame()
        t.feed(_isolated(markup, 'Massive'))
        self.assertEqual(t.attrs['sandbox'], 'allow-scripts')
        self.assertNotIn('src', t.attrs)
        self.assertIn('connect-src https://api.massive.com', t.attrs['srcdoc'])
        self.assertNotIn('localStorage', markup)
        self.assertNotIn('postMessage', markup)
        self.assertNotIn('apiKey=', markup)
        self.assertIn("credentials:'omit'", markup)


if __name__ == '__main__':
    unittest.main()
