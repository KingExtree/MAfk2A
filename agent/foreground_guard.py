"""游戏窗口保活：让 Unity 客户端在非前台时仍认为自己是激活状态。

背景：
- MaaFramework 的 AnchoredTouch 只做合成触控注入（CreateSyntheticPointerDevice +
  InjectSyntheticPointerInput），按设计**不会激活目标窗口**；
- 实测 PC 客户端在「非前台」时有时不处理这些点位：日志里 touch_down/touch_up
  都发出去了、hwnd_ 也正确，但按钮没有反应；
- 背景截图走 PrintWindow，窗口不在前台照样截得到，所以日志上看不出问题。

做法：起一个常驻线程，每 200 ms 查一次 GetForegroundWindow()：
- 游戏已经是前台 → 什么都不发（本来就能点）；
- 不是前台 → 补 PostMessageW(hwnd, WM_ACTIVATE, WA_ACTIVE) 与 WM_ACTIVATEAPP(TRUE)。
  只让游戏「以为自己被激活」，不调用 SetForegroundWindow，不抢焦点、不挪窗口。

开关：环境变量 MAFK2A_KEEP_FOREGROUND=0 或 AutoCampaign 的 attach 里
keep_foreground=false 可关闭（便于对比测试）。
"""
import ctypes
import threading
import time

GAME_WINDOW_CLASS = "UnityWndClass"
GAME_WINDOW_TITLE = "剑与远征"

WM_ACTIVATE = 0x0006
WM_ACTIVATEAPP = 0x001C
WA_ACTIVE = 1

DEFAULT_INTERVAL = 0.2
# 补发后至少隔这么久才再补一次，避免游戏不吃这条消息时每秒灌 5 条
DEFAULT_REPOST_INTERVAL = 1.0

_FALSE_VALUES = {"0", "false", "no", "off", ""}


def _user32():
    return ctypes.windll.user32


def find_game_window():
    """按类名 + 标题找游戏窗口，找不到返回 None。"""
    try:
        from ctypes import wintypes

        user32 = _user32()
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def _enum(hwnd, _lparam):
            cls = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(hwnd, cls, 64)
            if cls.value != GAME_WINDOW_CLASS:
                return True
            title = ctypes.create_unicode_buffer(128)
            user32.GetWindowTextW(hwnd, title, 128)
            if GAME_WINDOW_TITLE in title.value:
                found.append(hwnd)
            return True

        user32.EnumWindows(_enum, 0)
        return found[0] if found else None
    except Exception:  # noqa: BLE001 - 非 Windows / 权限问题一律当找不到
        return None


class ForegroundGuard:
    """非前台时给游戏窗口补激活消息的后台线程。"""

    def __init__(self, interval=DEFAULT_INTERVAL, repost_interval=DEFAULT_REPOST_INTERVAL):
        self._interval = interval
        self._repost_interval = repost_interval
        self._stop = threading.Event()
        self._thread = None
        self._hwnd = None
        self._last_post = 0.0
        self._posts = 0

    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self, hwnd=None):
        if self.running:
            if hwnd and not self._hwnd:
                self._hwnd = hwnd
            return
        self._hwnd = hwnd
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="foreground-guard", daemon=True)
        self._thread.start()
        print(f"[ForegroundGuard] 已启动（间隔 {self._interval * 1000:.0f} ms）")

    def stop(self):
        if not self.running:
            return
        self._stop.set()
        thread = self._thread
        self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.0)
        print(f"[ForegroundGuard] 已停止（共补发 {self._posts} 次）")

    def _loop(self):
        while not self._stop.is_set():
            try:
                self._tick()
            except Exception as exc:  # noqa: BLE001 - 保活失败不能影响推关
                print(f"[ForegroundGuard] 检查失败: {exc}")
            self._stop.wait(self._interval)

    def _tick(self):
        user32 = _user32()
        hwnd = self._hwnd
        if hwnd and not user32.IsWindow(hwnd):
            self._hwnd = hwnd = None
        if not hwnd:
            hwnd = find_game_window()
            if not hwnd:
                return
            self._hwnd = hwnd
            print(f"[ForegroundGuard] 已绑定游戏窗口 hwnd={hwnd}")

        # 最小化 / 不可见时补激活没有意义（渲染和输入都不可用）
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return

        if user32.GetForegroundWindow() == hwnd:
            self._last_post = 0.0
            return

        now = time.monotonic()
        if now - self._last_post < self._repost_interval:
            return

        thread_id = user32.GetWindowThreadProcessId(hwnd, None)
        user32.PostMessageW(hwnd, WM_ACTIVATEAPP, 1, thread_id)
        user32.PostMessageW(hwnd, WM_ACTIVATE, WA_ACTIVE, 0)
        self._last_post = now
        self._posts += 1
        if self._posts == 1 or self._posts % 50 == 0:
            print(f"[ForegroundGuard] 已补发激活消息 {self._posts} 次（前台句柄={user32.GetForegroundWindow()}）")


_guard = ForegroundGuard()


def enabled_by_attach(attach):
    """attach 里的 keep_foreground 覆盖环境变量，默认开启。"""
    import os

    value = attach.get("keep_foreground") if isinstance(attach, dict) else None
    if value is None:
        value = os.environ.get("MAFK2A_KEEP_FOREGROUND", "1")
    return str(value).strip().lower() not in _FALSE_VALUES


def start(attach=None, hwnd=None):
    if not enabled_by_attach(attach):
        print("[ForegroundGuard] 已按配置关闭")
        return False
    _guard.start(hwnd)
    return True


def stop():
    _guard.stop()
