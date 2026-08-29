"""Rotas de busca no Hugging Face.

Somente leitura, e **nada daqui baixa nada**: quem baixa e
`POST /api/setup/pull`, que ja existia e ja transmite progresso. Estas rotas so
descobrem o NOME que aquela rota vai receber.

A separacao vale escrever porque a alternativa e tentadora: uma rota
`/api/hub/pull` que faz busca e download junto. Ela duplicaria o streaming, a
retomada e o tratamento de erro do Ollama — tudo o que `setup_api` ja resolveu.
"""

from __future__ import annotations

import httpx
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from . import hub


class RepositorioSaida(BaseModel):
    id: str
    downloads: int
    gated: bool


class QuantizacaoSaida(BaseModel):
    arquivo: str
    rotulo: str
    #: O nome pronto para `POST /api/setup/pull`. A tela nao monta string: a
    #: regra `hf.co/{repo}:{quant}` mora num lugar so, com teste.
    pull: str


class ArquivosSaida(BaseModel):
    repo: str
    gated: bool
    quants: list[QuantizacaoSaida]


def create_hub_router() -> APIRouter:
    router = APIRouter(prefix="/api/hub")

    def _ou_502(exc: httpx.HTTPError) -> HTTPException:
        # 502 e nao 500: o Hugging Face fora do ar nao e o Delphi quebrado, e
        # 500 manda a pessoa reiniciar o servidor e olhar log local quando o
        # problema esta na rede.
        return HTTPException(502, f"Hugging Face indisponivel: {exc}")

    @router.get("/search")
    def buscar(
        q: str = Query(default=""),
        author: str | None = Query(default=None),
    ) -> list[RepositorioSaida]:
        """Repositorios com GGUF. Ordenados por download — ver a nota em `hub`."""
        try:
            achados = hub.buscar(q, autor=author)
        except httpx.HTTPError as exc:
            raise _ou_502(exc)
        return [RepositorioSaida(**vars(r)) for r in achados]

    @router.get("/files")
    def arquivos(repo: str = Query(min_length=3)) -> ArquivosSaida:
        """As quantizacoes de um repositorio, da menor para a maior."""
        try:
            quants, gated = hub.arquivos(repo)
        except httpx.HTTPError as exc:
            raise _ou_502(exc)

        return ArquivosSaida(
            repo=repo,
            gated=gated,
            quants=[
                QuantizacaoSaida(
                    arquivo=q.arquivo,
                    rotulo=q.rotulo,
                    pull=hub.nome_do_pull(repo, q.rotulo),
                )
                for q in quants
            ],
        )

    return router
