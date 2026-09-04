"""O Routing precisa do MESMO workspace de catalogo que a Arena tem.

## O defeito, medido

Mesma mensagem, mesmo seed, mesmos dois modelos. Na Arena os dois chamaram
`get_property_details("lugarcerto:353363177")`. No Routing, um chamou
`get_property_details("1")` e o outro `get_property_details("apartment_1")` —
identificadores inventados, os dois "property_not_found".

A diferenca nao estava no modelo: estava em `catalog_context_by_model`, que a
rota da Arena passa (`api.py:706`) e a do Routing nao passava. Sem ele o modelo
nunca ve o `property_id` da busca do turno anterior, entao ele inventa um.

Foi o que produziu "quero o da bela vista" -> "o imovel nao esta no catalogo",
com o imovel listado na tela logo acima.

## Por que o kwarg e opcional

`rodar_turno` roda sem persistencia nenhuma — e como todo teste de decisao deste
modulo e escrito. Sem conversa gravada nao ha workspace, e mandar
`catalog_context_by_model=None` obrigaria todo orquestrador falso a aceitar um
parametro que aquele teste nao usa. O kwarg so viaja quando ha o que mandar.
"""

import pytest

from delphi.rubric import Rubric
from delphi_app.relay import Turno, rodar_turno
from delphi_app.tools.execution import ToolExecutionContext, ToolPolicy

RUBRICA = Rubric(
    id="suf", version="1", instructions="Basta?", criteria=["c"], scale_max=2
)


class _Juiz:
    label = "juiz"
    model = "m"

    def judge(self, payload, schema=None):
        from delphi.judge_schema import PointwiseJudgment, PointwiseScore

        return PointwiseJudgment(
            label="suficiente",
            rationale="basta",
            scores=[PointwiseScore(criterion="c", score=2)],
        )

    def generate(self, payload, *, max_tokens=1024):
        return "remoto"


class _Orquestrador:
    """Grava exatamente com que argumentos `run_turn` foi chamado."""

    def __init__(self):
        self.chamadas: list[dict] = []

    async def run_turn(self, message, keys, historico, seed, **kwargs):
        from delphi_app.runtime.base import TokenEvent

        self.chamadas.append({"keys": list(keys), **kwargs})
        yield TokenEvent(model_key=keys[0], text="resposta local")


async def _roda(orquestrador, *, momento="depois", **extra):
    async for _ in rodar_turno(
        Turno(message="oi", historico=[], limiar=0.1, momento=momento),
        orquestrador=orquestrador,
        local_key="a",
        local_descricao="um modelo pequeno",
        juiz=_Juiz(),
        rubric=RUBRICA,
        remoto=None,
        remoto_label="",
        system_prompt="s",
        seed=1,
        **extra,
    ):
        pass


@pytest.mark.asyncio
async def test_sem_contexto_o_kwarg_nao_viaja():
    # Orquestrador que NAO aceita o parametro continua funcionando: e o contrato
    # de "o Routing roda sem persistencia".
    class _Estrito:
        def __init__(self):
            self.chamou = False

        async def run_turn(self, message, keys, historico, seed):
            from delphi_app.runtime.base import TokenEvent

            self.chamou = True
            yield TokenEvent(model_key="a", text="ok")

    estrito = _Estrito()
    await _roda(estrito)
    assert estrito.chamou


@pytest.mark.asyncio
async def test_contexto_do_catalogo_chega_ao_orquestrador():
    orq = _Orquestrador()
    await _roda(orq, catalog_context='Catalog reference data. {"properties":[...]}')

    assert orq.chamadas
    passado = orq.chamadas[0]["catalog_context_by_model"]
    assert passado == {"a": 'Catalog reference data. {"properties":[...]}'}


@pytest.mark.asyncio
async def test_contexto_de_execucao_chega_ao_orquestrador():
    orq = _Orquestrador()
    contexto = ToolExecutionContext(
        model_key="a",
        turn_id="t1",
        policy=ToolPolicy(),
        lead_context_id="lead1",
        allowed_property_ids=frozenset({"lugarcerto:353363177"}),
    )
    await _roda(orq, execution_context=contexto)

    assert orq.chamadas[0]["execution_contexts"] == {"a": contexto}


@pytest.mark.asyncio
async def test_o_modo_antes_recebe_o_mesmo_contexto():
    # No modo `antes` a geracao local acontece por outro caminho
    # (`_rodar_local`). Passar o catalogo so num dos dois faria o workspace
    # existir ou nao dependendo de um botao da tela.
    orq = _Orquestrador()
    await _roda(orq, momento="antes", catalog_context="catalogo")

    assert orq.chamadas[0]["catalog_context_by_model"] == {"a": "catalogo"}


@pytest.mark.asyncio
async def test_a_chave_do_contexto_segue_o_modelo_local():
    # O dicionario e por chave de modelo. Cravar "a" faria o contexto sumir
    # quando a pessoa troca o assento local para "b" na tela de Modelos.
    orq = _Orquestrador()

    async for _ in rodar_turno(
        Turno(message="oi", historico=[], limiar=0.1, momento="depois"),
        orquestrador=orq,
        local_key="b",
        local_descricao="d",
        juiz=_Juiz(),
        rubric=RUBRICA,
        remoto=None,
        remoto_label="",
        system_prompt="s",
        seed=1,
        catalog_context="catalogo",
    ):
        pass

    assert orq.chamadas[0]["catalog_context_by_model"] == {"b": "catalogo"}
