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
from instance_config import write_instance_config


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


def install_instance_config():
    """预置实例配置，否则 MFA 会用枚举默认的 SendMessage，AnchoredTouch 不生效。

    详见 tools/instance_config.py 的说明。
    """
    config_file = install_path / "config" / "instances" / "default.json"

    with open(install_path / "interface.json", "r", encoding="utf-8") as f:
        interface = jsonc.load(f)

    written = write_instance_config(config_file, interface)
    if written is None:
        print("No Win32 controller in interface.json, skip instance config.")
        return

    print(
        f"Wrote instance config: {config_file} "
        f"(controller={written.get('CurrentControllerName')}, "
        f"mouse={written.get('Win32ControlMouseType')}, "
        f"keyboard={written.get('Win32ControlKeyboardType')})"
    )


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


if __name__ == "__main__":
    install_deps()
    install_resource()
    install_instance_config()
    strip_mpe_metadata()
    install_chores()
    install_agent()

    print(f"Install to {install_path} successfully.")
