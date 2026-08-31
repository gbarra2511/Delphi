"""Mocks que respondem AOS ARGUMENTOS.

A versao anterior confundia "deterministico" com "constante": ignorava os
argumentos, entao um modelo que chamava a ferramenta errado recebia o mesmo
retorno de um que acertou, e o erro ficava invisivel. Estes testes protegem a
discriminacao recuperada.
"""

import pytest

from delphi_app.tools.mocks import HANDLERS, apresentar_imovel, buscar, catalogo_de_midias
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


def test_profile_catalog_requirement_is_materialized_in_the_registry():
    reg = ToolRegistry.from_profile(
        [
            {
                "name": "catalog_search",
                "parameters": {"type": "object", "properties": {}},
                "requires_catalog": True,
            }
        ]
    )

    assert reg.get("catalog_search").requires_catalog is True


def test_an_empty_profile_creates_an_empty_registry_not_the_legacy_seeds():
    reg = ToolRegistry.from_profile([])

    assert reg.list() == []
    assert reg.active_schemas() == []
