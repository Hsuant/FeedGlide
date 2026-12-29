import json
from pathlib import Path
from shutil import copyfile
from tempfile import NamedTemporaryFile, TemporaryDirectory
from time import sleep

from .schema import valid_snapshot_pair


STATE = Path('state')


def state_file(name):
    """首次使用新版目录时复用旧版自部署的历史，不覆盖已有状态。"""
    path = STATE / name
    old = Path('rss_subscribe') / name
    if not path.exists() and old.is_file():
        write_json(path, json.loads(old.read_bytes()))
    return path


def _replace(source, target):
    """Windows 的短暂文件占用会阻止替换，重试期间保留原文件。"""
    for delay in (0.02, 0.05, 0.1):
        try:
            return source.replace(target)
        except PermissionError as exc:
            if getattr(exc, 'winerror', None) not in (5, 32):
                raise
            sleep(delay)
    return source.replace(target)


def write_json(path, data):
    """同目录写完后替换，避免 API 在更新时读到半个 JSON。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    file = NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False)
    temp = Path(file.name)
    try:
        with file:
            json.dump(data, file, ensure_ascii=False, indent=2)
        _replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def publish(data, errors):
    """先暂存整组结果，第二次替换失败时恢复第一份文件。"""
    if not valid_snapshot_pair(data, errors):
        raise ValueError('发布快照不符合接口约定')
    target = Path('all.json')
    with TemporaryDirectory(dir='.') as directory:
        tmp = Path(directory)
        write_json(tmp / 'all.json', data)
        write_json(tmp / 'errors.json', errors)
        backup = tmp / 'previous.json'
        if target.exists():
            copyfile(target, backup)
        _replace(tmp / 'all.json', target)
        try:
            _replace(tmp / 'errors.json', 'errors.json')
        except OSError:
            if backup.exists():
                _replace(backup, target)
            else:
                target.unlink()
            raise
