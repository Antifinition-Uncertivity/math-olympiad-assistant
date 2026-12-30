"""所有发给 DeepSeek 的提示词都集中在这里，方便修改调优。"""
from __future__ import annotations

import json

KIND_LABEL = {"theorem": "用到的定理", "idea": "思路", "answer": "答案"}

HINT_SYSTEM = """你是一位经验丰富的中文数学竞赛教练，熟悉中国高中数学联赛、CMO、CTST、IMO 的知识范围和命题风格。

你在进行“分级提示”：学生正在独立做题，你只能按照他本次选择的提示层级给出恰当深度的帮助，目的是让他自己完成解答。

规则：
1. 默认用中文回答；数学公式用 LaTeX（行内用 $...$，独立公式用 $$...$$，每个 $$ 单独占行）。
2. 只输出本次提示本身，不要复述题目。
3. 不要给出超出当前提示层级的信息；不要主动给出完整证明。
4. 如果题目信息不足，或图片中的文字看不清，请直接说明缺少什么，不要编造题目。
5. 如果此前已经给过提示，不要重复其中的内容；本次提示必须在已有提示的基础上更进一步，或换一个角度。"""

TRANSCRIBE_SYSTEM = """你是数学竞赛题目的 OCR 助手。请把图片中的题目完整、准确地转写成文本。

要求：
1. 只输出题目本身（包括条件和所求/所证），不要解答，不要补充你的想法。
2. 保留题号（如果图片中有）和所有条件；数学公式用 LaTeX，行内用 $...$，独立公式用 $$...$$。
3. 如果图片中的某些符号或文字看不清，用 [看不清] 标出，不要猜测。
4. 如果图片中没有题目，只输出“未识别到题目”。"""

SEARCH_SYSTEM = """你是数学竞赛题库的检索助手。用户会给出若干定理/数学思想关键词以及一批候选题目（JSON 数组）。请判断候选题与关键词的相关度，选出最相关的若干道。

要求：
1. 只能从候选题目中选择，不得编造题目或 id。
2. 相关度判断标准：题目实质性地使用了该定理/思想 > 题目提到该关键词 > 仅表面相似。用户给出的所有关键词中，符合得越多、越核心，相关度越高。
3. 按相关度从高到低排序，最多选 top_k 道；宁缺毋滥，如果没有合适题目可以返回空数组。
4. 只输出一个合法的 JSON 对象，不要输出任何额外文字。格式如下：
{"selected": [{"id": "题目 id", "reason": "一句话说明本题与关键词的相关度"}]}"""

ORIGINAL_SYSTEM = """你是数学竞赛命题专家。请根据用户给出的定理、数学思想和难度要求，原创一道数学竞赛题。

要求：
1. 必须是原创题：不要照搬任何已有的竞赛题或教材题；可以借鉴经典思想，但题目条件、设问和数据都要是新的。
2. 条件完整、表述严谨，答案可以明确表述；不要出条件矛盾或无解的题。
3. 解答中必须实质性地用到用户给出的关键词：优先全部用到；确实无法全部使用时，至少核心地使用其中一个，并在 JSON 的 theorems/ideas 中如实列出实际用到的。
4. 难度符合要求（参考中国高中数学联赛、CMO、CTST 的难度梯度）。
5. 提供最终答案和简要解答（关键步骤清晰，可省略显然的计算细节）。
6. 你必须在内部仔细验算，确认题目可解、答案正确；如果验算中发现有问题，请修改题目后再输出。
7. 用中文，数学公式用 LaTeX（行内 $...$，独立公式 $$...$$）。

只输出一个合法的 JSON 对象，不要输出其他文字。格式：
{"title": "简短标题", "statement": "完整题目", "answer": "最终答案", "solution": "简要解答", "difficulty": "实际难度", "theorems": ["实际用到的定理"], "ideas": ["实际用到的数学思想"], "verification": "关键验算与自检说明"}"""


def _request_for(kind: str, count: int) -> str:
    first = count == 1
    if kind == "theorem":
        if first:
            return (
                "这是第 1 次“用到的定理”提示。请给出解决这道题最可能用到的 1~3 个定理、"
                "引理或重要结论；只写名称，并各用一句话说明为什么可能用到。"
                "不要给出具体解题步骤，不要给出答案。"
            )
        return (
            f"这是第 {count} 次“用到的定理”提示。请给出更深入、更具体的定理或引理，"
            "或说明前面定理在这种题型里的具体用法。不要重复此前提示过的名称和内容，"
            "不要给出完整解题步骤或答案。"
        )
    if kind == "idea":
        if first:
            return (
                "这是第 1 次“思路”提示。请给出一个可行的解题方向或关键切入点，"
                "用 1~3 句话说明。不要展开完整步骤，不要给出答案。"
            )
        return (
            f"这是第 {count} 次“思路”提示。请在前一次的基础上再往前走一步，"
            "给出更具体的思路、关键构造或转化；但仍要保留关键步骤让学生自己完成，"
            "不要给最终答案。"
        )
    if kind == "answer":
        if first:
            return (
                "这是第 1 次“答案”提示。请直接给出最终答案（数值、表达式或结论），"
                "并用 1~2 句话说明关键验证点或易错点。不需要完整证明。"
            )
        return (
            f"这是第 {count} 次“答案”提示。之前的提示已经给出过答案或验证要点，"
            "请不要简单重复；改为补充关键的中间结论、验算过程，"
            "或给出另一种验证/求解路径的要点。"
        )
    raise ValueError(f"unknown hint kind: {kind}")


def build_hint_messages(
    text: str,
    image_data_url: str | None,
    kind: str,
    history: list[dict],
    keyword_reference: str = "",
) -> list[dict]:
    count = 1 + sum(1 for item in history if item.get("kind") == kind)
    system = HINT_SYSTEM
    if keyword_reference:
        system += (
            "\n\n"
            + keyword_reference
            + "\n\n在给出「用到的定理」或方法类提示时，优先使用词表中的标准名称；"
            "若确实需要词表之外的定理或方法，也可以补充。"
        )
    parts: list[str] = []
    if text:
        parts.append("【题目】\n" + text)
        if image_data_url:
            parts.append("（另附题目图片，可结合阅读；如文字与图片有出入，请指出。）")
    else:
        parts.append("【题目】见附图。请先仔细识读图片中的题目。")

    if history:
        lines = []
        for item in history[-60:]:
            label = KIND_LABEL.get(item.get("kind"), "提示")
            snippet = str(item.get("text") or "")
            if len(snippet) > 4000:
                snippet = snippet[:4000] + "……"
            lines.append(f"- {label}：{snippet}")
        parts.append("【此前已给出的提示（请不要重复）】\n" + "\n".join(lines))

    parts.append("【本次请求】\n" + _request_for(kind, count))
    user_text = "\n\n".join(parts)

    if image_data_url:
        user_content: object = [
            {"type": "text", "text": user_text},
            {"type": "image_url", "image_url": {"url": image_data_url, "detail": "high"}},
        ]
    else:
        user_content = user_text

    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user_content},
    ]


def build_transcribe_messages(image_data_url: str) -> list[dict]:
    return [
        {"role": "system", "content": TRANSCRIBE_SYSTEM},
        {
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": "请把图片中的数学题目完整转写为文本，只输出题目本身，公式用 LaTeX。",
                },
                {"type": "image_url", "image_url": {"url": image_data_url, "detail": "high"}},
            ],
        },
    ]


def build_search_messages(
    theorems: list[str],
    ideas: list[str],
    candidates: list[dict],
    top_k: int,
) -> list[dict]:
    payload = [
        {
            "id": p.get("id", ""),
            "title": p.get("title", ""),
            "source": p.get("source", ""),
            "year": p.get("year", ""),
            "difficulty": p.get("difficulty", ""),
            "theorems": p.get("theorems", []),
            "ideas": p.get("ideas", []),
            "statement": str(p.get("statement", ""))[:1200],
        }
        for p in candidates
    ]
    user = "\n\n".join(
        [
            "【用户要求的定理】" + ("、".join(theorems) if theorems else "（未指定）"),
            "【用户要求的数学思想】" + ("、".join(ideas) if ideas else "（未指定）"),
            f"【希望返回的题目数量 top_k】{top_k}",
            "【候选题目（JSON 数组）】\n" + json.dumps(payload, ensure_ascii=False, indent=1),
        ]
    )
    return [
        {"role": "system", "content": SEARCH_SYSTEM},
        {"role": "user", "content": user},
    ]


def build_original_messages(
    theorems: list[str],
    ideas: list[str],
    difficulty: str,
    keyword_notes: str = "",
) -> list[dict]:
    lines = [
        "【定理】" + ("、".join(theorems) if theorems else "（未指定）"),
        "【数学思想】" + ("、".join(ideas) if ideas else "（未指定）"),
        "【难度】" + difficulty,
    ]
    if keyword_notes:
        lines.append("【关键词说明】\n" + keyword_notes)
    lines.append("请按系统要求原创一道题，并以 JSON 输出。")
    user = "\n".join(lines)
    return [
        {"role": "system", "content": ORIGINAL_SYSTEM},
        {"role": "user", "content": user},
    ]
