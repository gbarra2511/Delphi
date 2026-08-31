"""Ativos em Postgres: a linha no banco, os bytes no mesmo armazem de sempre.

O `ArmazemDeBytes` e o MESMO objeto que o backend em disco usa. Nao e
coincidencia nem economia: endereçamento por conteudo e filesystem por natureza,
entao a unica diferenca entre os dois backends e onde mora o metadado. A parte
perigosa — hash, dedupe, atomicidade, travessia — tem uma implementacao so.
"""

from __future__ import annotations

from pathlib import Path

from delphi_app.store.assets.catalogo import CatalogoEmMemoria
from delphi_app.store.assets.conteudo import ArmazemDeBytes
from delphi_app.store.assets.models import Ativo
from delphi_app.store.assets.validacao import inspecionar
from delphi_app.store.cursor import partir as partir_cursor
from delphi_app.store.tempo import para_iso

__all__ = ["PgAssetStore"]

_COLUNAS = "sha256, media_type, bytes, width, height, created_at, source"


def _para_ativo(linha) -> Ativo:
    return Ativo(
        sha256=linha["sha256"],
        media_type=linha["media_type"],
        bytes=linha["bytes"],
        width=linha["width"],
        height=linha["height"],
        created_at=para_iso(linha["created_at"]),
        source=linha["source"],
    )


class PgAssetStore:
    def __init__(self, database, raiz: Path, *, teto: int) -> None:
        self._db = database
        self._armazem = ArmazemDeBytes(Path(raiz))
        self._teto = teto

    async def guardar(
        self, dados: bytes, *, source: str | None = None, agora: str | None = None
    ) -> Ativo:
        tipo, largura, altura = inspecionar(dados, teto=self._teto)
        sha = self._armazem.digest(dados)
        quando = para_iso(agora) if agora is not None else None

        # Os BYTES primeiro. Se a linha falhar depois, sobra um arquivo orfao —
        # que e inerte e recuperavel por inventario. A ordem inversa deixaria uma
        # linha afirmando um digest cujos bytes nao existem, e a tela pediria uma
        # imagem que da 404.
        self._armazem.guardar(dados)

        async with self._db.transaction() as conn:
            # `DO NOTHING` e nao `DO UPDATE`: o mesmo conteudo devolve o ativo que
            # ja existe, com `created_at` e `source` ORIGINAIS. Sobrescrever
            # perderia a procedencia do primeiro envio.
            await conn.execute(
                "INSERT INTO asset (sha256, media_type, bytes, width, height, "
                "created_at, source) "
                "VALUES (%s, %s, %s, %s, %s, COALESCE(%s, now()), %s) "
                "ON CONFLICT (sha256) DO NOTHING",
                (sha, tipo, len(dados), largura, altura, quando, source),
            )
            cur = await conn.execute(
                f"SELECT {_COLUNAS} FROM asset WHERE sha256 = %s", (sha,)
            )
            linha = await cur.fetchone()
        return _para_ativo(linha)

    async def obter(self, sha: str) -> Ativo | None:
        try:
            # Valida o formato antes de consultar: um "sha" invalido nao existe, e
            # a checagem local evita uma ida ao banco por entrada hostil.
            self._armazem.caminho(sha)
        except ValueError:
            return None
        async with self._db.connection() as conn:
            cur = await conn.execute(
                f"SELECT {_COLUNAS} FROM asset WHERE sha256 = %s", (sha,)
            )
            linha = await cur.fetchone()
        return _para_ativo(linha) if linha else None

    async def listar(
        self, *, limite: int = 100, desde: str | None = None
    ) -> list[Ativo]:
        onde = ""
        params: list = []
        if desde is not None:
            # Comparacao de linha, e ela casa com `idx_asset_recentes`.
            instante, chave = partir_cursor(desde)
            onde = "WHERE (created_at, sha256) < (%s, %s)"
            params.extend([instante, chave])
        params.append(limite)
        async with self._db.connection() as conn:
            cur = await conn.execute(
                f"SELECT {_COLUNAS} FROM asset {onde} "
                "ORDER BY created_at DESC, sha256 DESC LIMIT %s",
                params,
            )
            linhas = await cur.fetchall()
        return [_para_ativo(l) for l in linhas]

    async def ler(self, sha: str) -> bytes:
        return self._armazem.ler(sha)

    def caminho(self, sha: str) -> Path:
        return self._armazem.caminho(sha)

    # ── catalogo ────────────────────────────────────────────────────────────

    async def registrar_midia(
        self,
        property_id: str,
        *,
        ordem: int,
        tipo: str,
        categoria: str,
        asset_sha: str,
    ) -> None:
        if ordem < 1:
            raise ValueError(f"ordem must be at least 1, got {ordem}.")
        self._armazem.caminho(asset_sha)

        async with self._db.transaction() as conn:
            # `DO UPDATE` aqui e correto, ao contrario do `asset`: a posicao 3 de
            # um imovel pode legitimamente passar a ser outra foto, e e isso que
            # a trilha de auditoria por digest existe para tornar verificavel.
            await conn.execute(
                "INSERT INTO property_media (property_id, ordem, tipo, categoria, "
                "asset_sha) VALUES (%s, %s, %s, %s, %s) "
                "ON CONFLICT (property_id, ordem) DO UPDATE SET "
                "tipo = EXCLUDED.tipo, categoria = EXCLUDED.categoria, "
                "asset_sha = EXCLUDED.asset_sha",
                (property_id, ordem, tipo, categoria, asset_sha),
            )

    async def remover_midia(self, property_id: str, *, ordem: int) -> None:
        """Tira a linha da posicao. Idempotente: apagar o que nao existe e sucesso.

        O ativo NAO e tocado. O catalogo diz de que arquivo e a ordem 3; apagar a
        afirmacao nao apaga os bytes, e nao pode — as conversas de ontem
        continuam mostrando a foto que mostraram.
        """
        async with self._db.transaction() as conn:
            await conn.execute(
                "DELETE FROM property_media WHERE property_id = %s AND ordem = %s",
                (property_id, ordem),
            )

    async def catalogo(self) -> CatalogoEmMemoria:
        """Le o catalogo INTEIRO uma vez e devolve o snapshot.

        Uma consulta e nao uma por imovel: os mocks pedem midia por imovel dentro
        do laco da geracao, e consultar ali seria uma ida ao banco por chamada de
        ferramenta, no caminho do streaming.
        """
        async with self._db.connection() as conn:
            cur = await conn.execute(
                "SELECT property_id, ordem, tipo, categoria, asset_sha "
                "FROM property_media ORDER BY property_id, ordem"
            )
            linhas = await cur.fetchall()

        por_imovel: dict[str, list[dict]] = {}
        for linha in linhas:
            por_imovel.setdefault(linha["property_id"], []).append(
                {
                    "ordem": linha["ordem"],
                    "tipo": linha["tipo"],
                    "categoria": linha["categoria"],
                    "asset_sha": linha["asset_sha"],
                }
            )
        return CatalogoEmMemoria(por_imovel)
