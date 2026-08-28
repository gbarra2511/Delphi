"""O store de ativos, contra o CONTRATO e os DOIS backends.

Cada propriedade escrita uma vez, verificada duas. Mesmo mecanismo da suite de
conversas, e pela mesma razao: sem ela, "os dois implementam o mesmo `Protocol`"
seria afirmacao sobre assinaturas e nao sobre comportamento.

Aqui a superficie de divergencia e menor de proposito — os BYTES sao o mesmo
`ArmazemDeBytes` nos dois —, e o que sobra e onde mora o metadado. Foi assim que
o custo dos dois backends ficou contido.
"""

from __future__ import annotations

import pytest

from delphi_app.store.assets.models import AtivoRejeitado
from tests.conftest import COMO_CONFIGURAR, TEST_URL, nome_de_schema
from tests.test_store_imagem import jpeg, png

T0 = "2026-08-26T10:00:00Z"
T1 = "2026-08-26T10:05:00Z"
T2 = "2026-08-26T10:10:00Z"

#: 32 KiB. Era 4096, escolhido quando a fixture de PNG tinha 50 bytes porque
#: era so cabecalho. Com IDAT de verdade um 80x60 passa de 10 KB, e um teto
#: apertado transformaria todo teste de upload num teste de tamanho.
TETO = 32 * 1024


@pytest.fixture(params=["fs", "pg"])
async def store(request, tmp_path):
    """O mesmo contrato, nos dois backends.

    `tmp_path` serve aos DOIS: os bytes vivem em disco mesmo com Postgres, entao
    o backend `pg` tambem precisa de uma raiz de ativos. E o §14 em forma de
    fixture.
    """
    if request.param == "fs":
        from delphi_app.store.assets.filesystem import FsAssetStore

        yield FsAssetStore(tmp_path, teto=TETO, relogio=lambda: T0)
        return

    if not TEST_URL:
        pytest.skip(COMO_CONFIGURAR)

    import psycopg

    from delphi_app.store import migrations as mig
    from delphi_app.store.assets.postgres import PgAssetStore
    from delphi_app.store.pool import Database, construir_pool
    from delphi_app.store.settings import StoreSettings

    schema = nome_de_schema(request.node.nodeid)
    async with await psycopg.AsyncConnection.connect(TEST_URL, autocommit=True) as conn:
        await conn.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        await conn.execute(f'CREATE SCHEMA "{schema}"')

    separador = "&" if "?" in TEST_URL else "?"
    url = f"{TEST_URL}{separador}options=-csearch_path%3D{schema}"
    pool = construir_pool(StoreSettings.from_env({"DELPHI_DATABASE_URL": url}))
    await pool.open(wait=True, timeout=5)
    database = Database(pool)
    async with database.connection() as conn:
        _, _, pendentes = await mig.verificar(conn, mig.descobrir())
        await mig.aplicar(conn, pendentes)

    try:
        yield PgAssetStore(database, tmp_path, teto=TETO)
    finally:
        await pool.close()
        async with await psycopg.AsyncConnection.connect(
            TEST_URL, autocommit=True
        ) as conn:
            await conn.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')


# ── guardar e ler ───────────────────────────────────────────────────────────


async def test_guardar_devolve_o_ativo_com_tipo_e_dimensao(store):
    # Dimensao MODESTA de proposito: a fixture agora gera IDAT de verdade, e um
    # PNG 800x600 real passa de 300 KB — estouraria o teto do teste sem que a
    # propriedade afirmada (o eco da dimensao) mudasse em nada.
    ativo = await store.guardar(png(80, 60), source="fachada.png", agora=T0)
    assert ativo.media_type == "image/png"
    assert (ativo.width, ativo.height) == (80, 60)
    assert ativo.bytes == len(png(80, 60))
    assert ativo.source == "fachada.png"
    assert ativo.created_at == T0
    assert len(ativo.sha256) == 64


async def test_o_jpeg_tambem_e_lido(store):
    ativo = await store.guardar(jpeg(320, 240), agora=T0)
    assert ativo.media_type == "image/jpeg"
    assert (ativo.width, ativo.height) == (320, 240)


async def test_os_bytes_voltam_identicos(store):
    dados = png(16, 9)
    ativo = await store.guardar(dados, agora=T0)
    assert await store.ler(ativo.sha256) == dados


async def test_o_caminho_aponta_para_os_bytes(store):
    """`caminho()` e sincrono porque e aritmetica, sem I/O — serve a rota que
    devolve o arquivo direto, sem passar os bytes pela memoria do processo."""
    ativo = await store.guardar(png(), agora=T0)
    assert store.caminho(ativo.sha256).is_file()


# ── idempotencia ────────────────────────────────────────────────────────────


async def test_o_mesmo_arquivo_duas_vezes_produz_um_digest_e_uma_linha(store):
    """`AST-006`. O dedupe e por construcao.

    E a diferenca que decide contra `BYTEA`: la seriam N copias, e saber que sao
    a mesma exigiria comparar os bytes.
    """
    a = await store.guardar(png(10, 10), agora=T0)
    b = await store.guardar(png(10, 10), agora=T1)
    assert a.sha256 == b.sha256
    assert len(await store.listar()) == 1


async def test_reenviar_preserva_a_procedencia_do_primeiro_envio(store):
    """`created_at` e `source` ORIGINAIS.

    Sobrescrever perderia o rastro do primeiro envio — e o rastro e o que serve
    a auditoria. `DO NOTHING`, nao `DO UPDATE`.
    """
    primeiro = await store.guardar(png(10, 10), source="original.png", agora=T0)
    segundo = await store.guardar(png(10, 10), source="outro-nome.png", agora=T2)
    assert segundo.created_at == primeiro.created_at == T0
    assert segundo.source == "original.png"


# ── recusa na entrada ───────────────────────────────────────────────────────


async def test_um_formato_nao_aceito_e_recusado(store):
    """Aceitar formato cuja dimensao nao sabemos ler produziria linha com `width`
    nulo, e a tela desenharia buraco onde deveria haver dado."""
    with pytest.raises(AtivoRejeitado) as erro:
        await store.guardar(b"GIF89a" + b"\x00" * 40, agora=T0)
    assert "image/jpeg" in str(erro.value)


async def test_um_arquivo_truncado_e_recusado(store):
    """Formato certo, cabecalho ilegivel. Gravar com dimensao nula deixaria a
    tela desenhando buraco."""
    with pytest.raises(AtivoRejeitado) as erro:
        await store.guardar(png()[:18], agora=T0)
    assert "truncated" in str(erro.value)


async def test_um_upload_vazio_e_recusado(store):
    with pytest.raises(AtivoRejeitado):
        await store.guardar(b"", agora=T0)


async def test_acima_do_teto_e_recusado_e_a_mensagem_diz_a_variavel(store):
    """`AST-007`. O teto e checado ANTES de decodificar: um arquivo de 500 MB nao
    deve ser lido para descobrirmos que era grande demais."""
    # O tamanho e checado ANTES do tipo, entao carga generica basta — e nao
    # precisa gerar um PNG gigante so para ser recusado.
    with pytest.raises(AtivoRejeitado) as erro:
        await store.guardar(b"\x00" * (TETO + 1), agora=T0)
    assert "DELPHI_ASSET_MAX_BYTES" in str(erro.value)


async def test_recusado_nao_deixa_bytes_no_armazem(store):
    """A recusa acontece antes de gravar. Um ativo recusado que deixasse bytes
    poluiria o inventario com arquivo que nenhuma linha referencia."""
    with pytest.raises(AtivoRejeitado):
        await store.guardar(b"nao e imagem nenhuma", agora=T0)
    assert await store.listar() == []


# ── obter e listar ──────────────────────────────────────────────────────────


async def test_obter_o_que_nao_existe_devolve_none(store):
    assert await store.obter("a" * 64) is None


async def test_um_digest_hostil_e_tratado_como_ausente_na_leitura(store):
    """O digest chega pela URL, entao e entrada externa direta. Na leitura a
    resposta correta e `None`, que a rota traduz para 404."""
    for hostil in ("../../etc/passwd", "abc", "", "A" * 64):
        assert await store.obter(hostil) is None


async def test_a_listagem_e_mais_recente_primeiro(store):
    a = await store.guardar(png(1, 1), agora=T0)
    b = await store.guardar(png(2, 2), agora=T1)
    c = await store.guardar(png(3, 3), agora=T2)
    assert [x.sha256 for x in await store.listar()] == [c.sha256, b.sha256, a.sha256]


async def test_o_limite_e_o_cursor_paginam(store):
    for minuto in range(4):
        await store.guardar(png(minuto + 1, 1), agora=f"2026-08-26T10:0{minuto}:00Z")
    primeira = await store.listar(limite=2)
    assert len(primeira) == 2
    segunda = await store.listar(limite=2, desde=primeira[-1].created_at)
    assert len(segunda) == 2
    assert {a.sha256 for a in primeira}.isdisjoint({a.sha256 for a in segunda})


async def test_ativos_no_mesmo_instante_tem_ordem_deterministica(store):
    """A granularidade e de um segundo, entao empate acontece; o desempate e por
    digest, e nao por precisao de relogio."""
    for lado in range(4):
        await store.guardar(png(lado + 1, 1), agora=T0)
    uma = [a.sha256 for a in await store.listar()]
    assert uma == [a.sha256 for a in await store.listar()]
    assert uma == sorted(uma, reverse=True)


async def test_uma_listagem_vazia_e_lista_vazia(store):
    assert await store.listar() == []


# ── catalogo ────────────────────────────────────────────────────────────────


async def test_o_catalogo_devolve_as_midias_de_um_imovel_em_ordem(store):
    ativo = await store.guardar(png(), agora=T0)
    await store.registrar_midia(
        "im-7", ordem=2, tipo="foto", categoria="cozinha", asset_sha=ativo.sha256
    )
    await store.registrar_midia(
        "im-7", ordem=1, tipo="foto", categoria="fachada", asset_sha=ativo.sha256
    )
    catalogo = await store.catalogo()
    midias = catalogo.midias("im-7")
    assert [m["ordem"] for m in midias] == [1, 2]
    assert [m["categoria"] for m in midias] == ["fachada", "cozinha"]


async def test_um_imovel_sem_midia_devolve_lista_vazia(store):
    """Imovel sem foto e caso normal do dataset. Levantar aqui faria o mock
    estourar no meio de uma geracao, e o modelo receberia erro em vez de a
    ferramenta responder "nao ha midias"."""
    assert (await store.catalogo()).midias("nunca-existiu") == []


async def test_registrar_na_mesma_ordem_substitui(store):
    """A posicao 3 de um imovel pode legitimamente passar a ser outra foto — e e
    exatamente isso que a trilha de auditoria por digest torna verificavel."""
    a = await store.guardar(png(1, 1), agora=T0)
    b = await store.guardar(png(2, 2), agora=T0)
    await store.registrar_midia(
        "im-1", ordem=1, tipo="foto", categoria="fachada", asset_sha=a.sha256
    )
    await store.registrar_midia(
        "im-1", ordem=1, tipo="foto", categoria="fachada", asset_sha=b.sha256
    )
    midias = (await store.catalogo()).midias("im-1")
    assert len(midias) == 1
    assert midias[0]["asset_sha"] == b.sha256


async def test_ordem_zero_e_recusada(store):
    """1-based. Ordem zero produziria `O: 0` no formato de fio, que os modelos
    nunca viram no fine-tune."""
    ativo = await store.guardar(png(), agora=T0)
    with pytest.raises(ValueError):
        await store.registrar_midia(
            "im-1", ordem=0, tipo="foto", categoria="x", asset_sha=ativo.sha256
        )


async def test_registrar_midia_com_digest_invalido_e_recusado(store):
    """Registrar apontando para um "sha" que nao e sha deixaria o catalogo
    mentindo, e o erro so apareceria quando a tela pedisse a imagem."""
    with pytest.raises(ValueError):
        await store.registrar_midia(
            "im-1", ordem=1, tipo="foto", categoria="x", asset_sha="../fora"
        )


async def test_os_digests_do_snapshot_saem_ordenados_e_sem_repeticao(store):
    """E o que o manifesto da rodada registra: os ativos que aquela medicao podia
    ter mostrado."""
    a = await store.guardar(png(1, 1), agora=T0)
    b = await store.guardar(png(2, 2), agora=T0)
    await store.registrar_midia(
        "im-1", ordem=1, tipo="foto", categoria="x", asset_sha=a.sha256
    )
    await store.registrar_midia(
        "im-1", ordem=2, tipo="foto", categoria="y", asset_sha=b.sha256
    )
    # O mesmo ativo em dois imoveis nao pode aparecer duas vezes.
    await store.registrar_midia(
        "im-2", ordem=1, tipo="foto", categoria="z", asset_sha=a.sha256
    )
    digests = (await store.catalogo()).digests()
    assert digests == sorted({a.sha256, b.sha256})


async def test_o_snapshot_nao_muda_depois_de_tirado(store):
    """A razao de ser snapshot em vez de leitura ao vivo.

    Uma rodada fixa UMA visao do catalogo. Se alguem subir foto durante a
    bateria, a medicao continua contra o catalogo com que comecou — ler ao vivo
    tornaria a rodada irreproduzivel por construcao, que contradiz a unica coisa
    que o Delphi existe para garantir.
    """
    a = await store.guardar(png(1, 1), agora=T0)
    await store.registrar_midia(
        "im-1", ordem=1, tipo="foto", categoria="x", asset_sha=a.sha256
    )
    snapshot = await store.catalogo()

    b = await store.guardar(png(2, 2), agora=T1)
    await store.registrar_midia(
        "im-1", ordem=2, tipo="foto", categoria="y", asset_sha=b.sha256
    )

    assert len(snapshot.midias("im-1")) == 1
    assert len((await store.catalogo()).midias("im-1")) == 2
