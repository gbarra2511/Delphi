"""Exportacao para treino: a preferencia vira DADO, e nao so estatistica.

O dado mais caro que o Delphi produz e preferencia — a humana, que custa hora de
gente, e a do juri, que custa chamada paga. Ate aqui as duas viravam uma
porcentagem no `report.json` e morriam dentro de `data/*.jsonl`. Este modulo e a
outra metade da tese: le um run e devolve os registros no formato que as
bibliotecas de treino ja consomem.

## Os tres formatos sao o padrao de fato

Nada foi inventado aqui. `preference`, `sft` e `kto` sao os tres formatos da TRL
do HuggingFace, e sao o que todo tutorial de DPO, SFT e KTO le sem adaptador.

`kto` existe porque nem todo rotulo e um par. Um par decidido vira DOIS registros
`kto` — a vencedora com `label: true` e a perdedora com `label: false` —, que e a
conversao padrao de preferencia para rotulo solto.

## O `prompt` e uma LISTA de mensagens, nao uma string

A forma conversacional da TRL, e nao a de string, porque `CaseRecord` pode
carregar `history`. Uma string com a ultima mensagem so jogaria o historico fora,
e o par exportado afirmaria uma preferencia sobre uma pergunta que ninguem fez —
enquanto o juiz e o anotador julgaram o turno JA em contexto (ver
`pairwise._render_history`). O formato tambem fica homogeneo entre os tres
modos, e dataset com esquema misto nao carrega.

## `weight` e a unica coisa que so esta plataforma tem a oferecer

Um par sintetico que carrega o quanto o gerador dele erra. O campo nao e do
padrao — serve para FILTRAR antes de treinar, e e o que distingue "200 pares" de
"200 pares dos quais 160 vem de um juiz que concorda com o humano em kappa 0,31".

- **Anotacao humana** vale `1.0`. E o padrao-ouro; nao ha contra o que medi-la.
- **Veredito do juri** vale o **kappa de Cohen do juiz contra o consenso humano
  adjudicado daquele run** — o mesmo `judge_kappa` que `stages/analyze.py` ja
  publica no relatorio. Deliberadamente o mesmo numero: dois numeros para a
  mesma pergunta divergiriam no dia em que um dos dois mudasse, e a divergencia
  apareceria como peso errado dentro de um dataset de treino, que e onde ninguem
  olha. (Com uma diferenca, e ela esta em `jury_weight`: aqui os vereditos
  PONTUAIS de `delphi label` ficam de fora do calculo.)

Kappa e nao concordancia crua porque concordancia crua de 0,70 num par a/b/empate
onde o acaso ja da 0,45 nao vale 0,70 de nada. E os vereditos INCONSISTENTES no
swap entram no calculo do kappa mesmo saindo da exportacao: medir o juiz so onde
ele ja foi coerente consigo mesmo mediria a versao boa dele e pesaria com ela os
pares que ele acertou por sorte.

### Sem gold set nao ha peso medido, e o peso sai `null`

**Decisao:** o registro e exportado com `weight: null`, nunca com um default.
As tres alternativas foram consideradas:

- **Excluir** apagaria a fonte mais volumosa — os pares do roteamento, centenas
  deles — exatamente no caso comum, que e o run sem anotacao humana. Este modulo
  existe para nao perder dado em silencio; comecar perdendo o grosso dele seria
  contraditorio.
- **Um default explicito** (0,5, por exemplo) seria um numero inventado
  indistinguivel de um medido depois de gravado no arquivo. E a mesma regra que
  atravessa `analysis/agreement.py` e `analysis/correction.py`: degenerado
  devolve `None`, nunca um numero de conveniencia.
- **`null`** e auto-descritivo dentro do proprio arquivo e falha ALTO no
  consumidor: em Python, `None >= 0.5` levanta `TypeError` em vez de passar
  calado por um filtro.

Quando o kappa medido e **zero ou negativo**, o juri sai inteiro — com contagem.
Ali o juiz nao distingue as classes, cada par dele e ruido rotulado, e peso zero
num arquivo de treino e uma linha que so serve para enganar quem contar linhas.

## O que NAO entra, e por que a contagem vem junto

Exclusao silenciosa e o modo de falha desta funcao. Quem exporta 200 pares e
recebe 160 sem saber por que vai treinar achando que tem 200 — e os 40 que
faltam nao sao uma amostra aleatoria: sao exatamente a regiao onde o juiz se
contradisse, ou onde os anotadores discordaram. Por isso toda exclusao volta
contada e com motivo.

As tres decisoes que o chamador precisa conhecer:

- **`position_consistent=False` nao entra.** O juri deu vereditos opostos ao ver
  o mesmo conteudo em outra ordem; aquele par nao afirma nada sobre as respostas,
  afirma uma falha do juiz.
- **Empate nao entra em NENHUM dos tres formatos.** Em `preference` e obvio — nao
  ha chosen nem rejected. Em `kto` a tentacao existe e a resposta e nao: empate
  afirma EQUIVALENCIA entre as duas respostas, e `kto` pede desejabilidade de
  cada uma isolada. Rotular as duas `true` afirmaria que ambas sao boas, e `false`
  que ambas sao ruins; o empate nao disse nem uma coisa nem outra. Em `sft` nao ha
  vencedora a copiar, e exportar as duas dobraria o peso daquele prompt na perda
  ensinando dois alvos diferentes para a mesma pergunta.
- **Reteste nao entra.** E a mesma pessoa julgando de novo o mesmo par, pela mesma
  razao que `agreement.adjudicate` o ignora: ele mede o ANOTADOR, nao a unidade.
  Exportar os dois duplicaria a fracao sorteada para reteste — ~15% do gold set
  ganharia peso dobrado no treino por um motivo que nada tem a ver com qualidade.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from delphi.analysis.agreement import adjudicate, cohen_kappa, disagreements
from delphi.protocols.base import TIE, WINNER_A, WINNER_B
from delphi.run.store import RunStore

PREFERENCE = "preference"
SFT = "sft"
KTO = "kto"

#: Os tres formatos da TRL. Qualquer outro nome e erro de digitacao, e falhar
#: alto vale mais que exportar em silencio no formato errado.
FORMATS = (PREFERENCE, SFT, KTO)

HUMAN = "human"
JURY = "jury"

#: O padrao-ouro nao e comparado com nada, entao vale inteiro.
HUMAN_WEIGHT = 1.0

#: Protocolos cujo veredito e uma PREFERENCIA entre duas respostas.
#:
#: `verdicts.jsonl` e um arquivo so, e `delphi label` grava ali os vereditos
#: PONTUAIS de suficiencia, com `winner` em `{suficiente, insuficiente,
#: ambiguo}`. Sem este filtro um run que rodou `judge` e `label` exportaria
#: rotulo de suficiencia como se fosse vencedor de par.
PAIR_PROTOCOLS = ("pairwise", "jury")

#: Motivo -> a frase que o usuario le. Ingles, porque isto sai no terminal.
EXCLUSION_REASONS = {
    "swap-inconsistent": (
        "the jury contradicted itself when the answers changed places; that pair "
        "asserts nothing"
    ),
    "tie": "a tie has no chosen and no rejected",
    "undecided": "the verdict names no winner (every juror abstained)",
    "retest": "a retest is the same person judging the same pair again",
    "annotators-disagree": "the annotators did not reach consensus on this pair",
    "human-already-labeled": (
        "a human labeled this pair; the synthetic copy would duplicate it and may "
        "contradict it"
    ),
    "judge-at-chance": (
        "the judge agrees with the human at chance level (kappa <= 0); its pairs "
        "are labeled noise"
    ),
    "answer-missing": "one of the two answers is missing or empty in this run",
    "case-missing": "the case of this pair is not in the frozen battery",
    "seats-unknown": (
        "cannot tell which model sat in a and which in b, so chosen and rejected "
        "cannot be assigned"
    ),
    "not-a-pair-judgment": (
        "a pointwise sufficiency label from `delphi label`, not a preference "
        "between two answers"
    ),
}

#: Como o peso do juri foi obtido — ou por que nao foi.
MEASURED = "measured"
NO_GOLD_SET = "no-gold-set"
NOT_ESTIMABLE = "not-estimable"
AT_CHANCE = "at-chance"

WEIGHT_BASIS = {
    MEASURED: "Cohen's kappa of the judge against the adjudicated human consensus",
    NO_GOLD_SET: (
        "no gold set in this run: no pair carries both a human consensus and a "
        "verdict, so the judge's error was never measured"
    ),
    NOT_ESTIMABLE: (
        "kappa is not estimable on this gold set (no expected variation), so there "
        "is no measured agreement to turn into a weight"
    ),
    AT_CHANCE: "the judge agrees with the human at chance level or worse",
}


class UnknownFormat(ValueError):
    """Formato de exportacao que nao existe."""


@dataclass(frozen=True)
class JuryWeight:
    """O peso dos pares sinteticos, e de onde ele veio.

    `value` e `None` quando nao houve medida — nunca um default. `basis` diz
    qual dos casos aconteceu, porque "nao ha gold set" e "o gold set nao sustenta
    kappa" pedem acoes diferentes de quem le.
    """

    value: float | None
    basis: str
    kappa: float | None = None
    #: Pares em que juiz e consenso humano coexistem. E o tamanho da evidencia
    #: por tras do peso, e um peso de 0,8 medido em 4 pares nao e o mesmo que um
    #: medido em 90.
    units: int = 0

    @property
    def explanation(self) -> str:
        return WEIGHT_BASIS.get(self.basis, self.basis)

    def to_dict(self) -> dict:
        return {
            "value": self.value,
            "basis": self.basis,
            "explanation": self.explanation,
            "kappa": self.kappa,
            "units": self.units,
        }


@dataclass(frozen=True)
class ExportReport:
    """O que saiu, de que fonte, e o que ficou de fora com o motivo.

    `records` conta LINHAS do arquivo; `pairs` conta pares de origem. Os dois
    diferem em `kto`, onde cada par decidido vira dois registros — e reportar so
    um dos numeros faria a exportacao parecer ter o dobro ou a metade do dado.
    """

    format: str
    records: int = 0
    pairs: int = 0
    by_source: dict[str, int] = field(default_factory=dict)
    excluded: dict[str, int] = field(default_factory=dict)
    weight: JuryWeight = field(
        default_factory=lambda: JuryWeight(None, NO_GOLD_SET)
    )

    @property
    def total_excluded(self) -> int:
        return sum(self.excluded.values())

    def to_dict(self) -> dict:
        return {
            "format": self.format,
            "records": self.records,
            "pairs": self.pairs,
            "by_source": dict(self.by_source),
            "excluded": dict(self.excluded),
            "excluded_total": self.total_excluded,
            "weight": self.weight.to_dict(),
        }


def jury_weight(store: RunStore) -> JuryWeight:
    """Quanto vale um par do juri neste run.

    O kappa de Cohen do vencedor do juiz contra o consenso humano adjudicado,
    sobre os pares em que os dois existem. Mesmo calculo de
    `stages/analyze.py::_human_agreement`, com uma diferenca deliberada: aqui os
    vereditos pontuais de `delphi label` ficam de fora (ver `PAIR_PROTOCOLS`).

    A adjudicacao ja descarta reteste e desacordo — o consenso e por unidade, nao
    por anotador —, entao um par com tres anotadores empurra o kappa uma vez so.
    """
    anotacoes = store.read_annotations()
    consenso = adjudicate(anotacoes) if anotacoes else {}
    vereditos = {
        (v.case_id, v.sample_index): (v.verdict or {}).get("winner")
        for v in store.read_verdicts()
        if v.protocol in PAIR_PROTOCOLS
    }

    comuns = sorted(set(consenso) & set(vereditos))
    if not comuns:
        return JuryWeight(None, NO_GOLD_SET)

    kappa = cohen_kappa(
        [vereditos[u] for u in comuns], [consenso[u] for u in comuns]
    )
    if kappa is None:
        return JuryWeight(None, NOT_ESTIMABLE, units=len(comuns))
    if kappa <= 0.0:
        return JuryWeight(0.0, AT_CHANCE, kappa=kappa, units=len(comuns))

    # Grampeado em 1: kappa nao passa de 1, mas um peso acima de 1 faria o par
    # sintetico valer mais que o humano se algum dia passasse.
    return JuryWeight(
        round(min(kappa, 1.0), 4), MEASURED, kappa=kappa, units=len(comuns)
    )


def export_preferences(
    store: RunStore, *, fmt: str = PREFERENCE
) -> tuple[list[dict], ExportReport]:
    """Le o run e devolve `(registros, relatorio)`.

    Os registros saem ordenados e deterministicos: primeiro o humano, depois o
    juri, cada bloco por `(case_id, sample_index)`. Exportar duas vezes o mesmo
    run tem de dar byte a byte o mesmo arquivo, senao nao da para dizer que
    dataset treinou qual modelo.
    """
    if fmt not in FORMATS:
        raise UnknownFormat(
            f"Unknown export format {fmt!r}. Available: {', '.join(FORMATS)}."
        )

    casos = {c.id: c for c in store.read_cases()}
    textos = {
        (s.case_id, s.index, s.model_key): s.text
        for s in store.read_samples()
        if not s.error
    }
    modelos_por_unidade: dict[tuple[str, int], set[str]] = {}
    for case_id, index, model_key in textos:
        modelos_por_unidade.setdefault((case_id, index), set()).add(model_key)

    excluidos: Counter[str] = Counter()
    peso = jury_weight(store)

    pares: list[tuple[str, tuple[str, int], str, str, float | None]] = []

    # ── o humano, que e o padrao-ouro ────────────────────────────────────────
    anotacoes = store.read_annotations()
    todos_vereditos = store.read_verdicts()
    vereditos = [v for v in todos_vereditos if v.protocol in PAIR_PROTOCOLS]
    assentos_do_veredito = {
        (v.case_id, v.sample_index): _assentos_do_veredito(v) for v in vereditos
    }

    # Reteste sai, e a razao e a mesma que `agreement.adjudicate` da para
    # ignora-lo: ele mede o ANOTADOR, nao a unidade. Exportar os dois duplicaria
    # justamente a fracao sorteada para reteste — ~15% do gold set ganharia peso
    # dobrado no treino por um motivo que nada tem a ver com qualidade.
    excluidos["retest"] += sum(1 for a in anotacoes if a.is_retest)
    # Desacordo genuino tambem fica de fora, e nao vai a desempate: um par em que
    # duas pessoas apontaram lados opostos treinaria o modelo numa direcao
    # escolhida por regra de sorteio.
    excluidos["annotators-disagree"] += len(disagreements(anotacoes))

    # Uma preferência humana individual já é um dado de treino válido, embora
    # NÃO seja consenso suficiente para calibrar o Judge. Por isso o export
    # preserva rótulos únicos; `jury_weight` usa `adjudicate`, que exige duas
    # pessoas independentes.
    referencias: dict[tuple[str, int], str] = {}
    por_unidade: dict[tuple[str, int], list[str]] = {}
    for anotacao in anotacoes:
        if not anotacao.is_retest:
            por_unidade.setdefault(
                (anotacao.case_id, anotacao.sample_index), []
            ).append(anotacao.winner)
    for unidade, votos in por_unidade.items():
        if len(set(votos)) == 1:
            referencias[unidade] = votos[0]

    for unidade in sorted(referencias):
        par = _par(
            unidade,
            referencias[unidade],
            casos=casos,
            textos=textos,
            modelos=modelos_por_unidade,
            assentos=assentos_do_veredito.get(unidade),
            excluidos=excluidos,
        )
        if par:
            pares.append((HUMAN, unidade, par[0], par[1], HUMAN_WEIGHT))

    # ── o juri, que e barato e erra de um jeito medido ───────────────────────
    excluidos["not-a-pair-judgment"] += len(todos_vereditos) - len(vereditos)

    for registro in sorted(vereditos, key=lambda v: (v.case_id, v.sample_index)):
        unidade = (registro.case_id, registro.sample_index)
        veredito = registro.verdict or {}

        if unidade in referencias:
            # O humano ja falou sobre este par. A copia sintetica nao acrescenta
            # informacao e, quando discorda, contradiz o gabarito dentro do mesmo
            # arquivo — e um par contraditorio em DPO empurra o modelo para os
            # dois lados.
            excluidos["human-already-labeled"] += 1
            continue

        if not veredito.get("position_consistent", True):
            excluidos["swap-inconsistent"] += 1
            continue

        vencedor = veredito.get("winner")
        if vencedor == TIE:
            excluidos["tie"] += 1
            continue
        if vencedor not in (WINNER_A, WINNER_B):
            # `inconsistente` chega aqui quando `position_consistent` veio
            # ausente, e `""` quando o painel inteiro se absteve.
            excluidos["undecided"] += 1
            continue

        par = _par(
            unidade,
            vencedor,
            casos=casos,
            textos=textos,
            modelos=modelos_por_unidade,
            assentos=assentos_do_veredito.get(unidade),
            excluidos=excluidos,
        )
        if not par:
            continue

        if peso.value is not None and peso.value <= 0.0:
            # Ultima checagem de proposito: assim a contagem diz quantos pares
            # VALIDOS o juiz nao calibrado custou, em vez de somar aqui os que ja
            # sairiam por empate ou inconsistencia.
            excluidos["judge-at-chance"] += 1
            continue

        pares.append((JURY, unidade, par[0], par[1], peso.value))

    registros: list[dict] = []
    por_fonte: Counter[str] = Counter()
    for fonte, unidade, escolhida, rejeitada, w in pares:
        novos = _registros(
            fmt, casos[unidade[0]], escolhida=escolhida, rejeitada=rejeitada, weight=w
        )
        registros.extend(novos)
        por_fonte[fonte] += len(novos)

    return registros, ExportReport(
        format=fmt,
        records=len(registros),
        pairs=len(pares),
        by_source=dict(sorted(por_fonte.items())),
        excluded={k: v for k, v in sorted(excluidos.items()) if v},
        weight=peso,
    )


def _assentos_do_veredito(registro) -> tuple[str, str] | None:
    """Quem ocupou o assento `a` e quem ocupou o `b`, lido do proprio artefato.

    **Errar isto e o pior defeito possivel deste modulo**: chosen e rejected
    trocados treinam o modelo ao contrario, e nada no arquivo de saida denuncia
    a inversao — os pares continuam bem formados.

    Por isso a fonte e o `meta` que `PairwiseProtocol._pedido` gravou em cada
    reply (`model_a` / `model_b`), e nao uma reconstrucao a partir da ordem
    alfabetica das chaves. A regra alfabetica e o fallback, e vale so quando o
    run tem exatamente dois modelos naquela unidade (ver `_par`).
    """
    for reply in (registro.verdict or {}).get("replies", []):
        meta = (reply.get("request") or {}).get("meta") or {}
        if meta.get("model_a") and meta.get("model_b"):
            return str(meta["model_a"]), str(meta["model_b"])
    return None


def _par(
    unidade: tuple[str, int],
    vencedor: str,
    *,
    casos: dict,
    textos: dict,
    modelos: dict,
    assentos: tuple[str, str] | None,
    excluidos: Counter,
) -> tuple[str, str] | None:
    """Traduz `(unidade, vencedor)` em `(texto escolhido, texto rejeitado)`.

    Devolve `None` depois de CONTAR o motivo — nenhum caminho aqui pode sumir
    com um par sem deixar rastro.
    """
    case_id, index = unidade
    if case_id not in casos:
        excluidos["case-missing"] += 1
        return None

    presentes = modelos.get(unidade, set())
    if assentos is None:
        # Sem o `meta`, a unica reconstrucao segura e a mesma regra alfabetica de
        # `PairwiseProtocol._assentos` — e ela so e segura com dois modelos. Um
        # run que rodou `delphi remote` tem um terceiro texto na mesma unidade, e
        # adivinhar qual par foi julgado inverteria chosen e rejected em silencio.
        if len(presentes) != 2:
            excluidos["seats-unknown"] += 1
            return None
        assentos = tuple(sorted(presentes))  # type: ignore[assignment]

    chave_a, chave_b = assentos
    escolhida = chave_a if vencedor == WINNER_A else chave_b
    rejeitada = chave_b if vencedor == WINNER_A else chave_a

    texto_escolhido = textos.get((case_id, index, escolhida)) or ""
    texto_rejeitado = textos.get((case_id, index, rejeitada)) or ""
    if not texto_escolhido.strip() or not texto_rejeitado.strip():
        # Uma geracao vazia como `rejected` ensinaria o modelo que o erro a
        # evitar e ficar calado, quando o que houve foi falha de geracao.
        excluidos["answer-missing"] += 1
        return None

    return texto_escolhido, texto_rejeitado


def _prompt(case) -> list[dict]:
    """O contexto como o modelo o recebeu: historico + a mensagem do turno."""
    mensagens = [
        {"role": str(turno.get("role", "user")), "content": str(turno.get("content", ""))}
        for turno in (getattr(case, "history", None) or [])
        if isinstance(turno, dict)
    ]
    mensagens.append({"role": "user", "content": case.message})
    return mensagens


def _resposta(texto: str) -> list[dict]:
    return [{"role": "assistant", "content": texto}]


def _registros(
    fmt: str, case, *, escolhida: str, rejeitada: str, weight: float | None
) -> list[dict]:
    """Os registros de UM par, no formato pedido."""
    prompt = _prompt(case)

    if fmt == PREFERENCE:
        return [
            {
                "prompt": prompt,
                "chosen": _resposta(escolhida),
                "rejected": _resposta(rejeitada),
                "weight": weight,
            }
        ]

    if fmt == SFT:
        # So a vencedora. A perdedora tambem e uma resposta plausivel, e treinar
        # nas duas ensinaria o modelo a produzir exatamente o que a preferencia
        # rejeitou.
        return [{"messages": prompt + _resposta(escolhida), "weight": weight}]

    # KTO: o par vira dois rotulos soltos, que e a conversao padrao. O `prompt`
    # repetido nas duas linhas nao e duplicata — a perda do KTO precisa do
    # exemplo positivo e do negativo para o mesmo contexto.
    return [
        {
            "prompt": prompt,
            "completion": _resposta(texto),
            "label": rotulo,
            "weight": weight,
        }
        for texto, rotulo in ((escolhida, True), (rejeitada, False))
    ]


__all__ = [
    "FORMATS",
    "HUMAN",
    "JURY",
    "KTO",
    "PREFERENCE",
    "SFT",
    "ExportReport",
    "JuryWeight",
    "UnknownFormat",
    "export_preferences",
    "jury_weight",
]
