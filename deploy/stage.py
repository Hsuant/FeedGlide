"""仅将已校验的快照和公开资源交给发布任务。"""
import json
from pathlib import Path
from shutil import copyfile

from circle.schema import valid_snapshot_pair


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
    for filename in ('index.html', 'readme.md', 'favicon.ico', 'bg-light.webp', 'bg-dark.webp'):
        copyfile(Path('static') / filename, pages / filename)
    for filename in ('all.json', 'errors.json', 'vercel.json', 'LICENSE'):
        copyfile(filename, pages / filename)


if __name__ == '__main__':
    stage()
