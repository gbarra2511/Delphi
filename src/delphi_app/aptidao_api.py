"""Rotas de aptidao: quem, nesta maquina, serve para que.

## Uma familia de rotas, duas fontes de resposta

A pergunta e a mesma nos dois casos — "isto pode ocupar um assento?" — e o que
muda e o que responde:

- **Modelo local** — so o comportamento responde, e por isso `POST /probe`
  gera de verdade. Instalado nao diz nada sobre produzir o schema de veredito.
- **Provedor remoto** — o AMBIENTE responde, de graca: ou ha credencial, ou nao
  ha o que sentar. `GET /judge` olha `detect_backend()` e nao gasta chamada
  nenhuma.

Ter as duas sob o mesmo prefixo e o que evita a tela ter de saber que sao dois
mecanismos. Ela pergunta "quem serve de jurado aqui" e recebe as duas metades.

## `GET /judge` e o que sobrou de `/api/eval/battery`

Aquela rota fazia duas coisas sem relacao: listava a bateria (do segundo
pipeline, removido) e reportava o estado do juiz remoto. A segunda metade tem
tres consumidores que nada tem a ver com bateria — a tela `/config/judge`, o
panorama da pagina inicial e o teste de caminho do MVP —, e apagar a rota inteira
os levaria a 404. Ela mudou de endereco, nao de contrato.

**Nenhuma credencial atravessa esta resposta**: so o NOME da variavel de
ambiente e um booleano. Ha teste que falha se alguem acrescentar um campo de
diagnostico com a chave dentro.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from delphi.backends import PROVIDERS, detect_backend
from delphi_app.sonda import SondaPaga, alvo_no_ollama, sondar


class PedidoDeSonda(BaseModel):
    """Qual modelo sondar.

    Nao ha campo de provedor, e a ausencia e a guarda de custo: esta rota sonda
    o Ollama e mais nada. Um campo `provider` aqui poria uma tela a um clique de
    gastar tres chamadas pagas por modelo numa lista — ver a nota de custo em
    `delphi_app.sonda`.
    """

    model: str = Field(min_length=1, max_length=200)


def create_aptitude_router(sondar_modelo=None) -> APIRouter:
    """`sondar_modelo` e injetavel para o teste nao precisar de Ollama no ar."""
    router = APIRouter(prefix="/api/aptitude")
    executar = sondar_modelo or _sondar_no_ollama

    @router.post("/probe")
    async def sonda(pedido: PedidoDeSonda) -> dict:
        """Tres geracoes contra um modelo local. Gratis em dinheiro, nao em tempo.

        Sincrona de proposito, e nao um stream de SSE. As tres sondas tem teto de
        tokens e a espera se conta em segundos — o download de modelo transmite
        progresso porque sao gigabytes e dez minutos, que e outra ordem de
        grandeza. Um segundo cliente de streaming no frontend custaria mais do
        que informa: nao ha nada num evento intermediario que o resultado final
        nao carregue.
        """
        try:
            aptidao = await executar(pedido.model)
        except SondaPaga as exc:  # pragma: no cover - a rota so oferece local
            raise HTTPException(402, str(exc)) from exc
        return aptidao.to_dict()

    @router.get("/judge")
    def juiz() -> dict:
        """Quem julga aqui, e o que falta para os outros.

        `available` distingue as duas razoes de o juiz nao poder rodar — falta de
        credencial e configuracao pela metade —, porque a acao do usuario e
        diferente em cada caso, e `reason` carrega qual delas.
        """
        info = detect_backend()
        return {
            "model": info.model,
            "available": info.backend is not None,
            "provider": info.provider,
            "provider_label": info.label,
            "reason": info.reason,
            # Quais provedores tem credencial, e o que cada um exigiria.
            #
            # NENHUMA credencial atravessa isto — so o nome da variavel e um
            # booleano. A tela precisa poder dizer "OpenAI tambem esta
            # configurado" e "para usar Gemini, exporte GEMINI_API_KEY" sem que
            # a chave passe pela interface, que e a regra do §5.
            "providers": [
                {
                    "name": p.name,
                    "label": p.label,
                    "family": p.family,
                    "configured": p.key() is not None,
                    "key_env": p.key_envs[0],
                    "model_env": p.model_env,
                    "default_model": p.default_model,
                    "selected": p.name == info.provider,
                }
                for p in PROVIDERS
            ],
        }

    return router


async def _sondar_no_ollama(modelo: str):
    """O alvo LOCAL, sempre. A rota nao tem como pedir outro."""
    return await sondar(alvo_no_ollama(modelo))
