import os
import shutil
from pathlib import Path

import pandas as pd
from loguru import logger


def read_csv(file_path: Path) -> pd.DataFrame:
    """
    读取 CSV 文件并返回 DataFrame
    """
    return pd.read_csv(file_path)


def write_file(
    file_path: Path, content: str, write_mode: str = "w", encoding: str = "utf-8"
):
    """
    写文件
    """
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    with open(file_path, write_mode, encoding=encoding) as f:
        f.write(content)


def rm_dir(dir_path: str):
    """
    删除目录
    """
    if os.path.exists(dir_path):
        shutil.rmtree(dir_path)
        logger.info(f"Deleted directory: {dir_path}")


def rm_file(file_path: str):
    """
    删除文件
    """
    if os.path.exists(file_path):
        os.remove(file_path)
        logger.info(f"Deleted file: {file_path}")


if __name__ == "__main__":
    pass
