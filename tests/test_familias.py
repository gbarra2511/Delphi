"""A familia de um assento de juri, e quando o painel NAO se sustenta.

Cada teste aqui corresponde a uma forma de montar um juri que parece valido e
nao e. Nenhuma delas levanta erro hoje: `JuryProtocol` exige chaves unicas de
jurado, e nada mais — sentar tres jurados da mesma familia passa em silencio, e
o relatorio reporta concordancia alta por construcao em vez de por acordo.
"""

import pytest

from delphi.familias import (
    Assento,
    colisoes,
    familia,
    painel_se_sustenta,
)


def test_a_familia_de_um_provedor_remoto_vem_da_TABELA():
    """Declarada, nunca inferida do nome do modelo.

    E a decisao registrada em `backends.py`: um mapa de modelo para familia
    envelhece em semanas, e o provedor nao. Claude e `anthropic` mesmo que o
    modelo mude de nome tres vezes no ano.
    """
    assert familia(Assento("Juiz A", provedor="anthropic")) == "anthropic"
    assert familia(Assento("Juiz B", provedor="gemini")) == "google"


def test_a_familia_de_um_modelo_LOCAL_vem_do_OLLAMA():
    """`ollama` na tabela e sentinela, nao familia.

    O Ollama serve Llama, Qwen, Mistral e o que se baixar — a familia e
    propriedade do MODELO, e o proprio Ollama a declara em
    `/api/tags -> details.family`. Continuar declarada por quem sabe, e nao
    inferida por nos de um mapa que envelhece.
    """
    assert familia(Assento("local-1", provedor="ollama", declarada="qwen2")) == "qwen2"
    assert familia(Assento("local-2", provedor="ollama", declarada="llama")) == "llama"


def test_modelo_local_sem_familia_declarada_e_None_e_nao_um_palpite():
    """`None` significa "nao da para afirmar", e a tela tem de dizer isso.

    Chutar pelo nome faria a sala aprovar um painel que pode estar
    correlacionado — o erro exato que o painel existe para evitar, na tela que
    o anuncia.
    """
    assert familia(Assento("misterio", provedor="ollama")) is None


def test_agregador_e_None_e_isso_NAO_pode_ser_sobrescrito():
    """A recusa e a informacao, e declarar por cima dela seria mentir.

    Num agregador nao se sabe qual provedor atendeu a chamada. Alguem poderia
    olhar o nome do modelo, ver `claude-sonnet` e declarar `anthropic` — e no
    dia em que o agregador rotear para outro peso, o painel viraria dois
    jurados iguais sem que nada mudasse na tela.
    """
    assert familia(Assento("via OpenRouter", provedor="openrouter")) is None
    assert (
        familia(Assento("via OpenRouter", provedor="openrouter", declarada="anthropic"))
        is None
    ), "a opacidade do agregador foi sobrescrita por uma declaracao"


def test_duas_familias_iguais_sao_uma_COLISAO_com_os_dois_nomes():
    """A colisao aponta os DOIS assentos, e nao so a familia.

    "Familia repetida: anthropic" manda a pessoa procurar qual dos tres
    assentos trocar. Os nomes dizem onde mexer.
    """
    achadas = colisoes(
        [
            Assento("Jurado I", provedor="anthropic"),
            Assento("Jurado II", provedor="openai"),
            Assento("Jurado III", provedor="anthropic"),
        ]
    )
    assert achadas == [("anthropic", "Jurado I", "Jurado III")]


def test_um_juri_de_familias_distintas_se_sustenta():
    jurados = [
        Assento("Jurado I", provedor="anthropic"),
        Assento("Jurado II", provedor="openai"),
        Assento("Jurado III", provedor="gemini"),
    ]
    ok, motivo = painel_se_sustenta(jurados, candidatos=[])
    assert ok, motivo
    assert motivo is None


def test_dois_desconhecidos_NAO_formam_painel():
    """Dois `None` podem ser a mesma familia ou nao — e por isso nao servem.

    E o caso sutil: nao ha colisao a apontar, porque nao se sabe. Mas "nao se
    sabe" nao e o mesmo que "sao diferentes", e o painel exige a afirmacao
    positiva de decorrelacao. Tratar desconhecido como distinto seria assumir o
    melhor caso exatamente onde o custo de errar e o resultado do estudo.
    """
    ok, motivo = painel_se_sustenta(
        [
            Assento("local-1", provedor="ollama"),
            Assento("local-2", provedor="ollama"),
        ],
        candidatos=[],
    )
    assert not ok
    assert "desconhecida" in motivo.lower()


def test_um_juri_LOCAL_de_familias_distintas_se_sustenta():
    """A lei e sobre FAMILIA, e nao sobre local x remoto.

    Um Llama local julgando candidatos Qwen satisfaz a regra por inteiro. A
    legenda que dizia "Ollama nao pode julgar" estava errada como regra — e
    fechava a unica porta que quem tem so um notebook consegue abrir.
    """
    ok, motivo = painel_se_sustenta(
        [
            Assento("juri-llama", provedor="ollama", declarada="llama"),
            Assento("juri-gemma", provedor="ollama", declarada="gemma"),
        ],
        candidatos=[Assento("cand-qwen", provedor="ollama", declarada="qwen2")],
    )
    assert ok, motivo


def test_jurado_da_mesma_familia_de_um_CANDIDATO_nao_serve():
    """Auto-preferencia de familia e o vies que o painel existe para separar.

    Um jurado Llama julgando um candidato Llama nao esta medindo qualidade: uma
    parte do que ele mede e afinidade com o proprio treino, e o relatorio nao
    tem como descontar isso depois.
    """
    ok, motivo = painel_se_sustenta(
        [
            Assento("juri-llama", provedor="ollama", declarada="llama"),
            Assento("juri-gemma", provedor="ollama", declarada="gemma"),
        ],
        candidatos=[Assento("cand-llama", provedor="ollama", declarada="llama")],
    )
    assert not ok
    assert "candidato" in motivo.lower()
    assert "llama" in motivo.lower()


def test_um_jurado_so_nao_e_painel_mas_tambem_nao_e_erro():
    """Um jurado e um juiz, e a tela tem de chamar pelo nome certo.

    Recusar seria pior: um juiz unico e um instrumento legitimo, so nao e um
    painel — e a diferenca aparece no relatorio, que sem painel nao tem
    concordancia entre jurados para medir.
    """
    ok, motivo = painel_se_sustenta(
        [Assento("Juiz", provedor="anthropic")], candidatos=[]
    )
    assert not ok
    assert "um jurado" in motivo.lower()


def test_provedor_desconhecido_levanta_em_vez_de_virar_None_silencioso():
    """Erro de digitacao em nome de provedor nao pode virar "familia desconhecida".

    Os dois produzem `None`, e as consequencias sao opostas: um e um fato sobre
    o modelo, o outro e um bug que faria o painel ser recusado por um motivo
    que nao existe.
    """
    with pytest.raises(KeyError):
        familia(Assento("torto", provedor="anthropicc"))


def test_CLAUDE_API_e_FOUNDRY_no_mesmo_juri_NAO_formam_painel():
    """O mesmo peso atras de duas portas nao sao dois jurados.

    E a armadilha mais convidativa que esta plataforma tem: o Foundry aparece na
    interface com outro nome, outra credencial e outro endereco, entao parece um
    provedor independente. Ele e um DEPLOYMENT de Claude.

    Sentado ao lado da Claude API, o painel de dois vira um jurado contado duas
    vezes — e o pior e que a concordancia entre eles sairia proxima de perfeita, o
    que a tela mostraria como acordo forte. Um numero alto por construcao e pior
    que numero nenhum, porque ele convence.

    A recusa vem da FAMILIA, que a tabela declara igual nos dois.
    """
    ok, motivo = painel_se_sustenta(
        [
            Assento("Claude API", provedor="anthropic"),
            Assento("Claude via Foundry", provedor="foundry"),
        ],
        candidatos=[],
    )
    assert not ok
    assert "anthropic" in motivo
    assert "Claude API" in motivo and "Claude via Foundry" in motivo, (
        "o motivo precisa apontar os DOIS assentos: com tres na tela, dizer so a "
        "familia manda a pessoa procurar qual trocar"
    )


def test_FOUNDRY_com_OPENAI_forma_painel():
    """A recusa e sobre familia igual, e nao sobre o Foundry ser Foundry."""
    ok, motivo = painel_se_sustenta(
        [
            Assento("Claude via Foundry", provedor="foundry"),
            Assento("OpenAI", provedor="openai"),
        ],
        candidatos=[],
    )
    assert ok, motivo
