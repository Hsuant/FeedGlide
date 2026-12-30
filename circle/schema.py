"""公开 JSON 的最小契约，API 可独立使用标准库校验。"""
import re
from urllib.parse import urlsplit


def valid_address(address):
    return (isinstance(address, str) and address.isascii() and len(address) <= 254
            and bool(re.fullmatch(r"[\w.!#$%&'*+/=?^\x60{|}~-]+@[\w-]+(?:\.[\w-]+)+", address)))


def valid_url(value):
    if not isinstance(value, str) or any(c.isspace() or ord(c) < 32 or c == '\\' for c in value):
        return False
    try:
        url = urlsplit(value)
        return url.scheme in ('http', 'https') and bool(url.hostname) and url.username is None and url.port != 0
    except ValueError:
        return False


def site_id(url, *, origin_only=False):
    parts = urlsplit(url)
    host = parts.netloc.lower()
    if (parts.scheme, parts.port) in (('http', 80), ('https', 443)):
        host = host.rsplit(':', 1)[0]
    path = '' if origin_only else parts.path.rstrip('/')
    return parts._replace(netloc=host, path=path, query='', fragment='').geturl()


def public_site(data):
    if not isinstance(data, dict):
        return {}
    site = {key: data[key] for key in ('link', 'links', 'rss') if valid_url(data.get(key))}
    title = data.get('title')
    if isinstance(title, str) and len(title.splitlines()) == 1:
        site['title'] = title.strip()
    repo = data.get('issues_repo')
    if isinstance(repo, str) and re.fullmatch(r'[\w.-]+/[\w.-]+', repo):
        site['issues_repo'] = repo
    return site


def valid_article(item):
    return (isinstance(item, dict) and valid_url(item.get('link'))
            and all(isinstance(item.get(key), str) for key in ('title', 'author', 'created'))
            and ('site' not in item or valid_url(item['site']))
            and isinstance(item.get('avatar', ''), str))


def _valid_counts(data):
    if not isinstance(data, dict):
        return False
    stats = data.get('statistical_data')
    articles = data.get('article_data')
    return (isinstance(stats, dict) and isinstance(articles, list)
            and all(type(stats.get(k)) is int and stats[k] >= 0
                    for k in ('friends_num', 'active_num', 'error_num', 'article_num'))
            and stats['article_num'] == len(articles)
            and stats['friends_num'] == stats['active_num'] + stats['error_num']
            and isinstance(stats.get('last_updated_time'), str))


def valid_snapshot(data):
    return _valid_counts(data) and all(valid_article(a) for a in data['article_data'])


def readable_snapshot(data):
    """只在展示时容忍个别坏文章，发布和合并仍要求全量有效。"""
    if not _valid_counts(data):
        return None
    posts = [a for a in data['article_data'] if valid_article(a)]
    if not posts and data['article_data']:
        return None
    return {'article_data': posts, 'statistical_data': dict(data['statistical_data'], article_num=len(posts))}


def valid_errors(data):
    return isinstance(data, list) and all(
        isinstance(item, list) and len(item) == 3 and all(isinstance(v, str) for v in item)
        and valid_url(item[1]) for item in data
    )


def valid_snapshot_pair(data, errors):
    return (valid_snapshot(data) and valid_errors(errors)
            and data['statistical_data']['error_num'] == len(errors))
