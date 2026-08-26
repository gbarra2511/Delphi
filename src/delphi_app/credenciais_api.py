"""Rotas de credencial.

Modulo proprio, e nao mais um bloco em `api.py`, pela mesma razao de
`annotation_api`: a propriedade que importa aqui e o que a resposta NAO carrega.
Concentrar isso num arquivo pequeno torna a garantia auditavel de relance.

**Nenhuma resposta daqui contem valor de credencial.** `Situacao` nao tem campo
para isso — o modelo Pydantic e a garantia, nao a disciplina de quem escreve a
rota. Acrescentar um campo `key` exigiria acrescentar o campo ao modelo, e isso
aparece na revisao.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import credenciais


class SituacaoDoProvedor(BaseModel):
    """O que a interface pode saber.

    Sem campo de valor, de proposito. Ver a nota do modulo.
    """

    provider: str
    label: str
    env: str
    configured: bool
    source: str | None = None


class EnvioDeChave(BaseModel):
    key: str = Field(min_length=1, description="A chave. Entra e nao volta.")
    #: Guardar em `~/.delphi/credentials.json` (0600, fora do repositorio) para
    #: valer no proximo boot. Desligado, a chave vale so nesta sessao do
    #: servidor — util para uma chave de terceiro que nao deve ficar na maquina.
    persist: bool = True


def create_credentials_router() -> APIRouter:
    router = APIRouter(prefix="/api/credentials")

    def _situacoes() -> list[SituacaoDoProvedor]:
        return [
            SituacaoDoProvedor(**vars(s)) for s in credenciais.situacao()
        ]

    @router.get("")
    def listar() -> list[SituacaoDoProvedor]:
        """Quais provedores tem credencial, e de onde ela veio. Sem valores."""
        return _situacoes()

    @router.post("/{provider}")
    def salvar(provider: str, envio: EnvioDeChave) -> list[SituacaoDoProvedor]:
        """Aplica a chave nesta sessao e, por padrao, guarda para a proxima.

        Devolve a lista inteira e nao so o provedor alterado: salvar uma chave
        muda quem o `detect_backend` escolhe, e a tela precisa redesenhar o
        conjunto. Devolver so um item faria a tela ficar com dois provedores
        dizendo "em uso".
        """
        try:
            credenciais.guardar(provider, envio.key, persistir=envio.persist)
        except KeyError:
            raise HTTPException(404, f"Provedor desconhecido: {provider!r}")
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        return _situacoes()

    @router.delete("/{provider}")
    def remover(provider: str) -> list[SituacaoDoProvedor]:
        """Remove do processo e do arquivo.

        Se a chave tambem estiver exportada no shell, ela continua valendo — e a
        situacao devolvida diz `source: "shell"` em vez de `configured: false`.
        Afirmar que apagou o que nao e nosso para apagar seria mentir.
        """
        try:
            credenciais.apagar(provider)
        except KeyError:
            raise HTTPException(404, f"Provedor desconhecido: {provider!r}")
        return _situacoes()

    return router
