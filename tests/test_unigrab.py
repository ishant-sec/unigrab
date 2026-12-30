import tempfile
import unittest
from pathlib import Path

from unigrab.engine import detect_platform, inspect_url
from unigrab.manager import DownloadManager
from unigrab.security import safe_output_path, sanitize_filename, validate_public_url
from unigrab.server import DASHBOARD_HTML


class TestUniGrab(unittest.TestCase):
    def test_detect_platform(self):
        self.assertEqual(detect_platform("https://www.youtube.com/watch?v=abc"), "YouTube")
        self.assertEqual(detect_platform("https://youtu.be/abc"), "YouTube")
        self.assertEqual(detect_platform("https://www.instagram.com/reel/xyz/"), "Instagram")
        self.assertEqual(detect_platform("https://www.facebook.com/watch/?v=123"), "Facebook")
        self.assertEqual(detect_platform("https://www.dailymotion.com/video/x8abc"), "Dailymotion")
        self.assertEqual(detect_platform("https://x.com/user/status/123"), "X / Twitter")

    def test_ssrf_and_url_validation(self):
        self.assertFalse(validate_public_url("not-a-url")[0])
        self.assertFalse(validate_public_url("file:///etc/passwd")[0])
        self.assertFalse(validate_public_url("javascript:alert(1)")[0])
        self.assertFalse(validate_public_url("http://127.0.0.1:8000/secret")[0])
        self.assertFalse(validate_public_url("http://localhost/admin")[0])
        self.assertFalse(validate_public_url("http://192.168.1.10/test")[0])
        self.assertFalse(validate_public_url("http://169.254.169.254/latest/meta-data/")[0])
        self.assertFalse(
            validate_public_url("https://evil.example/video.mp4", resolver=lambda h: ["10.0.0.5"])[0]
        )
        self.assertTrue(
            validate_public_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ", resolver=lambda h: ["142.250.190.78"])[0]
        )

    def test_safe_output_path_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            p1 = safe_output_path(base, "../../etc/passwd")
            self.assertEqual(p1.parent, base.resolve())
            p1.write_text("first", encoding="utf-8")
            p2 = safe_output_path(base, "../../etc/passwd")
            self.assertNotEqual(p1, p2)
            self.assertIn("(1)", p2.name)
            self.assertEqual(sanitize_filename("a/b:c*d?.mp4"), "a_b_c_d_.mp4")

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

    def test_manager_blocks_ssrf_and_updates_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            mgr = DownloadManager(download_dir=Path(tmp) / "dl", history_path=Path(tmp) / "hist.json")
            bad = mgr.enqueue("http://127.0.0.1:8000/test.mp4")
            self.assertFalse(bad["ok"])
            cf = Path(tmp) / "cookies.txt"
            cf.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
            cfg = mgr.update_settings(max_file_size_mb=512, cookies_browser="chrome", cookies_file=str(cf))
            self.assertEqual(cfg["max_file_size_mb"], 512)
            self.assertEqual(cfg["cookies_browser"], "chrome")
            self.assertEqual(cfg["cookies_file"], str(cf.resolve()))
            with self.assertRaises(ValueError):
                mgr.update_settings(cookies_browser="invalid-browser")
            with self.assertRaises(ValueError):
                mgr.update_settings(cookies_file=str(Path(tmp) / "missing.txt"))

    def test_web_assets_present(self):
        self.assertIn("UniGrab", DASHBOARD_HTML)
        self.assertTrue((Path(__file__).resolve().parent.parent / "web" / "style.css").exists())
        self.assertTrue((Path(__file__).resolve().parent.parent / "web" / "script.js").exists())

    def test_sqlite_history_and_duplicate_detection(self):
        from unigrab.history import HistoryStore

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "history.db"
            store = HistoryStore(db_path=db_path)
            store.upsert_job({
                "id": "job-1",
                "url": "https://example.com/video.mp4",
                "platform": "Direct",
                "mode": "video",
                "quality": "720",
                "title": "Sample Video",
                "status": "completed",
                "progress": 100.0,
                "speed": "0 B/s",
                "eta": "0s",
                "downloaded_bytes": 1024,
                "total_bytes": 1024,
                "filename": "video.mp4",
                "filepath": str(Path(tmp) / "video.mp4"),
                "error": "",
                "created_at": 1700000000.0,
            })
            loaded = store.load_jobs()
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0]["id"], "job-1")

            mgr = DownloadManager(download_dir=Path(tmp) / "dl", history_path=db_path)
            dup = mgr.enqueue("https://example.com/video.mp4", mode="video", quality="720", force=False)
            self.assertFalse(dup["ok"])
            self.assertTrue(dup.get("duplicate"))


if __name__ == "__main__":
    unittest.main()
