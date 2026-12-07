"""Тесты. Запуск:  python -m unittest -v   (или pytest -v, если установлен)"""
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta

from PIL import Image

import demo
from verify.code_check import check_code, draw_qr, make_code, read_qr
from verify.defects import find_defects_classic
from verify.integrity import check_integrity, hamming, phash_hex, sha256_file
from verify.time_check import check_time, read_exif_time
from verify.verdict import verify_photo


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.now = datetime.now().replace(microsecond=0)
        self.shot = self.now - timedelta(hours=1)
        self.w0, self.w1 = self.now - timedelta(hours=3), self.now + timedelta(hours=3)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def path(self, name):
        return os.path.join(self.dir, name)

    def photo(self, name="a.jpg", **kw):
        kw.setdefault("shot_time", self.shot)
        demo.save_photo(self.path(name), **kw)
        return self.path(name)


class TestCode(Base):
    def test_make_code_unique_and_format(self):
        codes = {make_code() for _ in range(200)}
        self.assertEqual(len(codes), 200)
        self.assertTrue(all(len(c) == 8 for c in codes))

    def test_code_ok(self):
        src, out, c = self.photo(), self.path("q.jpg"), make_code()
        draw_qr(src, c, out)
        self.assertEqual(read_qr(out), c)
        self.assertTrue(check_code(out, c)["ok"])

    def test_wrong_code(self):
        src, out = self.photo(), self.path("q.jpg")
        draw_qr(src, make_code(), out)
        self.assertFalse(check_code(out, "WRONG000")["ok"])

    def test_no_qr(self):
        r = check_code(self.photo(), "ANY")
        self.assertFalse(r["ok"])
        self.assertIsNone(r["found"])

    def test_cyrillic_path(self):
        d = os.path.join(self.dir, "папка_с_кириллицей")
        os.makedirs(d)
        src, out, c = self.photo(), os.path.join(d, "фото.jpg"), make_code()
        draw_qr(src, c, out)
        self.assertTrue(check_code(out, c)["ok"])

    def test_qr_keeps_exif(self):
        src, out = self.photo(), self.path("q.jpg")
        draw_qr(src, make_code(), out)
        self.assertEqual(read_exif_time(out), self.shot)


class TestTime(Base):
    def test_read_exif(self):
        self.assertEqual(read_exif_time(self.photo()), self.shot)

    def test_in_window(self):
        r = check_time(self.photo(), self.w0, self.w1)
        self.assertEqual(r["level"], "pass")

    def test_outside_window(self):
        r = check_time(self.photo(shot_time=self.shot - timedelta(days=1)), self.w0, self.w1)
        self.assertEqual(r["level"], "fail")

    def test_future(self):
        p = self.photo(shot_time=self.now + timedelta(hours=2))
        self.assertEqual(check_time(p, self.w0, self.w1)["level"], "fail")

    def test_no_exif_is_warn(self):
        p = self.photo(shot_time=None)
        self.assertEqual(check_time(p, self.w0, self.w1)["level"], "warn")

    def test_no_exif_but_device_time(self):
        p = self.photo(shot_time=None)
        r = check_time(p, self.w0, self.w1, device_time=self.shot)
        self.assertEqual((r["level"], r["source"]), ("pass", "app"))

    def test_exif_and_device_time_mismatch(self):
        r = check_time(self.photo(), self.w0, self.w1, device_time=self.shot + timedelta(minutes=30))
        self.assertEqual(r["level"], "warn")

    def test_late_upload_is_warn(self):
        r = check_time(self.photo(), self.w0, self.w1, received_at=self.now + timedelta(days=2),
                       max_upload_delay=timedelta(hours=24))
        self.assertIn(r["level"], ("warn", "fail"))

    def test_timezone_aware_input(self):
        aware_start = self.w0.astimezone()
        aware_end = self.w1.astimezone()
        self.assertEqual(check_time(self.photo(), aware_start, aware_end)["level"], "pass")


class TestIntegrity(Base):
    def test_sha_changes_after_edit(self):
        a = self.photo()
        b = self.path("b.jpg")
        with Image.open(a) as im:
            im.rotate(1).save(b)
        self.assertNotEqual(sha256_file(a), sha256_file(b))

    def test_sha_match_and_mismatch(self):
        a = self.photo()
        self.assertTrue(check_integrity(a, sha256_file(a))["sha_match"])
        self.assertFalse(check_integrity(a, "0" * 64)["sha_match"])
        self.assertIsNone(check_integrity(a)["sha_match"])

    def test_phash_recompressed_is_close(self):
        a = self.photo()
        b = self.path("b.jpg")
        with Image.open(a) as im:
            im.resize((im.width // 2, im.height // 2)).save(b, quality=50)
        self.assertLessEqual(hamming(phash_hex(a), phash_hex(b)), 6)

    def test_phash_different_photos_are_far(self):
        a, b = self.photo("a.jpg", seed=1), self.photo("b.jpg", seed=2)
        self.assertGreater(hamming(phash_hex(a), phash_hex(b)), 12)

    def test_duplicate_detection(self):
        a, b = self.photo("a.jpg", seed=1), self.photo("b.jpg", seed=2)
        known = [phash_hex(a)]
        self.assertTrue(check_integrity(a, known_phashes=known)["duplicate"])
        self.assertFalse(check_integrity(b, known_phashes=known)["duplicate"])

    def test_editor_detected(self):
        self.assertIsNotNone(check_integrity(self.photo(software="Adobe Photoshop 25"))["editor"])
        self.assertIsNone(check_integrity(self.photo("c.jpg", software="Camera"))["editor"])


class TestDefects(Base):
    def test_finds_crack(self):
        self.assertGreaterEqual(len(find_defects_classic(self.photo(damaged=True))), 1)

    def test_clean_has_none(self):
        self.assertEqual(find_defects_classic(self.photo(damaged=False)), [])


class TestVerdict(Base):
    def stamped(self, code, **kw):
        src, out = self.photo("src.jpg", **kw), self.path("stamped.jpg")
        draw_qr(src, code, out)
        return out

    def test_ok(self):
        c = make_code()
        p = self.stamped(c)
        r = verify_photo(p, c, self.w0, self.w1, expected_sha256=sha256_file(p))
        self.assertEqual(r["status"], "ok")

    def test_wrong_code_rejected(self):
        p = self.stamped(make_code())
        self.assertEqual(verify_photo(p, "OTHER000", self.w0, self.w1, expected_sha256=sha256_file(p))["status"], "rejected")

    def test_sha_mismatch_rejected(self):
        c = make_code()
        p = self.stamped(c)
        self.assertEqual(verify_photo(p, c, self.w0, self.w1, expected_sha256="0" * 64)["status"], "rejected")

    def test_no_exif_suspicious(self):
        c = make_code()
        p = self.stamped(c, shot_time=None)
        self.assertEqual(verify_photo(p, c, self.w0, self.w1, expected_sha256=sha256_file(p))["status"], "suspicious")

    def test_missing_phone_hash_is_suspicious(self):
        c = make_code()
        p = self.stamped(c)
        self.assertEqual(verify_photo(p, c, self.w0, self.w1)["status"], "suspicious")

    def test_duplicate_suspicious(self):
        c = make_code()
        p = self.stamped(c)
        r = verify_photo(p, c, self.w0, self.w1, expected_sha256=sha256_file(p), known_sha256=[sha256_file(p)])
        self.assertEqual(r["status"], "suspicious")


class TestDemo(unittest.TestCase):
    def test_all_demo_scenarios_pass(self):
        results = demo.run_scenarios(verbose=False)
        failed = [r[0] for r in results if not r[3]]
        self.assertEqual(failed, [])


if __name__ == "__main__":
    unittest.main()
