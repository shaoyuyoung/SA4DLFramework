import json
import re
from pathlib import Path
from typing import Optional

from .llm_component import PromptBackedLLMComponent
from .utils.filer import write_file
from .utils.processor import get_special_content


class SBIRBuilder(PromptBackedLLMComponent):
    """Build structured SBIR artifacts from bug knowledge and retrieved context."""

    def _parse_code_context(self, code_context: str) -> dict:
        if not code_context.strip():
            return {}

        context_id_match = re.search(
            r"^##\s+(Context\s+\d+)\s*$", code_context, re.MULTILINE
        )
        file_match = re.search(r"^\*\*File\*\*:\s+(.+)$", code_context, re.MULTILINE)
        code_match = re.search(r"```(?:\w+)?\n(.*?)\n```", code_context, re.DOTALL)

        filename = file_match.group(1).strip() if file_match else "unknown"
        code = code_match.group(1) if code_match else ""

        language = "unknown"
        lower_filename = filename.lower()
        if lower_filename.endswith(".py"):
            language = "Python"
        elif lower_filename.endswith(".cu"):
            language = "CUDA"
        elif lower_filename.endswith((".cc", ".cpp", ".cuh", ".c", ".h", ".hpp")):
            language = "CPP"

        return {
            "context_id": context_id_match.group(1)
            if context_id_match
            else "Context 001",
            "filename": filename,
            "code": code,
            "language": language,
        }

    def _normalize_single_bridge(self, sbir: str, code_context: str) -> str:
        """Normalize legacy multi-bridge SBIR output into the single-bridge schema."""
        try:
            sbir_json = json.loads(sbir)
        except json.JSONDecodeError:
            return sbir

        program = sbir_json.get("program")
        if not isinstance(program, dict):
            return sbir

        bridges = program.pop("bridges", None)
        if "bridge" not in program and isinstance(bridges, list) and bridges:
            program["bridge"] = bridges[0]

        parsed_context = self._parse_code_context(code_context)
        if parsed_context:
            bridge = program.setdefault("bridge", {})
            if not isinstance(bridge.get("context_id"), str) or not bridge.get(
                "context_id", ""
            ).startswith("Context "):
                bridge["context_id"] = parsed_context["context_id"]

            context = bridge.setdefault("context", {})
            if not context.get("language_boundary"):
                context["language_boundary"] = "retrieved code context"

            context["code_snippets"] = [
                {
                    "filename": parsed_context["filename"],
                    "code": parsed_context["code"],
                    "language": parsed_context["language"],
                }
            ]

        return json.dumps(sbir_json, ensure_ascii=False, indent=2)

    def build(
        self,
        bug_data: str,
        bug_summary: str,
        code_context: str = "",
        output_dir: Optional[Path] = None,
    ) -> str:
        prompt = self.prompt.get_patch2semantic_bridge_prompt(
            bug_data, bug_summary, code_context
        )
        response = self.model.generate_response(prompt)
        sbir = self._normalize_single_bridge(
            get_special_content(response, match_way="json"), code_context
        )

        if output_dir:
            write_file(output_dir / "patch2semantic_bridge_prompt.md", prompt)
            write_file(output_dir / "semantic_bridge_ir.json", sbir)
            write_file(output_dir / "semantic_bridge_response.md", response)

        return sbir
