"""As rotas de conversa e de ativo, num app isolado.

O app aqui monta SO os dois routers. Nao e economia de teste: e o que prova que
eles nao dependem de nada de `api.py` — nem de configuracao de modelo, nem de
runtime do Ollama, nem de `tools.json`. Um router que so funciona dentro do app
inteiro nao e um router, e uma parte do app com prefixo.

O que este arquivo protege e o mapeamento de FALHA. A regra de dominio — titulo
em branco limpar, cursor estritamente menor, arquivar ser soft — vive no store e
e verificada nos dois backends pela suite de contrato. Duplicar aqui criaria uma
segunda verdade.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from delphi_app.store.assets.api import create_assets_router
from delphi_app.store.assets.conteudo import ArmazemDeBytes
from delphi_app.store.conversations.api import create_conversations_router
from delphi_app.store.runtime import StoreRuntime
from delphi_app.store.settings import StoreSettings
from delphi_app.store.status import StoreStatus
from tests.test_store_imagem import jpeg, png


def _app(runtime) -> TestClient:
    app = FastAPI()
    app.include_router(create_conversations_router(runtime))
    app.include_router(create_assets_router(runtime))
    return TestClient(app)


@pytest.fixture
async def cliente(tmp_path):
    """Runtime em modo disco, ja iniciado.

    `filesystem` e o modo em que a maioria de quem clona o projeto vai rodar, e
    por isso e o modo em que as rotas sao testadas por padrao.
    """
    runtime = StoreRuntime(
        StoreSettings.from_env(
            {
                "DELPHI_CONVERSATIONS_DIR": str(tmp_path / "conv"),
                "DELPHI_ASSETS_DIR": str(tmp_path / "assets"),
                "DELPHI_ASSET_MAX_BYTES": "32768",
            }
        )
    )
    await runtime.start()
    yield _app(runtime)


# ── conversas ───────────────────────────────────────────────────────────────


def test_criar_devolve_201_e_o_corpo_da_conversa(cliente):
    resposta = cliente.post("/api/conversations", json={"kind": "relay"})
    assert resposta.status_code == 201
    corpo = resposta.json()
    assert corpo["kind"] == "relay"
    assert corpo["title"] is None
    assert corpo["turns"] == 0
    assert corpo["id"].startswith("conv_")


def test_um_kind_invalido_e_recusado_na_ENTRADA(cliente):
    """422 do Pydantic, antes de chegar ao store.

    Recusar na borda da a mensagem no lugar onde ela pode ser lida, em vez de um
    `ValueError` vindo de dentro do store.
    """
    assert cliente.post("/api/conversations", json={"kind": "outra"}).status_code == 422


def test_obter_o_que_nao_existe_devolve_404(cliente):
    assert cliente.get("/api/conversations/conv_nao_existe").status_code == 404


def test_um_id_hostil_na_url_nao_vira_500(cliente):
    """`../` no id chega pela URL, entao e entrada externa direta.

    A resposta correta e 404 — um id hostil de fato nao existe — e nunca 500,
    que sugeriria defeito do servidor em vez de pedido invalido.
    """
    resposta = cliente.get("/api/conversations/..%2F..%2Fetc%2Fpasswd")
    assert resposta.status_code == 404


def test_renomear_o_que_nao_existe_devolve_404(cliente):
    """O store levanta `KeyError`, a rota traduz. Sem a traducao seria 500, e a
    tela nao saberia distinguir "nao existe" de "quebrou"."""
    resposta = cliente.patch(
        "/api/conversations/conv_fantasma", json={"title": "x"}
    )
    assert resposta.status_code == 404


def test_renomear_devolve_a_conversa_atualizada(cliente):
    criada = cliente.post("/api/conversations", json={"kind": "relay"}).json()
    resposta = cliente.patch(
        f"/api/conversations/{criada['id']}", json={"title": "FGTS na entrada"}
    )
    assert resposta.status_code == 200
    assert resposta.json()["title"] == "FGTS na entrada"


def test_arquivar_e_desarquivar_pela_rota(cliente):
    criada = cliente.post("/api/conversations", json={"kind": "relay"}).json()
    cid = criada["id"]

    assert cliente.post(f"/api/conversations/{cid}/archive").json()["archived_at"]
    assert cliente.get("/api/conversations").json()["conversations"] == []

    assert (
        cliente.post(f"/api/conversations/{cid}/unarchive").json()["archived_at"]
        is None
    )
    assert len(cliente.get("/api/conversations").json()["conversations"]) == 1


def test_apagar_devolve_204_e_depois_404(cliente):
    cid = cliente.post("/api/conversations", json={"kind": "relay"}).json()["id"]
    assert cliente.delete(f"/api/conversations/{cid}").status_code == 204
    assert cliente.get(f"/api/conversations/{cid}").status_code == 404


def test_a_listagem_filtra_por_kind(cliente):
    cliente.post("/api/conversations", json={"kind": "relay"})
    cliente.post("/api/conversations", json={"kind": "arena"})
    so_relay = cliente.get("/api/conversations?kind=relay").json()["conversations"]
    assert [c["kind"] for c in so_relay] == ["relay"]


def test_a_listagem_devolve_o_cursor_explicito(cliente):
    """`next_cursor` explicito em vez de deixar a tela deduzir.

    A tela nao deveria saber que o cursor e o `updated_at` do ultimo item — se um
    dia a ordenacao mudar, ela nao precisa mudar junto.
    """
    for _ in range(3):
        cliente.post("/api/conversations", json={"kind": "relay"})
    corpo = cliente.get("/api/conversations?limit=2").json()
    assert len(corpo["conversations"]) == 2
    assert corpo["next_cursor"] is not None

    ultima = cliente.get("/api/conversations?limit=2&since=" + corpo["next_cursor"])
    assert len(ultima.json()["conversations"]) == 1
    # Menos itens que o limite significa fim: nao ha proxima pagina a pedir.
    assert ultima.json()["next_cursor"] is None


def test_um_limite_absurdo_e_recusado(cliente):
    """Sem teto, `?limit=1000000` no backend em disco leria todos os `meta.json`
    do universo para montar uma resposta que ninguem pediu."""
    assert cliente.get("/api/conversations?limit=1000000").status_code == 422


def test_um_cursor_malformado_devolve_422_e_nao_500(cliente):
    resposta = cliente.get("/api/conversations?since=ontem-de-tarde")
    assert resposta.status_code == 422


def test_turnos_de_conversa_inexistente_devolve_404(cliente):
    assert cliente.get("/api/conversations/conv_fantasma/turns").status_code == 404


def test_turnos_de_conversa_nova_e_lista_vazia(cliente):
    cid = cliente.post("/api/conversations", json={"kind": "relay"}).json()["id"]
    assert cliente.get(f"/api/conversations/{cid}/turns").json() == {"turns": []}


# ── ativos ──────────────────────────────────────────────────────────────────


def test_enviar_devolve_201_com_o_digest_e_a_dimensao(cliente):
    resposta = cliente.post(
        "/api/assets?source=fachada.png", content=png(60, 40)
    )
    assert resposta.status_code == 201
    corpo = resposta.json()
    assert len(corpo["sha256"]) == 64
    assert corpo["media_type"] == "image/png"
    assert (corpo["width"], corpo["height"]) == (60, 40)
    assert corpo["source"] == "fachada.png"


def test_o_mesmo_arquivo_de_novo_devolve_200_em_vez_de_201(cliente):
    """A tela usa isso para dizer "essa imagem ja existia" em vez de fingir um
    envio novo — informacao util quando alguem arrasta a mesma pasta duas vezes.
    """
    dados = png(10, 10)
    assert cliente.post("/api/assets", content=dados).status_code == 201
    segunda = cliente.post("/api/assets", content=dados)
    assert segunda.status_code == 200
    assert segunda.json()["sha256"] == ArmazemDeBytes.digest(dados)


def test_o_jpeg_tambem_entra(cliente):
    corpo = cliente.post("/api/assets", content=jpeg(64, 48)).json()
    assert corpo["media_type"] == "image/jpeg"
    assert (corpo["width"], corpo["height"]) == (64, 48)


def test_um_formato_nao_aceito_devolve_422_com_mensagem_acionavel(cliente):
    resposta = cliente.post("/api/assets", content=b"GIF89a" + b"\x00" * 40)
    assert resposta.status_code == 422
    assert "image/jpeg" in resposta.json()["detail"]


def test_acima_do_teto_devolve_413_e_nao_422(cliente):
    """413 e a resposta certa para "grande demais", e ela e dada ANTES de o corpo
    inteiro entrar na memoria — o laco de leitura para em `teto + 1`.

    422 diria "o conteudo nao serve", que e outra coisa: aqui o conteudo poderia
    servir, o tamanho e que nao.
    """
    resposta = cliente.post("/api/assets", content=b"\x00" * 40000)
    assert resposta.status_code == 413


def test_um_content_length_mentiroso_ainda_e_barrado(cliente):
    """O atalho de `Content-Length` e conveniencia; a imposicao e no laco.

    Um cliente hostil declara 10 bytes e manda 5000, e o teto tem de valer.
    """
    resposta = cliente.post(
        "/api/assets",
        content=b"\x00" * 40000,
        headers={"content-length": "40000"},
    )
    assert resposta.status_code == 413


def test_obter_metadado_e_depois_os_bytes(cliente):
    dados = png(32, 24)
    sha = cliente.post("/api/assets", content=dados).json()["sha256"]

    assert cliente.get(f"/api/assets/{sha}").json()["sha256"] == sha

    bytes_resposta = cliente.get(f"/api/assets/{sha}/bytes")
    assert bytes_resposta.status_code == 200
    assert bytes_resposta.content == dados
    assert bytes_resposta.headers["content-type"] == "image/png"


def test_os_cabecalhos_de_cache_sao_os_do_conteudo_imutavel(cliente):
    """O unico lugar da aplicacao onde `immutable` e verdade: o conteudo sob um
    digest NAO PODE mudar por definicao.

    As aspas fazem parte do valor do `ETag` — omiti-las e o erro comum que faz o
    cache nunca casar.
    """
    sha = cliente.post("/api/assets", content=png()).json()["sha256"]
    cabecalhos = cliente.get(f"/api/assets/{sha}/bytes").headers
    assert cabecalhos["etag"] == f'"{sha}"'
    assert cabecalhos["cache-control"] == "public, max-age=31536000, immutable"


def test_if_none_match_devolve_304_sem_corpo(cliente):
    sha = cliente.post("/api/assets", content=png()).json()["sha256"]
    resposta = cliente.get(
        f"/api/assets/{sha}/bytes", headers={"If-None-Match": f'"{sha}"'}
    )
    assert resposta.status_code == 304
    assert resposta.content == b""


def test_o_304_tolera_prefixo_fraco_e_lista(cliente):
    """Proxy reescreve `If-None-Match` com mais liberdade que o navegador: ele
    manda varios valores e as vezes marca como fraco."""
    sha = cliente.post("/api/assets", content=png()).json()["sha256"]
    for cabecalho in (f'W/"{sha}"', f'"outro", W/"{sha}"', "*"):
        resposta = cliente.get(
            f"/api/assets/{sha}/bytes", headers={"If-None-Match": cabecalho}
        )
        assert resposta.status_code == 304, cabecalho


def test_um_etag_que_nao_casa_devolve_o_corpo(cliente):
    sha = cliente.post("/api/assets", content=png()).json()["sha256"]
    resposta = cliente.get(
        f"/api/assets/{sha}/bytes", headers={"If-None-Match": '"' + "b" * 64 + '"'}
    )
    assert resposta.status_code == 200


def test_um_digest_inexistente_devolve_404(cliente):
    assert cliente.get(f"/api/assets/{'a' * 64}").status_code == 404
    assert cliente.get(f"/api/assets/{'a' * 64}/bytes").status_code == 404


def test_um_digest_hostil_devolve_404_e_nao_500(cliente):
    """O digest chega pela URL. Sem a validacao no armazem, `../../` leria
    qualquer arquivo que o processo alcanca."""
    for hostil in ("abc", "A" * 64, "..%2F..%2Fetc%2Fpasswd"):
        assert cliente.get(f"/api/assets/{hostil}").status_code == 404


def test_a_listagem_de_ativos_pagina(cliente):
    for lado in range(3):
        cliente.post("/api/assets", content=png(lado + 1, 1))
    corpo = cliente.get("/api/assets?limit=2").json()
    assert len(corpo["assets"]) == 2
    assert corpo["next_cursor"] is not None


def test_o_catalogo_de_um_imovel_sem_midia_e_lista_vazia(cliente):
    """Imovel desconhecido responde 200 com as listas vazias, e nunca 404.

    `lines` e `warnings` sao DERIVADOS de `media`, entao vazio e a unica resposta
    coerente para as tres: sem midia nao ha linha para o modelo ler nem defeito
    para avisar. Omiti-los quando nao ha nada obrigaria a tela a distinguir
    ausente de vazio para desenhar uma secao que estaria vazia dos dois jeitos.
    """
    corpo = cliente.get("/api/catalog/im-999").json()
    assert corpo == {
        "property_id": "im-999",
        "media": [],
        "lines": [],
        "warnings": [],
    }


# ── indisponibilidade ───────────────────────────────────────────────────────


async def test_store_indisponivel_devolve_503_com_o_estado_e_a_dica():
    """503 e nao 500, e a diferenca decide o que a tela diz.

    500 manda a pessoa abrir um issue. 503 com `state` e `hint` manda ela subir o
    banco — que e o que de fato falta.
    """
    runtime = StoreRuntime(StoreSettings.from_env({}))
    await runtime.start()
    runtime._status = StoreStatus(state="unavailable", reason="connection refused")
    cliente = _app(runtime)

    for caminho in ("/api/conversations", "/api/assets", "/api/catalog/im-1"):
        resposta = cliente.get(caminho)
        assert resposta.status_code == 503, caminho
        detalhe = resposta.json()["detail"]
        assert detalhe["state"] == "unavailable"
        assert detalhe["reason"] == "connection refused"
        assert "delphi db status" in detalhe["hint"]


async def test_o_503_nao_vaza_credencial():
    """A razao publicada ja e sanitizada pelo runtime, e a rota nao pode
    desfazer isso ao embrulhar."""
    settings = StoreSettings.from_env(
        {
            "DELPHI_DATABASE_URL": "postgresql://gustavo:s3cr3t@127.0.0.1:1/x",
            "DELPHI_DATABASE_CONNECT_TIMEOUT_SECONDS": "1",
        }
    )
    runtime = StoreRuntime(settings)
    await runtime.start()
    bruto = _app(runtime).get("/api/conversations").text
    assert "s3cr3t" not in bruto
