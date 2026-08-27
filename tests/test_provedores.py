"""A tabela de provedores: o que ela guarda, e o que ela recusa guardar."""

from delphi.provedores import PROVEDORES, podem_ser_jurados, por_nome


def test_todo_provedor_remoto_tem_um_console_para_criar_a_chave():
    """O link e o que a tela entrega a quem NAO tem chave.

    Sem ele a tela resolve para quem ja tem — e quem ja tem nao precisa da
    tela. `ollama` e a excecao declarada: e local, nao ha console.
    """
    sem = [p.nome for p in PROVEDORES if not p.console and p.nome != "ollama"]
    assert sem == [], f"provedor sem console: {sem}"


def test_provedor_compativel_com_openai_tem_base_url():
    """`openai-compat` precisa de endereco; SDK proprio nao.

    A Anthropic usa SDK e por isso `base_url` e `None` — e nao "" nem o
    endereco REST, que confundiria quem for preencher a mao.
    """
    for p in PROVEDORES:
        if p.compativel_openai:
            assert p.base_url, f"{p.nome} e compativel e nao tem base_url"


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
    assert nomes == {"anthropic", "openai", "gemini", "mistral"}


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
