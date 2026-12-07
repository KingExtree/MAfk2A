"""
MAFK2A 自定义动作

约定：
- 决策（选项解析、失败后怎么走）放在 campaign_state.py，可脱离游戏单测；
- 坐标、分辨率后缀统一由 coords.py 提供，动作里不出现硬编码坐标；
- 所有"下一步"都通过 context.override_next 改写，pipeline 里不写死分支。
"""
import json
import subprocess
import time
import ctypes

from maa.agent.agent_server import AgentServer
from maa.custom_action import CustomAction
from maa.context import Context

import campaign_state
import coords


# =============================================
# 常量
# =============================================

# 终止节点：所有尝试都失败后停在这里。CampaignAbort 会让整个任务显式失败，
# 避免"什么都没做成"却显示任务成功。
STOP_NODE = "CampaignStop"

# 恢复节点在 pipeline 里叫 "CampaignRecover"（关键节点的 on_error 指向它），
# 动作本体见文件末尾的 CampaignRecover 类。

# 单轮任务允许的自动恢复次数，超过则走求助/停止
RECOVER_LIMIT = 2

# 求救文本
HELP_TEXT = "救救孩子"

# 战斗结算的等待已经下沉到 pipeline：WaitBattleEnd 节点用 next=[VictoryIndicator, DefeatIndicator]
# + timeout/rate_limit 让框架自己轮询，这里不再保留轮询参数。

# 各步骤点击后的等待（秒）
WAIT_SHORT = 1.5
WAIT_MEDIUM = 2.0


# =============================================
# 工具函数
# =============================================

def _get_param(argv, key, default=None):
    """兼容不同 MAA 版本：custom_action_param 可能是 dict、JSON 字符串或普通字符串"""
    param = argv.custom_action_param
    if isinstance(param, dict):
        return param.get(key, default)
    if isinstance(param, str) and param:
        try:
            return json.loads(param).get(key, default)
        except json.JSONDecodeError:
            pass
    return default


def _task(name: str) -> str:
    """返回带分辨率后缀的 task 名"""
    return name + _RES_SUFFIX


def _update_try_formation(context: Context, formation_index: int, mode: str):
    """更新 TryFormation 节点的参数。

    注意：必须写完整的结构化 action。只写顶层 custom_action_param 时，
    节点里已有的 action 对象会盖掉它，覆盖实际不生效。
    """
    context.override_pipeline({
        _task("TryFormation"): {
            "action": {
                "type": "Custom",
                "param": {
                    "custom_action": "CampaignFormationSelect",
                    "custom_action_param": {
                        "formation_index": str(formation_index),
                        "campaign_mode": mode,
                    },
                },
            },
        }
    })


def _click(context: Context, name: str):
    """点击 coords 里登记的坐标（点击失败会抛异常，由框架标记节点失败）。"""
    x, y = coords.get(name)
    context.tasker.controller.post_click(x, y).wait()


def _input_text(context: Context, text: str) -> bool:
    """输入文本：优先走控制器（后台窗口也能输入），失败再退回剪贴板。"""
    controller = context.tasker.controller
    post_input_text = getattr(controller, "post_input_text", None)
    if post_input_text is not None:
        try:
            job = post_input_text(text)
            wait = getattr(job, "wait", None)
            if wait is not None:
                wait()
            return True
        except Exception as exc:  # noqa: BLE001 - 各 maafw 版本异常类型不统一
            print(f"[input_text] 控制器文本输入失败: {exc}")
    else:
        print("[input_text] 当前 maafw 没有 post_input_text，改用剪贴板兜底")

    return _clipboard_input_text(text)


def _clipboard_input_text(text: str) -> bool:
    """兜底方案：写剪贴板 + 全局 Ctrl+V。

    keybd_event 发给的是当前前台窗口，游戏没焦点时可能输入到别的程序里，
    所以只作为兜底，不作为主路径。
    """
    if not hasattr(ctypes, "windll"):
        print("[input_text] 非 Windows 环境，无法兜底输入")
        return False
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", f"Set-Clipboard -Value '{text}'"],
            check=False,
        )
    except OSError as exc:
        print(f"[input_text] 写入剪贴板失败: {exc}")
        return False

    time.sleep(0.3)
    user32 = ctypes.windll.user32
    user32.keybd_event(0x11, 0, 0, 0)   # Ctrl down
    user32.keybd_event(0x56, 0, 0, 0)   # V down
    user32.keybd_event(0x56, 0, 2, 0)   # V up
    user32.keybd_event(0x11, 0, 2, 0)   # Ctrl up
    return True


# =============================================
# 任务状态（模块级；每次 CampaignInit 全量重置）
# =============================================
_campaign_state = {
    "mode": "phantom",        # phantom=幻灵挑战, normal=普通挑战
    "formation_index": 1,     # 1~10
}

_challenge_scope = "both"     # both / phantom / normal
_retry_limit = 0              # 0=不重试, 1~5=次数, -1=无限
_retry_count = 0
_recover_count = 0
HELP_CHAT_ENABLED = False     # 是否开启「救救孩子」，默认关闭
_RES_SUFFIX = ""              # ""=720x1280 与 550x978（归一化后共用）, "_1080"=1920x1080


def _entry_node(mode: str) -> str:
    """当前模式下该进的入口节点（带分辨率后缀）

    入口是「赛季挂机关卡」页底部的固定坐标：幻灵模式点左侧「幻灵挑战」，
    普通模式点右侧「挑战」。两者点完都回到战斗准备页的 OpenRecommended。
    """
    return _task("CampaignEnterStagePhantom") if mode == "phantom" else _task("CampaignEnterStageNormal")


def _set_stage_entry(context: Context, mode: str):
    """把「赛季挂机关卡」页识别后的去向，改成当前模式的入口固定点。

    三条路都要改：CampaignStageProbe 是起手探测（可能一上来就在关卡页），
    CampaignStagePage 是「玩法目录 → 挂机关卡」点完之后跳到的落点，
    CampaignStageFallback 是结算/战败点击点歪、退回选关页时的兜底落点。
    漏改任何一条，普通模式都会串到幻灵入口去。
    """
    entry = _entry_node(mode)
    context.override_pipeline({
        _task("CampaignStagePage"): {"next": [entry]},
        _task("CampaignStageProbe"): {"next": [entry]},
        _task("CampaignStageFallback"): {"next": [entry]},
    })


def _goto_help_or_stop(context: Context, node_name: str):
    """彻底没辙了：开了求助就退回聊天界面发求救，否则停到终止节点。"""
    if HELP_CHAT_ENABLED:
        for _ in range(2):
            _click(context, "BACK_BUTTON")
            time.sleep(WAIT_SHORT)
        context.override_next(node_name, [_task("CampaignHelpChat")])
        return

    print("[Campaign] 未开启求助，直接停止")
    context.override_next(node_name, [STOP_NODE])


GAME_WINDOW_CLASS = "UnityWndClass"
GAME_WINDOW_TITLE = "剑与远征"


def _activate_game_window() -> bool:
    """把游戏窗口激活到前台。

    MaaFramework 的 AnchoredTouch 只做合成触控注入，不会激活目标窗口；
    PC 客户端在非前台时可能不响应点位（表现为“有触摸特效但按钮没反应”）。
    任务开始时主动 Restore + SetForegroundWindow，失败也不影响主流程。
    """
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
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
        if not found:
            print("[CampaignInit] 未找到游戏窗口，跳过激活")
            return False

        hwnd = found[0]
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
        user32.BringWindowToTop(hwnd)
        print(f"[CampaignInit] 已激活游戏窗口 hwnd={hwnd}")
        return True
    except Exception as exc:  # noqa: BLE001 - 激活失败不能影响推关
        print(f"[CampaignInit] 激活游戏窗口失败: {exc}")
        return False


# =============================================
# 自定义动作
# =============================================

@AgentServer.custom_action("CampaignInit")
class CampaignInit(CustomAction):
    """初始化：读取挑战类型/分辨率/重试次数，设置初始模式与入口。"""

    def run(self, context, argv):
        global HELP_CHAT_ENABLED, _RES_SUFFIX, _challenge_scope
        global _retry_limit, _retry_count, _recover_count

        # agent 进程常驻，这里必须把状态全部重置，避免上一轮的值残留到这一轮
        _campaign_state["formation_index"] = 1
        _retry_count = 0
        _recover_count = 0
        _RES_SUFFIX = ""

        # 先把游戏窗口激活到前台：AnchoredTouch 只注入触控，不会激活窗口，
        # 非前台时客户端可能吞掉点击（表现为有特效、无响应）。
        _activate_game_window()

        # 参数存放在 AutoCampaign 节点的 attach 扩展字段中。
        # attach 在多次 pipeline_override 时用 dict merge 累积合并，不会像顶层字段那样被丢弃，
        # 也不会像 custom_action_param 那样被整体覆盖。
        data = context.get_node_data("AutoCampaign") or {}
        attach = data.get("attach", {}) or {}

        HELP_CHAT_ENABLED = str(attach.get("send_help", "false")).strip().lower() == "true"
        if HELP_CHAT_ENABLED:
            print("[CampaignInit] 已开启「救救孩子」")

        raw_scope = attach.get("challenge", "both")
        _challenge_scope = campaign_state.normalize_scope(raw_scope)
        if _challenge_scope != str(raw_scope).strip().lower():
            print(f"[CampaignInit] 未知挑战类型: {raw_scope}, 回退 both")

        _campaign_state["mode"] = campaign_state.initial_mode(_challenge_scope)

        _retry_limit = campaign_state.parse_retry_limit(attach.get("retry", "0"))

        # 读取全局分辨率选项，切换坐标 & task 后缀
        res_key = str(attach.get("resolution", "portrait"))
        coords.set_resolution_by_key(res_key)
        _RES_SUFFIX = coords.suffix_for(res_key)

        # 截图归一化：识别全部在基准画布上做，点击坐标由框架换算回真实分辨率；
        # 按长边归一，一套模板/一套坐标就能覆盖同比例的不同窗口尺寸：
        #   竖屏 720 族：长边 1280（550×978 也归一到这里）；
        #   横屏 1080 族：长边 1920（窗口不是 1920×1080 时会缩放回该画布，
        #   MaaFramework 会自动把点击坐标映射回真实窗口）。
        try:
            if _RES_SUFFIX == "_1080":
                context.tasker.controller.set_screenshot_target_long_side(1920)
                print("[CampaignInit] 已设置截图长边缩放为 1920")
            else:
                context.tasker.controller.set_screenshot_target_long_side(1280)
                print("[CampaignInit] 已设置截图长边缩放为 1280")
        except Exception as exc:  # noqa: BLE001 - 老版本 maafw 没有这些接口
            print(f"[CampaignInit] 设置截图缩放失败: {exc}")

        _update_try_formation(context, 1, _campaign_state["mode"])

        entry = _entry_node(_campaign_state["mode"])

        # 起手支持两种现场：
        #   1) 已经在「赛季挂机关卡」页 —— CampaignStageProbe 靠右下角「连续代理」命中；
        #   2) 在主界面（大世界/家园）—— Probe 落空后走 CampaignOpenPlayMenu，
        #      识别底部「玩法目录」按钮点开菜单，再识别「挂机关卡」卡片点进关卡页。
        # 三个节点都是模板识别，不再依赖固定坐标；进关后的去向由
        # _set_stage_entry() 按当前模式改写成固定坐标入口（幻灵挑战 / 挑战）。
        _set_stage_entry(context, _campaign_state["mode"])
        print(f"[CampaignInit] 入口={entry} 后缀={_RES_SUFFIX!r}")
        context.override_next(
            argv.node_name,
            [_task("CampaignStageProbe"), _task("CampaignOpenPlayMenu")],
        )

        print(
            f"[CampaignInit] 分辨率={res_key}（工作空间 {coords.get_current_resolution()[0]}x{coords.get_current_resolution()[1]}）"
            f" 挑战类型={_challenge_scope} 模式={_campaign_state['mode']}"
            f" 重试上限={_retry_limit} 求助={HELP_CHAT_ENABLED} 入口={entry}"
        )
        return True


@AgentServer.custom_action("CampaignFormationSelect")
class CampaignFormationSelect(CustomAction):
    """在推荐阵容界面，点 N-1 次右箭头翻到目标阵容页"""

    def run(self, context, argv):
        try:
            index = int(_get_param(argv, "formation_index", "1"))
        except (ValueError, TypeError):
            index = 1

        if index < 1 or index > campaign_state.MAX_FORMATION_INDEX:
            return False

        # 单次点击间隔压到 0.4s：翻到第 10 个阵容时 9 次点击约 4.1s，
        # 仍在 agent 自定义动作的 5 秒响应超时之内
        for _ in range(index - 1):
            _click(context, "RIGHT_ARROW")
            time.sleep(0.4)
        return True


@AgentServer.custom_action("CampaignResetFormation")
class CampaignResetFormation(CustomAction):
    """胜利：重置阵容 → 交给 CampaignVictoryContinue 点结算页固定坐标进下一关"""

    def run(self, context, argv):
        global _recover_count

        _recover_count = 0  # 过一次关就恢复恢复额度
        _campaign_state["formation_index"] = 1
        mode = _campaign_state["mode"]
        _update_try_formation(context, 1, mode)

        # 胜利后不再识别结算页「挑战」按钮：HandleVictory 的 post_delay 先等结算动画，
        # 然后 CampaignVictoryContinue 直接点结算页底部的固定坐标（720 是 483,1209；
        # 1080 是 1180,1014）进下一关，它的 next 指回 OpenRecommended。
        #
        # 注意：等结算走完的延迟放在节点 post_delay / pre_delay 里，不能在这里 sleep——
        # agent 侧自定义动作有 5 秒响应超时（Transceiver timeout_=5000ms），
        # 超过就会被判 socket is not alive → Node.Action.Failed → Tasker.Task.Failed。
        context.override_next(argv.node_name, [_task("CampaignVictoryContinue")])
        return True


@AgentServer.custom_action("CampaignNextFormation")
class CampaignNextFormation(CustomAction):
    """失败：换阵容 → 幻灵切普通 → 整轮重试 → 求助/停止（决策见 campaign_state）"""

    def run(self, context, argv):
        global _retry_count

        step = campaign_state.plan_after_defeat(
            mode=_campaign_state["mode"],
            scope=_challenge_scope,
            formation_index=_campaign_state["formation_index"],
            retry_limit=_retry_limit,
            retry_count=_retry_count,
        )

        if step.kind == campaign_state.STEP_NEXT_FORMATION:
            _campaign_state["formation_index"] = step.formation
            _update_try_formation(context, step.formation, step.mode)
            context.override_next(argv.node_name, [_task("BattleRetry")])
            print(f"[CampaignNextFormation] 换阵容 {step.formation}（模式={step.mode}）")
            return True

        if step.kind == campaign_state.STEP_SWITCH_MODE:
            _click(context, "BACK_BUTTON")
            time.sleep(WAIT_MEDIUM)
            _campaign_state["mode"] = step.mode
            _campaign_state["formation_index"] = step.formation
            _update_try_formation(context, step.formation, step.mode)
            _set_stage_entry(context, step.mode)
            context.override_next(argv.node_name, [_task("CampaignStagePage")])
            print("[CampaignNextFormation] 幻灵全部失败，切换到普通关卡")
            return True

        if step.kind == campaign_state.STEP_RETRY:
            _retry_count = step.retry
            if _retry_limit == -1:
                print(f"[CampaignNextFormation] 全部失败，从头重试（第 {step.retry} 次，无限）")
            else:
                print(f"[CampaignNextFormation] 全部失败，从头重试（第 {step.retry}/{_retry_limit} 次）")
            _click(context, "BACK_BUTTON")
            time.sleep(WAIT_MEDIUM)
            _campaign_state["mode"] = step.mode
            _campaign_state["formation_index"] = step.formation
            _update_try_formation(context, step.formation, step.mode)
            _set_stage_entry(context, step.mode)
            context.override_next(argv.node_name, [_task("CampaignStagePage")])
            return True

        # 真的没辙了
        print(
            "[CampaignNextFormation] 全部失败"
            f" mode={_campaign_state['mode']} scope={_challenge_scope}"
            f" 重试={_retry_count}/{_retry_limit} 求助={HELP_CHAT_ENABLED}"
        )
        _goto_help_or_stop(context, argv.node_name)
        return True


@AgentServer.custom_action("CampaignRecover")
class CampaignRecover(CustomAction):
    """关键节点失败（点的位置不对、识别不到）后的兜底：点返回、重新进关卡。

    没有识别能力时无法判断当前在哪个界面，所以只做最保守的"退一步再重进"，
    并用 _recover_count 限制次数，避免反复失败时原地打转。
    """

    def run(self, context, argv):
        global _recover_count

        if _recover_count >= RECOVER_LIMIT:
            print(f"[CampaignRecover] 已恢复 {_recover_count} 次仍失败，放弃本轮")
            _goto_help_or_stop(context, argv.node_name)
            return True

        _recover_count += 1
        print(f"[CampaignRecover] 第 {_recover_count}/{RECOVER_LIMIT} 次恢复：点返回后重新进入")

        _click(context, "BACK_BUTTON")
        time.sleep(WAIT_MEDIUM)

        mode = _campaign_state["mode"]
        _campaign_state["formation_index"] = 1
        _update_try_formation(context, 1, mode)
        _set_stage_entry(context, mode)
        context.override_next(argv.node_name, [_task("CampaignStagePage")])
        return True


@AgentServer.custom_action("CampaignSendHelp")
class CampaignSendHelp(CustomAction):
    """在工会聊天发送「救救孩子」：点击输入框 → 输入文本 → 点击发送"""

    def run(self, context, argv):
        _click(context, "HELP_INPUT")
        time.sleep(0.8)

        if not _input_text(context, HELP_TEXT):
            print("[CampaignSendHelp] 文本输入失败，跳过发送")
            return False

        time.sleep(0.5)
        _click(context, "HELP_SEND")
        time.sleep(0.5)

        print(f"[CampaignSendHelp] 已发送「{HELP_TEXT}」")
        return True


@AgentServer.custom_action("CampaignAbort")
class CampaignAbort(CustomAction):
    """终止节点专用：显式让任务失败。

    以前 CampaignStop 是个空节点，任务会以"成功"结束，界面上看不出其实一次都没推过去。
    返回 False 后 MaaFramework 会把整个任务标记为失败。
    """

    def run(self, context, argv):
        print("[CampaignAbort] 全部尝试失败，任务终止")
        return False

