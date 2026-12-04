"""发言人代号还原。

会后总结的正文与行动项里，AI 写入的是 S1/S2 这样的代号；导出时必须由系统还原成
speaker_legend 里的姓名。没登记上的代号不猜，原样保留并进「待确认问题」。
"""

from __future__ import annotations

import re
from collections.abc import Mapping

# S1、S02 都算代号；前面紧跟字母数字的不算（避免把 SKU12、MS-2026 之类当代号）
CODE_PATTERN = re.compile(r"(?<![A-Za-z0-9])[Ss](\d{1,2})(?!\d)")

# 中文排版里「由 S2 牵头」替换后要变成「由李文珺（…）牵头」，去掉夹在中文之间的空格
_CJK = r"\u4e00-\u9fff\u3000-\u303f\uff00-\uffef"
_CJK_SPACE = re.compile(rf"(?<=[{_CJK}])[ \t]+(?=[{_CJK}])")


def normalize_legend(legend: Mapping[str, str] | None) -> dict[str, str]:
    """键统一成大写 S+数字，值去掉首尾空白；空值不当有效登记。"""

    out: dict[str, str] = {}
    for raw_key, raw_name in (legend or {}).items():
        match = CODE_PATTERN.fullmatch(str(raw_key).strip())
        if not match:
            continue
        name = str(raw_name).strip()
        if name:
            out[f"S{int(match.group(1))}"] = name
    return out


class Legend:
    """把代号翻译成人名，并记录翻译不了的代号。"""

    def __init__(self, legend: Mapping[str, str] | None) -> None:
        self._names = normalize_legend(legend)
        self._unresolved: set[str] = set()

    @property
    def unresolved(self) -> set[str]:
        return set(self._unresolved)

    def name_for(self, code: str | None) -> str | None:
        if not code:
            return None
        match = CODE_PATTERN.fullmatch(str(code).strip())
        if not match:
            return None
        key = f"S{int(match.group(1))}"
        name = self._names.get(key)
        if name is None:
            self._unresolved.add(key)
        return name

    def display_name(self, code: str | None, fallback: str = "") -> str:
        """代号 → 人名；代号没登记 → 原样（且记下来），空值 → fallback。"""

        match = CODE_PATTERN.fullmatch(str(code or "").strip())
        if not match:
            return str(code).strip() or fallback
        key = f"S{int(match.group(1))}"
        name = self._names.get(key)
        if name:
            return name
        self._unresolved.add(key)
        return key

    def resolve_text(self, text: str | None) -> str:
        """把一段话里的所有代号替换成人名；没登记的代号保留原文。"""

        if not text:
            return ""

        def _replace(match: re.Match[str]) -> str:
            key = f"S{int(match.group(1))}"
            name = self._names.get(key)
            if name is None:
                self._unresolved.add(key)
                return match.group(0)
            return name

        replaced = CODE_PATTERN.sub(_replace, str(text))
        return _CJK_SPACE.sub("", replaced)

    def resolve_codes(self, codes: list[str] | None) -> str:
        """参会人代号列表 → 「张三、李四」。"""

        names = [self.display_name(code) for code in (codes or []) if str(code).strip()]
        return "、".join(name for name in names if name)
