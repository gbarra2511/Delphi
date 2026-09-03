"""Configurar o Foundry pela interface — chave E recurso.

O Foundry ja funcionava como juiz: `detect_backend` cai nele quando
`ANTHROPIC_FOUNDRY_API_KEY` esta no ambiente, e nesta maquina e ele que julga. O
que faltava era ser CONFIGURAVEL: a lista de `/api/credentials` sai de
`delphi.backends.PROVIDERS`, que tem tres entradas, e o Foundry nao e uma delas —
entao a unica forma de ligar era `export` num shell e reiniciar o servidor, que e
exatamente a regra que esta plataforma abandonou.

## Por que ele nao cabe no fluxo de UMA chave

`guardar(provedor, chave)` grava uma variavel. O Foundry precisa de DUAS —
`ANTHROPIC_FOUNDRY_API_KEY` e `ANTHROPIC_FOUNDRY_RESOURCE` — e sem a segunda o
SDK levanta na primeira chamada, falando de variavel de ambiente para quem
acabou de preencher um formulario. Mesmo motivo do slot `compat`: quando faltam
dois campos, recusar no formulario troca um erro no meio do lote por um erro onde
a pessoa esta olhando.
"""

import os

import pytest


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    from delphi_app import credenciais

    monkeypatch.setattr(credenciais, "ARQUIVO", tmp_path / "credentials.json")
    variaveis = (
        "ANTHROPIC_FOUNDRY_API_KEY",
        "ANTHROPIC_FOUNDRY_RESOURCE",
        "ANTHROPIC_FOUNDRY_BASE_URL",
        "JUDGE_CLAUDE_MODEL",
    )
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


def test_guardar_o_foundry_grava_as_DUAS_variaveis(ambiente):
    ambiente.guardar_foundry("sk-foundry-teste", recurso="meu-recurso")

    assert os.environ["ANTHROPIC_FOUNDRY_API_KEY"] == "sk-foundry-teste"
    assert os.environ["ANTHROPIC_FOUNDRY_RESOURCE"] == "meu-recurso"


def test_guardar_o_foundry_aplica_o_nome_do_deployment(ambiente):
    ambiente.guardar_foundry(
        "sk-foundry-teste", recurso="meu-recurso", modelo="sonnet-poc"
    )

    assert os.environ["JUDGE_CLAUDE_MODEL"] == "sonnet-poc"
    assert ambiente.situacao_do_foundry().model == "sonnet-poc"


def test_sem_recurso_e_recusado_no_FORMULARIO(ambiente):
    """Sem `RESOURCE`, o SDK levanta na primeira chamada.

    A mensagem falaria de variavel de ambiente para quem acabou de preencher um
    formulario — e o formulario e o lugar onde ela ainda pode consertar.
    """
    with pytest.raises(ValueError, match="recurso|resource"):
        ambiente.guardar_foundry("sk-foundry-teste", recurso="")

    assert "ANTHROPIC_FOUNDRY_API_KEY" not in os.environ, (
        "gravou a chave e deixou o recurso faltando: o pior dos dois estados, "
        "porque `detect_backend` passa a ESCOLHER o Foundry e a falhar"
    )


def test_uma_URL_COMPLETA_no_lugar_do_recurso_e_aceita(ambiente):
    """`ANTHROPIC_FOUNDRY_BASE_URL` e a alternativa que o backend ja aceitava.

    Quem tem um endpoint proprio cola a URL; quem tem so o nome do recurso cola
    o nome. Exigir o nome de quem tem a URL faria a pessoa desmontar um endereco
    para a plataforma remontar.
    """
    ambiente.guardar_foundry(
        "sk-foundry-teste", recurso="https://meu.services.ai.azure.com"
    )

    assert os.environ["ANTHROPIC_FOUNDRY_BASE_URL"].startswith("https://")
    assert "ANTHROPIC_FOUNDRY_RESOURCE" not in os.environ, (
        "gravou os dois: com base URL e recurso juntos, qual vale depende da "
        "ordem de leitura do SDK, e isso nao pode ser decidido por acidente"
    )


def test_a_situacao_diz_o_que_esta_ligado_e_NUNCA_a_chave(ambiente):
    ambiente.guardar_foundry("sk-ESTA-CHAVE-NAO-PODE-VOLTAR", recurso="meu-recurso")
    s = ambiente.situacao_do_foundry()

    assert s.configured is True
    assert s.resource == "meu-recurso"
    assert "sk-ESTA-CHAVE" not in repr(s), "a chave apareceu na situacao"


def test_apagar_desliga_as_duas_variaveis(ambiente):
    ambiente.guardar_foundry("sk-foundry-teste", recurso="meu-recurso")
    s = ambiente.apagar_foundry()

    assert s.configured is False
    assert "ANTHROPIC_FOUNDRY_API_KEY" not in os.environ
    assert "ANTHROPIC_FOUNDRY_RESOURCE" not in os.environ


def test_o_que_estava_salvo_volta_no_BOOT(ambiente):
    """Sem isto, configurar pela tela valeria so ate reiniciar."""
    ambiente.guardar_foundry("sk-foundry-teste", recurso="meu-recurso")
    for n in (
        "ANTHROPIC_FOUNDRY_API_KEY",
        "ANTHROPIC_FOUNDRY_RESOURCE",
        "JUDGE_CLAUDE_MODEL",
    ):
        os.environ.pop(n, None)

    ambiente.carregar_do_disco()

    assert os.environ["ANTHROPIC_FOUNDRY_API_KEY"] == "sk-foundry-teste"
    assert os.environ["ANTHROPIC_FOUNDRY_RESOURCE"] == "meu-recurso"
    assert os.environ["JUDGE_CLAUDE_MODEL"] == "claude-sonnet-5"


def test_o_ARQUIVO_ganha_do_shell_tambem_no_foundry(ambiente):
    """UMA regra de precedencia para a plataforma inteira, nao duas.

    Este teste dizia o contrario ate a regra virar — ver a nota do modulo
    `credenciais`. Duas regras de precedencia divergiriam, e a divergencia
    apareceria como "configurei e nao pegou" em metade dos provedores.
    """
    ambiente.guardar_foundry("da-tela", recurso="recurso-da-tela")
    os.environ["ANTHROPIC_FOUNDRY_API_KEY"] = "do-shell"

    ambiente.carregar_do_disco()

    assert os.environ["ANTHROPIC_FOUNDRY_API_KEY"] == "da-tela"
