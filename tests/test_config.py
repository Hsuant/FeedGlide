import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import yaml

from circle.config import ConfigError, load_config


class ConfigTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'conf.yaml'
        self.raw = {
            'spider_settings': {'enable': True, 'json_url': 'https://site.test/list', 'article_count': 5},
            'rss_subscribe': {'enable': False, 'your_blog_url': 'https://site.test',
                              'website_info': {'title': 'Blog'}},
            'smtp': {'server': 'smtp.test', 'port': 587, 'use_tls': True},
        }

    def load(self):
        self.path.write_text(yaml.safe_dump(self.raw), encoding='utf-8')
        return load_config(self.path)

    def test_disabled_sections_need_no_secrets(self):
        self.raw = {'spider_settings': {'enable': True, 'json_url': 'https://site.test/list',
                                        'article_count': 0}, 'specific_RSS': None}
        config = self.load()
        self.assertIsNone(config.subscription)
        self.assertEqual(config.crawl.feeds, {})
        self.assertIsNone(config.crawl.merge_url)

    def test_invalid_crawler_fields(self):
        self.raw['rss_subscribe']['enable'] = False
        fields = [('enable', 'false'), ('article_count', True), ('article_count', -1),
                  ('json_url', 'https://'), ('json_url', 'https://site.test:99999'),
                  ('merge_result', {'enable': True, 'merge_json_url': '/bad'})]
        for key, value in fields:
            with self.subTest(key=key), patch.dict(self.raw['spider_settings'], {key: value}):
                with self.assertRaisesRegex(ConfigError, 'spider_settings.' + key):
                    self.load()

    def test_duplicate_feed_names(self):
        self.raw['specific_RSS'] = [{'name': 'a', 'url': 'https://site.test/rss'}] * 2
        with self.assertRaisesRegex(ConfigError, 'specific_RSS'):
            self.load()

    @patch.dict(os.environ, SMTP_PWD='test-secret', FCL_REPO='example/project')
    @patch.dict(os.environ, SMTP_EMAIL='sender@example.org')
    def test_subscription_and_environment(self):
        self.raw['rss_subscribe']['enable'] = True
        self.raw['rss_subscribe']['email_template'] = 'mail.html'
        (self.path.parent / 'mail.html').touch()
        settings = self.load().subscription
        self.assertEqual(settings.repo, 'example/project')
        self.assertEqual(settings.sender, 'sender@example.org')
        self.assertNotIn(settings.sender, repr(settings))
        self.assertNotIn('test-secret', repr(settings))
        self.assertEqual(Path(settings.template.filename), self.path.parent / 'mail.html')
        with patch.dict(os.environ, FCL_REPO='bad'):
            with self.assertRaisesRegex(ConfigError, 'FCL_REPO'):
                self.load()
        for key, value in [('use_tls', 'no'), ('port', 65536), ('email', 'old@example.org')]:
            with patch.dict(self.raw['smtp'], {key: value}), self.assertRaisesRegex(ConfigError, key):
                self.load()
        for address in ('', 'bad'):
            with patch.dict(os.environ, SMTP_EMAIL=address), self.assertRaisesRegex(ConfigError, 'SMTP_EMAIL'):
                self.load()

    @patch.dict(os.environ, SMTP_EMAIL='sender@example.org', SMTP_PWD='', FCL_REPO='example/project')
    def test_missing_template_and_password(self):
        self.raw['rss_subscribe'].update(enable=True, email_template='absent.html')
        with self.assertRaisesRegex(ConfigError, 'email_template'):
            self.load()
        self.raw['rss_subscribe']['email_template'] = None
        with self.assertRaisesRegex(ConfigError, 'SMTP_PWD'):
            self.load()

    def test_invalid_yaml_hides_input(self):
        self.path.write_text('bad: [private-value', encoding='utf-8')
        with self.assertRaises(ConfigError) as error:
            load_config(self.path)
        self.assertNotIn('private-value', str(error.exception))

    def test_duplicate_and_unknown_keys_are_rejected(self):
        self.path.write_text('spider_settings: {enable: true, enable: false}')
        with self.assertRaises(ConfigError):
            load_config(self.path)
        self.raw['spider_settings']['article_counts'] = 99
        with self.assertRaisesRegex(ConfigError, 'article_counts'):
            self.load()

    @patch.dict(os.environ, SMTP_PWD='test', FCL_REPO='demo/repo')
    def test_template_syntax_is_checked_before_jobs(self):
        self.raw['rss_subscribe'].update(enable=True, email_template='mail.html')
        (self.path.parent / 'mail.html').write_text('{% if %}')
        with self.assertRaisesRegex(ConfigError, 'email_template'):
            self.load()

    def test_site_specific_overrides_are_immutable(self):
        self.raw['specific_RSS'] = [{'site': 'https://SITE.test/', 'url': 'https://cdn.test/feed'}]
        config = self.load()
        self.assertEqual(config.crawl.feeds['https://site.test'], 'https://cdn.test/feed')
        with self.assertRaises(TypeError):
            config.crawl.feeds['any'] = 'changed'
