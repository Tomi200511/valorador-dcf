import unittest
from html.parser import HTMLParser

from mercado_inicio import _index_board, _news_board, _stocks_board


class _Tags(HTMLParser):
    def __init__(self, markup):
        super().__init__()
        self.tags = []
        self.feed(markup)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def attrs(self, tag):
        return [attrs for name, attrs in self.tags if name == tag]


class TestMarketHome(unittest.TestCase):
    def test_index_cards_are_fixed_attributed_and_identify_proxies(self):
        markup = _index_board()
        tags = _Tags(markup)
        self.assertEqual(len(tags.attrs('article')), 5)
        self.assertEqual(markup.count('por TradingView'), 5)
        self.assertEqual(markup.count('Referencia CFD'), 2)
        self.assertEqual(markup.count('Cierre diario'), 2)
        self.assertEqual(markup.count('"dateRange":"3M"'), 5)
        self.assertTrue(all(tag['src'].startswith('https://s3.tradingview.com/') for tag in tags.attrs('script')))

    def test_current_news_widget_has_fallback_without_scraping_or_app_api(self):
        html = _news_board()
        tags = _Tags(html)
        self.assertEqual(tags.attrs('tv-news-feed')[0]['news-type'], 'top-stories')
        self.assertEqual(tags.attrs('script')[0]['type'], 'module')
        self.assertEqual(tags.attrs('a')[0]['href'], 'https://www.tradingview.com/news-flow/')
        self.assertNotIn('embed-widget-timeline.js', html)
        for markup in (html, _index_board(), _stocks_board()):
            self.assertIn("form-action 'none'", markup)
            self.assertNotIn('api.massive.com', markup)
            self.assertNotIn('<form', markup)

    def test_stock_board_is_curated_not_universe_ranking(self):
        html = _stocks_board()
        self.assertEqual(html.count('NASDAQ:'), 6)
        self.assertIn('por TradingView', html)


if __name__ == '__main__':
    unittest.main()
