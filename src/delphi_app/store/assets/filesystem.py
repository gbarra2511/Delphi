"""Ativos em disco: os bytes pelo armazem, o metadado num sidecar.

O sidecar `<digest>.json` fica AO LADO dos bytes, e nao num indice central. Duas
razoes:

**Escrita atomica por ativo.** Um indice unico teria de ser regravado a cada
upload, e dois uploads simultaneos se sobrescreveriam. O sidecar e independente.

**Os bytes e o metadado viajam juntos.** Copiar `assets/` para outra maquina leva
tudo — e e o que torna o export do estudo (adiado) um `cp -r` em vez de um dump
coordenado.

O custo e que `listar()` le N arquivos. E O(n), como a paginacao de conversas, e
por isso esta escrito no README: para um catalogo de fotos de imovel — dezenas ou
centenas — e irrelevante; a partir de dezenas de milhares a saida e o banco.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from delphi_app.store.assets.catalogo import CatalogoEmMemoria
from delphi_app.store.assets.conteudo import ArmazemDeBytes
from delphi_app.store.assets.models import Ativo
from delphi_app.store.assets.validacao import inspecionar
from delphi_app.store.cursor import partir as partir_cursor
from delphi_app.store.tempo import agora_utc, para_iso

__all__ = ["FsAssetStore"]

logger = logging.getLogger(__name__)

CATALOGO = "catalog.json"


class FsAssetStore:
    def __init__(
        self,
        raiz: Path,
        *,
        teto: int,
        relogio=agora_utc,
    ) -> None:
        self._raiz = Path(raiz)
        self._armazem = ArmazemDeBytes(self._raiz)
        self._teto = teto
        self._relogio = relogio

    # ── sidecar ─────────────────────────────────────────────────────────────

    def _sidecar(self, sha: str) -> Path:
        # `caminho` valida o digest antes de virar caminho — a guarda de
        # travessia vale para o sidecar tanto quanto para os bytes.
        return self._armazem.caminho(sha).with_name(f"{sha}.json")

    def _ler_sidecar(self, caminho: Path) -> Ativo | None:
        try:
            bruto = json.loads(caminho.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            # Metadado ilegivel com bytes intactos: registra e segue. Derrubar a
            # grade inteira por causa de um sidecar corrompido seria pior.
            logger.warning("sidecar ilegivel: %s", caminho.name)
            return None
        return Ativo(
            sha256=bruto["sha256"],
            media_type=bruto["media_type"],
            bytes=bruto["bytes"],
            width=bruto["width"],
            height=bruto["height"],
            created_at=para_iso(bruto["created_at"]),
            source=bruto.get("source"),
        )

    def _gravar_sidecar(self, ativo: Ativo) -> None:
        destino = self._sidecar(ativo.sha256)
        destino.parent.mkdir(parents=True, exist_ok=True)
        temporario = destino.with_name(f".{ativo.sha256}.json.tmp")
        temporario.write_text(
            json.dumps(ativo.__dict__, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(temporario, destino)

    # ── contrato ────────────────────────────────────────────────────────────

    async def guardar(
        self, dados: bytes, *, source: str | None = None, agora: str | None = None
    ) -> Ativo:
        tipo, largura, altura = inspecionar(dados, teto=self._teto)
        sha = self._armazem.digest(dados)

        # Idempotente: o mesmo conteudo devolve o ativo que ja existe, com o
        # `created_at` e o `source` ORIGINAIS. Sobrescrever perderia a
        # procedencia do primeiro envio, que e o rastro que importa.
        existente = await self.obter(sha)
        if existente is not None:
            return existente

        self._armazem.guardar(dados)
        ativo = Ativo(
            sha256=sha,
            media_type=tipo,
            bytes=len(dados),
            width=largura,
            height=altura,
            created_at=para_iso(agora) if agora is not None else self._relogio(),
            source=source,
        )
        self._gravar_sidecar(ativo)
        return ativo

    async def obter(self, sha: str) -> Ativo | None:
        try:
            caminho = self._sidecar(sha)
        except ValueError:
            # Digest hostil nao existe, e na LEITURA isso e resposta e nao erro.
            return None
        if not caminho.is_file():
            return None
        return self._ler_sidecar(caminho)

    async def listar(
        self, *, limite: int = 100, desde: str | None = None
    ) -> list[Ativo]:
        # Validado ANTES do atalho de diretorio ausente, senao a recusa de um
        # cursor malformado dependeria de haver ativo no acervo.
        corte = partir_cursor(desde) if desde is not None else None

        pasta = self._raiz / "sha256"
        if not pasta.is_dir():
            return []

        achados: list[Ativo] = []
        for caminho in pasta.rglob("*.json"):
            if caminho.name.startswith("."):
                continue  # temporario de uma escrita em curso
            ativo = self._ler_sidecar(caminho)
            if ativo is not None:
                achados.append(ativo)

        # Desempate por digest, igual ao outro backend: sem ele, dois ativos com
        # o mesmo `created_at` sairiam em ordem indefinida e a paginacao por
        # cursor poderia repetir ou perder item.
        achados.sort(key=lambda a: (a.created_at, a.sha256), reverse=True)

        if corte is not None:
            # Pela TUPLA, igual a ordenacao — ver `store.cursor`.
            achados = [a for a in achados if (a.created_at, a.sha256) < corte]
        return achados[:limite]

    async def ler(self, sha: str) -> bytes:
        return self._armazem.ler(sha)

    def caminho(self, sha: str) -> Path:
        return self._armazem.caminho(sha)

    # ── catalogo ────────────────────────────────────────────────────────────

    def _caminho_do_catalogo(self) -> Path:
        return self._raiz / CATALOGO

    def _ler_catalogo(self) -> dict[str, list[dict]]:
        caminho = self._caminho_do_catalogo()
        if not caminho.is_file():
            return {}
        try:
            return json.loads(caminho.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            logger.warning("catalog.json ilegivel; catalogo tratado como vazio")
            return {}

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
            # 1-based, como o `CHECK` do outro backend impoe. Ordem zero
            # produziria `O: 0` no formato de fio, que os modelos nunca viram.
            raise ValueError(f"ordem must be at least 1, got {ordem}.")
        # Valida o digest mesmo sem os bytes presentes: registrar midia
        # apontando para um "sha" que nao e sha deixaria o catalogo mentindo.
        self._armazem.caminho(asset_sha)

        catalogo = self._ler_catalogo()
        itens = [m for m in catalogo.get(property_id, []) if m["ordem"] != ordem]
        itens.append(
            {
                "ordem": ordem,
                "tipo": tipo,
                "categoria": categoria,
                "asset_sha": asset_sha,
            }
        )
        catalogo[property_id] = sorted(itens, key=lambda m: m["ordem"])
        self._gravar_catalogo(catalogo)

    async def remover_midia(self, property_id: str, *, ordem: int) -> None:
        """Tira a linha da posicao. Idempotente: apagar o que nao existe e sucesso.

        O imovel some do arquivo quando fica sem midia nenhuma, e nao vira lista
        vazia: `CatalogoEmMemoria.imoveis` alimenta a lista da tela de curadoria, e
        um imovel que aparece la e abre sem nada e um caminho para lugar nenhum.
        """
        catalogo = self._ler_catalogo()
        if property_id not in catalogo:
            return
        itens = [m for m in catalogo[property_id] if m["ordem"] != ordem]
        if itens:
            catalogo[property_id] = itens
        else:
            del catalogo[property_id]
        self._gravar_catalogo(catalogo)

    def _gravar_catalogo(self, catalogo: dict[str, list[dict]]) -> None:
        """Escrita ATOMICA: arquivo temporario e `os.replace`.

        O catalogo inteiro mora num arquivo so, entao toda gravacao o reescreve —
        e um `write_text` direto interrompido no meio deixaria um `catalog.json`
        truncado, que `_ler_catalogo` trata como catalogo VAZIO. Perder o
        `property_media` inteiro por um Ctrl-C e caro demais para o que custa um
        `os.replace`.
        """
        destino = self._caminho_do_catalogo()
        destino.parent.mkdir(parents=True, exist_ok=True)
        temporario = destino.with_name(f".{CATALOGO}.tmp")
        temporario.write_text(
            json.dumps(catalogo, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(temporario, destino)

    async def catalogo(self) -> CatalogoEmMemoria:
        return CatalogoEmMemoria(self._ler_catalogo())
