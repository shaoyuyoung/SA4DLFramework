from abc import ABC
from pathlib import Path
from typing import Union

import git

from ..config import LANG_MAP
from ..utils.filer import write_file
from ..utils.processor import parse_greped_content


class Repo(ABC):
    def __init__(self, repo_path: Union[str, Path]):
        self.repo = git.Repo(repo_path)
        self.repo_path = repo_path

    def checkout_commit(self, commit_id: str):
        """
        切到相应的commit
        """
        if commit_id is None:
            raise ValueError("commit_id cannot be None")
        self.repo.git.checkout(commit_id)

    def get_repo_path(self) -> Path:
        """
        获取仓库路径
        """
        if self.repo.working_tree_dir is None:
            raise ValueError("Repository has no working tree.")
        return Path(self.repo.working_tree_dir)

    def get_prev_commit(self, commit_id):
        """ "
        获取某commit的前一个commit
        """
        if commit_id is None:
            raise ValueError("commit_id cannot be None")
        commit = self.repo.commit(commit_id)
        parents = commit.parents
        if parents:
            return parents[0].hexsha
        return None

    def get_patch(self, commit_id, save_path=None, output_dir=None) -> str:
        """
        根据commit_id获取patch
        """
        if commit_id is None:
            raise ValueError("commit_id cannot be None")
        patch = self.repo.git.show(commit_id, "--patch")
        if save_path:
            write_file(save_path, patch)
        if output_dir:
            write_file(output_dir / "patch.md", patch)
        return patch

    def get_file_content_at_commit(self, commit_id, file_path):
        """
        获取指定commit_id中指定文件名的内容
        """
        if commit_id is None:
            raise ValueError("commit_id cannot be None")
        content = self.repo.git.show(f"{commit_id}:{file_path}")
        return content

    def get_content_by_keyword(
        self,
        keyword: str,
        commit_id: str = "",
        context_length: int = 5,
        language: list[str] = [],
    ) -> str:
        """
        根据关键字 keyword 获取匹配内容及上下文信息。

        参数：
            keyword: 要搜索的字符串。
            commit_id: 指定 commit(为空则是仓库当前commit)。
            context_length: 匹配前后上下文行数。
            language: 语言类型列表，如 ["cpp", "python"]。
                      如果为空或 None,则在全仓库范围搜索。

        返回：
            grep_result: git grep 的原始输出字符串。
        """
        if not keyword:
            raise ValueError("keyword cannot be empty")

        if not language:  # 空列表或 None → 全局搜索
            patterns = []
        else:
            patterns = []
            for lang in language:
                exts = LANG_MAP.get(lang, [])
                patterns.extend(f"*{ext}" for ext in exts)

        base_args = ["-F", "-n", "-C", str(context_length), keyword]

        if commit_id:
            base_args.append(commit_id)

        if patterns:  # 如果有语言限制，加上 "--" 和路径模式
            base_args.append("--")
            base_args.extend(patterns)

        grep_result = self.repo.git.grep(*base_args)
        return grep_result


# Please run python -m phoenix.targets.base to test this func
# TODO@haifeng: Maybe we can 增加一个 test模块，类似与PyTorch的那种，使用 Pytest 框架
if __name__ == "__main__":
    repo_path = Path("/mnt/data/raw_pytorch")
    repo = Repo(repo_path)
    grep_result = repo.get_content_by_keyword(
        keyword="chunk_size",
        language=["cuda"],
        commit_id="e0604d3170f1123ebacbced66be400c7f162621f",
    )
    # print(grep_result)

    processed_content = parse_greped_content(grep_result)
    print(processed_content)
