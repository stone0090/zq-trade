"""Product routes exclude offline video research; trading and GT stay available."""
import unittest
from fastapi.testclient import TestClient
from web.app import app

class VideoModuleRemovedTests(unittest.TestCase):
    def test_video_pages_and_apis_are_unregistered(self):
        client=TestClient(app)
        for path in ['/video-research','/research/videos','/video-acquisition','/video-case-review','/api/video-research','/api/video-acquisition','/api/video-case-review/status']:
            with self.subTest(path=path):self.assertEqual(client.get(path).status_code,404)
        self.assertFalse(any('video' in getattr(r,'path','') for r in app.routes))
    def test_core_routes_remain_registered(self):
        paths={getattr(r,'path','') for r in app.routes}
        for path in ['/universe','/annotations','/scan','/opportunities','/settings']:
            self.assertIn(path,paths)
