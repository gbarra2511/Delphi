"""As rotas de armazenamento. Superficie do OPERADOR, e nao de dominio.

## Por que existir, se `DELPHI_DATABASE_URL` ja resolve

O README do projeto registra a licao que este modulo aplica: o servidor passou a
subir com ambiente incompleto porque "a tela que ensina a configurar so existe
dentro do servidor". Um banco configuravel so por variavel de ambiente repetiria
o mesmo erro — exigiria o problema resolvido para poder ajudar a resolve-lo.

## A emenda ao `DB-LIFE-005`, e o limite dela (§22.2)

`DB-LIFE-005` exige reinicio para trocar de backend. Os quatro endpoints daqui
sao **acao explicita de operador, nao caminho de request**: ninguem chega neles
por acidente, e cada um e um clique deliberado numa tela de configuracao.
Migration continua PROIBIDA como efeito colateral de `/api/chat`, `/api/relay`
ou de qualquer rota de dominio — a distincao e a mesma que `credenciais.py` ja
faz para chave de API.

## A credencial ENTRA e nunca SAI (`SUP-004`)

Mesmo precedente de `credenciais.py`. A URL chega pelo corpo do `POST`, e
nenhuma resposta daqui devolve o valor bruto: `EstadoDoArmazenamento` nao tem
campo para isso, e o modelo Pydantic e a garantia — nao a disciplina de quem
escreve a rota. Acrescentar um campo com a URL crua exigiria acrescentar o campo
ao modelo, e isso aparece na revisao.

**Mascarada aqui, ausente no `/api/health`, e a diferenca e deliberada** (§20).
`/api/health` e diagnostico de leitura ampla e devolve so estado e versoes; esta
e a tela de quem acabou de configurar, e esconder dele QUAL banco esta ligado
tornaria impossivel descobrir o erro mais comum de todos — ter apontado para o
banco errado. Mascarar a senha resolve o risco; esconder o host so esconde a
informacao de quem precisa dela.

## O servidor nao roda `docker compose` (`SUP-005`)

`GET /api/store` devolve o comando; quem o executa e a pessoa, no terminal
dela. Um servidor que roda comando de shell a pedido do navegador e outra classe
de problema, e nao e a que esta spec resolve.
"""

from __future__ import annotations

import inspect
import os
from dataclasses import replace

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from delphi_app import credenciais
from delphi_app.store.runtime import StoreRuntime
from delphi_app.store.settings import ConfiguracaoInvalida, StoreSettings

__all__ = ["CHAVE_NO_ARQUIVO", "carregar_url_do_disco", "create_store_router"]

#: A chave reservada em `~/.delphi/credentials.json`. Prefixo `_` pela mesma
#: convencao de `_compat` e `_foundry`: o laco de `provedor -> variavel` de
#: `credenciais.carregar_do_disco` ignora o que nao e provedor conhecido.
CHAVE_NO_ARQUIVO = "_database_url"

VARIAVEL = "DELPHI_DATABASE_URL"

#: O comando que a tela manda COPIAR. Ver `SUP-005`: ele nunca e executado aqui.
COMANDO_DO_COMPOSE = "docker compose up -d db"

#: A URL que casa com o `compose.yaml` — porta 5433 de proposito, para nao
#: colidir com um Postgres ja instalado. A credencial e local e ficticia, a
#: mesma do `.env.example`, entao sugeri-la nao vaza nada.
URL_DE_EXEMPLO = "postgresql://delphi:delphi@localhost:5433/delphi"

#: Teto da contagem do `SUP-006`. O backend em disco le todos os `meta.json`
#: para listar, entao contar e O(n): o aviso precisa ser honesto, nao exato.
#: Acima do teto a resposta diz `at_least`, e "mais de 500 conversas saem de
#: vista" avisa tao bem quanto o numero exato — por um custo fixo.
TETO_DA_CONTAGEM = 500


class EstadoDoArmazenamento(BaseModel):
    """O que a tela de Armazenamento pode saber. **Nunca** a senha.

    Sem campo para a URL crua, de proposito. Ver a nota do modulo.
    """

    state: str
    reason: str | None = None
    current_version: int | None = None
    latest_version: int | None = None
    #: A URL **mascarada** (`StoreSettings.mascarada`), ou `None` no modo disco.
    #: E o unico campo que fala do banco, e ele nunca carrega a senha.
    url: str | None = None
    #: Ha um `export DELPHI_DATABASE_URL` ativo que a URL salva substituiu.
    #: Existe porque a precedencia foi invertida — o arquivo ganha do shell — e
    #: inverter sem reportar trocaria um silencio por outro: a pessoa veria a URL
    #: salva funcionando e nao saberia que o `export` dela esta fora de uso.
    shadowing: bool = False
    #: `"shell"`, `"file"` ou `None` — mesma semantica de `credenciais.Situacao`.
    #: Existe porque explica por que desconectar pode nao durar: URL exportada no
    #: shell nao e nossa para remover, e volta no proximo boot.
    source: str | None = None
    #: Quantas conversas o backend em disco tem AGORA. `None` quando o modo
    #: corrente ja e Postgres — nesse caso nao ha nada prestes a sair de vista.
    on_disk_conversations: int | None = None
    #: A contagem bateu no teto e o numero real e maior. Ver `TETO_DA_CONTAGEM`.
    on_disk_at_least: bool = False
    compose_command: str = COMANDO_DO_COMPOSE
    example_url: str = URL_DE_EXEMPLO


class ResultadoDaConexao(EstadoDoArmazenamento):
    """O estado depois de conectar, mais o aviso do `SUP-006`.

    Superconjunto do estado e nao um envelope novo: a tela desenha o mesmo bloco
    de sempre e le o aviso ao lado, em vez de aprender duas formas de resposta.
    """

    #: Quantas conversas sairam de vista agora. Elas continuam em disco,
    #: intactas — o backend e que mudou. Ver `SUP-006`.
    hidden_conversations: int = 0
    warning: str | None = None


class NovaConexao(BaseModel):
    url: str = Field(min_length=1, description="A URL. Entra e nao volta.")
    #: Guardar em `~/.delphi/credentials.json` (0600, fora do repositorio) para
    #: valer no proximo boot. Desligado, a URL vale so nesta sessao do servidor.
    persist: bool = True


#: Havia um `export DELPHI_DATABASE_URL` ativo que a URL salva substituiu.
#: Rastro deixado por `carregar_url_do_disco`, porque depois de sobrescrever nao
#: ha mais como saber que havia outro valor ali — e sem o rastro a inversao da
#: precedencia trocaria um silencio por outro.
SOMBRA = {"ativa": False}


def carregar_url_do_disco() -> str | None:
    """Popula `DELPHI_DATABASE_URL` com a URL salva. Devolve o que carregou.

    **O que a pessoa salvou pela tela ganha do `export` do shell**, e o `export`
    perdido e REPORTADO. Isto e alinhamento com o resto da plataforma, nao
    preferencia: `credenciais.py` inverteu essa precedencia para chave de API e
    diz, em comentario, "UMA regra de precedencia, nao duas". Duas regras
    contrarias na mesma plataforma seria o pior dos mundos — a pessoa salva na
    tela, a chave passa a valer e a URL do banco nao, e nada explica a diferenca.

    A spec do armazenamento (§22.1) dizia o contrario porque foi escrita antes da
    inversao. Ela e que estava errada, e ja foi corrigida.

    O motivo da inversao vale repetir: quem configura pela tela espera que
    aquilo valha. Com o shell ganhando, um `export` esquecido semanas atras vence
    em silencio, e a tela mostra um valor que nao esta em uso.
    """
    salva = credenciais._ler_arquivo().get(CHAVE_NO_ARQUIVO)
    if not salva:
        return None

    presente = os.environ.get(VARIAVEL)
    # `SOMBRA` e sobre DIVERGENCIA, nao coincidencia: quem salvou e depois
    # exportou o mesmo valor nao precisa de aviso nenhum.
    SOMBRA["ativa"] = bool(presente) and presente != salva

    os.environ[VARIAVEL] = salva
    return salva


def create_store_router(store_runtime, *, on_changed=None) -> APIRouter:
    """`store_runtime` precisa de `.status`, `.settings` e `.conversations()`.

    ## Conectar em execucao muda O OBJETO, nao a referencia

    O `StoreRuntime` injetado em `create_app` e um objeto so, criado no boot, e
    `create_conversations_router` e `create_assets_router` o capturam em
    CLOSURE. Trocar `app.state.store_runtime` por um runtime novo mudaria esta
    tela e mais nada: as rotas de conversa e de ativo continuariam lendo o
    objeto antigo, servindo do disco enquanto a tela de Armazenamento afirma
    `ready`. Seriam duas verdades — a mesma split-brain do `DB-BACK-002`, agora
    causada pela interface, que e exatamente o que o `SUP-006` existe para
    evitar.

    Por isso o runtime novo e usado como SONDA e depois transplantado para
    dentro do objeto injetado (`_adotar`). Quem segura a referencia — closure,
    `app.state`, qualquer um — passa a ver o mesmo estado, porque ha um objeto
    so e ele nunca e substituido.

    O transplante e `StoreRuntime.adotar`, no modulo dono dos atributos.
    """
    router = APIRouter(prefix="/api/store", tags=["store"])

    def _exigir_runtime():
        if store_runtime is None:
            # `store_runtime=None` significa armazenamento explicitamente
            # desabilitado neste processo. Nao ha objeto para transplantar, e
            # inventar um aqui criaria um runtime que nenhuma outra rota ve.
            raise HTTPException(
                status_code=409,
                detail={
                    "state": "disabled",
                    "reason": "Storage runtime is disabled in this process.",
                    "hint": (
                        f"Set {VARIAVEL} in the environment and restart the "
                        "server, or start it without disabling storage."
                    ),
                },
            )
        return store_runtime

    async def _contar_em_disco() -> tuple[int | None, bool]:
        """Quantas conversas o modo disco tem. `None` quando ja e Postgres.

        `SUP-006`: e a contagem que vira aviso. Sai por `.conversations()` — o
        `Protocol` de dominio — e nao por leitura de diretorio, para que a rota
        continue sem saber qual backend a atende (`DB-BACK-003`).
        """
        alvo = store_runtime
        if alvo is None or alvo.status.usa_postgres:
            return None, False
        store = alvo.conversations()
        if store is None:
            return None, False
        achadas = await store.listar(
            incluir_arquivadas=True, limite=TETO_DA_CONTAGEM
        )
        return len(achadas), len(achadas) == TETO_DA_CONTAGEM

    def _origem(settings: StoreSettings) -> str | None:
        if settings.url is None:
            return None
        salva = credenciais._ler_arquivo().get(CHAVE_NO_ARQUIVO)
        return "file" if salva == settings.url else "shell"

    async def _estado() -> EstadoDoArmazenamento:
        if store_runtime is None:
            return EstadoDoArmazenamento(
                state="disabled",
                reason="Storage runtime is disabled in this process.",
            )
        status = store_runtime.status
        contagem, no_minimo = await _contar_em_disco()
        return EstadoDoArmazenamento(
            state=status.state,
            reason=status.reason,
            current_version=status.current_version,
            latest_version=status.latest_version,
            # MASCARADA, sempre. Ver `SUP-004` e a nota do modulo.
            url=store_runtime.settings.mascarada,
            source=_origem(store_runtime.settings),
            on_disk_conversations=contagem,
            on_disk_at_least=no_minimo,
            shadowing=SOMBRA["ativa"],
        )

    def _settings_com(url: str | None) -> StoreSettings:
        """As settings do processo, com a URL trocada.

        Le `os.environ` para o RESTO — tamanho de pool, diretorios, timeouts —
        porque conectar pela tela nao pode reinventar a configuracao do processo
        com valores de fabrica: o operador teria um pool diferente do que o boot
        montou, e nada na tela diria isso.
        """
        ambiente = dict(os.environ)
        if url is None:
            ambiente.pop(VARIAVEL, None)
        else:
            ambiente[VARIAVEL] = url
        try:
            return StoreSettings.from_env(ambiente)
        except ConfiguracaoInvalida as exc:
            # 422 e nao 500: a mensagem de `ConfiguracaoInvalida` ja e acionavel
            # e nunca ecoa a URL (`DB-CONF-003`), entao ela vai inteira.
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    async def _adotar(novo: StoreRuntime) -> None:
        """Move o estado da sonda para o runtime injetado.

        A mecanica e o porque vivem em `StoreRuntime.adotar` — o modulo dono dos
        atributos. Esta rota so decide QUANDO adotar.
        """
        await store_runtime.adotar(novo)
        if on_changed is not None:
            retorno = on_changed()
            if inspect.isawaitable(retorno):
                await retorno

    def _recusar(novo: StoreRuntime, codigo: int) -> HTTPException:
        return HTTPException(
            status_code=codigo,
            detail={
                "state": novo.status.state,
                # Sanitizada em `StoreRuntime._categoria` — e o unico ponto por
                # onde excecao de Psycopg vira texto publicado, e ele ja tira a
                # senha e a conninfo (`DB-SEC-002`).
                "reason": novo.status.reason,
                "current_version": novo.status.current_version,
                "latest_version": novo.status.latest_version,
                "hint": (
                    "The database did not accept the connection. Check the host, "
                    f"the port and the credentials, or run `{COMANDO_DO_COMPOSE}` "
                    "to start the bundled PostgreSQL."
                ),
            },
        )

    @router.get("")
    async def ler() -> EstadoDoArmazenamento:
        """Modo atual, versoes e a URL MASCARADA.

        A contagem em disco vem junto, e nao numa rota separada, porque a tela
        precisa dela ANTES de o operador clicar em conectar — `SUP-006` e um
        aviso previo, nao um relatorio do que ja aconteceu.
        """
        return await _estado()

    @router.post("/connection")
    async def conectar(envio: NovaConexao) -> ResultadoDaConexao:
        """Testa a URL e, se o banco servir, passa a usar o Postgres.

        A sonda sobe INTEIRA antes de qualquer troca: se o banco nao responder,
        o runtime que esta servindo continua exatamente como estava. Derrubar o
        modo disco para descobrir depois que o Postgres nao atende trocaria uma
        configuracao errada por uma plataforma parada.
        """
        _exigir_runtime()
        url = envio.url.strip()
        if not url:
            # `from_env` transforma string vazia em `None`, que significa "modo
            # disco". Sem esta recusa, um campo em branco enviado por engano
            # DESCONECTARIA o banco pela rota que existe para conecta-lo.
            raise HTTPException(
                status_code=422,
                detail=f"{VARIAVEL} is empty. Send a postgresql:// URL, or call "
                "DELETE /api/store/connection to go back to the on-disk backend.",
            )

        novas = _settings_com(url)

        # A contagem vem ANTES da troca: depois dela o store em disco nao esta
        # mais montado, e o numero que o `SUP-006` pede seria impossivel de obter.
        escondidas, no_minimo = await _contar_em_disco()

        sonda = StoreRuntime(novas)
        await sonda.start()
        if sonda.status.state != "ready":
            await sonda.stop()
            # 400 e nao 500: nao houve erro do Delphi, houve uma URL que nao
            # serve — e ela veio no corpo desta requisicao, que e onde a correcao
            # tambem vai. 500 mandaria a pessoa abrir issue; 503 afirmaria que o
            # Delphi esta fora, e ele nao esta: continua servindo do disco.
            raise _recusar(sonda, 400)

        await _adotar(sonda)
        _guardar_url(url, persistir=envio.persist)

        quantas = escondidas or 0
        estado = await _estado()
        return ResultadoDaConexao(
            **estado.model_dump(),
            hidden_conversations=quantas,
            warning=(
                f"{quantas}{'+' if no_minimo else ''} conversation(s) stored on "
                "disk are no longer visible: they stay on disk, untouched, but "
                "Delphi now reads from PostgreSQL. There is no import yet."
            )
            if quantas
            else None,
        )

    @router.delete("/connection")
    async def desconectar() -> EstadoDoArmazenamento:
        """Esquece a URL e volta ao modo disco.

        As conversas gravadas no Postgres saem de vista pelo mesmo motivo que as
        de disco saem ao conectar — e a simetria do `SUP-006`. A resposta traz a
        contagem em disco, que volta a ser a que a tela mostra.
        """
        _exigir_runtime()

        _esquecer_url()
        novo = StoreRuntime(_settings_com(None))
        # `filesystem` nao abre conexao nenhuma, entao aqui nao ha o que sondar:
        # `start()` sempre serve, e a troca e imediata.
        await novo.start()
        await _adotar(novo)
        return await _estado()

    @router.post("/migrate")
    async def migrar() -> EstadoDoArmazenamento:
        """Aplica as migrations pendentes. Acao de operador (§22.2).

        Reconecta com `migrate_on_startup` ligado em vez de chamar
        `migrations.aplicar` direto. O caminho do `StoreRuntime` ja carrega o
        advisory lock de sessao na conexao dedicada (`DB-MIG-006`), a checagem
        de checksum e a re-verificacao depois de aplicar; refazer isso aqui
        criaria um segundo aplicador de migration que divergiria do primeiro no
        dia em que um dos dois mudasse.
        """
        alvo = _exigir_runtime()
        if not alvo.settings.enabled:
            # 409 e nao 400: nao ha nada nesta requisicao que pudesse vir
            # diferente. O que impede e o estado do servidor.
            raise HTTPException(
                status_code=409,
                detail={
                    "state": alvo.status.state,
                    "reason": "No database is configured; there is nothing to migrate.",
                    "hint": (
                        "The on-disk backend has no schema. Connect a database "
                        "first with POST /api/store/connection."
                    ),
                },
            )

        sonda = StoreRuntime(replace(alvo.settings, migrate_on_startup=True))
        await sonda.start()
        if sonda.status.state != "ready":
            await sonda.stop()
            # O runtime que esta servindo fica como estava, mesmo quando a
            # migration falha. Publicar a falha por cima significaria que uma
            # tentativa de migrar derruba o que ja funcionava; a razao fresca vai
            # na resposta, que e onde quem clicou esta olhando.
            raise _recusar(sonda, 409)

        await _adotar(sonda)
        return await _estado()

    return router


# ── Persistencia: o mesmo arquivo, a mesma permissao ────────────────────────
#
# `~/.delphi/credentials.json` a 0600, fora do repositorio de proposito: dentro
# dele um `git add -A` distraido publica a senha do banco, e nao ha como
# despublicar.
#
# As duas funcoes de arquivo sao emprestadas de `credenciais` mesmo sendo
# privadas, e a alternativa era pior: reescrever a gravacao aqui criaria um
# SEGUNDO lugar onde a permissao 0600 pode ser esquecida — e `_escrever_arquivo`
# abre o descritor ja com o modo certo justamente porque criar com o padrao do
# sistema e ajustar depois deixa uma janela em que a senha e legivel por outro
# usuario. Um arquivo, um dono, uma forma de escrever.


def _guardar_url(url: str, *, persistir: bool) -> None:
    """Aplica a URL AGORA e, se pedido, guarda para o proximo boot.

    `os.environ` e o ponto de insercao certo pela mesma razao que em
    `credenciais`: e de la que `StoreSettings.from_env` le, tanto no boot quanto
    em `delphi db migrate`. Nenhum caminho existente precisou mudar.
    """
    os.environ[VARIAVEL] = url
    if persistir:
        dados = credenciais._ler_arquivo()
        dados[CHAVE_NO_ARQUIVO] = url
        credenciais._escrever_arquivo(dados)


def _esquecer_url() -> None:
    os.environ.pop(VARIAVEL, None)
    dados = credenciais._ler_arquivo()
    if dados.pop(CHAVE_NO_ARQUIVO, None) is not None:
        credenciais._escrever_arquivo(dados)
