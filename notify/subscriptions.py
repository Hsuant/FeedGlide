import json
import logging
import os
import smtplib

import requests

from circle.feeds import FeedReader
from circle.storage import state_file, write_json
from .members import SubscriberRegistry
from .sender import MAX_ATTEMPTS, Mailer

HISTORY_LIMIT = 1000


class ArticleHistory:
    """保留最近的已处理链接，待投递记录单独按收件人计数。"""

    def __init__(self):
        self.path = state_file('last_articles.json')
        self.initial = not self.path.exists()
        state = {} if self.initial else json.loads(self.path.read_bytes())
        self.seen = state['seen'] if 'seen' in state else [a['link'] for a in state.get('articles', [])]
        self.pending = state.get('pending', {})
        for job in self.pending.values():
            if 'recipients' in job:
                job['targets'] = dict.fromkeys(job.pop('recipients'), job.pop('attempts', 0))

    def queue(self, articles, recipients):
        known = set(self.seen)
        for article in articles:
            link = article['link']
            if not self.initial and recipients and link not in known and link not in self.pending:
                self.pending[link] = {'article': article, 'targets': dict.fromkeys(recipients, 0)}
        links = [a['link'] for a in articles]
        self.seen = list(dict.fromkeys(links + self.seen))[:max(HISTORY_LIMIT, len(links))]
        self.save()

    def save(self):
        write_json(self.path, {'seen': self.seen, 'pending': self.pending})

    def deliver(self, mailer, recipients):
        success = True
        for link, job in list(self.pending.items()):
            targets = job['targets']
            for key in targets.keys() - recipients.keys():
                del targets[key]
            for key, attempts in list(targets.items()):
                address, issue = recipients[key]
                result = mailer.article(address, job['article'], issue)
                if result != 'sent':
                    success = False
                if result == 'retry' and attempts + 1 < MAX_ATTEMPTS:
                    targets[key] += 1
                else:
                    if result == 'retry':
                        logging.error('邮件达到 %d 次尝试上限', MAX_ATTEMPTS)
                    del targets[key]
                if targets:
                    self.save()
            if not targets:
                del self.pending[link]
                self.save()
        return success


def push_updates(settings, cache=None, *, rss=None):
    registry = SubscriberRegistry(settings.repo)
    if os.getenv('FCL_REQUIRE_REGISTRY') == 'true' and not registry.path.exists():
        logging.error('缺少订阅确认记录，已暂停发信。请恢复历史或手动初始化订阅。')
        return False
    history = ArticleHistory()
    mailer = Mailer(settings)
    with requests.Session() as session:
        feed = FeedReader(session, cache).read(settings.blog, specific_url=rss)
    try:
        recipients, complete = registry.sync(mailer)
        if feed.success and feed.articles:
            history.queue(feed.articles, recipients)
        delivered = history.deliver(mailer, recipients)
        return delivered and feed.success and complete
    except smtplib.SMTPAuthenticationError:
        logging.error('SMTP 身份认证失败，已停止本轮投递，请检查发件人和 SMTP_PWD')
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        logging.error('订阅数据处理失败: %s', type(exc).__name__)
    return False
