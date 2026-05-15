import json
import re
from pathlib import Path
from typing import Iterator, Union

import typer
from loguru import logger

from .config import ROOT_PATH
from .context_retriever import ContextRetriever
from .identifier_extractor import IdentifierExtractor
from .sbir_builder import SBIRBuilder
from .schema import BugSource
from .summarizer import Summarizer
from .targets.pytorch import PyTorch
from .utils.filer import read_csv, write_file
from .utils.prepare import prepare_workspace, update_repo
from .utils.processor import get_cleaned_patch
from .vulnerability_analyzer import VulnerabilityAnalyzer

MAX_CONTEXTS_PER_SOURCE = 10


class Phoenix:
    def __init__(
        self,
        repo_path: Path = Path("/mnt/data/raw_pytorch"),
        model_name: str = "gpt-5.3-codex",
        prompt_template_dir: Path = ROOT_PATH / "prompts",
        database_path: Path = ROOT_PATH / "database",
        break_numbers: int = 1,
        data_source: str = "patch",  # "patch" or "cwe",
        pr_csv: Path = ROOT_PATH / "database" / "PRs.csv",
        patch_subdir: str = "patch_database",
        patch_output_subdir: str = "patches",
        with_prepare: bool = False,
        with_identifier: bool = True,
    ):
        self.repo_path = repo_path
        self.target = PyTorch(self.repo_path)
        self.summarizer = Summarizer(
            model_name=model_name,
            prompt_template_dir=prompt_template_dir,
        )
        self.identifier_extractor = IdentifierExtractor(
            model_name=model_name,
            prompt_template_dir=prompt_template_dir,
        )
        self.sbir_builder = SBIRBuilder(
            model_name=model_name,
            prompt_template_dir=prompt_template_dir,
        )
        self.vulnerability_analyzer = VulnerabilityAnalyzer(
            model_name=model_name,
            prompt_template_dir=prompt_template_dir,
        )
        self.database_path = database_path or ROOT_PATH / "database"
        self.break_numbers = break_numbers  # only for debug
        self.data_source = data_source
        self.pr_csv = pr_csv
        self.patch_subdir = patch_subdir
        self.patch_output_subdir = patch_output_subdir
        self.with_prepare = with_prepare
        self.with_identifier = with_identifier
        if self.with_identifier:
            self.context_retriever = ContextRetriever()

    def run(self):
        logger.info("Starting Phoenix...")
        if self.with_prepare:
            prepare_workspace()
            update_repo(self.repo_path)
        for bug_source in self._iter_bug_sources():
            self._process_bug_source(bug_source)

    def _iter_bug_sources(self) -> Iterator[BugSource]:
        """统一迭代 patch 或 CWE 数据源。"""
        if self.data_source == "patch":
            yield from self._iter_patch_sources()
            return
        if self.data_source == "cwe":
            yield from self._iter_cwe_sources()
            return
        raise ValueError(f"Invalid data source: {self.data_source}")

    def _iter_patch_sources(self) -> Iterator[BugSource]:
        """将 patch 数据源统一转换为 BugSource。"""
        logger.info("Processing patches from database...")
        patch_dir = Path(self.database_path) / self.patch_subdir

        if not patch_dir.exists():
            logger.error(f"Patch directory not found: {patch_dir}")
            return

        PRs_file = Path(self.pr_csv)
        if not PRs_file.is_absolute() and not PRs_file.exists():
            PRs_file = Path(self.database_path) / PRs_file
        pr_df = read_csv(PRs_file)
        for idx, row in enumerate(pr_df.itertuples()):
            if self.break_numbers and idx >= self.break_numbers:
                logger.info(f"Stopping at item {idx + 1}/{len(pr_df)}")
                break
            commit_id = str(row.commit_hash)[:7]

            clean_patch_path = patch_dir / "clean_patch" / f"{commit_id}.patch"
            raw_patch_path = patch_dir / "raw_patch" / f"{commit_id}.patch"
            if clean_patch_path.exists():
                cleaned_patch = clean_patch_path.read_text(encoding="utf-8")
            else:
                raw_patch = self.target.get_patch(
                    commit_id,
                    save_path=raw_patch_path,
                )
                cleaned_patch = get_cleaned_patch(
                    raw_patch,
                    save_path=clean_patch_path,
                )
            touched_files = self._extract_touched_files(cleaned_patch)
            logger.info(
                f"Patch touched files excluded from hunting: {', '.join(touched_files) or 'none'}"
            )

            yield BugSource(
                source_id=commit_id,
                source_kind="patch",
                raw_content=cleaned_patch,
                data_type=self.patch_output_subdir,
                output_dir=ROOT_PATH / "output" / self.patch_output_subdir / commit_id,
                source_data_type="Bug Fix Patch",
                fallback_identifier=str(row.identifier)
                if hasattr(row, "identifier")
                else None,
                touched_files=touched_files,
            )

    @staticmethod
    def _extract_touched_files(patch: str) -> list[str]:
        touched_files = []
        seen = set()
        for line in patch.splitlines():
            if not line.startswith("diff --git "):
                continue
            parts = line.split()
            if len(parts) < 4:
                continue
            candidates = []
            for raw_path in parts[2:4]:
                if raw_path.startswith(("a/", "b/")):
                    candidates.append(raw_path[2:])
            for candidate in candidates:
                if candidate == "/dev/null" or candidate in seen:
                    continue
                touched_files.append(candidate)
                seen.add(candidate)
                break
        return touched_files

    def _iter_cwe_sources(self) -> Iterator[BugSource]:
        """将 CWE 数据源统一转换为 BugSource。"""
        logger.info("Processing CWEs from database...")
        cwe_dir = Path(self.database_path) / "cwe_database"

        if not cwe_dir.exists():
            logger.error(f"CWE directory not found: {cwe_dir}")
            return

        # 获取所有 CWE 文件
        cwe_files = sorted(list(cwe_dir.glob("*.md")))
        logger.info(f"Found {len(cwe_files)} CWE files")

        for index, cwe_file in enumerate(cwe_files):
            if self.break_numbers and index >= self.break_numbers:
                logger.info(f"Stopping at item {index + 1}/{len(cwe_files)}")
                break

            item_id = cwe_file.stem
            yield BugSource(
                source_id=item_id,
                source_kind="cwe",
                raw_content=cwe_file.read_text(encoding="utf-8"),
                data_type="cwes",
                output_dir=ROOT_PATH / "output" / "cwes" / item_id,
                source_data_type="CWE Description",
            )

    def _process_bug_source(self, bug_source: BugSource):
        """处理统一的漏洞输入源。"""
        logger.info(
            f"\nProcessing {bug_source.source_kind} source: {bug_source.source_id}"
        )

        try:
            logger.info(
                f"Step 01: Loading source content from {bug_source.source_id}..."
            )
            logger.info(
                f"Step 02: Summarizing {bug_source.source_kind.upper()} source..."
            )
            if bug_source.source_kind == "patch":
                summary = self.summarizer.summarize_patch(
                    bug_source.raw_content, output_dir=bug_source.output_dir
                )
            elif bug_source.source_kind == "cwe":
                summary = self.summarizer.summarize_cwe(
                    bug_source.raw_content, output_dir=bug_source.output_dir
                )
            else:
                raise ValueError(
                    f"Unsupported bug source kind: {bug_source.source_kind}"
                )

            logger.info("Step 03: LLM-based IR Analysis Pipeline")
            self._run_llmir_analysis(
                bug_source.source_id,
                bug_source.raw_content,
                summary,
                bug_source.output_dir,
                data_type=bug_source.data_type,
                source_data_type=bug_source.source_data_type,
                fallback_identifier=bug_source.fallback_identifier,
                excluded_paths=bug_source.touched_files,
            )
        except Exception as e:
            logger.error(f"Error processing {bug_source.source_id}: {e}")
            import traceback

            traceback.print_exc()
            logger.warning("Continuing to next item...")

    def _new_run_status(self, item_id: str, data_type: str) -> dict:
        return {
            "source_id": item_id,
            "data_type": data_type,
            "summary_status": "success",
            "identifier_status": "skipped",
            "retrieval_status": "skipped",
            "retrieved_context_count": 0,
            "used_context_count": 0,
            "context_limit": MAX_CONTEXTS_PER_SOURCE,
            "sbir_count": 0,
            "sbir_status": "pending",
            "analysis_status": "pending",
            "analysis_verdict": "unknown",
            "analysis_verdicts": [],
            "errors": [],
        }

    def _write_run_status(self, res_dir: Path, run_status: dict):
        write_file(
            res_dir / "run_status.json",
            json.dumps(run_status, ensure_ascii=False, indent=2),
        )

    def _write_summary_result(self, res_dir: Path, summary: str):
        write_file(res_dir / "summary.md", summary)

    def _extract_analysis_verdict(self, analysis: str) -> str:
        match = re.search(
            r"\*\*Verdict\*\*:\s*(vulnerable|not_vulnerable|suspicious|inconclusive)",
            analysis,
            re.IGNORECASE,
        )
        if match:
            return match.group(1).lower()
        return "unknown"

    def _combine_analysis_verdicts(self, verdicts: list[str]) -> str:
        priority = ("vulnerable", "suspicious", "inconclusive", "not_vulnerable")
        verdict_set = set(verdicts)
        for verdict in priority:
            if verdict in verdict_set:
                return verdict
        return "unknown"

    def _extract_identifier_plan(
        self,
        source_content: str,
        bug_summary: str,
        output_dir: Path,
        fallback_identifier: Union[str, None],
        run_status: dict,
    ):
        identifier_plan = self.identifier_extractor.extract_plan(
            bug_data=source_content,
            bug_summary=bug_summary,
            output_dir=output_dir,
            fallback_identifier=fallback_identifier,
        )
        if identifier_plan.primary_identifier == "none":
            run_status["identifier_status"] = "empty"
            logger.error("Identifier plan contains no valid identifiers.")
        else:
            run_status["identifier_status"] = "success"
            logger.info(
                f"Generated Identifier Plan: {', '.join(identifier_plan.search_terms)}"
            )
        return identifier_plan

    def _retrieve_contexts(
        self,
        identifier_plan,
        res_dir: Path,
        run_status: dict,
        excluded_paths: Union[list[str], None] = None,
    ) -> list[str]:
        if identifier_plan.primary_identifier == "none":
            run_status["retrieval_status"] = "skipped"
            return []

        contexts = self.context_retriever.retrieve_from_plan(
            self.repo_path,
            identifier_plan,
            excluded_paths=excluded_paths,
        )
        run_status["excluded_touched_files"] = excluded_paths or []
        run_status["retrieved_context_count"] = len(contexts) if contexts else 0
        run_status["retrieval_status"] = "success" if contexts else "no_context_found"
        logger.info(f"Extracted {len(contexts) if contexts else 0} context(s)")

        if not contexts:
            return []

        context_blocks = []
        for i, ctx in enumerate(contexts):
            context_blocks.append(
                f"## Context {str(i + 1).zfill(3)}\n"
                f"**Matched Identifier**: {ctx.get('matched_identifier', 'unknown')}\n"
                f"**File**: {ctx['filename']}\n"
                f"**Line**: {ctx['line']}\n"
                f"**Type**: {ctx.get('type', 'unknown')}\n"
                f"```\n{ctx['context']}\n```"
            )
        code_context = "\n\n".join(context_blocks)
        write_file(res_dir / "extracted_context.md", code_context)
        logger.success(f"Code context extracted and saved ({len(code_context)} chars)")
        return context_blocks[:MAX_CONTEXTS_PER_SOURCE]

    def _build_sbir(
        self,
        source_content: str,
        bug_summary: str,
        code_context: str,
        output_dir: Path,
        bridge_index: int,
    ) -> str:
        semantic_bridge_ir = self.sbir_builder.build(
            bug_data=source_content,
            bug_summary=bug_summary,
            code_context=code_context,
            output_dir=output_dir / "semantic_bridge_ir" / f"bridge_{bridge_index:03d}",
        )
        logger.success(
            f"Semantic Bridge IR {bridge_index:03d} generated ({len(semantic_bridge_ir)} chars)"
        )
        return semantic_bridge_ir

    def _analyze_sbir(
        self,
        semantic_bridge_ir: str,
        output_dir: Path,
        bridge_index: int,
    ) -> str:
        vulnerability_analysis = self.vulnerability_analyzer.analyze(
            semantic_bridge_ir,
            output_dir=output_dir
            / "vulnerability_analysis"
            / f"bridge_{bridge_index:03d}",
        )
        logger.success(
            f"Vulnerability Analysis {bridge_index:03d} generated ({len(vulnerability_analysis)} chars)"
        )
        return vulnerability_analysis

    def _run_llmir_analysis(
        self,
        item_id: str,
        source_content: str,
        bug_summary: str,
        output_dir: Path,
        data_type: str = "patches",
        source_data_type: str = "Bug Fix Patch",
        fallback_identifier: Union[str, None] = None,
        excluded_paths: Union[list[str], None] = None,
    ):
        """
        运行 LLM-based IR 分析流程

        Args:
            item_id: 项目ID
            source_content: 源内容（patch 或 CWE）
            pattern: bug pattern
            output_dir: 输出目录
            data_type: 数据类型（"patches" 或 "cwes"）用于目录结构
            source_data_type: 源数据类型（"Bug Fix Patch" 或 "CWE Description"）用于 prompt
            fallback_identifier: 当生成的 identifier 为 none 时使用的备用 identifier
        """
        logger.info("=" * 60)
        logger.info("Step 3: LLM-based IR Analysis Pipeline")
        logger.info("=" * 60)

        res_dir = ROOT_PATH / "results" / data_type / item_id / "LLMIR"
        run_status = self._new_run_status(item_id, data_type)

        try:
            self._write_summary_result(res_dir, bug_summary)

            # 步骤3.1：生成identifier并提取上下文（如果启用了 identifier 模式）
            code_contexts = []
            if self.with_identifier:
                logger.info("Step 3.1: Generating Identifier and Extracting Context...")
                identifier_plan = self._extract_identifier_plan(
                    source_content,
                    bug_summary,
                    output_dir,
                    fallback_identifier,
                    run_status,
                )
                code_contexts = self._retrieve_contexts(
                    identifier_plan,
                    res_dir,
                    run_status,
                    excluded_paths=excluded_paths,
                )
            else:
                code_contexts = [""]

            run_status["used_context_count"] = len(code_contexts)

            if not code_contexts:
                run_status["sbir_status"] = "skipped"
                run_status["analysis_status"] = "skipped"
                self._write_run_status(res_dir, run_status)
                logger.warning("No context available; skipped SBIR generation.")
                return

            semantic_bridge_irs = []
            vulnerability_analyses = []

            for bridge_index, code_context in enumerate(code_contexts, start=1):
                bridge_res_dir = res_dir / f"bridge_{bridge_index:03d}"
                bridge_id = f"bridge_{bridge_index:03d}"

                # 步骤3.2: 生成语义桥IR
                logger.info(
                    f"Step 3.2: Generating Semantic Bridge IR {bridge_index:03d}/{len(code_contexts):03d}..."
                )
                semantic_bridge_ir = self._build_sbir(
                    source_content,
                    bug_summary,
                    code_context,
                    output_dir,
                    bridge_index,
                )
                try:
                    semantic_bridge_payload = json.loads(semantic_bridge_ir)
                except json.JSONDecodeError:
                    semantic_bridge_payload = {"raw": semantic_bridge_ir}
                semantic_bridge_irs.append(
                    {
                        "bridge_id": bridge_id,
                        "semantic_bridge_ir": semantic_bridge_payload,
                    }
                )

                # 步骤3.3: 基于IR进行漏洞分析
                logger.info(
                    f"Step 3.3: Generating Vulnerability Analysis {bridge_index:03d}/{len(code_contexts):03d}..."
                )
                vulnerability_analysis = self._analyze_sbir(
                    semantic_bridge_ir,
                    output_dir,
                    bridge_index,
                )
                vulnerability_analyses.append(vulnerability_analysis)

                write_file(
                    bridge_res_dir / "semantic_bridge_ir.json", semantic_bridge_ir
                )
                write_file(
                    bridge_res_dir / "vulnerability_analysis.md",
                    vulnerability_analysis,
                )

                verdict = self._extract_analysis_verdict(vulnerability_analysis)
                run_status["analysis_verdicts"].append(
                    {
                        "bridge_id": bridge_id,
                        "verdict": verdict,
                    }
                )

            run_status["sbir_count"] = len(semantic_bridge_irs)
            run_status["sbir_status"] = "success"
            run_status["analysis_status"] = "success"
            run_status["analysis_verdict"] = self._combine_analysis_verdicts(
                [item["verdict"] for item in run_status["analysis_verdicts"]]
            )

            write_file(
                res_dir / "semantic_bridge_irs.json",
                json.dumps(semantic_bridge_irs, ensure_ascii=False, indent=2),
            )
            write_file(
                res_dir / "vulnerability_analyses.md",
                "\n\n---\n\n".join(vulnerability_analyses),
            )
            self._write_run_status(res_dir, run_status)

        except Exception as e:
            logger.error(f"Error in LLM-based IR Analysis Pipeline: {e}")
            run_status["errors"].append(str(e))
            self._write_run_status(res_dir, run_status)
            import traceback

            traceback.print_exc()
            raise


def main(
    repo_path: Path = typer.Option(
        Path("/mnt/data/pytorch"), help="Path to the repo to scan."
    ),
    model_name: str = typer.Option("deepseek-chat", help="LLM model name."),
    prompt_template_dir: Path = typer.Option(
        ROOT_PATH / "prompts", help="Prompt template directory."
    ),
    database_path: Path = typer.Option(
        ROOT_PATH / "database", help="Path to the database directory."
    ),
    data_source: str = typer.Option(
        "patch",
        help="Data source type: 'patch' for patch database, 'cwe' for CWE database.",
    ),
    pr_csv: Path = typer.Option(
        ROOT_PATH / "database" / "PRs.csv",
        help="CSV file for patch data source.",
    ),
    patch_subdir: str = typer.Option(
        "patch_database",
        help="Patch database subdirectory under database path.",
    ),
    patch_output_subdir: str = typer.Option(
        "patches",
        help="Output and result subdirectory name for patch runs.",
    ),
    break_numbers: int = typer.Option(1, help="Number of items to process."),
    with_prepare: bool = typer.Option(
        False, help="Whether to prepare workspace and update repo."
    ),
    with_identifier: bool = typer.Option(
        True, help="Whether to generate identifier and extract context."
    ),
):
    """
    Run Phoenix pipeline with CLI arguments.

    Data sources:
    - patch: Process patches from database/patch_database/clean_patch/
    - cwe: Process CWE descriptions from database/cwe_database/

    Analysis modes:
    - LLMIR: Summary → Identifier Plan → Context Retrieval → Single SBIR → Vulnerability Analysis
    """

    logger.info(f"Data source: {data_source}")

    phoenix = Phoenix(
        repo_path=repo_path,
        model_name=model_name,
        prompt_template_dir=prompt_template_dir,
        database_path=database_path,
        data_source=data_source,
        pr_csv=pr_csv,
        patch_subdir=patch_subdir,
        patch_output_subdir=patch_output_subdir,
        break_numbers=break_numbers,
        with_prepare=with_prepare,
        with_identifier=with_identifier,
    )
    phoenix.run()


if __name__ == "__main__":
    """
    Run Phoenix with CLI arguments.
    python -m phoenix.main --repo-path /path/to/repo --model-name deepseek-chat --data-source patch
    """
    typer.run(main)
