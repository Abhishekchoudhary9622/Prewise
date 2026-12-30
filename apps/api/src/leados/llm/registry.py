"""Versioned prompt registry with canonical SHA-256 content hashing."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

PROMPTS_DIR = Path(__file__).parent / "prompts"


@dataclass(frozen=True)
class PromptTemplate:
    version: str
    content: str
    sha256_hash: str
    path: Path


@lru_cache(maxsize=32)
def load_prompt(version: str) -> PromptTemplate:
    if "/" in version or "\\" in version or ".." in version:
        raise ValueError(f"Invalid prompt version identifier: {version}")
    path = PROMPTS_DIR / f"{version}.md"
    if not path.exists():
        raise FileNotFoundError(f"Prompt template not found: {path}")
    raw = path.read_text(encoding="utf-8").strip()
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    return PromptTemplate(version=version, content=raw, sha256_hash=digest, path=path)


def list_prompts() -> list[str]:
    if not PROMPTS_DIR.exists():
        return []
    return sorted(p.stem for p in PROMPTS_DIR.glob("*.md"))
