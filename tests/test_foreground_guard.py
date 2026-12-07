"""ForegroundGuard 纯格式化逻辑的单元测试（不调 Win32 API、不依赖游戏）。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agent"))

import foreground_guard as fg  # noqa: E402


def _info(**overrides):
    base = {
        "hwnd": 0x1234,
        "cls": "Chrome_WidgetWin_1",
        "title": "哔哩哔哩",
        "pid": 4242,
        "exe": "chrome.exe",
        "exstyle": 0,
        "rect": (1200, 900, 2400, 1400),
    }
    base.update(overrides)
    return base


class DescribeOccluderTest(unittest.TestCase):
    def test_includes_window_identity(self):
        line = fg.describe_occluder((1884, 1158), _info())
        self.assertIn("点(1884,1158)", line)
        self.assertIn("class=Chrome_WidgetWin_1", line)
        self.assertIn('title="哔哩哔哩"', line)
        self.assertIn("pid=4242", line)
        self.assertIn("exe=chrome.exe", line)
        self.assertIn("rect=(1200,900)-(2400,1400)", line)

    def test_flags_map_to_exstyles(self):
        line = fg.describe_occluder(
            (10, 20),
            _info(exstyle=fg.WS_EX_TOPMOST | fg.WS_EX_LAYERED | fg.WS_EX_TRANSPARENT),
        )
        self.assertIn("样式=TOPMOST,LAYERED,TRANSPARENT", line)

    def test_plain_window_has_no_flags(self):
        self.assertIn("样式=normal", fg.describe_occluder((0, 0), _info()))

    def test_missing_fields_do_not_crash(self):
        line = fg.describe_occluder((5, 6), {})
        self.assertIn("class=?", line)
        self.assertIn("exe=?", line)
        self.assertIn("rect=(0,0)-(0,0)", line)


class SummarizeOccludersTest(unittest.TestCase):
    def test_dedupes_same_window(self):
        items = [_info(), _info(), _info(exe="explorer.exe", cls="Shell_TrayWnd")]
        self.assertEqual(
            fg.summarize_occluders(items),
            "chrome.exe(Chrome_WidgetWin_1)、explorer.exe(Shell_TrayWnd)",
        )

    def test_empty_list(self):
        self.assertEqual(fg.summarize_occluders([]), "")


class SamplingSwitchTest(unittest.TestCase):
    def test_attach_false_disables_sampling(self):
        self.assertFalse(fg.sampling_enabled_by_attach({"occlusion_sampling": False}))
        self.assertFalse(fg.sampling_enabled_by_attach({"occlusion_sampling": "0"}))

    def test_attach_true_keeps_sampling(self):
        self.assertTrue(fg.sampling_enabled_by_attach({"occlusion_sampling": True}))
        self.assertTrue(fg.sampling_enabled_by_attach({"occlusion_sampling": "yes"}))

    def test_keep_foreground_switch_is_independent(self):
        self.assertFalse(fg.enabled_by_attach({"keep_foreground": False}))
        self.assertTrue(fg.sampling_enabled_by_attach({"keep_foreground": False}))


class SamplePointsTest(unittest.TestCase):
    def test_points_stay_inside_client(self):
        for fx, fy in fg.SAMPLE_POINTS:
            self.assertGreater(fx, 0.0)
            self.assertLess(fx, 1.0)
            self.assertGreater(fy, 0.0)
            self.assertLess(fy, 1.0)


if __name__ == "__main__":
    unittest.main()
