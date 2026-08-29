"""Quem escolhe o backend, abre o pool e publica o estado.

A regra que governa este modulo inteiro: **o backend e escolhido pela
CONFIGURACAO, nunca pela SAUDE** (`DB-BACK-002`).

Sem `DELPHI_DATABASE_URL`, o backend e disco e o estado e `filesystem` — modo
suportado, nao degradacao. Com URL e banco fora, a capability fica INDISPONIVEL;
ela nao cai para disco. Cair deixaria metade do historico em cada lugar e
ninguem sabendo qual metade, e o usuario descobriria semanas depois ao procurar
uma conversa que "sumiu".

O outro compromisso e `DB-LIFE-001`: nada aqui impede `uv run delphi` de subir.
Toda falha vira estado publicado, e o servidor continua.
"""

from __future__ import annotations

import logging

from delphi_app.store.settings import StoreSettings
from delphi_app.store.status import StoreStatus

__all__ = ["PISO_DE_VERSAO", "StoreRuntime"]

logger = logging.getLogger(__name__)

#: PostgreSQL 14. O criterio e COMPATIBILIDADE DE SCHEMA, nao suporte upstream:
#: o recurso mais novo em uso e `GENERATED ALWAYS AS IDENTITY`, de 2017 (PG 10).
#: O Delphi nao distribui o banco — o usuario distribui —, entao patch de
#: seguranca e responsabilidade de quem administra o servidor. Exigir mais
#: barraria sem motivo tecnico quem usa um Postgres de laboratorio.
PISO_DE_VERSAO = 14


class StoreRuntime:
    """Ciclo de vida do armazenamento, preso ao `lifespan` do FastAPI."""

    def __init__(self, settings: StoreSettings) -> None:
        self._settings = settings
        self._pool = None
        self._database = None
        self._conversations = None
        self._assets = None
        self._status = StoreStatus(state="filesystem")

    @property
    def status(self) -> StoreStatus:
        return self._status

    @property
    def settings(self) -> StoreSettings:
        return self._settings

    def database(self):
        """O `Database`, ou `None` quando nao ha Postgres pronto.

        `None` tambem em `filesystem` — e correto: nesse modo nao ha banco, e
        quem pergunta deve estar pedindo o `Protocol` de dominio, nao o pool.
        """
        return self._database if self._status.state == "ready" else None

    def conversations(self):
        """O `ConversationStore`, ou `None` quando a capability nao serve.

        Devolve o `Protocol` e nunca o pool: e o que faz o call site nao saber
        qual backend o atende (`DB-BACK-003`).

        `None` acontece nos tres estados quebrados, e **nunca** em `filesystem`
        — nesse modo o store em disco atende normalmente.
        """
        if not self._status.serve:
            return None
        if self._conversations is None:
            self._conversations = self._construir_conversations()
        return self._conversations

    def _construir_conversations(self):
        if self._status.state == "ready":
            from delphi_app.store.conversations.postgres import PgConversationStore

            return PgConversationStore(self._database)

        from delphi_app.store.conversations.filesystem import FsConversationStore

        return FsConversationStore(self._settings.conversations_dir)

    def assets(self):
        """O `AssetStore`, ou `None` quando a capability nao serve.

        Mesma regra de `conversations()`: `None` so nos tres estados quebrados,
        nunca em `filesystem`.
        """
        if not self._status.serve:
            return None
        if self._assets is None:
            self._assets = self._construir_assets()
        return self._assets

    def _construir_assets(self):
        # `assets_dir` vale nos DOIS backends: os bytes vivem em disco em ambos, e
        # so o metadado muda de lugar. E o §14 da spec em duas linhas.
        raiz = self._settings.assets_dir
        teto = self._settings.asset_max_bytes

        if self._status.state == "ready":
            from delphi_app.store.assets.postgres import PgAssetStore

            return PgAssetStore(self._database, raiz, teto=teto)

        from delphi_app.store.assets.filesystem import FsAssetStore

        return FsAssetStore(raiz, teto=teto)

    async def start(self) -> StoreStatus:
        if not self._settings.enabled:
            self._status = StoreStatus(state="filesystem")
            logger.info("Store: on-disk backend (DELPHI_DATABASE_URL not set)")
            return self._status

        logger.info("Store: connecting to %s", self._settings.mascarada)
        try:
            self._status = await self._subir_postgres()
        except Exception as exc:  # noqa: BLE001 — a fronteira da capability
            # Toda excecao vira estado. `DB-LIFE-001`: o servidor sobe mesmo
            # assim, e a tela de Armazenamento diz o que falta.
            self._status = StoreStatus(
                state="unavailable", reason=_categoria(exc, self._settings)
            )
            await self._descartar_pool()

        logger.info(
            "Store: %s (version %s of %s)",
            self._status.state,
            self._status.current_version,
            self._status.latest_version,
        )
        return self._status

    async def _subir_postgres(self) -> StoreStatus:
        from delphi_app.store import migrations as mig
        from delphi_app.store.pool import Database, construir_pool

        # Descoberta ANTES de conectar: conjunto local invalido — numero ou nome
        # duplicado — nao deve custar uma conexao nem aplicar metade.
        locais = mig.descobrir()
        ultima = locais[-1].version if locais else 0

        self._pool = construir_pool(self._settings)
        self._status = StoreStatus(state="connecting")
        # Timeout finito: `DB-LIFE-004`, nunca esperar indefinidamente.
        await self._pool.open(wait=True, timeout=self._settings.connect_timeout_seconds)
        self._database = Database(self._pool)

        versao = await self._database.server_version()
        if versao < PISO_DE_VERSAO:
            await self._descartar_pool()
            return StoreStatus(
                state="unavailable",
                reason=(
                    f"PostgreSQL {versao} is too old; Delphi requires "
                    f"{PISO_DE_VERSAO} or newer"
                ),
                latest_version=ultima,
            )

        # Conexao DEDICADA para a migration, e o lock vive nela do inicio ao fim.
        # Lock de sessao tem de ser liberado na mesma conexao que o adquiriu;
        # tomar do pool a cada passo quebraria isso sob PgBouncer em modo
        # transacao (`DB-MIG-006`).
        async with self._database.connection() as conn:
            async with mig.LockDeMigracao(conn):
                divergencia, atual, pendentes = await mig.verificar(conn, locais)

                if divergencia is not None:
                    await self._descartar_pool()
                    return StoreStatus(
                        state="incompatible_schema",
                        reason=divergencia,
                        current_version=atual,
                        latest_version=ultima,
                    )

                if pendentes and not self._settings.migrate_on_startup:
                    await self._descartar_pool()
                    return StoreStatus(
                        state="incompatible_schema",
                        reason=(
                            f"{len(pendentes)} migration(s) pending and automatic "
                            "migration is off; run `delphi db migrate`"
                        ),
                        current_version=atual,
                        latest_version=ultima,
                    )

                if pendentes:
                    self._status = StoreStatus(
                        state="migrating", current_version=atual, latest_version=ultima
                    )
                    try:
                        await mig.aplicar(conn, pendentes)
                    except Exception as exc:  # noqa: BLE001
                        await self._descartar_pool()
                        return StoreStatus(
                            state="migration_failed",
                            reason=_categoria(exc, self._settings),
                            current_version=atual,
                            latest_version=ultima,
                        )

                # Verifica DE NOVO, depois de aplicar. `ready` so e publicado
                # sobre um estado conferido, nunca sobre o que se espera que a
                # aplicacao tenha produzido.
                divergencia, atual, pendentes = await mig.verificar(conn, locais)
                if divergencia is not None or pendentes:
                    await self._descartar_pool()
                    return StoreStatus(
                        state="incompatible_schema",
                        reason=divergencia or "migrations still pending after applying",
                        current_version=atual,
                        latest_version=ultima,
                    )

        return StoreStatus(
            state="ready", current_version=atual, latest_version=ultima
        )

    async def adotar(self, outro: StoreRuntime) -> None:
        """Assume o estado de `outro`, preservando a IDENTIDADE deste objeto.

        Existe porque conectar um banco pela tela precisa mudar o que TODAS as
        rotas veem, e elas capturam o runtime em closure no boot. Trocar
        `app.state.store_runtime` mudaria so a tela de Armazenamento: Conversas e
        Ativos continuariam lendo o objeto antigo e servindo do disco enquanto
        `/api/store` afirma `ready`. Seriam duas verdades — a mesma split-brain
        do `DB-BACK-002`, agora causada pela interface.

        Ha um objeto so, e ele nunca e substituido.

        `vars().update()` em vez de lista de campos a mao: campo novo em
        `StoreRuntime` viaja junto, e a lista envelheceria em silencio deixando
        metade do estado velho. Isto vive AQUI, no modulo dono dos atributos —
        fazer o mesmo de fora seria mexer em privado alheio.
        """
        await self.stop()
        vars(self).update(vars(outro))

        # Neutraliza a sonda. Ela e descartavel, mas ainda segura o MESMO pool
        # que este objeto passou a usar — e um `stop()` nela depois disto
        # fecharia esse pool. O sintoma seria conexao fechada no meio de uma
        # requisicao, longe da causa.
        outro._pool = None
        outro._database = None
        outro._conversations = None
        outro._assets = None

    async def stop(self) -> None:
        await self._descartar_pool()

    async def _descartar_pool(self) -> None:
        # O store memoizado carrega o `Database` dentro dele; deixa-lo vivo
        # depois de fechar o pool entregaria um store que estoura na primeira
        # consulta, em vez de um `None` que a tela sabe desenhar.
        self._conversations = None
        self._assets = None
        self._database = None
        if self._pool is not None:
            try:
                await self._pool.close()
            finally:
                self._pool = None


def _categoria(exc: Exception, settings: StoreSettings) -> str:
    """Excecao crua vira razao sanitizada.

    `DB-SEC-002`. Uma `OperationalError` do Psycopg costuma trazer a conninfo
    inteira no texto — com senha. Este e o unico ponto por onde a mensagem passa
    para estado publicado, entao a filtragem mora aqui e nao em cada chamador.
    """
    texto = str(exc).strip() or exc.__class__.__name__
    if settings.url and settings.url in texto:
        texto = texto.replace(settings.url, "<url>")
    # Ultima linha de defesa: se a senha aparecer por qualquer outro caminho —
    # conninfo remontada, DSN em outro formato — ela nao sai daqui.
    senha = _senha(settings.url)
    if senha:
        texto = texto.replace(senha, "***")
    return " ".join(texto.split())[:300]


def _senha(url: str | None) -> str | None:
    if not url:
        return None
    from urllib.parse import urlsplit

    try:
        return urlsplit(url).password
    except ValueError:
        return None
