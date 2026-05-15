from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal, Optional


@dataclass(frozen=True)
class BugSource:
    """统一表示来自 patch 或 CWE 的漏洞知识输入。"""

    source_id: str
    source_kind: Literal["patch", "cwe"]
    raw_content: str
    data_type: str
    output_dir: Path
    source_data_type: str
    fallback_identifier: Optional[str] = None
    touched_files: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SearchStrategy:
    """描述代码检索时的基本策略。"""

    match_mode: str = "exact_or_substring"
    max_results: int = 20
    preferred_paths: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class IdentifierPlan:
    """结构化的源码检索计划。"""

    identifiers: list[str] = field(default_factory=list)
    candidate_operations: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)
    symbol_kinds: list[str] = field(default_factory=list)
    search_strategy: SearchStrategy = field(default_factory=SearchStrategy)
    rationale: str = ""

    @property
    def primary_identifier(self) -> str:
        search_terms = self.search_terms
        return search_terms[0] if search_terms else "none"

    @property
    def search_terms(self) -> list[str]:
        """Return search terms ordered by likely vulnerability relevance."""
        ordered_terms = []
        seen = set()
        for group in (
            self.candidate_operations,
            self.identifiers,
        ):
            for term in group:
                if term in seen:
                    continue
                ordered_terms.append(term)
                seen.add(term)
        return ordered_terms

    def to_dict(self) -> dict:
        return asdict(self)
