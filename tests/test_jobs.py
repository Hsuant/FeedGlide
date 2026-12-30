import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import requests

from circle.config import Config, ConfigError, CrawlConfig, SubscriptionConfig
from circle.storage import write_json
from notify.members import digest
from notify.subscriptions import push_updates
from run import main, publish_circle
from tests.test_pipeline import ACTIVE, BLOG, FRIEND, RSS, response


class JobTests(unittest.TestCase):
    def setUp(self):
        self.settings = CrawlConfig(BLOG + '/list', 15)
        self.subscription = SubscriptionConfig(BLOG, 'example/repo', 'Blog', None,
                                               'sender@example.org', 'smtp.test', 587, True, 'test-only')
        self.enterContext(patch.dict(os.environ, GITHUB_STEP_SUMMARY='summary.md', GITHUB_OUTPUT='outputs.txt'))
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(temp.name)

    @patch('requests.Session.request')
    def test_empty_list_replaces_stale_data_but_bad_source_does_not(self, get):
        previous = {'article_data': [{'title': 'old'}]}
        write_json('all.json', previous)
        get.side_effect = [response(b'{}', 503), response(b'{}'),
                           response(b'{"version":"v1","content":[]}')]
        for error in (requests.HTTPError, ValueError):
            with self.assertRaises(error):
                publish_circle(self.settings)
            self.assertEqual(json.loads(Path('all.json').read_text()), previous)

        publish_circle(self.settings)
        data = json.loads(Path('all.json').read_text())
        self.assertEqual(data['article_data'], [])
        self.assertEqual(data['statistical_data']['article_num'], 0)
        self.assertEqual(json.loads(Path('errors.json').read_text()), [])
        self.assertEqual(get.call_count, 3)

    @patch('requests.Session.request')
    def test_invalid_config_prevents_every_job(self, get):
        Path('conf.yaml').write_text('spider_settings: {enable: true, json_url: invalid, article_count: 2}')
        with self.assertRaises(ConfigError):
            main()
        get.assert_not_called()
        self.assertFalse(Path('all.json').exists())
        report = json.loads(Path('state/run.json').read_bytes())
        self.assertEqual((report['status'], report['stage']), ('failed', 'config'))

    @patch('requests.Session.request', side_effect=requests.Timeout('private-value'))
    def test_source_failure_reports_only_error_type(self, get):
        with patch('run.load_config', return_value=Config(self.settings, None)):
            with self.assertLogs(level='ERROR'):
                self.assertFalse(main())
        report = json.loads(Path('state/run.json').read_bytes())
        self.assertEqual((report['status'], report['stage'], report['error']), ('failed', 'crawl', 'Timeout'))
        self.assertNotIn('private-value', str(report))
        self.assertIsNone(report['crawl']['published'])

    @patch.dict(os.environ, GITHUB_REPOSITORY='alice/circle', SMTP_EMAIL='alice@example.org',
                SMTP_PWD='test-only', clear=True)
    @patch('run.push_updates', return_value=True)
    @patch('circle.crawl.get_json', return_value={'version': 'v1', 'content': []})
    @patch('run.get_json')
    def test_shared_site_for_page_and_subscription(self, get, friends, push):
        Path('conf.yaml').write_text('''
spider_settings: {enable: true, article_count: 1, json_url: https://assets.test/active.json}
rss_subscribe: {enable: true}
smtp: {server: smtp.test, port: 587, use_tls: true}
''')
        site = {'title': 'Test', 'link': BLOG, 'rss': BLOG + '/feed', 'issues_repo': 'blog/apply'}
        get.return_value = dict(site, links='javascript:bad', ignored='unused')
        self.assertTrue(main())
        get.assert_called_once_with('https://assets.test/site.json')
        self.assertEqual(json.loads(Path('state/site.json').read_bytes()), site)
        sub = push.call_args.args[0]
        self.assertEqual((sub.title, sub.blog, push.call_args.kwargs['rss']), ('Test', BLOG, BLOG + '/feed'))
        os.environ['BLOG_URL'] = 'https://local.test'
        self.assertTrue(main())
        self.assertEqual(push.call_args.args[0].blog, 'https://local.test')
        self.assertIsNone(push.call_args.kwargs['rss'])
        get.side_effect = requests.Timeout()
        with self.assertLogs(level='WARNING'):
            self.assertTrue(main())
        self.assertEqual(json.loads(Path('state/site.json').read_bytes()), {})
        del os.environ['BLOG_URL']
        push.reset_mock()
        with self.assertLogs(level='ERROR'):
            self.assertFalse(main())
        push.assert_not_called()
        self.assertTrue(Path('all.json').is_file())

    def test_failed_serialization_preserves_snapshot(self):
        write_json('all.json', [])
        with self.assertRaises(TypeError):
            write_json('all.json', [object()])
        self.assertEqual(Path('all.json').read_text(), '[]')
        self.assertEqual(list(Path().iterdir()), [Path('all.json')])

    @patch('requests.Session.request')
    def test_real_config_and_mixed_results(self, get):
        Path('conf.yaml').write_text("""
spider_settings:
  enable: true
  json_url: https://site.test/list
  article_count: 1
specific_RSS:
  - name: offline
    url: https://offline.test/feed
""", encoding='utf-8')
        source = {'friends': [FRIEND, ['offline', 'https://offline.test', '']]}

        def retrieve(method, url, **kwargs):
            if url == 'https://site.test/list':
                return response(json.dumps(source).encode())
            if url == 'https://offline.test/feed':
                raise requests.Timeout()
            self.assertEqual(url, BLOG + '/atom.xml')
            return response(RSS)

        get.side_effect = retrieve
        with self.assertLogs(level='WARNING'):
            main()
        report = json.loads(Path('state/run.json').read_bytes())
        metrics = report['crawl']
        self.assertEqual(report['status'], 'partial')
        self.assertEqual((metrics['active'], metrics['failed'], metrics['sites']), (1, 1, 2))
        self.assertEqual(metrics['success_percent'], 50)
        self.assertEqual(metrics['failures'], {'timeout': 1})
        self.assertEqual((metrics['feed_requests'], metrics['published']), (2, 1))
        self.assertGreaterEqual(report['duration_seconds'], metrics['duration_seconds'])
        self.assertEqual(json.loads(Path('errors.json').read_bytes()), source['friends'][1:])

    @patch('requests.Session.request', side_effect=requests.Timeout())
    def test_subscription_failure_without_crawler(self, get):
        with patch('run.load_config', return_value=Config(None, self.subscription)), self.assertLogs(level='WARNING'):
            self.assertFalse(main())
        report = json.loads(Path('state/run.json').read_bytes())
        self.assertEqual(report['status'], 'failed')
        self.assertEqual(report['stage'], 'subscription')
        self.assertNotIn('crawl', report)
        self.assertNotIn('test-only', str(report))

    @patch('requests.Session.request')
    def test_merge_failure_keeps_local_output(self, get):
        settings = CrawlConfig(self.settings.url, 1, BLOG)
        get.side_effect = [response(json.dumps(ACTIVE).encode()), response(RSS),
                           response(b'', 503), response(b'', 503)]
        with patch('run.load_config', return_value=Config(settings, None)), self.assertLogs(level='WARNING'):
            main()
        report = json.loads(Path('state/run.json').read_bytes())
        self.assertEqual(report['warnings'], ['merge'])
        self.assertEqual(report['crawl']['success_percent'], 100)
        self.assertEqual(report['crawl']['published'], 1)

    @patch('requests.Session.request')
    def test_feed_cache_reused_replaced_and_pruned(self, get):
        cache = Path('state/feed_cache.json')
        cache.parent.mkdir()
        cache.write_text('bad json')
        source = response(json.dumps(ACTIVE).encode())
        get.side_effect = [
            source, response(b'', 404), response(RSS),
            source, response(RSS),
            source, response(b'<html/>'), response(RSS),
            source, response(RSS),
            response(b'{"version":"v1","content":[]}'),
        ]
        with patch('run.load_config', return_value=Config(self.settings, None)) as load:
            main()
            self.assertEqual(json.loads(cache.read_text()), {BLOG: BLOG + '/rss.xml'})
            main()
            metrics = json.loads(Path('state/run.json').read_bytes())['crawl']
            self.assertEqual((metrics['cache_hits'], metrics['feed_requests']), (1, 1))
            main()
            self.assertEqual(json.loads(cache.read_text()), {BLOG: BLOG + '/atom.xml'})
            load.return_value = Config(CrawlConfig(self.settings.url, 15, feeds={FRIEND[0]: BLOG + '/custom'}), None)
            main()
            main()
        self.assertEqual(json.loads(cache.read_text()), {})
        self.assertIsNone(json.loads(Path('state/run.json').read_bytes())['crawl']['success_percent'])
        urls = [c.kwargs.get('url') or c.args[1] for c in get.call_args_list]
        self.assertEqual([url for url in urls if url != self.settings.url],
                         [BLOG + path for path in ('/atom.xml', '/rss.xml', '/rss.xml',
                                                   '/rss.xml', '/atom.xml', '/custom')])

    @patch('requests.Session.request')
    def test_optional_merge_updates_all_counts(self, get):
        settings = CrawlConfig(self.settings.url, 15, BLOG, {FRIEND[0]: BLOG + '/custom'})
        article = dict(title='Remote', author='A', link=BLOG, created='2025-01-02 03:04')
        get.side_effect = [
            response(json.dumps(ACTIVE).encode()), response(b'', 404),
            response(json.dumps({'article_data': [article, article]}).encode()), response(b'[]')
        ]
        with self.assertLogs(level='WARNING'), patch('run.load_config', return_value=Config(settings, None)):
            main()
        report = json.loads(Path('state/run.json').read_bytes())
        self.assertEqual(report['status'], 'partial')
        self.assertEqual(report['crawl']['failures'], {'http_404': 1})
        self.assertEqual(report['crawl']['success_percent'], 0)
        self.assertEqual(report['crawl']['published'], 1)
        self.assertEqual(report['crawl']['articles'], 0)
        self.assertIn('partial', Path('summary.md').read_text(encoding='utf-8'))
        data = json.loads(Path('all.json').read_text())
        self.assertEqual(data['article_data'], [article])
        stats = data['statistical_data']
        self.assertEqual((stats['active_num'], stats['error_num'], stats['article_num']), (1, 0, 1))
        self.assertEqual(json.loads(Path('errors.json').read_text()), [])

    def confirmed(self, *addresses):
        records = {digest(email): {'issue': f'https://github.com/example/repo/issues/{i}', 'confirmed': True}
                   for i, email in enumerate(addresses, 1)}
        write_json('state/subscribers.json', records)
        write_json('state/last_articles.json', {'seen': []})

    @patch('notify.sender.smtplib.SMTP')
    @patch('requests.Session.request')
    def test_legacy_history_and_failed_subscriber_lookup(self, get, smtp):
        path = Path('state/last_articles.json')
        write_json('state/subscribers.json', {digest('retry@example.org'): {
            'issue': 'https://github.com/example/repo/issues/1', 'confirmed': True}})
        write_json('rss_subscribe/last_articles.json', {'articles': [{'link': BLOG + '/old'}]})
        issues = response(json.dumps([{'number': 1, 'title': '[邮箱订阅] retry@example.org'}]).encode())
        get.side_effect = [response(RSS), issues, response(RSS), response(b'', 503),
                           response(RSS), issues]
        send = smtp.return_value.__enter__.return_value.sendmail
        send.side_effect = [OSError(), None]
        with self.assertLogs(level='ERROR'):
            push_updates(self.subscription)
            first = path.read_bytes()
            self.assertEqual(list(json.loads(first)['pending']), [BLOG + '/new'])
            push_updates(self.subscription)
            self.assertEqual(path.read_bytes(), first)
        push_updates(self.subscription)
        self.assertEqual(send.call_count, 2)
        self.assertEqual(json.loads(path.read_bytes())['pending'], {})

    @patch('notify.sender.smtplib.SMTP')
    @patch('requests.Session.request')
    def test_subscription_retries_and_skips_sent_articles(self, get, smtp):
        history = Path('state/last_articles.json')
        self.confirmed('test@example.org')
        issue = {'number': 1, 'title': '[邮箱订阅] test@example.org'}
        issues = response(json.dumps([issue, issue]).encode())
        get.side_effect = [response(RSS), issues, response(RSS), issues, response(RSS), issues]
        send = smtp.return_value.__enter__.return_value.sendmail
        send.side_effect = OSError()
        with self.assertLogs(level='ERROR') as logs:
            push_updates(self.subscription)
        self.assertNotIn('test-only', str(logs.output))
        self.assertNotIn('test@example.org', str(logs.output))
        state = json.loads(history.read_text())
        self.assertEqual(len(state['pending']), 2)
        self.assertNotIn('test@example.org', history.read_text())
        send.side_effect = None
        push_updates(self.subscription)
        self.assertEqual(len(json.loads(history.read_text())['seen']), 2)
        push_updates(self.subscription)
        self.assertEqual(send.call_count, 4)
        self.assertEqual(get.call_count, 6)

    @patch('notify.sender.smtplib.SMTP')
    @patch('requests.Session.request')
    def test_retry_only_failed_pairs_even_if_feed_is_empty(self, get, smtp):
        addresses = ['a@example.org', 'b@example.org', 'c@example.org']

        self.confirmed(*addresses)

        def issues(emails):
            return response(json.dumps([{'number': i, 'title': '[邮箱订阅] ' + e} for i, e in enumerate(emails, 1)]).encode())

        empty = response(b'<rss version="2.0"><channel/></rss>')
        get.side_effect = [response(RSS), issues(addresses), empty, issues(addresses[:2]),
                           response(RSS), issues(addresses[:2]), response(RSS), issues(addresses[:2])]
        send = smtp.return_value.__enter__.return_value.sendmail
        send.side_effect = [None, OSError(), OSError(), None, None, None, OSError(), OSError()]
        with self.assertLogs(level='ERROR'):
            for _ in range(4):
                push_updates(self.subscription)
        self.assertEqual([call.args[1] for call in send.call_args_list],
                         addresses * 2 + [addresses[1]] * 2)
        state = json.loads(Path('state/last_articles.json').read_text())
        self.assertFalse(state.get('pending'))
        self.assertEqual(get.call_count, 8)

    @patch('run.push_updates', return_value=True)
    def test_crawl_exception_does_not_skip_subscriptions(self, push):
        with patch('run.load_config', return_value=Config(self.settings, self.subscription)), \
                patch('circle.crawl.get_json', side_effect=requests.Timeout()), self.assertLogs(level='ERROR'):
            self.assertFalse(main())
        push.assert_called_once()
        report = json.loads(Path('state/run.json').read_bytes())
        self.assertEqual(report['stage'], 'crawl')
        self.assertIsNone(report['crawl']['published'])

    @patch('run.push_updates', side_effect=ValueError('private-value'))
    def test_subscription_exception_keeps_publishable_empty_snapshot(self, push):
        with patch('run.load_config', return_value=Config(self.settings, self.subscription)), \
                patch('circle.crawl.get_json', return_value={'version': 'v1', 'content': []}), \
                self.assertLogs(level='ERROR'):
            self.assertFalse(main())
        report = json.loads(Path('state/run.json').read_bytes())
        self.assertEqual(report['status'], 'partial')
        self.assertEqual(report['crawl']['published'], 0)
        self.assertEqual(Path('outputs.txt').read_text(), 'published=true\n')
        self.assertNotIn('private-value', str(report))
        self.assertEqual(json.loads(Path('all.json').read_bytes())['article_data'], [])

    @patch('run.push_updates', return_value=False)
    def test_both_failures_retained_in_report(self, push):
        with patch('run.load_config', return_value=Config(self.settings, self.subscription)), \
                patch('circle.crawl.get_json', side_effect=requests.Timeout()), self.assertLogs(level='ERROR'):
            self.assertFalse(main())
        report = json.loads(Path('state/run.json').read_bytes())
        self.assertEqual(report['errors'], {'crawl': 'Timeout', 'subscription': 'delivery_failed'})
        self.assertFalse(Path('outputs.txt').exists())
