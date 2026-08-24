"""Geracao remota. Nenhum teste toca rede: o backend e falso."""

from dataclasses import dataclass, field

from delphi.judge_schema import JudgePayload
from delphi.run.schema import CaseRecord
from delphi.run.store import RunStore
from delphi.stages.remote import generate_remote


@dataclass
class FakeGenerator:
    model: str = "remoto-falso"
    recebidos: list = field(default_factory=list)
    explode: str | None = None

    def generate(self, payload: JudgePayload, *, max_tokens: int = 1024) -> str:
        self.recebidos.append(payload)
        if self.explode:
            raise RuntimeError(self.explode)
        return f"resposta remota para: {payload.user[-40:]}"


def _store(tmp_path, *, historico=None, n=2) -> RunStore:
    store = RunStore.create(tmp_path / "runs", "r1")
    store.freeze_cases(
        [
            CaseRecord(
                id=f"m{i}", title="t", message=f"MENSAGEM_{i}", axis="conversational",
                cluster_id=f"conv-{i}", history=historico or [],
            )
            for i in range(n)
        ]
    )
    return store


async def _drain(g):
    return [e async for e in g]


async def test_the_remote_answer_lands_as_a_sample(tmp_path):
    """Sample como qualquer outra: o resto do pipeline nao muda."""
    store = _store(tmp_path)
    await _drain(generate_remote(store, FakeGenerator(), model_key="remoto", system="s"))

    amostras = [s for s in store.read_samples() if s.model_key == "remoto"]
    assert len(amostras) == 2
    assert all(s.text for s in amostras)


async def test_generation_uses_the_real_history_not_the_generated_one(tmp_path):
    """Teacher forcing (spec §7.3).

    Se o remoto visse o historico GERADO, as duas respostas da mesma mensagem
    teriam sido produzidas em contextos diferentes — e a comparacao entre elas
    mediria o desvio acumulado, nao a diferenca de capacidade.
    """
    store = _store(tmp_path, historico=[{"role": "user", "content": "HISTORICO_REAL"}])
    gerador = FakeGenerator()
    await _drain(generate_remote(store, gerador, model_key="remoto", system="s"))

    assert all("HISTORICO_REAL" in p.user for p in gerador.recebidos)


async def test_without_history_there_is_no_history_section(tmp_path):
    store = _store(tmp_path)
    gerador = FakeGenerator()
    await _drain(generate_remote(store, gerador, model_key="remoto", system="s"))
    assert all("Historico" not in p.user for p in gerador.recebidos)


async def test_the_system_prompt_reaches_the_provider(tmp_path):
    store = _store(tmp_path)
    gerador = FakeGenerator()
    await _drain(
        generate_remote(store, gerador, model_key="remoto", system="INSTRUCAO_DO_SISTEMA")
    )
    assert all(p.system == "INSTRUCAO_DO_SISTEMA" for p in gerador.recebidos)


async def test_it_is_resumable(tmp_path):
    """Custa dinheiro. Interromper nao pode cobrar de novo."""
    store = _store(tmp_path)
    gerador = FakeGenerator()
    await _drain(generate_remote(store, gerador, model_key="remoto", system="s"))
    antes = len(gerador.recebidos)

    eventos = await _drain(
        generate_remote(store, gerador, model_key="remoto", system="s")
    )
    assert len(gerador.recebidos) == antes
    assert eventos[0]["already_done"] == 2


async def test_a_provider_error_becomes_an_errored_sample(tmp_path):
    """Nao derruba a bateria. A amostra com erro sai do agrupamento no
    julgamento, entao nao contamina a curva — mas fica registrada."""
    store = _store(tmp_path)
    eventos = await _drain(
        generate_remote(
            store, FakeGenerator(explode="limite atingido"), model_key="remoto", system="s"
        )
    )
    assert eventos[-1]["type"] == "done"
    amostras = [s for s in store.read_samples() if s.model_key == "remoto"]
    assert all(s.error == "limite atingido" for s in amostras)
    assert all(s.text == "" for s in amostras)


async def test_one_sample_per_message_not_n(tmp_path):
    """O remoto nao entra na medicao de variancia de geracao, que e
    propriedade dos modelos LOCAIS comparados. Gerar n amostras remotas
    multiplicaria o custo sem responder pergunta nenhuma."""
    store = _store(tmp_path, n=3)
    await _drain(generate_remote(store, FakeGenerator(), model_key="remoto", system="s"))
    amostras = [s for s in store.read_samples() if s.model_key == "remoto"]
    assert {s.index for s in amostras} == {0}
    assert len(amostras) == 3


async def test_latency_is_recorded_but_not_token_counts(tmp_path):
    """Sem contagem do provedor, os tokens ficam FORA em vez de estimados.

    O modulo de custo trata ausencia como 'sem preco'; estimar por comprimento
    erraria por um fator dependente do idioma.
    """
    store = _store(tmp_path)
    await _drain(generate_remote(store, FakeGenerator(), model_key="remoto", system="s"))
    amostra = next(s for s in store.read_samples() if s.model_key == "remoto")
    assert amostra.timings["total_ms"] >= 0
    assert "prompt_tokens" not in amostra.timings


async def test_the_remote_sample_does_not_disturb_the_local_ones(tmp_path):
    """O par local continua pareavel: o remoto entra como terceira chave."""
    from delphi.run.schema import Sample
    from delphi.stages.judge import group_samples

    store = _store(tmp_path, n=1)
    for modelo in ("a", "b"):
        store.append_sample(
            Sample(case_id="m0", model_key=modelo, index=0, seed=1, text=f"local {modelo}")
        )
    await _drain(generate_remote(store, FakeGenerator(), model_key="remoto", system="s"))

    amostras = store.read_samples()
    assert len(group_samples(amostras, ["a", "b"], arity=2)) == 1
    assert len(group_samples(amostras, ["a", "b", "remoto"], arity=1)) == 3
