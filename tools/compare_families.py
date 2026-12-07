"""逐字段比对 720 家族与 _1080 家族，找出"没对齐"的地方。

- 结构差异（动作/识别类型、next/on_error 接线、节点缺失）会让 1080 与 720
  行为不一致，默认以非 0 退出码报错，适合直接放进 CI。
- 时序差异（timeout/pre_delay/post_delay/rate_limit/repeat）是逐分辨率调出来
  的，默认只作为提示；加 --strict 才视为失败。

用法：
    python tools/compare_families.py           # 结构差异 -> 退出码 1
    python tools/compare_families.py --strict  # 连时序差异也 -> 退出码 1
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PIPELINE = Path(__file__).resolve().parent.parent / "assets/resource/pipeline/campaign.json"
SUFFIX = "_1080"
TIMING_FIELDS = ("timeout", "pre_delay", "post_delay", "rate_limit", "repeat")


def base_of(name):
    """X_1080 -> X；X_1080Retry1 -> XRetry1；非 1080 节点返回 None。"""
    if SUFFIX not in name:
        return None
    return name.replace(SUFFIX, "", 1)


def map_ref(ref, names):
    """720 的引用 -> 1080 的引用（后缀插在 RetryN 之前）。

    720/1080 共用的节点（如 CampaignStop、CampaignRecover）没有 1080 版本，
    保持原样。
    """
    if SUFFIX in ref:
        return ref
    match = re.search(r"(Retry\d+)$", ref)
    if match:
        candidate = ref[: match.start()] + SUFFIX + ref[match.start() :]
    else:
        candidate = ref + SUFFIX
    return candidate if candidate in names else ref


def action_type(node):
    return (node.get("action") or {}).get("type") or "DoNothing"


def recognition_type(node):
    return (node.get("recognition") or {}).get("type") or "DirectHit"


def main():
    parser = argparse.ArgumentParser(description="比对 720 与 _1080 节点家族")
    parser.add_argument("--strict", action="store_true", help="时序差异也按失败处理")
    parser.add_argument("--pipeline", type=Path, default=PIPELINE, help="pipeline 文件路径")
    args = parser.parse_args()

    data = json.loads(args.pipeline.read_text(encoding="utf-8"))
    # $__mpe_* 是 MPE 编辑器的元数据，不是节点
    names = {name for name in data if not name.startswith("$")}

    errors = []
    notes = []
    pairs = 0
    for name in sorted(names):
        base_name = base_of(name)
        if base_name is None:
            continue
        if base_name not in names:
            errors.append(f"[缺基节点] {name}: 找不到 720 的 {base_name}")
            continue
        pairs += 1
        node, base = data[name], data[base_name]

        a1, a2 = action_type(node), action_type(base)
        if a1 != a2:
            errors.append(f"[动作] {name}: {a1} != 720 的 {a2}")

        r1, r2 = recognition_type(node), recognition_type(base)
        if r1 != r2:
            errors.append(f"[识别] {name}: {r1} != 720 的 {r2}")

        for field in ("next", "on_error"):
            refs1 = node.get(field) or []
            refs2 = base.get(field) or []
            if len(refs1) != len(refs2):
                errors.append(f"[{field}] {name}: {refs1} != 720 的 {refs2}")
                continue
            for got, want in zip(refs1, refs2):
                exp = map_ref(want, names)
                if got != exp:
                    errors.append(f"[{field}] {name}: {got} (720 对应应为 {exp})")
            for ref in refs1:
                if ref not in names:
                    errors.append(f"[悬空] {name}.{field} -> {ref} 不存在")

        for field in TIMING_FIELDS:
            v1, v2 = node.get(field), base.get(field)
            if v1 != v2:
                notes.append(f"[{field}] {name}: {v1} != 720 的 {v2}")

    print(f"节点总数 {len(names)}；1080 家族 {pairs} 对")
    if not errors:
        print("结构对齐 OK")
    for e in errors:
        print(f"ERROR {e}")
    for n in notes:
        print(f"NOTE  {n}")

    return 1 if errors or (args.strict and notes) else 0


if __name__ == "__main__":
    sys.exit(main())
