"""O que fazer com o alpha e o reteste — e a plataforma nao dizia.

`annotation.py` abre nomeando as tres saidas da anotacao, e as duas primeiras
sao perguntas:

1. Concordancia entre anotadores — **a rubrica e operacionalizavel?**
2. Confiabilidade intra-anotador, do reteste — **a tarefa tem teto?**

A primeira e a mesma pergunta que "da para ESCREVER o criterio?" — e criterio
escrito e criterio promptavel. E a mesma frase, num campo diferente.

Os dois numeros sao calculados hoje e reportados como diagnostico. Este modulo
os transforma em DECISAO, porque cada combinacao tem uma acao diferente e
nenhuma delas e "rotule mais".

## Os quatro estados, e quem decide qual

|            | reteste alto     | reteste baixo         |
|------------|------------------|-----------------------|
| alpha alto | criterio-escrito | ancora-compartilhada  |
| alpha baixo| rubrica-ambigua  | tarefa-sem-teto       |

Quando o reteste cai, e o ALPHA que decide qual das duas leituras vale, e a
diferenca importa porque a acao e outra: com alpha baixo a tarefa nao tem teto e
a resposta e estreitar a pergunta; com alpha alto o problema esta no que a
rubrica sugere sem dizer.

## A combinacao que e alarme com numero bom

Alpha alto e reteste baixo: duas pessoas concordam entre si e cada uma discorda
de si mesma. Nao e criterio operacional — e ancora compartilhada: as duas leram
a mesma rubrica, cairam no mesmo atalho, e o atalho nao e estavel. E o unico
caso em que um kappa alto deve ser lido como aviso.

## Falta UMA medida e o diagnostico nao sai

Meio diagnostico e pior que nenhum. Sem o reteste nao da para distinguir
"criterio escrito" de "ancora compartilhada" — a leitura boa e o unico alarme
com numero bom —, e sair com a boa seria escolher a otimista sem dado.
"""

from __future__ import annotations

from dataclasses import dataclass

#: Piso de alpha para a rubrica contar como operacionalizavel. O mesmo limiar
#: que `RunPage` ja usa para o alpha de Krippendorff.
ALPHA_MINIMO = 0.667

#: Piso de reteste. Abaixo disto a pessoa discorda de si mesma o suficiente para
#: o teto da tarefa ficar abaixo do que se quer medir.
RETESTE_MINIMO = 0.70


@dataclass(frozen=True)
class Diagnostico:
    estado: str
    o_que_fazer: str
    #: `True` quando o proximo passo NAO e rotular mais. Ver a nota do modulo.
    alarme: bool


def diagnosticar(alpha: float | None, reteste: float | None) -> Diagnostico:
    if alpha is None or reteste is None:
        # Inventar um default diria "esta tudo bem" sobre uma medida que nao
        # existe. `None` diz "rotule primeiro", que e a verdade.
        return Diagnostico(
            estado="sem-medida",
            o_que_fazer=(
                "Rotule um punhado de pares para saber se a rubrica esta "
                "operacionalizavel."
            ),
            alarme=False,
        )

    # Reteste baixo tem DUAS leituras, e o alpha separa. Esta ordem e o
    # conteudo da §H.2 do plano: a tabela da §H.1 escrevia a linha do reteste
    # baixo com o alpha como "—", e a §H.2 recorta o caso do alpha alto.
    if reteste < RETESTE_MINIMO and alpha >= ALPHA_MINIMO:
        return Diagnostico(
            estado="ancora-compartilhada",
            o_que_fazer=(
                "Voces concordam entre si e cada um discorda de si mesmo. Isso e "
                "ancora compartilhada, nao criterio: a rubrica esta levando os "
                "dois ao mesmo atalho, e o atalho nao e estavel. Reveja o que a "
                "rubrica sugere sem dizer."
            ),
            alarme=True,
        )

    if reteste < RETESTE_MINIMO:
        return Diagnostico(
            estado="tarefa-sem-teto",
            o_que_fazer=(
                "O reteste mostra que a tarefa nao tem teto: nenhum juiz vai "
                "acertar o que voce mesmo nao repete. Estreite a pergunta antes "
                "de gastar com julgamento."
            ),
            alarme=True,
        )

    if alpha < ALPHA_MINIMO:
        return Diagnostico(
            estado="rubrica-ambigua",
            o_que_fazer=(
                "Reescreva a rubrica em vez de rotular mais. Alpha baixo com "
                "anotadores atentos e ambiguidade no texto, e mais rotulo so "
                "produz mais desacordo."
            ),
            alarme=True,
        )

    return Diagnostico(
        estado="criterio-escrito",
        o_que_fazer=(
            "O criterio esta na rubrica: dois anotadores concordam lendo ela, e "
            "cada um se repete. Da para dar a rubrica ao juiz e passar a medir "
            "ADERENCIA em vez de gosto — o que precisa de muito menos rotulo."
        ),
        alarme=False,
    )
