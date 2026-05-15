from pathlib import Path
from typing import Optional

from .llm_component import PromptBackedLLMComponent
from .utils.filer import write_file


class Summarizer(PromptBackedLLMComponent):
    """Summarize bug sources into the project-level bug summary artifact."""

    def summarize_patch(self, patch: str, output_dir: Optional[Path] = None) -> str:
        prompt = self.prompt.get_patch2summary_prompt(patch)
        summary = self.model.generate_response(prompt)
        if output_dir:
            write_file(output_dir / "patch2summary.md", prompt)
            write_file(output_dir / "summary.md", summary)
        return summary

    def summarize_cwe(
        self, cwe_information: str, output_dir: Optional[Path] = None
    ) -> str:
        prompt = self.prompt.get_cwe2summary_prompt(cwe_information)
        summary = self.model.generate_response(prompt)
        if output_dir:
            write_file(output_dir / "cwe2summary.md", prompt)
            write_file(output_dir / "summary.md", summary)
        return summary
