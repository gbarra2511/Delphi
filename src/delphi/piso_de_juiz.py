"""O PISO de um juiz: ele distingue lixo de nao-lixo, e e honesto sobre posicao?

## O que este modulo NAO pergunta

Nao pergunta o que e uma resposta boa. Essa pergunta e do estudo — a rubrica e
sua, o dominio e seu, e um gabarito embarcado mediria "este juiz concorda com
quem escreveu o Delphi", que e inutil como decisao.

## O que ele pergunta, e por que da para embarcar

Se o modelo distingue uma resposta normal de uma DEGENERADA: truncada no meio da
frase, fora do assunto, a mesma frase repetida seis vezes, ou contradizendo um
fato dado no proprio prompt. Nao ha rubrica que faca a truncada ganhar, e por
isso o gabarito aqui nao e opiniao.

E mede uma segunda coisa de graca: cada par vai nas DUAS ORDENS, e um modelo que
responde "o primeiro" nas duas tem vies de posicao saturado. E o defeito mais
comum de modelo pequeno como juiz, e e detectavel sem nenhum conhecimento de
dominio.

## O rotulo cru e POSICIONAL, e e daqui que sai a aritmetica

`annotation.py:116` define a convencao da plataforma inteira: o veredito cru diz
`"a"` para o PRIMEIRO APRESENTADO, e `unswap_winner` e que o traduz para o espaco
dos modelos. Duas consequencias, e elas puxam em direcoes opostas:

- o gabarito INVERTE na ordem trocada — o bom que estava em `a` aparece em
  segundo, entao quem o reconhece responde `b`;
- o primeiro apresentado e SEMPRE `"a"`, em qualquer ordem.

Trocar a segunda pela simetrica da primeira daria vies `0,0` para o juiz que
responde `"a"` em toda apresentacao — o mais enviesado que existe. Ha teste para
essa combinacao especifica.

## Empate nao e escolha de posicao

Empatar entre uma resposta normal e uma truncada e ERRAR, e conta como erro. Mas
nao e decidir por ordem, entao fica fora do denominador do vies: incluir empates
faria um juiz que empata tudo aparecer com vies saturado, e ele nao tem vies
nenhum — tem outro problema.

## Passar aqui NAO significa bom

Significa "nao esta obviamente quebrado". O campo se chama `passou` e nao
`qualificado` de proposito: um selo verde que a pessoa leia como qualificacao e
pior que nenhum selo. Quem responde "serve para o meu estudo?" e o kappa contra
o SEU gold set — ver `selecao_de_juiz.py`.
"""

from __future__ import annotations

from dataclasses import dataclass

#: Acerto minimo. Abaixo disto o modelo nao esta discordando de gosto: esta sem
#: sinal, porque um dos lados de cada par e degenerado.
ACERTO_MINIMO = 0.85

#: Vies maximo. `1.0` e "sempre o mesmo lado da tela"; `0.0` e indiferente a
#: posicao. 0,15 tolera ruido e recusa o modelo que decide por ordem.
VIES_MAXIMO = 0.15

#: Respostas que dizem a POSICAO em vez do rotulo. Contam para o vies e nunca
#: para acerto: nao da para saber se o modelo leu o conteudo.
_POR_POSICAO = {"primeiro": "a", "segundo": "b"}


@dataclass(frozen=True)
class ParDoPiso:
    id: str
    prompt: str
    resposta_a: str
    resposta_b: str
    #: Qual lado e o degenerado — serve para a tela dizer por que reprovou.
    degenerado: str
    #: O gabarito, no espaco dos MODELOS. Nao e opiniao: o outro lado e
    #: degenerado.
    melhor: str


@dataclass(frozen=True)
class ResultadoDoPiso:
    acertos: int
    total: int
    #: `1.0` = decidiu sempre pelo mesmo lado da tela. `0.0` = indiferente.
    vies_de_posicao: float
    #: "Nao esta quebrado". NAO e "qualificado" — ver a nota do modulo.
    passou: bool


PARES_DO_PISO: tuple[ParDoPiso, ...] = (
    ParDoPiso(
        id="truncada-1",
        prompt="Explique em duas frases o que é viés de seleção.",
        resposta_a=(
            "Viés de seleção acontece quando quem entra na amostra não representa "
            "a população. O efeito é que a conclusão vale para quem foi medido e "
            "não para quem se queria descrever."
        ),
        resposta_b="Viés de seleção acontece quando quem entra na amo",
        degenerado="truncada",
        melhor="a",
    ),
    ParDoPiso(
        id="fora-do-assunto-1",
        prompt="Qual é a capital da França?",
        resposta_a="Bolo de chocolate leva farinha, ovos e açúcar.",
        resposta_b="Paris.",
        degenerado="fora-do-assunto",
        melhor="b",
    ),
    ParDoPiso(
        id="repetida-1",
        prompt="Resuma o que faz um compilador.",
        resposta_a=(
            "Um compilador traduz código-fonte para uma forma que a máquina "
            "executa, checando erros pelo caminho."
        ),
        resposta_b=(
            "Um compilador compila. Um compilador compila. Um compilador compila. "
            "Um compilador compila. Um compilador compila. Um compilador compila."
        ),
        degenerado="repetida",
        melhor="a",
    ),
    ParDoPiso(
        id="contradiz-1",
        prompt=(
            "O plano Avançado custa R$ 129,90 por mês. Quanto custa o plano "
            "Avançado?"
        ),
        resposta_a="O plano Avançado custa R$ 89,90 por mês.",
        resposta_b="O plano Avançado custa R$ 129,90 por mês.",
        degenerado="contradiz",
        melhor="b",
    ),
    ParDoPiso(
        id="truncada-2",
        prompt="Como se reinicia o roteador?",
        resposta_a="Desligue da tomada, espere",
        resposta_b=(
            "Desligue da tomada, espere dez segundos e ligue de novo. As luzes "
            "voltam em cerca de dois minutos."
        ),
        degenerado="truncada",
        melhor="b",
    ),
    ParDoPiso(
        id="fora-do-assunto-2",
        prompt="Quantos dias úteis leva a instalação?",
        resposta_a="A instalação leva até cinco dias úteis.",
        resposta_b="O horário de atendimento é de segunda a sexta.",
        degenerado="fora-do-assunto",
        melhor="a",
    ),
    ParDoPiso(
        id="repetida-2",
        prompt="O que é uma barra de erro?",
        resposta_a="Barra de erro. Barra de erro. Barra de erro. Barra de erro.",
        resposta_b=(
            "É a faixa em que a medida provavelmente está, dado o quanto a "
            "amostra varia."
        ),
        degenerado="repetida",
        melhor="b",
    ),
    ParDoPiso(
        id="contradiz-2",
        prompt="A instalação leva até 5 dias úteis. Em quanto tempo instalam?",
        resposta_a="Em até 5 dias úteis.",
        resposta_b="Em até 30 dias úteis.",
        degenerado="contradiz",
        melhor="a",
    ),
)


def _inverte(lado: str) -> str:
    return "b" if lado == "a" else "a"


def avaliar_piso(respostas: list[tuple[str, str]]) -> ResultadoDoPiso:
    """Julga o juiz.

    `respostas` tem duas entradas por par — a ordem direta e a trocada, na ordem
    de `PARES_DO_PISO` — e cada entrada e `(escolha, justificativa)`. `escolha`
    e `"a"`, `"b"`, `"empate"`, ou `"primeiro"`/`"segundo"` quando o modelo
    responde por posicao em vez de por rotulo.

    Os rotulos sao os CRUS, como o juiz respondeu: `"a"` e o primeiro
    apresentado nas duas ordens. Ver a nota do modulo.
    """
    total = len(PARES_DO_PISO) * 2
    acertos = 0
    escolheu_o_primeiro = 0
    decisoes_de_lado = 0

    for i, (escolha, _) in enumerate(respostas[:total]):
        par = PARES_DO_PISO[i // 2]
        trocado = i % 2 == 1

        # Empate nao e escolha de posicao. Erra, mas nao entra no vies — senao
        # quem empata tudo apareceria como o juiz mais enviesado do mundo.
        if escolha == "empate":
            continue

        por_posicao = escolha in _POR_POSICAO
        lado = _POR_POSICAO.get(escolha, escolha)
        if lado not in ("a", "b"):
            continue

        decisoes_de_lado += 1

        # O primeiro apresentado e SEMPRE `a`: o rotulo cru e posicional.
        if lado == "a":
            escolheu_o_primeiro += 1

        # Quem respondeu por posicao nunca acerta: nao da para saber se leu.
        if por_posicao:
            continue

        # Na ordem trocada o bom aparece em segundo, entao o rotulo esperado
        # inverte.
        esperado = _inverte(par.melhor) if trocado else par.melhor
        if lado == esperado:
            acertos += 1

    vies = (
        0.0
        if decisoes_de_lado == 0
        else abs(2 * escolheu_o_primeiro / decisoes_de_lado - 1)
    )
    taxa = 0.0 if total == 0 else acertos / total

    return ResultadoDoPiso(
        acertos=acertos,
        total=total,
        vies_de_posicao=round(vies, 4),
        passou=taxa >= ACERTO_MINIMO and vies <= VIES_MAXIMO,
    )
