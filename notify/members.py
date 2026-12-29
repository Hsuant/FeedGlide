import hashlib
import json
import logging
import os
import secrets
import time

import requests

from circle.schema import valid_address
from circle.storage import STATE, write_json
from .sender import MAX_ATTEMPTS


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def _pages(path):
    token = os.getenv('GITHUB_TOKEN')
    headers = {'Authorization': f'Bearer {token}'} if token else {}
    url = f'https://api.github.com/repos/{path}'
    page = 1
    while True:
        response = requests.get(f'{url}&page={page}', headers=headers, timeout=15)
        response.raise_for_status()
        items = response.json()
        if not isinstance(items, list):
            raise ValueError('GitHub 返回的数据格式错误')
        yield from items
        if 'next' not in response.links:
            return
        page += 1


def _confirmed(repo, issue, challenge):
    if time.time() > challenge['expires']:
        return False
    for comment in _pages(f"{repo}/issues/{issue['number']}/comments?per_page=100"):
        if comment['user']['id'] != issue['user']['id']:
            continue
        body = comment['body'].strip()
        if secrets.compare_digest(digest(body), challenge['proof']):
            return True
    return False


class SubscriberRegistry:
    """按邮箱保留一个有效申请，仅已确认的原 Issue 可以接收文章。"""

    def __init__(self, repo):
        self.repo = repo
        self.path = STATE / 'subscribers.json'
        self.records = json.loads(self.path.read_bytes()) if self.path.exists() else {}

    def _applications(self):
        selected = {}
        for issue in _pages(f'{self.repo}/issues?state=closed&labels=subscribed&per_page=100'):
            title = issue.get('title', '')
            if 'pull_request' in issue or not title.startswith('[邮箱订阅]'):
                continue
            address = title.removeprefix('[邮箱订阅]').strip()
            if not valid_address(address):
                logging.warning('订阅申请中的邮箱无效，已跳过')
                continue
            key = digest(address)
            url = f"https://github.com/{self.repo}/issues/{issue['number']}"
            record = self.records.get(key, {})
            active = (record.get('confirmed') is True or record.get('expires', 0) > time.time()
                      or record.get('attempts', MAX_ATTEMPTS) < MAX_ATTEMPTS)
            priority = (active and record.get('issue') == url, issue['number'])
            if key not in selected or priority > selected[key][0]:
                selected[key] = (priority, address, url, issue)
        return selected

    def sync(self, mailer):
        # 所有 GitHub 读取均在首次发信前完成。分页失败时不改变状态。
        current, recipients, pending = {}, {}, {}
        for key, (_, address, url, issue) in self._applications().items():
            record = self.records.get(key, {})
            if record.get('issue') != url:
                record = {'issue': url, 'attempts': 0}
            elif 'proof' in record and _confirmed(self.repo, issue, record):
                record = {'issue': url, 'confirmed': True}
            if record.get('confirmed') is True:
                recipients[key] = (address, url)
            elif record.get('attempts', MAX_ATTEMPTS) < MAX_ATTEMPTS:
                pending[key] = address
            current[key] = record

        if current != self.records or not self.path.exists():
            write_json(self.path, current)
        self.records = current
        complete = True
        for key, address in pending.items():
            record = current[key]
            url = record['issue']
            code = '确认 ' + secrets.token_hex(16)
            text = (f'请在 7 天内用申请账号打开 {url} ，在该 Issue 下评论以下完整内容：\n\n'
                    f'{code}\n\n如非本人申请请忽略。退订可在同一 Issue 评论“退订”。')
            result = mailer.send(address, f'{mailer.settings.title} 邮箱订阅确认', text)
            if result == 'sent':
                current[key] = {'issue': url, 'proof': digest(code), 'expires': int(time.time()) + 7 * 86400}
            else:
                complete = False
                record['attempts'] = record['attempts'] + 1 if result == 'retry' else MAX_ATTEMPTS
            write_json(self.path, current)
        return recipients, complete
