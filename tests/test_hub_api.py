"""As rotas de busca no hub. Somente leitura: nada daqui baixa nada."""

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from delphi_app import hub
from delphi_app.hub_api import create_hub_router


def _cliente(monkeypatch, *, repos=None, quants=None, gated=False, explode=None):
    if explode:
        monkeypatch.setattr(hub, "buscar", explode)
        monkeypatch.setattr(hub, "arquivos", explode)
    else:
        monkeypatch.setattr(hub, "buscar", lambda *a, **k: repos or [])
        monkeypatch.setattr(hub, "arquivos", lambda repo: (quants or [], gated))

    app = FastAPI()
    app.include_router(create_hub_router())
    return TestClient(app, raise_server_exceptions=False)


def test_a_busca_devolve_o_repositorio_e_se_ele_e_gated(monkeypatch):
    cliente = _cliente(
        monkeypatch,
        repos=[hub.Repositorio(id="bartowski/Qwen3-4B-GGUF", downloads=900, gated=False)],
    )
    assert cliente.get("/api/hub/search?q=qwen").json() == [
        {"id": "bartowski/Qwen3-4B-GGUF", "downloads": 900, "gated": False}
    ]


def test_cada_quantizacao_JA_VEM_com_o_nome_do_pull(monkeypatch):
    """A tela nao monta string.

    Montar `hf.co/{repo}:{quant}` no frontend duplicaria a regra em duas
    linguagens, e a duplicada seria a que ninguem testa. O servidor devolve o
    nome pronto, e a tela repassa para `POST /api/setup/pull`.
    """
    cliente = _cliente(
        monkeypatch,
        quants=[hub.Quantizacao(arquivo="Q.Q4_K_M.gguf", rotulo="Q4_K_M")],
    )
    corpo = cliente.get("/api/hub/files?repo=bartowski/Qwen3-4B-GGUF").json()
    assert corpo["quants"][0]["pull"] == "hf.co/bartowski/Qwen3-4B-GGUF:Q4_K_M"


def test_repositorio_gated_e_reportado_no_arquivo_tambem(monkeypatch):
    """A busca pode nao saber; a consulta ao repositorio sabe.

    O campo `gated` da listagem vem ausente com frequencia. Reportar de novo
    aqui e o que garante o aviso antes do clique.
    """
    cliente = _cliente(monkeypatch, quants=[], gated=True)
    assert cliente.get("/api/hub/files?repo=meta-llama/Llama-3.1-8B").json()["gated"]


@pytest.mark.parametrize("rota", ["/api/hub/search?q=x", "/api/hub/files?repo=abc"])
def test_hub_fora_do_ar_e_502_e_nao_500(monkeypatch, rota):
    """O Hugging Face indisponivel nao e o servidor quebrado.

    500 le como "o Delphi caiu" e manda a pessoa procurar no lugar errado —
    reiniciar o servidor, olhar log local — quando o problema esta na rede.
    """
    def explode(*a, **k):
        raise httpx.ConnectError("sem rede")

    assert _cliente(monkeypatch, explode=explode).get(rota).status_code == 502


def test_repo_curto_e_recusado_antes_de_sair_da_maquina(monkeypatch):
    """`repo=` vazio geraria uma chamada ao HF que vai falhar de todo jeito."""
    cliente = _cliente(monkeypatch)
    assert cliente.get("/api/hub/files?repo=ab").status_code == 422
