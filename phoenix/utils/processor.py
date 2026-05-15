import re
from collections import defaultdict
from pathlib import Path
from typing import Optional

from ..config import LANG_MAP
from .filer import write_file


def get_cleaned_patch(
    patch: str, save_path: Optional[Path] = None, output_dir: Optional[Path] = None
) -> str:
    """
    添加逻辑: 如果只有test文件,则保留所有diff
    """
    patch_diff, patch_desc, cur_diff = {}, [], []
    excluded_starts = [
        "Author",
        "Date",
        "Pull Request",
        "commit",
        "Approved by",
        "From",
        "Fixes",
    ]
    filename, in_diff = None, False

    for line in patch.splitlines():
        line = line.strip()
        if line.startswith("diff --git"):
            if cur_diff and filename:
                patch_diff[filename] = "\n".join(cur_diff)
            cur_diff = [line]
            parts = line.split()
            filename = parts[2][2:] if len(parts) >= 3 else None
            in_diff = True
        elif in_diff:
            cur_diff.append(line)
        else:
            if line and not any(line.startswith(start) for start in excluded_starts):
                patch_desc.append(line)

    if cur_diff and filename:
        patch_diff[filename] = "\n".join(cur_diff)

    cleaned_patch = (
        "## Patch Description:\n" + "\n".join(patch_desc) + "\n\n## Bug Fix Patch:\n"
    )

    flag = False
    for filename, diff in patch_diff.items():
        if "test" not in filename.lower():
            cleaned_patch += diff + "\n\n"
            flag = True
    if not flag:
        cleaned_patch += "\n".join([diff for diff in patch_diff.values()]) + "\n\n"
    if save_path:
        write_file(save_path, cleaned_patch)
    if output_dir:
        write_file(output_dir / "cleaned_patch.md", cleaned_patch)
    return cleaned_patch


def get_special_content(content: str, match_way: str = "") -> str:
    """
    获取特定格式的内容
    """
    if not match_way:
        return content.strip()
    if match_way == "yaml":
        match = re.search(r"```yaml\s*(.*?)```", content, re.DOTALL)
        if not match:
            match = re.search(r"```yml\s*(.*?)```", content, re.DOTALL)
    elif match_way == "json":
        match = re.search(r"```json\s*(.*?)```", content, re.DOTALL)
    elif match_way == "python":
        match = re.search(r"```python\s*(.*?)```", content, re.DOTALL)
    else:
        raise ValueError(f"Unsupported match way: {match_way}")
    if match:
        return match.group(1).strip()
    else:
        return content + "\n_not_found"


def detect_language_by_suffix(filename: str) -> str:
    """
    根据文件后缀自动判断语言类型，用于 Markdown 代码高亮
    """
    for lang, exts in LANG_MAP.items():
        if any(filename.endswith(ext) for ext in exts):
            return lang
    return "unknown"


"""
TODO@haifeng:可能会出现很多匹配的情况，对于这种情况仍有待商榷。
目前可能考虑按照一个max_token截断
我这里有两种思路
1. in certain order  (自定义重要程度排序；字典序排序等)
2. shuffle
"""


def parse_greped_content(grep_text: str):
    """
    将 git grep 输出转换为 Markdown 格式字符串，自动分文件聚合。
    """
    file_map = defaultdict(list)

    for line in grep_text.strip().splitlines():
        m = re.match(
            r"^(?:[0-9a-fA-F]{4,40}:)?([^:\n]+?)(?:[:-])(\d+)(?:[:-])(.*)$", line
        )
        if not m:
            continue
        filename, lineno, code = m.groups()
        code = code[2:]  # 删除前两个空格，但是不删除全部的，因为会很丑。
        file_map[filename].append((int(lineno), code.rstrip()))

    markdown_blocks = []

    for filename, lines in file_map.items():
        lines.sort(key=lambda x: x[0])
        line_numbers = [n for n, _ in lines]
        code_lines = [c for _, c in lines]

        # 合并连续行号为区间
        start = prev = line_numbers[0]
        ranges = []
        for n in line_numbers[1:]:
            if n == prev + 1:
                prev = n
            else:
                ranges.append(f"{start}-{prev}" if start != prev else f"{start}")
                start = prev = n
        ranges.append(f"{start}-{prev}" if start != prev else f"{start}")

        line_range_str = ", ".join(ranges)
        code_block = "\n".join(code_lines)
        lang = detect_language_by_suffix(filename)

        md = (
            f"### {filename}\n\n"
            f"**line_range:** {line_range_str}\n\n"
            f"```{lang}\n{code_block}\n```\n"
        )
        markdown_blocks.append(md)

    return "\n\n".join(markdown_blocks)
