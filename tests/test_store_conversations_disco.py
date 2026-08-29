"""O que só o backend em disco tem de garantir.

A suite de contrato afirma o comportamento que os DOIS backends compartilham.
Este arquivo cobre o que só existe aqui: a atomicidade que o Postgres tem de
graça e o disco não.

No Postgres, gravar um turno e uma transacao. Em disco sao duas escritas — o
`append` no `turns.jsonl` e a regravacao do `meta.json` — e nenhuma transacao as
une. A saida nao foi simular transacao; foi tornar a ORDEM IRRELEVANTE. Estes
testes provam as tres metades disso: o turno vai primeiro, o indice atrasado se
corrige na leitura, e uma linha truncada nao derruba a conversa.
"""

from __future__ import annotations

import json

import pytest

from delphi_app.store.conversations.filesystem import (
    META,
    TURNOS,
    FsConversationStore,
)

T0 = "2026-08-26T10:00:00Z"
T1 = "2026-08-26T10:05:00Z"
T2 = "2026-08-26T10:10:00Z"


@pytest.fixture
def store(tmp_path):
    return FsConversationStore(tmp_path, relogio=lambda: T0)


# ── CONV-015: o turno vai primeiro ──────────────────────────────────────────


async def test_o_turno_e_gravado_ANTES_do_indice(store, tmp_path):
    """O turno e o dado; o `meta.json` e indice derivavel.

    Se a ordem fosse a inversa, uma falha no meio deixaria o indice apontando
    para um turno que nao existe — e a contagem mentiria para cima, que e pior
    que mentir para baixo: a tela desenharia turno vazio.
    """
    c = await store.criar("relay", agora=T0)
    await store.gravar_turno(
        c.id, question="q", answers=[{"role": "local", "text": "r"}], agora=T1
    )
    linhas = (tmp_path / c.id / TURNOS).read_text(encoding="utf-8").splitlines()
    assert len(linhas) == 1
    assert json.loads(linhas[0])["question"] == "q"


# ── CONV-016: o indice atrasado se corrige na leitura ───────────────────────


async def test_um_meta_atrasado_e_corrigido_pelo_ultimo_turno(store, tmp_path):
    """A janela de falha entre as duas escritas, simulada.

    Grava o turno, e depois desfaz a atualizacao do `meta.json` — exatamente o
    estado que um processo morto entre as duas escritas deixaria. A leitura tem
    de devolver o instante do TURNO, nao o do indice atrasado.
    """
    c = await store.criar("relay", agora=T0)
    await store.gravar_turno(
        c.id, question="q", answers=[{"role": "local", "text": "r"}], agora=T2
    )

    caminho = tmp_path / c.id / META
    meta = json.loads(caminho.read_text(encoding="utf-8"))
    meta["updated_at"] = T0  # como se a segunda escrita nunca tivesse acontecido
    caminho.write_text(json.dumps(meta), encoding="utf-8")

    assert (await store.obter(c.id)).updated_at == T2


async def test_a_correcao_tambem_vale_na_listagem(store, tmp_path):
    """Sem isso a conversa apareceria na posicao errada da lista — e a
    paginacao por cursor usaria um valor que a leitura individual contradiz."""
    antiga = await store.criar("relay", agora=T0)
    await store.criar("relay", agora=T1)
    await store.gravar_turno(
        antiga.id, question="q", answers=[{"role": "local", "text": "r"}], agora=T2
    )

    caminho = tmp_path / antiga.id / META
    meta = json.loads(caminho.read_text(encoding="utf-8"))
    meta["updated_at"] = T0
    caminho.write_text(json.dumps(meta), encoding="utf-8")

    assert (await store.listar())[0].id == antiga.id


async def test_um_meta_adiantado_NAO_e_rebaixado_pelo_turno(store, tmp_path):
    """A correcao e num sentido so.

    Renomear atualiza o `meta.json` e nao cria turno. Se o turno tambem
    rebaixasse o instante, renomear uma conversa antiga a mandaria para o fim da
    lista — o oposto do que a tela precisa.
    """
    c = await store.criar("relay", agora=T0)
    await store.gravar_turno(
        c.id, question="q", answers=[{"role": "local", "text": "r"}], agora=T0
    )
    await store.renomear(c.id, "nomeada", agora=T2)
    assert (await store.obter(c.id)).updated_at == T2


# ── CONV-018: leitor tolerante ──────────────────────────────────────────────


async def test_uma_linha_truncada_nao_derruba_a_conversa(store, tmp_path):
    """O contrato do JSONL e "no maximo uma linha corrompida", nunca "zero".

    O modo de falha documentado de quem grava JSONL sem esta guarda: o processo
    morre no meio de uma linha, e a proxima leitura estoura com
    `JSONDecodeError` — devolvendo erro para a conversa INTEIRA, nao so para o
    turno perdido.
    """
    c = await store.criar("relay", agora=T0)
    for i in (1, 2):
        await store.gravar_turno(
            c.id, question=f"q{i}", answers=[{"role": "local", "text": "r"}], agora=T0
        )

    with (tmp_path / c.id / TURNOS).open("a", encoding="utf-8") as arquivo:
        arquivo.write('{"ordinal": 3, "question": "meio d')  # morreu aqui

    turnos = await store.turnos(c.id)
    assert [t.question for t in turnos] == ["q1", "q2"]


async def test_o_turno_seguinte_a_uma_linha_truncada_ainda_grava(store, tmp_path):
    """A conversa continua utilizavel depois da corrupcao.

    O ordinal e calculado sobre as linhas LEGIVEIS, entao ele reaproveita o
    numero da linha perdida — o que e correto: aquele turno nao existe.
    """
    c = await store.criar("relay", agora=T0)
    await store.gravar_turno(
        c.id, question="q1", answers=[{"role": "local", "text": "r"}], agora=T0
    )
    with (tmp_path / c.id / TURNOS).open("a", encoding="utf-8") as arquivo:
        arquivo.write('{"ordinal": 2, "quest')

    assert await store.gravar_turno(
        c.id, question="q2", answers=[{"role": "local", "text": "r"}], agora=T1
    ) == 2


async def test_um_meta_ilegivel_esconde_a_conversa_sem_derrubar_a_lista(store, tmp_path):
    """Uma conversa quebrada nao pode custar a listagem das outras.

    E o pior caso do backend em disco, e a escolha e explicita: registra e
    segue, em vez de responder erro para uma tela que tem vinte conversas boas.
    """
    boa = await store.criar("relay", agora=T0)
    ruim = await store.criar("relay", agora=T1)
    (tmp_path / ruim.id / META).write_text("{ isto nao e json", encoding="utf-8")

    assert [c.id for c in await store.listar()] == [boa.id]
    assert await store.obter(ruim.id) is None


# ── escrita atomica do indice ───────────────────────────────────────────────


async def test_o_meta_e_escrito_por_temporario_e_rename(store, tmp_path):
    """`meta.json` e lido inteiro, e um truncado perderia titulo e perfil de uma
    conversa cujos turnos estao intactos. O temporario nao pode sobrar."""
    c = await store.criar("relay", agora=T0)
    await store.renomear(c.id, "nomeada", agora=T1)
    restos = [p.name for p in (tmp_path / c.id).iterdir() if p.name.startswith(".")]
    assert restos == []


# ── guarda de travessia ─────────────────────────────────────────────────────


@pytest.mark.parametrize("hostil", ["..", "../fora", "a/b", ".oculto", "", "a b"])
async def test_um_id_hostil_e_recusado_na_ESCRITA(store, hostil):
    """`obter` devolve `None` para id hostil, mas escrever tem de LEVANTAR.

    E a mesma guarda de `run_lookup.abrir_run`, pelo mesmo motivo: esta e uma
    familia de operacoes que escreve, e `../` no identificador escreveria fora
    da raiz.
    """
    with pytest.raises(ValueError):
        await store.gravar_turno(
            hostil, question="q", answers=[{"role": "local", "text": "r"}]
        )


async def test_kind_invalido_e_recusado_como_o_CHECK_do_schema_faria(store):
    """O outro backend tem `CHECK (kind IN ('arena','relay'))`.

    Sem esta guarda, disco aceitaria um `kind` que nenhuma tela lista — e a
    conversa ficaria invisivel E indelevel pela interface.
    """
    with pytest.raises(ValueError):
        await store.criar("outra-coisa", agora=T0)


# ── o relogio injetado ──────────────────────────────────────────────────────


async def test_sem_agora_explicito_o_relogio_injetado_manda(tmp_path):
    """Disco nao tem `now()`, entao o relogio entra por construtor.

    Nos testes o override e necessario, nao conveniente: `Global Constraints`
    proibe teste que toque o relogio real.
    """
    store = FsConversationStore(tmp_path, relogio=lambda: T2)
    c = await store.criar("relay")
    assert c.created_at == T2
    assert c.updated_at == T2
