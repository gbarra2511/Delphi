"""Verificacao de ambiente na inicializacao. Erros viram instrucoes."""

from __future__ import annotations

import platform
from dataclasses import dataclass, field
from pathlib import Path

from morada_arena.config import AppConfig
from morada_arena.runtime.ollama import OllamaUnavailable


def install_hint() -> str:
    """Instrucao de instalacao do Ollama para a plataforma detectada."""
    system = platform.system()
    if system == "Darwin":
        return (
            "Instale o Ollama: https://ollama.com/download\n"
            "  brew install ollama\n"
            "Depois inicie: ollama serve"
        )
    if system == "Windows":
        return (
            "Instale o Ollama: https://ollama.com/download/windows\n"
            "O instalador ja configura a aceleracao CUDA se houver GPU NVIDIA."
        )
    return (
        "Instale o Ollama:\n"
        "  curl -fsSL https://ollama.com/install.sh | sh\n"
        "Depois inicie: ollama serve"
    )


@dataclass
class BootstrapReport:
    """Resultado da verificacao de ambiente."""

    ollama_available: bool
    ollama_error: str | None = None
    missing_ggufs: list[str] = field(default_factory=list)
    registered: list[str] = field(default_factory=list)
    model_count: int = 0
    registration_errors: list[str] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        return (
            self.ollama_available
            and not self.missing_ggufs
            and not self.registration_errors
            and self.model_count > 0
        )

    def summary(self) -> str:
        if self.ready:
            return f"Ambiente pronto. {self.model_count} modelo(s) registrado(s)."

        lines: list[str] = []
        if not self.ollama_available:
            lines.append(self.ollama_error or "Ollama indisponivel.")
            lines.append(install_hint())
        for path in self.missing_ggufs:
            lines.append(f"Arquivo GGUF nao encontrado: {path}")
        for err in self.registration_errors:
            lines.append(err)
        if self.model_count == 0 and self.ollama_available:
            lines.append("Nenhum modelo declarado em models.yaml.")
        return "\n".join(lines)

    def to_dict(self) -> dict:
        return {
            "ready": self.ready,
            "ollama_available": self.ollama_available,
            "missing_ggufs": self.missing_ggufs,
            "registered": self.registered,
            "model_count": self.model_count,
            "summary": self.summary(),
        }


async def check_environment(config: AppConfig, runtime) -> BootstrapReport:
    """Confere Ollama, valida os GGUFs e registra os modelos disponiveis."""
    report = BootstrapReport(ollama_available=True, model_count=len(config.models))

    try:
        await runtime.health_check()
    except OllamaUnavailable as exc:
        report.ollama_available = False
        report.ollama_error = str(exc)
        return report

    for spec in config.models:
        if not Path(spec.gguf_path).exists():
            report.missing_ggufs.append(spec.gguf_path)
            continue
        try:
            await runtime.ensure_model(spec, config.params)
            report.registered.append(spec.ollama_name)
        except OllamaUnavailable as exc:
            report.registration_errors.append(str(exc))

    return report
