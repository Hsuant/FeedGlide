import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

import requests
import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined, Template, TemplateError

from .schema import site_id, valid_address, valid_url


class ConfigError(ValueError):
    """仅报告配置项和原因，不输出密码或配置原文。"""


class ConfigLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        values = super().construct_mapping(node, deep)
        if len(values) != len(node.value):
            raise ConfigError(f'第 {node.start_mark.line + 1} 行的配置块有重复字段')
        return values


@dataclass(frozen=True)
class CrawlConfig:
    url: str
    count: int
    merge_url: str | None = None
    feeds: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self):
        object.__setattr__(self, 'feeds', MappingProxyType(dict(self.feeds)))


@dataclass(frozen=True)
class SubscriptionConfig:
    blog: str
    repo: str
    title: str
    template: Template | None
    sender: str = field(repr=False)
    server: str
    port: int
    use_tls: bool
    password: str = field(repr=False)


@dataclass(frozen=True)
class Config:
    crawl: CrawlConfig | None
    subscription: SubscriptionConfig | None
    site_url: str = ""


def _mapping(value, name, allowed=None):
    if not isinstance(value, dict):
        raise ConfigError(f'{name} 必须是配置对象')
    if allowed:
        unknown = set(value).difference(allowed.split())
        if unknown:
            raise ConfigError(f'{name} 存在未知字段 {next(iter(unknown))}')
    return value


def _boolean(value, name):
    if type(value) is not bool:
        raise ConfigError(f'{name} 必须为 true 或 false')
    return value


def _enabled(data, name):
    if name not in data:
        return False
    section = _mapping(data[name], name)
    return _boolean(section.get('enable'), f'{name}.enable')


def _text(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f'{name} 必须是非空字符串')
    return value.strip()


def _url(value, name):
    value = _text(value, name)
    if not valid_url(value):
        raise ConfigError(f'{name} 必须是有效的 HTTP(S) 地址')
    return value


def _friend_links_cdn(*, offline=False):
    owner = os.getenv('GITHUB_REPOSITORY_OWNER') or os.getenv('GITHUB_REPOSITORY', '').partition('/')[0]
    upstream = os.getenv('FRIEND_LINKS_REPO', '').strip() or (f'{owner}/FriendLinks' if owner else '')
    if not upstream:
        raise ConfigError('请设置 FRIEND_LINKS_REPO、CDN_REPO 或 CDN_SOURCE_URL')
    if not re.fullmatch(r'[\w-]+/[\w.-]+', upstream) or upstream.split('/')[1] in ('.', '..'):
        raise ConfigError('FRIEND_LINKS_REPO 应为 owner/repo')
    default = upstream.partition('/')[0] + '/CDN'
    if offline:
        return default
    try:
        response = requests.get(f'https://api.github.com/repos/{upstream}/contents/config.yml',
                                headers={'Accept': 'application/vnd.github.raw+json'}, timeout=8)
        if response.status_code == 404:
            return default
        response.raise_for_status()
        data = yaml.safe_load(response.content)
    except (requests.RequestException, yaml.YAMLError) as exc:
        raise ConfigError(f'无法读取 {upstream}/config.yml（{type(exc).__name__}）') from None
    if not isinstance(data, dict) or not isinstance(data.get('cdn', {}), dict):
        raise ConfigError(f'{upstream}/config.yml 的 cdn 配置无效')
    repo = data.get('cdn', {}).get('repo')
    return default if repo in (None, '') else repo


def _source_url(spider, *, offline):
    url = os.getenv('CDN_SOURCE_URL', '').strip()
    if url:
        return _url(url, 'CDN_SOURCE_URL')
    repo = os.getenv('CDN_REPO', '').strip()
    if not repo and spider.get('json_url') not in (None, ''):
        return _url(spider['json_url'], 'spider_settings.json_url')
    repo = repo or os.getenv('DISPATCH_CDN_REPO', '').strip() or _friend_links_cdn(offline=offline)
    if (not isinstance(repo, str) or not re.fullmatch(r'[\w-]+/[\w.-]+', repo)
            or repo.split('/')[1] in ('.', '..')):
        raise ConfigError('CDN_REPO 或上游 cdn.repo 必须为 owner/repo')
    return f'https://raw.githubusercontent.com/{repo}/main/links/active.json'


def _crawl(data, *, offline):
    spider = _mapping(data['spider_settings'], 'spider_settings', 'enable json_url article_count merge_result')
    url = _source_url(spider, offline=offline)
    count = spider.get('article_count')
    if type(count) is not int or count < 0:
        raise ConfigError('spider_settings.article_count 必须为非负整数')
    merge_url = None
    if _enabled(spider, 'merge_result'):
        _mapping(spider['merge_result'], 'spider_settings.merge_result', 'enable merge_json_url')
        merge_url = _url(spider['merge_result'].get('merge_json_url'),
                         'spider_settings.merge_result.merge_json_url').rstrip('/')

    feeds = {}
    entries = data.get('specific_RSS')
    if entries is not None and not isinstance(entries, list):
        raise ConfigError('specific_RSS 必须是列表或留空')
    for index, item in enumerate(entries or []):
        key = f'specific_RSS[{index}]'
        item = _mapping(item, key, 'site name url')
        name = (site_id(_url(item['site'], key + '.site')) if 'site' in item
                else _text(item.get('name'), key + '.name'))
        if name in feeds:
            raise ConfigError(f'{key} 的站点或名称重复')
        feeds[name] = _url(item.get('url'), key + '.url')
    return CrawlConfig(url, count, merge_url, feeds)


def _subscription(data, directory, site_url):
    sub = _mapping(data['rss_subscribe'], 'rss_subscribe',
                   'enable github_username github_repo your_blog_url email_template website_info')
    blog = os.getenv('BLOG_URL', '').strip() or sub.get('your_blog_url', '')
    if blog != '' or not site_url:
        blog = _url(blog, 'rss_subscribe.your_blog_url')
    site = _mapping(sub.get('website_info', {}), 'rss_subscribe.website_info', 'title')
    title = site.get('title', '')
    if title != '':
        title = _text(title, 'rss_subscribe.website_info.title')
    repo = os.getenv('FCL_REPO') or os.getenv('GITHUB_REPOSITORY') or (
        f"{sub.get('github_username', '')}/{sub.get('github_repo', '')}"
    )
    if not re.fullmatch(r'[\w.-]+/[\w.-]+', repo):
        raise ConfigError('FCL_REPO 或 rss_subscribe 的 GitHub 配置应为 用户名/仓库名')

    template = None
    filename = sub.get('email_template')
    if filename not in (None, ''):
        path = Path(_text(filename, 'rss_subscribe.email_template'))
        if path == Path('rss_subscribe/email_template.html') and not (directory / path).is_file():
            path = Path('notify/template.html')
        path = directory / path
        if not path.is_file():
            raise ConfigError('rss_subscribe.email_template 文件不存在')
        try:
            env = Environment(loader=FileSystemLoader(path.parent), autoescape=True, undefined=StrictUndefined)
            template = env.get_template(path.name)
        except (TemplateError, OSError, UnicodeError) as exc:
            raise ConfigError(f'rss_subscribe.email_template 无法编译（{type(exc).__name__}）') from None

    smtp = _mapping(data.get('smtp'), 'smtp', 'server port use_tls')
    sender = _text(os.getenv('SMTP_EMAIL'), 'SMTP_EMAIL')
    if not valid_address(sender):
        raise ConfigError('SMTP_EMAIL 格式无效')
    server = _text(smtp.get('server'), 'smtp.server')
    if any(c.isspace() or c in '/@' for c in server):
        raise ConfigError('smtp.server 应填写主机名或 IP')
    port = smtp.get('port')
    if type(port) is not int or not 1 <= port <= 65535:
        raise ConfigError('smtp.port 必须为 1 到 65535 的整数')
    tls = _boolean(smtp.get('use_tls'), 'smtp.use_tls')
    password = os.getenv('SMTP_PWD')
    if not password:
        raise ConfigError('订阅推送已启用，请设置环境变量 SMTP_PWD')
    return SubscriptionConfig(blog, repo, title, template, sender, server, port, tls, password)


def load_config(config_file='conf.yaml', *, offline=False):
    path = Path(config_file)
    try:
        data = yaml.load(path.read_text(encoding='utf-8'), Loader=ConfigLoader)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        mark = getattr(exc, 'problem_mark', None)
        location = f'第 {mark.line + 1} 行' if mark else type(exc).__name__
        raise ConfigError(f'无法读取 {path}（{location}）') from None

    _mapping(data, '配置根节点', 'spider_settings rss_subscribe smtp specific_RSS')
    if 'spider_settings' not in data and 'rss_subscribe' not in data:
        raise ConfigError('缺少 spider_settings 或 rss_subscribe 配置')
    crawl = _crawl(data, offline=offline) if _enabled(data, 'spider_settings') else None
    site_url = os.getenv('SITE_SOURCE_URL', '').strip()
    if site_url == 'off':
        site_url = ''
    elif site_url:
        site_url = _url(site_url, 'SITE_SOURCE_URL')
    elif crawl and crawl.url.endswith('/active.json'):
        site_url = crawl.url.removesuffix('active.json') + 'site.json'
    subscription = _subscription(data, path.parent, site_url) if _enabled(data, 'rss_subscribe') else None
    return Config(crawl, subscription, site_url)
