import json
import logging
import os
import re
from dataclasses import dataclass, field
from datetime import timedelta, timezone
from io import BytesIO
from urllib.parse import urljoin, urlparse

import feedparser
import requests
from dateutil import parser

from .schema import site_id, valid_url
from .storage import STATE, state_file, write_json

PROJECT = os.getenv('GITHUB_REPOSITORY', '')
HEADERS_JSON = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/123.0.0.0 Safari/537.36 "
        "(FeedGlide/1.0" + (f"; +https://github.com/{PROJECT}" if PROJECT else "") + ")"
    ),
    "X-Friend-Circle": "1.0"
}

HEADERS_XML = {
    **HEADERS_JSON,
    "Accept": "application/atom+xml, application/rss+xml, application/xml;q=0.9, */*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}
TIMEOUT = (10, 15)
SHANGHAI = timezone(timedelta(hours=8))
FEED_PATHS = ('atom.xml', 'rss.xml', 'rss2.xml', 'rss.php', 'feed', 'feed.xml', 'feed/', 'index.xml')


def get_json(url):
    response = requests.get(url, headers=HEADERS_JSON, timeout=TIMEOUT)
    response.raise_for_status()
    return response.json()


def format_published_time(time_str):
    if not time_str:
        return ''
    try:
        parsed = parser.parse(time_str)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(SHANGHAI).strftime('%Y-%m-%d %H:%M')
    except (ValueError, OverflowError):
        return ''


def replace_non_domain(link, blog_url):
    """把订阅中指向本机或 IPv4 的文章地址还原到博客域名。"""
    parsed = urlparse(link)
    host = parsed.hostname or ''
    if blog_url and (host == 'localhost' or re.fullmatch(r'\d{1,3}(\.\d{1,3}){3}', host)):
        path = parsed._replace(scheme='', netloc='').geturl()
        return urljoin(blog_url.rstrip('/') + '/', path.lstrip('/'))
    return link


class FeedCache:
    """本轮只写入验证成功的候选地址，自动淘汰失效和已移除的站点。"""

    def __init__(self):
        self.current = {}
        try:
            path = state_file('feed_cache.json')
            data = json.loads(path.read_bytes())
            self.previous = data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            self.previous = {}

    def save(self):
        try:
            write_json(STATE / 'feed_cache.json', self.current)
        except OSError as exc:
            logging.warning('无法保存 RSS 地址缓存: %s', exc)


@dataclass
class FeedResult:
    articles: list = field(default_factory=list)
    attempts: int = 0
    cache_hit: bool = False
    error: str | None = None

    @property
    def success(self):
        return self.error is None


class FeedReader:
    """仅缓存已经验证的候选地址，返回本次读取结果和请求统计。"""

    def __init__(self, session, cache=None):
        self.session = session
        self.cache = cache

    def read(self, blog_url, count=None, specific_url=None):
        base = site_id(blog_url)
        preferred = self.cache.previous.get(base) if self.cache and not specific_url else None
        candidates = [specific_url] if specific_url else [f'{base}/{path}' for path in FEED_PATHS]
        candidates.sort(key=lambda url: url != preferred)
        for attempts, url in enumerate(candidates, 1):
            try:
                response = self.session.get(url, headers=HEADERS_XML, timeout=TIMEOUT)
                response.raise_for_status()
                feed = feedparser.parse(BytesIO(response.content))
                if not feed.version:
                    reason = 'invalid_feed'
                    continue
                articles = self._articles(feed.entries, response.url or url, blog_url)
                if not articles and (feed.bozo or feed.entries):
                    reason = 'invalid_feed'
                    continue
                if feed.bozo:
                    logging.warning('订阅源存在格式异常，保留 %d 篇有效文章', len(articles))
                if self.cache and not specific_url:
                    self.cache.current[base] = url
                return FeedResult(articles[:count], attempts, url == preferred)
            except requests.Timeout:
                reason = 'timeout'
            except requests.HTTPError as exc:
                reason = f'http_{exc.response.status_code}'
            except requests.RequestException:
                reason = 'network'
            except ValueError:
                reason = 'invalid_feed'
        logging.warning('未找到可用订阅 %s，最后一次失败原因 %s', blog_url, reason)
        return FeedResult(attempts=attempts, error=reason)

    @staticmethod
    def _articles(entries, url, blog_url):
        articles = {}
        for entry in entries:
            if not entry.get('link'):
                continue
            try:
                link = replace_non_domain(urljoin(url, entry.link), blog_url)
                if not valid_url(link):
                    continue
            except ValueError:
                continue
            published = (format_published_time(entry.get('published'))
                         or format_published_time(entry.get('updated')))
            if link in articles and articles[link]['published'] >= published:
                continue
            articles[link] = {
                'title': entry.get('title', ''), 'link': link,
                'published': published, 'summary': entry.get('summary', ''),
            }
        return sorted(articles.values(), key=lambda a: a['published'], reverse=True)
