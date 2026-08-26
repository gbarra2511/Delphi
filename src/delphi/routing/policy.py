"""Politicas de roteamento: decidir local ou remoto, por mensagem.

Nenhuma politica aqui gera texto. Com as respostas locais e remotas ja geradas e
rotuladas, **toda politica e selecao sobre uma tabela** — e e por isso que varrer
o limiar custa segundos e zero dolares.

O que se compara nao e "a politica acerta?" e sim **quanto do ganho possivel ela
captura**. Por isso os baselines nao sao decoracao: sem o aleatorio na mesma taxa
de escalacao, um roteador que so descobriu que escalar ajuda passaria por
roteador que aprendeu algo.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Protocol

LOCAL = "local"
REMOTE = "remoto"

SUFFICIENT = "suficiente"


class MissingLabel(KeyError):
    """Falta rotulo para decidir. Nao se adivinha."""


@dataclass(frozen=True)
class RoutingUnit:
    """Uma mensagem a rotear.

    Carrega IDENTIDADE, nao so texto: o oraculo consulta o rotulo por
    `(case_id, sample_index)`, e usar o texto como chave quebraria em conversa
    com mensagem repetida — "ok", "sim", "obrigado" aparecem centenas de vezes
    num corpus real.
    """

    case_id: str
    sample_index: int
    message: str = ""
    history: list[dict] = field(default_factory=list)
    #: Conversa de origem. E a unidade de reamostragem do bootstrap: mensagens
    #: da mesma conversa nao sao independentes, e trata-las como se fossem
    #: produz banda estreita demais. Ausente, cai no proprio `case_id` — leitura
    #: conservadora, que nao agrupa o que nao sabe agrupar.
    cluster_id: str | None = None

    @property
    def key(self) -> tuple[str, int]:
        return (self.case_id, self.sample_index)

    @property
    def cluster(self) -> str:
        return self.cluster_id or self.case_id


@dataclass(frozen=True)
class Decision:
    """Para onde vai, com que confianca, e por que.

    A `reason` nao e log: e o que permite auditar uma decisao especifica quando
    alguem aponta para um caso na apresentacao e pergunta "por que essa foi
    para o remoto?".
    """

    destination: str
    confidence: float
    reason: str

    @property
    def escalated(self) -> bool:
        return self.destination == REMOTE

    def to_dict(self) -> dict:
        return {
            "destination": self.destination,
            "confidence": self.confidence,
            "reason": self.reason,
        }


class RoutingPolicy(Protocol):
    """O contrato. Uma funcao: decidir."""

    name: str

    def decide(self, unit: RoutingUnit) -> Decision: ...


# ── baselines triviais ───────────────────────────────────────────────────


@dataclass(frozen=True)
class AlwaysLocal:
    """O piso: qualidade sem gastar nada."""

    name: str = "sempre-local"

    def decide(self, unit: RoutingUnit) -> Decision:
        return Decision(LOCAL, 0.0, "politica sempre-local")


@dataclass(frozen=True)
class AlwaysRemote:
    """O teto de qualidade, ao custo maximo."""

    name: str = "sempre-remoto"

    def decide(self, unit: RoutingUnit) -> Decision:
        return Decision(REMOTE, 1.0, "politica sempre-remoto")


# ── aleatorio ────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class RandomPolicy:
    """Escala uma fracao `rate` das mensagens, sorteada.

    **E o baseline que quase todo mundo esquece, e o mais importante.** Se o
    roteador treinado nao bate o sorteio na mesma taxa de escalacao, ele nao
    aprendeu nada sobre dificuldade — so descobriu que escalar ajuda.

    A decisao e deterministica POR MENSAGEM, derivada de `(seed, case_id,
    indice)` em vez de um gerador sequencial. Duas consequencias que importam:
    a curva e refazivel, e a decisao de uma mensagem nao depende da ordem em que
    as mensagens chegaram — com gerador sequencial, reordenar a entrada mudaria
    quem escala.
    """

    rate: float
    seed: int
    name: str = "aleatorio"

    def __post_init__(self) -> None:
        if not 0.0 <= self.rate <= 1.0:
            raise ValueError(f"rate deve estar em [0, 1], veio {self.rate}")

    def decide(self, unit: RoutingUnit) -> Decision:
        sorteio = random.Random(f"{self.seed}:{unit.case_id}:{unit.sample_index}").random()
        if sorteio < self.rate:
            return Decision(REMOTE, self.rate, f"sorteio {sorteio:.4f} < taxa {self.rate}")
        return Decision(LOCAL, 1.0 - self.rate, f"sorteio {sorteio:.4f} >= taxa {self.rate}")


# ── oraculo ──────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class OraclePolicy:
    """O teto do ROTEAMENTO — nao da qualidade. E a regua, nao uma politica
    implementavel: ela usa o rotulo que so existe depois de julgar.

    Escala quando **o local falhou E o remoto acertou**. Nao simplesmente
    quando o local falhou: escalar mensagem que o remoto tambem erra gasta
    dinheiro sem ganhar qualidade, e um "oraculo" que faz isso subestima o
    proprio teto — o que faria qualquer roteador parecer melhor do que e.

    E **por modelo**: as falhas sao de cada um. Um oraculo unico daria aos dois
    modelos uma regua que nao serve a nenhum.
    """

    labels: dict
    local: str
    remote: str
    name: str = "oraculo"

    def decide(self, unit: RoutingUnit) -> Decision:
        rotulos = self.labels.get(unit.key)
        if not rotulos:
            raise MissingLabel(
                f"No label for {unit.key}. The oracle does not guess: treating "
                "absence as 'does not escalate' would inflate the policy's "
                "quality exactly where the data is missing."
            )
        for modelo in (self.local, self.remote):
            if modelo not in rotulos:
                raise MissingLabel(f"No label for model '{modelo}' at {unit.key}.")

        local_ok = rotulos[self.local] == SUFFICIENT
        remoto_ok = rotulos[self.remote] == SUFFICIENT

        if local_ok:
            return Decision(LOCAL, 1.0, "local was already enough")
        if remoto_ok:
            return Decision(REMOTE, 1.0, "local failed and remote solves it")
        return Decision(LOCAL, 1.0, "local failed but so did remote — escalating does not help")


# ── confianca do proprio SLM ─────────────────────────────────────────────


@dataclass(frozen=True)
class SlmConfidencePolicy:
    """A alternativa barata: o proprio modelo local diz se confia na resposta.

    Se ela empatar com o classificador treinado, o pipeline de treino nao se
    paga — e saber isso e um dos resultados do Plano A.

    Ressalva que vale estar no codigo: isto e **cascata, nao roteamento**. A
    resposta local ja foi gerada quando a confianca existe, entao o custo de
    geracao local sempre foi pago. Em operacao isso muda a conta de latencia,
    nao a de dinheiro (o local e gratis) — mas muda.
    """

    confidences: dict
    threshold: float
    name: str = "confianca-slm"

    def __post_init__(self) -> None:
        if not 0.0 <= self.threshold <= 1.0:
            raise ValueError(f"threshold deve estar em [0, 1], veio {self.threshold}")

    def decide(self, unit: RoutingUnit) -> Decision:
        if unit.key not in self.confidences:
            raise MissingLabel(
                f"No confidence recorded for {unit.key}. Treating absence as "
                "high confidence would hide exactly the messages where the "
                "model did not know what to say."
            )
        confianca = float(self.confidences[unit.key])
        if confianca < self.threshold:
            return Decision(
                REMOTE, 1.0 - confianca, f"confianca {confianca:.3f} < limiar {self.threshold}"
            )
        return Decision(
            LOCAL, confianca, f"confianca {confianca:.3f} >= limiar {self.threshold}"
        )


def apply(policy: RoutingPolicy, units: list[RoutingUnit]) -> dict:
    """Roda uma politica sobre as unidades. Devolve `{chave: Decision}`.

    Existe para a curva nao precisar repetir o laco cinco vezes, e para a taxa
    de escalacao sair de um lugar so.
    """
    return {u.key: policy.decide(u) for u in units}


def escalation_rate(decisions: dict) -> float | None:
    """Fracao escalada. `None` sem decisao nenhuma — nao 0.0.

    Zero diria "nunca escalou", que e afirmacao sobre uma politica que nao
    rodou.
    """
    if not decisions:
        return None
    return sum(1 for d in decisions.values() if d.escalated) / len(decisions)
