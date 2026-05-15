from pathlib import Path

from .base import Repo


class PyTorch(Repo):
    def __init__(self, repo_path: Path):
        super().__init__(repo_path)
        self.repo_name = "pytorch"
        self.repo_path = repo_path
