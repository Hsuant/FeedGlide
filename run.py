import argparse
import logging
import os
from dataclasses import replace
from pathlib import Path

from requests import RequestException

from circle.aggregate import aggregate, merge_remote
from circle.config import ConfigError, load_config
from circle.crawl import collect
from circle.feeds import FeedCache, get_json
from circle.monitor import RunMonitor
from circle.schema import public_site
from circle.storage import STATE, publish, write_json
from notify.subscriptions import push_updates


def publish_circle(settings, cache=None, monitor=None):
    if monitor:
        monitor.start_crawl()
    friends, articles, errors = collect(settings, cache, monitor)
    if friends and settings.merge_url:
        merged = merge_remote(settings.merge_url, articles, errors)
        if merged is not None:
            articles, errors = merged
        elif monitor:
            monitor.warn('merge')
    if friends and len(errors) == len(friends):
        logging.error('全部站点抓取失败，保留上轮快照')
        if monitor:
            monitor.finish_crawl(None)
        return False
    data = aggregate(len(friends), articles, errors)
    publish(data, errors)
    if monitor:
        monitor.finish_crawl(len(data['article_data']))
    if os.getenv('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
            output.write('published=true\n')
    return True


def fetch_site(url):
    if not url:
        return {}
    try:
        return public_site(get_json(url))
    except (ValueError, RequestException):
        logging.warning('本站信息不可用，使用本地配置')
        return {}


def main():
    with RunMonitor() as monitor:
        config = load_config()
        if not config.crawl and not config.subscription:
            return True
        cache = FeedCache()
        site = fetch_site(config.site_url)
        if config.crawl:
            try:
                if publish_circle(config.crawl, cache, monitor):
                    write_json(STATE / 'site.json', site)
                else:
                    monitor.fail('all_sites_failed')
            except Exception as exc:
                monitor.finish_crawl(None)
                monitor.fail(type(exc).__name__)
        if config.subscription:
            monitor.stage = 'subscription'
            try:
                sub = config.subscription
                blog = sub.blog or site.get('link')
                if not blog:
                    monitor.fail('missing_blog_url')
                else:
                    sub = replace(sub, blog=blog, title=sub.title or site.get('title') or '朋友圈')
                    rss = site.get('rss') if blog == site.get('link') else None
                    if not push_updates(sub, cache, rss=rss):
                        monitor.fail('delivery_failed')
            except Exception as exc:
                monitor.fail(type(exc).__name__)
        if 'crawl' not in monitor.errors:
            cache.save()
        return not monitor.errors


if __name__ == '__main__':
    os.chdir(Path(__file__).resolve().parent)
    logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
    parser = argparse.ArgumentParser(description='运行朋友圈任务')
    parser.add_argument('--check', action='store_true', help='仅校验配置和环境变量')
    try:
        if parser.parse_args().check:
            load_config(offline=True)
            logging.info('配置校验通过')
        elif not main():
            raise SystemExit(1)
    except ConfigError as error:
        raise SystemExit(f'配置错误：{error}') from None
