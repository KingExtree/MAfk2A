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

另带一块**遮挡采样**：AnchoredTouch 注入前用 WindowFromPoint 判断目标点是否被
别的窗口压住，失败只报 "still occluded"，不说是谁。这里在游戏非前台时每 2 s 在
客户区采几个常点位置，把压在上面的窗口（类名/标题/pid/exe/样式）写进日志。

开关：环境变量 MAFK2A_KEEP_FOREGROUND=0 或 AutoCampaign 的 attach 里
keep_foreground=false 可关闭保活；MAFK2A_OCCLUSION_SAMPLING=0 或 attach 里
occlusion_sampling=false 可关闭采样（便于对比测试）。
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

# --- 遮挡采样 ---------------------------------------------------------------
GWL_EXSTYLE = -20
GA_ROOT = 2
WS_EX_TOPMOST = 0x00000008
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

# 采样间隔与同一遮挡者的重复播报间隔（秒）
DEFAULT_OCCLUSION_INTERVAL = 2.0
DEFAULT_OCCLUSION_REPEAT = 30.0

# 相对客户区的采样点：正中、底部三个常用点击区、编队区上方
SAMPLE_POINTS = ((0.5, 0.5), (0.15, 0.93), (0.5, 0.93), (0.85, 0.93), (0.6, 0.75))

_FALSE_VALUES = {"0", "false", "no", "off", ""}


def _user32():
    return ctypes.windll.user32


def _prepare_user32(user32):
    """给跨位宽容易截断的接口补上 argtypes/restype（可重复调用）。"""
    from ctypes import wintypes

    user32.WindowFromPoint.argtypes = [wintypes.POINT]
    user32.WindowFromPoint.restype = wintypes.HWND
    user32.GetAncestor.argtypes = [wintypes.HWND, ctypes.c_uint]
    user32.GetAncestor.restype = wintypes.HWND
    user32.IsChild.argtypes = [wintypes.HWND, wintypes.HWND]
    user32.IsChild.restype = wintypes.BOOL
    user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetClientRect.restype = wintypes.BOOL
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowRect.restype = wintypes.BOOL
    user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    user32.ClientToScreen.restype = wintypes.BOOL


def _enable_per_monitor_dpi():
    """采样线程按物理像素工作，否则 WindowFromPoint 的坐标会被 DPI 虚拟化缩放。"""
    try:
        ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:  # noqa: BLE001 - 老系统没有该 API，退回默认行为
        pass


def _ex_style(user32, hwnd):
    try:
        getter = getattr(user32, "GetWindowLongPtrW", None) or user32.GetWindowLongW
        getter.restype = ctypes.c_ssize_t
        getter.argtypes = [ctypes.c_void_p, ctypes.c_int]
        return int(getter(hwnd, GWL_EXSTYLE))
    except Exception:  # noqa: BLE001
        return 0


def _process_exe(pid):
    """由 pid 取可执行文件名，拿不到就返回 ?。"""
    if not pid:
        return "?"
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return "?"
        try:
            buf = ctypes.create_unicode_buffer(260)
            size = ctypes.c_uint32(260)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return buf.value.rsplit("\\", 1)[-1]
        finally:
            kernel32.CloseHandle(handle)
    except Exception:  # noqa: BLE001 - 权限不足等情况只影响可读性
        pass
    return "?"


def describe_occluder(point, info):
    """把一次命中的窗口信息格式化成一行（纯函数，便于单测）。"""
    exstyle = int(info.get("exstyle", 0))
    flags = []
    if exstyle & WS_EX_TOPMOST:
        flags.append("TOPMOST")
    if exstyle & WS_EX_LAYERED:
        flags.append("LAYERED")
    if exstyle & WS_EX_TRANSPARENT:
        flags.append("TRANSPARENT")
    style = ",".join(flags) or "normal"
    rect = info.get("rect") or (0, 0, 0, 0)
    return (
        f"点({point[0]},{point[1]}) 命中 class={info.get('cls') or '?'} "
        f"title=\"{info.get('title') or ''}\" pid={info.get('pid', 0)} "
        f"exe={info.get('exe') or '?'} 样式={style} "
        f"rect=({rect[0]},{rect[1]})-({rect[2]},{rect[3]})"
    )


def summarize_occluders(occluders):
    """去重后的遮挡者清单，形如 chrome.exe(Chrome_WidgetWin_1)、explorer.exe(Shell_TrayWnd)。"""
    seen = []
    for info in occluders:
        item = f"{info.get('exe') or '?'}({info.get('cls') or '?'})"
        if item not in seen:
            seen.append(item)
    return "、".join(seen)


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

    def __init__(
        self,
        interval=DEFAULT_INTERVAL,
        repost_interval=DEFAULT_REPOST_INTERVAL,
        occlusion_interval=DEFAULT_OCCLUSION_INTERVAL,
        occlusion_repeat=DEFAULT_OCCLUSION_REPEAT,
    ):
        self._interval = interval
        self._repost_interval = repost_interval
        self._occlusion_interval = occlusion_interval
        self._occlusion_repeat = occlusion_repeat
        self._stop = threading.Event()
        self._thread = None
        self._hwnd = None
        self._last_post = 0.0
        self._posts = 0
        self._last_sample = 0.0
        self._occluder_seen = {}
        self._occluded_now = False
        self._occlusion_events = 0
        self.sampling = True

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
        print(f"[ForegroundGuard] 已停止（共补发 {self._posts} 次，遮挡事件 {self._occlusion_events} 次）")

    def _loop(self):
        _enable_per_monitor_dpi()
        while not self._stop.is_set():
            try:
                self._tick()
            except Exception as exc:  # noqa: BLE001 - 保活失败不能影响推关
                print(f"[ForegroundGuard] 检查失败: {exc}")
            self._stop.wait(self._interval)

    def _tick(self):
        user32 = _user32()
        _prepare_user32(user32)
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
            self._clear_occlusion()
            return

        self._sample_occlusion(user32, hwnd)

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

    # --- 遮挡采样 -----------------------------------------------------------
    def _sample_occlusion(self, user32, hwnd):
        """游戏非前台时，看看客户区里那几个点是不是被别的窗口压住了。"""
        if not self.sampling:
            return
        now = time.monotonic()
        if now - self._last_sample < self._occlusion_interval:
            return
        self._last_sample = now

        from ctypes import wintypes

        client = wintypes.RECT()
        if not user32.GetClientRect(hwnd, ctypes.byref(client)):
            return
        width, height = client.right - client.left, client.bottom - client.top
        if width <= 0 or height <= 0:
            return
        origin = wintypes.POINT(0, 0)
        if not user32.ClientToScreen(hwnd, ctypes.byref(origin)):
            return

        occluders = []
        for fx, fy in SAMPLE_POINTS:
            point = wintypes.POINT(origin.x + int(width * fx), origin.y + int(height * fy))
            hit = user32.WindowFromPoint(point)
            if not hit or hit == hwnd:
                continue
            root = user32.GetAncestor(hit, GA_ROOT)
            if root == hwnd or user32.IsChild(hwnd, hit):
                continue
            occluders.append(self._describe_window(user32, point, hit))

        if not occluders:
            self._clear_occlusion()
            return

        first_time = not self._occluded_now
        self._occluded_now = True
        self._occlusion_events += 1
        if first_time:
            print(
                f"[ForegroundGuard] 检测到游戏窗口被遮挡（{len(occluders)}/{len(SAMPLE_POINTS)} 个采样点）："
                f"{summarize_occluders(occluders)}"
            )
        for item in occluders:
            key = item["hwnd"]
            if now - self._occluder_seen.get(key, 0.0) >= self._occlusion_repeat:
                self._occluder_seen[key] = now
                print(f"[ForegroundGuard] 遮挡者：{describe_occluder(item['point'], item)}")

    def _clear_occlusion(self):
        if not self._occluded_now:
            return
        self._occluded_now = False
        self._occluder_seen.clear()
        print("[ForegroundGuard] 遮挡已消失")

    def _describe_window(self, user32, point, hwnd):
        from ctypes import wintypes

        cls = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, cls, 128)
        title = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, title, 256)
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        rect = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        return {
            "hwnd": hwnd,
            "point": (point.x, point.y),
            "cls": cls.value,
            "title": title.value,
            "pid": pid.value,
            "exe": _process_exe(pid.value),
            "exstyle": _ex_style(user32, hwnd),
            "rect": (rect.left, rect.top, rect.right, rect.bottom),
        }


_guard = ForegroundGuard()


def _enabled(attach, key, env_name, default="1"):
    import os

    value = attach.get(key) if isinstance(attach, dict) else None
    if value is None:
        value = os.environ.get(env_name, default)
    return str(value).strip().lower() not in _FALSE_VALUES


def enabled_by_attach(attach):
    """attach 里的 keep_foreground 覆盖环境变量，默认开启。"""
    return _enabled(attach, "keep_foreground", "MAFK2A_KEEP_FOREGROUND")


def sampling_enabled_by_attach(attach):
    """遮挡采样单独开关，默认开启（只写日志，不改窗口状态）。"""
    return _enabled(attach, "occlusion_sampling", "MAFK2A_OCCLUSION_SAMPLING")


def start(attach=None, hwnd=None):
    if not enabled_by_attach(attach):
        print("[ForegroundGuard] 已按配置关闭")
        return False
    _guard.sampling = sampling_enabled_by_attach(attach)
    print(f"[ForegroundGuard] 遮挡采样：{'开启' if _guard.sampling else '关闭'}")
    _guard.start(hwnd)
    return True


def stop():
    _guard.stop()
