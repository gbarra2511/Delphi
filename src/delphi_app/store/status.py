"""Os estados do armazenamento, e o relatorio sanitizado que sai deles.

Nao existe `disabled`. Ele seria mentira: sem `DELPHI_DATABASE_URL` o backend em
disco atende e a capability funciona. O estado se chama `filesystem` porque e
isso que ele e — modo suportado, nao degradacao.

A divisao que governa o resto: `filesystem` e `ready` SERVEM; os tres estados de
falha NAO servem, e nenhum deles cai para disco. Cair seria deixar metade do
historico em cada lugar e ninguem sabendo qual metade (`DB-BACK-002`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

__all__ = ["ESTADOS_QUE_SERVEM", "StoreState", "StoreStatus"]

StoreState = Literal[
    # URL ausente — backend em disco, tudo operante.
    "filesystem",
    # Caminho Postgres, em progresso ou pronto.
    "connecting",
    "migrating",
    "ready",
    # Postgres configurado e quebrado. A capability fica indisponivel.
    "unavailable",
    "migration_failed",
    "incompatible_schema",
]

#: Os dois estados em que ha um store para entregar. O resto e indisponibilidade
#: explicita, e `StoreRuntime.conversations()` devolve `None`.
ESTADOS_QUE_SERVEM: frozenset[str] = frozenset({"filesystem", "ready"})


@dataclass(frozen=True)
class StoreStatus:
    state: StoreState
    #: Acionavel e sanitizado. Nunca URL completa, senha, SQL com parametros,
    #: argumento de tool ou resultado de modelo.
    reason: str | None = None
    #: Versoes de migration. Sempre `None` em `filesystem`: disco nao tem
    #: schema, e nao ha equivalente a procurar.
    current_version: int | None = None
    latest_version: int | None = None

    @property
    def serve(self) -> bool:
        return self.state in ESTADOS_QUE_SERVEM

    @property
    def usa_postgres(self) -> bool:
        return self.state != "filesystem"

    def para_health(self) -> dict:
        """O bloco de `/api/health`.

        Nunca inclui host, usuario, senha, nome do banco nem a URL mascarada —
        nem sequer mascarada. `/api/health` e diagnostico de leitura ampla; quem
        precisa saber QUAL banco esta ligado e o operador, e ele le
        `/api/store`, que e a superficie dele.
        """
        return {
            "state": self.state,
            "reason": self.reason,
            "current_version": self.current_version,
            "latest_version": self.latest_version,
        }


def filesystem() -> StoreStatus:
    return StoreStatus(state="filesystem")


def indisponivel(reason: str) -> StoreStatus:
    return StoreStatus(state="unavailable", reason=reason)
