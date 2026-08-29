"""O laco de despacho quando os assentos do juri sao LOCAIS.

## O defeito

`judge` itera por PAR e dispara todas as requisicoes daquele par em paralelo:
com juri de tres e swap, seis chamadas de uma vez, intercalando tres modelos
diferentes. Contra provedor remoto isso e o certo — o gargalo e latencia, e
paralelizar paga.

Contra Ollama e o oposto. Dois modelos nao ficam residentes ao mesmo tempo num
notebook: o Ollama descarrega um para carregar o outro, e cada troca custa mais
que a inferencia. Numa bateria de 40 casos com tres jurados locais isso da 240
chamadas com troca de modelo em quase todas.

O sintoma nao e erro. E uma bateria que leva horas onde levaria minutos, e a
conclusao de quem esperou e que juri local nao presta — fechando justamente o
unico caminho que permite um estudo completo sem cartao de credito.

## O trade-off que a correcao NAO pode atropelar

Inverter o laco por inteiro — para cada jurado, todos os pares — carregaria cada
modelo uma vez so. Mas o veredito de um par exige as respostas de TODOS os
jurados, entao nada seria gravado ate o ultimo jurado terminar: uma queda no meio
perderia a bateria inteira, e `ja_julgados` nao teria como retomar.

A saida e o LOTE: pares em blocos, e dentro do bloco o laco e por jurado. Cada
modelo carrega uma vez por bloco, e o veredito continua sendo gravado por par ao
fim de cada bloco — resumivel na granularidade do bloco em vez da do par.

## O que a correcao NAO pode mudar

O veredito. A estrategia de despacho decide a ORDEM das chamadas e nada mais; se
ela mudar o resultado, e bug e nao otimizacao. Ha teste comparando os dois
caminhos par por par.
"""

from dataclasses import dataclass, field

import pytest

from delphi.judge_schema import CriterionScore, Judgment
from delphi.protocols.jury import JuryProtocol
from delphi.protocols.pairwise import PairwiseProtocol
from delphi.rubric import Rubric
from delphi.run.schema import CaseRecord
from delphi.run.store import RunStore
from delphi.stages.generate import generate
from delphi.stages.judge import judge


@dataclass
class BackendRastreado:
    """Registra a ORDEM das chamadas num registro COMPARTILHADO.

    Compartilhado, e nao um por backend: a propriedade em teste e a ordem GLOBAL
    das chamadas, e ela nao e reconstruivel a partir de tres listas separadas. A
    primeira versao deste teste tinha uma lista por backend, montava a ordem
    global de mentira e no fim so conferia a contagem total — passava verde com o
    defeito presente.
    """

    model: str
    registro: list
    name: str = "openai-compat"
    #: `base_url` apontando para o Ollama e o que marca o assento como local.
    base_url: str = "http://localhost:11434/v1"

    def judge(self, payload, schema=None):
        self.registro.append(self.model)
        b_primeiro = payload.user.index("modelo b") < payload.user.index("modelo a")
        return Judgment(
            scores=[CriterionScore(criterion="clareza", a=1, b=2)],
            winner="a" if b_primeiro else "b",
            rationale="t",
        )


@dataclass
class _Evento:
    text: str


class RunnerFalso:
    async def run_turn(self, message, model_keys, history, seed):
        modelo = model_keys[0]
        yield _Evento(text=f"Resposta do modelo {modelo}")


async def _drain(g):
    return [e async for e in g]


async def _run(tmp_path, backends, n_casos=6, nome="r1"):
    store = RunStore.create(tmp_path / "runs", nome)
    store.freeze_cases(
        [
            CaseRecord(
                id=f"c{i}", title="t", message=f"pergunta {i}",
                axis="conversational", cluster_id=f"conv-{i}",
            )
            for i in range(n_casos)
        ]
    )
    await _drain(generate(store, RunnerFalso(), ["a", "b"], n_samples=1, base_seed=1))

    rubrica = Rubric(id="r", version="1", instructions="J.", criteria=["clareza"])
    juri = JuryProtocol(
        [PairwiseProtocol(rubrica, swap=True, juror=k) for k in sorted(backends)]
    )
    eventos = await _drain(
        judge(store, juri, backends, model_keys=["a", "b"], rubric_sha="sha")
    )
    return store, eventos


def _trocas(registro: list[str]) -> int:
    """Quantas vezes o modelo em uso mudou. E o custo que se quer baixar."""
    return sum(1 for i in range(1, len(registro)) if registro[i] != registro[i - 1])


@pytest.mark.asyncio
async def test_com_juri_LOCAL_o_modelo_nao_troca_a_cada_chamada(tmp_path):
    """Seis pares, tres jurados locais, swap: 36 chamadas.

    Com o despacho por par, o modelo troca em quase todas. Agrupado por jurado
    dentro do lote, ele troca uma vez por jurado por lote.
    """
    ordem: list[str] = []
    backends = {k: BackendRastreado(model=k, registro=ordem) for k in ("j1", "j2", "j3")}
    await _run(tmp_path, backends)

    assert len(ordem) == 36, f"esperado 6 pares x 3 jurados x 2 ordens, veio {len(ordem)}"

    trocas = _trocas(ordem)
    # Por par, o pior caso e ~uma troca por chamada: 36 chamadas, ~30 trocas.
    # Agrupado por jurado dentro do lote, o teto e uma troca por jurado por lote.
    assert trocas <= 8, (
        f"{trocas} trocas de modelo em 36 chamadas (ordem: {ordem}). O despacho "
        "esta intercalando jurados locais, e cada troca custa mais que a "
        "inferencia"
    )


@pytest.mark.asyncio
async def test_a_ESTRATEGIA_nao_muda_o_veredito(tmp_path):
    """Despacho decide a ORDEM das chamadas, e nada mais.

    Se agrupar por jurado mudar o resultado, e bug e nao otimizacao. Este teste
    roda o mesmo run com backends marcados como LOCAIS e como REMOTOS, e compara
    veredito por veredito.
    """
    locais = {
        k: BackendRastreado(model=k, registro=[]) for k in ("j1", "j2", "j3")
    }
    store_local, _ = await _run(tmp_path / "local", locais, nome="rl")

    remotos = {
        k: BackendRastreado(model=k, registro=[], name="anthropic", base_url="")
        for k in ("j1", "j2", "j3")
    }
    store_remoto, _ = await _run(tmp_path / "remoto", remotos, nome="rr")

    def resumo(store):
        return sorted(
            (v.case_id, v.sample_index, v.verdict["winner"],
             v.verdict["position_consistent"])
            for v in store.read_verdicts()
        )

    assert resumo(store_local) == resumo(store_remoto), (
        "a estrategia de despacho mudou o veredito"
    )


@pytest.mark.asyncio
async def test_o_veredito_continua_gravado_por_PAR(tmp_path):
    """Resumibilidade: uma queda nao pode perder a bateria inteira.

    Inverter o laco por completo carregaria cada modelo uma vez, e nao gravaria
    nada ate o ultimo jurado terminar. O lote existe para nao pagar esse preco.
    """
    backends = {k: BackendRastreado(model=k, registro=[]) for k in ("j1", "j2")}
    store, eventos = await _run(tmp_path, backends, n_casos=6)

    vereditos = store.read_verdicts()
    assert len(vereditos) == 6, f"esperado um veredito por par, veio {len(vereditos)}"

    # E o progresso continua saindo par por par.
    por_par = [e for e in eventos if e["type"] == "verdict"]
    assert len(por_par) == 6
    assert [e["done"] for e in por_par] == [1, 2, 3, 4, 5, 6]
