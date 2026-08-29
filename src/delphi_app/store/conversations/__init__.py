"""Conversas de Arena e Relay, atras de um `Protocol` com dois backends.

`postgres` importa Psycopg indiretamente e `filesystem` nao importa nada — por
isso os dois ficam fora deste `__init__`. Reexporta-los aqui faria o modo disco
carregar o driver, que e justamente o que os imports tardios evitam.
"""

from __future__ import annotations

from delphi_app.store.conversations.models import (
    Conversa,
    RespostaGravada,
    TurnoGravado,
)
from delphi_app.store.conversations.protocol import ConversationStore

__all__ = [
    "Conversa",
    "ConversationStore",
    "RespostaGravada",
    "TurnoGravado",
]
