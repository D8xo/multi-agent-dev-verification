"""Trusted project inputs for a workflow. Only the request and originals enter initial prompts."""
from dataclasses import dataclass
from typing import Callable


@dataclass
class Project:
    request: str
    originals: dict
    validate: Callable
    test: Callable
    test_counts: dict
