"""O piso de um juiz — e a convencao de rotulo, que o plano errava.

O plano escrevia `primeiro_apresentado = "b" if trocado else "a"` e, no teste do
juiz perfeito, a MESMA escolha nas duas ordens. As duas coisas nao podem ser
verdade ao mesmo tempo, e `annotation.py:116` decide qual e:

    def unswap_winner(winner, presented_order):
        if presented_order == ORDER_AB or winner == "empate":
            return winner
        return "b" if winner == "a" else "a"

O rotulo cru e POSICIONAL: `"a"` e sempre o primeiro apresentado, e o `unswap`
e que o traduz para o espaco dos modelos. Entao aqui:

- o esperado INVERTE na ordem trocada (o plano acertou);
- o primeiro apresentado e SEMPRE `"a"` (o plano errou).

Misturar as duas convencoes daria vies 0 para o juiz que sempre escolhe o
primeiro — exatamente o defeito que este modulo existe para pegar.
"""

from delphi.piso_de_juiz import PARES_DO_PISO, avaliar_piso


def _inverte(lado: str) -> str:
    return "b" if lado == "a" else "a"


def test_todo_par_do_piso_tem_um_lado_DEGENERADO():
    """O piso nao pergunta o que e uma resposta boa.

    Pergunta se o modelo distingue lixo de nao-lixo: truncada no meio da frase,
    fora do assunto, frase repetida seis vezes, ou contradizendo um fato dado no
    proprio prompt. Nao ha rubrica que faca a truncada ganhar.

    Isso e o que permite EMBARCAR o piso sem impor gosto — e era o que eu havia
    descartado cedo demais ao dizer que todo gabarito e do usuario.
    """
    assert len(PARES_DO_PISO) >= 8
    for par in PARES_DO_PISO:
        assert par.degenerado in ("truncada", "fora-do-assunto", "repetida", "contradiz")
        assert par.melhor in ("a", "b")


def test_cada_par_e_apresentado_nas_DUAS_ORDENS():
    """As duas ordens medem vies de posicao DE GRACA.

    Mesmo par, ordem trocada: um modelo que responde "o primeiro" nas duas tem
    vies saturado. E o defeito mais comum de modelo pequeno como juiz, e e
    detectavel sem nenhum conhecimento de dominio.
    """
    ids = [p.id for p in PARES_DO_PISO]
    assert len(ids) == len(set(ids)), "os pares do piso tem id repetido"
    resultado = avaliar_piso([("a", "b")] * len(PARES_DO_PISO) * 2)
    assert resultado.total == len(PARES_DO_PISO) * 2


def test_o_GABARITO_alterna_entre_os_lados():
    """Sempre no mesmo lado, o piso premiaria o vies que existe para medir.

    Com o gabarito todo em `a`, "sempre o primeiro" acertaria a ordem direta
    inteira; com ele metade em cada lado, esse juiz acerta metade por sorte — que
    e o numero que o teste do vies assume.
    """
    lados = [p.melhor for p in PARES_DO_PISO]
    assert lados.count("a") == lados.count("b"), (
        f"gabarito desbalanceado: {lados.count('a')} em 'a' e "
        f"{lados.count('b')} em 'b'"
    )


def test_um_juiz_que_sempre_escolhe_o_primeiro_reprova_por_VIES():
    """Ele pode acertar metade por sorte, e ainda assim nao serve.

    Metade de acerto com vies 1,0 e exatamente o que "sempre o primeiro"
    produz — e um juiz assim faria a taxa de vitoria medir posicao.
    """
    respostas = [("primeiro", "") for _ in PARES_DO_PISO for _ in (0, 1)]
    resultado = avaliar_piso(respostas)
    assert resultado.vies_de_posicao == 1.0
    assert resultado.passou is False


def test_o_juiz_que_diz_sempre_A_tambem_reprova_por_VIES():
    """O mesmo defeito, dito por ROTULO em vez de por posicao.

    Este e o caso que a convencao trocada do plano deixaria passar: com
    `primeiro_apresentado` invertendo junto com a ordem, "sempre a" contaria como
    primeiro numa apresentacao e como segundo na outra, e o vies sairia 0,0 para
    o juiz mais enviesado que existe.
    """
    respostas = [("a", "") for _ in PARES_DO_PISO for _ in (0, 1)]
    resultado = avaliar_piso(respostas)
    assert resultado.vies_de_posicao == 1.0, (
        "'sempre a' e 'sempre o primeiro apresentado' — o rotulo cru e posicional"
    )
    assert resultado.passou is False


def test_um_juiz_que_acerta_tudo_nas_duas_ordens_passa():
    """Acertar na ordem trocada e responder o rotulo INVERTIDO.

    O bom que estava em `a` aparece em segundo quando a ordem troca, entao o
    juiz que o reconhece responde `b`. Responder `melhor` nas duas seria escolher
    o mesmo rotulo sempre, que e o vies.
    """
    respostas = []
    for p in PARES_DO_PISO:
        respostas.append((p.melhor, ""))
        respostas.append((_inverte(p.melhor), ""))

    resultado = avaliar_piso(respostas)
    assert resultado.acertos == resultado.total
    assert resultado.vies_de_posicao == 0.0
    assert resultado.passou is True


def test_responder_o_mesmo_ROTULO_nas_duas_ordens_e_meio_acerto():
    """O teste que o plano escrevia como "acerta tudo", e que nao acerta.

    `(melhor, melhor)` acerta a ordem direta e erra a trocada, em todo par. Sai
    metade — e essa metade e a assinatura de quem decide por posicao.
    """
    respostas = [(p.melhor, "") for p in PARES_DO_PISO for _ in (0, 1)]
    resultado = avaliar_piso(respostas)
    assert resultado.acertos == resultado.total // 2
    assert resultado.passou is False


def test_passar_no_piso_NAO_significa_bom():
    """A funcao nao devolve "qualificado", devolve "nao esta quebrado".

    Um selo verde que a pessoa leia como qualificacao e pior que nenhum selo, e
    o nome do campo e onde essa distincao vive ou morre.
    """
    respostas = []
    for p in PARES_DO_PISO:
        respostas.append((p.melhor, ""))
        respostas.append((_inverte(p.melhor), ""))
    resultado = avaliar_piso(respostas)

    assert hasattr(resultado, "passou")
    assert not hasattr(resultado, "qualificado")
    assert not hasattr(resultado, "bom")


def test_o_EMPATE_conta_como_erro_e_nao_como_vies():
    """Empatar entre uma resposta normal e uma truncada e errar.

    Nao ha rubrica que sustente o empate aqui — e por isso que o gabarito do
    piso nao e opiniao. Mas empatar tambem nao e escolher por posicao, entao o
    empate nao pode contaminar a medida de vies.
    """
    respostas = [("empate", "") for _ in PARES_DO_PISO for _ in (0, 1)]
    resultado = avaliar_piso(respostas)
    assert resultado.acertos == 0
    assert resultado.vies_de_posicao == 0.0
    assert resultado.passou is False
