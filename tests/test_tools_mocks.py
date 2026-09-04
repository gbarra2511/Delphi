"""Mocks que respondem AOS ARGUMENTOS.

A versao anterior confundia "deterministico" com "constante": ignorava os
argumentos, entao um modelo que chamava a ferramenta errado recebia o mesmo
retorno de um que acertou, e o erro ficava invisivel. Estes testes protegem a
discriminacao recuperada.
"""

import csv

import pytest

from delphi_app.tools.mocks import (
    HANDLERS,
    apresentar_imovel,
    buscar,
    buscar_imoveis_csv,
    catalogo_de_midias,
    detalhes_imovel_csv,
    validar_busca_imoveis,
)
from delphi_app.tools.registry import ToolDefinition, ToolRegistry

CATALOGO = {
    "imoveis": {
        "P1": {
            "nome": "Plano Teste",
            "midias": [
                {"ordem": 1, "tipo": "foto", "categoria": "Fachada",
                 "mime": "image/png", "arquivo": "f.png"},
                {"ordem": 2, "tipo": "planta", "categoria": "Planta Tipo",
                 "mime": "application/pdf", "arquivo": "p.pdf"},
            ],
        }
    }
}


# ── determinismo, sem ser constante ──────────────────────────────────────


def test_the_same_arguments_give_the_same_result():
    """Deterministico continua valendo — e o requisito que nao mudou."""
    a = apresentar_imovel({"property_id": "P1", "orders": [1]}, CATALOGO)
    b = apresentar_imovel({"property_id": "P1", "orders": [1]}, CATALOGO)
    assert a == b


def test_different_arguments_give_different_results():
    """E o que a versao constante perdia: escolher errado tinha o mesmo efeito
    que escolher certo, e a diferenca ficava invisivel."""
    uma = apresentar_imovel({"property_id": "P1", "orders": [1]}, CATALOGO)
    outra = apresentar_imovel({"property_id": "P1", "orders": [2]}, CATALOGO)
    assert uma != outra


# ── catalogo de midias ───────────────────────────────────────────────────


def test_the_catalogue_comes_back_as_text_in_the_dataset_format():
    """Texto e nao JSON porque e assim que o dataset real responde, e os
    modelos foram fine-tunados lendo esta forma."""
    saida = catalogo_de_midias({"id": "P1"}, CATALOGO)
    assert isinstance(saida, str)
    assert "Nome do empreendimento: Plano Teste" in saida
    assert "- T: foto, O: 1, C: Fachada;" in saida
    assert "- T: planta, O: 2, C: Planta Tipo;" in saida


def test_the_catalogue_is_ordered_by_the_order_field():
    """`O` e o indice que a etapa seguinte consome; fora de ordem confundiria."""
    catalogo = {
        "imoveis": {
            "P1": {
                "nome": "X",
                "midias": [
                    {"ordem": 3, "tipo": "foto", "categoria": "C3", "mime": "image/png", "arquivo": "3"},
                    {"ordem": 1, "tipo": "foto", "categoria": "C1", "mime": "image/png", "arquivo": "1"},
                ],
            }
        }
    }
    linhas = catalogo_de_midias({"id": "P1"}, catalogo).splitlines()
    assert linhas[2].startswith("- T: foto, O: 1")


def test_an_unknown_property_says_so_instead_of_inventing():
    assert "Nenhuma midia" in catalogo_de_midias({"id": "NAO-EXISTE"}, CATALOGO)


# ── apresentar ───────────────────────────────────────────────────────────


def test_presenting_valid_orders_returns_those_medias():
    saida = apresentar_imovel({"property_id": "P1", "orders": [2]}, CATALOGO)
    assert saida["medias"][0]["categoria"] == "Planta Tipo"
    assert saida["medias"][0]["type"] == "application/pdf"


def test_an_invalid_order_names_the_invalid_index():
    """E o ponto inteiro do handler: sem isso, escolher a imagem errada teria
    exatamente o mesmo efeito que escolher a certa."""
    saida = apresentar_imovel({"property_id": "P1", "orders": [1, 99]}, CATALOGO)
    assert saida["error"] == "invalid_order"
    assert "99" in saida["message"]
    assert "1, 2" in saida["message"]  # diz quais existem


def test_orders_must_be_a_non_empty_list():
    assert apresentar_imovel({"property_id": "P1"}, CATALOGO)["error"] == "missing_orders"
    assert apresentar_imovel(
        {"property_id": "P1", "orders": []}, CATALOGO
    )["error"] == "missing_orders"


def test_presenting_an_unknown_property_is_an_error():
    saida = apresentar_imovel({"property_id": "X", "orders": [1]}, CATALOGO)
    assert saida["error"] == "unknown_property"


def test_the_order_of_the_request_is_preserved():
    """O modelo escolhe QUAIS e EM QUE ORDEM mostrar."""
    saida = apresentar_imovel({"property_id": "P1", "orders": [2, 1]}, CATALOGO)
    assert [m["categoria"] for m in saida["medias"]] == ["Planta Tipo", "Fachada"]


# ── busca ────────────────────────────────────────────────────────────────


DADOS = {
    "itens": [
        {"id": "A", "nome": "Essencial", "preco": 89.9},
        {"id": "B", "nome": "Ultra", "preco": 199.9},
    ],
    "filtros": ["nome", "preco"],
}


def test_search_actually_filters():
    """Um modelo que busca errado recebe lista vazia — e isso e o dado que
    distingue quem extraiu o campo certo."""
    assert buscar({"nome": "Ultra"}, DADOS)["total"] == 1
    assert buscar({"nome": "Inexistente"}, DADOS)["total"] == 0


def test_a_numeric_filter_is_an_upper_bound():
    assert buscar({"preco": 100}, DADOS)["total"] == 1


def test_unknown_arguments_are_ignored_not_fatal():
    """Argumento inventado pelo modelo nao derruba a ferramenta — ele aparece
    como filtro nao aplicado, que e dado de comparacao."""
    saida = buscar({"campo_inventado": "x"}, DADOS)
    assert saida["total"] == 2
    assert saida["filtros_aplicados"] == {}


def test_search_reports_which_filters_it_applied():
    assert buscar({"nome": "Ultra"}, DADOS)["filtros_aplicados"] == {"nome": "Ultra"}


# ── catalogo imobiliario em CSV ─────────────────────────────────────────


COLUNAS_IMOVEIS = [
    "_merge_key",
    "source_listing_id",
    "source_name",
    "url",
    "title",
    "description",
    "transaction_type",
    "property_type",
    "price_sale_brl",
    "rent_monthly_brl",
    "condo_fee_brl",
    "iptu_brl",
    "area_m2",
    "bedrooms",
    "bathrooms",
    "parking_spaces",
    "city",
    "state",
    "neighborhood",
    "_source_snapshot_date",
    "scraped_at",
]


def _catalogo_csv(path):
    base = {
        "source_name": "fonte",
        "description": "Descricao confirmada no snapshot.",
        "property_type": "apartamento",
        "rent_monthly_brl": "",
        "condo_fee_brl": "600",
        "iptu_brl": "100",
        "bathrooms": "2",
        "parking_spaces": "1",
        "state": "GO",
        "_source_snapshot_date": "2026-06-13",
        "scraped_at": "2026-06-13T12:00:00-03:00",
    }
    rows = [
        {
            **base,
            "_merge_key": "fonte:2",
            "source_listing_id": "2",
            "url": "https://example.test/2",
            "title": "Casa mais barata",
            "transaction_type": "sale",
            "property_type": "casa",
            "price_sale_brl": "300000",
            "condo_fee_brl": "300000",
            "area_m2": "100",
            "bedrooms": "3",
            "city": "Goiania",
            "neighborhood": "Centro",
        },
        {
            **base,
            "_merge_key": "fonte:1",
            "source_listing_id": "1",
            "url": "https://example.test/1",
            "title": "Apartamento no Bueno",
            "transaction_type": "sale",
            "price_sale_brl": "500000",
            "area_m2": "80",
            "bedrooms": "2",
            "city": "Goiânia",
            "neighborhood": "Setor Bueno",
        },
        {
            **base,
            "_merge_key": "fonte:3",
            "source_listing_id": "3",
            "url": "https://example.test/3",
            "title": "Apartamento para alugar",
            "transaction_type": "rent",
            "price_sale_brl": "",
            "rent_monthly_brl": "1500",
            "area_m2": "60",
            "bedrooms": "2",
            "city": "Goiânia",
            "neighborhood": "Centro",
        },
        {
            **base,
            "_merge_key": "fonte:4",
            "source_listing_id": "4",
            "url": "https://example.test/4",
            "title": "Apartamento em Recife",
            "transaction_type": "sale",
            "price_sale_brl": "250000",
            "area_m2": "50",
            "bedrooms": "1",
            "city": "Recife",
            "state": "PE",
            "neighborhood": "Boa Viagem",
        },
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUNAS_IMOVEIS)
        writer.writeheader()
        writer.writerows(rows)


def test_property_search_reads_configured_csv_filters_and_limits(tmp_path):
    path = tmp_path / "catalogo.csv"
    _catalogo_csv(path)
    data = {
        "catalog_path": str(path),
        "required_filters": ["city", "purpose"],
        "default_limit": 5,
        "max_limit": 20,
    }

    result = buscar_imoveis_csv(
        {
            "city": "GOIÂNIA",
            "purpose": "sale",
            "max_price": 600_000,
            "min_bedrooms": 2,
            "limit": 1,
        },
        data,
    )

    assert result["total"] == 2
    assert result["returned"] == 1
    assert result["properties"][0]["property_id"] == "fonte:2"
    assert result["properties"][0]["availability_status"] == "not_verified"
    assert result["sort"] == "price_asc,property_id_asc"


def test_property_search_combines_exact_ranges_location_and_parking(tmp_path):
    path = tmp_path / "catalogo.csv"
    _catalogo_csv(path)
    data = {"catalog_path": str(path)}

    result = buscar_imoveis_csv(
        {
            "city": "GOIÂNIA",
            "state": "go",
            "purpose": "sale",
            "property_type": "apartamento",
            "neighborhood": "Setor Bueno",
            "bedrooms": 2,
            "bathrooms": 2,
            "parking_spaces": 1,
            "min_price": 450_000,
            "max_price": 550_000,
            "min_area_m2": 75,
            "max_area_m2": 85,
        },
        data,
    )

    assert result["total"] == 1
    assert result["properties"][0]["property_id"] == "fonte:1"
    assert result["filters_applied"] == {
        "city": "GOIÂNIA",
        "state": "go",
        "neighborhood": "Setor Bueno",
        "purpose": "sale",
        "property_type": "apartamento",
        "bedrooms": 2.0,
        "bathrooms": 2.0,
        "parking_spaces": 1.0,
        "min_price": 450_000.0,
        "max_price": 550_000.0,
        "min_area_m2": 75.0,
        "max_area_m2": 85.0,
    }


def test_property_search_rejects_fractional_counts_and_inverted_ranges(tmp_path):
    path = tmp_path / "catalogo.csv"
    _catalogo_csv(path)
    data = {"catalog_path": str(path)}

    fractional = buscar_imoveis_csv({"bedrooms": 2.5}, data)
    assert fractional["error"] == "invalid_filters"
    assert fractional["invalid_filters"] == ["bedrooms"]

    inverted = buscar_imoveis_csv(
        {"min_price": 600_000, "max_price": 300_000}, data
    )
    assert inverted["error"] == "invalid_filter_ranges"
    assert inverted["invalid_ranges"] == [["min_price", "max_price"]]


def test_property_search_recovers_neighborhood_from_lugarcerto_title(tmp_path):
    path = tmp_path / "catalogo.csv"
    _catalogo_csv(path)
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    rows[0]["city"] = "Belo Horizonte"
    rows[0]["neighborhood"] = "Belo Horizonte"
    rows[0]["title"] = (
        "Apartamento com 3 quartos à venda no bairro Colégio Batista, 68m²"
    )
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUNAS_IMOVEIS)
        writer.writeheader()
        writer.writerows(rows)

    result = buscar_imoveis_csv(
        {"city": "Belo Horizonte", "neighborhood": "colegio batista"},
        {"catalog_path": str(path)},
    )

    assert result["total"] == 1
    assert result["properties"][0]["neighborhood"] == "Colégio Batista"


def test_property_search_guard_rejects_a_city_invented_by_the_model(tmp_path):
    path = tmp_path / "catalogo.csv"
    _catalogo_csv(path)

    refused = validar_busca_imoveis(
        {
            "city": "São Paulo",
            "purpose": "sale",
            "property_type": "apartamento",
        },
        {"catalog_path": str(path)},
        ["Quero comprar um apartamento."],
    )

    assert refused is not None
    assert refused["error"] == "unsupported_filter_values"
    assert refused["unsupported_filters"] == {"city": "São Paulo"}
    assert refused["action"] == "ask_user_for_missing_information"


def test_property_search_guard_accepts_confirmed_multiturn_filters(tmp_path):
    path = tmp_path / "catalogo.csv"
    _catalogo_csv(path)

    accepted = validar_busca_imoveis(
        {
            "city": "Goiânia",
            "state": "GO",
            "purpose": "sale",
            "property_type": "apartamento",
            "bedrooms": 2,
            "max_price": 500_000,
            "limit": 5,
        },
        {"catalog_path": str(path)},
        [
            "Quero comprar um apartamento com 2 quartos.",
            "Em Goiânia, por até R$ 500 mil.",
        ],
    )

    assert accepted is None


def test_property_search_guard_rejects_an_invented_numeric_filter(tmp_path):
    path = tmp_path / "catalogo.csv"
    _catalogo_csv(path)

    refused = validar_busca_imoveis(
        {"city": "Goiânia", "purpose": "sale", "min_bedrooms": 3},
        {"catalog_path": str(path)},
        ["Quero comprar em Goiânia."],
    )

    assert refused is not None
    assert refused["unsupported_filters"] == {"min_bedrooms": 3}


def test_property_search_prefers_explicit_title_location_over_bad_csv_columns(
    tmp_path,
):
    path = tmp_path / "catalogo.csv"
    _catalogo_csv(path)
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    rows[0]["city"] = "Belo Horizonte"
    rows[0]["state"] = "MG"
    rows[0]["neighborhood"] = "Belo Horizonte"
    rows[0]["title"] = (
        "Apartamento 3 quartos à venda, Rio Vermelho - Salvador, BA - 110m² "
        "- ID 2 | Lugarcerto"
    )
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUNAS_IMOVEIS)
        writer.writeheader()
        writer.writerows(rows)

    wrong_city = buscar_imoveis_csv(
        {"city": "Belo Horizonte", "purpose": "sale"},
        {"catalog_path": str(path)},
    )
    correct_city = buscar_imoveis_csv(
        {"city": "Salvador", "state": "BA", "purpose": "sale"},
        {"catalog_path": str(path)},
    )

    assert "fonte:2" not in {
        item["property_id"] for item in wrong_city["properties"]
    }
    recovered = next(
        item for item in correct_city["properties"] if item["property_id"] == "fonte:2"
    )
    assert recovered["city"] == "Salvador"
    assert recovered["state"] == "BA"
    assert recovered["neighborhood"] == "Rio Vermelho"


def test_property_search_is_deterministic_and_caps_the_limit(tmp_path):
    path = tmp_path / "catalogo.csv"
    _catalogo_csv(path)
    data = {"catalog_path": str(path), "default_limit": 2, "max_limit": 2}
    arguments = {"city": "goiania", "purpose": "sale", "limit": 200}

    first = buscar_imoveis_csv(arguments, data)
    second = buscar_imoveis_csv(arguments, data)

    assert first == second
    assert first["limit"] == 2
    assert [item["property_id"] for item in first["properties"]] == [
        "fonte:2",
        "fonte:1",
    ]


def test_property_search_keeps_full_result_but_prioritizes_media_ready(tmp_path):
    path = tmp_path / "catalogo.csv"
    _catalogo_csv(path)

    result = buscar_imoveis_csv(
        {"city": "Goiânia", "purpose": "sale", "limit": 2},
        {
            "catalog_path": str(path),
            "media_ready_property_ids": ["fonte:1"],
        },
    )

    assert result["total"] == 2
    assert [item["property_id"] for item in result["properties"]] == [
        "fonte:1",
        "fonte:2",
    ]
    assert result["properties"][0]["has_images"] is True
    assert result["properties"][1]["has_images"] is False
    assert result["sort"] == "media_ready_desc,price_asc,property_id_asc"
    assert result["media_coverage"]["catalog_properties_with_images"] == 1


def test_property_search_reports_missing_required_filters(tmp_path):
    path = tmp_path / "catalogo.csv"
    _catalogo_csv(path)
    result = buscar_imoveis_csv(
        {"city": "Goiânia"},
        {"catalog_path": str(path), "required_filters": ["city", "purpose"]},
    )
    assert result["error"] == "missing_required_filters"
    assert result["missing_filters"] == ["purpose"]


def test_property_details_look_up_merge_key_and_include_existing_medias(tmp_path):
    path = tmp_path / "catalogo.csv"
    _catalogo_csv(path)
    data = {
        "catalog_path": str(path),
        "imoveis": {
            "fonte:2": {
                "midias": [
                    {
                        "ordem": 1,
                        "tipo": "foto",
                        "categoria": "Fachada",
                        "mime": "image/jpeg",
                        "arquivo": "fachada.jpg",
                        "asset_sha": "a" * 64,
                    }
                ]
            }
        },
    }

    result = detalhes_imovel_csv({"property_id": "fonte:2"}, data)

    assert result["property_id"] == "fonte:2"
    assert result["price_brl"] == 300_000
    assert result["charges"]["condo_fee_brl"] is None
    assert "condo_fee_excluded_as_suspicious" in result["data_warnings"]
    assert result["medias"] == [
        {
            "type": "image/jpeg",
            "filename": "fachada.jpg",
            "categoria": "Fachada",
            "sha256": "a" * 64,
            "ordem": 1,
        }
    ]
    assert "address" not in result
    assert "visiting_hours" not in result


def test_property_details_do_not_fall_back_to_listing_id(tmp_path):
    path = tmp_path / "catalogo.csv"
    _catalogo_csv(path)
    data = {"catalog_path": str(path)}

    assert detalhes_imovel_csv({"property_id": "2"}, data)["error"] == "unknown_property"


def test_property_catalog_failure_is_explicit(tmp_path):
    missing = buscar_imoveis_csv({}, {"catalog_path": str(tmp_path / "missing.csv")})
    assert missing["error"] == "catalog_unavailable"

    malformed = tmp_path / "malformed.csv"
    malformed.write_text("_merge_key,title\nfonte:1,X\n", encoding="utf-8")
    result = buscar_imoveis_csv({}, {"catalog_path": str(malformed)})
    assert result["error"] == "invalid_catalog_schema"
    assert "city" in result["missing_columns"]


# ── integracao com o registro ────────────────────────────────────────────


def test_the_registry_dispatches_to_the_handler():
    reg = ToolRegistry()
    saida = reg.execute("discoverAvailableMedias", {"id": "PLANO-600"})
    assert isinstance(saida, str)
    assert "Plano Avancado" in saida


def test_a_tool_without_a_handler_keeps_the_fixed_result():
    """Retrocompatibilidade: ferramenta criada pela interface nao tem handler."""
    reg = ToolRegistry()
    reg.upsert(
        ToolDefinition(name="fixa", description="d", parameters={}, mock_result={"ok": True})
    )
    assert reg.execute("fixa", {"qualquer": "coisa"}) == {"ok": True}


def test_an_unknown_handler_is_reported_not_silent():
    reg = ToolRegistry()
    reg.upsert(
        ToolDefinition(
            name="torta", description="d", parameters={}, mock_result={},
            mock_handler="nao-existe",
        )
    )
    saida = reg.execute("torta", {})
    assert saida["error"] == "unknown_handler"
    assert "nao-existe" in saida["message"]


def test_an_unknown_tool_is_still_reported_as_hallucination():
    assert ToolRegistry().execute("inventada", {})["error"] == "unknown_tool"


def test_a_tool_definition_with_a_handler_survives_json(tmp_path):
    """`mock_handler` e NOME e nao funcao justamente para isto: o registro e
    serializado para disco, e callable nao serializa."""
    reg = ToolRegistry()
    caminho = tmp_path / "tools.json"
    reg.save(caminho)
    relido = ToolRegistry.load(caminho)
    assert relido.get("present_property").mock_handler == "apresentar_imovel"
    assert relido.execute("discoverAvailableMedias", {"id": "PLANO-600"}).startswith("Nome")


def test_every_declared_handler_exists():
    """Semente apontando para handler inexistente so quebraria em execucao."""
    for tool in ToolRegistry().list():
        if tool.mock_handler:
            assert tool.mock_handler in HANDLERS, tool.name


def test_the_seeds_carry_no_real_client_domain():
    """Este arquivo e VERSIONADO. Schema de API de cliente nao pertence a ele —
    ferramentas de estudo real vivem no perfil, fora do git."""
    from delphi_app.tools import seeds

    fonte = open(seeds.__file__, encoding="utf-8").read().lower()
    for termo in ("morada", "imobiliar", "corretor", "searchproperties"):
        assert termo not in fonte, f"dominio real vazando: {termo}"


# ── materializacao a partir do perfil ────────────────────────────────────


def test_the_registry_materialises_profile_tools():
    from delphi.profile import load_profile
    from pathlib import Path

    raiz = Path(__file__).resolve().parent.parent / "profiles" / "delphi"
    reg = ToolRegistry.from_profile(load_profile(raiz).tools)

    catalogo = reg.execute("discoverAvailableMedias", {"id": "PLANO-600"})
    assert "Plano Avancado" in catalogo
    assert "- T: documento, O: 3, C: Contrato modelo;" in catalogo


def test_the_profile_pair_works_end_to_end():
    """Catalogo -> escolha, com os dados vindos do perfil e nao do codigo."""
    from delphi.profile import load_profile
    from pathlib import Path

    raiz = Path(__file__).resolve().parent.parent / "profiles" / "delphi"
    reg = ToolRegistry.from_profile(load_profile(raiz).tools)

    escolha = reg.execute("present_property", {"property_id": "PLANO-600", "orders": [3]})
    assert escolha["medias"][0]["type"] == "application/pdf"

    erro = reg.execute("present_property", {"property_id": "PLANO-600", "orders": [9]})
    assert erro["error"] == "invalid_order"


def test_an_unknown_handler_fails_at_assembly_not_at_the_third_message():
    """Conferir na montagem faz o erro aparecer ao subir, e nao no meio de uma
    bateria de duas horas."""
    with pytest.raises(ValueError, match="nao existe"):
        ToolRegistry.from_profile(
            [{"name": "x", "parameters": {}, "mock_handler": "inventado"}]
        )


def test_profile_tools_replace_the_seeds_entirely():
    """Perfil que declara ferramentas nao herda as sementes — senao um estudo
    carregaria as da Aurora junto com as suas."""
    reg = ToolRegistry.from_profile([{"name": "unica", "parameters": {}}])
    assert {t.name for t in reg.list()} == {"unica"}
