"""O turno que escalou e nao tinha para onde ir: POR QUE nao tinha.

`_remoto` documenta, na propria docstring, que ha DUAS ausencias diferentes e que
a tela precisa distinguir — o perfil nao declara `remote` (falta configurar o
estudo) ou declara e a credencial nao esta no ambiente (falta exportar uma
chave). "Colapsar as duas em 'sem remoto' manda a pessoa procurar no lugar
errado."

E o codigo colapsava as duas assim mesmo: `_remoto` calculava o motivo em
`api.py` e o jogava fora, porque `rodar_turno` nao recebia esse parametro. A tela
dizia "no remote target is available" nos dois casos.

Encontrado rodando: nesta maquina o JUIZ funciona (via `ANTHROPIC_FOUNDRY_API_KEY`)
e o remoto do perfil pede `backend: anthropic`, que exige `ANTHROPIC_API_KEY`. Dois
caminhos de credencial para o mesmo fornecedor, e a mensagem nao dava como
descobrir isso.
"""

import json

import pytest

from delphi.rubric import Rubric
from delphi_app.relay import Turno, rodar_turno


class JuizFalso:
    label = "juiz"
    model = "m"

    def judge(self, payload, schema=None):
        from delphi.judge_schema import PointwiseJudgment, PointwiseScore

        return PointwiseJudgment(
            label="insuficiente",
            rationale="nao basta",
            scores=[PointwiseScore(criterion="c", score=0)],
        )

    def generate(self, payload, *, max_tokens=1024):
        return ""


class OrquestradorFalso:
    async def run_turn(self, message, keys, historico, seed):
        from delphi_app.runtime.base import TokenEvent

        yield TokenEvent(model_key="a", text="resposta local")


RUBRICA = Rubric(
    id="suf", version="1", instructions="Basta?", criteria=["c"], scale_max=2
)


async def _eventos(**extra):
    frames = []
    async for f in rodar_turno(
        Turno(message="oi", historico=[], limiar=0.9, momento="depois"),
        orquestrador=OrquestradorFalso(),
        local_key="a",
        local_descricao="local",
        juiz=JuizFalso(),
        rubric=RUBRICA,
        remoto=None,
        remoto_label="",
        system_prompt="",
        seed=1,
        **extra,
    ):
        if f.startswith("data: "):
            frames.append(json.loads(f[6:]))
    return frames


@pytest.mark.asyncio
async def test_o_motivo_da_ausencia_do_remoto_CHEGA_na_tela():
    """"Sem remoto" nao diz se falta perfil ou se falta chave.

    As duas exigem acoes opostas — editar `profile.yaml` ou exportar uma
    variavel — e a mensagem generica manda a pessoa procurar no lugar errado.
    """
    eventos = await _eventos(
        motivo_do_remoto=(
            "Backend 'anthropic' requested, but no credential was found. "
            "Export ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN."
        )
    )
    erro = next(e for e in eventos if e["type"] == "error")
    assert "ANTHROPIC_API_KEY" in erro["message"], (
        "o motivo real nao chegou; a tela mostrou a mensagem generica"
    )


@pytest.mark.asyncio
async def test_sem_motivo_a_mensagem_ainda_diz_o_que_aconteceu():
    """A ausencia do motivo nao pode virar mensagem vazia.

    Quem chama pode nao ter o motivo — e a garantia que importa continua sendo
    a mesma: a tela precisa dizer que a resposta local foi ENTREGUE sem ter
    passado no limiar, e nao silenciar deixando parecer que passou.
    """
    eventos = await _eventos()
    erro = next(e for e in eventos if e["type"] == "error")
    assert "escalated" in erro["message"].lower()
    assert "threshold" in erro["message"].lower()

    entregue = next(e for e in eventos if e["type"] == "delivered")
    assert entregue["stage"] == "local"
