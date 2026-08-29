"""O que fazer com o alpha e o reteste — e o quadrante que o plano colapsava.

O plano trazia dois testes que nao podem valer juntos:

    diagnosticar(alpha=0.80, reteste=0.44) -> "tarefa-sem-teto"
    diagnosticar(alpha=0.86, reteste=0.48) -> ancora compartilhada

Os dois pontos estao no MESMO quadrante — alpha alto, reteste baixo — e nenhum
limiar sobre (alpha, reteste) separa 0,80 de 0,86 sem ser arbitrario.

A propria Parte H resolve. A tabela da §H.1 escreve a terceira linha como
`— | baixo | tarefa sem teto`, com o traco significando "alpha nao importa"; a
§H.2 entao recorta esse caso explicitamente: alpha ALTO com reteste baixo nao e
falta de teto, e ancora compartilhada — "a combinacao que a tabela acima nao
cobre por acaso".

Entao e o alpha que decide qual leitura vale quando o reteste cai:

- reteste baixo + alpha BAIXO  -> tarefa-sem-teto (ninguem acerta, nem voce)
- reteste baixo + alpha ALTO   -> ancora-compartilhada (concordam pelo atalho)

Ha um teste abaixo que fixa exatamente essa fronteira, para o colapso nao
voltar.
"""

from delphi.diagnostico_da_rubrica import (
    ALPHA_MINIMO,
    RETESTE_MINIMO,
    diagnosticar,
)


def test_alpha_alto_com_reteste_alto_diz_que_o_criterio_esta_ESCRITO():
    """Este e o caso em que rotular pode virar prompt.

    Se dois humanos lendo a rubrica concordam, a rubrica CONTEM o criterio — e
    dar a rubrica ao juiz e dar o criterio. Rotular deixa de medir gosto e passa
    a medir ADERENCIA, que e propriedade mecanica e precisa de muito menos
    rotulo.
    """
    d = diagnosticar(alpha=0.82, reteste=0.88)
    assert d.estado == "criterio-escrito"
    assert "rubrica" in d.o_que_fazer.lower()
    assert d.alarme is False


def test_alpha_baixo_manda_REESCREVER_e_nao_rotular_mais():
    """Alpha baixo com gente inteligente nao e desacordo de gosto.

    E ambiguidade na rubrica, e rotular mais so produz mais desacordo. A
    plataforma reporta alpha hoje e nao diz o que fazer com ele.
    """
    d = diagnosticar(alpha=0.41, reteste=0.85)
    assert d.estado == "rubrica-ambigua"
    assert "reescrev" in d.o_que_fazer.lower()


def test_reteste_baixo_com_alpha_baixo_manda_PARAR():
    """Discordar de si mesmo significa que a tarefa nao tem teto.

    Nenhum juiz — humano, local ou remoto — vai acertar, e qualquer kappa que
    saia e ruido com aparencia de medida. E a leitura que economiza mais
    dinheiro, e ela nao aparece em lugar nenhum hoje.

    O plano usava `alpha=0.80` aqui, que cai no quadrante da ancora. Ver a nota
    do modulo.
    """
    d = diagnosticar(alpha=0.45, reteste=0.44)
    assert d.estado == "tarefa-sem-teto"
    assert d.alarme is True


def test_alpha_alto_com_reteste_baixo_e_o_UNICO_kappa_alto_que_e_alarme():
    """Duas pessoas concordam entre si e cada uma discorda de si mesma.

    Nao e criterio operacional: e ancora compartilhada — as duas leram a mesma
    rubrica, cairam no mesmo atalho, e o atalho nao e estavel. E o unico caso em
    que numero bom deve ser lido como aviso.
    """
    d = diagnosticar(alpha=0.86, reteste=0.48)
    assert d.estado == "ancora-compartilhada"
    assert d.alarme is True
    assert "ancora" in d.o_que_fazer.lower() or "âncora" in d.o_que_fazer.lower()


def test_com_o_reteste_BAIXO_e_o_alpha_que_separa_os_dois_diagnosticos():
    """A fronteira que o plano colapsava, fixada.

    Mesmo reteste, so o alpha muda — e a acao muda junto: com alpha baixo a
    tarefa nao tem teto e a resposta e estreitar a pergunta; com alpha alto o
    problema esta no que a rubrica sugere sem dizer.

    Sem este teste, uma implementacao que devolvesse "tarefa-sem-teto" para
    todo reteste baixo passaria nos outros, e perderia a unica leitura em que
    numero bom e aviso.
    """
    reteste = RETESTE_MINIMO - 0.2
    baixo = diagnosticar(alpha=ALPHA_MINIMO - 0.2, reteste=reteste)
    alto = diagnosticar(alpha=ALPHA_MINIMO + 0.2, reteste=reteste)

    assert baixo.estado == "tarefa-sem-teto"
    assert alto.estado == "ancora-compartilhada"
    assert baixo.estado != alto.estado


def test_os_LIMIARES_sao_inclusivos_e_a_borda_nao_e_alarme():
    """Exatamente no piso a rubrica PASSA, e nao reprova por um decimal.

    `>=` e nao `>`: o alpha de Krippendorff em 0,667 e o piso que a `RunPage` ja
    trata como aceitavel, e diagnosticar a borda como problema faria a tela
    contradizer o numero que ela mesma mostra ao lado.
    """
    d = diagnosticar(alpha=ALPHA_MINIMO, reteste=RETESTE_MINIMO)
    assert d.estado == "criterio-escrito"
    assert d.alarme is False


def test_sem_medida_nao_ha_diagnostico():
    """Antes do gold set nao ha o que diagnosticar, e inventar seria pior.

    `None` diz "rotule primeiro"; um valor default diria "esta tudo bem".
    """
    d = diagnosticar(alpha=None, reteste=None)
    assert d.estado == "sem-medida"
    assert d.alarme is False


def test_UMA_medida_faltando_tambem_e_sem_medida():
    """Meio diagnostico e pior que nenhum.

    Com o reteste ausente nao da para distinguir "criterio escrito" de "ancora
    compartilhada" — que sao a leitura boa e o unico alarme com numero bom. Sair
    com a leitura boa seria escolher a otimista sem dado.
    """
    assert diagnosticar(alpha=0.86, reteste=None).estado == "sem-medida"
    assert diagnosticar(alpha=None, reteste=0.88).estado == "sem-medida"


def test_todo_estado_diz_O_QUE_FAZER_e_nenhum_deles_e_rotular_mais():
    """A Parte H existe porque a plataforma reportava alpha e nao dizia nada.

    Cada combinacao pede uma acao diferente, e nenhuma delas e "rotule mais" —
    rotular mais e a resposta errada para os tres estados problematicos.
    """
    casos = [
        diagnosticar(alpha=0.82, reteste=0.88),
        diagnosticar(alpha=0.41, reteste=0.85),
        diagnosticar(alpha=0.45, reteste=0.44),
        diagnosticar(alpha=0.86, reteste=0.48),
    ]
    for d in casos:
        assert d.o_que_fazer.strip(), f"{d.estado} nao diz o que fazer"
        assert "rotule mais" not in d.o_que_fazer.lower(), (
            f"{d.estado} manda rotular mais, que e a resposta errada para todos"
        )

    assert len({d.estado for d in casos}) == 4, "dois casos colapsaram no mesmo estado"
