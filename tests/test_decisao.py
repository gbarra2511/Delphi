"""A resposta em uma frase, e quando a resposta e "nao confie neste run".

O `report.json` tinha trinta chaves e todas eram medicao. Este modulo produz a
UNICA que responde a pergunta de quem abriu a tela — e o teste que carrega mais
decisao e `test_instrumento_degradado_ganha_de_resultado_decisivo`: dizer "B e
melhor" com um juiz viesado e pior que nao dizer nada, porque a frase e lembrada
e a ressalva nao.
"""

from __future__ import annotations

from delphi.analysis.decisao import (
    CONTROL,
    DECISIVE,
    INCONCLUSIVE,
    UNCALIBRATED,
    UNTRUSTWORTHY,
    decidir,
)


def _bootstrap(estimate: float, baixo: float, alto: float) -> dict:
    return {"estimate": estimate, "ci_low": baixo, "ci_high": alto}


# ── os tres desfechos ───────────────────────────────────────────────────────


def test_intervalo_que_exclui_o_nulo_e_decisivo():
    d = decidir(
        bootstrap=_bootstrap(0.777, 0.651, 0.889),
        positive_model="b",
        judge_kappa=0.8,
    )
    assert d.verdict == DECISIVE
    assert d.winner == "b"
    assert d.fraction == (3, 4), "0,777 arredonda para 3 de cada 4"


def test_intervalo_que_atravessa_o_nulo_e_inconclusivo():
    """Nao e fracasso: e o desfecho honesto de quase todo estudo pequeno.

    A plataforma nasceu para dize-lo sem constrangimento — reportar 56% como
    vitoria quando o intervalo vai de 43% a 69% e o erro que ela existe para
    nao cometer.
    """
    d = decidir(bootstrap=_bootstrap(0.563, 0.435, 0.692), positive_model="b")
    assert d.verdict == INCONCLUSIVE
    assert d.fraction is None, "sem vencedor nao ha fracao a mostrar"


def test_controle_de_identidade_nunca_anuncia_um_alias_como_vencedor():
    d = decidir(
        bootstrap=_bootstrap(0.9, 0.8, 0.95),
        positive_model="b",
        other_model="a",
        study_design="identity_control",
    )
    assert d.verdict == CONTROL
    assert d.winner is None and d.fraction is None


def test_instrumento_degradado_reprova_tambem_o_controle():
    d = decidir(
        bootstrap=_bootstrap(0.5, 0.4, 0.6),
        positive_model="b",
        study_design="identity_control",
        positional_bias={"p_value": 0.0001},
    )
    assert d.verdict == UNTRUSTWORTHY
    assert "position-bias" in d.reasons


def test_instrumento_degradado_ganha_de_resultado_decisivo():
    """A ordem entre os desfechos, e ela e a decisao central do modulo.

    O intervalo abaixo e decisivo por qualquer medida. Nao importa: com vies de
    posicao significativo, a taxa mede a ORDEM tanto quanto o conteudo, e
    anunciar um vencedor seria emprestar credibilidade a um numero que nao a
    tem. A frase e lembrada; a ressalva no rodape, nao.
    """
    d = decidir(
        bootstrap=_bootstrap(0.777, 0.651, 0.889),
        positive_model="b",
        positional_bias={"p_value": 0.0004},
    )
    assert d.verdict == UNTRUSTWORTHY
    assert d.winner is None and d.fraction is None
    assert "position-bias" in d.reasons


# ── o que torna um run inutilizavel ─────────────────────────────────────────


def test_modo_rapido_nunca_sustenta_afirmacao():
    d = decidir(bootstrap=_bootstrap(0.9, 0.8, 0.95), positive_model="b", quick=True)
    assert d.verdict == UNTRUSTWORTHY and "quick-mode" in d.reasons


def test_juiz_no_acaso_derruba_o_run():
    d = decidir(
        bootstrap=_bootstrap(0.8, 0.7, 0.9), positive_model="b", judge_kappa=0.15
    )
    assert d.verdict == UNTRUSTWORTHY and "judge-at-chance" in d.reasons


def test_desacordo_humano_derruba_o_run_quando_foi_medido():
    d = decidir(
        bootstrap=_bootstrap(0.8, 0.7, 0.9),
        positive_model="b",
        human_alpha=0.5,
    )
    assert d.verdict == UNTRUSTWORTHY
    assert "human-disagreement" in d.reasons


def test_intervalo_corrigido_governa_a_decisao():
    bruto = _bootstrap(0.8, 0.7, 0.9)
    bruto["corrected"] = {
        "estimate": 0.56,
        "ci_low": 0.43,
        "ci_high": 0.69,
        "usable_iterations": 100,
    }
    assert decidir(bootstrap=bruto, positive_model="b").verdict == INCONCLUSIVE


def test_sem_gold_set_o_run_e_preliminar_e_nao_anuncia_vencedor():
    d = decidir(bootstrap=_bootstrap(0.8, 0.7, 0.9), positive_model="b", judge_kappa=None)
    assert d.verdict == UNCALIBRATED
    assert d.winner is None
    assert d.reasons == ["no-human-calibration"]


def test_os_motivos_saem_TODOS_e_nao_so_o_primeiro():
    """Esconder o segundo faria a pessoa consertar um e voltar para o mesmo lugar."""
    d = decidir(
        bootstrap=_bootstrap(0.8, 0.7, 0.9),
        positive_model="b",
        quick=True,
        judge_kappa=0.1,
        positional_bias={"p_value": 0.0001},
    )
    assert set(d.reasons) == {"quick-mode", "position-bias", "judge-at-chance"}


def test_o_motivo_e_CODIGO_e_nao_frase():
    """Prosa vinda do servidor nao traduz — a mesma licao do painel de prontidao.

    A tela monta a frase a partir do codigo, no idioma ativo. Mandar a sentenca
    pronta faria o relatorio aparecer em ingles no meio de uma tela em portugues.
    """
    d = decidir(bootstrap=_bootstrap(0.8, 0.7, 0.9), positive_model="b", quick=True)
    assert d.reasons == ["quick-mode"]
    assert all(" " not in m for m in d.reasons)


# ── o lado do intervalo ─────────────────────────────────────────────────────


def test_intervalo_abaixo_do_nulo_faz_o_OUTRO_modelo_vencer():
    """`positive_model` diz de quem e a TAXA, nao quem ganhou.

    [0,10 - 0,35] e tao decisivo quanto [0,65 - 0,89] — so que a favor do outro
    modelo. Devolver "sem vencedor" ali jogaria fora metade dos desfechos
    conclusivos, e sao justamente os que dizem "o modelo novo piorou".
    """
    d = decidir(
        bootstrap=_bootstrap(0.22, 0.10, 0.35),
        positive_model="b",
        other_model="a",
        judge_kappa=1.0,
    )
    assert d.verdict == DECISIVE
    assert d.winner == "a"
    assert d.fraction == (3, 4), "a vence 78% das vezes — a fracao e do VENCEDOR"


# ── a fracao ────────────────────────────────────────────────────────────────


def test_a_fracao_nao_finge_precisao_que_o_dado_nao_tem():
    """Com ~100 pares, o terceiro digito de 77,7% e ficcao.

    A fracao carrega a ordem de grandeza e nada mais. O numero exato continua no
    relatorio, um clique abaixo.
    """
    def f(v):
        return decidir(
            bootstrap=_bootstrap(v, 0.6, 0.9),
            positive_model="b",
            judge_kappa=1.0,
        ).fraction

    assert f(0.75) == (3, 4)
    assert f(0.80) == (4, 5)
    assert f(0.67) == (2, 3)


def test_a_fracao_CEDE_para_o_lado_do_nulo():
    """Nao e a fracao mais proxima: e a que nao passa da taxa medida.

    `0,777` esta matematicamente mais perto de `0,80` — e "4 de cada 5"
    afirmaria mais do que foi medido. A frase do topo e a unica coisa que muita
    gente vai ler, e ela nao pode inflar por arredondamento.

    Mesma regra que faz o resto da plataforma preferir a leitura conservadora
    quando ha duas defensaveis.
    """
    def f(v):
        return decidir(
            bootstrap=_bootstrap(v, 0.6, 0.95),
            positive_model="b",
            judge_kappa=1.0,
        ).fraction

    assert f(0.777) == (3, 4), "0,777 nao vira '4 de cada 5'"
    assert f(0.799) == (3, 4)
    assert f(0.899) == (4, 5)
    assert f(0.55) == (1, 2), "abaixo da menor fracao, 'metade' nao afirma nada"


def test_run_sem_analise_e_inconclusivo_e_nao_suspeito():
    """Sem intervalo nao ha o que afirmar — e isso e o estado normal de um run
    julgado que ainda nao passou pelo `analyze`."""
    assert decidir(bootstrap=None, positive_model="b").verdict == INCONCLUSIVE
    assert decidir(bootstrap={}, positive_model="b").verdict == INCONCLUSIVE
