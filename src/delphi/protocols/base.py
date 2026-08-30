"""As formas do julgamento e o contrato do protocolo.

Um protocolo tem DUAS funcoes, nao uma, e a divisao e o que faz swap de
posicao e juri serem composicao em vez de caso especial espalhado pelo codigo:

- `render` monta as requisicoes e **nao dispara nada**. Generaliza a
  propriedade que o juiz da v1 ja valorizava — a fronteira do que sai da
  maquina precisa ser inspecionavel sem custar uma chamada. Com swap sao 2
  requisicoes; com juri de 3 e swap, 6.
- `aggregate` dobra as respostas num veredito, e e onde nasce a
  metainformacao que a v1 nao tinha: as ordens concordaram? o jurado se
  absteve? qual a dispersao do painel?

Entre as duas, o estagio `judge` despacha — com cache, concorrencia e, quando
util, Batch API. Nenhum protocolo sabe disso.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from delphi.judge_schema import Judgment

#: Vencedores possiveis de um veredito.
WINNER_A = "a"
WINNER_B = "b"
TIE = "empate"

#: `inconsistente` NAO e empate, e a distincao e deliberada. Empate significa
#: que as respostas sao equivalentes; inconsistente significa que o JUIZ falhou
#: naquele par — deu vereditos opostos ao ver o mesmo conteudo em outra ordem.
#: Agregar os dois esconderia exatamente o defeito que o swap existe para
#: revelar (spec §5.1).
INCONSISTENT = "inconsistente"

ORDER_AB = "ab"
ORDER_BA = "ba"

#: Os protocolos cujo veredito e uma PREFERENCIA entre duas respostas.
#:
#: Existe porque `verdicts.jsonl` e um arquivo SO, e `delphi label` grava ali os
#: vereditos pontuais de suficiencia — mesma chave `(case_id, sample_index)`, e
#: `winner` em `{suficiente, insuficiente, ambiguo}` em vez de `{a, b, empate}`.
#:
#: Num run que rodou `judge` E `label` — que e exatamente o pipeline de
#: roteamento que a plataforma suporta — quem monta um dicionario por chave sem
#: filtrar fica com o ULTIMO veredito lido, tipicamente o pontual. Dai o kappa
#: do juiz passa a comparar `suficiente` contra `a`, e colapsa.
#:
#: O defeito e silencioso e aponta para o lado errado: o relatorio diz que o
#: juiz e pessimo quando o que houve foi mistura de vocabulario. Quem le
#: `read_verdicts()` para falar de preferencia filtra por isto.
PAIR_PROTOCOLS = ("pairwise", "jury")


@dataclass(frozen=True)
class JudgeRequest:
    """Exatamente o que sai da maquina. Existe para ser mostrado antes."""

    system: str
    user: str
    #: `order` (`"ab"`/`"ba"`) e `juror` (chave do jurado). O `order` e o que
    #: permite desinverter o veredito; o `juror`, rotear a resposta de volta
    #: para quem perguntou.
    meta: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"system": self.system, "user": self.user, "meta": dict(self.meta)}

    @classmethod
    def from_dict(cls, d: dict) -> JudgeRequest:
        return cls(system=d["system"], user=d["user"], meta=dict(d.get("meta", {})))


@dataclass(frozen=True)
class JudgeReply:
    """A resposta a uma requisicao. `judgment` e None quando houve erro."""

    request: JudgeRequest
    judgment: Judgment | None = None
    from_cache: bool = False
    error: str | None = None

    @property
    def abstained(self) -> bool:
        """Erro do provedor vira ABSTENCAO, nao veredito.

        Contar falha de rede como empate empurraria o resultado para o meio e
        esconderia quantos julgamentos realmente aconteceram.
        """
        return self.judgment is None

    def to_dict(self) -> dict:
        return {
            "request": self.request.to_dict(),
            "judgment": self.judgment.model_dump() if self.judgment else None,
            "from_cache": self.from_cache,
            "error": self.error,
        }


@dataclass(frozen=True)
class Verdict:
    """O julgamento de um par, ja agregado e ja auditado."""

    winner: str
    #: `{"a": {criterio: nota}, "b": {...}}` — media entre ordens e jurados.
    scores: dict = field(default_factory=dict)
    position_consistent: bool = True
    #: Fracao dos jurados consistentes que votou no vencedor. `None` fora do juri.
    #:
    #: **Este numero sozinho nao diz se os jurados sao independentes**, e por isso
    #: `juror_votes` existe ao lado. Tres jurados que sempre concordam dao `1.0`
    #: aqui — exatamente o mesmo valor de tres jurados independentes que
    #: concordaram neste par. As duas situacoes sao indistinguiveis por par, e
    #: separa-las exige olhar a BATERIA inteira.
    juror_agreement: float | None = None
    #: O voto de CADA jurado consistente, `{chave: vencedor}`. `{}` fora do juri.
    #:
    #: Sem isto a correlacao entre jurados e incalculavel depois do fato, e a
    #: literatura e direta a respeito: quando jurados erram de forma
    #: correlacionada, a acuracia do painel fica muito abaixo do que votacao
    #: independente daria — somar jurado deixa de somar sinal. Medir isso exige os
    #: votos individuais ao longo da bateria, nao a fracao agregada por par.
    #:
    #: Jurado excluido por inconsistencia NAO entra: ele nao votou, e um voto
    #: inventado para ele contaminaria a matriz de concordancia.
    juror_votes: dict[str, str] = field(default_factory=dict)
    abstentions: int = 0
    #: Jurados excluidos do voto por inconsistencia. Registrado, nunca silencioso.
    excluded_jurors: list[str] = field(default_factory=list)
    replies: list[JudgeReply] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "winner": self.winner,
            "scores": self.scores,
            "position_consistent": self.position_consistent,
            "juror_agreement": self.juror_agreement,
            "juror_votes": dict(self.juror_votes),
            "abstentions": self.abstentions,
            "excluded_jurors": list(self.excluded_jurors),
            "replies": [r.to_dict() for r in self.replies],
        }


class JudgeProtocol(Protocol):
    """O contrato. Estrutural, nao heranca — pelo mesmo motivo do RuntimeAdapter."""

    name: str

    def render(self, case, responses: dict[str, str]) -> list[JudgeRequest]:
        """Monta as requisicoes. NAO dispara nenhuma."""
        ...

    def aggregate(self, replies: list[JudgeReply]) -> Verdict:
        """Dobra as respostas num veredito."""
        ...


def mean_scores(por_modelo: dict[str, list[dict]]) -> dict:
    """Media das notas por criterio, por modelo.

    Recebe `{"a": [{crit: nota}, ...], "b": [...]}` — uma entrada por
    julgamento valido — e devolve a media. Criterio ausente num julgamento nao
    entra na conta daquele criterio em vez de contar zero: um jurado que se
    absteve nao e um jurado que deu nota minima.
    """
    saida: dict[str, dict[str, float]] = {}
    for modelo, entradas in por_modelo.items():
        acumulado: dict[str, list[float]] = {}
        for entrada in entradas:
            for criterio, nota in entrada.items():
                acumulado.setdefault(criterio, []).append(float(nota))
        saida[modelo] = {c: sum(v) / len(v) for c, v in acumulado.items() if v}
    return saida
