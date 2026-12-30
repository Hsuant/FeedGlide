"""仅将已校验的快照和公开资源交给发布任务。"""
import json
import os
import re
from pathlib import Path
from shutil import copyfile

from jinja2 import Template

from circle.schema import public_site, valid_snapshot_pair, valid_url


def render_home():
    root = Path(__file__).resolve().parents[1]
    try:
        site = public_site(json.loads((root / 'state/site.json').read_bytes()))
    except (OSError, ValueError):
        site = {}
    if os.getenv('SITE_SOURCE_URL', '').strip() == 'off':
        site = {}
    repo = os.getenv('GITHUB_REPOSITORY', '').strip()
    owner = os.getenv('GITHUB_REPOSITORY_OWNER') or repo.partition('/')[0]
    friends = (os.getenv('FRIEND_LINKS_REPO', '').strip() or site.get('issues_repo')
               or (f'{owner}/FriendLinks' if owner else ''))
    if friends and not re.fullmatch(r'[\w.-]+/[\w.-]+', friends):
        raise ValueError('FRIEND_LINKS_REPO 应为 owner/repo')
    blog = os.getenv('BLOG_URL', '').strip() or site.get('link', '')
    links = os.getenv('LINKS_URL', '').strip()
    if not links and blog == site.get('link', ''):
        links = site.get('links', '')
    for name, url in [('BLOG_URL', blog), ('LINKS_URL', links)]:
        if url and not valid_url(url):
            raise ValueError(f'{name} 必须是有效的 HTTP(S) 地址')
    name = site.get('title') or owner
    title = os.getenv('CIRCLE_TITLE', '').strip() or (f'{name} 的朋友圈' if name else '朋友圈')
    template = root / 'static/index.html'
    return Template(template.read_text(encoding='utf-8'), autoescape=True).render(
        title=title, blog=blog, links=links or (blog.rstrip('/') + '/links/' if blog else ''),
        project=f'https://github.com/{repo}' if repo else '',
        apply=f'https://github.com/{friends}/issues/new/choose' if friends else '',
    )


def stage():
    data = json.loads(Path('all.json').read_bytes())
    errors = json.loads(Path('errors.json').read_bytes())
    if not valid_snapshot_pair(data, errors):
        raise ValueError('发布数据或错误名单无效')
    pages = Path('pages')
    pages.mkdir()
    (pages / 'main/fclite').mkdir(parents=True)
    for filename in ('home.css', 'icon.svg', 'fclite.css', 'fclite.js', 'fclite/data.js', 'fclite/view.js'):
        copyfile(Path('main') / filename, pages / 'main' / filename)
    (pages / 'index.html').write_text(render_home(), encoding='utf-8')
    for filename in ('readme.md', 'favicon.ico', 'bg-light.webp', 'bg-dark.webp'):
        copyfile(Path('static') / filename, pages / filename)
    for filename in ('all.json', 'errors.json', 'vercel.json', 'LICENSE'):
        copyfile(filename, pages / filename)


if __name__ == '__main__':
    stage()
