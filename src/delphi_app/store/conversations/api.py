"""As rotas de conversa. Router proprio, pela razao de sempre neste projeto.

O que importa aqui e o mapeamento de FALHA, e ele e o mesmo em toda rota:

- store indisponivel -> **503** com o estado e o que fazer. Nao 500: nao houve
  erro, houve capability desligada, e a diferenca decide se a tela manda a pessoa
  configurar o banco ou abrir um issue.
- `obter` devolvendo `None` -> **404**. Ausencia e resposta.
- `KeyError` do store -> **404**. E o contrato: o store levanta, a rota traduz.
- `ValueError` do store -> **422**. Id hostil ou `kind` invalido sao entrada
  malformada, nao ausencia.

A rota nunca decide regra de dominio. Titulo em branco limpar em vez de guardar
vazio, arquivar ser soft, cursor ser estritamente menor — tudo isso vive no
store, verificado nos dois backends. Duplicar aqui criaria uma segunda verdade
que divergiria no dia em que uma das duas mudasse.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from delphi_app.store.cursor import montar as montar_cursor

__all__ = ["create_conversations_router"]

#: Teto do `limit`. Sem ele, `?limit=1000000` no backend em disco leria todos os
#: `meta.json` do universo para montar uma resposta que ninguem pediu.
LIMITE_MAXIMO = 200


class NovaConversa(BaseModel):
    kind: str = Field(pattern="^(arena|relay)$")
    profile: str | None = None


class Renomeacao(BaseModel):
    #: `None` e `""` sao ambos validos e significam a mesma coisa: limpar. Quem
    #: decide isso e o store, e a rota so repassa.
    title: str | None = None


def create_conversations_router(store_runtime) -> APIRouter:
    """`store_runtime` precisa de `.conversations()` e `.status`.

    Recebe o runtime e nao o store porque a resposta de indisponibilidade tem de
    dizer POR QUE — e a razao mora no `status`, nao no store que nao existe.
    """
    router = APIRouter(prefix="/api/conversations", tags=["conversations"])

    def store():
        atual = store_runtime.conversations() if store_runtime else None
        if atual is None:
            estado = store_runtime.status.state if store_runtime else "disabled"
            razao = store_runtime.status.reason if store_runtime else None
            raise HTTPException(
                status_code=503,
                detail={
                    "state": estado,
                    "reason": razao,
                    "hint": (
                        "Storage is unavailable. Check the Storage screen, or run "
                        "`delphi db status`."
                    ),
                },
            )
        return atual

    def _como_dict(conversa) -> dict:
        return {
            "id": conversa.id,
            "kind": conversa.kind,
            "created_at": conversa.created_at,
            "updated_at": conversa.updated_at,
            "title": conversa.title,
            "profile": conversa.profile,
            "archived_at": conversa.archived_at,
            "turns": conversa.turns,
        }

    @router.get("")
    async def listar(
        kind: str | None = Query(default=None, pattern="^(arena|relay)$"),
        include_archived: bool = False,
        limit: int = Query(default=50, ge=1, le=LIMITE_MAXIMO),
        since: str | None = None,
    ) -> dict:
        try:
            achadas = await store().listar(
                kind=kind,
                incluir_arquivadas=include_archived,
                limite=limit,
                desde=since,
            )
        except ValueError as exc:
            # `since` malformado. 422 e nao 500: e entrada do cliente.
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        # `next_cursor` explicito e OPACO. A tela nao deveria saber que ele
        # carrega instante e id — foi exatamente por presumir que era so o
        # instante que a primeira versao perdia itens que compartilhavam o
        # segundo do cursor.
        proximo = (
            montar_cursor(achadas[-1].updated_at, achadas[-1].id)
            if len(achadas) == limit
            else None
        )
        return {
            "conversations": [_como_dict(c) for c in achadas],
            "next_cursor": proximo,
        }

    @router.post("", status_code=201)
    async def criar(envio: NovaConversa) -> dict:
        return _como_dict(
            await store().criar(envio.kind, profile=envio.profile)
        )

    @router.get("/{conversa_id}")
    async def obter(conversa_id: str) -> dict:
        conversa = await store().obter(conversa_id)
        if conversa is None:
            raise HTTPException(status_code=404, detail="Conversation not found.")
        return _como_dict(conversa)

    @router.patch("/{conversa_id}")
    async def renomear(conversa_id: str, envio: Renomeacao) -> dict:
        alvo = store()
        try:
            await alvo.renomear(conversa_id, envio.title)
        except KeyError:
            raise HTTPException(
                status_code=404, detail="Conversation not found."
            ) from None
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return _como_dict(await alvo.obter(conversa_id))

    @router.post("/{conversa_id}/archive")
    async def arquivar(conversa_id: str) -> dict:
        alvo = store()
        try:
            await alvo.arquivar(conversa_id)
        except KeyError:
            raise HTTPException(
                status_code=404, detail="Conversation not found."
            ) from None
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return _como_dict(await alvo.obter(conversa_id))

    @router.post("/{conversa_id}/unarchive")
    async def desarquivar(conversa_id: str) -> dict:
        alvo = store()
        try:
            await alvo.desarquivar(conversa_id)
        except KeyError:
            raise HTTPException(
                status_code=404, detail="Conversation not found."
            ) from None
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return _como_dict(await alvo.obter(conversa_id))

    @router.delete("/{conversa_id}", status_code=204)
    async def apagar(conversa_id: str) -> None:
        """Verbo SEPARADO de arquivar.

        Uma conversa que originou um caso da bateria nao pode desaparecer por
        engano, e por isso a tela pede confirmacao antes de chamar isto.
        """
        try:
            await store().apagar(conversa_id)
        except KeyError:
            raise HTTPException(
                status_code=404, detail="Conversation not found."
            ) from None
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @router.get("/{conversa_id}/turns")
    async def turnos(conversa_id: str) -> dict:
        try:
            achados = await store().turnos(conversa_id)
        except KeyError:
            raise HTTPException(
                status_code=404, detail="Conversation not found."
            ) from None
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        return {
            "turns": [
                {
                    "ordinal": t.ordinal,
                    "created_at": t.created_at,
                    "question": t.question,
                    "route": t.route,
                    "delivered_by": t.delivered_by,
                    "seed": t.seed,
                    "answers": [
                        {
                            "role": a.role,
                            "model": a.model,
                            "text": a.text,
                            "timings": a.timings,
                            "error": a.error,
                            "tool_calls": a.tool_calls,
                            "assets": a.assets,
                        }
                        for a in t.answers
                    ],
                }
                for t in achados
            ]
        }

    return router
