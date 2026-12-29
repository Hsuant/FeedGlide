import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import server
from circle.aggregate import aggregate


class ApiTests(unittest.TestCase):
    def test_assets_and_cors(self):
        with TestClient(server.app) as api:
            self.assertEqual(api.get('/static/index.html').url.path, '/')
            for route in ('/', '/main/home.css', '/main/fclite.js', '/fclite.js', '/fclite.css', '/favicon.ico',
                          '/fclite/data.js', '/main/fclite/view.js', '/bg-dark.webp', '/bg-light.webp'):
                response = api.get(route, headers={'Origin': 'https://example.org'})
                self.assertEqual(response.status_code, 200, route)
                self.assertEqual(response.headers['access-control-allow-origin'], '*')

    def test_invalid_shapes_and_valid_empty_results(self):
        with TemporaryDirectory() as tmp, patch.object(server, 'ROOT', Path(tmp)), TestClient(server.app) as api:
            for route in ('/all.json', '/errors.json', '/random'):
                self.assertEqual(api.get(route).status_code, 404)
            path = Path(tmp) / 'all.json'
            errors = Path(tmp) / 'errors.json'
            errors.write_text('[{}]')
            self.assertEqual(api.get('/errors.json').status_code, 500)
            for invalid in ('{', '[]', '{"other": []}', '{"article_data": [null]}'):
                path.write_text(invalid)
                self.assertEqual(api.get('/all.json').status_code, 500)
                self.assertEqual(api.get('/random').status_code, 500)
            path.write_text(json.dumps(aggregate(0, [], [])))
            errors.write_text('[]')
            self.assertEqual(api.get('/all.json').status_code, 200)
            self.assertEqual(api.get('/errors.json').json(), [])
            self.assertEqual(api.get('/random').status_code, 404)
            article = dict(title='Post', author='Author', created='', link='https://example.org/a')
            path.write_text(json.dumps(aggregate(1, [article], [])))
            self.assertEqual(api.get('/random').json(), article)

    def test_stats_mismatch_and_partially_readable_posts(self):
        with TemporaryDirectory() as tmp, patch.object(server, 'ROOT', Path(tmp)), TestClient(server.app) as api:
            path = Path(tmp) / 'all.json'
            data = aggregate(0, [], [])
            data['statistical_data']['error_num'] = 1
            path.write_text(json.dumps(data))
            self.assertEqual(api.get('/all.json').status_code, 500)
            article = dict(title='Post', author='Author', created='', link='https://example.org/a')
            data = aggregate(1, [article], [])
            data['article_data'].append(None)
            data['statistical_data']['article_num'] = 2
            path.write_text(json.dumps(data))
            self.assertEqual(api.get('/random').json(), article)
            self.assertEqual(api.get('/all.json').json()['statistical_data']['article_num'], 1)
