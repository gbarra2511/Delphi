"""Conectar um agregador sem saber a base URL."""

import os

import pytest


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    from delphi_app import credenciais

    monkeypatch.setattr(credenciais, "ARQUIVO", tmp_path / "credentials.json")
    variaveis = ("JUDGE_BASE_URL", "JUDGE_API_KEY", "JUDGE_MODEL")
    antes = {n: os.environ.get(n) for n in variaveis}
    for n in variaveis:
        os.environ.pop(n, None)
    try:
        yield credenciais
    finally:
        for n, v in antes.items():
            if v is None:
                os.environ.pop(n, None)
            else:
                os.environ[n] = v


def test_conectar_openrouter_preenche_a_base_url_SOZINHO(ambiente):
    """A pessoa cola a chave e escolhe o provedor. Nada mais.

    Hoje conectar um agregador exige saber que a base URL do OpenRouter e
    `https://openrouter.ai/api/v1` — e isso esta no console dele, a tres
    cliques de distancia, num lugar que quem esta comecando nao sabe procurar.

    A tabela de provedores JA tem o endereco. Pedir para digitar seria pedir
    para copiar um dado que o Delphi possui.
    """
    ambiente.guardar_compat("openrouter", "sk-or-teste", modelo="meta-llama/llama-3.1-8b-instruct:free")

    assert os.environ["JUDGE_BASE_URL"] == "https://openrouter.ai/api/v1"
    assert os.environ["JUDGE_API_KEY"] == "sk-or-teste"
    assert os.environ["JUDGE_MODEL"] == "meta-llama/llama-3.1-8b-instruct:free"


def test_o_provedor_precisa_ser_compativel_com_openai(ambiente):
    """A Anthropic usa SDK proprio: nao ha base URL para preencher.

    Aceitar aqui gravaria `JUDGE_BASE_URL=None` e o erro apareceria na primeira
    chamada, com mensagem sobre variavel faltando em vez de sobre a escolha.
    """
    with pytest.raises(ValueError, match="SDK"):
        ambiente.guardar_compat("anthropic", "sk-ant-teste", modelo="claude-sonnet-5")


def test_provedor_desconhecido_e_KeyError(ambiente):
    with pytest.raises(KeyError):
        ambiente.guardar_compat("inventado", "chave", modelo="m")


def test_modelo_vazio_e_recusado(ambiente):
    """Sem modelo o backend `compat` levanta na primeira chamada.

    Recusar aqui troca um erro no meio do lote por um erro no formulario.
    """
    with pytest.raises(ValueError, match="modelo"):
        ambiente.guardar_compat("groq", "gsk-teste", modelo="  ")


def test_a_situacao_do_compat_diz_QUAL_provedor_esta_ligado(ambiente):
    """`JUDGE_BASE_URL` sozinho nao diz nada a quem le a tela.

    Guardar qual provedor foi escolhido e o que permite a tela dizer
    "OpenRouter, ligado" em vez de "compat, configurado".
    """
    ambiente.guardar_compat("groq", "gsk-teste", modelo="llama-3.1-8b-instant")
    s = ambiente.situacao_do_compat()
    assert s.provider == "groq"
    assert s.configured is True
    assert s.model == "llama-3.1-8b-instant"


def test_endpoint_e_chave_sem_modelo_nao_formam_um_slot_pronto(ambiente):
    os.environ["JUDGE_BASE_URL"] = "https://example.invalid/openai/v1"
    os.environ["JUDGE_API_KEY"] = "chave"

    assert ambiente.situacao_do_compat().configured is False


def test_a_chave_do_compat_nunca_volta_na_situacao(ambiente):
    """A mesma regra do resto: entra e nao sai."""
    ambiente.guardar_compat("groq", "gsk-SEGREDO", modelo="m")
    assert "gsk-SEGREDO" not in repr(ambiente.situacao_do_compat())


def test_foundry_openai_aceita_endpoint_do_recurso(ambiente):
    ambiente.guardar_compat(
        "foundry-openai",
        "chave-foundry",
        modelo="gpt-sol",
        base_url="https://recurso.services.ai.azure.com/models/",
    )

    assert os.environ["JUDGE_BASE_URL"] == (
        "https://recurso.services.ai.azure.com/models"
    )
    assert ambiente.situacao_do_compat().provider == "foundry-openai"


def test_foundry_openai_recusa_endpoint_ausente(ambiente):
    with pytest.raises(ValueError, match="URL base"):
        ambiente.guardar_compat(
            "foundry-openai", "chave-foundry", modelo="gpt-sol"
        )
