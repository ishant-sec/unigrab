import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.config import SettingsStore
from backend.downloader import DownloadManager, detect_platform, inspect_url
from backend.history import HistoryStore
from backend.main import create_app
from backend.security import safe_output_path, sanitize_filename, validate_public_url


class TestUniGrab(unittest.TestCase):
    def test_ssrf_protection(self):
        self.assertFalse(validate_public_url("not-a-url")[0])
        self.assertFalse(validate_public_url("file:///etc/passwd")[0])
        self.assertFalse(validate_public_url("http://127.0.0.1:8000/api/health")[0])
        self.assertFalse(validate_public_url("http://localhost/admin")[0])
        self.assertFalse(validate_public_url("http://192.168.1.5/file.zip")[0])
        self.assertFalse(validate_public_url("http://169.254.169.254/latest/meta-data/")[0])
        self.assertFalse(validate_public_url("https://rebind.test/a.mp4", resolver=lambda h: ["10.0.0.1"])[0])
        self.assertTrue(validate_public_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ", resolver=lambda h: ["142.250.190.78"])[0])

    def test_safe_paths_and_auto_organize(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            p1 = safe_output_path(base, "../../etc/passwd.mp4", category="video", auto_organize=True)
            self.assertEqual(p1.parent, (base / "Videos").resolve())
            p1.write_text("a", encoding="utf-8")
            p2 = safe_output_path(base, "../../etc/passwd.mp4", category="video", auto_organize=True)
            self.assertNotEqual(p1, p2)
            self.assertIn("(1)", p2.name)
            self.assertEqual(sanitize_filename("a/b:c*d?.mp3"), "a_b_c_d_.mp3")

    def test_inspect_url_metadata(self):
        def fake_ext(url):
            return {
                "title": "Sample Video",
                "thumbnail": "https://example.com/t.jpg",
                "duration": 95,
                "formats": [
                    {"format_id": "18", "ext": "mp4", "vcodec": "avc1", "acodec": "mp4a", "height": 360, "filesize": 4_000_000},
                    {"format_id": "137", "ext": "mp4", "vcodec": "avc1", "acodec": "none", "height": 1080, "filesize": 25_000_000},
                ],
            }

        res = inspect_url("https://www.youtube.com/watch?v=abc", extractor=fake_ext)
        self.assertTrue(res["ok"])
        self.assertEqual(res["platform"], "YouTube")
        self.assertEqual(res["duration"], "1:35")
        self.assertEqual(res["resolutions"], ["1080p", "360p"])
        self.assertEqual(detect_platform("https://www.instagram.com/reel/xyz/"), "Instagram")
        self.assertEqual(detect_platform("https://fb.watch/abc/"), "Facebook")

    def test_settings_and_sqlite_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            cfg = SettingsStore(settings_path=t / "settings.json")
            updated = cfg.update({"download_dir": str(t / "dl"), "max_concurrent": 4, "default_quality": "1080"})
            self.assertEqual(updated.max_concurrent, 4)
            self.assertEqual(updated.default_quality, "1080")
            with self.assertRaises(Exception):
                cfg.update({"max_concurrent": 99})

            hist = HistoryStore(db_path=t / "history.db")
            hist.upsert({
                "id": "j1",
                "filename": "clip.mp4",
                "platform": "YouTube",
                "url": "https://www.youtube.com/watch?v=abc",
                "mode": "video",
                "quality": "720",
                "file_format": "mp4",
                "title": "Clip Title",
                "thumbnail": "",
                "file_size": 2048,
                "downloaded_bytes": 2048,
                "status": "completed",
                "progress": 100.0,
                "speed": "Done",
                "eta": "0s",
                "filepath": str(t / "dl" / "clip.mp4"),
                "error": "",
                "retries_left": 0,
                "created_at": __import__("time").time(),
                "completed_at": __import__("time").time(),
            })
            self.assertEqual(len(hist.list_items(search="clip")), 1)
            self.assertIn("clip.mp4", hist.export_csv())
            self.assertIn("clip.mp4", hist.export_json())

            mgr = DownloadManager(settings_store=cfg, history_store=hist)
            dup = mgr.enqueue("https://www.youtube.com/watch?v=abc", mode="video", quality="720", force=False)
            self.assertFalse(dup["ok"])
            self.assertTrue(dup.get("duplicate"))

    def test_fastapi_routes_and_security(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            app = create_app(
                settings_store=SettingsStore(settings_path=t / "settings.json"),
                history_store=HistoryStore(db_path=t / "history.db"),
            )
            client = TestClient(app)

            r_idx = client.get("/")
            self.assertEqual(r_idx.status_code, 200)
            self.assertIn("UniGrab", r_idx.text)

            r_health = client.get("/api/health")
            self.assertEqual(r_health.status_code, 200)
            self.assertFalse(r_health.json()["lan_access"])

            # CSRF required on POST
            r_no_csrf = client.post("/api/settings", json={"max_concurrent": 2})
            self.assertEqual(r_no_csrf.status_code, 403)

            csrf = app.state.security.csrf_token
            r_ok = client.post("/api/settings", json={"max_concurrent": 2}, headers={"X-CSRF-Token": csrf})
            self.assertEqual(r_ok.status_code, 200)
            self.assertEqual(r_ok.json()["settings"]["max_concurrent"], 2)

            self.assertIn("disk_free_bytes", r_health.json())
            self.assertEqual(r_health.json()["version"], "1.0.0")

            # Host header & Origin security checks
            r_bad_host = client.get("/api/health", headers={"Host": "evil.example.com"})
            self.assertEqual(r_bad_host.status_code, 403)
            r_bad_origin = client.post("/api/settings", json={"max_concurrent": 2}, headers={"X-CSRF-Token": csrf, "Origin": "https://evil.example.com"})
            self.assertEqual(r_bad_origin.status_code, 403)

            # Permanent file delete & path traversal guard
            dl_dir = Path(app.state.settings_store.settings.download_dir)
            sample_f = dl_dir / "sample_del.mp4"
            sample_f.write_bytes(b"video-data")
            r_chk = client.get(f"/api/files/checksum?path={sample_f}")
            self.assertEqual(r_chk.status_code, 200)
            self.assertEqual(len(r_chk.json()["sha256"]), 64)
            self.assertEqual(client.delete(f"/api/files?path={t / 'settings.json'}", headers={"X-CSRF-Token": csrf}).status_code, 404)
            r_del = client.delete(f"/api/files?path={sample_f}", headers={"X-CSRF-Token": csrf})
            self.assertEqual(r_del.status_code, 200)
            self.assertFalse(sample_f.exists())

            r_ai = client.post("/api/assistant", json={"message": "Check engine health"}, headers={"X-CSRF-Token": csrf})
            self.assertEqual(r_ai.status_code, 200)
            self.assertIn("Engine is Online", r_ai.json()["reply"])

    def test_stale_part_cleanup(self):
        import os
        import time

        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            cfg = SettingsStore(settings_path=t / "settings.json")
            dl_dir = t / "dl"
            cfg.update({"download_dir": str(dl_dir)})
            old_part = dl_dir / "old.mp4.part"
            fresh_part = dl_dir / "fresh.mp4.part"
            old_part.write_bytes(b"old")
            fresh_part.write_bytes(b"fresh")
            old_time = time.time() - (48 * 3600)
            os.utime(old_part, (old_time, old_time))

            mgr = DownloadManager(settings_store=cfg, history_store=HistoryStore(db_path=t / "history.db"))
            self.assertFalse(old_part.exists())
            self.assertTrue(fresh_part.exists())
            self.assertGreaterEqual(mgr.storage_stats()["total_bytes"], 0)

    def test_admin_and_guest_rbac(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            cfg_store = SettingsStore(settings_path=t / "settings.json")
            cfg = cfg_store.update({"lan_access": True})
            self.assertTrue(bool(cfg.lan_pin))
            self.assertTrue(bool(cfg.guest_pin))

            app = create_app(
                settings_store=cfg_store,
                history_store=HistoryStore(db_path=t / "history.db"),
            )
            csrf = app.state.security.csrf_token

            # Remote Guest client
            guest_client = TestClient(app, client=("192.168.1.55", 50000))
            self.assertEqual(guest_client.get("/api/jobs").status_code, 401)
            r_login = guest_client.post("/api/auth/login", json={"pin": cfg.guest_pin})
            self.assertEqual(r_login.status_code, 200)
            self.assertEqual(r_login.json()["role"], "guest")

            # Guest can read jobs, but is blocked from Admin endpoints
            self.assertEqual(guest_client.get("/api/jobs").status_code, 200)
            self.assertEqual(guest_client.get("/api/settings").status_code, 403)
            self.assertEqual(guest_client.get("/api/admin/clients").status_code, 403)
            self.assertEqual(guest_client.post("/api/jobs/clear", headers={"X-CSRF-Token": csrf}).status_code, 403)

            # Remote Admin client
            admin_client = TestClient(app, client=("192.168.1.10", 50001))
            r_admin = admin_client.post("/api/auth/login", json={"pin": cfg.lan_pin})
            self.assertEqual(r_admin.status_code, 200)
            self.assertEqual(r_admin.json()["role"], "admin")
            r_clients = admin_client.get("/api/admin/clients")
            self.assertEqual(r_clients.status_code, 200)
            ips = {c["ip"] for c in r_clients.json()["clients"]}
            self.assertIn("192.168.1.55", ips)


if __name__ == "__main__":
    unittest.main()
