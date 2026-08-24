"""Pre-registro do plano de analise, e o log de toda execucao.

Este modulo existe por causa de uma propriedade do desenho, nao apesar dela.
Separar os tres estagios tornou a reanalise **gratuita**: recomputar um corte
custa segundos e zero dolares, sem GPU e sem API. Essa e a virtude central da
arquitetura — e e exatamente o que convida a testar ate achar.

Duas mitigacoes, ambas baratas (spec §8.6):

1. O plano de analise e commitado ANTES da bateria completa, e seu hash entra
   no relatorio. Desfecho primario, exclusoes e tratamento de empate ficam
   decididos antes de alguem ver o resultado.
2. Toda execucao de analise fica registrada no run. Se dez cortes foram
   rodados, os dez estao la. Nao e policiamento: e o que permite afirmar que o
   numero reportado nao foi escolhido entre muitos.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ANALYSES_FILE = "analyses.jsonl"

#: Como um empate entra na conta. Fixado antes de ver o resultado porque a
#: escolha muda o numero e a tentacao de escolher depois e real.
TIE_HANDLING = ("excluir", "meio-ponto", "categoria-propria")


class PreregistrationMissing(RuntimeError):
    """Tentativa de produzir relatorio sem plano de analise registrado."""


@dataclass(frozen=True)
class Preregistration:
    """O que foi decidido antes de olhar o resultado."""

    #: O UNICO desfecho primario. Um so dispensa correcao para comparacoes
    #: multiplas e e mais honesto que corrigir depois (spec §8.6).
    primary_endpoint: str
    tie_handling: str
    #: Criterios de exclusao, em texto — servem ao leitor, nao ao codigo.
    exclusions: list[str] = field(default_factory=list)
    #: Desfechos secundarios, todos marcados exploratorios no relatorio.
    secondary_endpoints: list[str] = field(default_factory=list)
    #: Declaracao explicita de que resultado nulo e aceitavel. Remove a pressao
    #: que produz analise torturada, e com dois modelos da mesma base e um
    #: desfecho perfeitamente plausivel.
    null_result_acceptable: bool = True
    notes: str = ""

    def __post_init__(self) -> None:
        if not self.primary_endpoint.strip():
            raise ValueError("Pre-registro precisa de um desfecho primario.")
        if self.tie_handling not in TIE_HANDLING:
            raise ValueError(
                f"tie_handling deve ser um de {TIE_HANDLING}, veio {self.tie_handling!r}"
            )

    @property
    def sha256(self) -> str:
        bruto = json.dumps(self.to_dict(include_hash=False), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(bruto.encode("utf-8")).hexdigest()

    def to_dict(self, include_hash: bool = True) -> dict:
        d = {
            "primary_endpoint": self.primary_endpoint,
            "tie_handling": self.tie_handling,
            "exclusions": list(self.exclusions),
            "secondary_endpoints": list(self.secondary_endpoints),
            "null_result_acceptable": self.null_result_acceptable,
            "notes": self.notes,
        }
        if include_hash:
            d["sha256"] = self.sha256
        return d


def load_preregistration(path: Path) -> Preregistration:
    caminho = Path(path)
    if not caminho.exists():
        raise PreregistrationMissing(
            f"Plano de analise nao encontrado: {caminho}\n"
            "O relatorio nao e gerado sem ele. Escreva o arquivo, commite ANTES "
            "de rodar a bateria completa, e so entao gere o relatorio (spec §8.6)."
        )
    bruto = yaml.safe_load(caminho.read_text(encoding="utf-8")) or {}
    return Preregistration(
        primary_endpoint=bruto.get("primary_endpoint", ""),
        tie_handling=bruto.get("tie_handling", "categoria-propria"),
        exclusions=list(bruto.get("exclusions") or []),
        secondary_endpoints=list(bruto.get("secondary_endpoints") or []),
        null_result_acceptable=bool(bruto.get("null_result_acceptable", True)),
        notes=bruto.get("notes", ""),
    )


def log_analysis(store, prereg_sha: str, params: dict, *, timestamp: str) -> None:
    """Registra uma execucao de analise dentro do run.

    `timestamp` e injetado em vez de lido do relogio para que o teste seja
    deterministico — e para que uma reanalise de dados antigos possa carimbar
    a data que faz sentido.
    """
    caminho = store.data_dir / ANALYSES_FILE
    caminho.parent.mkdir(parents=True, exist_ok=True)
    registro = {"timestamp": timestamp, "preregistration_sha256": prereg_sha, "params": params}
    with caminho.open("a", encoding="utf-8") as f:
        f.write(json.dumps(registro, ensure_ascii=False) + "\n")


def read_analyses(store) -> list[dict]:
    """Todas as execucoes, inclusive as descartadas."""
    caminho = store.data_dir / ANALYSES_FILE
    if not caminho.exists():
        return []
    return [json.loads(l) for l in caminho.read_text(encoding="utf-8").splitlines() if l.strip()]
