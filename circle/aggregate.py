import logging
from datetime import datetime

import requests

from .feeds import SHANGHAI, get_json
from .schema import site_id, valid_article, valid_errors, valid_snapshot_pair


def merge_remote(base, articles, errors):
    """远端两个文件通过校验后才能一起参与合并。"""
    try:
        payload = get_json(f'{base}/all.json')
        remote = payload['article_data']
        missing = get_json(f'{base}/errors.json')
        if 'statistical_data' in payload:
            if not valid_snapshot_pair(payload, missing):
                raise ValueError('远程快照与错误名单不一致')
        elif not (valid_errors(missing) and isinstance(remote, list) and all(valid_article(a) for a in remote)):
            raise ValueError('旧版远程快照格式无效')
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        logging.warning('跳过远端合并: %s', type(exc).__name__)
        return None

    missing_sites = {site_id(friend[1]) for friend in missing}
    recovered = {article_site(a) for a in remote} - missing_sites
    return articles + remote, [f for f in errors if site_id(f[1]) not in recovered]


def article_site(article):
    if article.get('site'):
        return site_id(article['site'])
    return site_id(article['link'], origin_only=True)


def aggregate(total, articles, errors):
    """按链接去重，保留最新 150 篇涉及站点的其他文章。"""
    unique = {}
    for article in articles:
        unique.setdefault(article['link'], article)
    ordered = sorted(unique.values(), key=lambda a: a.get('created') or '', reverse=True)
    if len(ordered) > 150:
        sites = {article_site(a) for a in ordered[:150]}
        ordered = [a for a in ordered if article_site(a) in sites]
    return {
        'statistical_data': {
            'friends_num': total, 'active_num': total - len(errors),
            'error_num': len(errors), 'article_num': len(ordered),
            'last_updated_time': datetime.now(SHANGHAI).strftime('%Y-%m-%d %H:%M:%S'),
        },
        'article_data': ordered,
    }
