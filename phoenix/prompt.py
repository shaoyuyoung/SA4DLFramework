from pathlib import Path

from loguru import logger


class Prompt:
    def __init__(self, prompt_template_dir: Path):
        prompt_template_dir = Path(prompt_template_dir)
        self.patch2summary_template = (
            prompt_template_dir / "patch2summary.md"
        ).read_text()
        self.summary2identifier_template = (
            prompt_template_dir / "summary2identifier.md"
        ).read_text()
        self.cwe2summary_template = (prompt_template_dir / "cwe2summary.md").read_text()
        self.patch2semantic_bridge_template = (
            prompt_template_dir / "patch2semantic_bridge.md"
        ).read_text()
        self.semantic_bridge2analysis_template = (
            prompt_template_dir / "semantic_bridge2analysis.md"
        ).read_text()

    def get_patch2summary_prompt(self, patch: str):
        prompt = self.patch2summary_template.replace("{{input_patch}}", patch)
        return prompt

    def get_summary2identifier_prompt(self, bug_data: str, bug_summary: str):
        prompt = self.summary2identifier_template.replace(
            "{{input_bug_data}}", bug_data
        )
        prompt = prompt.replace("{{input_bug_summary}}", bug_summary)
        return prompt

    def get_cwe2summary_prompt(self, cwe_information: str):
        prompt = self.cwe2summary_template.replace(
            "{{cwe_information}}", cwe_information
        )
        return prompt

    def get_patch2semantic_bridge_prompt(
        self, bug_data: str, bug_summary: str, code_context: str = ""
    ):
        prompt = self.patch2semantic_bridge_template
        prompt = prompt.replace("{{bug_data}}", bug_data)
        prompt = prompt.replace("{{bug_summary}}", bug_summary)
        prompt = prompt.replace("{{code_context}}", code_context)
        return prompt

    def get_semantic_bridge2analysis_prompt(self, semantic_bridge_ir: str):
        prompt = self.semantic_bridge2analysis_template
        prompt = prompt.replace("{{semantic_bridge_ir}}", semantic_bridge_ir)
        return prompt


if __name__ == "__main__":
    prompt = Prompt(Path(__file__).parent.parent / "prompts")
    test_bug_data = "This is a test bug data (patch or CWE)."
    test_bug_summary = "This is a test bug summary."
    logger.info(prompt.get_summary2identifier_prompt(test_bug_data, test_bug_summary))
