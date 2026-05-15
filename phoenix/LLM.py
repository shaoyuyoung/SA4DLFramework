"""
LLM class for the Phoenix project.
we should simultaneously support clound LLMs and local LLMs
"""

from abc import abstractmethod
from pathlib import Path
from typing import List

import yaml


class LLM:
    def __init__(self, model_name: str, api_key: str):
        self.model_name = model_name
        self.api_key = api_key
        # Load model config relative to project root
        project_root = Path(__file__).resolve().parent.parent
        config_path = project_root / "llm_config" / "model_config.yaml"
        with open(config_path, "r", encoding="utf-8") as f:
            self.model_config = yaml.safe_load(f)

        if self.model_name not in self.model_config:
            raise ValueError(f"Model {self.model_name} not found in model_config.yaml")

        # select appropriate provider client based on the model name
        model_name_lower = self.model_name.lower()
        if (
            "deepseek" in model_name_lower
            or "kimi" in model_name_lower
            or "openai" in model_name_lower
            or model_name_lower.startswith("gpt-")
        ):
            from openai import OpenAI

            self.client = OpenAI(
                base_url=self.model_config[self.model_name]["url"], api_key=self.api_key
            )

        elif "google/" in model_name_lower or "gemini" in model_name_lower:
            raise NotImplementedError("Google API is not supported yet")
            # import google.generativeai as genai
            # genai.configure(api_key=self.api_key)
            # actual_model_name = self.model_name.split("/")[-1] if "/" in self.model_name else self.model_name
            # self.client = genai.GenerativeModel(actual_model_name)
        elif "anthropic/" in model_name_lower or "claude" in model_name_lower:
            raise NotImplementedError("Anthropic API is not supported yet")
            # from anthropic import Anthropic
            # self.client = Anthropic(api_key=self.api_key)
        else:
            raise NotImplementedError(f"Unsupported model: {self.model_name}")

    @abstractmethod
    def generate_response(self, prompt: str) -> str:
        pass

    @abstractmethod
    def generate_response_with_rag(self, prompt: str, history: List[str]) -> str:
        pass


class LocalLLM(LLM):
    def __init__(self, model_name: str, api_key: str):
        super().__init__(model_name, api_key)

    def generate_response(self, prompt: str) -> str:
        pass

    def generate_response_with_rag(
        self, prompt: str, external_context: List[str]
    ) -> str:
        pass


class CloudLLM(LLM):
    def __init__(self, model_name: str, api_key: str):
        super().__init__(model_name, api_key)

    def generate_response(self, prompt: str) -> str:
        model_config = self.model_config[self.model_name]
        response = self.client.chat.completions.create(
            model=self.model_name,
            messages=[{"role": "user", "content": prompt}],
            temperature=model_config["temperature"],
            max_tokens=model_config["max_tokens"],
        )
        text = response.choices[0].message.content
        if text and "<think>" in text:
            text = text.split("</think>")[-1].strip()
        return text

    def generate_response_with_rag(
        self, prompt: str, external_context: List[str]
    ) -> str:
        pass
