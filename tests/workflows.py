"""工作流回归测试，使用本地 Node 和模拟的 GitHub 接口。"""
import json
import os
import subprocess
import unittest
from pathlib import Path
from shutil import copyfile, copytree
from tempfile import TemporaryDirectory

import yaml

from circle.aggregate import aggregate
from circle.schema import valid_address
from circle.storage import write_json
from deploy.stage import stage

ROOT = Path(__file__).resolve().parents[1]


def workflow(name):
    return yaml.safe_load((ROOT / '.github/workflows' / name).read_bytes())


class WorkflowTests(unittest.TestCase):
    def test_production_branch_and_permissions(self):
        jobs = workflow('friend_circle_lite.yml')['jobs']
        for job in ('circle', 'publish'):
            self.assertIn("github.ref == format('refs/heads/{0}', github.event.repository.default_branch)",
                          jobs[job]['if'])
        self.assertEqual(set(jobs['circle']['permissions'].values()), {'read'})
        self.assertEqual(jobs['publish']['permissions'], {'contents': 'write'})
        self.assertIn("needs.circle.outputs.page == 'success'", jobs['publish']['if'])
        steps = {step['id']: step for step in jobs['circle']['steps'] if 'id' in step}
        self.assertIn("steps.check.outputs.published == 'true'", steps['stage']['if'])
        self.assertIn('FCL_REQUIRE_REGISTRY', steps['check']['env'])
        self.assertIn('SMTP_EMAIL', steps['check']['env'])
        tests = workflow('test.yml')
        self.assertEqual(tests['permissions'], {'contents': 'read'})
        self.assertNotIn('secrets.', str(tests))

    def test_fork_navigation(self):
        from deploy.stage import render_home
        from unittest.mock import patch
        with patch.dict(os.environ, GITHUB_REPOSITORY='alice/circle', clear=True):
            html = render_home()
            self.assertIn('alice 的朋友圈', html)
            self.assertIn('https://github.com/alice/FriendLinks/issues/new/choose', html)
            self.assertIn('https://github.com/alice/circle', html)
            self.assertNotIn('博客<span>首页', html)
            os.environ.update(BLOG_URL='https://example.org/blog/', CIRCLE_TITLE='A & B',
                              FRIEND_LINKS_REPO='org/links')
            html = render_home()
            self.assertIn('https://example.org/blog/links/', html)
            self.assertIn('https://github.com/org/links/issues/new/choose', html)
            self.assertIn('<title>A &amp; B</title>', html)
            os.environ['LINKS_URL'] = 'https://example.org/friends/'
            self.assertIn('https://example.org/friends/', render_home())
            os.environ['BLOG_URL'] = 'javascript:alert(1)'
            with self.assertRaisesRegex(ValueError, 'BLOG_URL'):
                render_home()

    def test_shared_site_navigation(self):
        from deploy.stage import render_home
        from unittest.mock import patch
        site = {'title': 'A & B', 'link': 'https://blog.test/', 'links': 'https://blog.test/friends',
                'issues_repo': 'org/apply'}
        with patch.dict(os.environ, GITHUB_REPOSITORY='alice/circle', clear=True), \
                patch.object(Path, 'read_bytes', return_value=json.dumps(site).encode()):
            html = render_home()
            self.assertIn('A &amp; B 的朋友圈', html)
            self.assertIn('https://blog.test/friends', html)
            self.assertIn('github.com/org/apply/issues', html)
            os.environ.update(BLOG_URL='https://local.test/', CIRCLE_TITLE='Custom', FRIEND_LINKS_REPO='org/local')
            html = render_home()
            self.assertIn('https://local.test/links/', html)
            self.assertNotIn('blog.test', html)
            self.assertIn('github.com/org/local/issues', html)
            self.assertIn('<title>Custom</title>', html)
            del os.environ['CIRCLE_TITLE']
            os.environ['SITE_SOURCE_URL'] = 'off'
            self.assertIn('alice 的朋友圈', render_home())

    def test_stage_validates_both_files_and_excludes_state(self):
        with TemporaryDirectory() as tmp:
            previous = os.getcwd()
            try:
                os.chdir(tmp)
                write_json('all.json', aggregate(0, [], []))
                write_json('errors.json', [['site', 'https://example.org', '']])
                with self.assertRaises(ValueError):
                    stage()
                self.assertFalse(Path('pages').exists())
                write_json('errors.json', [])
                write_json('state/subscribers.json', {'private': True})
                for folder in ('main', 'static'):
                    copytree(ROOT / folder, folder)
                copyfile(ROOT / 'vercel.json', 'vercel.json')
                copyfile(ROOT / 'LICENSE', 'LICENSE')
                write_json('main/local.json', {'private': True})
                write_json('pages/stale.json', {'private': True})
                with self.assertRaises(FileExistsError):
                    stage()
                Path('pages').rename('previous')
                self.assertTrue(Path('previous/stale.json').is_file())
                stage()
                self.assertFalse(Path('pages/state').exists())
                self.assertFalse(Path('pages/main/local.json').exists())
                self.assertTrue(Path('pages/LICENSE').is_file())
                for item in ('all.json', 'errors.json', 'main/home.css', 'main/icon.svg', 'main/fclite/data.js', 'main/fclite/view.js', 'index.html'):
                    self.assertTrue((Path('pages') / item).is_file(), item)
            finally:
                os.chdir(previous)

    def test_issue_flow(self):
        job = workflow('deal_subscribe_issue.yml')['jobs']['subscription']
        script = job['steps'][-1]['with']['script']
        condition = job['if'].strip().removeprefix('$' + '{{').removesuffix('}}')
        addresses = ['a@example.org', 'a+b@example.org', 'bad', '无效@example.org', 'a@b', 'a' * 250 + '@example.org']
        cases = [[address, valid_address(address)] for address in addresses]
        source = """
const assert = require('node:assert/strict');
const handle = new (async()=>{}).constructor('context', 'github', 'process', %s);
const enabled = (github, startsWith = (s,p) => s.startsWith(p)) => %s;
async function run(address, user, body, expected, pr=false, accept=true) {
    const calls = [];
    const issue = {title: '[邮箱订阅]' + address, number: 1, user: {id: 1},
                   labels: [{name: 'subscribed'}], pull_request: pr};
    const event = {issue, comment: {body, user: {id: user}}};
    const eventName = user ? 'issue_comment' : 'issues';
    const issues = new Proxy({}, {get: (_, name) => () => calls.push(name)});
    if (enabled({event, event_name: eventName})) {
        await handle({payload: event, repo: {}, eventName}, {rest: {issues}}, {env: {ACCEPT: String(accept)}});
    }
    assert.deepEqual(calls, expected);
}
(async () => {
    for (const [address, valid] of %s)
        await run(address, 0, '', valid ? ['addLabels','update','createComment'] : ['createComment']);
    await run('a@example.org', 1, '退订', ['removeLabel','createComment']);
    await run('a@example.org', 2, '退订', []);
    await run('a@example.org', 1, '确认 abc', []);
    await run('a@example.org', 1, '退订', [], true);
    await run('a@example.org', 0, '', ['createComment','update'], false, false);
    await run('a@example.org', 1, '退订', ['removeLabel','createComment'], false, false);
})();
""" % (json.dumps(script), condition, json.dumps(cases))
        subprocess.run(['node', '-e', source], check=True, timeout=15)
