"""Rubrica declarativa, versionada por hash.

Antes, o texto era uma constante no codigo e a versao um numero mantido a mao.
Quem editava a redacao e esquecia de incrementar fazia o cache devolver
julgamentos de uma rubrica que nao existe mais — e o relatorio afirmava uma
comparacao que nunca aconteceu. O hash sobre o conteudo fecha isso por
construcao: mudou qualquer caractere, mudou a chave.

**A rubrica padrao daqui e neutra de dominio.** Rubrica de imobiliaria, de
suporte tecnico ou de qualquer outro estudo vive no PERFIL, nao no nucleo
(spec §3). O que o nucleo garante e a forma; o conteudo e do estudo.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml

#: Instrucoes que valem para qualquer dominio. Um perfil sobrescreve.
#:
#: As tres regras nao sao estilo: cada uma fecha um vies medido na literatura.
#: "julgue apenas os criterios" contra o juiz premiar o que nao foi pedido;
#: "nao premie mais longa" contra vies de verbosidade; "empate e legitimo"
#: contra o juiz inventar diferenca onde nao ha, que e o modo de falha mais
#: comum quando se forca uma escolha binaria.
DEFAULT_INSTRUCTIONS = """\
Voce compara duas respostas a uma mesma entrada. As respostas vem de dois \
modelos de linguagem; a diferenca entre eles e o objeto do estudo.

Julgue APENAS o que foi pedido nos criterios. Nao premie resposta mais longa, \
mais formatada ou mais entusiasmada — nenhuma dessas coisas e qualidade aqui.

Para cada criterio, atribua uma nota inteira a cada resposta:
  0 = falha clara
  1 = aceitavel
  2 = bom

Depois declare o vencedor. "empate" e uma resposta legitima e esperada: as duas \
respostas podem ser equivalentes, e forcar um vencedor inventaria diferenca \
onde nao ha. Se as respostas forem identicas ou quase, o vencedor E "empate".

Sua justificativa deve ter no maximo duas frases e apontar a diferenca concreta \
que decidiu — nao repetir os criterios.\
"""


@dataclass(frozen=True)
class Rubric:
    """O que o juiz recebe como instrucao, com identidade verificavel."""

    id: str
    version: str
    instructions: str
    criteria: list[str] = field(default_factory=list)
    scale_max: int = 2

    def __post_init__(self) -> None:
        if not self.criteria:
            raise ValueError(
                "A rubric needs at least one criterion. With none, the judge "
                "returns a diffuse preference, and the swap, the jury and the "
                "agreement all start measuring noise precisely."
            )
        if self.scale_max < 2:
            raise ValueError(
                f"scale_max must be >= 2, got {self.scale_max}. A binary scale "
                "does not tell 'acceptable' from 'good'."
            )
        if not self.instructions.strip():
            raise ValueError("Rubric with no instructions.")

    @property
    def sha256(self) -> str:
        """Identidade do conteudo.

        `criteria` entra como LISTA, nao conjunto: a ordem dos criterios chega
        ao prompt e influencia o julgamento, entao reordenar e uma rubrica
        diferente.
        """
        bruto = json.dumps(
            {
                "id": self.id,
                "version": self.version,
                "instructions": self.instructions,
                "criteria": list(self.criteria),
                "scale_max": self.scale_max,
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(bruto.encode("utf-8")).hexdigest()

    def render_criteria(self) -> str:
        return "\n".join(f"- {c}" for c in self.criteria)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "version": self.version,
            "instructions": self.instructions,
            "criteria": list(self.criteria),
            "scale_max": self.scale_max,
            "sha256": self.sha256,
        }


def load_rubric(path: Path) -> Rubric:
    """Carrega a rubrica de um YAML de perfil."""
    caminho = Path(path)
    if not caminho.exists():
        raise FileNotFoundError(
            f"Rubric not found: {caminho}\n"
            "A profile needs a rubrica.yaml with id, version, instructions and "
            "criteria."
        )
    bruto = yaml.safe_load(caminho.read_text(encoding="utf-8")) or {}
    return Rubric(
        id=bruto["id"],
        version=str(bruto["version"]),
        instructions=bruto.get("instructions") or DEFAULT_INSTRUCTIONS,
        criteria=list(bruto.get("criteria") or []),
        scale_max=int(bruto.get("scale_max", 2)),
    )


#: Rubrica de partida, neutra de dominio. Serve de exemplo e de fallback.
DEFAULT_RUBRIC = Rubric(
    id="generico",
    version="1",
    instructions=DEFAULT_INSTRUCTIONS,
    criteria=[
        "responde ao que foi perguntado",
        "correcao factual do que afirma",
        "clareza para quem le",
    ],
)
