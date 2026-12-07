from pathlib import Path

import json
import shutil
import sys

try:
    import jsonc
except ModuleNotFoundError as e:
    raise ImportError(
        "Missing dependency 'json-with-comments' (imported as 'jsonc').\n"
        f"Install it with:\n  {sys.executable} -m pip install json-with-comments\n"
        "Or add it to your project's requirements."
    ) from e

from configure import configure_ocr_model


working_dir = Path(__file__).parent.parent.resolve()
install_path = working_dir / Path("install")
version = len(sys.argv) > 1 and sys.argv[1] or "v0.0.1"

# the first parameter is self name
if sys.argv.__len__() < 4:
    print("Usage: python install.py <version> <os> <arch>")
    print("Example: python install.py v1.0.0 win x86_64")
    sys.exit(1)

os_name = sys.argv[2]
arch = sys.argv[3]


def get_dotnet_platform_tag():
    """自动检测当前平台并返回对应的dotnet平台标签"""
    if os_name == "win" and arch == "x86_64":
        platform_tag = "win-x64"
    elif os_name == "win" and arch == "aarch64":
        platform_tag = "win-arm64"
    elif os_name == "macos" and arch == "x86_64":
        platform_tag = "osx-x64"
    elif os_name == "macos" and arch == "aarch64":
        platform_tag = "osx-arm64"
    elif os_name == "linux" and arch == "x86_64":
        platform_tag = "linux-x64"
    elif os_name == "linux" and arch == "aarch64":
        platform_tag = "linux-arm64"
    else:
        print("Unsupported OS or architecture.")
        print("available parameters:")
        print("version: e.g., v1.0.0")
        print("os: [win, macos, linux, android]")
        print("arch: [aarch64, x86_64]")
        sys.exit(1)

    return platform_tag


def install_deps():
    if not (working_dir / "deps" / "bin").exists():
        print('Please download the MaaFramework to "deps" first.')
        print('请先下载 MaaFramework 到 "deps"。')
        sys.exit(1)

    if os_name == "android":
        shutil.copytree(
            working_dir / "deps" / "bin",
            install_path,
            dirs_exist_ok=True,
        )
        shutil.copytree(
            working_dir / "deps" / "share" / "MaaAgentBinary",
            install_path / "MaaAgentBinary",
            dirs_exist_ok=True,
        )
    else:
        shutil.copytree(
            working_dir / "deps" / "bin",
            install_path / "runtimes" / get_dotnet_platform_tag() / "native",
            ignore=shutil.ignore_patterns(
                "*MaaDbgControlUnit*",
                "*MaaThriftControlUnit*",
                "*MaaRpc*",
                "*MaaHttp*",
                "plugins",
                "*.node",
                "*MaaPiCli*",
            ),
            dirs_exist_ok=True,
        )
        shutil.copytree(
            working_dir / "deps" / "share" / "MaaAgentBinary",
            install_path / "libs" / "MaaAgentBinary",
            dirs_exist_ok=True,
        )
        shutil.copytree(
            working_dir / "deps" / "bin" / "plugins",
            install_path / "plugins" / get_dotnet_platform_tag(),
            dirs_exist_ok=True,
        )



def install_resource():

    configure_ocr_model()

    # 直接复制 resource（两套分辨率各自有完整的 pipeline + image）
    shutil.copytree(
        working_dir / "assets" / "resource",
        install_path / "resource",
        dirs_exist_ok=True,
    )
    shutil.copy2(
        working_dir / "assets" / "interface.json",
        install_path,
    )

    with open(install_path / "interface.json", "r", encoding="utf-8") as f:
        interface = jsonc.load(f)

    interface["version"] = version

    # 检测捆绑的 Python 运行时，存在则使用捆绑版本
    if os_name == "win":
        bundled_python = "python/python.exe"
    else:
        bundled_python = "python/bin/python3"

    if (install_path / bundled_python).exists():
        interface["agent"]["child_exec"] = bundled_python
        print(f"Using bundled Python: {bundled_python}")
    else:
        interface["agent"]["child_exec"] = "python"
        print("Bundled Python not found, using system python")

    # 源码目录里 interface.json 在 assets/ 下、agent 在仓库根目录，所以要写 "../agent/main.py"；
    # 发布包里 interface.json 与 agent/ 同级，这里改回 "agent/main.py"。
    interface["agent"]["child_args"] = ["agent/main.py"]

    with open(install_path / "interface.json", "w", encoding="utf-8") as f:
        jsonc.dump(interface, f, ensure_ascii=False, indent=4)


def install_chores():
    shutil.copy2(
        working_dir / "README.md",
        install_path,
    )
    shutil.copy2(
        working_dir / "LICENSE",
        install_path,
    )


def install_agent():
    shutil.copytree(
        working_dir / "agent",
        install_path / "agent",
        dirs_exist_ok=True,
    )


def _strip_mpe_keys(value):
    """递归去掉 MaaPipelineEditor 的编辑器元数据（$__mpe_* 键）。"""
    if isinstance(value, dict):
        return {
            key: _strip_mpe_keys(item)
            for key, item in value.items()
            if not key.startswith("$__mpe")
        }
    if isinstance(value, list):
        return [_strip_mpe_keys(item) for item in value]
    return value


def strip_mpe_metadata():
    """发布包里不需要编辑器元数据（里面有开发机的绝对路径），打包时剥掉。"""
    pipeline_dir = install_path / "resource" / "pipeline"
    if not pipeline_dir.exists():
        return
    for json_file in sorted(pipeline_dir.glob("*.json")):
        with open(json_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        with open(json_file, "w", encoding="utf-8") as f:
            json.dump(_strip_mpe_keys(data), f, ensure_ascii=False, indent=4)
            f.write("\n")
        print(f"  Stripped MPE metadata: {json_file.name}")


# MFA 侧的 Win32 控制器常量（MaaControllerTypes.Win32 / MaaWin32InputMethod）。
# AnchoredTouch 是 MaaFramework 5.16 才加的枚举值，随包的 MaaFramework.Binding 5.10.0
# 不认识这个名字，只能写整数。
MAA_CONTROLLER_WIN32 = 1
MAA_WIN32_INPUT_ANCHORED_TOUCH = 1024
MAA_WIN32_INPUT_POST_MESSAGE = 4


def install_default_instance():
    """预置 MFA 实例配置，让解压后的第一次启动就用上锚定触控（AnchoredTouch）。

    MFA 里 interface.json 的 ``win32.mouse`` 只是缺省值，真正生效的是
    ``config/instances/default.json``：启动时 ``HandleInputSettings`` 会把 interface
    的值写进实例，但随包的 MaaFramework.Binding 5.10.0 的 ``Win32InputMethod``
    还没有 AnchoredTouch，``Enum.TryParse`` 失败后会被静默跳过，用户于是继续沿用
    旧控制方式。这里直接预置整数 1024（``Enum.ToObject`` 不校验成员，能原样传到
    原生层），与 ``tools/set_win32_input.py`` 写的是同一个值。

    注意：只有「下载完整发布包」的用户会拿到这份文件；从 MFA 内部更新（只替换
    resource/）不会覆盖 config/，那类用户仍需运行一次 set_win32_input.py。
    """
    if os_name == "android":
        return

    with open(working_dir / "assets" / "interface.json", "r", encoding="utf-8") as f:
        interface = jsonc.load(f)

    controller = next(
        (item for item in interface.get("controller", []) if item.get("type") == "Win32"),
        {},
    )
    win32 = controller.get("win32", {})
    instance = {
        "CurrentController": MAA_CONTROLLER_WIN32,
        "CurrentControllerName": controller.get("name", "桌面端-后台"),
        "DesktopWindowClassName": win32.get("class_regex", "UnityWndClass"),
        "DesktopWindowName": win32.get("window_regex", "剑与远征：启程"),
        "Win32ControlMouseType": MAA_WIN32_INPUT_ANCHORED_TOUCH,
        "Win32ControlKeyboardType": MAA_WIN32_INPUT_POST_MESSAGE,
        "Win32ControlScreenCapType": "PrintWindow",
        "InstanceName": "配置 1",
        # MFA 启动时窗口枚举是异步的（约 0.7 s），而 StartTask 在
        # AutoDetectOnConnectionFailed=true（默认）时会跳过"是否已选设备"的检查，
        # 于是刚打开就点开始会用 hwnd=0 去建控制器，
        # 报 "Value cannot be zero. (Parameter 'info.Handle')"。
        # 关掉它：设备列表还没出来时开始会被明确拒绝（"未选择连接目标"），
        # 枚举完成后 MFA 会按上面的类名/标题自动选中窗口，再点开始即可。
        "AutoDetectOnConnectionFailed": False,
    }

    target = install_path / "config" / "instances" / "default.json"
    if target.exists():
        print(f"  Keep existing instance config: {target}")
        return

    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        json.dump(instance, f, ensure_ascii=False, indent=4)
        f.write("\n")
    print(f"  Preset instance config (AnchoredTouch=1024): {target}")


if __name__ == "__main__":
    install_deps()
    install_resource()
    install_default_instance()
    strip_mpe_metadata()
    install_chores()
    install_agent()

    print(f"Install to {install_path} successfully.")
