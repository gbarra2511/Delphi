"""Juri de jurados independentes.

Um juiz unico e um instrumento com vies proprio: o modelo que julga tende a
premiar o que se parece com o que ele mesmo produziria, e nenhum swap corrige
isso. O painel existe para que essa preferencia de familia nao seja confundida
com qualidade — por isso a regra dura da spec §6.2 e que os jurados venham de
familias diferentes entre si e diferentes dos candidatos.

Aqui o juri e COMPOSICAO, nao caso especial: cada assento e um protocolo
qualquer (hoje, pareado com swap), e este modulo so roteia as respostas de volta
para quem perguntou e conta votos. Quem se contradisse no swap perde o voto —
mas fica registrado, porque a quantidade de jurados descartados e um resultado
do estudo, nao um detalhe de implementacao.
"""

from __future__ import annotations

from collections import Counter

from delphi.protocols.base import (
    INCONSISTENT,
    TIE,
    WINNER_A,
    WINNER_B,
    JudgeProtocol,
    JudgeReply,
    JudgeRequest,
    Verdict,
    mean_scores,
)

#: Menos que isto nao e painel: com um voto nao existe maioria, e chamar o voto
#: unico de veredito do juri esconderia que os outros assentos falharam.
QUORUM_MINIMO = 2


class JuryProtocol:
    """N jurados, um veredito. Cada jurado agrega o proprio par de ordens."""

    name = "jury"

    def __init__(self, members: list[JudgeProtocol]) -> None:
        if not members:
            raise ValueError("A jury needs at least one juror.")
        self.members = list(members)
        self._por_jurado: dict[str, JudgeProtocol] = {}
        for membro in self.members:
            chave = _chave(membro)
            if chave in self._por_jurado:
                raise ValueError(
                    f"Duplicate juror key: '{chave}'. One juror's answers "
                    "would land in the other's tally, and exclusion for "
                    "inconsistency would point at the wrong juror."
                )
            self._por_jurado[chave] = membro

    @property
    def jurors(self) -> list[str]:
        """As chaves, na ordem dos assentos. O estagio usa para achar backends."""
        return list(self._por_jurado)

    # -- render ---------------------------------------------------------------

    def render(self, case, responses: dict[str, str]) -> list[JudgeRequest]:
        """Concatena as requisicoes dos jurados. Juri de 3 com swap da 6."""
        pedidos: list[JudgeRequest] = []
        for membro in self.members:
            pedidos.extend(membro.render(case, responses))
        return pedidos

    # -- aggregate ------------------------------------------------------------

    def aggregate(self, replies: list[JudgeReply]) -> Verdict:
        """Um veredito por jurado, depois voto majoritario entre os consistentes.

        A ordem das etapas importa: excluir ANTES de contar e o que impede um
        jurado que seguiu a posicao de decidir o par. Se sobrar menos que
        `QUORUM_MINIMO`, o par sai como `inconsistente` em vez de ser decidido
        por um voto solitario.
        """
        por_jurado = self._rotear(replies)

        vereditos = [
            (chave, membro.aggregate(por_jurado.get(chave, [])))
            for chave, membro in self._por_jurado.items()
        ]
        consistentes = [(c, v) for c, v in vereditos if v.position_consistent]
        excluidos = [c for c, v in vereditos if not v.position_consistent]
        abstencoes = sum(v.abstentions for _, v in vereditos)
        notas = mean_scores(
            {
                WINNER_A: [v.scores.get(WINNER_A, {}) for _, v in consistentes],
                WINNER_B: [v.scores.get(WINNER_B, {}) for _, v in consistentes],
            }
        )

        if len(consistentes) < QUORUM_MINIMO:
            return Verdict(
                winner=INCONSISTENT,
                scores=notas,
                position_consistent=False,
                # Sem painel nao existe fracao de concordancia. `None` e nao
                # `0.0`: zero afirmaria discordancia total, que nao foi medida.
                juror_agreement=None,
                abstentions=abstencoes,
                excluded_jurors=excluidos,
                replies=list(replies),
            )

        contagem = Counter(v.winner for _, v in consistentes)
        maior = max(contagem.values())
        lideres = [voto for voto, n in contagem.items() if n == maior]
        # Painel dividido ao meio nao e juiz falhando: e ausencia de diferenca
        # detectavel. Chamar de inconsistente descartaria um par em que todos os
        # jurados foram coerentes com eles mesmos e apenas discordaram.
        vencedor = lideres[0] if len(lideres) == 1 else TIE

        return Verdict(
            winner=vencedor,
            scores=notas,
            position_consistent=True,
            #: Fracao dos consistentes que votou com a maioria. Com voto
            #: empatado, e o tamanho do maior bloco — o que informa quao
            #: dividido o painel estava, em vez de zero.
            juror_agreement=maior / len(consistentes),
            # So os CONSISTENTES. Um jurado excluido nao votou, e registrar um
            # voto para ele contaminaria a matriz de concordancia com um
            # julgamento que a plataforma acabou de recusar.
            juror_votes={chave: v.winner for chave, v in consistentes},
            abstentions=abstencoes,
            excluded_jurors=excluidos,
            replies=list(replies),
        )

    def _rotear(self, replies: list[JudgeReply]) -> dict[str, list[JudgeReply]]:
        """Cada resposta volta para o jurado que perguntou.

        Resposta de jurado desconhecido levanta em vez de ser descartada: um
        descarte silencioso mudaria o quorum e o veredito sem deixar rastro.
        """
        saida: dict[str, list[JudgeReply]] = {}
        for reply in replies:
            chave = reply.request.meta.get("juror")
            if chave not in self._por_jurado:
                raise ValueError(
                    f"Answer from juror '{chave}', which is not in the jury "
                    f"{sorted(self._por_jurado)}. Ignoring it would change the "
                    "quorum silently."
                )
            saida.setdefault(chave, []).append(reply)
        return saida


def _chave(membro: JudgeProtocol) -> str:
    """A etiqueta do assento. Sem ela nao ha como rotear nem excluir."""
    chave = getattr(membro, "juror", None)
    if not chave:
        raise ValueError(
            f"Juror with no key: {membro!r}. Answer routing uses "
            "`meta['juror']`, which comes from the protocol's `juror` attribute."
        )
    return str(chave)


__all__ = ["QUORUM_MINIMO", "JuryProtocol"]
