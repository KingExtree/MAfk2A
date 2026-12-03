"""发布包预置实例配置的单元测试（不依赖 MFA、不依赖游戏）。"""

import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import instance_config as ic  # noqa: E402


INTERFACE = {
    "controller": [
        {
            "name": "桌面端-后台",
            "type": "Win32",
            "win32": {"screencap": "Background", "mouse": "AnchoredTouch"},
        },
        {
            "name": "桌面端-前台",
            "type": "Win32",
            "win32": {"screencap": "ScreenDC", "mouse": "Seize"},
        },
    ]
}


class PickDefaultControllerTest(unittest.TestCase):
    def test_prefers_anchored_touch(self):
        self.assertEqual(ic.pick_default_controller(INTERFACE), "桌面端-后台")

    def test_falls_back_to_first_win32(self):
        interface = {
            "controller": [
                {"name": "adb 版", "type": "Adb"},
                {"name": "桌面端-前台", "type": "Win32", "win32": {"mouse": "Seize"}},
            ]
        }
        self.assertEqual(ic.pick_default_controller(interface), "桌面端-前台")

    def test_returns_none_without_win32(self):
        self.assertIsNone(ic.pick_default_controller({"controller": [{"name": "adb", "type": "Adb"}]}))
        self.assertIsNone(ic.pick_default_controller({}))


class BuildInstanceConfigTest(unittest.TestCase):
    def test_writes_numeric_methods(self):
        config = ic.build_instance_config("桌面端-后台")
        self.assertEqual(config["Win32ControlMouseType"], 1024)
        self.assertEqual(config["Win32ControlKeyboardType"], 4)
        self.assertEqual(config["Win32ControlScreenCapType"], "Background")
        self.assertEqual(config["CurrentController"], "Win32")
        self.assertEqual(config["CurrentControllerName"], "桌面端-后台")

    def test_controller_name_is_optional(self):
        self.assertNotIn("CurrentControllerName", ic.build_instance_config(None))

    def test_merge_keeps_existing_keys(self):
        preset = ic.build_instance_config("桌面端-后台")
        existing = {"Win32ControlMouseType": 128, "TaskItems": ["自动推挂机关卡<|||>AutoCampaign"]}
        merged = ic.merge_instance_config(preset, existing)
        self.assertEqual(merged["Win32ControlMouseType"], 1024)
        self.assertEqual(merged["TaskItems"], ["自动推挂机关卡<|||>AutoCampaign"])


class WriteInstanceConfigTest(unittest.TestCase):
    def setUp(self):
        # 用仓库内的临时目录：沙箱下 %TEMP% 里建子目录会被拒绝，
        # 也不能用 TemporaryDirectory（退出时 chmod 0o700 同样被拒）。
        self.tmp = Path(__file__).resolve().parent / "_tmp_instance_config"
        shutil.rmtree(self.tmp, ignore_errors=True)
        self.tmp.mkdir(parents=True, exist_ok=True)
        self.path = self.tmp / "config" / "instances" / "default.json"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_creates_file(self):
        written = ic.write_instance_config(self.path, INTERFACE)
        self.assertEqual(written["Win32ControlMouseType"], 1024)
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(data, written)
        self.assertTrue(self.path.read_text(encoding="utf-8").endswith("\n"))

    def test_rewrite_keeps_other_keys(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text(
            json.dumps({"TaskItems": ["任务"], "Win32ControlMouseType": "SendMessageWithWindowPos"}),
            encoding="utf-8",
        )
        written = ic.write_instance_config(self.path, INTERFACE)
        self.assertEqual(written["Win32ControlMouseType"], 1024)
        self.assertEqual(written["TaskItems"], ["任务"])

    def test_skips_without_win32_controller(self):
        self.assertIsNone(ic.write_instance_config(self.path, {"controller": []}))
        self.assertFalse(self.path.exists())

    def test_broken_file_is_replaced(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("{ not json", encoding="utf-8")
        written = ic.write_instance_config(self.path, INTERFACE)
        self.assertEqual(written["Win32ControlKeyboardType"], 4)


if __name__ == "__main__":
    unittest.main()
