import logging
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import requests

from .feeds import FeedReader, FeedResult, get_json
from .schema import site_id, valid_url


def load_friends(data):
    """统一 FriendLinks v1 和旧版 friends，非法快照不能当作空名单发布。"""
    if not isinstance(data, dict):
        raise ValueError('友链数据必须是 JSON 对象')
    legacy = 'friends' in data and 'content' not in data
    entries = data.get('friends' if legacy else 'content')
    if not isinstance(entries, list) or (not legacy and data.get('version') != 'v1'):
        raise ValueError('需要 FriendLinks v1 的 content 数组或旧版 friends 数组')

    friends = {}
    for index, entry in enumerate(entries):
        if not legacy:
            if not isinstance(entry, dict):
                raise ValueError(f'第 {index + 1} 条友链必须是对象')
            entry = [entry.get(key) for key in ('title', 'link', 'avatar')]
        if (not isinstance(entry, list) or len(entry) != 3
                or not all(isinstance(value, str) for value in entry)
                or not entry[0].strip()):
            raise ValueError(f'第 {index + 1} 条友链的名称、地址或头像无效')
        if not valid_url(entry[1]):
            raise ValueError(f'第 {index + 1} 条友链的地址无效')
        friends.setdefault(site_id(entry[1]), entry)
    return list(friends.values())


def process_friend(friend, session, count, specific_url=None, cache=None):
    name, blog_url, avatar = friend
    try:
        result = FeedReader(session, cache).read(blog_url, count, specific_url)
    except Exception:
        logging.exception('处理友链 %s 失败', name)
        return FeedResult(error='processing')
    result.articles = [
        {'title': a['title'], 'created': a['published'], 'link': a['link'],
         'author': name, 'avatar': avatar, 'site': site_id(blog_url)}
        for a in result.articles
    ]
    return result


def collect(settings, cache, monitor):
    friends = load_friends(get_json(settings.url))
    names = Counter(friend[0] for friend in friends)

    def fetch(friend):
        name, url, _ = friend
        feed = settings.feeds.get(site_id(url))
        if not feed and names[name] == 1:
            feed = settings.feeds.get(name)
        with requests.Session() as session:
            return process_friend(friend, session, settings.count, feed, cache)

    articles, errors = [], []
    with ThreadPoolExecutor(max_workers=10) as pool:
        for friend, result in zip(friends, pool.map(fetch, friends)):
            if monitor:
                monitor.record(result)
            if result.success:
                articles.extend(result.articles)
            else:
                errors.append(friend)
    return friends, articles, errors
    