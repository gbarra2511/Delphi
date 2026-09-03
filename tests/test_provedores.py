"""A tabela de provedores: o que ela guarda, e o que ela recusa guardar."""

from delphi.provedores import PROVEDORES, podem_ser_jurados, por_nome


def test_todo_provedor_remoto_tem_um_console_para_criar_a_chave():
    """O link e o que a tela entrega a quem NAO tem chave.

    Sem ele a tela resolve para quem ja tem — e quem ja tem nao precisa da
    tela. `ollama` e a excecao declarada: e local, nao ha console.
    """
    sem = [p.nome for p in PROVEDORES if not p.console and p.nome != "ollama"]
    assert sem == [], f"provedor sem console: {sem}"


def test_provedor_compativel_com_openai_tem_base_url_ou_endpoint_por_recurso():
    """`openai-compat` precisa de endereco conhecido ou informado pelo usuario.

    A Anthropic usa SDK e por isso `base_url` e `None` — e nao "" nem o
    endereco REST, que confundiria quem for preencher a mao.
    """
    for p in PROVEDORES:
        if p.compativel_openai:
            assert p.base_url or p.nome == "foundry-openai", (
                f"{p.nome} e compativel e nao tem base_url"
            )


def test_agregador_nao_declara_familia_e_isso_e_uma_RECUSA():
    """A lei do juri exige familias distintas.

    Num agregador nao se sabe qual provedor atendeu a chamada, entao dois
    "jurados diferentes" podem ser o mesmo peso — e a concordancia entre eles,
    que o relatorio mede, sairia alta por construcao. `familia = None` e a
    forma de a interface RECUSAR agregador como jurado.
    """
    assert por_nome("openrouter").familia is None
    assert por_nome("groq").familia is None
    assert por_nome("anthropic").familia == "anthropic"
    assert por_nome("gemini").familia == "google"


def test_podem_ser_jurados_exclui_agregador_e_local():
    """Agregador por opacidade; `local` porque a familia sai do MODELO.

    Ollama serve Llama, Qwen, Mistral e o que se baixar — a familia dele nao e
    propriedade do provedor, e por isso ele nao entra nesta lista por nome.
    """
    nomes = {p.nome for p in podem_ser_jurados()}
    assert nomes == {
        "anthropic",
        "foundry",
        "foundry-openai",
        "openai",
        "gemini",
        "mistral",
    }

    # `foundry` entra porque a familia dele E declarada — e e a MESMA da
    # Anthropic. Poder sentar nao significa poder sentar JUNTO: dois assentos com
    # familia igual sao um jurado contado duas vezes, e quem recusa isso e
    # `familias.painel_se_sustenta`, nao esta lista.
    from delphi.provedores import por_nome

    assert por_nome("foundry").familia == por_nome("anthropic").familia


def test_a_tabela_NAO_guarda_preco_nem_limite_de_taxa():
    """Os dois envelhecem em semanas, e envelhecer sobre dinheiro e o pior.

    Uma tela que afirma "5 milhoes de tokens por dia" fica errada sem ninguem
    editar. A interface LINKA para o console; a autoridade sobre o termo fica
    com quem a tem.
    """
    proibidos = {"preco", "price", "limite", "rate_limit", "tokens_por_dia"}
    for p in PROVEDORES:
        assert proibidos.isdisjoint(vars(p)), f"{p.nome} guarda termo que envelhece"


def test_a_data_de_conferencia_existe():
    """Endereco de console muda. A data diz o quanto confiar na tabela."""
    from delphi.provedores import CONFERIDO_EM

    assert CONFERIDO_EM.count("-") == 2


def test_o_FOUNDRY_esta_na_tabela_com_o_console_certo():
    """A chave do Foundry nasce no portal da Azure AI, e nao no console da Anthropic.

    Sem o endereco, "configure sua chave do Foundry" nao instrui: quem procura no
    `console.anthropic.com` nao encontra, porque o recurso e da Azure.
    """
    from delphi.provedores import por_nome

    f = por_nome("foundry")
    assert "azure" in f.console.lower() or "ai.azure" in f.console
    assert f.compativel_openai is False, (
        "o Foundry Claude usa o SDK da Anthropic (`AnthropicFoundry`), nao "
        "`chat/completions`"
    )


def test_o_FOUNDRY_TEM_A_FAMILIA_DA_ANTHROPIC_e_isso_e_o_ponto():
    """Foundry e um DEPLOYMENT de Claude, e nao uma familia nova.

    E a correcao mais importante desta entrada. Se `familia` fosse `"foundry"`, a
    lei do painel aprovaria um juri com Claude API e Claude via Foundry como se
    fossem dois jurados independentes — e eles sao o MESMO modelo atras de duas
    portas. O erro correlacionado seria total, a concordancia entre eles sairia
    perfeita, e o relatorio mostraria isso como acordo.

    O componente `JudgeProviders` ja dizia isso em comentario; agora a tabela
    afirma.
    """
    from delphi.provedores import por_nome

    assert por_nome("foundry").familia == "anthropic"
    assert por_nome("foundry").familia == por_nome("anthropic").familia


def test_o_FOUNDRY_pode_ser_jurado():
    """Ele tem familia declarada, entao ocupa assento — como qualquer outro."""
    from delphi.provedores import podem_ser_jurados

    assert "foundry" in {p.nome for p in podem_ser_jurados()}


def test_o_FOUNDRY_OPENAI_tem_familia_openai_e_endpoint_por_recurso():
    f = por_nome("foundry-openai")
    assert f.compativel_openai is True
    assert f.base_url is None
    assert f.familia == "openai"
    assert "foundry-openai" in {p.nome for p in podem_ser_jurados()}
