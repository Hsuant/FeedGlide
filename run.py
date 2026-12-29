import argparse
import logging
import os
from pathlib import Path

from circle.aggregate import aggregate, merge_remote
from circle.config import ConfigError, load_config
from circle.crawl import collect
from circle.feeds import FeedCache
from circle.monitor import RunMonitor
from circle.storage import publish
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


def main():
    with RunMonitor() as monitor:
        config = load_config()
        if not config.crawl and not config.subscription:
            return True
        cache = FeedCache()
        if config.crawl:
            try:
                if not publish_circle(config.crawl, cache, monitor):
                    monitor.fail('all_sites_failed')
            except Exception as exc:
                monitor.finish_crawl(None)
                monitor.fail(type(exc).__name__)
        if config.subscription:
            monitor.stage = 'subscription'
            try:
                if not push_updates(config.subscription, cache):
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
            load_config()
            logging.info('配置校验通过')
        elif not main():
            raise SystemExit(1)
    except ConfigError as error:
        raise SystemExit(f'配置错误：{error}') from None
