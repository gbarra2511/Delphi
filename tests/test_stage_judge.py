"""O estagio de julgamento: cache, concorrencia e roteamento por jurado.

Nenhum teste toca rede. O backend e falso e roteirizado.
"""

from dataclasses import dataclass, field

from delphi.judge_schema import CriterionScore, Judgment
from delphi.protocols.base import (
    ORDER_AB,
    ORDER_BA,
    JudgeReply,
    JudgeRequest,
    Verdict,
)
from delphi.run.schema import CaseRecord, Sample
from delphi.run.store import RunStore
from delphi.stages.judge import VerdictCache, cache_key, judge, pair_samples


def _julgamento(winner: str = "a") -> Judgment:
    return Judgment(
        scores=[CriterionScore(criterion="clareza", a=2, b=1)],
        winner=winner,
        rationale="porque sim",
    )


@dataclass
class FakeBackend:
    """Registra o que recebeu. `model` entra na chave do cache."""

    name: str = "fake"
    model: str = "juiz-1"
    winner: str = "a"
    chamadas: list = field(default_factory=list)
    explode: str | None = None

    def judge(self, payload):
        self.chamadas.append(payload)
        if self.explode:
            raise RuntimeError(self.explode)
        return _julgamento(self.winner)


@dataclass
class FakeProtocol:
    """Protocolo minimo: uma requisicao por ordem, agrega contando vencedores."""

    name: str = "fake"
    juror: str = "j1"
    ordens: tuple = (ORDER_AB, ORDER_BA)

    def render(self, case, responses):
        return [
            JudgeRequest(
                system="regras",
                user=f"{case.id}|{responses['a']}|{responses['b']}",
                meta={"order": ordem, "juror": self.juror},
            )
            for ordem in self.ordens
        ]

    def aggregate(self, replies):
        abstencoes = sum(1 for r in replies if r.abstained)
        vencedores = {r.judgment.winner for r in replies if r.judgment}
        return Verdict(
            winner=next(iter(vencedores)) if len(vencedores) == 1 else "inconsistente",
            position_consistent=len(vencedores) == 1,
            abstentions=abstencoes,
            replies=list(replies),
        )


def _store_com_amostras(tmp_path, n_casos=1, n_amostras=1) -> RunStore:
    store = RunStore.create(tmp_path / "runs", "r1")
    store.freeze_cases(
        [
            CaseRecord(id=f"c{i}", title="t", message="m", axis="conversational")
            for i in range(n_casos)
        ]
    )
    for i in range(n_casos):
        for idx in range(n_amostras):
            for modelo in ("a", "b"):
                store.append_sample(
                    Sample(
                        case_id=f"c{i}",
                        model_key=modelo,
                        index=idx,
                        seed=idx,
                        text=f"resposta {modelo}{idx}",
                    )
                )
    return store


async def _drain(gerador):
    return [e async for e in gerador]


# ── chave de cache ───────────────────────────────────────────────────────


def _req(order: str = ORDER_AB) -> JudgeRequest:
    return JudgeRequest(system="s", user="u", meta={"order": order, "juror": "j1"})


def test_cache_key_is_stable():
    assert cache_key(_req(), "m", "p", "sha") == cache_key(_req(), "m", "p", "sha")


def test_cache_key_includes_the_order():
    """Sem a ordem na chave, o veredito de 'ab' responderia 'ba'.

    O swap passaria a medir zero inconsistencia SEMPRE — falha silenciosa na
    direcao que confirma que esta tudo bem.
    """
    assert cache_key(_req(ORDER_AB), "m", "p", "s") != cache_key(_req(ORDER_BA), "m", "p", "s")


def test_cache_key_includes_the_model():
    """Trocar de juiz sem trocar a chave devolveria o juiz anterior em silencio."""
    assert cache_key(_req(), "m1", "p", "s") != cache_key(_req(), "m2", "p", "s")


def test_cache_key_includes_the_protocol():
    assert cache_key(_req(), "m", "p1", "s") != cache_key(_req(), "m", "p2", "s")


def test_cache_key_includes_the_rubric_hash():
    """Rubrica editada invalida julgamento antigo por construcao."""
    assert cache_key(_req(), "m", "p", "s1") != cache_key(_req(), "m", "p", "s2")


def test_a_corrupt_cache_file_does_not_crash(tmp_path):
    """No pior caso paga-se de novo, que e caro mas correto."""
    caminho = tmp_path / "cache.json"
    caminho.write_text("{isso nao e json", encoding="utf-8")
    assert VerdictCache(caminho).get("qualquer") is None


# ── pareamento de amostras ───────────────────────────────────────────────


def test_pair_samples_matches_index_by_index():
    amostras = [
        Sample(case_id="c1", model_key="a", index=0, seed=0, text="A0"),
        Sample(case_id="c1", model_key="b", index=0, seed=0, text="B0"),
        Sample(case_id="c1", model_key="a", index=1, seed=1, text="A1"),
        Sample(case_id="c1", model_key="b", index=1, seed=1, text="B1"),
    ]
    pares = pair_samples(amostras, ["a", "b"])
    assert [(c, i) for c, i, _ in pares] == [("c1", 0), ("c1", 1)]
    assert pares[0][2] == {"a": "A0", "b": "B0"}


def test_an_incomplete_pair_is_not_judged():
    """Julgar contra texto vazio mediria falha de geracao, nao qualidade."""
    amostras = [
        Sample(case_id="c1", model_key="a", index=0, seed=0, text="A0"),
        Sample(case_id="c1", model_key="b", index=0, seed=0, text="", error="timeout"),
    ]
    assert pair_samples(amostras, ["a", "b"]) == []


# ── o estagio ────────────────────────────────────────────────────────────


async def test_verdicts_are_written_to_the_run(tmp_path):
    store = _store_com_amostras(tmp_path, n_casos=2, n_amostras=1)
    eventos = await _drain(
        judge(
            store,
            FakeProtocol(),
            {"j1": FakeBackend()},
            model_keys=["a", "b"],
            rubric_sha="sha",
        )
    )
    assert eventos[-1]["type"] == "done"
    vereditos = store.read_verdicts()
    assert len(vereditos) == 2
    assert vereditos[0].protocol == "fake"


async def test_a_cached_request_is_not_dispatched_again(tmp_path):
    store = _store_com_amostras(tmp_path)
    cache = VerdictCache(tmp_path / "cache.json")
    backend = FakeBackend()

    await _drain(
        judge(store, FakeProtocol(), {"j1": backend}, model_keys=["a", "b"],
              rubric_sha="sha", cache=cache)
    )
    chamadas_primeira = len(backend.chamadas)
    assert chamadas_primeira == 2  # duas ordens

    # Run NOVO, mesmo cache: nada e redespachado.
    store2 = RunStore.create(tmp_path / "runs2", "r1")
    store2.freeze_cases([CaseRecord(id="c0", title="t", message="m", axis="conversational")])
    for modelo in ("a", "b"):
        store2.append_sample(
            Sample(case_id="c0", model_key=modelo, index=0, seed=0, text=f"resposta {modelo}0")
        )
    await _drain(
        judge(store2, FakeProtocol(), {"j1": backend}, model_keys=["a", "b"],
              rubric_sha="sha", cache=cache)
    )
    assert len(backend.chamadas) == chamadas_primeira  # nenhuma nova


async def test_judging_is_resumable_from_disk(tmp_path):
    """Julgamento custa dinheiro; interromper nao pode cobrar de novo."""
    store = _store_com_amostras(tmp_path, n_casos=1)
    backend = FakeBackend()
    await _drain(
        judge(store, FakeProtocol(), {"j1": backend}, model_keys=["a", "b"], rubric_sha="s")
    )
    antes = len(backend.chamadas)

    await _drain(
        judge(store, FakeProtocol(), {"j1": backend}, model_keys=["a", "b"], rubric_sha="s")
    )
    assert len(backend.chamadas) == antes
    assert len(store.read_verdicts()) == 1


async def test_a_backend_error_becomes_an_abstention_not_a_crash(tmp_path):
    store = _store_com_amostras(tmp_path)
    eventos = await _drain(
        judge(
            store,
            FakeProtocol(),
            {"j1": FakeBackend(explode="limite atingido")},
            model_keys=["a", "b"],
            rubric_sha="s",
        )
    )
    assert eventos[-1]["type"] == "done"
    veredito = store.read_verdicts()[0].verdict
    assert veredito["abstentions"] == 2
    assert veredito["replies"][0]["error"] == "limite atingido"


async def test_a_juror_without_backend_is_reported_not_silently_skipped(tmp_path):
    store = _store_com_amostras(tmp_path)
    await _drain(
        judge(
            store,
            FakeProtocol(juror="jurado-inexistente"),
            {"j1": FakeBackend()},
            model_keys=["a", "b"],
            rubric_sha="s",
        )
    )
    veredito = store.read_verdicts()[0].verdict
    assert "sem backend registrado" in veredito["replies"][0]["error"]


async def test_requests_are_routed_to_the_juror_that_asked(tmp_path):
    """meta['juror'] e o que permite um juri de familias diferentes."""
    store = _store_com_amostras(tmp_path)
    j1, j2 = FakeBackend(model="m1"), FakeBackend(model="m2")
    await _drain(
        judge(
            store,
            FakeProtocol(juror="j2"),
            {"j1": j1, "j2": j2},
            model_keys=["a", "b"],
            rubric_sha="s",
        )
    )
    assert j1.chamadas == []
    assert len(j2.chamadas) == 2


async def test_the_start_event_reports_what_is_already_done(tmp_path):
    store = _store_com_amostras(tmp_path, n_casos=2)
    await _drain(
        judge(store, FakeProtocol(), {"j1": FakeBackend()}, model_keys=["a", "b"], rubric_sha="s")
    )
    eventos = await _drain(
        judge(store, FakeProtocol(), {"j1": FakeBackend()}, model_keys=["a", "b"], rubric_sha="s")
    )
    assert eventos[0]["already_done"] == 2


# ── aridade ──────────────────────────────────────────────────────────────


def test_arity_two_is_the_existing_pairing():
    amostras = [
        Sample(case_id="m1", model_key="a", index=0, seed=0, text="A"),
        Sample(case_id="m1", model_key="b", index=0, seed=0, text="B"),
    ]
    from delphi.stages.judge import group_samples

    assert group_samples(amostras, ["a", "b"], arity=2) == [("m1", 0, {"a": "A", "b": "B"})]


def test_arity_one_makes_each_sample_its_own_unit():
    from delphi.stages.judge import group_samples

    amostras = [
        Sample(case_id="m1", model_key="a", index=0, seed=0, text="A"),
        Sample(case_id="m1", model_key="b", index=0, seed=0, text="B"),
    ]
    unidades = group_samples(amostras, ["a", "b"], arity=1)
    assert len(unidades) == 2
    assert {next(iter(u[2])) for u in unidades} == {"a", "b"}


def test_arity_one_does_not_require_a_complete_pair():
    """Se um modelo falhou, o outro ainda e rotulavel.

    Com aridade 2 o par inteiro sai; com aridade 1 so a amostra que falhou.
    Descartar a boa junto perderia rotulo por nada.
    """
    from delphi.stages.judge import group_samples

    amostras = [
        Sample(case_id="m1", model_key="a", index=0, seed=0, text="A"),
        Sample(case_id="m1", model_key="b", index=0, seed=0, text="", error="timeout"),
    ]
    assert len(group_samples(amostras, ["a", "b"], arity=1)) == 1
    assert group_samples(amostras, ["a", "b"], arity=2) == []


def test_arity_one_ignores_models_outside_the_list():
    from delphi.stages.judge import group_samples

    amostras = [
        Sample(case_id="m1", model_key="a", index=0, seed=0, text="A"),
        Sample(case_id="m1", model_key="intruso", index=0, seed=0, text="X"),
    ]
    assert len(group_samples(amostras, ["a"], arity=1)) == 1


def test_pair_samples_still_matches_group_samples():
    """O nome esta em uso; o comportamento nao muda."""
    from delphi.stages.judge import group_samples, pair_samples

    amostras = [
        Sample(case_id="m1", model_key="a", index=0, seed=0, text="A"),
        Sample(case_id="m1", model_key="b", index=0, seed=0, text="B"),
    ]
    assert pair_samples(amostras, ["a", "b"]) == group_samples(amostras, ["a", "b"], arity=2)


def test_an_invalid_arity_is_refused():
    from delphi.stages.judge import group_samples

    import pytest

    with pytest.raises(ValueError, match="arity"):
        group_samples([], ["a"], arity=3)


@dataclass
class FakePointwiseProtocol:
    """Protocolo pontual minimo, para exercitar a aridade no estagio."""

    name: str = "pointwise-fake"
    arity: int = 1
    juror: str = "j1"

    def render(self, case, responses):
        modelo = next(iter(responses))
        return [
            JudgeRequest(
                system="s",
                user=f"{case.id}|{responses[modelo]}",
                meta={"order": "unica", "juror": self.juror, "model": modelo},
            )
        ]

    def aggregate(self, replies):
        abstencoes = sum(1 for r in replies if r.abstained)
        return Verdict(
            winner="suficiente" if not abstencoes else "",
            position_consistent=True,
            abstentions=abstencoes,
            replies=list(replies),
        )


async def test_the_stage_reads_the_arity_from_the_protocol(tmp_path):
    """Protocolo pontual num run de dois modelos produz DOIS vereditos por
    mensagem, nao um."""
    store = _store_com_amostras(tmp_path, n_casos=2, n_amostras=1)
    await _drain(
        judge(
            store,
            FakePointwiseProtocol(),
            {"j1": FakeBackend()},
            model_keys=["a", "b"],
            rubric_sha="sha",
        )
    )
    assert len(store.read_verdicts()) == 4  # 2 mensagens x 2 modelos


async def test_pointwise_resume_does_not_lose_half_the_labels(tmp_path):
    """Sem o modelo na chave de retomada, a segunda amostra da mesma mensagem
    pareceria ja julgada e o run sairia com metade dos rotulos."""
    store = _store_com_amostras(tmp_path, n_casos=1, n_amostras=1)
    backend = FakeBackend()
    await _drain(
        judge(store, FakePointwiseProtocol(), {"j1": backend}, model_keys=["a", "b"],
              rubric_sha="s")
    )
    assert len(store.read_verdicts()) == 2

    eventos = await _drain(
        judge(store, FakePointwiseProtocol(), {"j1": backend}, model_keys=["a", "b"],
              rubric_sha="s")
    )
    assert eventos[0]["already_done"] == 2
    assert len(store.read_verdicts()) == 2  # nada duplicado


async def test_an_abstained_pointwise_verdict_does_not_crash_resume(tmp_path):
    """`scores` fica VAZIO numa abstencao. Ler o modelo dali levantaria
    StopIteration exatamente no caso em que o julgamento falhou."""
    store = _store_com_amostras(tmp_path, n_casos=1, n_amostras=1)
    await _drain(
        judge(
            store,
            FakePointwiseProtocol(),
            {"j1": FakeBackend(explode="limite")},
            model_keys=["a", "b"],
            rubric_sha="s",
        )
    )
    # Segunda passada nao pode estourar.
    eventos = await _drain(
        judge(
            store,
            FakePointwiseProtocol(),
            {"j1": FakeBackend(explode="limite")},
            model_keys=["a", "b"],
            rubric_sha="s",
        )
    )
    assert eventos[-1]["type"] == "done"
