import shutil
import subprocess
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Union

from loguru import logger
from tree_sitter_languages import get_parser

from .config import LANG_MAP
from .schema import IdentifierPlan


class ContextRetriever:
    """Retrieve code contexts from a repository using identifier plans."""

    DEFAULT_INCLUDE_PATHS = ("aten/src/ATen", "c10", "torch")

    def __init__(self):
        self._parsers = {}
        self._rg_path = shutil.which("rg")
        self._logged_missing_rg = False

    def _get_language_from_file(self, filename: Path) -> Optional[str]:
        suffix = Path(filename).suffix.lower()
        for k, v in LANG_MAP.items():
            if suffix in v:
                return k
        return "unknown"

    def _get_parser(self, language: str):
        if language not in self._parsers:
            try:
                self._parsers[language] = get_parser(language)
            except Exception as e:
                if language == "cuda":
                    self._parsers[language] = self._get_parser("cpp")
                else:
                    raise ValueError(f"不支持的语言类型: {language}. 错误: {e}")
        return self._parsers[language]

    def _get_supported_extensions(
        self, languages: Optional[list[str]] = None
    ) -> set[str]:
        if not languages:
            selected_languages = LANG_MAP.keys()
        else:
            selected_languages = [
                language for language in languages if language in LANG_MAP
            ]

        supported_extensions = set()
        for language in selected_languages:
            supported_extensions.update(LANG_MAP[language])
        return supported_extensions

    def _matches_preferred_path(
        self, file_path: Path, preferred_paths: Optional[list[str]] = None
    ) -> bool:
        if not preferred_paths:
            return True
        file_str = file_path.as_posix()
        return any(preferred_path in file_str for preferred_path in preferred_paths)

    def _is_excluded_path(
        self,
        folder: Path,
        file_path: Path,
        excluded_paths: Optional[list[str]] = None,
    ) -> bool:
        if not excluded_paths:
            return False

        file_path = Path(file_path)
        file_abs = file_path.resolve()
        folder_abs = Path(folder).resolve()
        try:
            file_rel = file_abs.relative_to(folder_abs).as_posix()
        except ValueError:
            file_rel = file_path.as_posix()

        for excluded_path in excluded_paths:
            excluded = Path(excluded_path)
            excluded_posix = excluded.as_posix()
            if excluded_posix in {"", "."}:
                continue
            if excluded.is_absolute():
                if file_abs == excluded.resolve():
                    return True
            elif file_rel == excluded_posix:
                return True
        return False

    def _get_search_roots(self, folder: Path) -> list[Path]:
        roots = []
        for include_path in self.DEFAULT_INCLUDE_PATHS:
            root = folder / include_path
            if root.exists() and root.is_dir():
                roots.append(root)
        return roots or [folder]

    def _coarse_search_files_with_rg(
        self,
        folder: Path,
        keyword: str,
        supported_extensions: set[str],
        preferred_paths: Optional[list[str]] = None,
        excluded_paths: Optional[list[str]] = None,
        max_candidates: int = 20,
    ) -> list[Path]:
        if not self._rg_path:
            if not self._logged_missing_rg:
                logger.warning("rg not found, falling back to filesystem scan.")
                self._logged_missing_rg = True
            return []

        search_roots = self._get_search_roots(folder)
        command = [self._rg_path, "-l", "-F", keyword]
        command.extend(str(root) for root in search_roots)
        try:
            result = subprocess.run(
                command,
                check=False,
                capture_output=True,
                text=True,
            )
        except FileNotFoundError:
            if not self._logged_missing_rg:
                logger.warning("rg not found, falling back to filesystem scan.")
                self._logged_missing_rg = True
            return []

        if result.returncode not in (0, 1):
            logger.warning(f"rg search failed for '{keyword}': {result.stderr.strip()}")
            return []

        candidates = []
        for line in result.stdout.splitlines():
            file_path = Path(line.strip())
            if not file_path.is_file():
                continue
            if (
                supported_extensions
                and file_path.suffix.lower() not in supported_extensions
            ):
                continue
            if not self._matches_preferred_path(file_path, preferred_paths):
                continue
            if self._is_excluded_path(folder, file_path, excluded_paths):
                continue
            candidates.append(file_path)
            if len(candidates) >= max_candidates:
                break
        return candidates

    def _coarse_search_files_with_glob(
        self,
        folder: Path,
        keyword: str,
        supported_extensions: set[str],
        preferred_paths: Optional[list[str]] = None,
        excluded_paths: Optional[list[str]] = None,
        recursive: bool = True,
        max_candidates: int = 20,
    ) -> list[Path]:
        candidates = []
        pattern = "**/*" if recursive else "*"
        for search_root in self._get_search_roots(folder):
            for file_path in search_root.glob(pattern):
                if not file_path.is_file():
                    continue
                if (
                    supported_extensions
                    and file_path.suffix.lower() not in supported_extensions
                ):
                    continue
                if not self._matches_preferred_path(file_path, preferred_paths):
                    continue
                if self._is_excluded_path(folder, file_path, excluded_paths):
                    continue
                try:
                    content = file_path.read_text(encoding="utf-8")
                except Exception as e:
                    logger.info(f"读取文件 {file_path} 时出错: {e}")
                    continue
                if keyword not in content:
                    continue
                candidates.append(file_path)
                if len(candidates) >= max_candidates:
                    return candidates
        return candidates

    def find_candidate_files(
        self,
        folder: Path,
        keyword: str,
        languages: Optional[list[str]] = None,
        preferred_paths: Optional[list[str]] = None,
        excluded_paths: Optional[list[str]] = None,
        recursive: bool = True,
        max_candidates: int = 20,
    ) -> list[Path]:
        folder_path = Path(folder)
        if not folder_path.exists():
            raise FileNotFoundError(f"文件夹不存在: {folder}")
        if not folder_path.is_dir():
            raise ValueError(f"路径不是文件夹: {folder}")

        supported_extensions = self._get_supported_extensions(languages)
        candidates = self._coarse_search_files_with_rg(
            folder_path,
            keyword,
            supported_extensions,
            preferred_paths=preferred_paths,
            excluded_paths=excluded_paths,
            max_candidates=max_candidates,
        )
        if candidates:
            return candidates
        return self._coarse_search_files_with_glob(
            folder_path,
            keyword,
            supported_extensions,
            preferred_paths=preferred_paths,
            excluded_paths=excluded_paths,
            recursive=recursive,
            max_candidates=max_candidates,
        )

    def retrieve_from_folder(
        self,
        folder: Path,
        keyword: str,
        recursive: bool = True,
        languages: Optional[list[str]] = None,
        preferred_paths: Optional[list[str]] = None,
        excluded_paths: Optional[list[str]] = None,
        max_candidates: int = 20,
    ) -> List[Dict[str, str]]:
        folder_path = Path(folder)
        if not folder_path.exists():
            raise FileNotFoundError(f"文件夹不存在: {folder}")
        if not folder_path.is_dir():
            raise ValueError(f"路径不是文件夹: {folder}")

        all_results = []
        candidate_files = self.find_candidate_files(
            folder_path,
            keyword,
            languages=languages,
            preferred_paths=preferred_paths,
            excluded_paths=excluded_paths,
            recursive=recursive,
            max_candidates=max_candidates,
        )

        for file_path in candidate_files:
            try:
                results = self.retrieve_from_file(file_path, keyword)
                all_results.extend(results)
            except Exception as e:
                logger.info(f"处理文件 {file_path} 时出错: {e}")
                continue

        return all_results

    def retrieve_from_plan(
        self,
        folder: Path,
        identifier_plan: IdentifierPlan,
        recursive: bool = True,
        excluded_paths: Optional[list[str]] = None,
    ) -> List[Dict[str, str]]:
        all_results = []
        seen_contexts = set()
        max_results = max(
            identifier_plan.search_strategy.max_results, 1
        )  # @SHAOYU: how to set max_results is an issue in the air

        for identifier in identifier_plan.search_terms:
            contexts = self.retrieve_from_folder(
                folder,
                identifier,
                recursive=recursive,
                languages=identifier_plan.languages,
                preferred_paths=identifier_plan.search_strategy.preferred_paths,
                excluded_paths=excluded_paths,
                max_candidates=max_results,
            )
            for context in contexts:
                context["matched_identifier"] = identifier
                context_key = (
                    str(context["filename"]),
                    context["line"],
                    context["type"],
                    context["context"],
                )
                if context_key in seen_contexts:
                    continue
                all_results.append(context)
                seen_contexts.add(context_key)
                if len(all_results) >= max_results:
                    return all_results
        return all_results

    def retrieve_from_file(self, filename: Path, keyword: str) -> List[Dict[str, str]]:
        if not Path(filename).exists():
            raise FileNotFoundError(f"文件不存在: {filename}")

        language = self._get_language_from_file(filename)
        if not language:
            raise ValueError(f"无法识别文件类型: {filename}")

        parser = self._get_parser(language)

        with open(filename, "r", encoding="utf-8") as f:
            source_code = f.read()

        source_bytes = source_code.encode("utf-8")
        tree = parser.parse(source_bytes)
        root_node = tree.root_node
        keyword_bytes = keyword.encode("utf-8")
        matches = self._find_keyword_nodes(root_node, keyword_bytes, source_bytes)

        context_map = {}
        for match_node in matches:
            line_number = match_node.start_point[0] + 1
            context_info = self._find_enclosing_context(match_node, source_bytes)

            if context_info:
                context_key = (
                    context_info["type"],
                    context_info["name"],
                    context_info["start_byte"],
                )
                if context_key not in context_map:
                    context_map[context_key] = {
                        "context_type": context_info["type"],
                        "context_name": context_info["name"],
                        "content": context_info["content"],
                        "line_numbers": [],
                    }
                context_map[context_key]["line_numbers"].append(line_number)
            else:
                context_key = ("other", Path(filename).stem, 0)
                if context_key not in context_map:
                    context_map[context_key] = {
                        "context_type": "other",
                        "context_name": Path(filename).stem,
                        "content": source_code,
                        "line_numbers": [],
                    }
                context_map[context_key]["line_numbers"].append(line_number)

        results = []
        for context_info in context_map.values():
            line_numbers = sorted(set(context_info["line_numbers"]))
            result = defaultdict(Union[str, Path])
            result["keyword"] = keyword
            result["filename"] = filename
            result["line"] = ",".join(map(str, line_numbers))
            result["type"] = context_info["context_type"]
            result["match_cnt"] = str(len(line_numbers))
            result["context"] = context_info["content"]
            results.append(dict(result))

        results.sort(key=lambda x: int(x["line"].split(",")[0]) if x["line"] else 0)
        return results

    def _find_keyword_nodes(
        self, node, keyword_bytes: bytes, source_bytes: bytes
    ) -> List:
        matches = []
        node_text = source_bytes[node.start_byte : node.end_byte]

        if node.type == "identifier" and node_text == keyword_bytes:
            matches.append(node)
        elif node.type == "string" and keyword_bytes in node_text:
            matches.append(node)
        elif keyword_bytes in node_text and not node.children:
            matches.append(node)

        for child in node.children:
            matches.extend(self._find_keyword_nodes(child, keyword_bytes, source_bytes))

        return matches

    def _find_enclosing_context(self, node, source_bytes: bytes) -> Optional[Dict]:
        current = node.parent
        while current:
            if current.type == "function_definition":
                return self._extract_function_context(current, source_bytes)
            elif current.type == "class_definition":
                return self._extract_class_context(current, source_bytes)
            current = current.parent
        return None

    def _extract_function_context(self, node, source_bytes: bytes) -> Dict:
        func_name = "unknown"
        for child in node.children:
            if child.type == "identifier":
                func_name = source_bytes[child.start_byte : child.end_byte].decode(
                    "utf-8"
                )
                break

        content = source_bytes[node.start_byte : node.end_byte].decode("utf-8")
        return {
            "type": "function",
            "name": func_name,
            "content": content,
            "start_byte": node.start_byte,
        }

    def _extract_class_context(self, node, source_bytes: bytes) -> Dict:
        class_name = "unknown"
        for child in node.children:
            if child.type == "identifier":
                class_name = source_bytes[child.start_byte : child.end_byte].decode(
                    "utf-8"
                )
                break

        content = source_bytes[node.start_byte : node.end_byte].decode("utf-8")
        return {
            "type": "class",
            "name": class_name,
            "content": content,
            "start_byte": node.start_byte,
        }
