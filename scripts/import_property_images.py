"""Importa imagens de anuncios do CSV da PoC para o acervo do Delphi.

O importador faz uma afirmacao auditavel e pequena: a imagem na posicao N da
pagina de um anuncio foi baixada, validada pelo ``AssetStore`` e catalogada sob
o identificador estavel ``_merge_key`` do CSV. Ao final ele sincroniza apenas a
metainformacao declarativa (ordem, tipo, categoria, MIME e nome) em
``get_property_details``; o digest continua vindo do ``AssetStore`` em tempo de
execucao. Ele nao consulta modelos.

Uso tipico::

    uv run python scripts/import_property_images.py \
      --city "Belo Horizonte" --limit 3 --images-per-property 4

Uma revisao opcional de categorias e um JSON nesta forma::

    {
      "lugarcerto:10235445620": {
        "1": "Fachada",
        "2": "Sala"
      }
    }

Sem revisao, a categoria e ``Não classificada``. A legenda publicada pelo
anunciante continua no manifesto como evidencia, mas nao vira classificacao
editorial automaticamente.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import json
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from delphi_app.store.assets.models import AtivoRejeitado
from delphi_app.store.assets.validacao import inspecionar
from delphi_app.store.runtime import StoreRuntime
from delphi_app.store.settings import StoreSettings

MARCADOR = re.compile(r"window\s*\.\s*detalheanuncio\s*=\s*")
VARIANTES = ("extragrande", "grande", "media", "i181x110", "i156x110", "pequena")
CATEGORIA_PADRAO = "Não classificada"
USER_AGENT = "Mozilla/5.0 (compatible; DelphiPOC-property-media-import/1.0)"
MIN_IMAGE_EDGE = 64


class ImportacaoInvalida(ValueError):
    """Entrada ou pagina incompatível com o contrato do importador."""


@dataclass(frozen=True)
class RespostaHTTP:
    """Corpo e URL final, depois de eventuais redirecionamentos."""

    body: bytes
    final_url: str


Fetcher = Callable[[str, int], RespostaHTTP]


def _agora() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _normalizar(texto: str) -> str:
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)
    )
    return " ".join(sem_acento.casefold().split())


def _sha256(caminho: Path) -> str:
    digest = hashlib.sha256()
    with caminho.open("rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1024 * 1024), b""):
            digest.update(bloco)
    return digest.hexdigest()


def ler_catalogo(
    caminho: Path,
    *,
    city: str | None,
    limit: int,
    property_ids: Sequence[str] = (),
) -> list[dict[str, str]]:
    """Seleciona linhas em ordem de arquivo, com cidade exata normalizada."""

    if limit < 1:
        raise ImportacaoInvalida("--limit must be at least 1.")
    try:
        with caminho.open(encoding="utf-8-sig", newline="") as arquivo:
            leitor = csv.DictReader(arquivo)
            exigidas = {"_merge_key", "url", "city"}
            ausentes = exigidas.difference(leitor.fieldnames or ())
            if ausentes:
                raise ImportacaoInvalida(
                    "CSV is missing required column(s): " + ", ".join(sorted(ausentes))
                )

            alvo = _normalizar(city) if city else None
            ids = [item.strip() for item in property_ids if item.strip()]
            ids_alvo = set(ids)
            selecionadas: list[dict[str, str]] = []
            for linha in leitor:
                if alvo is not None and _normalizar(linha.get("city") or "") != alvo:
                    continue
                property_id = (linha.get("_merge_key") or "").strip()
                url = (linha.get("url") or "").strip()
                if not property_id or not url:
                    continue
                if ids_alvo and property_id not in ids_alvo:
                    continue
                selecionadas.append(dict(linha))
                if not ids_alvo and len(selecionadas) == limit:
                    break
            if ids_alvo:
                encontradas = {linha["_merge_key"] for linha in selecionadas}
                ausentes = [item for item in ids if item not in encontradas]
                if ausentes:
                    raise ImportacaoInvalida(
                        "Property ID(s) not found after applying filters: "
                        + ", ".join(ausentes)
                    )
                por_id = {linha["_merge_key"]: linha for linha in selecionadas}
                selecionadas = [por_id[item] for item in ids]
            return selecionadas
    except OSError as exc:
        raise ImportacaoInvalida(f"Could not read CSV {caminho}: {exc}") from exc


def extrair_imagens(html: str, *, listing_url: str) -> list[dict[str, str]]:
    """Extrai ``window.detalheanuncio.imagens`` sem executar JavaScript."""

    marcador = MARCADOR.search(html)
    if marcador is None:
        raise ImportacaoInvalida("window.detalheanuncio was not found in the listing HTML.")
    try:
        anuncio, _ = json.JSONDecoder().raw_decode(html, marcador.end())
    except json.JSONDecodeError as exc:
        raise ImportacaoInvalida(
            f"window.detalheanuncio is not valid JSON: {exc.msg}."
        ) from exc
    if not isinstance(anuncio, dict) or not isinstance(anuncio.get("imagens"), list):
        raise ImportacaoInvalida("window.detalheanuncio.imagens is not a list.")

    saida: list[dict[str, str]] = []
    vistas: set[str] = set()
    for bruta in anuncio["imagens"]:
        if not isinstance(bruta, dict):
            continue
        escolhida = next(
            (
                bruta.get(variante)
                for variante in VARIANTES
                if isinstance(bruta.get(variante), str) and bruta[variante].strip()
            ),
            None,
        )
        if escolhida is None:
            continue
        url = urljoin(listing_url, escolhida.strip())
        if urlsplit(url).scheme not in ("http", "https") or url in vistas:
            continue
        vistas.add(url)
        legenda = bruta.get("legenda")
        saida.append(
            {
                "url": url,
                "legenda": legenda.strip() if isinstance(legenda, str) else "",
            }
        )
    return saida


def ler_revisao(caminho: Path | None) -> tuple[dict[str, dict[int, str]], str | None]:
    """Le categorias revisadas; devolve o mapa e seu digest auditavel."""

    if caminho is None:
        return {}, None
    try:
        bruto = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ImportacaoInvalida(f"Could not read review map {caminho}: {exc}") from exc
    if not isinstance(bruto, dict):
        raise ImportacaoInvalida("Review map must be a JSON object.")

    revisao: dict[str, dict[int, str]] = {}
    for property_id, por_ordem in bruto.items():
        if not isinstance(property_id, str) or not isinstance(por_ordem, dict):
            raise ImportacaoInvalida("Review map entries must map property IDs to objects.")
        revisao[property_id] = {}
        for ordem_bruta, categoria in por_ordem.items():
            try:
                ordem = int(ordem_bruta)
            except (TypeError, ValueError):
                raise ImportacaoInvalida(
                    f"Review order {ordem_bruta!r} for {property_id!r} is not an integer."
                ) from None
            if ordem < 1 or not isinstance(categoria, str) or not categoria.strip():
                raise ImportacaoInvalida(
                    f"Review category for {property_id!r}, order {ordem}, must be non-empty."
                )
            revisao[property_id][ordem] = categoria.strip()
    return revisao, _sha256(caminho)


def buscar_http(url: str, max_bytes: int) -> RespostaHTTP:
    """GET limitado em memoria; o store ainda valida tipo, dimensao e completude."""

    if urlsplit(url).scheme not in ("http", "https"):
        raise ImportacaoInvalida(f"Unsupported URL scheme: {url!r}.")
    requisicao = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,image/jpeg,image/png;q=0.9,*/*;q=0.1",
        },
    )
    try:
        with urllib.request.urlopen(requisicao, timeout=30) as resposta:
            declarado = resposta.headers.get("Content-Length")
            if declarado and declarado.isdigit() and int(declarado) > max_bytes:
                raise ImportacaoInvalida(
                    f"Response declares {declarado} bytes, above the {max_bytes} byte limit."
                )
            corpo = resposta.read(max_bytes + 1)
            if len(corpo) > max_bytes:
                raise ImportacaoInvalida(
                    f"Response exceeds the {max_bytes} byte limit."
                )
            return RespostaHTTP(body=corpo, final_url=resposta.geturl())
    except urllib.error.URLError as exc:
        raise ImportacaoInvalida(f"HTTP request failed for {url}: {exc}") from exc


async def importar(
    linhas: Sequence[Mapping[str, str]],
    *,
    store,
    images_per_property: int,
    revisao: Mapping[str, Mapping[int, str]],
    fetch: Fetcher = buscar_http,
    html_max_bytes: int = 5 * 1024 * 1024,
    image_max_bytes: int = 10 * 1024 * 1024,
) -> list[dict]:
    """Importa sequencialmente e continua depois de falhas por anuncio/imagem."""

    if images_per_property < 1:
        raise ImportacaoInvalida("--images-per-property must be at least 1.")

    propriedades: list[dict] = []
    for linha in linhas:
        property_id = str(linha["_merge_key"]).strip()
        listing_url = str(linha["url"]).strip()
        item: dict = {
            "property_id": property_id,
            "title": str(linha.get("title") or property_id),
            "city": str(linha.get("city") or ""),
            "listing_url": listing_url,
            "images": [],
            "errors": [],
        }
        propriedades.append(item)

        try:
            pagina = await asyncio.to_thread(fetch, listing_url, html_max_bytes)
            item["resolved_listing_url"] = pagina.final_url
            imagens = extrair_imagens(
                pagina.body.decode("utf-8", errors="replace"),
                listing_url=pagina.final_url,
            )
        except Exception as exc:  # noqa: BLE001 — erro fica auditado por anuncio
            item["errors"].append({"stage": "listing", "message": str(exc)})
            item["status"] = "failed"
            continue

        for ordem, imagem in enumerate(imagens[:images_per_property], 1):
            try:
                baixada = await asyncio.to_thread(fetch, imagem["url"], image_max_bytes)
                _, largura, altura = inspecionar(
                    baixada.body, teto=image_max_bytes
                )
                if min(largura, altura) < MIN_IMAGE_EDGE:
                    raise ImportacaoInvalida(
                        "Image is too small to present as a listing photo "
                        f"({largura}x{altura}; minimum edge {MIN_IMAGE_EDGE}px)."
                    )
                ativo = await store.guardar(baixada.body, source=baixada.final_url)
                categoria = revisao.get(property_id, {}).get(ordem, CATEGORIA_PADRAO)
                await store.registrar_midia(
                    property_id,
                    ordem=ordem,
                    tipo="foto",
                    categoria=categoria,
                    asset_sha=ativo.sha256,
                )
            except Exception as exc:  # noqa: BLE001 — erro fica auditado por imagem
                item["errors"].append(
                    {
                        "stage": "image",
                        "source_order": ordem,
                        "url": imagem["url"],
                        "message": str(exc),
                    }
                )
                continue

            item["images"].append(
                {
                    "order": ordem,
                    "source_order": ordem,
                    "url": imagem["url"],
                    "resolved_url": baixada.final_url,
                    "sha256": ativo.sha256,
                    "category": categoria,
                    "listing_caption": imagem["legenda"],
                    "media_type": ativo.media_type,
                    "bytes": ativo.bytes,
                    "width": ativo.width,
                    "height": ativo.height,
                }
            )

        item["status"] = (
            "imported" if item["images"] and not item["errors"]
            else "partial" if item["images"] else "failed"
        )
    return propriedades


def _nome_do_arquivo(imagem: Mapping) -> str:
    nome = Path(urlsplit(str(imagem.get("resolved_url") or imagem.get("url") or "")).path).name
    if nome:
        return nome
    subtipo = str(imagem.get("media_type") or "image/jpeg").split("/", 1)[-1]
    extensao = "jpg" if subtipo == "jpeg" else subtipo
    return f"imagem-{int(imagem['order'])}.{extensao}"


def sincronizar_ferramenta(caminho: Path, propriedades: Sequence[Mapping]) -> int:
    """Liga o catálogo revisado ao handler sem duplicar o digest do asset store."""

    try:
        bruto = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ImportacaoInvalida(f"Could not read tools registry {caminho}: {exc}") from exc
    if not isinstance(bruto, dict) or not isinstance(bruto.get("tools"), list):
        raise ImportacaoInvalida("Tools registry must contain a tools list.")

    ferramenta = next(
        (
            item
            for item in bruto["tools"]
            if isinstance(item, dict) and item.get("name") == "get_property_details"
        ),
        None,
    )
    if ferramenta is None:
        raise ImportacaoInvalida(
            "Tools registry has no get_property_details definition to synchronize."
        )
    dados = ferramenta.setdefault("mock_data", {})
    if not isinstance(dados, dict):
        raise ImportacaoInvalida("get_property_details.mock_data must be an object.")
    imoveis = dados.setdefault("imoveis", {})
    if not isinstance(imoveis, dict):
        raise ImportacaoInvalida("get_property_details.mock_data.imoveis must be an object.")

    sincronizadas = 0
    for propriedade in propriedades:
        imagens = propriedade.get("images")
        property_id = str(propriedade["property_id"])
        if not isinstance(imagens, list) or not imagens:
            # Uma nova importacao que concluiu que o anuncio nao tem foto
            # apresentavel precisa retirar metadado antigo; senao o proximo
            # turno ainda anuncia uma ordem sem ativo valido para mostrar.
            imoveis.pop(property_id, None)
            continue
        imoveis[property_id] = {
            "nome": str(propriedade.get("title") or property_id),
            "midias": [
                {
                    "ordem": int(imagem["order"]),
                    "tipo": "foto",
                    "categoria": str(imagem["category"]),
                    "mime": str(imagem["media_type"]),
                    "arquivo": _nome_do_arquivo(imagem),
                }
                for imagem in imagens
            ],
        }
        sincronizadas += 1

    busca = next(
        (
            item
            for item in bruto["tools"]
            if isinstance(item, dict) and item.get("name") == "search_properties"
        ),
        None,
    )
    if busca is not None:
        dados_da_busca = busca.setdefault("mock_data", {})
        if not isinstance(dados_da_busca, dict):
            raise ImportacaoInvalida("search_properties.mock_data must be an object.")
        dados_da_busca["media_ready_property_ids"] = sorted(imoveis)

    temporario = caminho.with_name(f".{caminho.name}.tmp")
    temporario.write_text(
        json.dumps(bruto, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(temporario, caminho)
    return sincronizadas


def _manifesto(
    *,
    inicio: str,
    csv_path: Path,
    city: str | None,
    limit: int,
    images_per_property: int,
    review_path: Path | None,
    review_sha256: str | None,
    tools_path: Path,
    tools_synchronized: int,
    backend: str,
    propriedades: list[dict],
) -> dict:
    imagens = sum(len(p["images"]) for p in propriedades)
    erros = sum(len(p["errors"]) for p in propriedades)
    return {
        "schema_version": 1,
        "started_at": inicio,
        "finished_at": _agora(),
        "source_csv": {
            "path": str(csv_path.resolve()),
            "sha256": _sha256(csv_path),
        },
        "selection": {
            "city": city,
            "limit": limit,
            "images_per_property": images_per_property,
        },
        "review_map": (
            {"path": str(review_path.resolve()), "sha256": review_sha256}
            if review_path is not None else None
        ),
        "tools_registry": {
            "path": str(tools_path.resolve()),
            "properties_synchronized": tools_synchronized,
        },
        "store_backend": backend,
        "summary": {
            "properties_selected": len(propriedades),
            "properties_with_images": sum(bool(p["images"]) for p in propriedades),
            "images_imported": imagens,
            "errors": erros,
        },
        "properties": propriedades,
    }


def gravar_manifesto(caminho: Path, manifesto: dict) -> None:
    """Escreve por rename para um Ctrl-C nao deixar JSON auditavel truncado."""

    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = caminho.with_name(f".{caminho.name}.tmp")
    temporario.write_text(
        json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(temporario, caminho)


def _manifesto_padrao() -> Path:
    instante = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return Path("imports") / f"property-images-{instante}.json"


def parser() -> argparse.ArgumentParser:
    analisador = argparse.ArgumentParser(
        description="Import listing images from catalogo_imoveis.csv into Delphi's asset store.",
        epilog=(
            'Review map format: {"source:listing-id": {"1": "Fachada", '
            '"2": "Sala"}}.'
        ),
    )
    analisador.add_argument("--csv", type=Path, default=Path("catalogo_imoveis.csv"))
    analisador.add_argument("--city", help="Exact city filter; case and accents are ignored.")
    analisador.add_argument("--limit", type=int, default=3)
    analisador.add_argument("--images-per-property", type=int, default=3)
    analisador.add_argument("--review-map", type=Path)
    analisador.add_argument(
        "--property-id",
        action="append",
        default=[],
        help="Stable _merge_key to import; repeat to choose an explicit curated set.",
    )
    analisador.add_argument(
        "--tools",
        type=Path,
        default=Path("tools.json"),
        help="Local tools registry whose get_property_details metadata will be synchronized.",
    )
    analisador.add_argument("--manifest", type=Path)
    return analisador


async def executar(args: argparse.Namespace) -> int:
    inicio = _agora()
    linhas = ler_catalogo(
        args.csv,
        city=args.city,
        limit=args.limit,
        property_ids=args.property_id,
    )
    if not linhas:
        raise ImportacaoInvalida("No properties matched the selection.")
    revisao, revisao_sha = ler_revisao(args.review_map)

    runtime = StoreRuntime(StoreSettings.from_env(os.environ))
    status = await runtime.start()
    if not status.serve:
        await runtime.stop()
        raise ImportacaoInvalida(
            f"Asset storage is unavailable ({status.state}): {status.reason or 'no reason given'}."
        )

    try:
        propriedades = await importar(
            linhas,
            store=runtime.assets(),
            images_per_property=args.images_per_property,
            revisao=revisao,
            image_max_bytes=runtime.settings.asset_max_bytes,
        )
    finally:
        await runtime.stop()

    sincronizadas = sincronizar_ferramenta(args.tools, propriedades)

    destino = args.manifest or _manifesto_padrao()
    manifesto = _manifesto(
        inicio=inicio,
        csv_path=args.csv,
        city=args.city,
        limit=args.limit,
        images_per_property=args.images_per_property,
        review_path=args.review_map,
        review_sha256=revisao_sha,
        tools_path=args.tools,
        tools_synchronized=sincronizadas,
        backend=status.state,
        propriedades=propriedades,
    )
    gravar_manifesto(destino, manifesto)
    resumo = manifesto["summary"]
    print(
        f"Imported {resumo['images_imported']} image(s) for "
        f"{resumo['properties_with_images']}/{resumo['properties_selected']} properties."
    )
    print(f"Manifest: {destino.resolve()}")
    return 1 if resumo["errors"] else 0


def main(argv: Sequence[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        return asyncio.run(executar(args))
    except (ImportacaoInvalida, AtivoRejeitado) as exc:
        print(f"Import failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
