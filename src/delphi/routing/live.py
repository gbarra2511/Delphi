"""Roteamento ao vivo: a decisao de um turno, sem I/O.

A diferenca para `policy.py` e o tempo, nao a regra. La as decisoes sao
tomadas sobre um run congelado, para varrer o orcamento de escalacao inteiro.
Aqui e uma mensagem, agora, com um limiar que a pessoa move na tela.

**A REGRA E A MESMA, e isso e um requisito.** `SlmConfidencePolicy` compara a
confianca do modelo local com um limiar; este modulo faz o mesmo calculo, sobre
o mesmo sinal — a nota do julgamento pontual dividida pela nota maxima. Se a
tela ao vivo decidisse por outro criterio, a curva medida deixaria de descrever
o que a pessoa viu acontecer, e as duas telas passariam a discordar sobre a
mesma pergunta.

Sobre o custo: **a resposta local e sempre gerada.** O sinal de confianca E um
julgamento da resposta local, entao nao existe como decidir antes de ter a
resposta — decidir antes exigiria um classificador treinado, que e outro
capitulo. O que se economiza escalando pouco e a chamada REMOTA, nao as duas.
Vender isto como "o roteador evita rodar o modelo pequeno" seria mentira sobre
o mecanismo.
"""

from __future__ import annotations

from dataclasses import dataclass

#: Confianca = nota media dos criterios dividida pela nota maxima do schema
#: pontual (`PointwiseScore.score` vai de 0 a 2). O mesmo divisor de
#: `routing/loader.py:slm_confidences`, e por isso ele esta nomeado: dois
#: lugares dividindo por 2.0 sem dizer por que divergem no dia em que a escala
#: da rubrica mudar.
NOTA_MAXIMA = 2.0

#: Limiar de partida. Meio da escala, e nao um valor calibrado — calibrar exige
#: a curva, que e o que a tela de Roteamento mede. Comecar no meio deixa claro
#: que e um ponto de partida para mover, nao uma recomendacao.
LIMIAR_PADRAO = 0.5


@dataclass(frozen=True)
class Decisao:
    """Para onde vai o turno, e por que.

    `confianca` e `None` quando o juiz nao produziu rotulo utilizavel. Isso NAO
    e o mesmo que confianca zero, e os dois casos escalam por razoes
    diferentes — um porque a resposta e ruim, o outro porque nao se sabe.
    """

    escalar: bool
    confianca: float | None
    limiar: float
    #: `suficiente` | `insuficiente` | `ambiguo` | `""` (abstencao)
    rotulo: str
    #: As palavras do juiz. Vao para a tela: um numero sem razao nao se audita.
    justificativa: str
    #: Por que escalou (ou nao), em uma expressao curta e estavel.
    motivo: str

    def to_dict(self) -> dict:
        return {
            "escalate": self.escalar,
            "confidence": self.confianca,
            "threshold": self.limiar,
            "label": self.rotulo,
            "rationale": self.justificativa,
            "reason": self.motivo,
        }


def confianca_de(notas: dict | None) -> float | None:
    """Nota media / nota maxima, presa em [0, 1]. `None` se nao houver nota."""
    if not notas:
        return None
    valores = [float(v) for v in notas.values()]
    if not valores:
        return None
    media = sum(valores) / len(valores)
    return min(1.0, max(0.0, media / NOTA_MAXIMA))


#: Os dois momentos em que se pode decidir, e eles NAO medem a mesma coisa.
#:
#: `depois` — o local responde, o juiz pontua a RESPOSTA, e a decisao sai de uma
#: medicao. E a regra que `SlmConfidencePolicy` aplica sobre o run congelado,
#: entao a curva medida descreve exatamente isto. Custa uma geracao local mais
#: uma chamada de juiz, sempre; escalar acrescenta a remota.
#:
#: `antes` — o roteador le a MENSAGEM e preve se o local vai dar conta, antes de
#: gerar. Custa uma chamada de juiz mais UMA geracao, a do destino escolhido —
#: e o unico modo em que escalar economiza a geracao local. Em troca, e
#: predicao: ele pode errar de um jeito que o modo `depois` nao pode, porque o
#: `depois` viu a resposta de verdade.
#:
#: A distincao existe no tipo, e nao num booleano, porque a tela precisa dizer
#: qual dos dois produziu o numero. Um grafico que mistura medicao e predicao no
#: mesmo eixo afirma uma precisao que so metade dos pontos tem.
MOMENTOS = ("antes", "depois")


def decidir(
    *,
    notas: dict | None,
    rotulo: str,
    justificativa: str,
    limiar: float = LIMIAR_PADRAO,
) -> Decisao:
    """A decisao do turno.

    **Abstencao escala.** Quando o juiz nao devolve rotulo utilizavel, a
    alternativa seria entregar a resposta local sem ter verificado nada — o
    equivalente a tratar "nao sei" como "esta bom". `policy.py` recusa adivinhar
    e levanta; ao vivo nao existe levantar, existe entregar alguma coisa, e a
    escolha conservadora e perguntar ao modelo melhor. Isso encarece o turno, e
    a tela diz que encareceu por este motivo em vez de por nota baixa.
    """
    confianca = confianca_de(notas)

    if confianca is None:
        return Decisao(
            escalar=True,
            confianca=None,
            limiar=limiar,
            rotulo=rotulo or "",
            justificativa=justificativa,
            motivo="judge abstained",
        )

    if confianca < limiar:
        return Decisao(
            escalar=True,
            confianca=confianca,
            limiar=limiar,
            rotulo=rotulo,
            justificativa=justificativa,
            motivo="below threshold",
        )

    return Decisao(
        escalar=False,
        confianca=confianca,
        limiar=limiar,
        rotulo=rotulo,
        justificativa=justificativa,
        motivo="at or above threshold",
    )


def redecidir(confianca: float | None, limiar: float) -> bool:
    """O que ESTE limiar faria com uma confianca ja registrada.

    Existe para a tela poder responder "e se o limiar fosse 0,7?" sobre turnos
    que ja aconteceram, sem chamar nada. O turno entregue nao muda — a resposta
    ja foi dada —, e a tela precisa mostrar a diferenca entre o que aconteceu e
    o que aconteceria. Sem esta funcao a comparacao seria refeita a mao na
    tela, e a regra passaria a existir em dois lugares.
    """
    if confianca is None:
        return True
    return confianca < limiar


def taxa_de_escalacao(escaladas: int, total: int) -> float | None:
    """A fracao de turnos que foi ao remoto. `None` com zero turnos.

    E a mesma grandeza do eixo horizontal da curva de deferral. Zero turnos nao
    e taxa zero: dividir por zero para reportar "0%" afirmaria que nada escalou
    numa conversa que nao aconteceu.
    """
    if total <= 0:
        return None
    return escaladas / total
