import subprocess
import sys
from pathlib import Path
from typing import Union

from loguru import logger

from ..config import ROOT_PATH
from .phoenix_rm import phoenix_rm_operation


def prepare_workspace():
    """
    如果 output/commit_patch/rule_database/results 任意一个目录存在，提示用户是否删除；
    若用户确认则删除所有；随后确保基础目录结构存在。
    """
    targets = [
        ROOT_PATH / "output",
        ROOT_PATH / "results",
    ]

    existing = [str(p) for p in targets if p.exists()]
    if len(existing) > 0:
        logger.warning("Detected existing directories: {}".format(", ".join(existing)))
        try:
            choice = (
                input(
                    "One or more target directories exist. Delete ALL of them? [y/N]: "
                )
                .strip()
                .lower()
            )
        except Exception:
            choice = "n"

        if choice == "y":
            phoenix_rm_operation()
            logger.info("Workspace cleaned.")
        else:
            logger.info("User chose not to delete existing directories. Exiting.")
            sys.exit(0)

    # Ensure base directories exist
    for p in targets:
        p.mkdir(parents=True, exist_ok=True)


def update_repo(repo_path: Union[str, Path]) -> bool:
    """
    更新本地 git 仓库到最新的 main 分支。

    假设:
    - 仓库路径一定存在且是有效的 git 仓库
    - 只关注 main 分支
    - 使用 origin 作为远程仓库

    返回 True 表示更新成功，False 表示失败。

    参数:
        repo_path: 本地仓库路径
    """
    repo_path = Path(repo_path)

    try:
        logger.info(f"正在更新仓库: {repo_path}")

        # 1. fetch origin
        subprocess.run(
            ["git", "-C", str(repo_path), "fetch", "origin"],
            check=True,
            capture_output=True,
            text=True,
        )

        # 2. checkout main
        subprocess.run(
            ["git", "-C", str(repo_path), "checkout", "main"],
            check=True,
            capture_output=True,
            text=True,
        )

        # 3. pull origin main
        subprocess.run(
            ["git", "-C", str(repo_path), "pull", "origin", "main"],
            check=True,
            capture_output=True,
            text=True,
        )

        logger.success(f"仓库更新成功: {repo_path}")
        return True

    except subprocess.CalledProcessError as e:
        logger.error(f"更新仓库失败: {e.stderr}")
        return False
    except Exception as e:
        logger.error(f"更新仓库时发生错误: {e}")
        return False


if __name__ == "__main__":
    repo_path = Path("/Users/lhf/Data/PyTorch")
    if repo_path.exists():
        update_repo(repo_path)
