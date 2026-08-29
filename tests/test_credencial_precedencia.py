"""Quem ganha no boot: o que a pessoa salvou pela tela, ou o export do shell.

## A regra virou, e o motivo da virada

Era "o shell ganha do arquivo", com este argumento: quem exportou fez a escolha
mais explicita das duas, e uma sessao de estudo que precisa de uma chave
especifica nao pode ser trocada em silencio por algo salvo semanas atras.

O argumento importava. O que ele nao considerou e que **esta plataforma e local e
de um usuario so**: "o shell" e "a tela" sao a MESMA pessoa. A regra foi importada
de um mundo onde o ambiente e de quem opera o servidor e a interface e de quem
usa — e aqui os dois sao voce, com os seus modelos.

O efeito pratico era o pior possivel: a pessoa colava a chave na tela, via
funcionar, reiniciava, e a plataforma ignorava a escolha dela em favor de um
export esquecido em `.zshrc` — sem dizer nada.

## O que a regra antiga protegia de verdade, e o que fica

Ela protegia contra TROCA SILENCIOSA. Isso continua valendo, e agora nos dois
sentidos: quando o arquivo ganha de uma variavel de ambiente presente, a situacao
diz que ha uma variavel SOMBREADA. Inverter a precedencia sem isso trocaria um
silencio por outro.
"""

import os

import pytest


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    from delphi_app import credenciais

    monkeypatch.setattr(credenciais, "ARQUIVO", tmp_path / "credentials.json")
    variaveis = ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY")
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


def test_o_que_a_PESSOA_salvou_pela_tela_ganha_no_boot(ambiente):
    """Era o contrario, e o contrario ignorava a escolha dela em silencio."""
    ambiente.guardar("openai", "da-tela")
    os.environ["OPENAI_API_KEY"] = "do-shell-esquecido"

    ambiente.carregar_do_disco()

    assert os.environ["OPENAI_API_KEY"] == "da-tela", (
        "a chave salva pela plataforma foi descartada em favor de um export do "
        "shell — que numa ferramenta local e a mesma pessoa, mais antiga"
    )


def test_a_variavel_SOMBREADA_aparece_na_situacao(ambiente):
    """Inverter a precedencia sem dizer trocaria um silencio por outro.

    O que a regra antiga protegia era contra troca silenciosa, e isso continua
    valendo: quem tem um export ativo precisa poder ver que ele NAO esta em uso.
    """
    ambiente.guardar("openai", "da-tela")
    os.environ["OPENAI_API_KEY"] = "do-shell"
    ambiente.carregar_do_disco()

    s = {x.provider: x for x in ambiente.situacao()}["openai"]
    assert s.source == "file"
    assert s.shadowing is True, (
        "ha um export do shell que a plataforma passou a ignorar, e a tela "
        "precisa dizer isso"
    )
    assert "do-shell" not in repr(s), "o valor sombreado nao pode vazar"


def test_SEM_arquivo_o_shell_continua_valendo(ambiente):
    """Nada muda para quem so usa `export`. A precedencia so decide EMPATE."""
    os.environ["OPENAI_API_KEY"] = "do-shell"
    ambiente.carregar_do_disco()

    assert os.environ["OPENAI_API_KEY"] == "do-shell"
    s = {x.provider: x for x in ambiente.situacao()}["openai"]
    assert s.source == "shell"
    assert s.shadowing is False


def test_sem_export_e_sem_sombra_a_situacao_e_limpa(ambiente):
    ambiente.guardar("openai", "da-tela")
    s = {x.provider: x for x in ambiente.situacao()}["openai"]
    assert s.source == "file"
    assert s.shadowing is False


def test_o_MESMO_valor_nos_dois_lugares_nao_e_sombra(ambiente):
    """Sombra e DIVERGENCIA, nao coincidencia.

    Quem salvou pela tela e depois exportou a mesma chave no shell nao tem
    conflito nenhum — avisar ali seria alarme sobre nada, e alarme sobre nada
    ensina a ignorar alarme.
    """
    ambiente.guardar("openai", "a-mesma")
    os.environ["OPENAI_API_KEY"] = "a-mesma"
    ambiente.carregar_do_disco()

    s = {x.provider: x for x in ambiente.situacao()}["openai"]
    assert s.shadowing is False


def test_o_FOUNDRY_segue_a_mesma_precedencia(ambiente, monkeypatch):
    """Uma regra de precedencia, nao duas. Duas divergiriam."""
    for n in ("ANTHROPIC_FOUNDRY_API_KEY", "ANTHROPIC_FOUNDRY_RESOURCE"):
        monkeypatch.delenv(n, raising=False)

    ambiente.guardar_foundry("da-tela", recurso="recurso-da-tela")
    os.environ["ANTHROPIC_FOUNDRY_API_KEY"] = "do-shell"
    ambiente.carregar_do_disco()

    assert os.environ["ANTHROPIC_FOUNDRY_API_KEY"] == "da-tela"
