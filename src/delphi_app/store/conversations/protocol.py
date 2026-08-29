"""O contrato do store de conversas, estrutural.

`Protocol` e nao classe base abstrata pela mesma razao do resto deste codigo
(`RoutingPolicy`, `GeneratorLike`): quem implementa nao precisa herdar, e o
teste pode passar um duplo sem arrastar a hierarquia.

**O motor nao aparece em nenhuma assinatura**, e e isso que mantem a tela
independente da consulta. Duas implementacoes atendem este contrato — Postgres e
disco —, e a suite parametrizada afirma cada propriedade uma vez e a verifica
duas. Sem essa suite as duas divergiriam, que e a critica classica ao padrao
repositorio: a interface colapsa para a intersecao das capacidades, e o que so
um lado sabe fazer volta a vazar para o chamador.

O que este contrato deliberadamente NAO oferece: consulta arbitraria, junção, e
"quais respostas mostraram esta imagem". A ultima e respondivel em Postgres e
nao em disco; expo-la aqui seria prometer o que um backend nao cumpre.
"""

from __future__ import annotations

from typing import Protocol

from delphi_app.store.conversations.models import Conversa, TurnoGravado

__all__ = ["ConversationStore"]


class ConversationStore(Protocol):
    async def criar(
        self, kind: str, *, profile: str | None = None, agora: str | None = None
    ) -> Conversa: ...

    async def obter(self, conversa_id: str) -> Conversa | None:
        """`None` e nao excecao: "nao existe" e resposta, nao falha.

        O endpoint traduz para 404. Levantar aqui obrigaria todo chamador a
        embrulhar em `try/except` para descobrir uma ausencia normal.
        """
        ...

    async def listar(
        self,
        *,
        kind: str | None = None,
        incluir_arquivadas: bool = False,
        limite: int = 50,
        desde: str | None = None,
    ) -> list[Conversa]:
        """Mais recentemente ATUALIZADA primeiro, paginada por cursor.

        Por atualizacao e nao por criacao: a conversa que se retoma e a que se
        mexeu por ultimo, e ordenar por criacao enterraria uma conversa antiga
        que voltou a ser usada.

        Cursor e nao offset: offset repete e some com itens quando algo e
        inserido entre duas paginas — e nesta tela a insercao acontece
        justamente enquanto se rola, porque um turno novo atualiza a conversa.
        """
        ...

    async def renomear(
        self, conversa_id: str, titulo: str | None, *, agora: str | None = None
    ) -> None: ...

    async def arquivar(self, conversa_id: str, *, agora: str | None = None) -> None: ...

    async def desarquivar(
        self, conversa_id: str, *, agora: str | None = None
    ) -> None: ...

    async def apagar(self, conversa_id: str) -> None:
        """Verbo SEPARADO de arquivar, porque uma conversa que originou um caso
        da bateria nao pode desaparecer por engano."""
        ...

    async def gravar_turno(
        self,
        conversa_id: str,
        *,
        question: str,
        answers: list[dict],
        route: dict | None = None,
        delivered_by: str | None = None,
        seed: int | None = None,
        agora: str | None = None,
    ) -> int:
        """Grava um turno inteiro e devolve o `ordinal` dele.

        Tudo ou nada. Um turno pela metade desenha na tela um modelo que ignorou
        a mensagem — pior que turno ausente, porque parece dado.
        """
        ...

    async def turnos(self, conversa_id: str) -> list[TurnoGravado]: ...

    async def historico_entregue(self, conversa_id: str) -> list[dict]:
        """O historico como o modelo o ve: pergunta e a resposta ENTREGUE.

        Na Relay so uma das duas respostas foi entregue, e e ela que entra no
        contexto do turno seguinte. Devolver as duas mudaria o que o modelo leu
        e tornaria a conversa irreproduzivel.
        """
        ...
