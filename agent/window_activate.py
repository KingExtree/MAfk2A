"""在后台持续给游戏窗口补发 WM_ACTIVATE，让 Unity 不把注入的触摸丢掉。

为什么需要
----------
MaaFW 的 AnchoredTouch 注入的是合成触控（WM_POINTER），设计上「不移动光标、不改变
前台窗口」，因此不会给目标窗口发激活消息。而 Unity 的 Input System 默认
backgroundBehavior = ResetAndDisableNonBackgroundDevices：窗口失焦后非后台设备被停用，
指针事件即使送达也不处理——表现就是「注入接口返回成功，游戏毫无反应」。

上游 issue MaaXYZ/MaaFramework#1642 记录的正是这个组合，并实测「每次操作前补发
WM_ACTIVATE 后基本恢复」。MaaFW 自己的 MessageInput 每次输入前也是这么干的
（source/MaaWin32ControlUnit/Input/InputUtils.h 里的 send_activate_message）。

怎么做
------
开一个 daemon 线程：只要目标窗口存在且不是当前前台窗口，就每个 interval 秒
PostMessageW(hwnd, WM_ACTIVATE, WA_ACTIVE, 0)。窗口在前台时什么都不发，避免
自己干扰正在进行的操作。

本模块只用 ctypes，不依赖 MaaFW，方便脱离游戏单测（非 Windows 上 import 不报错，
线程启动后才会真正调用 user32）。
"""
import ctypes
import os
import sys
import threading

WM_ACTIVATE = 0x0006
WA_ACTIVE = 1

# 间隔要明显小于一次识别的间隔，保证点击送到时窗口「刚被激活」
DEFAULT_INTERVAL = 0.2

# 游戏窗口的类名（interface.json 里的 class_regex 也是它）。
# 用类名而不是标题：标题里有中文，而且用户可能改窗口标题。
GAME_WINDOW_CLASS = "UnityWndClass"


def should_post(hwnd, foreground) -> bool:
    """窗口句柄有效、且不是前台窗口时才需要补发激活消息。"""
    return bool(hwnd) and hwnd != foreground


def normalize_hwnd(value) -> int:
    """把 controller.info 里的 hwnd（可能是 int/字符串/None）统一成 int，无效返回 0。"""
    try:
        hwnd = int(value)
    except (TypeError, ValueError):
        return 0
    return hwnd if hwnd > 0 else 0


def hwnd_from_controller(controller) -> int:
    """从 MaaFW 控制器读 hwnd；读不到返回 0（交给 FindWindow 兜底）。"""
    if controller is None:
        return 0
    try:
        info = controller.info
    except Exception:
        return 0
    if not isinstance(info, dict):
        return 0
    return normalize_hwnd(info.get("hwnd"))


class ActivationKeeper:
    """周期性补发 WM_ACTIVATE 的后台线程。"""

    def __init__(self, interval: float = DEFAULT_INTERVAL, log=None):
        self.interval = interval
        self.sent = 0
        self._log = log or (lambda msg: None)
        self._hwnd = 0
        self._stop = threading.Event()
        self._thread = None

    @property
    def hwnd(self) -> int:
        return self._hwnd

    def start(self, hwnd: int = 0) -> bool:
        """启动（已启动时只更新句柄）。返回是否新起了线程。"""
        if hwnd:
            self._hwnd = normalize_hwnd(hwnd)
        if self._thread is not None and self._thread.is_alive():
            return False
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name="window-activate", daemon=True
        )
        self._thread.start()
        self._log(f"激活保活线程已启动 hwnd={self._hwnd} interval={self.interval}s")
        return True

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=2)

    # ------------------------------------------------------------ 内部

    def _resolve_hwnd(self, u32) -> int:
        """缓存的句柄失效时按窗口类名重新找一次。"""
        if self._hwnd and u32.IsWindow(self._hwnd):
            return self._hwnd
        found = u32.FindWindowW(GAME_WINDOW_CLASS, None)
        self._hwnd = normalize_hwnd(found)
        return self._hwnd

    def _run(self) -> None:
        if sys.platform != "win32":
            self._log("激活保活线程仅在 Windows 上工作，已跳过")
            return
        from ctypes import wintypes

        u32 = ctypes.WinDLL("user32", use_last_error=True)
        u32.FindWindowW.restype = wintypes.HWND
        u32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        u32.GetForegroundWindow.restype = wintypes.HWND
        u32.PostMessageW.argtypes = [
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]

        last_error = ""
        while not self._stop.is_set():
            try:
                hwnd = self._resolve_hwnd(u32)
                if hwnd and should_post(hwnd, u32.GetForegroundWindow()):
                    u32.PostMessageW(hwnd, WM_ACTIVATE, WA_ACTIVE, 0)
                    self.sent += 1
                    last_error = ""
            except Exception as exc:  # 线程不能因为一次异常就死掉
                message = f"{type(exc).__name__}: {exc}"
                if message != last_error:
                    self._log(f"激活保活线程异常：{message}")
                    last_error = message
            self._stop.wait(self.interval)


_KEEPER = ActivationKeeper()


def ensure_started(controller=None, log=None) -> bool:
    """幂等启动全局保活线程。设置 MAFKA_DISABLE_WINDOW_ACTIVATE=1 可关闭。"""
    if os.environ.get("MAFKA_DISABLE_WINDOW_ACTIVATE") == "1":
        return False
    if log is not None:
        _KEEPER._log = log
    return _KEEPER.start(hwnd_from_controller(controller))


def stop() -> None:
    _KEEPER.stop()


def sent_count() -> int:
    return _KEEPER.sent


if __name__ == "__main__":  # 手动调试：python agent/window_activate.py
    if sys.platform != "win32":
        raise SystemExit("仅 Windows 可用")
    k = ActivationKeeper(log=print)
    k.start()
    try:
        while True:
            pass
    except KeyboardInterrupt:
        k.stop()
        print(f"共补发 {k.sent} 次")
