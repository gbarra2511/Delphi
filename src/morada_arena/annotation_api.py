"""Rotas da tela de anotacao.

Modulo proprio, e nao mais um bloco em `api.py`, por uma razao especifica: a
propriedade que importa aqui e o que a resposta NAO carrega. Concentrar isso
num arquivo pequeno torna a garantia auditavel de relance — e ela e testada em
`tests/test_api_annotation.py`.

Tres coisas nunca chegam a tela, e cada uma contaminaria o rotulo de um jeito:

- **qual modelo produziu qual resposta** — preferencia previa
- **o veredito do juiz** — ancoragem; o kappa passaria a medir concordancia
  induzida em vez de concordancia genuina
- **se aquele par e reteste** — memoria deliberada em vez de confiabilidade
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from delphi.annotation import (
    CONFIDENCE_LEVELS,
    WINNERS,
    Annotation,
    build_assignments,
    unswap_winner,
)
from delphi.run.store import RunStore
from delphi.stages.judge import pair_samples


class AnnotationSubmission(BaseModel):
    """O que a tela devolve. `winner` esta no espaco da TELA, nao dos modelos."""

    assignment_id: str
    #: `first` ou `second` — a pessoa nao sabe que existe "modelo a".
    winner: str = Field(description='"first", "second" ou "empate"')
    scores: dict = Field(default_factory=dict)
    confidence: str = "media"
    note: str | None = None


#: Traducao do vocabulario da tela para o do juiz. A tela fala em posicao
#: porque e o que a pessoa ve; o resto do sistema fala em modelo.
_SCREEN_TO_SEAT = {"first": "a", "second": "b", "empate": "empate"}


def create_annotation_router(
    runs_dir: Path,
    *,
    annotators: list[str],
    retest_fraction: float = 0.15,
    seed: int = 20260821,
) -> APIRouter:
    router = APIRouter(prefix="/api/annotate")

    def _store(run_id: str) -> RunStore:
        caminho = Path(runs_dir) / run_id
        if not caminho.is_dir():
            raise HTTPException(404, f"Run '{run_id}' nao encontrado.")
        return RunStore.open(caminho)

    def _fila(run_id: str) -> list:
        """Reconstroi a fila. Deterministica, entao nao precisa ser persistida."""
        store = _store(run_id)
        casos = {c.id: c for c in store.read_cases()}
        pares = pair_samples(store.read_samples(), ["a", "b"])
        return build_assignments(
            pares,
            annotators,
            retest_fraction=retest_fraction,
            seed=seed,
            message_of={cid: c.message for cid, c in casos.items()},
        )

    @router.get("/{run_id}/next")
    def proximo(run_id: str, annotator: str) -> dict:
        """O proximo par ainda nao anotado por esta pessoa."""
        if annotator not in annotators:
            raise HTTPException(400, f"Anotador desconhecido: {annotator}")

        store = _store(run_id)
        feitos = {
            (a.case_id, a.sample_index, a.is_retest)
            for a in store.read_annotations()
            if a.annotator == annotator
        }

        fila = [a for a in _fila(run_id) if a.annotator == annotator]
        pendentes = [
            a for a in fila if (a.case_id, a.sample_index, False) not in feitos
        ]

        if not pendentes:
            return {"done": True, "completed": len(feitos), "total": len(fila)}

        return {
            "done": False,
            "completed": len(feitos),
            "total": len(fila),
            "assignment": pendentes[0].to_screen(),
        }

    @router.post("/{run_id}/submit")
    def submeter(run_id: str, envio: AnnotationSubmission) -> dict:
        store = _store(run_id)

        alvo = next(
            (a for a in _fila(run_id) if a.assignment_id == envio.assignment_id), None
        )
        if alvo is None:
            raise HTTPException(404, f"Atribuicao '{envio.assignment_id}' nao existe.")

        assento = _SCREEN_TO_SEAT.get(envio.winner)
        if assento is None:
            raise HTTPException(
                400, f'winner deve ser "first", "second" ou "empate", veio {envio.winner!r}'
            )
        if envio.confidence not in CONFIDENCE_LEVELS:
            raise HTTPException(
                400, f"confidence deve ser um de {CONFIDENCE_LEVELS}"
            )

        # Duas traducoes, nesta ordem: tela -> assento, assento -> modelo.
        vencedor = unswap_winner(assento, alvo.presented_order)
        if vencedor not in WINNERS:  # defesa; unswap so devolve valores validos
            raise HTTPException(500, f"Veredito invalido apos traducao: {vencedor}")

        store.append_annotation(
            Annotation(
                case_id=alvo.case_id,
                sample_index=alvo.sample_index,
                annotator=alvo.annotator,
                winner=vencedor,
                scores=envio.scores,
                confidence=envio.confidence,
                presented_order=alvo.presented_order,
                is_retest=False,
                note=envio.note,
            )
        )
        return {"ok": True}

    @router.get("/{run_id}/progress")
    def progresso(run_id: str) -> dict:
        """Contagem por anotador. NAO revela quais itens sao reteste."""
        store = _store(run_id)
        anotacoes = store.read_annotations()
        fila = _fila(run_id)
        return {
            "annotators": [
                {
                    "annotator": quem,
                    "completed": sum(1 for a in anotacoes if a.annotator == quem),
                    "total": sum(1 for a in fila if a.annotator == quem),
                }
                for quem in annotators
            ]
        }

    return router
