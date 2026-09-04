"""A exportacao para treino: o rotulo saindo do run como DADO.

Dois testes carregam a maior parte da decisao deste modulo.

`test_o_assento_vem_do_veredito_e_nao_da_ordem_alfabetica` pega o unico defeito
daqui que nao produz sintoma nenhum: chosen e rejected trocados. O arquivo
continua bem formado, o treino roda, e o modelo aprende exatamente ao contrario.

`test_nenhum_par_candidato_some_sem_ser_contado` e a garantia que o resto do
modulo existe para sustentar. Exportar 200 e receber 160 sem explicacao faz
alguem treinar achando que tem 200 — e os 40 que faltam nao sao amostra
aleatoria, sao a regiao onde o juiz se contradisse.
"""

from __future__ import annotations

import json

import pytest

from delphi.annotation import Annotation
from delphi.export import (
    FORMATS,
    HUMAN,
    JURY,
    KTO,
    PREFERENCE,
    SFT,
    UnknownFormat,
    export_preferences,
    jury_weight,
)
from delphi.run.schema import CaseRecord, Sample, VerdictRecord
from delphi.run.store import RunStore


# ── fixtures ────────────────────────────────────────────────────────────────


def _store(tmp_path, casos: list[str], *, history: list[dict] | None = None) -> RunStore:
    store = RunStore.create(tmp_path / "runs", "r1")
    store.freeze_cases(
        [
            CaseRecord(
                id=c,
                title=f"caso {c}",
                message=f"pergunta {c}",
                axis="conversational",
                history=list(history or []),
                cluster_id=c,
            )
            for c in casos
        ]
    )
    return store


def _amostras(store, case_id: str, *, modelos=("a", "b"), index: int = 0, texto=None) -> None:
    for chave in modelos:
        store.append_sample(
            Sample(
                case_id=case_id,
                model_key=chave,
                index=index,
                seed=1,
                text=(texto or {}).get(chave, f"resposta de {chave} em {case_id}"),
            )
        )


def _veredito(
    store,
    case_id: str,
    winner: str,
    *,
    index: int = 0,
    consistente: bool = True,
    protocolo: str = "pairwise",
    assentos: tuple[str, str] | None = ("a", "b"),
) -> None:
    """Um veredito com o `meta` que o protocolo pareado grava de verdade.

    `assentos=None` simula run antigo, sem `model_a`/`model_b` nas replies.
    """
    replies = []
    if assentos:
        replies = [
            {
                "request": {
                    "system": "",
                    "user": "",
                    "meta": {
                        "order": "ab",
                        "juror": "j1",
                        "model_a": assentos[0],
                        "model_b": assentos[1],
                    },
                },
                "judgment": None,
            }
        ]
    store.append_verdict(
        VerdictRecord(
            case_id=case_id,
            sample_index=index,
            protocol=protocolo,
            verdict={
                "winner": winner,
                "position_consistent": consistente,
                "replies": replies,
            },
        )
    )


def _anotacao(store, case_id: str, winner: str, *, quem="ana", reteste=False, index=0) -> None:
    store.append_annotation(
        Annotation(
            case_id=case_id,
            sample_index=index,
            annotator=quem,
            winner=winner,
            is_retest=reteste,
        )
    )


def _run_simples(tmp_path, vencedores: dict[str, str]) -> RunStore:
    """Um run so de juri: um caso e um veredito por chave de `vencedores`."""
    store = _store(tmp_path, sorted(vencedores))
    for case_id, vencedor in sorted(vencedores.items()):
        _amostras(store, case_id)
        _veredito(store, case_id, vencedor)
    return store


# ── os tres formatos ────────────────────────────────────────────────────────


def test_o_formato_preference_tem_exatamente_os_quatro_campos(tmp_path):
    """Um campo a mais que o padrao quebra o carregador; um a menos, o treino."""
    store = _run_simples(tmp_path, {"c1": "b"})
    registros, _ = export_preferences(store, fmt=PREFERENCE)

    assert len(registros) == 1
    assert set(registros[0]) == {"prompt", "chosen", "rejected", "weight"}
    assert registros[0]["chosen"] == [
        {"role": "assistant", "content": "resposta de b em c1"}
    ]
    assert registros[0]["rejected"] == [
        {"role": "assistant", "content": "resposta de a em c1"}
    ]


def test_o_formato_sft_leva_so_a_vencedora(tmp_path):
    """A perdedora tambem e uma resposta plausivel.

    Treinar nas duas ensinaria o modelo a produzir exatamente o que a preferencia
    rejeitou — e o erro seria invisivel, porque as duas linhas sao bem formadas.
    """
    store = _run_simples(tmp_path, {"c1": "b"})
    registros, _ = export_preferences(store, fmt=SFT)

    assert len(registros) == 1
    assert registros[0]["messages"] == [
        {"role": "user", "content": "pergunta c1"},
        {"role": "assistant", "content": "resposta de b em c1"},
    ]
    assert "resposta de a" not in json.dumps(registros[0], ensure_ascii=False)


def test_o_formato_kto_quebra_o_par_em_dois_rotulos(tmp_path):
    """A conversao padrao de preferencia para rotulo solto: vencedora `true`,
    perdedora `false`, o mesmo prompt nas duas.

    Repetir o prompt nao e duplicata — a perda do KTO precisa do positivo e do
    negativo para o mesmo contexto.
    """
    store = _run_simples(tmp_path, {"c1": "b"})
    registros, relatorio = export_preferences(store, fmt=KTO)

    assert [r["label"] for r in registros] == [True, False]
    assert registros[0]["completion"] == [
        {"role": "assistant", "content": "resposta de b em c1"}
    ]
    assert registros[1]["completion"] == [
        {"role": "assistant", "content": "resposta de a em c1"}
    ]
    # Um par, dois registros. Reportar so um dos numeros faria a exportacao
    # parecer ter o dobro do dado que tem.
    assert (relatorio.pairs, relatorio.records) == (1, 2)


def test_o_prompt_carrega_o_historico_da_conversa(tmp_path):
    """O juiz julgou o turno EM CONTEXTO (ver `pairwise._render_history`).

    Um `prompt` de string com a ultima mensagem so jogaria o historico fora, e o
    par exportado afirmaria uma preferencia sobre uma pergunta que ninguem fez.
    """
    store = _store(
        tmp_path,
        ["c1"],
        history=[{"role": "user", "content": "oi"}, {"role": "assistant", "content": "ola"}],
    )
    _amostras(store, "c1")
    _veredito(store, "c1", "b")

    registros, _ = export_preferences(store, fmt=PREFERENCE)
    assert registros[0]["prompt"] == [
        {"role": "user", "content": "oi"},
        {"role": "assistant", "content": "ola"},
        {"role": "user", "content": "pergunta c1"},
    ]


def test_um_formato_que_nao_existe_falha_alto(tmp_path):
    """Erro de digitacao em `--as` nao pode exportar em silencio no formato errado."""
    store = _run_simples(tmp_path, {"c1": "b"})
    with pytest.raises(UnknownFormat) as exc:
        export_preferences(store, fmt="dpo")
    assert all(f in str(exc.value) for f in FORMATS)


# ── o peso, que e a razao de existir do modulo ──────────────────────────────


def test_o_par_humano_vale_um(tmp_path):
    """O padrao-ouro nao e comparado com nada, entao vale inteiro."""
    store = _store(tmp_path, ["c1"])
    _amostras(store, "c1")
    _anotacao(store, "c1", "b")

    registros, relatorio = export_preferences(store)
    assert [r["weight"] for r in registros] == [1.0]
    assert relatorio.by_source == {HUMAN: 1}


def _run_com_gold(tmp_path, *, humano: list[str], juiz: list[str], extras: int = 0) -> RunStore:
    """Pares anotados E julgados (o gold set), mais `extras` so julgados."""
    casos = [f"g{i}" for i in range(len(humano))] + [f"x{i}" for i in range(extras)]
    store = _store(tmp_path, casos)
    for i, (h, j) in enumerate(zip(humano, juiz)):
        _amostras(store, f"g{i}")
        _anotacao(store, f"g{i}", h)
        _anotacao(store, f"g{i}", h, quem="bruno")
        _veredito(store, f"g{i}", j)
    for i in range(extras):
        _amostras(store, f"x{i}")
        _veredito(store, f"x{i}", "b")
    return store


def test_o_par_do_juri_vale_o_kappa_medido_naquele_run(tmp_path):
    """O peso e o MESMO `judge_kappa` que o relatorio publica.

    Nao a concordancia crua: 0,75 de acerto num espaco a/b onde o acaso ja da 0,5
    e um juiz que informa metade do que parece. Kappa desconta isso, e usar o
    mesmo numero do `report.json` impede a plataforma de ter duas respostas para
    a mesma pergunta.
    """
    store = _run_com_gold(
        tmp_path, humano=["a", "a", "b", "b"], juiz=["a", "b", "b", "b"], extras=1
    )
    peso = jury_weight(store)

    assert peso.value == pytest.approx(0.5)  # (0.75 - 0.5) / (1 - 0.5)
    assert peso.units == 4

    registros, relatorio = export_preferences(store)
    # So o par que o humano NAO viu; os quatro do gold set saem pela regra de
    # duplicata.
    assert relatorio.by_source == {HUMAN: 4, JURY: 1}
    assert [r["weight"] for r in registros] == [1.0, 1.0, 1.0, 1.0, 0.5]


def test_sem_gold_set_o_peso_e_null_e_nunca_um_default(tmp_path):
    """A decisao registrada: `null`, nem exclusao nem numero inventado.

    Excluir apagaria a fonte mais volumosa — os pares do roteamento — no caso
    COMUM, que e o run sem anotacao humana. Um default de 0,5 viraria, depois de
    gravado, indistinguivel de um peso medido. `null` e auto-descritivo dentro do
    arquivo e falha alto no consumidor: `None >= 0.5` levanta TypeError em Python
    em vez de passar calado por um filtro.
    """
    store = _run_simples(tmp_path, {"c1": "b", "c2": "a"})
    registros, relatorio = export_preferences(store)

    assert [r["weight"] for r in registros] == [None, None]
    assert relatorio.weight.value is None
    assert relatorio.weight.basis == "no-gold-set"
    assert "never measured" in relatorio.weight.explanation
    with pytest.raises(TypeError):
        _ = registros[0]["weight"] >= 0.5


def test_juiz_no_nivel_do_acaso_perde_todos_os_pares_e_a_conta_diz_isso(tmp_path):
    """Kappa <= 0: cada par do juiz e ruido rotulado.

    Peso zero num arquivo de treino e uma linha que so serve para enganar quem
    conta linhas — mas some-la em silencio seria a mesma falha ao contrario. Sai,
    e sai contada.
    """
    store = _run_com_gold(
        tmp_path, humano=["a", "a", "b", "b"], juiz=["a", "b", "a", "b"], extras=3
    )
    assert jury_weight(store).kappa == pytest.approx(0.0)

    _, relatorio = export_preferences(store)
    assert relatorio.by_source == {HUMAN: 4}
    assert relatorio.excluded["judge-at-chance"] == 3


# ── as exclusoes, e a contagem delas ────────────────────────────────────────


def test_veredito_inconsistente_no_swap_nao_entra_e_e_contado(tmp_path):
    """O juri deu vereditos opostos ao ver o mesmo conteudo em outra ordem.

    Aquele par nao afirma nada sobre as respostas: afirma uma falha do juiz.
    Exporta-lo colocaria vies de posicao dentro do dataset de treino, que e o
    lugar onde ele fica mais dificil de encontrar depois.
    """
    store = _store(tmp_path, ["c1", "c2"])
    _amostras(store, "c1")
    _amostras(store, "c2")
    _veredito(store, "c1", "b")
    _veredito(store, "c2", "inconsistente", consistente=False)

    registros, relatorio = export_preferences(store)
    assert len(registros) == 1
    assert relatorio.excluded["swap-inconsistent"] == 1


def test_empate_nao_vira_par_em_nenhum_dos_tres_formatos(tmp_path):
    """Em `preference` e obvio: nao ha chosen nem rejected.

    Em `kto` a tentacao existe, e a resposta e nao — empate afirma EQUIVALENCIA
    entre as duas respostas, e `kto` pede desejabilidade de cada uma isolada.
    Rotular as duas `true` diria que ambas sao boas; `false`, que ambas sao ruins.
    O empate nao disse nem uma coisa nem outra.
    """
    store = _run_simples(tmp_path, {"c1": "empate"})

    for fmt in FORMATS:
        registros, relatorio = export_preferences(store, fmt=fmt)
        assert registros == [], fmt
        assert relatorio.excluded["tie"] == 1, fmt


def test_reteste_nao_entra_e_e_contado(tmp_path):
    """Reteste e a mesma pessoa julgando de novo o mesmo par.

    Exportar os dois duplicaria justamente a fracao sorteada para reteste: ~15%
    do gold set ganharia peso dobrado no treino por um motivo que nada tem a ver
    com qualidade da resposta.
    """
    store = _store(tmp_path, ["c1"])
    _amostras(store, "c1")
    _anotacao(store, "c1", "b")
    _anotacao(store, "c1", "b", reteste=True)

    registros, relatorio = export_preferences(store)
    assert len(registros) == 1
    assert relatorio.excluded["retest"] == 1


def test_anotadores_em_desacordo_ficam_de_fora_sem_desempate(tmp_path):
    """Um par em que duas pessoas apontaram lados opostos nao vai a sorteio.

    Desempatar por regra treinaria o modelo numa direcao escolhida pelo criterio
    do desempate, e nao pela preferencia de ninguem — a mesma recusa de
    `agreement.adjudicate`.
    """
    store = _store(tmp_path, ["c1"])
    _amostras(store, "c1")
    _anotacao(store, "c1", "a", quem="ana")
    _anotacao(store, "c1", "b", quem="bruno")

    registros, relatorio = export_preferences(store)
    assert registros == []
    assert relatorio.excluded["annotators-disagree"] == 1


def test_o_humano_ganha_do_juri_no_mesmo_par(tmp_path):
    """A copia sintetica de um par ja anotado nao acrescenta informacao.

    E quando os dois discordam, ela CONTRADIZ o gabarito dentro do mesmo arquivo
    — um par contraditorio em DPO empurra o modelo para os dois lados e o efeito
    liquido e ruido pago.
    """
    store = _store(tmp_path, ["c1"])
    _amostras(store, "c1")
    _anotacao(store, "c1", "a")
    _veredito(store, "c1", "b")

    registros, relatorio = export_preferences(store)
    assert relatorio.by_source == {HUMAN: 1}
    assert relatorio.excluded["human-already-labeled"] == 1
    assert registros[0]["chosen"][0]["content"] == "resposta de a em c1"


def test_rotulo_de_suficiencia_nao_e_preferencia(tmp_path):
    """`delphi label` grava no MESMO `verdicts.jsonl`, com vencedor
    `suficiente`/`insuficiente`.

    Sem o filtro por protocolo, um run que rodou `judge` e `label` exportaria
    rotulo pontual como se fosse vencedor de par — e `suficiente` nao esta nem no
    espaco `a`/`b`, entao o par sairia com chosen e rejected escolhidos por
    acidente.
    """
    store = _store(tmp_path, ["c1"])
    _amostras(store, "c1")
    _veredito(store, "c1", "b")
    _veredito(store, "c1", "suficiente", protocolo="pointwise", assentos=None)

    registros, relatorio = export_preferences(store)
    assert len(registros) == 1
    assert relatorio.excluded["not-a-pair-judgment"] == 1


def test_resposta_ausente_no_run_nao_vira_rejected_vazio(tmp_path):
    """Uma geracao que falhou ensinaria o modelo que o erro a evitar e ficar
    calado — quando o que houve foi falha de geracao, e nao de qualidade."""
    store = _store(tmp_path, ["c1"])
    _amostras(store, "c1", texto={"a": "", "b": "resposta de b em c1"})
    _veredito(store, "c1", "b")

    registros, relatorio = export_preferences(store)
    assert registros == []
    assert relatorio.excluded["answer-missing"] == 1


def test_nenhum_par_candidato_some_sem_ser_contado(tmp_path):
    """A propriedade que o modulo inteiro sustenta: exportados + excluidos = tudo.

    Quem exporta 200 pares e recebe 160 sem saber por que treina achando que tem
    200 — e o que falta nao e amostra aleatoria, e a regiao onde o juiz se
    contradisse.
    """
    store = _store(tmp_path, [f"c{i}" for i in range(6)])
    for i in range(6):
        _amostras(store, f"c{i}")
    _veredito(store, "c0", "a")
    _veredito(store, "c1", "b")
    _veredito(store, "c2", "empate")
    _veredito(store, "c3", "inconsistente", consistente=False)
    _veredito(store, "c4", "")  # painel inteiro se absteve
    _veredito(store, "c5", "suficiente", protocolo="pointwise", assentos=None)

    _, relatorio = export_preferences(store)

    assert relatorio.pairs == 2
    assert relatorio.excluded == {
        "not-a-pair-judgment": 1,
        "swap-inconsistent": 1,
        "tie": 1,
        "undecided": 1,
    }
    assert relatorio.pairs + relatorio.total_excluded == 6


def test_motivo_com_contagem_zero_nao_polui_o_resumo(tmp_path):
    """Alarme sobre nada ensina a ignorar alarme."""
    _, relatorio = export_preferences(_run_simples(tmp_path, {"c1": "b"}))
    assert relatorio.excluded == {}


# ── a traducao de assento para modelo ───────────────────────────────────────


def test_o_assento_vem_do_veredito_e_nao_da_ordem_alfabetica(tmp_path):
    """O defeito sem sintoma: chosen e rejected trocados.

    O assento `a` e atribuido por ordem alfabetica das chaves NO MOMENTO DO
    JULGAMENTO (`PairwiseProtocol._assentos`), e o `meta` de cada reply registra
    quem ocupou qual. Reconstruir isso por conta propria funciona ate o dia em
    que a atribuicao mudar — e ai o arquivo continua bem formado, o treino roda,
    e o modelo aprende ao contrario.
    """
    store = _store(tmp_path, ["c1"])
    _amostras(store, "c1", modelos=("base", "tuned"))
    # `a` = tuned, INVERTIDO em relacao a ordem alfabetica.
    _veredito(store, "c1", "a", assentos=("tuned", "base"))

    registros, _ = export_preferences(store)
    assert registros[0]["chosen"][0]["content"] == "resposta de tuned em c1"
    assert registros[0]["rejected"][0]["content"] == "resposta de base em c1"


def test_sem_o_meta_e_com_tres_modelos_o_par_sai_contado(tmp_path):
    """`delphi remote` acrescenta um terceiro texto na mesma unidade.

    Sem `model_a`/`model_b` na reply nao da para saber quais dois foram julgados,
    e chutar inverteria chosen e rejected em silencio. Recusar e contar e a unica
    saida honesta.
    """
    store = _store(tmp_path, ["c1"])
    _amostras(store, "c1", modelos=("a", "b", "remoto"))
    _veredito(store, "c1", "b", assentos=None)

    registros, relatorio = export_preferences(store)
    assert registros == []
    assert relatorio.excluded["seats-unknown"] == 1


def test_com_dois_modelos_a_regra_alfabetica_ainda_salva_o_run_antigo(tmp_path):
    """Run gravado antes do `meta` continua exportavel — e sem ambiguidade."""
    store = _store(tmp_path, ["c1"])
    _amostras(store, "c1", modelos=("base", "tuned"))
    _veredito(store, "c1", "b", assentos=None)

    registros, _ = export_preferences(store)
    assert registros[0]["chosen"][0]["content"] == "resposta de tuned em c1"


# ── o comando ───────────────────────────────────────────────────────────────


class _Args:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def test_stdout_sai_jsonl_puro_e_o_resumo_vai_para_stderr(tmp_path, capsys):
    """`delphi export ... > pares.jsonl` tem de produzir um arquivo valido.

    Uma linha de resumo no meio do JSONL quebraria o carregamento — e
    silenciosamente, porque o dataset continuaria carregando ate a linha ruim.
    """
    from delphi_app.cli import cmd_export

    store = _run_simples(tmp_path, {"c1": "b", "c2": "a"})
    codigo = cmd_export(_Args(run=str(store.root), format=PREFERENCE, out=None))
    saida = capsys.readouterr()

    assert codigo == 0
    linhas = [l for l in saida.out.splitlines() if l.strip()]
    assert len(linhas) == 2
    assert all(json.loads(l)["prompt"] for l in linhas)
    assert "2 record(s)" in saida.err


def test_o_resumo_diz_quantos_sairam_de_onde_e_o_que_ficou_de_fora(tmp_path, capsys):
    """Exclusao silenciosa e o modo de falha do comando, nao so da funcao."""
    from delphi_app.cli import cmd_export

    store = _store(tmp_path, ["c1", "c2"])
    _amostras(store, "c1")
    _amostras(store, "c2")
    _veredito(store, "c1", "b")
    _veredito(store, "c2", "empate")

    cmd_export(_Args(run=str(store.root), format=PREFERENCE, out=None))
    erro = capsys.readouterr().err

    assert "from jury" in erro
    assert "1 excluded" in erro and "tie" in erro
    assert "no chosen and no rejected" in erro  # o motivo, nao so o codigo
    assert "weight: null" in erro  # sem gold set, e o aviso que mais importa


def test_com_out_o_arquivo_e_escrito_e_stdout_fica_limpo(tmp_path, capsys):
    from delphi_app.cli import cmd_export

    store = _run_simples(tmp_path, {"c1": "b"})
    destino = tmp_path / "saida" / "pares.jsonl"
    codigo = cmd_export(_Args(run=str(store.root), format=KTO, out=str(destino)))
    saida = capsys.readouterr()

    assert codigo == 0
    assert saida.out == ""
    assert len(destino.read_text(encoding="utf-8").splitlines()) == 2
    assert str(destino) in saida.err


def test_o_comando_aceita_os_tres_formatos_e_so_eles():
    """`--as` com valor invalido tem de morrer no parser, antes de abrir o run."""
    from delphi_app.cli import build_parser

    for fmt in FORMATS:
        args = build_parser().parse_args(["export", "--run", "r", "--as", fmt])
        # `dest="format"`: `args.as` nao e acessivel de dentro do Python.
        assert args.format == fmt
    with pytest.raises(SystemExit):
        build_parser().parse_args(["export", "--run", "r", "--as", "dpo"])


def test_export_e_um_subcomando_do_pipeline_e_nao_cai_no_servidor():
    """Fora da tupla PIPELINE, `delphi export` sobe uvicorn.

    Foi o que aconteceu com o `doctor`. Aqui e pior: quem redireciona para um
    arquivo ganha um terminal preso e um `pares.jsonl` de zero byte.
    """
    from delphi_app.__main__ import PIPELINE

    assert "export" in PIPELINE


def test_run_inexistente_e_mensagem_acionavel_nao_stacktrace(tmp_path, capsys):
    from delphi_app.cli import cmd_export

    codigo = cmd_export(
        _Args(run=str(tmp_path / "nao-existe"), format=PREFERENCE, out=None)
    )
    assert codigo == 1
    assert "Run not found" in capsys.readouterr().err
