"""Fixtures compartilhadas. Hoje: a excecao nomeada do Postgres.

`Global Constraints` diz que teste nao toca rede, GPU nem relogio. O Postgres e
a **excecao nomeada**, e ela vem com duas garantias:

`DELPHI_TEST_DATABASE_URL` ausente faz **skip com a razao dizendo o comando** —
nunca falha silenciosa e nunca "passou" sem ter rodado. No CI a variavel e
sempre fornecida, entao skip de integracao no CI e falha de configuracao do job.

Cada teste roda num **schema proprio**, criado e derrubado em volta dele. Nao e
transacao revertida: este arquivo testa MIGRATION, que cria tabela e confirma —
uma transacao externa nao isolaria o `delphi_schema_migrations` de um teste do
seguinte, e a suite passaria a depender da ordem.
"""

from __future__ import annotations

import hashlib
import os

import pytest

TEST_URL = os.environ.get("DELPHI_TEST_DATABASE_URL")

COMO_CONFIGURAR = (
    "DELPHI_TEST_DATABASE_URL nao definida. Suba o banco com "
    "`docker compose up -d db` e exporte "
    "DELPHI_TEST_DATABASE_URL=postgresql://delphi:delphi@localhost:5433/delphi_test"
)

precisa_de_banco = pytest.mark.skipif(not TEST_URL, reason=COMO_CONFIGURAR)


def nome_de_schema(nodeid: str) -> str:
    """Um schema por teste, derivado do nome do teste.

    Deterministico de proposito: um teste que falha deixa o schema para
    inspecao, e o nome diz de qual teste ele era. Prefixo `t_` porque
    identificador nao pode comecar com digito.
    """
    return "t_" + hashlib.sha1(nodeid.encode("utf-8")).hexdigest()[:16]
