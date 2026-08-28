"""Migrations forward-only, com checksum e advisory lock.

## Por que advisory lock

Em desenvolvimento voce tem um processo. Em CI e em qualquer coisa hospedada,
dois processos sobem ao mesmo tempo e os dois tentam migrar. Sem lock, os dois
executam o mesmo `CREATE TABLE` e um morre — e o sintoma e um servico que falha
em uma de cada duas subidas, que e o pior tipo de bug intermitente: some quando
alguem vai olhar.

O lock e por SESSAO e nao por transacao, entao ele atravessa o `COMMIT` de cada
migration — que e o comportamento necessario aqui. **E por isso a migration usa
uma conexao dedicada** (`DB-MIG-006`): lock de sessao tem de ser liberado na
MESMA conexao que o adquiriu, e um PgBouncer em modo transacao devolveria outra,
deixando o lock preso ate a conexao morrer. A proxima subida penduraria sem
dizer por que.

## Por que checksum

Editar uma migration ja aplicada nao da erro em lugar nenhum: as maquinas que ja
rodaram ficam com o schema velho, as novas com o novo, e as duas acham que estao
iguais. O checksum transforma isso num estado observavel no boot.

## Por que nao Alembic

O projeto suporta um dialeto so, exige SQL legivel, e ja usa repositories como
fronteira. Um runner de duzentas linhas com checksum, lock e teste de
concorrencia custa menos que a dependencia que esconderia a consulta.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

__all__ = [
    "CHAVE_DO_LOCK",
    "Migration",
    "MigrationInvalida",
    "aplicar",
    "descobrir",
    "verificar",
]

DIRETORIO = Path(__file__).parent / "migrations"

_NOME = re.compile(r"^(\d{4})_([a-z0-9_]+)\.sql$")

#: Chave do advisory lock. Arbitraria mas ESTAVEL: dois processos com chaves
#: diferentes nao se veem, e o lock nao serve para nada. Vem de
#: `zlib.crc32(b"delphi-migrate")`, verificado, e esta cravada para nunca mudar.
#: (O plano de 26/08 trazia 1902741558 alegando a mesma origem; o valor estava
#: errado. Como o numero e arbitrario, so a estabilidade importava — mas o
#: comentario afirmava uma procedencia falsa.)
CHAVE_DO_LOCK = 3301924849

TABELA = "delphi_schema_migrations"

_CRIAR_TABELA = f"""
CREATE TABLE IF NOT EXISTS {TABELA} (
    version     INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    checksum    CHAR(64) NOT NULL,
    applied_at  TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""


class MigrationInvalida(Exception):
    """O conjunto local de migrations nao da para aplicar.

    Levantada ANTES de conectar quando o problema esta nos arquivos — numero
    duplicado, nome duplicado, nome fora do formato. Descobrir isso sem tocar o
    banco e o que evita aplicar metade de um conjunto invalido.
    """


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    checksum: str
    sql: str


def _checksum(dados: bytes) -> str:
    """SHA-256 dos bytes EXATOS do arquivo.

    Dos bytes, e nao do texto normalizado: alterar whitespace de uma migration
    aplicada e alteracao, e tem de ser detectada. Normalizar aqui abriria a
    porta para "mudei so a indentacao" — que muda o arquivo que uma maquina
    aplicou e outra nao.
    """
    return hashlib.sha256(dados).hexdigest()


def descobrir(diretorio: Path | None = None) -> list[Migration]:
    """Le e ordena as migrations locais, recusando conjunto invalido."""
    raiz = diretorio if diretorio is not None else DIRETORIO
    if not raiz.is_dir():
        return []

    achadas: list[Migration] = []
    vistos_numero: dict[int, str] = {}
    vistos_nome: dict[str, int] = {}

    for arquivo in sorted(raiz.iterdir()):
        if arquivo.suffix != ".sql":
            continue
        casado = _NOME.match(arquivo.name)
        if casado is None:
            raise MigrationInvalida(
                f"Migration file {arquivo.name!r} does not match NNNN_slug.sql."
            )
        version = int(casado.group(1))
        slug = casado.group(2)

        if version in vistos_numero:
            raise MigrationInvalida(
                f"Duplicate migration version {version:04d}: "
                f"{vistos_numero[version]!r} and {arquivo.name!r}."
            )
        if slug in vistos_nome:
            raise MigrationInvalida(
                f"Duplicate migration name {slug!r}: versions "
                f"{vistos_nome[slug]:04d} and {version:04d}."
            )
        vistos_numero[version] = arquivo.name
        vistos_nome[slug] = version

        dados = arquivo.read_bytes()
        achadas.append(
            Migration(
                version=version,
                name=arquivo.name,
                checksum=_checksum(dados),
                sql=dados.decode("utf-8"),
            )
        )

    achadas.sort(key=lambda m: m.version)
    return achadas


async def _aplicadas(conn) -> dict[int, dict]:
    await conn.execute(_CRIAR_TABELA)
    cur = await conn.execute(
        f"SELECT version, name, checksum FROM {TABELA} ORDER BY version"
    )
    return {linha["version"]: linha for linha in await cur.fetchall()}


def _divergencia(locais: list[Migration], aplicadas: dict[int, dict]) -> str | None:
    """Compara o conjunto local com o registrado. `None` quando compativel.

    Recusa aplicada-ausente e aplicada-modificada. As duas significam a mesma
    coisa na pratica: o banco foi construido por um conjunto de arquivos que nao
    e este, e continuar aplicaria a diferenca por cima de premissa errada.
    """
    por_versao = {m.version: m for m in locais}
    for version, registrada in sorted(aplicadas.items()):
        local = por_versao.get(version)
        if local is None:
            return (
                f"migration {version:04d} ({registrada['name']}) is applied in the "
                "database but missing from this build"
            )
        if local.checksum != registrada["checksum"]:
            return (
                f"migration {version:04d} ({local.name}) was modified after being "
                "applied; corrections must be new migrations"
            )
    return None


async def verificar(conn, locais: list[Migration]) -> tuple[str | None, int, list[Migration]]:
    """Devolve `(divergencia, versao_atual, pendentes)`."""
    aplicadas = await _aplicadas(conn)
    problema = _divergencia(locais, aplicadas)
    atual = max(aplicadas) if aplicadas else 0
    pendentes = [m for m in locais if m.version not in aplicadas]
    return problema, atual, pendentes


async def aplicar(conn, pendentes: list[Migration]) -> int:
    """Aplica cada pendencia numa transacao propria. Devolve quantas aplicou.

    DDL e registro da versao na MESMA transacao (`DB-MIG-003`): registrar fora
    deixaria a janela em que a tabela existe e o registro nao, e a proxima
    subida tentaria criar de novo.

    Uma transacao POR migration, e nao uma para todas: uma falha na 0003 nao
    desfaz a 0002, e retomar continua de onde parou.
    """
    feitas = 0
    for migration in pendentes:
        async with conn.transaction():
            await conn.execute(migration.sql)
            await conn.execute(
                f"INSERT INTO {TABELA} (version, name, checksum) VALUES (%s, %s, %s)",
                (migration.version, migration.name, migration.checksum),
            )
        feitas += 1
    return feitas


class LockDeMigracao:
    """Advisory lock de sessao, adquirido e liberado na MESMA conexao.

    Bloqueante de proposito. `pg_try_advisory_lock` faria o segundo processo
    seguir sem migrar e consultar um schema incompleto — o erro apareceria na
    primeira query, longe daqui.
    """

    def __init__(self, conn) -> None:
        self._conn = conn

    async def __aenter__(self):
        await self._conn.execute("SELECT pg_advisory_lock(%s)", (CHAVE_DO_LOCK,))
        return self

    async def __aexit__(self, *_) -> None:
        # `finally` implicito: sem isto, uma migration que estoura deixa a sessao
        # com o lock ate a conexao morrer, e o proximo boot fica pendurado sem
        # dizer por que.
        await self._conn.execute("SELECT pg_advisory_unlock(%s)", (CHAVE_DO_LOCK,))
