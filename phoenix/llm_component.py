from pathlib import Path
from typing import Optional

import yaml

from .LLM import CloudLLM
from .prompt import Prompt


class PromptBackedLLMComponent:
    """Shared setup for prompt-driven LLM pipeline components."""

    def __init__(
        self,
        model_name: str = "gpt-5.3-codex",
        prompt_template_dir: Optional[Path] = None,
    ):
        llm_keys_path = Path(__file__).parent.parent / "llm_config" / "llm_keys.yaml"
        with open(llm_keys_path, "r", encoding="utf-8") as f:
            llm_keys = yaml.safe_load(f)

        self.model = CloudLLM(model_name, llm_keys[model_name])
        self.prompt = Prompt(
            prompt_template_dir=prompt_template_dir
            or Path(__file__).parent.parent / "prompts"
        )
