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

from delphi import provedores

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
    #: Ha um `export` ativo no shell que o arquivo esta SOMBREANDO.
    #:
    #: A precedencia virou — o que a pessoa salvou pela tela ganha no boot —, e
    #: sem este campo a inversao seria silenciosa. Quem exportou continuaria
    #: achando que a variavel dele esta em uso.
    shadowing: bool = False


class ProvedorDoCatalogo(BaseModel):
    """Onde a chave nasce, e se o provedor pode ocupar assento no juri.

    Sem campo de preco nem de limite de taxa, e essa ausencia e deliberada: eles
    envelhecem em semanas e a tela ficaria errada sobre dinheiro sem que ninguem
    editasse. A interface LINKA para o console, e a autoridade sobre o termo fica
    com quem a tem.
    """

    provider: str
    label: str
    #: `None` so no que e local — nao ha console para o Ollama.
    console: str | None
    base_url: str | None
    openai_compatible: bool
    #: `None` em agregador. Ver `delphi.provedores`.
    family: str | None
    free_tier: bool
    #: A tela usa isto para NAO oferecer o assento. Deixar a checagem so no
    #: backend faria a pessoa montar o juri inteiro e receber a recusa no fim.
    can_be_juror: bool


class Catalogo(BaseModel):
    #: Data em que os enderecos foram conferidos. Console muda, e uma tela que
    #: nao diz quando foi conferida nao da como saber se envelheceu.
    checked_at: str
    providers: list[ProvedorDoCatalogo]


class SituacaoDoCompat(BaseModel):
    """O slot compativel. Sem campo de chave — mesma razao do modulo."""

    provider: str | None
    label: str | None
    base_url: str | None
    model: str | None
    configured: bool


class SituacaoDoFoundry(BaseModel):
    """O slot do Foundry. Sem campo de chave — mesma razao do modulo."""

    configured: bool
    resource: str | None
    base_url: str | None
    model: str
    source: str | None


class EnvioDeFoundry(BaseModel):
    key: str = Field(min_length=1, description="A chave. Entra e nao volta.")
    #: O NOME do recurso da Azure AI ou a URL completa do endpoint. Obrigatorio:
    #: so a chave nao liga nada, e gravar meia configuracao faz
    #: `detect_backend` ESCOLHER o Foundry e falhar em toda chamada.
    resource: str = Field(min_length=1)
    model: str | None = Field(default=None, min_length=1)
    persist: bool = True


class EnvioDeCompat(BaseModel):
    provider: str = Field(min_length=1)
    key: str = Field(min_length=1, description="A chave. Entra e nao volta.")
    #: Obrigatorio: o backend compativel nao tem default de modelo, e sem ele a
    #: falha apareceria na primeira chamada do lote em vez de no formulario.
    model: str = Field(min_length=1)
    #: Alguns provedores, como o Foundry, atribuem um endpoint por recurso.
    #: Nos demais a tabela continua sendo a autoridade e este campo e ignorado.
    base_url: str | None = None
    persist: bool = True


class EnvioDeChave(BaseModel):
    key: str = Field(min_length=1, description="A chave. Entra e nao volta.")
    #: Guardar em `~/.delphi/credentials.json` (0600, fora do repositorio) para
    #: valer no proximo boot. Desligado, a chave vale so nesta sessao do
    #: servidor — util para uma chave de terceiro que nao deve ficar na maquina.
    persist: bool = True


def create_credentials_router() -> APIRouter:
    router = APIRouter(prefix="/api/credentials")
    jurados = provedores.podem_ser_jurados()

    def _situacoes() -> list[SituacaoDoProvedor]:
        return [
            SituacaoDoProvedor(**vars(s)) for s in credenciais.situacao()
        ]

    @router.get("")
    def listar() -> list[SituacaoDoProvedor]:
        """Quais provedores tem credencial, e de onde ela veio. Sem valores."""
        return _situacoes()

    # ── `/catalog` e `/compat` ANTES do curinga `/{provider}` ─────────────
    #
    # Ordem de declaracao e o que decide o casamento no FastAPI. Se `/{provider}`
    # viesse antes, `DELETE /api/credentials/compat` cairia no handler de
    # provedor e o botao de desconectar responderia "provedor desconhecido:
    # 'compat'" — um erro que acusa a pessoa de ter escolhido algo que ela nunca
    # escolheu. Ha teste que falha se alguem reordenar.

    @router.get("/catalog")
    def catalogo() -> Catalogo:
        """Onde cada chave nasce. Nenhuma credencial envolvida."""
        return Catalogo(
            checked_at=provedores.CONFERIDO_EM,
            providers=[
                ProvedorDoCatalogo(
                    provider=p.nome,
                    label=p.rotulo,
                    console=p.console,
                    base_url=p.base_url,
                    openai_compatible=p.compativel_openai,
                    family=p.familia,
                    free_tier=p.tem_camada_gratis,
                    can_be_juror=p in jurados,
                )
                for p in provedores.PROVEDORES
            ],
        )

    @router.get("/foundry")
    def ler_foundry() -> SituacaoDoFoundry:
        """O que a tela pode saber do Foundry. **Nunca** a chave."""
        return SituacaoDoFoundry(**vars(credenciais.situacao_do_foundry()))

    @router.put("/foundry")
    def ligar_foundry(envio: EnvioDeFoundry) -> SituacaoDoFoundry:
        """Liga o Claude via Microsoft Foundry: chave E recurso.

        `PUT` porque e um slot substituido por inteiro, como o compat: as
        variaveis sao globais ao processo e nao existe "um segundo Foundry".
        """
        try:
            credenciais.guardar_foundry(
                envio.key,
                recurso=envio.resource,
                modelo=envio.model,
                persistir=envio.persist,
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        return SituacaoDoFoundry(**vars(credenciais.situacao_do_foundry()))

    @router.delete("/foundry")
    def desligar_foundry() -> SituacaoDoFoundry:
        return SituacaoDoFoundry(**vars(credenciais.apagar_foundry()))

    @router.get("/compat")
    def ler_compat() -> SituacaoDoCompat:
        """Qual provedor compativel esta ligado. **Nunca** a chave."""
        return SituacaoDoCompat(**vars(credenciais.situacao_do_compat()))

    @router.put("/compat")
    def ligar_compat(envio: EnvioDeCompat) -> SituacaoDoCompat:
        """Liga um provedor compativel preenchendo a base URL pela tabela.

        `PUT` e nao `POST` porque e UM slot, substituido por inteiro: as tres
        variaveis (`JUDGE_BASE_URL`, `JUDGE_API_KEY`, `JUDGE_MODEL`) sao globais,
        entao nao existe "adicionar um segundo".
        """
        try:
            credenciais.guardar_compat(
                envio.provider,
                envio.key,
                modelo=envio.model,
                base_url=envio.base_url,
                persistir=envio.persist,
            )
        except KeyError:
            raise HTTPException(404, f"Provedor desconhecido: {envio.provider!r}")
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        return SituacaoDoCompat(**vars(credenciais.situacao_do_compat()))

    @router.delete("/compat")
    def desligar_compat() -> SituacaoDoCompat:
        """Desliga o slot e limpa o arquivo."""
        return SituacaoDoCompat(**vars(credenciais.apagar_compat()))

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
