import json
from pathlib import Path
from typing import Optional

from loguru import logger

from .llm_component import PromptBackedLLMComponent
from .schema import IdentifierPlan, SearchStrategy
from .utils.filer import write_file
from .utils.processor import get_special_content


class IdentifierExtractor(PromptBackedLLMComponent):
    """Extract a structured identifier retrieval plan from bug knowledge."""

    def _normalize_identifier_list(self, values) -> list[str]:
        if isinstance(values, str):
            values = [values]
        if not isinstance(values, list):
            return []

        normalized = []
        seen = set()
        for value in values:
            if not isinstance(value, str):
                continue
            cleaned = value.strip()
            if not cleaned or cleaned.lower() == "none":
                continue
            if cleaned in seen:
                continue
            normalized.append(cleaned)
            seen.add(cleaned)
        return normalized

    def _build_identifier_plan(
        self, identifier_payload: dict, fallback_identifier: Optional[str] = None
    ) -> IdentifierPlan:
        candidate_operations = self._normalize_identifier_list(
            identifier_payload.get("candidate_operations", [])
        )

        raw_identifiers = identifier_payload.get("identifiers")
        if raw_identifiers is None:
            raw_identifiers = identifier_payload.get("identifier")

        identifiers = self._normalize_identifier_list(raw_identifiers)
        if fallback_identifier and fallback_identifier not in identifiers:
            identifiers.append(fallback_identifier)

        raw_strategy = identifier_payload.get("search_strategy", {})
        if not isinstance(raw_strategy, dict):
            raw_strategy = {}

        raw_preferred_paths = raw_strategy.get("preferred_paths", [])
        if isinstance(raw_preferred_paths, str):
            raw_preferred_paths = [raw_preferred_paths]

        preferred_paths = [
            path.strip()
            for path in raw_preferred_paths
            if isinstance(path, str) and path.strip()
        ]

        return IdentifierPlan(
            identifiers=identifiers,
            candidate_operations=candidate_operations,
            languages=self._normalize_identifier_list(
                identifier_payload.get("languages", [])
            ),
            symbol_kinds=self._normalize_identifier_list(
                identifier_payload.get("symbol_kinds", [])
            ),
            search_strategy=SearchStrategy(
                match_mode=str(
                    raw_strategy.get("match_mode", "exact_or_substring")
                ).strip()
                or "exact_or_substring",
                max_results=raw_strategy.get("max_results", 20)
                if isinstance(raw_strategy.get("max_results", 20), int)
                else 20,
                preferred_paths=preferred_paths,
            ),
            rationale=str(identifier_payload.get("rationale", "")).strip(),
        )

    def extract_plan(
        self,
        bug_data: str,
        bug_summary: str,
        output_dir: Optional[Path] = None,
        fallback_identifier: Optional[str] = None,
    ) -> IdentifierPlan:
        prompt = self.prompt.get_summary2identifier_prompt(bug_data, bug_summary)
        response = self.model.generate_response(prompt)
        try:
            identifier_payload = json.loads(get_special_content(response, "json"))
        except json.JSONDecodeError as e:
            logger.error(f"JSON decoding error: {e}")
            identifier_payload = {}

        identifier_plan = self._build_identifier_plan(
            identifier_payload, fallback_identifier=fallback_identifier
        )
        if output_dir:
            write_file(output_dir / "summary2identifier.md", prompt)
            write_file(
                output_dir / "identifier_plan.json",
                json.dumps(identifier_plan.to_dict(), ensure_ascii=False, indent=2),
            )
            write_file(output_dir / "identifier.md", identifier_plan.primary_identifier)
        return identifier_plan
