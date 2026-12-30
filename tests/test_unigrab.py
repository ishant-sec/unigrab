import unittest
from unigrab.engine import detect_platform, inspect_url
from unigrab.server import DASHBOARD_HTML


class TestUniGrab(unittest.TestCase):
    def test_detect_platform(self):
        self.assertEqual(detect_platform("https://www.youtube.com/watch?v=abc"), "YouTube")
        self.assertEqual(detect_platform("https://youtu.be/abc"), "YouTube")
        self.assertEqual(detect_platform("https://www.instagram.com/reel/xyz/"), "Instagram")
        self.assertEqual(detect_platform("https://www.facebook.com/watch/?v=123"), "Facebook")
        self.assertEqual(detect_platform("https://www.dailymotion.com/video/x8abc"), "Dailymotion")
        self.assertEqual(detect_platform("https://x.com/user/status/123"), "X / Twitter")

    def test_inspect_url_validation(self):
        bad = inspect_url("not-a-url")
        self.assertFalse(bad["ok"])

    def test_inspect_url_formats(self):
        def fake_extractor(url):
            return {
                "title": "Demo Video",
                "uploader": "Ishant",
                "duration": 125,
                "thumbnail": "https://example.com/thumb.jpg",
                "formats": [
                    {"format_id": "18", "ext": "mp4", "vcodec": "avc1", "acodec": "mp4a", "height": 360, "filesize": 5_000_000},
                    {"format_id": "22", "ext": "mp4", "vcodec": "avc1", "acodec": "mp4a", "height": 720, "filesize": 15_000_000},
                ],
            }

        res = inspect_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ", extractor=fake_extractor)
        self.assertTrue(res["ok"])
        self.assertEqual(res["platform"], "YouTube")
        self.assertEqual(res["duration"], "2:05")
        self.assertGreaterEqual(len(res["formats"]), 4)
        self.assertTrue(any(f["audio_only"] for f in res["formats"]))
        self.assertTrue(any(f["quality"] == "720p" for f in res["formats"]))

    def test_dashboard_html_present(self):
        self.assertIn("UniGrab", DASHBOARD_HTML)
        self.assertIn("/api/inspect", DASHBOARD_HTML)
        self.assertIn("/api/download", DASHBOARD_HTML)


if __name__ == "__main__":
    unittest.main()
