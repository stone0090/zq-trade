import unittest

from fastapi.testclient import TestClient

from web.app import app


class SiteRoutesTest(unittest.TestCase):
    def setUp(self):
        # Skip application lifespan so rendering never needs database initialization.
        self.client = TestClient(app, follow_redirects=False)
        self.addCleanup(self.client.close)

    def test_home_and_alias(self):
        home = self.client.get('/')
        alias = self.client.get('/v1')
        self.assertEqual(home.status_code, 200)
        self.assertEqual(alias.status_code, 200)
        self.assertIn('<h1>品种库</h1>', home.text)
        self.assertEqual(alias.content, home.content)
        self.assertNotIn('version-links', home.text)
        self.assertNotRegex(home.text, r"""href=["']/(?:v1|v2|compare)\b""")

    def test_gt_evaluation(self):
        page = self.client.get('/annotations/evaluation')
        self.assertEqual(page.status_code, 200)
        self.assertIn('GT 三方评测与差异分析', page.text)
        self.assertIn('id="eval-three-way"', page.text)

    def test_retired_routes_and_assets(self):
        for path in (
            '/v2', '/compare', '/api/gt/compare/ai',
            '/static/gt-workbench.js', '/static/css/gt-workbench.css',
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)
