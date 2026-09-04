"""Configuracao declarativa dos modelos e parametros de geracao."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path

import yaml

# Fixado em 8192 por decisao de capacidade (spec §4). O GGUF declara 262144;
# honrar esse valor faria o runtime alocar ~36 GiB de KV cache por modelo.
DEFAULT_NUM_CTX = 8192

DEFAULT_SYSTEM_PROMPT = (
    "Voce e um consultor imobiliario brasileiro. Responda em portugues do Brasil, "
    "de forma objetiva e cordial."
)


@dataclass(frozen=True)
class GenerationParams:
    """Parametros de geracao. Os defaults sao os gravados no GGUF do modelo A."""

    temperature: float = 0.7
    top_p: float = 0.8
    top_k: int = 20
    num_ctx: int = DEFAULT_NUM_CTX
    max_tokens: int = 768
    seed: int | None = None
    system_prompt: str = DEFAULT_SYSTEM_PROMPT

    def __post_init__(self) -> None:
        if self.num_ctx <= 0:
            raise ValueError("num_ctx deve ser positivo")
        if self.max_tokens <= 0:
            raise ValueError("max_tokens deve ser positivo")
        if not 0.0 <= self.temperature <= 2.0:
            raise ValueError("temperature deve estar entre 0.0 e 2.0")
        if not 0.0 < self.top_p <= 1.0:
            raise ValueError("top_p deve estar entre 0.0 (exclusivo) e 1.0")
        if self.top_k < 0:
            raise ValueError("top_k cannot be negative")

    def to_ollama_options(self) -> dict:
        """Traduz para o bloco `options` da API do Ollama."""
        opts = {
            "temperature": self.temperature,
            "top_p": self.top_p,
            "top_k": self.top_k,
            "num_ctx": self.num_ctx,
            "num_predict": self.max_tokens,
        }
        if self.seed is not None:
            opts["seed"] = self.seed
        return opts

    def with_seed(self, seed: int) -> GenerationParams:
        return replace(self, seed=seed)


@dataclass(frozen=True)
class ModelSpec:
    """Um modelo participante da comparacao."""

    key: str
    label: str
    ollama_name: str
    gguf_path: str


@dataclass
class AppConfig:
    models: list[ModelSpec] = field(default_factory=list)
    params: GenerationParams = field(default_factory=GenerationParams)

    def by_key(self, key: str) -> ModelSpec:
        for m in self.models:
            if m.key == key:
                return m
        known = ", ".join(m.key for m in self.models)
        raise KeyError(f"Model '{key}' does not exist. Available: {known}")


def load_config(path: Path) -> AppConfig:
    """Carrega models.yaml. Falha com mensagem acionavel."""
    if not path.exists():
        raise FileNotFoundError(
            f"Configuration file not found: {path}\n"
            f"Copy models.yaml.example to models.yaml and adjust the paths to "
            f"the .gguf files."
        )

    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    entries = raw.get("models") or []
    if not entries:
        raise ValueError(f"No model declared in {path}")

    models: list[ModelSpec] = []
    seen: set[str] = set()
    for entry in entries:
        key = entry["key"]
        if key in seen:
            raise ValueError(f"Duplicate model key: '{key}'")
        seen.add(key)
        models.append(
            ModelSpec(
                key=key,
                label=entry["label"],
                ollama_name=entry["ollama_name"],
                gguf_path=entry["gguf_path"],
            )
        )

    overrides = raw.get("params") or {}
    params = GenerationParams(**overrides)
    return AppConfig(models=models, params=params)
