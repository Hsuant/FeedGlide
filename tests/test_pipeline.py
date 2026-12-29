import json
import unittest
from unittest.mock import patch

import requests

from circle import crawl
from circle.aggregate import aggregate, article_site
from circle.config import CrawlConfig
from circle.feeds import FeedReader


BLOG = 'https://example.org'
FRIEND = ['小站', BLOG, BLOG + '/a.png']
ACTIVE = {'version': 'v1', 'content': [
    {'title': FRIEND[0], 'link': BLOG, 'avatar': FRIEND[2], 'descr': '描述'}
]}
RSS = b"""<rss version="2.0"><channel><title>Example</title>
<item><title>Undated</title><link>https://example.org/old</link></item>
<item><title>New</title><link>https://example.org/new</link>
<pubDate>Mon, 11 Mar 2024 18:08:32 +0000</pubDate></item>
</channel></rss>"""


def response(content, status=200):
    result = requests.Response()
    result.status_code = status
    result._content = content
    return result


class PipelineTests(unittest.TestCase):
    @patch('requests.Session.get')
    def test_atom_uses_updated_and_skips_unsafe_links(self, get):
        get.return_value = response(b"""<feed xmlns="http://www.w3.org/2005/Atom">
          <entry><published>bad</published><updated>2025-01-01T01:30:00Z</updated>
          <link href="http://localhost:4000/post?id=1"/></entry>
          <entry><link href="javascript:void(0)"/></entry>
        </feed>""")
        feed = FeedReader(requests.Session()).read(BLOG)
        self.assertEqual(len(feed.articles), 1)
        self.assertEqual(feed.articles[0]['published'], '2025-01-01 09:30')
        self.assertEqual(feed.articles[0]['link'], BLOG + '/post?id=1')

    @patch('requests.Session.get', return_value=response(b'<rss version="2.0"><channel/></rss>'))
    def test_empty_feed_is_active(self, get):
        result = crawl.process_friend(FRIEND, requests.Session(), 5)
        self.assertTrue(result.success)
        self.assertEqual(result.articles, [])

    @patch('requests.Session.get', return_value=response(RSS))
    def test_single_download_and_undated_entry(self, get):
        result = crawl.process_friend(FRIEND, requests.Session(), 2)
        self.assertEqual([a['created'] for a in result.articles], ['2024-03-12 02:08', ''])
        get.assert_called_once()

    @patch('requests.Session.get', side_effect=[response(b'<html>404</html>'), response(RSS)])
    def test_html_is_not_a_feed(self, get):
        result = crawl.process_friend(FRIEND, requests.Session(), 1)
        self.assertEqual([a['title'] for a in result.articles], ['New'])
        self.assertEqual(get.call_args.args[0], BLOG + '/rss.xml')

    @patch('requests.Session.get', return_value=response(RSS, 404))
    def test_bad_specific_feed_is_an_error(self, get):
        with self.assertLogs(level='WARNING'):
            result = crawl.process_friend(FRIEND, requests.Session(), 5, BLOG + '/custom')
        self.assertFalse(result.success)
        get.assert_called_once()

    @patch('requests.Session.request')
    def test_active_and_legacy_same_output(self, get):
        for source in (ACTIVE, {'friends': [FRIEND]}):
            with self.subTest(source=source):
                get.side_effect = [response(json.dumps(source).encode()), response(RSS)]
                friends, articles, errors = crawl.collect(CrawlConfig(BLOG, 1), None, None)
                data = aggregate(len(friends), articles, errors)
                self.assertEqual(errors, [])
                self.assertEqual(data['statistical_data']['article_num'], 1)
                self.assertEqual(data['article_data'], [dict(
                    author='小站', site=BLOG, avatar=FRIEND[2], title='New',
                    link=BLOG + '/new', created='2024-03-12 02:08'
                )])

    def test_final_count_for_small_merged_list(self):
        article = dict(link=BLOG, created='2024-01-01 00:00')
        self.assertEqual(aggregate(1, [article, article], [])['statistical_data']['article_num'], 1)

    @patch('requests.Session.request', return_value=response(b'{"version":"v1","content":[]}'))
    def test_empty_snapshot_does_not_probe_feeds(self, get):
        friends, articles, errors = crawl.collect(CrawlConfig(BLOG, 1), None, None)
        data = aggregate(len(friends), articles, errors)
        self.assertEqual((data['article_data'], errors), ([], []))
        self.assertEqual(data['statistical_data']['friends_num'], 0)
        get.assert_called_once()

    def test_invalid_snapshot_is_not_empty(self):
        for source in (None, {}, {'version': 'v2', 'content': []},
                       {'version': 'v1', 'content': [{}]}, {'friends': [['broken']]},
                       {'friends': [['name', 'https://', '']]}):
            with self.subTest(source=source), self.assertRaises(ValueError):
                crawl.load_friends(source)

    def test_author_filter_keeps_older_posts_of_top_authors(self):
        articles = [dict(site=BLOG, link=f'{BLOG}/{i}', author='A', created='2025-01-01 00:00')
                    for i in range(150)]
        articles.extend([dict(site='https://other.test', link='https://other.test/a', author='A'),
                         dict(site=BLOG, link=BLOG + '/old', author='A')])
        result = aggregate(2, articles, [])
        self.assertEqual(result['statistical_data']['article_num'], 151)
        self.assertEqual({a['site'] for a in result['article_data']}, {BLOG})

    def test_duplicate_sites_keep_first_entry_and_different_paths(self):
        other = ['other', BLOG + '/blog/', '']
        self.assertEqual(crawl.load_friends({'friends': [
            FRIEND, ['alias', 'https://EXAMPLE.org:443/?ref=x', ''], other
        ]}), [FRIEND, other])

    @patch('requests.Session.get')
    def test_invalid_entries_fall_back_but_recoverable_feed_is_kept(self, get):
        get.side_effect = [response(b'<rss version="2.0"><channel><item/></channel></rss>'),
                           response(RSS.removesuffix(b'</rss>'))]
        with self.assertLogs(level='WARNING'):
            result = FeedReader(requests.Session()).read(BLOG)
        self.assertEqual((result.attempts, len(result.articles)), (2, 2))

    def test_legacy_article_origin_matches_normalized_site(self):
        self.assertEqual(article_site({'link': 'https://EXAMPLE.org:443?post=1'}), BLOG)
        self.assertEqual(article_site({'link': BLOG + '/post', 'site': BLOG + '/blog/'}), BLOG + '/blog')
