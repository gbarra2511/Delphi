"""Rotas de leitura do artefato de run.

A regra que governa este modulo e a mesma que governa o layout do run: **a raiz
e publicavel, `data/` nao e** (spec 1 §4.2). Aqui isso vira uma restricao de
API — as rotas servem `manifest.json` e `report.json` inteiros, e de `data/`
servem apenas CONTAGENS. Nenhuma rota devolve texto de caso, texto gerado ou
anotacao humana.

Nao e paranoia deslocada: esta API sobe junto com a arena, e uma rota que
devolvesse `samples.jsonl` transformaria "publicar e copiar a raiz" numa
promessa que o servidor quebra. Contagem nao e conteudo; e o que permite a tela
dizer "8 casos, 48 amostras, 24 vereditos" sem vazar uma linha do dataset.

Somente leitura, de proposito. Rodar um estagio e trabalho de CLI, que e onde
mora a proveniencia (git sha, dirty, plataforma) — disparar uma geracao por
botao produziria um run cuja origem ninguem consegue reconstruir.
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException

from delphi.run.schema import RunManifest
from delphi.run.store import (
    ANNOTATIONS_FILE,
    CASES_FILE,
    DECISIONS_FILE,
    REPORT_FILE,
    SAMPLES_FILE,
    VERDICTS_FILE,
    RunStore,
)

from .run_lookup import abrir_run

#: A curva de deferral, gravada por `delphi route`. Fica na RAIZ, ao lado do
#: relatorio, porque e publicavel pelo mesmo motivo: numeros agregados, sem uma
#: linha do dataset dentro.
DEFERRAL_FILE = "deferral.json"

#: O que a tela mostra como "tamanho do run". Chave -> arquivo em `data/`.
_COUNTED = {
    "cases": CASES_FILE,
    "samples": SAMPLES_FILE,
    "verdicts": VERDICTS_FILE,
    "annotations": ANNOTATIONS_FILE,
    "decisions": DECISIONS_FILE,
}


def _count_lines(path: Path) -> int:
    """Linhas nao vazias de um JSONL. Ausente conta zero, nao erro."""
    if not path.exists():
        return 0
    with path.open(encoding="utf-8") as f:
        return sum(1 for linha in f if linha.strip())


def _counts(store: RunStore) -> dict[str, int]:
    return {chave: _count_lines(store.data_dir / arquivo) for chave, arquivo in _COUNTED.items()}


def _stage(counts: dict[str, int], has_report: bool) -> str:
    """Ate onde este run chegou no pipeline.

    Derivado do que existe em disco, e nao de um campo de estado gravado: um
    run interrompido no meio do julgamento nao tem como registrar que parou, e
    um campo mentiria justamente no caso em que a informacao importa.
    """
    if has_report:
        return "analyzed"
    if counts["verdicts"]:
        return "judged"
    if counts["samples"]:
        return "generated"
    return "frozen"


def _summary(store: RunStore, manifest: RunManifest) -> dict:
    counts = _counts(store)
    caminho_relatorio = store.root / REPORT_FILE
    has_report = caminho_relatorio.exists()
    decision_verdict = None
    if has_report:
        try:
            decision_verdict = (
                json.loads(caminho_relatorio.read_text(encoding="utf-8"))
                .get("decision", {})
                .get("verdict")
            )
        except (OSError, json.JSONDecodeError, AttributeError):
            # O detalhe explicara o relatorio ilegivel; a lista apenas se recusa
            # a promove-lo como publicavel.
            decision_verdict = None
    return {
        "run_id": manifest.run_id,
        "created_at": manifest.created_at,
        "finished_at": manifest.finished_at,
        "quick": manifest.quick,
        "git_sha": manifest.git_sha,
        "git_dirty": manifest.git_dirty,
        "using_gpu": (manifest.acceleration or {}).get("using_gpu"),
        "contamination_checked": int(
            (manifest.contamination or {}).get("checked_against", 0) or 0
        ) > 0,
        "models": [
            {"key": m.key, "label": m.label, "quantization": m.quantization}
            for m in manifest.models
        ],
        "rubric_id": manifest.rubric_id,
        "jurors": len(manifest.jurors),
        "counts": counts,
        "has_report": has_report,
        "decision_verdict": decision_verdict,
        # O roteamento e um eixo independente do pipeline principal: um run
        # pode ter relatorio e nao ter curva, e vice-versa. Por isso ele nao
        # entra em `stage`.
        "has_deferral": (store.root / DEFERRAL_FILE).exists(),
        "stage": _stage(counts, has_report),
    }


def create_runs_router(runs_dir: Path) -> APIRouter:
    router = APIRouter(prefix="/api/runs")

    def _store(run_id: str) -> RunStore:
        # As duas guardas — travessia de caminho e nome longo demais — moram em
        # `run_lookup`. Estavam aqui, e a copia em `annotation_api` levou so uma
        # das duas: ver a nota do modulo.
        return abrir_run(runs_dir, run_id)

    @router.get("")
    def listar() -> list[dict]:
        """Todos os runs legiveis, do mais recente para o mais antigo.

        Diretorio ilegivel e PULADO em vez de derrubar a listagem: um run
        interrompido no meio da escrita do manifesto e comum, e ele nao pode
        esconder os outros nove que estao inteiros.
        """
        raiz = Path(runs_dir)
        if not raiz.is_dir():
            return []

        saida = []
        for caminho in sorted((p for p in raiz.iterdir() if p.is_dir()), reverse=True):
            try:
                store = RunStore.open(caminho)
                saida.append(_summary(store, store.read_manifest()))
            except (FileNotFoundError, OSError, KeyError, json.JSONDecodeError):
                continue
        return saida

    @router.get("/{run_id}/deferral")
    def deferral(run_id: str) -> dict:
        """A curva de deferral, se `delphi route` ja rodou.

        Rota propria em vez de um campo no detalhe: a curva tem varias
        politicas com dezenas de pontos cada, e a lista de rodadas pediria tudo
        isso para desenhar um cartao.
        """
        store = _store(run_id)
        caminho = store.root / DEFERRAL_FILE
        if not caminho.exists():
            raise HTTPException(
                404,
                # Em INGLES, como o resto das mensagens que a tela mostra crua.
                # Esta aparecia em portugues numa tela em ingles — o mesmo
                # defeito que os avisos de aceleracao tinham.
                f"Run '{run_id}' has no deferral curve yet. Produce it with "
                f"`delphi route --run runs/{run_id} --profile <profile>`.",
            )
        try:
            return json.loads(caminho.read_text(encoding="utf-8"))
        except json.JSONDecodeError as erro:
            raise HTTPException(422, f"Curva de '{run_id}' ilegivel: {erro}") from erro

    @router.get("/{run_id}")
    def detalhe(run_id: str) -> dict:
        """Manifesto e relatorio — os dois arquivos publicaveis, inteiros.

        `report` vem `null` quando a analise ainda nao rodou, e a tela precisa
        distinguir isso de "rodou e nao achou nada": um run julgado sem
        analise nao e um run sem efeito.
        """
        store = _store(run_id)
        try:
            manifesto = store.read_manifest()
        except (FileNotFoundError, KeyError, json.JSONDecodeError) as erro:
            raise HTTPException(422, f"Manifesto de '{run_id}' ilegivel: {erro}") from erro

        caminho_relatorio = store.root / REPORT_FILE
        relatorio = None
        if caminho_relatorio.exists():
            try:
                relatorio = json.loads(caminho_relatorio.read_text(encoding="utf-8"))
            except json.JSONDecodeError as erro:
                raise HTTPException(422, f"Relatorio de '{run_id}' ilegivel: {erro}") from erro

        return {
            "summary": _summary(store, manifesto),
            "manifest": manifesto.to_dict(),
            "report": relatorio,
        }

    return router
