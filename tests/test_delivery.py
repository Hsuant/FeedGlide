import json
import os
import smtplib
import unittest
from email import message_from_string
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from circle.config import SubscriptionConfig
from circle.storage import write_json
from notify.members import digest
from notify.sender import Mailer
from notify.subscriptions import push_updates
from tests.test_pipeline import BLOG, RSS, response


def issue(number=1, email='first@example.org'):
    return {'number': number, 'title': '[邮箱订阅] ' + email, 'user': {'id': number}}


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        self.config = SubscriptionConfig(BLOG, 'demo/repo', 'Test', None, 'sender@example.org',
                                         'smtp.test', 587, True, 'test')
        self.issues = [issue()]
        self.comments = []
        self.feed = RSS
        self.smtp = self.enterContext(patch('notify.sender.smtplib.SMTP')).return_value.__enter__.return_value
        self.send = self.smtp.sendmail
        self.enterContext(patch('requests.Session.request', side_effect=self.http))
        self.enterContext(patch('secrets.token_hex', return_value='abc123'))

    def http(self, method, url, **kwargs):
        if url.startswith(BLOG):
            return response(self.feed)
        return response(json.dumps(self.comments if '/comments' in url else self.issues).encode())

    def test_legacy_recipient_needs_confirmation_and_author_match(self):
        write_json('state/last_articles.json', {'articles': [{'link': BLOG + '/old'}]})
        push_updates(self.config)
        self.assertEqual(self.send.call_count, 1)
        msg = message_from_string(self.send.call_args.args[2])
        self.assertIn('abc123', msg.get_payload(decode=True).decode())
        self.assertNotIn('abc123', Path('state/subscribers.json').read_text())
        self.comments = [{'user': {'id': 99}, 'body': '确认 abc123'}]
        self.feed = RSS.replace(b'/new', b'/second')
        push_updates(self.config)
        self.assertEqual(self.send.call_count, 1)
        self.comments[0]['user']['id'] = 1
        self.feed = RSS.replace(b'/new', b'/third')
        push_updates(self.config)
        self.assertEqual(self.send.call_count, 2)
        msg = message_from_string(self.send.call_args.args[2])
        self.assertIn('/issues/1', msg.get_payload(decode=True).decode())
        self.issues = []
        self.feed = RSS.replace(b'/new', b'/fourth')
        push_updates(self.config)
        self.assertEqual(self.send.call_count, 2)
        self.assertEqual(json.loads(Path('state/subscribers.json').read_bytes()), {})

    def test_missing_history_baselines_then_sends_all_new_and_no_replays(self):
        self.comments = [{'user': {'id': 1}, 'body': '确认 abc123'}]
        push_updates(self.config)
        Path('state/last_articles.json').unlink()
        push_updates(self.config)
        self.send.reset_mock()
        for links, expected in [('ABCDEF', 6), ('FGHIJK', 5), ('ABCDE', 0)]:
            self.feed = ('<rss version="2.0"><channel>' + ''.join(
                f'<item><title>{i}</title><link>{BLOG}/{i}</link></item>' for i in links
            ) + '</channel></rss>').encode()
            push_updates(self.config)
            self.assertEqual(self.send.call_count, expected)
            self.send.reset_mock()

    def test_expired_challenge_and_pending_article_wait_for_new_application(self):
        write_json('state/last_articles.json', {'pending': {
            BLOG: {'article': {}, 'recipients': [digest('first@example.org')], 'attempts': 1}
        }})
        with patch('notify.members.time.time', return_value=1):
            push_updates(self.config)
        self.assertFalse(json.loads(Path('state/last_articles.json').read_bytes())['pending'])
        self.comments = [{'user': {'id': 1}, 'body': '确认 abc123'}]
        self.feed = RSS.replace(b'/new', b'/later')
        push_updates(self.config)
        self.assertEqual(self.send.call_count, 1)
        self.issues = [issue(2)]
        push_updates(self.config)
        self.assertEqual(self.send.call_count, 2)
        msg = message_from_string(self.send.call_args.args[2])
        self.assertIn('/issues/2', msg.get_payload(decode=True).decode())

    def test_confirmation_retries_are_bounded_and_permanent_refusal_stops(self):
        self.issues = [issue(), issue(2, 'second@example.org')]

        def reject(sender, address, body):
            if address.startswith('first'):
                raise OSError()
            raise smtplib.SMTPRecipientsRefused({address: (550, b'not found')})

        self.send.side_effect = reject
        with self.assertLogs(level='ERROR'):
            for _ in range(4):
                push_updates(self.config)
        self.assertEqual([call.args[1] for call in self.send.call_args_list],
                         ['first@example.org', 'second@example.org', 'first@example.org', 'first@example.org'])

    def test_changed_email_requires_new_confirmation(self):
        self.comments = [{'user': {'id': 1}, 'body': '确认 abc123'}]
        push_updates(self.config)
        push_updates(self.config)
        self.issues = [issue(1, 'changed@example.org')]
        self.feed = RSS.replace(b'/new', b'/later')
        push_updates(self.config)
        self.assertEqual(self.send.call_count, 2)
        self.assertEqual(self.send.call_args.args[1], 'changed@example.org')
        records = json.loads(Path('state/subscribers.json').read_bytes())
        self.assertNotIn(digest('first@example.org'), records)
        self.assertIn('proof', records[digest('changed@example.org')])

    def test_invalid_address_does_not_stop_next_recipient(self):
        self.issues = [issue(1, '示例@example.org'), issue(2, 'valid@example.org')]
        with self.assertLogs(level='WARNING'):
            push_updates(self.config)
        self.assertEqual([call.args[1] for call in self.send.call_args_list], ['valid@example.org'])

    def test_duplicate_issue_cannot_displace_pending_or_confirmed(self):
        push_updates(self.config)
        self.issues.insert(0, issue(2))
        push_updates(self.config)
        self.assertEqual(self.send.call_count, 1)
        self.comments = [{'user': {'id': 1}, 'body': '确认 abc123'}]
        push_updates(self.config)
        self.feed = RSS.replace(b'/new', b'/next')
        push_updates(self.config)
        record = json.loads(Path('state/subscribers.json').read_bytes())[digest('first@example.org')]
        self.assertEqual(record, {'issue': 'https://github.com/demo/repo/issues/1', 'confirmed': True})
        self.assertEqual(self.send.call_count, 2)

    def test_failed_second_page_has_no_mail_side_effects(self):
        first = response(json.dumps(self.issues).encode())
        first.headers['Link'] = '<https://api.github.com/next>; rel="next"'
        with patch('notify.members.requests.get', side_effect=[first, response(b'', 503)]), self.assertLogs(level='ERROR'):
            self.assertFalse(push_updates(self.config))
        self.send.assert_not_called()
        self.assertFalse(Path('state/subscribers.json').exists())

    def test_smtp_reply_codes_and_authentication(self):
        mailer = Mailer(self.config)
        with self.assertLogs(level='ERROR'):
            for code, expected in [(450, 'retry'), (554, 'rejected')]:
                self.send.side_effect = smtplib.SMTPDataError(code, b'error')
                self.assertEqual(mailer.send('a@example.org', 'subject', 'message'), expected)
            self.issues.append(issue(2, 'other@example.org'))
            self.smtp.login.side_effect = smtplib.SMTPAuthenticationError(535, b'denied')
            self.smtp.login.reset_mock()
            self.assertFalse(push_updates(self.config))
            self.smtp.login.assert_called_once()

    def test_challenge_survives_later_smtp_failure(self):
        self.issues.append(issue(2, 'other@example.org'))
        self.send.side_effect = [None, smtplib.SMTPAuthenticationError(535, b'denied')]
        with self.assertLogs(level='ERROR'):
            self.assertFalse(push_updates(self.config))
        records = json.loads(Path('state/subscribers.json').read_bytes())
        self.assertIn('proof', records[digest('first@example.org')])
        self.assertNotIn('abc123', str(records))

    @patch.dict(os.environ, FCL_REQUIRE_REGISTRY='true')
    def test_missing_production_registry_pauses_delivery(self):
        with self.assertLogs(level='ERROR'):
            self.assertFalse(push_updates(self.config))
        self.send.assert_not_called()
        self.assertFalse(Path('state/subscribers.json').exists())
        write_json('state/subscribers.json', {})
        self.assertTrue(push_updates(self.config))
        self.send.assert_called_once()

    def test_comment_lookup_failure_before_new_confirmation_keeps_state(self):
        push_updates(self.config)
        path = Path('state/subscribers.json')
        previous = path.read_bytes()
        self.send.reset_mock()
        self.issues.insert(0, issue(2, 'other@example.org'))
        with patch('notify.members.requests.get', side_effect=[
            response(json.dumps(self.issues).encode()), response(b'', 503)
        ]), self.assertLogs(level='ERROR'):
            self.assertFalse(push_updates(self.config))
        self.send.assert_not_called()
        self.assertEqual(path.read_bytes(), previous)

    def test_auth_error_does_not_consume_article_attempts(self):
        self.comments = [{'user': {'id': 1}, 'body': '确认 abc123'}]
        push_updates(self.config)
        push_updates(self.config)
        self.feed = RSS.replace(b'/new', b'/later')
        self.smtp.login.side_effect = smtplib.SMTPAuthenticationError(535, b'bad credentials')
        with self.assertLogs(level='ERROR'):
            self.assertFalse(push_updates(self.config))
        state = json.loads(Path('state/last_articles.json').read_bytes())
        self.assertEqual(list(state['pending'][BLOG + '/later']['targets'].values()), [0])
        self.smtp.login.side_effect = None
        self.assertTrue(push_updates(self.config))
        self.assertEqual(self.send.call_count, 2)

    def test_later_unsubscribed_target_removed_while_first_retries(self):
        key = digest('first@example.org')
        write_json('state/subscribers.json', {key: {
            'confirmed': True, 'issue': 'https://github.com/demo/repo/issues/1'}})
        article = dict(title='Old', link=BLOG, summary='', published='')
        write_json('state/last_articles.json', {'seen': [BLOG], 'pending': {
            BLOG: {'article': article, 'targets': {key: 0, 'unsubscribed': 1}}
        }})
        self.feed = b'<rss version="2.0"><channel/></rss>'
        self.send.side_effect = OSError()
        with self.assertLogs(level='ERROR'):
            self.assertFalse(push_updates(self.config))
        state = json.loads(Path('state/last_articles.json').read_bytes())
        self.assertEqual(state['pending'][BLOG]['targets'], {key: 1})
