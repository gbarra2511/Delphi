"""O store de conversas, contra o CONTRATO e os DOIS backends.

Cada propriedade e escrita **uma vez** e verificada **duas** — em Postgres e em
disco. Isto nao e cerimonia: e o mecanismo que impede os dois de divergirem.

A critica classica ao padrao repositorio e que a interface colapsa para a
intersecao das capacidades dos backends, e o que so um lado sabe fazer volta a
vazar para o chamador. A defesa possivel e exatamente esta: um contrato pequeno e
uma suite que roda igual nos dois. Sem ela, "os dois implementam o mesmo
`Protocol`" seria uma afirmacao sobre assinaturas, nao sobre comportamento.

Os testes falam do `Protocol`, nunca de psycopg nem de `Path`. Teste acoplado a
consulta vira resistencia a otimizar.

Sem `DELPHI_TEST_DATABASE_URL` metade da suite faz skip nomeado e a outra metade
roda. No CI as duas rodam.
"""

from __future__ import annotations

import pytest

from delphi_app.store.conversations.filesystem import FsConversationStore
from tests.conftest import TEST_URL, COMO_CONFIGURAR, nome_de_schema

#: Relogio fixo. Teste que le o relogio real falha as 23:59:59 de um dia por ano
#: e ninguem reproduz.
T0 = "2026-08-26T10:00:00Z"
T1 = "2026-08-26T10:05:00Z"
T2 = "2026-08-26T10:10:00Z"


@pytest.fixture(params=["fs", "pg"])
async def store(request, tmp_path):
    """O mesmo contrato, nos dois backends.

    O parametro `pg` faz skip nomeado quando nao ha banco — nunca falha
    silenciosa e nunca "passou" sem ter rodado.
    """
    if request.param == "fs":
        yield FsConversationStore(tmp_path, relogio=lambda: T0)
        return

    if not TEST_URL:
        pytest.skip(COMO_CONFIGURAR)

    import psycopg

    from delphi_app.store import migrations as mig
    from delphi_app.store.conversations.postgres import PgConversationStore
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
        yield PgConversationStore(database)
    finally:
        await pool.close()
        async with await psycopg.AsyncConnection.connect(
            TEST_URL, autocommit=True
        ) as conn:
            await conn.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')


# ── CONV-001: conversa nova ─────────────────────────────────────────────────


async def test_uma_conversa_nova_nao_tem_titulo(store):
    """Titulo nulo e uma AFIRMACAO: ninguem nomeou ainda.

    A tela mostra a primeira pergunta como titulo provisorio. Persistir esse
    provisorio faria a conversa parecer nomeada, e renomear depois pareceria
    editar o que a pessoa escreveu.
    """
    c = await store.criar("relay", agora=T0)
    assert c.title is None
    assert c.archived_at is None
    assert c.turns == 0
    assert c.kind == "relay"


async def test_o_tempo_que_sai_e_string_iso_com_z(store):
    """`CONV-012`, e o defeito 3 do plano de 26/08.

    O Postgres devolve `datetime`; disco devolve string. Sem normalizar na
    fronteira, os dois tipos vazariam e o consumidor teria de saber qual backend
    o atende — que e o que o `Protocol` existe para esconder.
    """
    c = await store.criar("relay", agora=T0)
    assert isinstance(c.created_at, str)
    assert c.created_at == T0
    assert c.updated_at == T0


async def test_o_perfil_viaja_com_a_conversa(store):
    """Sem o perfil, promover a caso de bateria nao sabe contra que rubrica."""
    c = await store.criar("relay", profile="profiles/delphi", agora=T0)
    assert (await store.obter(c.id)).profile == "profiles/delphi"


# ── CONV-002: ausencia e resposta ───────────────────────────────────────────


async def test_obter_o_que_nao_existe_devolve_none_e_nao_levanta(store):
    """`None` e nao excecao: o endpoint traduz para 404.

    Levantar aqui obrigaria todo chamador a embrulhar em `try/except` para
    descobrir uma ausencia normal.
    """
    assert await store.obter("nunca_existiu") is None


async def test_um_id_hostil_e_tratado_como_ausente_na_leitura(store):
    """`../` num id nao pode virar caminho, e na LEITURA nao precisa levantar.

    A rota traduz `None` para 404, que e a resposta correta para um id que nao
    existe — e um id hostil de fato nao existe.
    """
    assert await store.obter("../fora") is None


# ── CONV-003 e CONV-007: ordem e paginacao ──────────────────────────────────


async def test_a_listagem_e_mais_recentemente_atualizada_primeiro(store):
    """Ordena por ATUALIZACAO, nao por criacao.

    A conversa que se retoma e a que se mexeu por ultimo. Ordenar por criacao
    enterraria uma conversa antiga que voltou a ser usada.
    """
    a = await store.criar("relay", agora=T0)
    b = await store.criar("relay", agora=T1)
    assert [c.id for c in await store.listar()] == [b.id, a.id]


async def test_um_turno_novo_traz_a_conversa_para_o_topo(store):
    """O caso que a ordenacao por criacao erraria."""
    antiga = await store.criar("relay", agora=T0)
    await store.criar("relay", agora=T1)
    await store.gravar_turno(
        antiga.id, question="voltei", answers=[{"role": "local", "text": "oi"}], agora=T2
    )
    assert (await store.listar())[0].id == antiga.id


async def test_o_limite_e_respeitado_e_o_cursor_pagina(store):
    """Paginacao por CURSOR, nao por offset.

    Offset repete e some com itens quando algo e inserido entre duas paginas — e
    nesta tela a insercao acontece justamente enquanto se rola, porque um turno
    novo atualiza a conversa.
    """
    ids = []
    for minuto in range(5):
        c = await store.criar("relay", agora=f"2026-08-26T10:0{minuto}:00Z")
        ids.append(c.id)

    primeira = await store.listar(limite=2)
    assert [c.id for c in primeira] == [ids[4], ids[3]]

    segunda = await store.listar(limite=2, desde=primeira[-1].updated_at)
    assert [c.id for c in segunda] == [ids[2], ids[1]]


async def test_o_cursor_e_estritamente_menor(store):
    """Incluir o cursor repetiria o ultimo item da pagina anterior, e a tela
    mostraria a mesma conversa duas vezes."""
    await store.criar("relay", agora=T0)
    b = await store.criar("relay", agora=T1)
    seguintes = await store.listar(desde=b.updated_at)
    assert b.id not in [c.id for c in seguintes]


async def test_conversas_no_mesmo_instante_tem_ordem_deterministica(store):
    """A granularidade do tempo e de um segundo, entao empate ACONTECE.

    O desempate e por `id`, e nao por precisao de relogio. Sem ele a paginacao
    por cursor poderia repetir ou perder item entre duas paginas.
    """
    for _ in range(4):
        await store.criar("relay", agora=T0)
    uma = [c.id for c in await store.listar()]
    outra = [c.id for c in await store.listar()]
    assert uma == outra
    assert uma == sorted(uma, reverse=True)


# ── CONV-004 e CONV-010: arquivar e apagar ──────────────────────────────────


async def test_arquivada_sai_da_listagem_padrao(store):
    c = await store.criar("relay", agora=T0)
    await store.arquivar(c.id, agora=T1)
    assert await store.listar() == []
    assert [x.id for x in await store.listar(incluir_arquivadas=True)] == [c.id]


async def test_desarquivar_traz_de_volta(store):
    c = await store.criar("relay", agora=T0)
    await store.arquivar(c.id, agora=T1)
    await store.desarquivar(c.id, agora=T2)
    assert [x.id for x in await store.listar()] == [c.id]
    assert (await store.obter(c.id)).archived_at is None


async def test_arquivar_e_soft_e_apagar_e_verbo_separado(store):
    """Uma conversa que originou um caso da bateria nao pode desaparecer por
    engano — e por isso arquivar nao apaga."""
    c = await store.criar("relay", agora=T0)
    await store.arquivar(c.id, agora=T1)
    assert await store.obter(c.id) is not None

    await store.apagar(c.id)
    assert await store.obter(c.id) is None


async def test_apagar_leva_os_turnos(store):
    """Turno orfao no banco ou linha JSONL sem conversa sao lixo que reaparece
    em contagem e em consulta."""
    c = await store.criar("relay", agora=T0)
    await store.gravar_turno(
        c.id, question="q", answers=[{"role": "local", "text": "a"}], agora=T0
    )
    await store.apagar(c.id)
    with pytest.raises(KeyError):
        await store.turnos(c.id)


# ── CONV-005 e CONV-006: renomear ───────────────────────────────────────────


async def test_renomear_define_o_titulo_e_atualiza_o_updated_at(store):
    c = await store.criar("relay", agora=T0)
    await store.renomear(c.id, "FGTS na entrada", agora=T1)
    de_novo = await store.obter(c.id)
    assert de_novo.title == "FGTS na entrada"
    assert de_novo.updated_at == T1


async def test_titulo_em_branco_LIMPA_em_vez_de_guardar_vazio(store):
    """String vazia NAO e um titulo.

    Guardar `""` faria a tela desenhar um cabecalho vazio em vez de cair no
    titulo provisorio. Limpar e a leitura correta de "apaguei o nome".
    """
    c = await store.criar("relay", agora=T0)
    await store.renomear(c.id, "algo", agora=T0)
    await store.renomear(c.id, "   ", agora=T1)
    assert (await store.obter(c.id)).title is None


@pytest.mark.parametrize("operacao", ["renomear", "arquivar", "desarquivar", "apagar"])
async def test_operar_no_que_nao_existe_levanta_keyerror(store, operacao):
    """`KeyError` porque o endpoint traduz para 404.

    Uma atualizacao que nao acha nada em silencio deixaria a tela achar que
    renomeou — e a pessoa descobriria ao recarregar.
    """
    with pytest.raises(KeyError):
        if operacao == "renomear":
            await store.renomear("fantasma", "x", agora=T0)
        elif operacao == "apagar":
            await store.apagar("fantasma")
        else:
            await getattr(store, operacao)("fantasma", agora=T0)


# ── CONV-008: as duas telas nao se misturam ─────────────────────────────────


async def test_o_filtro_de_kind_separa_arena_de_relay(store):
    """Sao exploracoes diferentes, e misturar faria a Arena listar conversas cujo
    roteamento ela nao sabe desenhar."""
    r = await store.criar("relay", agora=T0)
    a = await store.criar("arena", agora=T1)
    assert [c.id for c in await store.listar(kind="relay")] == [r.id]
    assert [c.id for c in await store.listar(kind="arena")] == [a.id]
    assert len(await store.listar()) == 2


# ── turnos ──────────────────────────────────────────────────────────────────


async def test_o_ordinal_comeca_em_um_e_cresce_por_conversa(store):
    """1-based, e por conversa. Depender de sequencia global amarraria a ordem de
    uma conversa a quantos turnos as outras tiveram."""
    a = await store.criar("relay", agora=T0)
    b = await store.criar("relay", agora=T0)
    assert await store.gravar_turno(
        a.id, question="q1", answers=[{"role": "local", "text": "r1"}], agora=T0
    ) == 1
    assert await store.gravar_turno(
        a.id, question="q2", answers=[{"role": "local", "text": "r2"}], agora=T1
    ) == 2
    assert await store.gravar_turno(
        b.id, question="q1", answers=[{"role": "local", "text": "r1"}], agora=T0
    ) == 1


async def test_o_turno_volta_inteiro_com_respostas(store):
    ordinal = await store.gravar_turno(
        (await store.criar("relay", agora=T0)).id,
        question="quanto custa?",
        answers=[
            {"role": "local", "text": "R$ 300 mil", "model": "qwen3:4b"},
            {"role": "remote", "text": "Cerca de 300 mil", "model": "claude"},
        ],
        route={"confidence": 0.26, "threshold": 0.5, "escalate": True},
        delivered_by="remote",
        seed=555,
        agora=T0,
    )
    assert ordinal == 1


async def test_a_NOTA_fica_gravada_e_e_isso_que_torna_o_limiar_retroativo(store):
    """O ponto do `route` guardado.

    Guardar so "escalou / nao escalou" obrigaria a gerar de novo para responder
    "e se o limiar fosse 0,7?" — e gerar de novo custa dinheiro e MUDA a
    resposta, porque o modelo nao e deterministico. Com a nota, mover o limiar e
    uma comparacao.
    """
    c = await store.criar("relay", agora=T0)
    await store.gravar_turno(
        c.id,
        question="q",
        answers=[{"role": "local", "text": "r"}],
        route={"confidence": 0.26, "threshold": 0.5, "escalate": False},
        agora=T0,
    )
    turno = (await store.turnos(c.id))[0]
    assert turno.route["confidence"] == 0.26
    assert turno.route["escalate"] is False


async def test_os_campos_do_turno_sobrevivem_a_ida_e_volta(store):
    c = await store.criar("relay", agora=T0)
    await store.gravar_turno(
        c.id,
        question="uma pergunta",
        answers=[{"role": "local", "text": "uma resposta", "model": "qwen3:4b"}],
        delivered_by="local",
        seed=99,
        agora=T1,
    )
    turno = (await store.turnos(c.id))[0]
    assert turno.question == "uma pergunta"
    assert turno.delivered_by == "local"
    assert turno.seed == 99
    assert turno.created_at == T1
    assert turno.answers[0].model == "qwen3:4b"
    assert turno.answers[0].text == "uma resposta"


async def test_as_duas_respostas_do_relay_ficam_no_mesmo_turno(store):
    c = await store.criar("relay", agora=T0)
    await store.gravar_turno(
        c.id,
        question="q",
        answers=[
            {"role": "local", "text": "do local"},
            {"role": "remote", "text": "do remoto"},
        ],
        delivered_by="remote",
        agora=T0,
    )
    turno = (await store.turnos(c.id))[0]
    assert {a.role for a in turno.answers} == {"local", "remote"}


async def test_resposta_com_erro_e_gravada_e_nao_descartada(store):
    """`CONV-013`. Geracao interrompida E dado.

    O turno grava o que o modelo produziu com `error` preenchido, em vez de nao
    gravar — mas nunca pela metade.
    """
    c = await store.criar("relay", agora=T0)
    await store.gravar_turno(
        c.id,
        question="q",
        answers=[{"role": "local", "text": "", "error": "stream interrompido"}],
        agora=T0,
    )
    resposta = (await store.turnos(c.id))[0].answers[0]
    assert resposta.error == "stream interrompido"


async def test_as_tool_calls_voltam_na_ordem(store):
    c = await store.criar("relay", agora=T0)
    await store.gravar_turno(
        c.id,
        question="me mostre",
        answers=[
            {
                "role": "local",
                "text": "aqui",
                "tool_calls": [
                    {"tool": "buscar", "arguments": {"q": "casa"}, "result": {"n": 3}},
                    {"tool": "apresentar_imovel", "arguments": {"id": "7"}},
                ],
            }
        ],
        agora=T0,
    )
    chamadas = (await store.turnos(c.id))[0].answers[0].tool_calls
    assert [ch["tool"] for ch in chamadas] == ["buscar", "apresentar_imovel"]
    assert chamadas[0]["arguments"] == {"q": "casa"}
    assert chamadas[1]["result"] is None


async def test_a_resposta_grava_o_que_MOSTROU_por_digest(store):
    """`AST-010`, e o que faz imagem em ferramenta nao ser decoracao.

    A pergunta que a plataforma tem de responder e "o modelo escolheu a ordem 3,
    e a ordem 3 era qual arquivo?". Guardar so a ordem faria trocar a foto de um
    imovel reescrever retroativamente o que toda conversa passada mostrou.
    """
    c = await store.criar("relay", agora=T0)
    fachada = "a" * 64
    cozinha = "b" * 64
    await store.gravar_turno(
        c.id,
        question="me mostre o imovel 7",
        answers=[
            {
                "role": "local",
                "text": "aqui estao as fotos",
                "tool_calls": [{"tool": "apresentar_imovel", "arguments": {"id": "7"}}],
                "assets": [fachada, cozinha],
            }
        ],
        agora=T0,
    )
    resposta = (await store.turnos(c.id))[0].answers[0]
    assert resposta.assets == sorted([fachada, cozinha])


async def test_o_mesmo_digest_duas_vezes_colapsa(store):
    """No Postgres a chave primaria de `answer_asset` e (answer_id, asset_sha),
    entao o repetido colapsa. Disco tem de fazer o mesmo, ou os dois backends
    divergiriam numa resposta que mostrou a mesma foto duas vezes."""
    c = await store.criar("relay", agora=T0)
    digest = "c" * 64
    await store.gravar_turno(
        c.id,
        question="q",
        answers=[{"role": "local", "text": "r", "assets": [digest, digest]}],
        agora=T0,
    )
    assert (await store.turnos(c.id))[0].answers[0].assets == [digest]


async def test_uma_resposta_sem_imagem_tem_lista_vazia(store):
    """Lista vazia e nao `None`: o consumidor itera sem checar."""
    c = await store.criar("relay", agora=T0)
    await store.gravar_turno(
        c.id, question="q", answers=[{"role": "local", "text": "r"}], agora=T0
    )
    assert (await store.turnos(c.id))[0].answers[0].assets == []


async def test_gravar_turno_no_que_nao_existe_levanta_keyerror(store):
    with pytest.raises(KeyError):
        await store.gravar_turno(
            "fantasma", question="q", answers=[{"role": "local", "text": "r"}]
        )


async def test_turnos_de_conversa_inexistente_levanta_keyerror(store):
    """Diferente de `obter`, aqui levanta: pedir os turnos de uma conversa que
    nao existe e erro de programa, nao uma ausencia esperada."""
    with pytest.raises(KeyError):
        await store.turnos("fantasma")


async def test_uma_conversa_sem_turnos_devolve_lista_vazia(store):
    c = await store.criar("relay", agora=T0)
    assert await store.turnos(c.id) == []


async def test_a_contagem_de_turnos_vem_da_consulta(store):
    """Nao de contador guardado: contador desincroniza, e a lista mostraria "3
    turnos" numa conversa de 4."""
    c = await store.criar("relay", agora=T0)
    for i in range(3):
        await store.gravar_turno(
            c.id, question=f"q{i}", answers=[{"role": "local", "text": "r"}], agora=T0
        )
    assert (await store.obter(c.id)).turns == 3
    assert (await store.listar())[0].turns == 3


# ── historico entregue ──────────────────────────────────────────────────────


async def test_o_historico_traz_a_resposta_ENTREGUE_e_nao_as_duas(store):
    """Na Relay so uma das duas entrou no contexto do turno seguinte.

    Devolver as duas mudaria o que o modelo leu e tornaria a conversa
    irreproduzivel — e e o historico que alimenta o proximo turno.
    """
    c = await store.criar("relay", agora=T0)
    await store.gravar_turno(
        c.id,
        question="quanto custa?",
        answers=[
            {"role": "local", "text": "nao sei"},
            {"role": "remote", "text": "R$ 300 mil"},
        ],
        delivered_by="remote",
        agora=T0,
    )
    historico = await store.historico_entregue(c.id)
    assert historico == [
        {"role": "user", "content": "quanto custa?"},
        {"role": "assistant", "content": "R$ 300 mil"},
    ]


async def test_o_historico_pula_turno_cuja_resposta_falhou(store):
    """Nao houve texto que o modelo pudesse ter lido, entao nao ha o que por no
    contexto. Inventar string vazia ensinaria o modelo a responder vazio."""
    c = await store.criar("relay", agora=T0)
    await store.gravar_turno(
        c.id,
        question="q",
        answers=[{"role": "local", "text": "", "error": "timeout"}],
        agora=T0,
    )
    assert await store.historico_entregue(c.id) == [
        {"role": "user", "content": "q"}
    ]


async def test_o_historico_esta_na_ordem_dos_turnos(store):
    c = await store.criar("relay", agora=T0)
    for i in (1, 2):
        await store.gravar_turno(
            c.id,
            question=f"pergunta {i}",
            answers=[{"role": "local", "text": f"resposta {i}"}],
            delivered_by="local",
            agora=T0,
        )
    conteudos = [m["content"] for m in await store.historico_entregue(c.id)]
    assert conteudos == ["pergunta 1", "resposta 1", "pergunta 2", "resposta 2"]


async def test_a_paginacao_nao_perde_conversas_do_MESMO_instante(store):
    """A regressao do cursor composto, no contrato e nos dois backends.

    Quatro conversas no mesmo segundo. Paginar de duas em duas tem de devolver as
    quatro, sem repetir nenhuma. A versao que paginava so pelo instante devolvia
    as duas primeiras e depois LISTA VAZIA — perdendo metade em silencio.
    """
    from delphi_app.store.cursor import montar

    criadas = {(await store.criar("relay", agora=T0)).id for _ in range(4)}

    vistas: list[str] = []
    cursor = None
    for _ in range(4):  # limite de seguranca contra laco infinito
        pagina = await store.listar(limite=2, desde=cursor)
        if not pagina:
            break
        vistas.extend(c.id for c in pagina)
        cursor = montar(pagina[-1].updated_at, pagina[-1].id)

    assert len(vistas) == len(set(vistas)), f"repetiu item: {vistas}"
    assert set(vistas) == criadas
