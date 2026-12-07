"""审计 campaign.json 的重试链在 MaaFramework 里是否真的会生效。

背景（source/MaaFramework/Task/PipelineTask.cpp，v5.16.1）：

- `next` / `on_error` 都是一份「候选列表」，框架每轮对整份列表做识别，命中哪个执行哪个；
- 节点失败的情形：动作执行失败、`next` 列表在 `timeout` 内无命中；
- `next` 无命中时框架只做**一步**错误处理：把 `on_error` 当候选列表再识别一轮；
- 若这一轮也全都没命中（此时已经在错误处理里），框架打印
  `error handling loop detected` 并让整个任务失败；
- 因此 `Retry1.on_error` 只有在 `Retry1` **被命中并执行**之后才有机会生效；
  如果 `Retry1` 根本认不出来（按钮已随点击消失），任务直接失败，`Retry2` 连碰都碰不到。

由此，「点空就补点」的重试链要真正生效，必须满足：

1. 重试节点存在，且识别（类型/模板/roi/阈值）与父节点一致，否则永远认不到；
2. 重试节点的 `next` 与父节点一致（补点成功后走同一条路）；
3. 父节点与其重试节点的 `on_error` 里要带上父节点 `next` 的锚点：
   点击其实已经成功时按钮会消失，只放重试节点会直接 loop detected；
   带上锚点后这一轮识别的是「按钮还在 → 补点 / 按钮没了但下一屏在了 → 继续」。

用法：python tools/audit_retries.py
退出码：存在会导致重试失效的问题返回 1，否则 0。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PIPELINE = ROOT / "assets" / "resource" / "pipeline" / "campaign.json"


def load() -> dict:
    data = json.loads(PIPELINE.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("$__")}


def reco_key(node: dict) -> tuple:
    """识别的等价 key：类型 + 参数（模板/roi/阈值等）。"""
    reco = node.get("recognition") or {}
    return (
        reco.get("type", "DirectHit"),
        json.dumps(reco.get("param") or {}, sort_keys=True, ensure_ascii=False),
    )


def is_direct_hit(node: dict) -> bool:
    return (node.get("recognition") or {}).get("type", "DirectHit") == "DirectHit"


def retry_families(nodes: dict) -> list[tuple[str, str, str]]:
    """找出所有 <parent> -> <Parent>Retry1 -> <Parent>Retry2 的家族。"""
    families = []
    for name, node in nodes.items():
        on_error = node.get("on_error") or []
        if not on_error:
            continue
        retry1 = on_error[0]
        if not retry1.endswith("Retry1") or retry1 not in nodes:
            continue
        retry2 = (nodes[retry1].get("on_error") or [None])[0]
        if not retry2 or not retry2.endswith("Retry2") or retry2 not in nodes:
            continue
        if retry1[: -len("Retry1")] != name:
            continue
        families.append((name, retry1, retry2))
    return families


def check_family(nodes: dict, parent: str, retry1: str, retry2: str) -> list[str]:
    p, r1, r2 = nodes[parent], nodes[retry1], nodes[retry2]
    anchors = p.get("next") or []
    issues = []

    if reco_key(p) != reco_key(r1) or reco_key(p) != reco_key(r2):
        issues.append("重试节点的识别与父节点不一致，补点会认到别的地方")
    for node_name, node in ((retry1, r1), (retry2, r2)):
        if (node.get("next") or []) != anchors:
            issues.append(f"{node_name}.next 与父节点不一致：{node.get('next')} vs {anchors}")
    if (r1.get("on_error") or [None])[0] != retry2:
        issues.append(f"{retry1}.on_error 没有指向 {retry2}")
    if not (r2.get("on_error") or []):
        issues.append(f"{retry2}.on_error 为空，补点失败后没有任何去处")

    # 按钮消失（点击已成功）时，on_error 这一轮只能靠锚点认出「下一屏」
    for node_name, node in ((parent, p), (retry1, r1), (retry2, r2)):
        on_error = node.get("on_error") or []
        missing = [a for a in anchors if a not in on_error]
        if missing:
            issues.append(
                f"{node_name}.on_error 缺少锚点 {missing}：按钮已消失时这一轮全部落空 → error handling loop detected"
            )
    return issues


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    nodes = load()
    problems: list[str] = []

    families = retry_families(nodes)
    family_nodes = {n for parent, r1, r2 in families for n in (parent, r1, r2)}
    print(f"节点总数 {len(nodes)}，重试家族 {len(families)} 个\n")

    for parent, retry1, retry2 in sorted(families):
        issues = check_family(nodes, parent, retry1, retry2)
        status = "FAIL" if issues else "OK  "
        print(f"[{status}] {parent} → {retry1} → {retry2}")
        print(f"         识别={reco_key(nodes[parent])[0]} 锚点={nodes[parent].get('next') or []}")
        for issue in issues:
            print(f"         - {issue}")
        problems.extend(f"{parent}: {issue}" for issue in issues)

    print("\n非重试节点的 on_error 目标：")
    for name, node in sorted(nodes.items()):
        if name in family_nodes:
            continue
        on_error = node.get("on_error") or []
        if not on_error:
            continue
        labels = []
        for target in on_error:
            if target not in nodes:
                problems.append(f"{name}: on_error 引用不存在的节点 {target}")
                labels.append(f"{target}(缺失)")
            else:
                labels.append(f"{target}({'DirectHit' if is_direct_hit(nodes[target]) else '模板'})")
        print(f"  {name}: {'、'.join(labels)}")

    print()
    if problems:
        print(f"发现 {len(problems)} 项会让重试失效的问题：")
        for item in problems:
            print(f"  - {item}")
        return 1
    print("所有重试家族在「按钮消失」时都能落到锚点，不会直接 loop detected。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
