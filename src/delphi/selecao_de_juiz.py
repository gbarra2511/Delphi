"""Dividir o gold set em SELECAO e CALIBRACAO, e nunca misturar os dois.

## A armadilha

Escolher, entre cinco candidatos a juiz, o que mais concorda com voce em 20
pares ENVIESA o kappa para cima. O vencedor de cinco tem o melhor kappa daquela
amostra, e parte disso e sorte — o mesmo problema de olhar cinco hipoteses e
reportar a melhor. Com 20 pares o efeito nao e pequeno.

## A correcao, que e a mesma da plataforma inteira

O conjunto que ESCOLHE nao pode ser o que REPORTA.

- **selecao** (~20 pares): decide qual candidato ocupa o assento.
- **calibracao** (o resto): produz o kappa que vai no relatorio.

Os dois vem da mesma fila deterministica, e a divisao e POR INDICE. Sortear
exigiria guardar a semente, e um run que nao consegue reconstruir qual par
estava em qual conjunto nao e auditavel — e a plataforma inteira existe para ser
auditavel.

## O manifesto grava a divisao

Um run que diz "kappa = 0,71" sem dizer se aqueles pares participaram da escolha
do juiz nao permite a proxima pessoa julgar o numero. E a mesma disciplina do
pre-registro: o que foi decidido antes fica escrito.

Grava as DUAS listas, e nao so a contagem. A calibracao seria derivavel da fila
mais o `n_selecao`, mas so para quem tiver a fila em maos — e um manifesto que
depende de outro arquivo para ser lido nao e proveniencia, e uma pista.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence, TypeVar

T = TypeVar("T")

#: Minimo de pares na calibracao. Abaixo disto o kappa reportado tem barra de
#: erro maior que o intervalo inteiro, e sai com aparencia de medida.
MINIMO_DE_CALIBRACAO = 20


@dataclass(frozen=True)
class Divisao:
    selecao: list
    calibracao: list


def dividir(fila: Sequence[T], n_selecao: int) -> Divisao:
    """Os primeiros `n_selecao` escolhem o juiz; o resto reporta o kappa."""
    if n_selecao <= 0:
        # `0` nao e "pule a selecao". Devolver a fila inteira como calibracao
        # pareceria funcionar e produziria um juiz escolhido por nada — quem nao
        # quer selecionar simplesmente nao chama isto.
        raise ValueError(
            f"n_selecao={n_selecao} nao seleciona nada. Para nao dividir, nao "
            "chame `dividir`."
        )

    minimo = n_selecao + MINIMO_DE_CALIBRACAO
    if len(fila) < minimo:
        # A mensagem diz QUANTO falta: a pessoa acabou de rotular a mao, e
        # "fila curta" sem numero manda ela adivinhar quanto trabalho resta.
        raise ValueError(
            f"Fila curta: {len(fila)} pares nao dao para {n_selecao} de selecao "
            f"mais {MINIMO_DE_CALIBRACAO} de calibracao. Faltam "
            f"{minimo - len(fila)} — rotule mais, ou reduza a selecao."
        )

    return Divisao(selecao=list(fila[:n_selecao]), calibracao=list(fila[n_selecao:]))


def para_o_manifesto(divisao: Divisao) -> dict:
    """A forma que vai para `RunManifest.judge_selection`.

    Chaves em ingles como TODO o resto do manifesto (`run_id`, `battery_sha256`,
    `git_dirty`). Os nomes internos deste modulo sao em portugues como o resto do
    `delphi/`, mas o manifesto e o arquivo que sai da maquina e vai para a mao de
    quem audita — misturar dois idiomas dentro de um JSON de proveniencia sobra
    como ruido para sempre.
    """
    return {
        "n_selection": len(divisao.selecao),
        "selection": list(divisao.selecao),
        "calibration": list(divisao.calibracao),
    }
