"""生成发布包预置的 MFA 实例配置（config/instances/default.json）。

为什么需要它：
MFA 运行时不读 interface.json 里的 controller.win32 段——
``MaaProcessor.ConfigureMaaProcessorForWin32`` 会用 ``config/instances/<id>.json`` 里的值
无条件覆盖，所以 interface.json 写 ``"mouse": "AnchoredTouch"`` 对实际输入方式没有影响。
实例配置缺键时回落的是代码里的默认值 ``SendMessage``（历史默认），新用户装完就没有
AnchoredTouch 了，因此发布包要把这几项直接写进实例配置。

为什么写数字而不是枚举名：
MFA 2.16.x 自带的 C# 绑定是 5.10.0，``Win32InputMethod`` 枚举里没有 AnchoredTouch，
写字符串会在 ``Enum.Parse`` 时抛异常；而实例配置里的 JSON 整数走 ``Enum.ToObject``，
不做成员校验，所以写数值最稳（界面上那一项会显示成空白，属正常）。
"""

CONTROLLER_TYPE = "Win32"
SCREENCAP_BACKGROUND = "Background"
# MaaWin32InputMethod_AnchoredTouch = 1 << 10
MOUSE_ANCHORED_TOUCH = 1024
# MaaWin32InputMethod_PostMessage = 4
KEYBOARD_POST_MESSAGE = 4


def pick_default_controller(interface):
    """挑出预置的默认控制器名：优先 AnchoredTouch 那台，否则第一台 Win32。

    返回 None 表示 interface.json 里没有 Win32 控制器（此时调用方应跳过写实例配置）。
    """
    controllers = interface.get("controller") or []
    for controller in controllers:
        win32 = controller.get("win32") or {}
        if win32.get("mouse") == "AnchoredTouch":
            return controller.get("name")
    for controller in controllers:
        if controller.get("type") == CONTROLLER_TYPE:
            return controller.get("name")
    return None


def build_instance_config(controller_name):
    """预置的实例配置：只写控制方式相关的键，其余交给 MFA 自己的默认值。"""
    config = {
        "CurrentController": CONTROLLER_TYPE,
        "Win32ControlScreenCapType": SCREENCAP_BACKGROUND,
        "Win32ControlMouseType": MOUSE_ANCHORED_TOUCH,
        "Win32ControlKeyboardType": KEYBOARD_POST_MESSAGE,
    }
    if controller_name:
        config["CurrentControllerName"] = controller_name
    return config


def merge_instance_config(preset, existing):
    """用预置值覆盖控制方式，保留实例配置里其余键（任务勾选、资源等）。"""
    merged = dict(preset)
    for key, value in (existing or {}).items():
        if key not in merged:
            merged[key] = value
    return merged


def write_instance_config(config_path, interface, existing=None):
    """把预置实例配置写到 config_path。

    existing 为 None 时读取已存在的文件（存在就只覆盖控制方式，保留其他键）；
    返回实际写入的配置字典；interface.json 里没有 Win32 控制器时返回 None、不写文件。
    """
    import json

    controller_name = pick_default_controller(interface)
    if controller_name is None:
        return None

    if existing is None and config_path.exists():
        try:
            existing = json.loads(config_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            existing = {}

    merged = merge_instance_config(build_instance_config(controller_name), existing)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(
        json.dumps(merged, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return merged
