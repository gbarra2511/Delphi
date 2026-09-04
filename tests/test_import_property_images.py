"""Importacao auditavel de fotos dos anuncios, sem rede nos testes."""

from __future__ import annotations

import csv
import json

import pytest

from scripts.import_property_images import (
    CATEGORIA_PADRAO,
    ImportacaoInvalida,
    RespostaHTTP,
    _manifesto,
    buscar_http,
    extrair_imagens,
    importar,
    ler_catalogo,
    ler_revisao,
    sincronizar_ferramenta,
)
from delphi_app.store.assets.filesystem import FsAssetStore
from tests.test_store_imagem import png


def _html(imagens: list[dict]) -> bytes:
    anuncio = {
        "titulo": "Chaves e }; dentro de strings nao encerram o objeto",
        "imagens": imagens,
    }
    return (
        "<html><script>window.detalheanuncio = "
        + json.dumps(anuncio, ensure_ascii=False)
        + ";</script></html>"
    ).encode()


def test_extrai_o_json_sem_regex_frágil_e_prefere_a_imagem_maior():
    imagens = extrair_imagens(
        _html(
            [
                {
                    "legenda": " Fachada ",
                    "media": "/media.jpg",
                    "extragrande": "https://cdn.example/extra.jpg",
                },
                {"grande": "/segunda.jpg"},
            ]
        ).decode(),
        listing_url="https://listing.example/imovel/7",
    )

    assert imagens == [
        {"url": "https://cdn.example/extra.jpg", "legenda": "Fachada"},
        {"url": "https://listing.example/segunda.jpg", "legenda": ""},
    ]


def test_html_sem_detalheanuncio_falha_com_mensagem_acionavel():
    with pytest.raises(ImportacaoInvalida, match="window.detalheanuncio"):
        extrair_imagens("<html>sem dados</html>", listing_url="https://example.test/1")


def test_http_falso_respeita_limite_e_registra_url_final(monkeypatch):
    class RespostaFalsa:
        headers = {"Content-Length": "4"}

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def read(self, tamanho):
            assert tamanho == 11
            return b"foto"

        def geturl(self):
            return "https://cdn.example/final.png"

    monkeypatch.setattr(
        "scripts.import_property_images.urllib.request.urlopen",
        lambda request, timeout: RespostaFalsa(),
    )

    resposta = buscar_http("https://cdn.example/original.png", 10)

    assert resposta == RespostaHTTP(b"foto", "https://cdn.example/final.png")


def test_csv_filtra_cidade_sem_diferenciar_acento_caixa_e_limita(tmp_path):
    caminho = tmp_path / "catalogo.csv"
    with caminho.open("w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=["_merge_key", "url", "city"])
        escritor.writeheader()
        escritor.writerows(
            [
                {"_merge_key": "s:1", "url": "https://x/1", "city": "São Luís"},
                {"_merge_key": "s:2", "url": "https://x/2", "city": "SAO LUIS"},
                {"_merge_key": "s:3", "url": "https://x/3", "city": "São Paulo"},
            ]
        )

    linhas = ler_catalogo(caminho, city="sao luis", limit=1)

    assert [linha["_merge_key"] for linha in linhas] == ["s:1"]


def test_csv_aceita_selecao_explicita_em_ordem_e_rejeita_id_ausente(tmp_path):
    caminho = tmp_path / "catalogo.csv"
    with caminho.open("w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=["_merge_key", "url", "city"])
        escritor.writeheader()
        escritor.writerows(
            [
                {"_merge_key": "s:1", "url": "https://x/1", "city": "BH"},
                {"_merge_key": "s:2", "url": "https://x/2", "city": "BH"},
            ]
        )

    linhas = ler_catalogo(
        caminho, city="BH", limit=1, property_ids=["s:2", "s:1"]
    )
    assert [linha["_merge_key"] for linha in linhas] == ["s:2", "s:1"]

    with pytest.raises(ImportacaoInvalida, match="s:3"):
        ler_catalogo(caminho, city="BH", limit=1, property_ids=["s:3"])


def test_sincroniza_metadados_da_midia_sem_copiar_digest(tmp_path):
    caminho = tmp_path / "tools.json"
    caminho.write_text(
        json.dumps(
            {
                "tools": [
                    {
                        "name": "get_property_details",
                        "mock_data": {
                            "catalog_path": "catalogo.csv",
                            "imoveis": {"s:antigo": {"nome": "Preservado", "midias": []}},
                        },
                    },
                    {"name": "search_properties", "mock_data": {}},
                ]
            }
        ),
        encoding="utf-8",
    )

    total = sincronizar_ferramenta(
        caminho,
        [
            {
                "property_id": "s:1",
                "title": "Apartamento",
                "images": [
                    {
                        "order": 1,
                        "category": "Fachada",
                        "media_type": "image/jpeg",
                        "resolved_url": "https://cdn.example/fachada.jpg?x=1",
                        "sha256": "a" * 64,
                    }
                ],
            }
        ],
    )

    assert total == 1
    dados = json.loads(caminho.read_text(encoding="utf-8"))["tools"][0]["mock_data"]
    assert "s:antigo" in dados["imoveis"]
    assert dados["imoveis"]["s:1"] == {
        "nome": "Apartamento",
        "midias": [
            {
                "ordem": 1,
                "tipo": "foto",
                "categoria": "Fachada",
                "mime": "image/jpeg",
                "arquivo": "fachada.jpg",
            }
        ],
    }
    assert "sha256" not in dados["imoveis"]["s:1"]["midias"][0]
    bruto = json.loads(caminho.read_text(encoding="utf-8"))
    assert bruto["tools"][1]["mock_data"]["media_ready_property_ids"] == [
        "s:1",
        "s:antigo",
    ]


def test_sincronizacao_remove_metadado_antigo_quando_importacao_nao_tem_foto(tmp_path):
    caminho = tmp_path / "tools.json"
    caminho.write_text(
        json.dumps(
            {
                "tools": [
                    {
                        "name": "get_property_details",
                        "mock_data": {
                            "imoveis": {"s:1": {"nome": "Antigo", "midias": [{}]}}
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    sincronizar_ferramenta(caminho, [{"property_id": "s:1", "images": []}])

    dados = json.loads(caminho.read_text(encoding="utf-8"))["tools"][0]["mock_data"]
    assert "s:1" not in dados["imoveis"]


def test_mapa_de_revisao_valida_ordens_e_produz_digest(tmp_path):
    caminho = tmp_path / "revisao.json"
    caminho.write_text(
        json.dumps({"lugarcerto:7": {"1": "Fachada", "2": "Sala"}}),
        encoding="utf-8",
    )

    revisao, digest = ler_revisao(caminho)

    assert revisao == {"lugarcerto:7": {1: "Fachada", 2: "Sala"}}
    assert digest is not None and len(digest) == 64


async def test_importa_com_http_falso_valida_no_store_e_cataloga(tmp_path):
    pagina = "https://listing.example/7"
    primeira = "https://cdn.example/1.png"
    segunda = "https://cdn.example/2.png"
    respostas = {
        pagina: RespostaHTTP(
            _html(
                [
                    {"extragrande": primeira, "legenda": "foto do anunciante"},
                    {"grande": segunda},
                    {"grande": "https://cdn.example/nao-deve-baixar.png"},
                ]
            ),
            pagina,
        ),
        primeira: RespostaHTTP(png(80, 70), primeira),
        segunda: RespostaHTTP(png(90, 75), segunda),
    }
    chamadas: list[str] = []

    def http_falso(url: str, max_bytes: int) -> RespostaHTTP:
        chamadas.append(url)
        assert max_bytes > 0
        return respostas[url]

    store = FsAssetStore(tmp_path / "assets", teto=64 * 1024)
    propriedades = await importar(
        [{"_merge_key": "lugarcerto:7", "url": pagina, "city": "Belo Horizonte"}],
        store=store,
        images_per_property=2,
        revisao={"lugarcerto:7": {1: "Fachada"}},
        fetch=http_falso,
        image_max_bytes=64 * 1024,
    )

    assert chamadas == [pagina, primeira, segunda]
    assert propriedades[0]["status"] == "imported"
    assert [m["category"] for m in propriedades[0]["images"]] == [
        "Fachada",
        CATEGORIA_PADRAO,
    ]
    snapshot = await store.catalogo()
    catalogadas = snapshot.midias("lugarcerto:7")
    assert [m["ordem"] for m in catalogadas] == [1, 2]
    assert [m["asset_sha"] for m in catalogadas] == [
        m["sha256"] for m in propriedades[0]["images"]
    ]


async def test_imagem_invalida_fica_no_manifesto_e_a_proxima_e_importada(tmp_path):
    pagina = "https://listing.example/8"
    ruim = "https://cdn.example/ruim.jpg"
    boa = "https://cdn.example/boa.png"
    respostas = {
        pagina: RespostaHTTP(
            _html([{"grande": ruim}, {"grande": boa}]),
            pagina,
        ),
        ruim: RespostaHTTP(b"nao e imagem", ruim),
        boa: RespostaHTTP(png(80, 70), boa),
    }

    propriedades = await importar(
        [{"_merge_key": "lugarcerto:8", "url": pagina, "city": "Recife"}],
        store=FsAssetStore(tmp_path / "assets", teto=64 * 1024),
        images_per_property=2,
        revisao={},
        fetch=lambda url, _: respostas[url],
        image_max_bytes=64 * 1024,
    )

    item = propriedades[0]
    assert item["status"] == "partial"
    assert item["images"][0]["order"] == 2
    assert item["images"][0]["source_order"] == 2
    assert item["errors"][0]["stage"] == "image"
    assert item["errors"][0]["url"] == ruim


async def test_placeholder_de_um_pixel_nao_e_catalogado(tmp_path):
    pagina = "https://listing.example/9"
    rastreador = "https://cdn.example/pixel.png"
    respostas = {
        pagina: RespostaHTTP(_html([{"grande": rastreador}]), pagina),
        rastreador: RespostaHTTP(png(1, 1), rastreador),
    }
    store = FsAssetStore(tmp_path / "assets", teto=64 * 1024)

    propriedades = await importar(
        [{"_merge_key": "lugarcerto:9", "url": pagina, "city": "Recife"}],
        store=store,
        images_per_property=1,
        revisao={},
        fetch=lambda url, _: respostas[url],
        image_max_bytes=64 * 1024,
    )

    assert propriedades[0]["status"] == "failed"
    assert propriedades[0]["images"] == []
    assert "too small" in propriedades[0]["errors"][0]["message"]
    assert (await store.catalogo()).midias("lugarcerto:9") == []
    assert await store.listar() == []


def test_manifesto_identifica_csv_revisao_urls_ordem_e_digest(tmp_path):
    csv_path = tmp_path / "catalogo.csv"
    csv_path.write_text("_merge_key,url,city\ns:1,https://listing/1,Recife\n", encoding="utf-8")
    review_path = tmp_path / "review.json"
    review_path.write_text("{}", encoding="utf-8")
    propriedades = [
        {
            "property_id": "s:1",
            "listing_url": "https://listing/1",
            "images": [
                {
                    "order": 1,
                    "url": "https://cdn/1.png",
                    "sha256": "a" * 64,
                    "category": "Fachada",
                }
            ],
            "errors": [],
        }
    ]

    manifesto = _manifesto(
        inicio="2026-09-03T20:00:00Z",
        csv_path=csv_path,
        city="Recife",
        limit=1,
        images_per_property=1,
        review_path=review_path,
        review_sha256="b" * 64,
        tools_path=tmp_path / "tools.json",
        tools_synchronized=1,
        backend="filesystem",
        propriedades=propriedades,
    )

    assert manifesto["source_csv"]["sha256"]
    assert manifesto["review_map"]["sha256"] == "b" * 64
    assert manifesto["tools_registry"]["properties_synchronized"] == 1
    assert manifesto["properties"][0]["listing_url"] == "https://listing/1"
    assert manifesto["properties"][0]["images"][0] == {
        "order": 1,
        "url": "https://cdn/1.png",
        "sha256": "a" * 64,
        "category": "Fachada",
    }
