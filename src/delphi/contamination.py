"""Contaminacao treino x avaliacao.

O modelo com data augmentation foi treinado sobre conversas do mesmo corpus
de onde saem os casos. Se um caso de teste estiver no treino, esse modelo tem
vantagem indevida — e o efeito aparece na direcao do resultado esperado.

E por isso que este modulo recusa em vez de assumir: toda ausencia de
informacao aqui (caso sem cluster, lista de treino vazia) seria resolvida por
um default que empurra o resultado para o lado favoravel.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from delphi.run.schema import CaseRecord

#: Tamanho do shingle em caracteres. Cinco captura variacao de palavra sem
#: casar frases genericas curtas.
SHINGLE_SIZE = 5


class MissingProvenance(ValueError):
    """Falta informacao para decidir se um caso esta contaminado."""


@dataclass(frozen=True)
class ContaminationReport:
    """O que foi excluido e por que. Vai inteiro para o manifesto."""

    excluded_by_id: list[str] = field(default_factory=list)
    excluded_by_similarity: list[dict] = field(default_factory=list)
    threshold: float = 0.0
    kept: int = 0
    checked_against: int = 0

    def to_dict(self) -> dict:
        return {
            "excluded_by_id": self.excluded_by_id,
            "excluded_by_similarity": self.excluded_by_similarity,
            "threshold": self.threshold,
            "kept": self.kept,
            "checked_against": self.checked_against,
        }


def exclude_by_training_ids(
    cases: list[CaseRecord], training_ids: set[str]
) -> tuple[list[CaseRecord], list[str]]:
    """Remove casos cuja conversa de origem entrou em algum treino.

    Devolve `(mantidos, ids_removidos)`.
    """
    if not training_ids:
        raise MissingProvenance(
            "Empty list of training conversations. Almost always this means the "
            "list was never loaded — and a run that declares itself clean without "
            "having checked anything is worse than no run at all (spec R2)."
        )

    sem_cluster = [c.id for c in cases if not c.cluster_id]
    if sem_cluster:
        raise MissingProvenance(
            "Cases with no cluster_id; contamination cannot be checked: "
            + ", ".join(sem_cluster)
        )

    mantidos = [c for c in cases if c.cluster_id not in training_ids]
    removidos = [c.id for c in cases if c.cluster_id in training_ids]
    return mantidos, removidos


def _normalize(text: str) -> str:
    """Tira acento, caixa e espaco repetido.

    Uma variante que muda so pontuacao ou capitalizacao continua sendo a mesma
    conversa — e augmentation produz exatamente esse tipo de variante.
    """
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", text)
        if unicodedata.category(c) != "Mn"
    )
    return " ".join(re.sub(r"[^\w\s]", " ", sem_acento.lower()).split())


def shingles(text: str, n: int = SHINGLE_SIZE) -> set[str]:
    """Conjunto de n-gramas de caractere do texto normalizado."""
    limpo = _normalize(text)
    if len(limpo) <= n:
        return {limpo} if limpo else set()
    return {limpo[i : i + n] for i in range(len(limpo) - n + 1)}


def jaccard(a: set[str], b: set[str]) -> float:
    uniao = a | b
    if not uniao:
        return 0.0
    return len(a & b) / len(uniao)


def exclude_by_similarity(
    cases: list[CaseRecord],
    corpus: list[tuple[str, str]],
    threshold: float = 0.8,
) -> tuple[list[CaseRecord], list[dict]]:
    """Remove casos quase-duplicados de algo no corpus de treino.

    `corpus` e uma lista de `(id, texto)`. Devolve `(mantidos, removidos)`,
    cada removido com o par que o condenou e o score.

    **Por que isto existe alem da exclusao por id:** data augmentation GERA
    variantes, e uma variante tem id novo com conteudo derivado. Checar so id
    deixaria passar exatamente o que o augmentation produziu (spec §9.2).

    Jaccard sobre n-gramas em vez de MinHash: com centenas de casos contra
    milhares de conversas o custo e segundos, e MinHash acrescentaria
    aproximacao e parametros para calibrar sem ganho pratico. Se o corpus
    crescer uma ordem de grandeza, e aqui que se troca.
    """
    if not corpus:
        raise MissingProvenance(
            "Empty training corpus. Without it the near-duplicate check does "
            "not run, and the run cannot declare itself clean (spec R2)."
        )

    corpus_shingles = [(cid, shingles(texto)) for cid, texto in corpus]

    mantidos: list[CaseRecord] = []
    removidos: list[dict] = []

    for case in cases:
        do_caso = shingles(case.message)
        melhor_id, melhor_score = None, 0.0
        for cid, do_corpus in corpus_shingles:
            score = jaccard(do_caso, do_corpus)
            if score > melhor_score:
                melhor_id, melhor_score = cid, score

        if melhor_score >= threshold:
            removidos.append(
                {"case_id": case.id, "corpus_id": melhor_id,
                 "score": round(melhor_score, 4)}
            )
        else:
            mantidos.append(case)

    return mantidos, removidos
