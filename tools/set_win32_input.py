"""把 Win32 输入方式写进已部署整合包的实例配置。

背景：MFAAvalonia 的 `ConfigureMaaProcessorForWin32` 会用 `config/instances/*.json`
里的 `Win32ControlMouseType` / `Win32ControlKeyboardType` **无条件覆盖**控制器设置，
`interface.json` 里的 `win32.mouse` 只是缺省值。于是「后台 + 锚定触控」（AnchoredTouch，
不移动光标也不移动窗口，避免运行中动鼠标导致点击偏移）这种界面下拉里没有的选项，
只能改实例配置。

写枚举名会被旧绑定的 `Enum.Parse` 拒绝（整合包自带的 MaaFramework.Binding 5.10.0
不认识 AnchoredTouch）；MFAAvalonia 的 `UniversalEnumConverter` 对 JSON **整数**
直接 `Enum.ToObject`，不做成员校验，所以这里一律写整数。

发布包已经由 `tools/install.py` 的 `install_default_instance()` 预置同名文件，下载完整包
的用户不需要再跑本脚本；它留给「从 MFA 内部更新」（只替换 resource/）或早期安装的老用户。

用法：
    python tools/set_win32_input.py <整合包目录>                    # AnchoredTouch + PostMessage
    python tools/set_win32_input.py <整合包目录> --mouse Seize --keyboard Seize
    python tools/set_win32_input.py <整合包目录> --restore          # 从最近的备份还原

改完需要重启 MFAAvalonia 才生效。备份写在同目录 `<文件名>.bak-<时间戳>`。
"""

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

# MaaWin32InputMethod 的取值（与 MaaDef.h 一致）
MOUSE_METHODS = {
    "None": 0,
    "Seize": 1,
    "SendMessage": 2,
    "PostMessage": 4,
    "LegacyEvent": 8,
    "SendMessageWithCursorPos": 32,
    "PostMessageWithCursorPos": 64,
    "SendMessageWithWindowPos": 128,
    "PostMessageWithWindowPos": 256,
    "Interception": 512,
    "AnchoredTouch": 1024,
}
KEYBOARD_METHODS = {k: v for k, v in MOUSE_METHODS.items() if k not in ("Interception", "AnchoredTouch")}


def resolve(table, value, what):
    if value.isdigit():
        return int(value)
    if value not in table:
        sys.exit(f"未知的 {what}：{value}（可选：{'、'.join(table)}，或直接给整数）")
    return table[value]


def main() -> int:
    parser = argparse.ArgumentParser(description="设置整合包实例配置里的 Win32 输入方式")
    parser.add_argument("bundle", help="整合包目录（含 config/instances/）")
    parser.add_argument("--mouse", default="AnchoredTouch", help="鼠标方式，默认 AnchoredTouch(1024)")
    parser.add_argument("--keyboard", default="PostMessage", help="键盘方式，默认 PostMessage(4)")
    parser.add_argument("--restore", action="store_true", help="从最近的备份还原，忽略 --mouse/--keyboard")
    args = parser.parse_args()

    instances = Path(args.bundle) / "config" / "instances"
    files = sorted(p for p in instances.glob("*.json") if not p.name.startswith("."))
    if not files:
        sys.exit(f"没找到实例配置：{instances}（先启动一次 MFAAvalonia 让它在 config/instances 下生成 default.json）")

    if args.restore:
        return do_restore(files)

    mouse = resolve(MOUSE_METHODS, args.mouse, "鼠标方式")
    keyboard = resolve(KEYBOARD_METHODS, args.keyboard, "键盘方式")
    stamp = time.strftime("%Y%m%d_%H%M%S")
    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        before = (data.get("Win32ControlMouseType"), data.get("Win32ControlKeyboardType"))
        if before == (mouse, keyboard):
            print(f"{path.name}: 已是 mouse={mouse} keyboard={keyboard}，跳过")
            continue
        backup = path.with_name(f"{path.name}.bak-{stamp}")
        shutil.copy2(path, backup)
        data["Win32ControlMouseType"] = mouse
        data["Win32ControlKeyboardType"] = keyboard
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{path.name}: mouse {before[0]} → {mouse}，keyboard {before[1]} → {keyboard}（备份 {backup.name}）")

    print("改完请重启 MFAAvalonia；界面上输入方式下拉会显示空白，那是不认识 1024 的正常表现，别去动它。")
    return 0


def do_restore(files) -> int:
    for path in files:
        backups = sorted(path.parent.glob(f"{path.name}.bak-*"))
        if not backups:
            print(f"{path.name}: 没有备份，跳过")
            continue
        shutil.copy2(backups[-1], path)
        print(f"{path.name}: 已从 {backups[-1].name} 还原")
    return 0


if __name__ == "__main__":
    sys.exit(main())
