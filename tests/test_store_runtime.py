"""O runtime do armazenamento, na parte que nao precisa de banco.

Duas propriedades vivem aqui, e as duas sao sobre o que acontece QUANDO NAO HA
BANCO — que e o caminho da maioria de quem clona o projeto.

A primeira e `DB-LIFE-001`: sem `DELPHI_DATABASE_URL`, o modo e disco, o estado
e `filesystem`, e nada falha. `filesystem` nao e degradacao.

A segunda e `DB-SEC-002`: excecao crua do Psycopg costuma trazer a conninfo
inteira no texto, com senha. A conversao em razao sanitizada mora num ponto so,
e este arquivo prova que a senha nao passa por ele.
"""

from __future__ import annotations

import sys

import pytest

from delphi_app.store.runtime import PISO_DE_VERSAO, StoreRuntime, _categoria
from delphi_app.store.settings import StoreSettings
from delphi_app.store.status import StoreStatus


# ── DB-LIFE-001 e DB-BACK-001: sem URL, disco, e nada falha ─────────────────


async def test_sem_url_o_estado_e_filesystem_e_nada_levanta():
    runtime = StoreRuntime(StoreSettings.from_env({}))
    status = await runtime.start()
    assert status.state == "filesystem"
    assert status.reason is None
    assert runtime.status.state == "filesystem"


async def test_filesystem_nao_reporta_versao_de_schema():
    """Disco nao tem schema, e `None` afirma isso.

    Devolver `0` sugeriria "banco vazio, migrations pendentes" e mandaria a
    pessoa procurar um `delphi db migrate` que nao tem o que fazer.
    """
    runtime = StoreRuntime(StoreSettings.from_env({}))
    status = await runtime.start()
    assert status.current_version is None
    assert status.latest_version is None


async def test_parar_sem_ter_aberto_pool_nao_levanta():
    """`stop()` roda no `lifespan` mesmo quando o startup escolheu disco."""
    runtime = StoreRuntime(StoreSettings.from_env({}))
    await runtime.start()
    await runtime.stop()


async def test_o_modo_disco_nao_carrega_psycopg():
    """O import de `psycopg` e tardio de proposito.

    Quem clona o projeto e roda sem banco nao deveria pagar o custo — nem
    depender de o pacote estar instalado. Este teste falha no dia em que alguem
    move o import para o topo de `pool.py` ou `runtime.py`.
    """
    for modulo in ("psycopg", "psycopg_pool"):
        sys.modules.pop(modulo, None)

    runtime = StoreRuntime(StoreSettings.from_env({}))
    await runtime.start()

    assert "psycopg" not in sys.modules
    assert "psycopg_pool" not in sys.modules


async def test_database_e_None_no_modo_disco():
    """Nesse modo nao ha pool. Quem pergunta deve estar pedindo o `Protocol`."""
    runtime = StoreRuntime(StoreSettings.from_env({}))
    await runtime.start()
    assert runtime.database() is None


async def test_o_modo_disco_ENTREGA_store_de_conversas(tmp_path):
    """`DB-BACK-001` de novo, agora onde ele importa.

    `filesystem` nao e degradacao: a capability funciona, e `conversations()`
    devolve um store utilizavel. Devolver `None` aqui obrigaria a Arena a exigir
    Docker.
    """
    runtime = StoreRuntime(
        StoreSettings.from_env({"DELPHI_CONVERSATIONS_DIR": str(tmp_path)})
    )
    await runtime.start()
    store = runtime.conversations()
    assert store is not None

    c = await store.criar("relay")
    assert (await store.obter(c.id)).id == c.id


async def test_o_store_e_o_mesmo_objeto_entre_chamadas(tmp_path):
    """Memoizado: um store novo por chamada nao quebraria nada hoje, mas jogaria
    fora qualquer estado que uma implementacao futura queira manter."""
    runtime = StoreRuntime(
        StoreSettings.from_env({"DELPHI_CONVERSATIONS_DIR": str(tmp_path)})
    )
    await runtime.start()
    assert runtime.conversations() is runtime.conversations()


async def test_o_modo_disco_ENTREGA_store_de_ativos(tmp_path):
    from tests.test_store_imagem import png

    runtime = StoreRuntime(
        StoreSettings.from_env({"DELPHI_ASSETS_DIR": str(tmp_path / "assets")})
    )
    await runtime.start()
    store = runtime.assets()
    assert store is not None

    ativo = await store.guardar(png(12, 8), source="teste.png")
    assert (ativo.width, ativo.height) == (12, 8)
    assert await store.ler(ativo.sha256) == png(12, 8)


async def test_o_teto_do_upload_chega_ao_store_de_ativos(tmp_path):
    """A configuracao tem de atravessar. Um teto que ficasse no `StoreSettings` e
    nunca chegasse ao store deixaria o limite sem efeito — e o sintoma seria um
    upload de 2 GB aceito em silencio."""
    from delphi_app.store.assets.models import AtivoRejeitado
    from tests.test_store_imagem import png

    runtime = StoreRuntime(
        StoreSettings.from_env(
            {
                "DELPHI_ASSETS_DIR": str(tmp_path / "assets"),
                "DELPHI_ASSET_MAX_BYTES": "10",
            }
        )
    )
    await runtime.start()
    with pytest.raises(AtivoRejeitado):
        await runtime.assets().guardar(png(100, 100))


async def test_estado_quebrado_nao_entrega_store():
    """Nos tres estados de falha a capability fica indisponivel, e nao cai para
    disco — `DB-BACK-002`. Entregar o store em disco aqui seria a split-brain
    que a spec inteira evita."""
    runtime = StoreRuntime(StoreSettings.from_env({}))
    await runtime.start()
    runtime._status = StoreStatus(state="unavailable", reason="banco fora")
    assert runtime.conversations() is None
    assert runtime.assets() is None


# ── DB-SEC-002: a razao publicada nao carrega credencial ────────────────────


def test_a_razao_nao_carrega_a_url_inteira():
    """`OperationalError` do Psycopg embute a conninfo no texto."""
    settings = StoreSettings.from_env(
        {"DELPHI_DATABASE_URL": "postgresql://gustavo:s3cr3t@db:5432/delphi"}
    )
    exc = Exception(
        'connection failed: "postgresql://gustavo:s3cr3t@db:5432/delphi" refused'
    )
    razao = _categoria(exc, settings)
    assert "s3cr3t" not in razao
    assert "postgresql://gustavo:s3cr3t@db:5432/delphi" not in razao


def test_a_senha_e_removida_mesmo_quando_a_url_vem_remontada():
    """A ultima linha de defesa.

    O Psycopg as vezes reporta a conninfo em formato `key=value` em vez da URL
    original — e ai o `replace` da URL inteira nao pega nada. Substituir a senha
    isolada cobre esse caminho.
    """
    settings = StoreSettings.from_env(
        {"DELPHI_DATABASE_URL": "postgresql://gustavo:s3cr3t@db:5432/delphi"}
    )
    exc = Exception("connection failed: host=db user=gustavo password=s3cr3t")
    assert "s3cr3t" not in _categoria(exc, settings)


def test_uma_excecao_sem_texto_ainda_produz_razao_util():
    """`str(exc)` vazio e comum em erro de socket.

    Razao vazia deixaria a tela dizendo "indisponivel" sem nada acionavel; o
    nome da classe ja diz mais que nada.
    """
    settings = StoreSettings.from_env({"DELPHI_DATABASE_URL": "postgresql://h/d"})
    assert _categoria(TimeoutError(), settings) == "TimeoutError"


def test_a_razao_e_truncada_e_de_uma_linha_so():
    """Traceback de banco vem com varias linhas e hint gigante.

    A razao vai para JSON de health e para a tela; multilinha de 4 KB quebraria
    o layout e nao acrescentaria nada acionavel.
    """
    settings = StoreSettings.from_env({"DELPHI_DATABASE_URL": "postgresql://h/d"})
    razao = _categoria(Exception("linha um\nlinha dois\n" + "x" * 500), settings)
    assert "\n" not in razao
    assert len(razao) <= 300


def test_sem_url_configurada_a_sanitizacao_ainda_funciona():
    """Chamado com settings de disco, nao deve estourar em `None`."""
    assert _categoria(Exception("algo"), StoreSettings.from_env({})) == "algo"


# ── o piso de versao ────────────────────────────────────────────────────────


def test_o_piso_de_versao_e_catorze():
    """O criterio e COMPATIBILIDADE DE SCHEMA, nao suporte upstream.

    O recurso mais novo em uso e `GENERATED ALWAYS AS IDENTITY`, de 2017 (PG
    10). Subir o piso barraria sem motivo tecnico quem usa um Postgres de
    laboratorio que nao administra — e este projeto e aberto.
    """
    assert PISO_DE_VERSAO == 14


# ── o status que vai para /api/health ───────────────────────────────────────


def test_o_health_nao_expoe_host_usuario_nem_banco():
    """`SUP-001` e a distincao das duas superficies.

    `/api/health` e diagnostico de leitura ampla: estado e versoes, nada de
    endereco. Quem precisa saber QUAL banco esta ligado e o operador, e ele le
    `/api/store`.
    """
    bloco = StoreStatus(
        state="unavailable", reason="connection refused"
    ).para_health()
    assert set(bloco) == {"state", "reason", "current_version", "latest_version"}


def test_os_dois_estados_que_servem():
    """`filesystem` e `ready` entregam store; o resto e indisponibilidade."""
    assert StoreStatus(state="filesystem").serve is True
    assert StoreStatus(state="ready").serve is True
    for quebrado in ("unavailable", "migration_failed", "incompatible_schema"):
        assert StoreStatus(state=quebrado).serve is False
    for transitorio in ("connecting", "migrating"):
        assert StoreStatus(state=transitorio).serve is False
