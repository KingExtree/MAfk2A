"""后台激活保活的单元测试（不依赖游戏、不依赖 user32）。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agent"))

import window_activate as wa  # noqa: E402


class FakeController:
    def __init__(self, info):
        self._info = info

    @property
    def info(self):
        if isinstance(self._info, Exception):
            raise self._info
        return self._info


class ShouldPostTest(unittest.TestCase):
    def test_only_when_not_foreground(self):
        self.assertTrue(wa.should_post(100, 200))
        self.assertFalse(wa.should_post(100, 100))

    def test_invalid_hwnd(self):
        self.assertFalse(wa.should_post(0, 200))
        self.assertFalse(wa.should_post(None, 200))


class NormalizeHwndTest(unittest.TestCase):
    def test_accepts_int_and_str(self):
        self.assertEqual(wa.normalize_hwnd(4327972), 4327972)
        self.assertEqual(wa.normalize_hwnd("4327972"), 4327972)

    def test_rejects_garbage(self):
        for value in (None, "", "abc", 0, -1, 1.5j, []):
            with self.subTest(value=value):
                self.assertEqual(wa.normalize_hwnd(value), 0)


class HwndFromControllerTest(unittest.TestCase):
    def test_reads_info(self):
        self.assertEqual(wa.hwnd_from_controller(FakeController({"hwnd": 42})), 42)
        self.assertEqual(wa.hwnd_from_controller(FakeController({"hwnd": "42"})), 42)

    def test_missing_or_broken_info(self):
        self.assertEqual(wa.hwnd_from_controller(None), 0)
        self.assertEqual(wa.hwnd_from_controller(FakeController({})), 0)
        self.assertEqual(wa.hwnd_from_controller(FakeController(RuntimeError("x"))), 0)
        self.assertEqual(wa.hwnd_from_controller(FakeController("not-a-dict")), 0)


class KeeperLifecycleTest(unittest.TestCase):
    def test_start_is_idempotent_and_stops(self):
        logs = []
        keeper = wa.ActivationKeeper(interval=0.01, log=logs.append)
        try:
            self.assertTrue(keeper.start(123))
            self.assertFalse(keeper.start(456))
            self.assertEqual(keeper.hwnd, 456)
        finally:
            keeper.stop()
        self.assertFalse(keeper._thread.is_alive())

    def test_disabled_by_env(self):
        import os

        old = os.environ.get("MAFKA_DISABLE_WINDOW_ACTIVATE")
        os.environ["MAFKA_DISABLE_WINDOW_ACTIVATE"] = "1"
        try:
            self.assertFalse(wa.ensure_started())
        finally:
            if old is None:
                os.environ.pop("MAFKA_DISABLE_WINDOW_ACTIVATE", None)
            else:
                os.environ["MAFKA_DISABLE_WINDOW_ACTIVATE"] = old


if __name__ == "__main__":
    unittest.main()
