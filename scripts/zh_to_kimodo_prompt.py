#!/usr/bin/env python3
from __future__ import annotations

import argparse
import re


def normalize_zh(text: str) -> str:
    return re.sub(r"\s+", "", text.strip().lower())


def has_any(text: str, words: list[str]) -> bool:
    return any(w in text for w in words)


def build_prompt(zh: str) -> str:
    """
    中文动作描述 -> Kimodo 更容易理解的标准英文动作 Prompt。

    注意：
    这不是通用翻译器，而是针对本项目的动作生成任务做的 prompt 规范化器。
    目标是把中文动作描述转成更稳定的英文动作表达，再交给 Kimodo。
    """
    t = normalize_zh(zh)

    # 1. 判断动作风格
    if has_any(t, ["太极", "云手", "推手", "抱球", "柔和", "圆弧"]):
        style = "a slow tai chi inspired movement"
        speed = "slowly and smoothly"
        balance = "while staying balanced and upright"
    elif has_any(t, ["跳舞", "舞蹈", "慢舞", "律动", "摆动"]):
        style = "a slow graceful dance movement"
        speed = "slowly and gracefully"
        balance = "while staying balanced and upright"
    elif has_any(t, ["慢跑", "小跑", "跑步", "跑"]):
        style = "a jogging movement"
        speed = "rhythmically"
        balance = "while maintaining balance"
    elif has_any(t, ["走路", "行走", "走", "前进"]):
        style = "a walking movement"
        speed = "slowly"
        balance = "while maintaining balance"
    elif has_any(t, ["挥手", "招手"]):
        style = "a waving gesture"
        speed = "smoothly"
        balance = "while standing balanced"
    elif has_any(t, ["转身", "旋转", "转体", "转腰"]):
        style = "a slow turning movement"
        speed = "slowly"
        balance = "while keeping balance"
    else:
        style = "a slow controlled full body movement"
        speed = "slowly and smoothly"
        balance = "while staying balanced and upright"

    actions: list[str] = []

    # 2. 手臂动作
    if has_any(t, ["抬手", "抬起双臂", "举手", "双手举起", "手臂抬起", "向上抬", "抬起手"]):
        actions.append("raising both arms upward")
    if has_any(t, ["放下", "降低", "手放下", "双臂放下", "慢慢放下"]):
        actions.append("lowering both arms gently")
    if has_any(t, ["向前推", "推出", "推手", "双手向前", "手向前推"]):
        actions.append("pushing both hands forward at chest height")
    if has_any(t, ["收回", "拉回", "手收回", "双手收回", "往回收"]):
        actions.append("drawing both hands back smoothly")
    if has_any(t, ["画圆", "圆形", "圆弧", "绕圈", "环绕", "划圆"]):
        actions.append("moving both hands in smooth circular paths")
    if has_any(t, ["云手"]):
        actions.append("moving both hands horizontally across the body like cloud hands")
    if has_any(t, ["打开", "张开", "向外打开", "双臂打开"]):
        actions.append("opening both arms outward in a wide gentle arc")
    if has_any(t, ["合拢", "合上", "靠拢", "抱球", "双手靠近"]):
        actions.append("bringing both hands together as if holding a ball")
    if has_any(t, ["挥动双手", "双手挥动", "挥双手"]):
        actions.append("waving both arms gently")
    elif has_any(t, ["挥手", "招手"]):
        actions.append("waving one hand gently")

    # 3. 身体和脚步动作
    if has_any(t, ["重心", "重心转移", "左右重心", "换重心"]):
        actions.append("gently shifting weight from one foot to the other")
    if has_any(t, ["左侧步", "向左侧步", "向左移动", "左移"]):
        actions.append("stepping sideways to the left")
    if has_any(t, ["右侧步", "向右侧步", "向右移动", "右移"]):
        actions.append("stepping sideways to the right")
    if has_any(t, ["向前", "前进", "往前"]):
        actions.append("moving slightly forward")
    if has_any(t, ["向后", "后退", "往后"]):
        actions.append("moving slightly backward")
    if has_any(t, ["转身", "转体", "旋转", "转腰"]):
        actions.append("turning the torso slowly")
    if has_any(t, ["下蹲", "屈膝", "蹲", "弯曲膝盖"]):
        actions.append("bending the knees slightly")
    if has_any(t, ["站立", "原地", "不走", "站稳", "保持站立"]):
        actions.append("standing mostly in place")
    if has_any(t, ["左右摆动", "身体摆动", "摆动身体"]):
        actions.append("gently swaying the torso from side to side")

    # 4. 没识别到具体动作时，给一个安全通用动作
    if not actions:
        actions = [
            "moving both arms gently",
            "slightly shifting weight between both feet",
        ]

    # 5. 去重但保持顺序
    seen = set()
    unique_actions = []
    for a in actions:
        if a not in seen:
            unique_actions.append(a)
            seen.add(a)

    action_text = ", ".join(unique_actions)

    prompt = (
        f"a person performs {style}, {action_text}, "
        f"{speed}, {balance}"
    )

    prompt = re.sub(r"\s+", " ", prompt).strip()
    return prompt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("text", nargs="*", help="Chinese motion prompt")
    args = parser.parse_args()

    if args.text:
        zh = " ".join(args.text)
    else:
        zh = input().strip()

    print(build_prompt(zh))


if __name__ == "__main__":
    main()
