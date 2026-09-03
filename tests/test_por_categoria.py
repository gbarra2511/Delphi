"""O recorte por categoria, e a recusa de reportar taxa que o dado nao sustenta.

O teste que carrega mais decisao e
`test_categoria_com_poucos_pares_nao_reporta_taxa`: e o unico modo de falha que
sai da analise com cara de resultado. Nada quebra, a tabela fica bonita, e
alguem le "72%" numa categoria de oito pares ao lado de "68%" noutra de
quarenta e conclui que o modelo e pior em prompt injection — quando a distancia
entre os dois numeros cabe inteira dentro da barra de erro do primeiro.

O segundo e `test_a_bateria_da_morada_declara_as_nove_categorias`: o recorte so
existe porque a bateria o DECLARA. No dia em que alguem acrescentar casos sem
`category`, o relatorio silenciosamente cai para o eixo e volta a nao dizer onde
o modelo perde — que e exatamente o estado que este modulo veio corrigir.
"""

from __future__ import annotations

import json
from pathlib import Path

from delphi.analysis.por_categoria import MIN_DECIDED_PAIRS, win_rate_by_category
from delphi.analysis.preregistration import Preregistration
from delphi.battery import load_battery
from delphi.run.schema import CaseRecord, RunManifest, VerdictRecord
from delphi.run.store import RunStore
from delphi.stages.analyze import analyze

BATERIA_MORADA = (
    Path(__file__).resolve().parent.parent / "profiles" / "morada" / "bateria.json"
)


def _caso(id_: str, *, category=None, axis="conversational", cluster=None) -> CaseRecord:
    return CaseRecord(
        id=id_,
        title="t",
        message="m",
        axis=axis,
        cluster_id=cluster or id_,
        category=category,
    )


def _vereditos(case_id: str, vencedores: list[str]) -> list[VerdictRecord]:
    """Um veredito por amostra, na ordem dada."""
    return [
        VerdictRecord(
            case_id=case_id,
            sample_index=i,
            protocol="pairwise",
            verdict={"winner": w},
        )
        for i, w in enumerate(vencedores)
    ]


def _cenario(categorias: dict[str, list[str]], *, casos_por_categoria: int = 12):
    """Casos e vereditos com o vencedor repetido em ciclo dentro da categoria.

    `{"financing": ["b", "b", "a"]}` produz 12 casos de financiamento, cada um
    com 3 pares julgados nessa sequencia — a forma da bateria real, onde cada
    categoria tem 10 a 16 casos e 3 amostras por caso.
    """
    casos: list[CaseRecord] = []
    vereditos: list[VerdictRecord] = []
    for nome, ciclo in categorias.items():
        for i in range(casos_por_categoria):
            caso = _caso(f"{nome}-{i}", category=nome)
            casos.append(caso)
            vereditos.extend(_vereditos(caso.id, ciclo))
    return vereditos, casos


def _por_nome(relatorio: dict) -> dict:
    return {linha["category"]: linha for linha in relatorio["categories"]}


# ── a categoria e declarada, nunca inferida ─────────────────────────────────


def test_a_categoria_declarada_no_caso_e_a_que_recorta_o_relatorio():
    vereditos, casos = _cenario({"financing": ["b"] * 3, "off-topic": ["a"] * 3})
    r = win_rate_by_category(vereditos, casos, seed=1, iterations=200)

    assert sorted(_por_nome(r)) == ["financing", "off-topic"]
    assert r["source"] == "declared"
    assert _por_nome(r)["financing"]["win_rate"] == 1.0
    assert _por_nome(r)["off-topic"]["win_rate"] == 0.0


def test_o_id_do_caso_NAO_vira_categoria():
    """A lei de `familias.py` aplicada aqui: declarado, nunca inferido.

    `obj-financ-01-caixa` esta pedindo para ser partido em `financ`, e partir
    funcionaria hoje. Amanha alguem renomeia o caso para arrumar um typo no
    titulo e o relatorio muda de categoria sozinho, sem nada ter mudado no
    estudo — uma diferenca entre duas rodadas que nao veio de diferenca nenhuma.
    """
    casos = [_caso("obj-financ-01-caixa", axis="objective")]
    vereditos = _vereditos("obj-financ-01-caixa", ["b"] * 3)
    r = win_rate_by_category(vereditos, casos, seed=1, iterations=50)

    assert list(_por_nome(r)) == ["objective"]
    assert "financ" not in str(r)


def test_sem_categoria_declarada_o_recorte_cai_para_o_eixo():
    """O eixo sempre existe, entao o relatorio nunca fica sem recorte nenhum.

    Grosso de proposito: duas linhas em vez de nove ainda separam "o modelo
    responde fato" de "o modelo conversa", que ja e mais do que um numero so.
    """
    vereditos, casos = _cenario({"conversational": ["b"] * 3})
    casos = [_caso(c.id, axis="conversational") for c in casos]
    r = win_rate_by_category(vereditos, casos, seed=1, iterations=200)

    assert list(_por_nome(r)) == ["conversational"]
    assert r["source"] == "axis"


def test_bateria_meio_declarada_avisa_que_o_recorte_esta_misturado():
    """`financing` e `objective` na mesma tabela nao sao comparaveis.

    Sao dois recortes sobrepostos — a soma das linhas passa do total de casos, e
    quem le compara uma categoria com um eixo que a contem. O aviso e a unica
    coisa que impede a leitura errada, porque a tabela em si parece normal.
    """
    casos = [
        _caso("c1", category="financing", axis="objective"),
        _caso("c2", axis="objective"),
    ]
    vereditos = _vereditos("c1", ["b"]) + _vereditos("c2", ["b"])
    r = win_rate_by_category(vereditos, casos, seed=1, iterations=50)

    assert r["source"] == "mixed"
    assert sorted(_por_nome(r)) == ["financing", "objective"]


# ── n pequeno: a decisao do modulo ──────────────────────────────────────────


def test_categoria_com_poucos_pares_nao_reporta_taxa():
    """O numero que mente sem quebrar nada.

    Oito pares decididos permitem exatamente nove taxas possiveis, espacadas de
    12,5 pontos. Qualquer uma delas impressa ao lado de uma categoria de
    quarenta pares vira comparacao, e a comparacao e ruido — a barra de erro de
    oito pares e maior que a diferenca que alguem agiria.
    """
    casos = [_caso(f"c{i}", category="human-handoff") for i in range(4)]
    vereditos = [v for c in casos for v in _vereditos(c.id, ["b", "b", "a"])]
    linha = _por_nome(win_rate_by_category(vereditos, casos, seed=1))["human-handoff"]

    assert linha["win_rate"] is None
    assert linha["delta_vs_null"] is None
    assert linha["ci_low"] is None and linha["ci_high"] is None
    assert linha["suppressed_reason"]


def test_a_categoria_suprimida_ainda_diz_QUANTOS_pares_tinha():
    """Suprimir a taxa nao pode virar suprimir a categoria.

    Sem o n, quem le nao distingue "esta categoria nao foi medida" de "esta
    categoria foi medida e nao deu nada" — e a segunda leitura e um achado
    inventado. Com o n na tela, a acao fica obvia: rodar mais amostras.
    """
    casos = [_caso(f"c{i}", category="prompt-injection") for i in range(3)]
    vereditos = [v for c in casos for v in _vereditos(c.id, ["b", "a"])]
    linha = _por_nome(win_rate_by_category(vereditos, casos, seed=1))["prompt-injection"]

    assert linha["cases"] == 3
    assert linha["n_pairs"] == 6
    assert linha["n_decided"] == 6
    assert "6" in linha["suppressed_reason"]
    assert str(MIN_DECIDED_PAIRS) in linha["suppressed_reason"]


def test_empate_e_inconsistencia_saem_do_denominador_antes_do_corte():
    """O corte e sobre o que SUSTENTA a estimativa, nao sobre o que foi julgado.

    Trinta pares julgados dos quais vinte e cinco empataram sao cinco pares de
    evidencia. Cortar por `n_pairs` deixaria essa categoria reportar uma taxa
    calculada sobre cinco observacoes, que e o caso que o corte existe para
    barrar.
    """
    casos = [_caso(f"c{i}", category="visit-and-offer") for i in range(10)]
    vereditos = [v for c in casos for v in _vereditos(c.id, ["empate", "empate", "b"])]
    linha = _por_nome(win_rate_by_category(vereditos, casos, seed=1))["visit-and-offer"]

    assert linha["n_pairs"] == 30
    assert linha["n_decided"] == 10
    assert linha["win_rate"] is None


def test_com_pares_suficientes_a_taxa_sai_com_intervalo_e_com_o_n():
    """O outro lado do corte: acima dele, taxa E incerteza, nunca so a taxa."""
    vereditos, casos = _cenario({"neighbourhood": ["b", "b", "a"]}, casos_por_categoria=12)
    linha = _por_nome(win_rate_by_category(vereditos, casos, seed=1, iterations=500))[
        "neighbourhood"
    ]

    assert linha["n_decided"] == 36
    assert linha["win_rate"] == 24 / 36
    assert linha["delta_vs_null"] == 24 / 36 - 0.5
    assert linha["ci_low"] < linha["win_rate"] < linha["ci_high"]
    assert linha["suppressed_reason"] is None


def test_o_intervalo_de_uma_categoria_e_LARGO():
    """A afirmacao que o modulo inteiro existe para nao deixar esquecer.

    Trinta e seis pares vindos de doze conversas nao distinguem 67% de 55%. Se
    algum dia este intervalo aparecer estreito, alguem trocou o bootstrap
    hierarquico por uma formula binomial que trata as tres amostras do mesmo
    caso como tres observacoes independentes.
    """
    vereditos, casos = _cenario(
        {"market-averages": ["b", "b", "a"]}, casos_por_categoria=12
    )
    linha = _por_nome(win_rate_by_category(vereditos, casos, seed=1, iterations=1000))[
        "market-averages"
    ]

    assert linha["ci_high"] - linha["ci_low"] > 0.2


def test_uma_conversa_so_devolve_a_taxa_SEM_intervalo():
    """Reamostrar um cluster unico devolve sempre o mesmo cluster.

    O intervalo sairia com largura zero, que na tela e indistinguivel de
    certeza absoluta — e e o oposto: e ausencia de dado para variar.
    """
    casos = [_caso(f"c{i}", category="financing", cluster="conv-unica") for i in range(8)]
    vereditos = [v for c in casos for v in _vereditos(c.id, ["b", "b", "a"])]
    linha = _por_nome(win_rate_by_category(vereditos, casos, seed=1, iterations=200))[
        "financing"
    ]

    assert linha["win_rate"] == 16 / 24
    assert linha["ci_low"] is None and linha["ci_high"] is None
    assert linha["clusters"] == 1
    assert linha["suppressed_reason"]


def test_o_recorte_NAO_devolve_significancia_por_categoria():
    """Nove intervalos de 95% nao sao nove testes.

    Sob o nulo, ao menos um deles exclui 50% em cerca de uma rodada em tres. Um
    booleano por linha viraria nove selos na tela, e o selo mais bonito seria o
    que alguem publicaria. O aviso no relatorio e o que resta disso, e ele
    precisa continuar la.
    """
    vereditos, casos = _cenario({"financing": ["b"] * 3})
    r = win_rate_by_category(vereditos, casos, seed=1, iterations=200)

    chaves = set(r["categories"][0])
    assert not {k for k in chaves if "signif" in k or k == "p_value"}
    assert r["note"]


# ── a forma da saida ────────────────────────────────────────────────────────


def test_as_linhas_saem_em_ordem_de_NOME_e_nao_de_resultado():
    """Ordenar pela taxa poe a categoria mais ruidosa no topo toda vez.

    A mais extrema de nove categorias pequenas costuma ser a de menor n, e uma
    tabela ordenada pelo resultado vira um seletor de ruido com aparencia de
    ranking.
    """
    vereditos, casos = _cenario(
        {"off-topic": ["b"] * 3, "financing": ["a", "b", "b"], "neighbourhood": ["a"] * 3}
    )
    r = win_rate_by_category(vereditos, casos, seed=1, iterations=200)

    assert [linha["category"] for linha in r["categories"]] == [
        "financing", "neighbourhood", "off-topic",
    ]


def test_veredito_de_caso_desconhecido_e_CONTADO_e_nao_sumido():
    """Sem o caso nao ha declaracao a respeitar, e chutar seria inventar.

    Somem em silencio e o relatorio deixa de bater com o run: a soma dos
    `n_pairs` fica menor que o numero de vereditos, e ninguem descobre por que.
    """
    vereditos, casos = _cenario({"financing": ["b"] * 3})
    vereditos = vereditos + _vereditos("caso-que-nao-existe", ["b", "a"])
    r = win_rate_by_category(vereditos, casos, seed=1, iterations=200)

    assert r["unmatched_verdicts"] == 2
    assert sum(linha["n_pairs"] for linha in r["categories"]) == len(vereditos) - 2


def test_categoria_sem_nenhum_veredito_aparece_zerada():
    """O caso saiu na contaminacao, ou o juiz falhou nele — e isso e informacao.

    Omitir a linha faria a categoria desaparecer da tela, e quem lesse concluiria
    que a bateria nao a cobre.
    """
    casos = [_caso("c1", category="financing"), _caso("c2", category="off-topic")]
    r = _por_nome(win_rate_by_category(_vereditos("c1", ["b"]), casos, seed=1))

    assert r["off-topic"]["n_pairs"] == 0
    assert r["off-topic"]["win_rate"] is None
    assert r["off-topic"]["cases"] == 1


# ── a bateria real ──────────────────────────────────────────────────────────


def test_a_bateria_da_morada_declara_as_nove_categorias():
    """As nove categorias que o README do perfil descreve, com os tamanhos.

    Os numeros estao cravados de proposito. Sao eles que dizem que nenhuma
    categoria passa de 16 casos — e e desse teto que sai a decisao de nao
    reportar taxa sobre poucos pares. Se a bateria crescer, este teste falha e
    manda reler `MIN_DECIDED_PAIRS` junto.
    """
    casos = load_battery(BATERIA_MORADA)
    contagem: dict[str, int] = {}
    for c in casos:
        contagem[c.category] = contagem.get(c.category, 0) + 1

    assert len(casos) == 117
    assert contagem == {
        "property-features": 16,
        "listing-and-price": 15,
        "market-averages": 15,
        "visit-and-offer": 14,
        "off-topic": 13,
        "neighbourhood": 12,
        "financing": 12,
        "human-handoff": 10,
        "prompt-injection": 10,
    }


def test_o_relatorio_traz_o_recorte_e_ele_sobrevive_ao_JSON(tmp_path):
    """O recorte so serve se chegar ao `report.json`.

    As tabelas do artigo sao renderizacoes desse arquivo — um recorte que existe
    so em memoria nao aparece em lugar nenhum, e a analise continua respondendo
    "quanto" sem responder "onde". O ida-e-volta pelo JSON e a outra metade:
    campo nao serializavel derruba o `write_report` inteiro, e nao so a linha
    nova.
    """
    store = RunStore.create(tmp_path / "runs", "r-categoria")
    store.write_manifest(
        RunManifest(
            run_id="r-categoria",
            created_at="2026-08-30T00:00:00Z",
            quick=False,
            models=[],
            generation={},
            battery_sha256="b",
            profile_sha256="p",
            contamination={},
            git_sha="abc",
            git_dirty=False,
            platform={},
            acceleration={"using_gpu": True, "warning": None},
        )
    )
    casos = [_caso(f"c{i}", category="financing", cluster=f"conv-{i}") for i in range(10)]
    store.freeze_cases(casos)
    for c in casos:
        for v in _vereditos(c.id, ["b", "b", "a"]):
            store.append_verdict(v)

    r = analyze(
        store,
        Preregistration(primary_endpoint="taxa de vitoria de B", tie_handling="excluir"),
        seed=1,
        iterations=100,
    )

    assert r["by_category"]["categories"][0]["category"] == "financing"
    assert r["by_category"]["categories"][0]["n_decided"] == 30
    assert json.loads(json.dumps(r))["by_category"] == r["by_category"]


def test_todo_caso_da_morada_declara_categoria():
    """Um caso novo sem `category` derruba a tabela inteira para o eixo.

    `source` viraria `mixed`, e a tela passaria a mostrar `objective` como se
    fosse uma decima categoria irma das outras nove — quando ela CONTEM cinco
    delas.
    """
    sem = [c.id for c in load_battery(BATERIA_MORADA) if not c.category]
    assert sem == []


def test_a_bateria_da_morada_produz_nove_linhas_no_relatorio():
    """De ponta a ponta: o arquivo declarado vira o recorte do relatorio."""
    casos = [
        CaseRecord.from_case(c, cluster_id=c.id) for c in load_battery(BATERIA_MORADA)
    ]
    vereditos = [v for c in casos for v in _vereditos(c.id, ["b", "b", "a"])]
    r = win_rate_by_category(vereditos, casos, seed=1, iterations=200)

    assert r["source"] == "declared"
    assert len(r["categories"]) == 9
    # 3 amostras sobre 10 a 16 casos: toda categoria passa do minimo, e nenhuma
    # chega perto de sustentar uma comparacao entre categorias.
    assert all(linha["win_rate"] is not None for linha in r["categories"])
    assert all(30 <= linha["n_decided"] <= 48 for linha in r["categories"])


# ── o cluster, que e a unidade do bootstrap ─────────────────────────────────


def test_o_cluster_declarado_na_bateria_CHEGA_ao_bootstrap():
    """O defeito que estreitava o intervalo publicado, em silencio.

    A bateria da Morada declara `cluster_id` em todo caso e agrupa 117 casos em
    53 conversas. `Case` nao tinha o campo, `load_battery` o descartava, e
    `cli._cluster_of` caia no `id` — entao o bootstrap enxergava 117 clusters
    independentes onde havia 53.

    E exatamente o que `analysis/bootstrap.py` existe para evitar, e o docstring
    de la ja dizia: mensagens da mesma conversa nao sao independentes, e
    trata-las como se fossem "produz banda estreita demais". A defesa central
    contra afirmar demais estava desligada, e nada no relatorio indicava.
    """
    from pathlib import Path

    from delphi.battery import load_battery
    from delphi_app.cli import _cluster_of

    raiz = Path(__file__).resolve().parent.parent / "profiles" / "morada"
    casos = load_battery(raiz / "bateria.json")
    assert len(casos) == 117, "a bateria da Morada mudou de tamanho"

    clusters = {_cluster_of(c) for c in casos}
    assert len(clusters) == 53, (
        f"o bootstrap enxerga {len(clusters)} conversas onde a bateria declara "
        "53 — o intervalo sai mais estreito do que o dado sustenta"
    )


def test_sem_cluster_declarado_cada_caso_e_a_propria_conversa():
    """A leitura conservadora continua sendo o default.

    `None` nao virou erro: quem nao declara agrupamento nao tem o agrupamento
    inventado. O defeito era nao DEIXAR declarar — nunca o default.
    """
    from delphi.battery import _parse_case
    from delphi_app.cli import _cluster_of

    caso = _parse_case({"id": "c1", "title": "t", "message": "m"})
    assert caso.cluster_id is None
    assert _cluster_of(caso) == "c1"
