"""O estagio de geracao: n amostras por (caso, modelo), retomavel."""

from dataclasses import dataclass, field

from delphi.run.schema import CaseRecord
from delphi.run.store import RunStore
from delphi.stages.generate import generate, sample_seed


@dataclass
class _Evento:
    """Evento minimo com os atributos que o estagio inspeciona."""

    text: str = ""


@dataclass
class FakeTurnRunner:
    """Runner de turno falso. Registra as seeds que recebeu."""

    seeds_recebidas: list[int] = field(default_factory=list)
    respostas: dict[int, str] = field(default_factory=dict)

    async def run_turn(self, message, model_keys, history, seed):
        self.seeds_recebidas.append(seed)
        texto = self.respostas.get(seed, f"resposta-seed-{seed}")
        yield _Evento(text=texto)


def _cases(store: RunStore, quantos: int = 2) -> None:
    store.freeze_cases([
        CaseRecord(id=f"c{i}", title="t", message=f"m{i}", axis="objective",
                   cluster_id=f"conv-{i}")
        for i in range(quantos)
    ])


async def _drain(gerador) -> list[dict]:
    return [evento async for evento in gerador]


def test_sample_seed_differs_per_index():
    """Seed unica faria as n amostras sairem identicas (spec §8.3)."""
    assert sample_seed(1000, 0) != sample_seed(1000, 1)
    assert sample_seed(1000, 0) == sample_seed(1000, 0)


async def test_generates_n_samples_per_case_per_model(tmp_path):
    store = RunStore.create(tmp_path / "runs", "r1")
    _cases(store, quantos=2)
    runner = FakeTurnRunner()

    await _drain(generate(store, runner, ["a", "b"], n_samples=3, base_seed=1000))

    amostras = store.read_samples()
    assert len(amostras) == 2 * 2 * 3  # casos x modelos x n
    assert {s.model_key for s in amostras} == {"a", "b"}
    assert sorted({s.index for s in amostras}) == [0, 1, 2]


async def test_each_sample_gets_its_own_seed(tmp_path):
    store = RunStore.create(tmp_path / "runs", "r1")
    _cases(store, quantos=1)
    runner = FakeTurnRunner()

    await _drain(generate(store, runner, ["a"], n_samples=3, base_seed=1000))

    seeds = [s.seed for s in store.read_samples()]
    assert len(set(seeds)) == 3


async def test_resuming_skips_what_is_already_on_disk(tmp_path):
    """Bateria interrompida no caso 180 nao perde os 179 anteriores."""
    store = RunStore.create(tmp_path / "runs", "r1")
    _cases(store, quantos=2)

    primeiro = FakeTurnRunner()
    await _drain(generate(store, primeiro, ["a"], n_samples=2, base_seed=1000))
    ja_feitas = len(store.read_samples())

    segundo = FakeTurnRunner()
    await _drain(generate(store, segundo, ["a"], n_samples=2, base_seed=1000))

    assert segundo.seeds_recebidas == []          # nada foi regerado
    assert len(store.read_samples()) == ja_feitas  # nada foi duplicado


async def test_emits_progress_events(tmp_path):
    store = RunStore.create(tmp_path / "runs", "r1")
    _cases(store, quantos=1)

    eventos = await _drain(
        generate(store, FakeTurnRunner(), ["a"], n_samples=2, base_seed=1000)
    )

    tipos = [e["type"] for e in eventos]
    assert tipos[0] == "start"
    assert tipos[-1] == "done"
    assert tipos.count("sample") == 2
    assert eventos[0]["total"] == 2  # 1 caso x 1 modelo x 2 amostras


async def test_one_model_at_a_time_never_concurrent(tmp_path):
    """Modo single com seed fixa e o procedimento que o R8 exige.

    No modo Ambos os modelos disputam a GPU, a ordem de reducao em ponto
    flutuante muda e as colunas divergem por ruido numerico.
    """
    store = RunStore.create(tmp_path / "runs", "r1")
    _cases(store, quantos=1)

    chamadas: list[list[str]] = []

    @dataclass
    class Espiao:
        async def run_turn(self, message, model_keys, history, seed):
            chamadas.append(list(model_keys))
            yield _Evento(text="ok")

    await _drain(generate(store, Espiao(), ["a", "b"], n_samples=1, base_seed=1))
    assert all(len(c) == 1 for c in chamadas)
