import logging
import os
from collections import Counter
from datetime import datetime, timezone
from time import perf_counter

from .storage import STATE, write_json


class RunMonitor:
    """仅在主线程汇总本机抓取结果，发布数量另计。"""

    def __init__(self):
        self.stage = 'config'
        self.started_at = datetime.now(timezone.utc).isoformat(timespec='seconds')
        self.start = perf_counter()
        self.crawl_start = None
        self.crawl_seconds = None
        self.published = None
        self.sites = self.requests = self.hits = self.articles = 0
        self.failures = Counter()
        self.warnings = []
        self.errors = {}

    def start_crawl(self):
        self.stage = 'crawl'
        self.crawl_start = perf_counter()

    def record(self, result):
        self.sites += 1
        self.requests += result.attempts
        if result.success:
            self.hits += int(result.cache_hit)
            self.articles += len(result.articles)
        else:
            self.failures[result.error] += 1

    def finish_crawl(self, published):
        self.crawl_seconds = round(perf_counter() - self.crawl_start, 3)
        self.published = published

    def fail(self, reason):
        self.errors[self.stage] = reason
        logging.error('%s 任务失败: %s', self.stage, reason)

    def warn(self, stage):
        self.warnings.append(stage)

    def __enter__(self):
        return self

    def _report(self, exc_type):
        elapsed = round(perf_counter() - self.start, 3)
        status = 'partial' if self.failures or self.warnings else 'success'
        if exc_type:
            self.errors[self.stage] = exc_type.__name__
        if self.errors:
            status = 'failed' if self.published is None else 'partial'
        elif self.stage == 'config':
            status = 'skipped'

        report = dict(started_at=self.started_at, status=status, duration_seconds=elapsed)
        summary = f'运行 {status}，总耗时 {elapsed:.3f}s'
        if self.errors:
            stage, reason = next(iter(self.errors.items()))
            report.update(stage=stage, error=reason, errors=self.errors)
            summary += '，失败任务 ' + ', '.join(f'{k}（{v}）' for k, v in self.errors.items())
        if self.warnings:
            report['warnings'] = self.warnings
            summary += '，异常环节 ' + ', '.join(self.warnings)
        if self.crawl_start is not None:
            failed = sum(self.failures.values())
            active = self.sites - failed
            rate = round(100 * active / self.sites, 2) if self.sites else None
            seconds = self.crawl_seconds
            if seconds is None:
                seconds = round(perf_counter() - self.crawl_start, 3)
            report['crawl'] = dict(
                duration_seconds=seconds, sites=self.sites, active=active, failed=failed,
                success_percent=rate, feed_requests=self.requests, cache_hits=self.hits,
                articles=self.articles, published=self.published, failures=dict(self.failures),
            )
            percent = f'{rate}%' if rate is not None else '不适用'
            summary += (f'。抓取耗时 {seconds:.3f}s，成功 {active}/{self.sites}（{percent}），'
                        f'订阅请求 {self.requests} 次，缓存命中 {self.hits} 次，'
                        f'抓取 {self.articles} 篇，发布 {self.published if self.published is not None else "未完成"}')
            if failed:
                summary += f'，失败原因 {dict(self.failures)}'

        return report, summary

    def __exit__(self, exc_type, exc, traceback):
        report, summary = self._report(exc_type)
        logging.info(summary)
        try:
            write_json(STATE / 'run.json', report)
            if os.getenv('GITHUB_STEP_SUMMARY'):
                with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as output:
                    output.write(summary + '\n')
        except OSError as error:
            logging.warning('运行报告写入失败: %s', error)
