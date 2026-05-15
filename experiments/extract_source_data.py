"""
从 PRs.csv 提取源数据到 database 目录

功能：
1. 读取 PRs.csv 文件
2. 对每个 commit，获取 raw patch 和 cleaned patch
3. 保存到 database/patch_databse/raw_patch 和 clean_patch 目录
"""

import sys
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from loguru import logger

from phoenix.config import ROOT_PATH
from phoenix.targets.pytorch import PyTorch
from phoenix.utils.filer import read_csv
from phoenix.utils.processor import get_cleaned_patch


def extract_patches_from_csv(
    csv_path: str = None,
    repo_path: str = "/mnt/data/pytorch",
    output_base_dir: str = None,
):
    """
    从 CSV 文件提取 patch 数据并保存到 database 目录

    Args:
        csv_path: PRs.csv 文件路径，默认为 ROOT_PATH / "database" / "PRs.csv"
        repo_path: PyTorch 仓库路径
        output_base_dir: 输出基础目录，默认为 ROOT_PATH / "database" / "patch_database"
    """
    # 设置默认路径
    if csv_path is None:
        csv_path = ROOT_PATH / "database" / "PRs.csv"
    if output_base_dir is None:
        output_base_dir = ROOT_PATH / "database" / "patch_database"

    csv_path = Path(csv_path)
    output_base_dir = Path(output_base_dir)

    # 创建输出目录
    raw_patch_dir = output_base_dir / "raw_patch"
    clean_patch_dir = output_base_dir / "clean_patch"
    raw_patch_dir.mkdir(parents=True, exist_ok=True)
    clean_patch_dir.mkdir(parents=True, exist_ok=True)

    # 初始化 PyTorch repo
    logger.info(f"正在初始化 PyTorch 仓库: {repo_path}")
    pytorch = PyTorch(repo_path=repo_path)

    # 读取 CSV 文件
    logger.info(f"正在读取 CSV 文件: {csv_path}")
    database = read_csv(csv_path)
    logger.info(f"共有 {len(database)} 条记录")

    # 统计信息
    success_count = 0
    fail_count = 0
    failed_commits = []

    # 遍历每条记录
    for index, item in database.iterrows():
        commit_hash = item["commit hash"].strip()
        short_hash = commit_hash[:7]
        bug_type = item["bug type"].replace(" ", "_")

        logger.info(f"\n处理 [{index + 1}/{len(database)}]: {short_hash} ({bug_type})")

        try:
            # 获取 raw patch
            raw_patch_path = raw_patch_dir / f"{short_hash}.patch"
            logger.info("  获取 raw patch...")
            raw_patch = pytorch.get_patch(commit_hash, save_path=raw_patch_path)

            # 获取 cleaned patch
            clean_patch_path = clean_patch_dir / f"{short_hash}.patch"
            logger.info("  生成 cleaned patch...")
            cleaned_patch = get_cleaned_patch(raw_patch, save_path=clean_patch_path)

            logger.success(
                f"  ✓ 成功处理 {short_hash}: "
                f"raw={len(raw_patch)} bytes, clean={len(cleaned_patch)} bytes"
            )
            success_count += 1

        except Exception as e:
            logger.error(f"  ✗ 处理 {short_hash} 失败: {e}")
            fail_count += 1
            failed_commits.append({"commit": short_hash, "error": str(e)})
            continue

    # 输出统计信息
    logger.info("\n" + "=" * 60)
    logger.info("提取完成!")
    logger.info(f"成功: {success_count} / {len(database)}")
    logger.info(f"失败: {fail_count} / {len(database)}")
    logger.info(f"输出目录: {output_base_dir}")
    logger.info("  - raw_patch: " + str(raw_patch_dir))
    logger.info("  - clean_patch: " + str(clean_patch_dir))

    if failed_commits:
        logger.warning(f"\n失败的提交 ({len(failed_commits)}):")
        for item in failed_commits:
            logger.warning(f"  - {item['commit']}: {item['error']}")

    return success_count, fail_count


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="从 PRs.csv 提取 patch 数据到 database 目录"
    )
    parser.add_argument(
        "--csv-path",
        type=str,
        default=None,
        help="PRs.csv 文件路径 (默认: database/PRs.csv)",
    )
    parser.add_argument(
        "--repo-path",
        type=str,
        default="/mnt/data/pytorch",
        help="PyTorch 仓库路径 (默认: /mnt/data/pytorch)",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=None,
        help="输出目录 (默认: database/patch_databse)",
    )

    args = parser.parse_args()

    logger.info("开始提取 patch 数据...")
    extract_patches_from_csv(
        csv_path=args.csv_path,
        repo_path=args.repo_path,
        output_base_dir=args.output_dir,
    )
