"""Concordancia ENTRE jurados — a pergunta que `juror_agreement` nao responde.

O relatorio ja media o quanto o juiz erra contra o humano. Nao media se os
jurados sao INDEPENDENTES entre si, e a diferenca decide como ler todo o resto:
quando jurados erram de forma correlacionada, a acuracia do painel fica bem
abaixo do que votacao independente daria. Um painel de tres com kappa mutuo alto
e, para efeito de informacao, perto de um jurado com a conta tripla.

O teste que carrega mais decisao e
`test_jurados_SEMPRE_iguais_nao_saem_como_sem_dado`: kappa e indefinido sem
variacao, entao o pior caso — o painel inteiro se comportando como um jurado so
— e exatamente onde kappa cala. `unanimity` existe para falar ali.
"""

from __future__ import annotations

from delphi.analysis.agreement import inter_juror_agreement


def veredito(caso: str, indice: int, votos: dict[str, str]) -> dict:
    return {
        "case_id": caso,
        "sample_index": indice,
        "verdict": {"juror_votes": votos},
    }


def bateria(votos_por_par: list[dict[str, str]]) -> list[dict]:
    return [veredito(f"c{i}", 0, v) for i, v in enumerate(votos_por_par)]


# ── o caso que motivou a medida ─────────────────────────────────────────────


def test_jurados_SEMPRE_iguais_nao_saem_como_sem_dado():
    """O pior caso nao pode ser o mais silencioso.

    Kappa e indefinido quando nao ha variacao esperada, e tres jurados que
    votam igual em tudo caem ali: todo par sai `None`. Lido sozinho isso parece
    "sem dado" — e e o sinal mais forte de correlacao que existe.
    """
    r = inter_juror_agreement(bateria([{"j1": "a", "j2": "a", "j3": "a"}] * 6))
    assert r["mean"] is None, "kappa continua indefinido, e isso esta certo"
    assert r["unanimity"] == 1.0, "mas a unanimidade tem de denunciar o painel"
    assert r["units"] == 6


def test_um_painel_dividido_tem_unanimidade_baixa():
    r = inter_juror_agreement(
        bateria([{"j1": "a", "j2": "b"}, {"j1": "a", "j2": "a"}])
    )
    assert r["unanimity"] == 0.5


# ── kappa par a par ─────────────────────────────────────────────────────────


def test_o_kappa_sai_por_PAR_de_jurados_e_nao_agregado():
    """Um so numero esconderia qual assento e o redundante.

    Com tres jurados, dois correlacionados e um independente, a media parece
    aceitavel e a matriz mostra onde esta o problema.
    """
    r = inter_juror_agreement(
        bateria(
            [
                {"j1": "a", "j2": "a", "j3": "a"},
                {"j1": "b", "j2": "b", "j3": "a"},
                {"j1": "a", "j2": "a", "j3": "b"},
                {"j1": "b", "j2": "b", "j3": "b"},
            ]
        )
    )
    assert set(r["pairs"]) == {"j1|j2", "j1|j3", "j2|j3"}
    assert r["pairs"]["j1|j2"] == 1.0, "j1 e j2 votaram identico em tudo"
    assert r["pairs"]["j1|j3"] < 1.0


def test_so_as_unidades_que_os_DOIS_julgaram_entram_no_par():
    """Jurado excluido por inconsistencia nao votou naquele par.

    Completar o buraco com qualquer coisa inventaria concordancia ou
    discordancia — e a exclusao ja foi uma decisao registrada.
    """
    r = inter_juror_agreement(
        [
            veredito("c1", 0, {"j1": "a", "j2": "a"}),
            veredito("c2", 0, {"j1": "b"}),  # j2 excluido aqui
            veredito("c3", 0, {"j1": "b", "j2": "b"}),
            veredito("c4", 0, {"j1": "a", "j2": "b"}),
        ]
    )
    # Tres unidades comuns, nao quatro.
    assert r["units"] == 3


def test_a_media_ignora_par_indefinido_em_vez_de_conta_lo_como_zero():
    """`None` fora da media e a regra do modulo inteiro.

    Contar indefinido como zero puxaria a media para baixo e faria um painel
    sem variacao parecer um painel em discordancia — que sao opostos.
    """
    r = inter_juror_agreement(
        bateria(
            [
                {"j1": "a", "j2": "a", "j3": "a"},
                {"j1": "a", "j2": "a", "j3": "b"},
                {"j1": "a", "j2": "a", "j3": "a"},
                {"j1": "a", "j2": "a", "j3": "b"},
            ]
        )
    )
    assert r["pairs"]["j1|j2"] is None, "j1 e j2 usaram uma categoria so"
    assert r["mean"] is not None, "os outros pares continuam calculaveis"


# ── casos degenerados ───────────────────────────────────────────────────────


def test_um_jurado_so_nao_tem_com_quem_concordar():
    """`None`, e nao `0.0`: zero afirmaria discordancia que nao foi medida."""
    r = inter_juror_agreement(bateria([{"j1": "a"}] * 3))
    assert r["pairs"] == {}
    assert r["mean"] is None
    assert r["unanimity"] is None


def test_bateria_sem_juri_devolve_estrutura_vazia_e_nao_estoura():
    """Protocolo pairwise nao grava `juror_votes`, e o relatorio e o mesmo."""
    r = inter_juror_agreement([{"case_id": "c1", "sample_index": 0, "verdict": {}}])
    assert r == {
        "pairs": {},
        "mean": None,
        "jurors": [],
        "unanimity": None,
        "units": 0,
        "discard_rate": {},
    }


def test_lista_vazia_nao_estoura():
    assert inter_juror_agreement([])["jurors"] == []


# ── descarte por assento ────────────────────────────────────────────────────


def test_o_descarte_aparece_POR_JURADO_e_nao_como_soma():
    """`abstentions` no veredito e um agregado, e agregado esconde o assento.

    Um jurado que falha em metade da bateria vira um numero maior dentro de uma
    soma, e o relatorio mostra um painel de tres que na pratica julgou com dois
    em metade dos pares. A decisao que este numero informa e trocar o modelo
    DAQUELE assento — e ninguem troca o que nao ve.
    """
    r = inter_juror_agreement(
        [
            veredito("c1", 0, {"j1": "a", "j2": "a", "j3": "a"}),
            {
                "case_id": "c2",
                "sample_index": 0,
                "verdict": {"juror_votes": {"j1": "b", "j2": "b"}, "excluded_jurors": ["j3"]},
            },
            {
                "case_id": "c3",
                "sample_index": 0,
                "verdict": {"juror_votes": {"j1": "a", "j2": "b"}, "excluded_jurors": ["j3"]},
            },
            veredito("c4", 0, {"j1": "a", "j2": "a", "j3": "a"}),
        ]
    )
    assert r["discard_rate"]["j3"] == 0.5
    assert r["discard_rate"]["j1"] == 0.0


def test_um_par_em_que_o_painel_INTEIRO_se_perdeu_entra_na_conta():
    """E o par que mais nao pode sumir da estatistica.

    Sem voto nenhum ele nao contribui para kappa nem para unanimidade; se
    tambem saisse do denominador do descarte, um painel que falha muito
    pareceria ter falhado pouco.
    """
    r = inter_juror_agreement(
        [
            veredito("c1", 0, {"j1": "a", "j2": "a"}),
            {
                "case_id": "c2",
                "sample_index": 0,
                "verdict": {"juror_votes": {}, "excluded_jurors": ["j1", "j2"]},
            },
        ]
    )
    assert r["discard_rate"] == {"j1": 0.5, "j2": 0.5}


def test_sem_juri_o_descarte_e_um_dicionario_vazio():
    assert inter_juror_agreement([])["discard_rate"] == {}
