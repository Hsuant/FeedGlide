import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import requests

from circle.config import Config, CrawlConfig
from circle.storage import write_json
from run import main, publish_circle
from tests.test_pipeline import ACTIVE, BLOG, FRIEND, RSS, response


class PublicationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        self.enterContext(patch.dict(os.environ, GITHUB_STEP_SUMMARY='summary.md', GITHUB_OUTPUT='outputs.txt'))
        self.config = CrawlConfig(BLOG + '/list', 2, feeds={FRIEND[0]: BLOG + '/feed'})
        self.source = response(json.dumps(ACTIVE).encode())
        self.previous = {'article_data': [{'title': 'previous'}]}
        write_json('all.json', self.previous)
        write_json('errors.json', [FRIEND])

    def assert_unchanged(self):
        self.assertEqual(json.loads(Path('all.json').read_bytes()), self.previous)
        self.assertEqual(json.loads(Path('errors.json').read_bytes()), [FRIEND])

    @patch('requests.Session.request')
    def test_all_timeout_preserves_snapshot(self, get):
        get.side_effect = [self.source, requests.Timeout()]
        with self.assertLogs(level='WARNING'):
            with patch('run.load_config', return_value=Config(self.config, None)):
                self.assertFalse(main())
        self.assert_unchanged()
        report = json.loads(Path('state/run.json').read_bytes())
        self.assertEqual(report['status'], 'failed')
        self.assertIsNone(report['crawl']['published'])
        self.assertFalse(Path('outputs.txt').exists())

    @patch('requests.Session.request')
    def test_partial_merge_does_not_hide_outage(self, get):
        settings = CrawlConfig(self.config.url, 2, BLOG, self.config.feeds)
        get.side_effect = [self.source, requests.Timeout(), response(b'', 503), response(b'[]')]
        with self.assertLogs(level='WARNING'):
            publish_circle(settings)
        self.assert_unchanged()

    def test_windows_temporary_lock_retries_without_removing_target(self):
        replace = Path.replace
        locked = PermissionError()
        locked.winerror = 5
        attempts = []

        def transient_lock(src, dst):
            attempts.append(dst)
            if len(attempts) == 1:
                raise locked
            self.assert_unchanged()
            return replace(src, dst)

        with patch.object(Path, 'replace', transient_lock):
            write_json('errors.json', [])
        self.assertEqual(len(attempts), 2)
        self.assertEqual(json.loads(Path('errors.json').read_bytes()), [])

    @patch('requests.Session.request')
    def test_second_replace_failure_rolls_back(self, get):
        get.side_effect = [self.source, response(RSS)]
        replace = Path.replace

        def fail_second(src, dst):
            if Path(dst) == Path('errors.json'):
                raise OSError('disk error')
            return replace(src, dst)

        with patch.object(Path, 'replace', fail_second), self.assertRaises(OSError):
            publish_circle(self.config)
        self.assert_unchanged()

    @patch('requests.Session.request')
    def test_dedupe_before_limit_and_between_sites(self, get):
        feed = RSS.replace(b'<item>', b'<item><link>https://example.org/new</link></item><item>')
        source = {'friends': [FRIEND, [FRIEND[0], 'https://other.test', '']]}
        get.side_effect = [response(json.dumps(source).encode()), response(feed), response(feed)]
        publish_circle(self.config)
        data = json.loads(Path('all.json').read_bytes())
        self.assertEqual([a['link'] for a in data['article_data']], [BLOG + '/new', BLOG + '/old'])
        self.assertEqual(data['statistical_data']['article_num'], 2)

    @patch('requests.Session.request')
    def test_truncated_feed_does_not_erase_snapshot(self, get):
        get.side_effect = [self.source, response(b'<rss version="2.0"><channel><item><title>cut')]
        with self.assertLogs(level='WARNING'):
            self.assertFalse(publish_circle(self.config))
        self.assert_unchanged()
