"""O assento LOCAL do juri, e onde o Ollama mora.

Um juri numa maquina so e o unico que quem tem um notebook consegue montar: sao
dois modelos de familias diferentes no disco, sem chave nenhuma. A lei do painel
e sobre FAMILIA, e um Llama local julgando candidatos Qwen a satisfaz por
inteiro — mas `build_backend` nao sabia construir esse assento.
"""

import os

import pytest

from delphi.backends import JudgeError, build_backend, ollama_base_url


@pytest.fixture
def sem_ollama_host():
    """`OLLAMA_HOST` restaurado na mao — ver a nota de vazamento em test_api_edges."""
    antes = os.environ.get("OLLAMA_HOST")
    os.environ.pop("OLLAMA_HOST", None)
    try:
        yield
    finally:
        if antes is None:
            os.environ.pop("OLLAMA_HOST", None)
        else:
            os.environ["OLLAMA_HOST"] = antes


def test_um_assento_local_e_um_backend_compativel_apontado_para_o_ollama(sem_ollama_host):
    """O Ollama fala `chat/completions` em `/v1`, entao nao ha backend novo.

    E o que torna o juri local barato: `OpenAICompatBackend` aceita qualquer
    base URL, e a validacao do veredito e feita com Pydantic do lado do cliente
    de qualquer forma — um provedor que ignore `response_format` falha alto em
    vez de passar texto livre.
    """
    b = build_backend("ollama", model="gemma3:4b")
    assert b.base_url == "http://localhost:11434/v1"
    assert b.model == "gemma3:4b"


def test_um_assento_local_SEM_modelo_e_erro_e_nao_um_padrao(sem_ollama_host):
    """Nao ha modelo padrao para um assento de juri, e inventar um seria pior.

    E a regra que `build_backend` ja carrega: um assento que pediu Gemini e
    recebeu Claude porque era o que estava configurado destroi a independencia
    que e a razao de o painel existir, e faz isso em silencio. Localmente o
    risco e o mesmo — cair num modelo qualquer do disco poria no painel um
    jurado que ninguem escolheu, possivelmente da familia do candidato.
    """
    with pytest.raises(JudgeError, match="model"):
        build_backend("ollama")


def test_OLLAMA_HOST_e_respeitado_e_aceita_endereco_sem_esquema(sem_ollama_host):
    """`OLLAMA_HOST=127.0.0.1:11435` e a forma que o proprio Ollama documenta.

    Quem roda o Ollama em outra porta, ou noutra maquina da rede, nao conseguia
    usar a plataforma — e a incoerencia era visivel: `OLLAMA_MODELS` era
    honrado e o host nao.
    """
    os.environ["OLLAMA_HOST"] = "127.0.0.1:11435"
    assert ollama_base_url() == "http://127.0.0.1:11435/v1"
    assert build_backend("ollama", model="x").base_url == "http://127.0.0.1:11435/v1"


def test_OLLAMA_HOST_com_esquema_nao_ganha_um_segundo(sem_ollama_host):
    os.environ["OLLAMA_HOST"] = "https://gpu-box.local:11434"
    assert ollama_base_url() == "https://gpu-box.local:11434/v1"


def test_uma_barra_sobrando_no_fim_nao_vira_barra_dupla(sem_ollama_host):
    """`http://host:11434/` + `/v1` daria `//v1`, e o 404 sairia do provedor.

    Erro de configuracao que aparece como falha do juiz tres telas adiante.
    """
    os.environ["OLLAMA_HOST"] = "http://localhost:11434/"
    assert ollama_base_url() == "http://localhost:11434/v1"


def test_existe_UM_dono_do_endereco_do_ollama():
    """A porta 11434 aparece uma vez no codigo, e nao quatro.

    Estava em tres lugares — `setup.py`, `runtime/ollama.py` e a tabela de
    provedores — e cada um lia (ou nao lia) a variavel de ambiente por conta
    propria. Tres copias de um endereco divergem em silencio: a listagem de
    modelos acharia o Ollama e o juri nao, ou o contrario, e o sintoma seria
    "funciona em metade da tela".
    """
    from pathlib import Path

    raiz = Path(__file__).resolve().parent.parent / "src"
    ofensores = []
    for arquivo in raiz.rglob("*.py"):
        texto = arquivo.read_text(encoding="utf-8")
        # Ignora comentario e docstring: a explicacao cita o endereco, e acusar
        # a explicacao seria o incentivo errado.
        codigo = "\n".join(
            linha for linha in texto.splitlines() if not linha.lstrip().startswith(("#", "*"))
        )
        if "11434" in codigo:
            ofensores.append(arquivo.relative_to(raiz).as_posix())

    assert ofensores == ["delphi/backends.py"], (
        f"o endereco do Ollama aparece em {ofensores}; o dono e "
        "`delphi.backends.ollama_base_url`"
    )
