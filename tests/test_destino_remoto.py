"""O destino remoto: o perfil declara PREFERENCIA, a maquina resolve.

## O defeito de produto

`profile.yaml` cravava `remote.backend: anthropic`. Num projeto local e open
source isso e defeito de fabrica: quem escreveu o perfil tinha uma credencial, e
quem baixa tem outra. Uma pessoa tem Foundry, a maioria tem a API da Anthropic,
outra tem OpenAI — e o MESMO perfil precisa servir aos tres, senao a primeira
coisa que a plataforma faz e recusar de trabalhar.

## E as duas metades da plataforma discordavam

`delphi remote` (lote) chamava `detect_backend()` — ele JA rodava com qualquer
credencial disponivel, ignorando o `backend` declarado. O Relay (ao vivo) chamava
`build_backend(perfil.remote.backend)` — exigia o backend exato.

O resultado: na maquina onde so existe a credencial do Foundry, o lote geraria e
a tela diria "sem destino remoto". Duas respostas para a mesma pergunta, e a
divergencia so aparece para quem usa as duas.

## O que a resolucao NAO pode fazer

Escolher em silencio. A identidade do destino remoto e parte da medicao: o run
tem de registrar QUEM respondeu, nao quem foi pedido. Preferencia atendida e
preferencia substituida sao fatos diferentes, e `BackendInfo` carrega os dois.
"""

import os

import pytest

from delphi.backends import resolver_remoto


@pytest.fixture
def sem_credenciais():
    nomes = (
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "OPENAI_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "ANTHROPIC_FOUNDRY_API_KEY",
        "ANTHROPIC_FOUNDRY_RESOURCE",
        "JUDGE_PROVIDER",
        "JUDGE_BASE_URL",
        "JUDGE_API_KEY",
        "JUDGE_MODEL",
    )
    antes = {n: os.environ.get(n) for n in nomes}
    for n in nomes:
        os.environ.pop(n, None)
    try:
        yield
    finally:
        for n, v in antes.items():
            if v is None:
                os.environ.pop(n, None)
            else:
                os.environ[n] = v


def test_a_preferencia_do_perfil_e_atendida_quando_da(sem_credenciais):
    """Declarar continua valendo: o perfil pede e a maquina entrega."""
    os.environ["ANTHROPIC_API_KEY"] = "sk-a"
    os.environ["OPENAI_API_KEY"] = "sk-o"

    info = resolver_remoto("anthropic", "claude-sonnet-5")
    assert info.provider == "anthropic"
    assert info.backend is not None
    assert info.substituiu is None, "nao houve substituicao"


def test_preferencia_INDISPONIVEL_cai_no_que_existe_e_DIZ(sem_credenciais):
    """O caso da vida real: perfil pede Anthropic, maquina tem Foundry.

    Recusar seria o comportamento antigo do Relay, e ele torna o perfil de
    referencia inutilizavel para quem nao tem exatamente a credencial de quem o
    escreveu. Cair em silencio seria pior: a identidade do destino remoto e parte
    da medicao.
    """
    os.environ["ANTHROPIC_FOUNDRY_API_KEY"] = "sk-f"
    os.environ["ANTHROPIC_FOUNDRY_RESOURCE"] = "meu-recurso"

    info = resolver_remoto("anthropic", "claude-sonnet-5")
    assert info.backend is not None, "recusou tendo credencial de sobra"
    assert info.provider == "foundry-claude"
    assert info.substituiu == "anthropic", (
        "a substituicao precisa ser um FATO no informe, e nao um silencio: o run "
        "registra quem respondeu, nao quem foi pedido"
    )


def test_sem_preferencia_a_precedencia_decide(sem_credenciais):
    """Perfil que nao declara backend continua funcionando."""
    os.environ["OPENAI_API_KEY"] = "sk-o"
    info = resolver_remoto(None, "gpt-5")
    assert info.provider == "openai"
    assert info.substituiu is None


def test_SEM_credencial_nenhuma_o_motivo_diz_o_que_SERVIRIA(sem_credenciais):
    """"Sem destino remoto" nao instrui; a lista de variaveis instrui.

    Quem esta nesta situacao nao sabe qual provedor a plataforma aceita — e
    descobrir isso lendo codigo e o que a mensagem existe para evitar.
    """
    info = resolver_remoto("anthropic", "claude-sonnet-5")
    assert info.backend is None
    assert "ANTHROPIC_API_KEY" in info.reason
    assert "OPENAI_API_KEY" in info.reason
    assert "FOUNDRY" in info.reason


def test_o_modelo_declarado_e_respeitado_quando_o_provedor_bate(sem_credenciais):
    os.environ["ANTHROPIC_API_KEY"] = "sk-a"
    info = resolver_remoto("anthropic", "claude-opus-4")
    assert info.model == "claude-opus-4"


def test_na_SUBSTITUICAO_o_modelo_do_perfil_NAO_e_forcado(sem_credenciais):
    """`claude-sonnet-5` num backend da OpenAI seria um 404 do provedor.

    O modelo pertence ao provedor. Forcar o nome declarado num substituto
    produziria um erro que fala de modelo inexistente, tres passos depois de a
    substituicao ter acontecido em silencio.
    """
    os.environ["OPENAI_API_KEY"] = "sk-o"
    info = resolver_remoto("anthropic", "claude-sonnet-5")

    assert info.provider == "openai"
    assert info.substituiu == "anthropic"
    assert "claude" not in (info.model or "").lower(), (
        f"levou o modelo do perfil ({info.model}) para outro provedor"
    )


def test_a_TABELA_DE_PRECO_deixa_de_descrever_o_que_respondeu(sem_credenciais):
    """Substituicao entre FORNECEDORES torna o preco do perfil uma mentira.

    A tabela vem do perfil com fonte e data — e deliberado: preco e dado do
    estudo, nao constante de codigo. Mas ela descreve o modelo DECLARADO. Se a
    maquina resolve para outro fornecedor, `deferral.py` calcula a economia com
    numeros de um provedor que nao respondeu.

    Entre DEPLOYMENTS do mesmo modelo (Claude API e Foundry) o preco pode diferir,
    mas o modelo e o mesmo; entre fornecedores diferentes nao ha relacao nenhuma.
    A distincao que importa e a FAMILIA, e ela e quem decide se a tabela ainda
    descreve algo.

    Este teste nao conserta o preco — nao ha como. Ele fixa que a substituicao
    entre familias e DETECTAVEL, para quem calcula economia poder recusar em vez
    de somar numeros errados.
    """
    from delphi.backends import FAMILY_OF

    os.environ["OPENAI_API_KEY"] = "sk-o"
    info = resolver_remoto("anthropic", "claude-sonnet-5")

    assert info.substituiu == "anthropic"
    assert FAMILY_OF[info.provider] != FAMILY_OF[info.substituiu], (
        "familias diferentes: a tabela de preco do perfil descreve um modelo que "
        "nao respondeu"
    )


def test_entre_DEPLOYMENTS_do_mesmo_modelo_a_familia_se_mantem(sem_credenciais):
    """Claude API e Foundry: mesma familia, mesmo modelo, outra porta.

    E o caso da maquina onde isto foi desenvolvido, e o que separa "substituicao
    inofensiva" de "preco virou ficcao".
    """
    from delphi.backends import FAMILY_OF

    os.environ["ANTHROPIC_FOUNDRY_API_KEY"] = "sk-f"
    os.environ["ANTHROPIC_FOUNDRY_RESOURCE"] = "meu-recurso"
    info = resolver_remoto("anthropic", "claude-sonnet-5")

    assert info.provider == "foundry-claude"
    # `foundry-claude` nao esta em `PROVIDERS`, entao a familia sai da tabela de
    # `delphi.provedores`, que declara `anthropic` para ele.
    from delphi.provedores import por_nome

    assert por_nome("foundry").familia == FAMILY_OF["anthropic"]
