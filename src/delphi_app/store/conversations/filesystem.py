"""Conversas em disco. O backend que atende quando nao ha banco.

Nao e codigo novo: e `sessions.py` reescrito, que regravava o JSON inteiro a cada
turno. Ele tambem absorve a Task 7 do plano de Arena/Relay, que criaria um
`relay_store.py` paralelo com a mesma responsabilidade — duas conversas, dois
stores, e a da Arena num e a do Relay no outro.

## A atomicidade que o disco nao tem de graca

No Postgres, gravar um turno e uma transacao. Aqui sao **duas escritas** —
`append` no `turns.jsonl` e regravacao do `meta.json` —, e nenhuma transacao as
une. Falhar entre as duas deixaria o turno gravado com `updated_at` velho, e o
contrato seria violado num backend e nao no outro.

A saida nao e simular transacao. E tornar a ORDEM IRRELEVANTE:

1. o turno e gravado **primeiro**, com `fsync` — ele e o dado;
2. o `meta.json` vem depois, por temporario + `rename` — ele e indice derivavel;
3. na LEITURA, se o ultimo turno for mais novo que `meta.updated_at`, o turno
   ganha.

Com isso a janela de falha nao produz estado inconsistente: ela produz um
`meta.json` atrasado que a proxima leitura corrige sozinha.

## Por que JSONL e nao SQLite

Suporte duplo SQLite/Postgres tras divergencia de dialeto real — operadores
`jsonb` completamente diferentes, `ILIKE` inexistente, colunas identity
distintas — e times relatam desistir no meio. JSONL e mais seguro justamente
porque **nao finge ser SQL**: ele nao promete transacao, nao promete junção, e o
`Protocol` ja e a intersecao honesta.

O contrato do JSONL e "no maximo uma linha corrompida", nunca "zero" — e ele so
vale com `fsync` na escrita e leitor tolerante a linha truncada. As duas metades
estao aqui.
"""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import shutil
from pathlib import Path

from delphi_app.store.conversations.models import (
    Conversa,
    RespostaGravada,
    TurnoGravado,
)
from delphi_app.store.cursor import montar as montar_cursor, partir as partir_cursor
from delphi_app.store.tempo import agora_utc, para_iso

__all__ = ["FsConversationStore"]

logger = logging.getLogger(__name__)

META = "meta.json"
TURNOS = "turns.jsonl"

#: Mesma guarda de `run_lookup.abrir_run`, pelo mesmo motivo: esta e uma familia
#: de operacoes que ESCREVE, e `../` no identificador escreveria fora da raiz.
_SEGURO = re.compile(r"^[A-Za-z0-9_-]+$")


def _novo_id() -> str:
    """`conv_` + 16 hex. Ordenavel? NAO, e de proposito.

    A ordem vem de `updated_at`. Um id que carregasse tempo convidaria a ordenar
    por ele e a perder a distincao entre "criada quando" e "mexida quando".
    """
    return "conv_" + secrets.token_hex(8)


class FsConversationStore:
    """As operacoes sao `async` pelo contrato, e o I/O aqui e sincrono.

    E escolha, nao descuido: sao arquivos locais pequenos — um `meta.json` e uma
    linha de JSONL —, na ordem de milissegundos, e nao uma ida a rede. O motivo
    que tornou async obrigatorio no caminho Postgres nao se aplica. Se um dia o
    volume mudar isso, a saida e `run_in_executor` aqui, e nao espalhar async
    pela aritmetica de caminho.
    """

    def __init__(self, raiz: Path, *, relogio=agora_utc) -> None:
        self._raiz = Path(raiz)
        self._relogio = relogio

    # ── caminhos ────────────────────────────────────────────────────────────

    def _pasta(self, conversa_id: str) -> Path:
        if not _SEGURO.match(conversa_id or ""):
            raise ValueError(
                f"Invalid conversation id: {conversa_id!r}. "
                "Use letters, digits, hyphen and underscore only."
            )
        return self._raiz / conversa_id

    def _quando(self, agora: str | None) -> str:
        return para_iso(agora) if agora is not None else self._relogio()

    # ── leitura ─────────────────────────────────────────────────────────────

    def _ler_meta(self, pasta: Path) -> dict | None:
        caminho = pasta / META
        if not caminho.is_file():
            return None
        try:
            return json.loads(caminho.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            # `meta.json` ilegivel com turnos intactos e o pior caso: a conversa
            # existe e some da lista. Registrar e seguir e melhor que derrubar a
            # listagem inteira por causa de uma conversa.
            logger.warning("meta.json ilegivel em %s; conversa ignorada", pasta.name)
            return None

    def _ler_turnos_crus(self, pasta: Path) -> list[dict]:
        caminho = pasta / TURNOS
        if not caminho.is_file():
            return []
        linhas: list[dict] = []
        for numero, linha in enumerate(
            caminho.read_text(encoding="utf-8", errors="replace").splitlines(), 1
        ):
            texto = linha.strip()
            if not texto:
                continue
            try:
                linhas.append(json.loads(texto))
            except json.JSONDecodeError:
                # Uma linha parcial de um processo morto no meio nao pode
                # derrubar a leitura da conversa inteira. E o modo de falha
                # documentado de quem grava JSONL sem esta guarda: o proximo
                # `read` estoura e a sessao toda responde erro.
                logger.warning(
                    "linha %d de %s/%s truncada; ignorada", numero, pasta.name, TURNOS
                )
        linhas.sort(key=lambda t: t.get("ordinal", 0))
        return linhas

    def _para_conversa(self, meta: dict, turnos: list[dict]) -> Conversa:
        atualizado = para_iso(meta["updated_at"])
        if turnos:
            # O turno ganha do `meta.json` atrasado. Ver a nota do modulo: e o
            # que faz a janela entre as duas escritas nao produzir estado
            # inconsistente.
            ultimo = para_iso(turnos[-1]["created_at"])
            if ultimo > atualizado:
                atualizado = ultimo
        return Conversa(
            id=meta["id"],
            kind=meta["kind"],
            created_at=para_iso(meta["created_at"]),
            updated_at=atualizado,
            title=meta.get("title"),
            profile=meta.get("profile"),
            archived_at=(
                para_iso(meta["archived_at"]) if meta.get("archived_at") else None
            ),
            turns=len(turnos),
        )

    # ── escrita ─────────────────────────────────────────────────────────────

    def _gravar_meta(self, pasta: Path, meta: dict) -> None:
        """Temporario + `rename`, nunca no lugar.

        `meta.json` e lido inteiro, e um truncado perderia titulo e perfil de
        uma conversa cujos turnos estao intactos.
        """
        pasta.mkdir(parents=True, exist_ok=True)
        temporario = pasta / f".{META}.tmp"
        temporario.write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(temporario, pasta / META)

    def _acrescentar_turno(self, pasta: Path, turno: dict) -> None:
        """`flush` + `fsync` por linha.

        Sem isso o buffer do SO perde turnos inteiros numa queda, e o contrato
        "no maximo uma linha corrompida" deixa de valer — porque a linha nunca
        chegou ao disco.
        """
        pasta.mkdir(parents=True, exist_ok=True)
        with (pasta / TURNOS).open("a", encoding="utf-8") as arquivo:
            arquivo.write(json.dumps(turno, ensure_ascii=False) + "\n")
            arquivo.flush()
            os.fsync(arquivo.fileno())

    # ── contrato ────────────────────────────────────────────────────────────

    async def criar(
        self, kind: str, *, profile: str | None = None, agora: str | None = None
    ) -> Conversa:
        if kind not in ("arena", "relay"):
            # A mesma restricao que o `CHECK` do schema impoe no outro backend.
            # Sem ela, disco aceitaria um `kind` que nenhuma tela lista — e a
            # conversa ficaria invisivel e indelevel pela interface.
            raise ValueError(f"Invalid conversation kind: {kind!r}.")
        quando = self._quando(agora)
        meta = {
            "id": _novo_id(),
            "kind": kind,
            "created_at": quando,
            "updated_at": quando,
            "title": None,
            "profile": profile,
            "archived_at": None,
        }
        self._gravar_meta(self._pasta(meta["id"]), meta)
        return self._para_conversa(meta, [])

    async def obter(self, conversa_id: str) -> Conversa | None:
        try:
            pasta = self._pasta(conversa_id)
        except ValueError:
            # Id hostil nao existe, e nao e erro do chamador da leitura: a rota
            # traduz `None` para 404, que e a resposta correta.
            return None
        meta = self._ler_meta(pasta)
        if meta is None:
            return None
        return self._para_conversa(meta, self._ler_turnos_crus(pasta))

    async def listar(
        self,
        *,
        kind: str | None = None,
        incluir_arquivadas: bool = False,
        limite: int = 50,
        desde: str | None = None,
    ) -> list[Conversa]:
        """Le todos os `meta.json`, ordena em memoria e corta.

        E O(n) onde o Postgres e indexado, e esta escrito no README. Para
        dezenas ou centenas de conversas e irrelevante; para dezenas de milhares
        nao e, e a saida e configurar o banco — que e o que a variavel existe
        para fazer.
        """
        # O cursor e validado ANTES do atalho de diretorio ausente. Sem isso a
        # recusa seria dependente de estado: `?since=ontem` devolveria 422 num
        # acervo com conversas e 200 vazio num acervo novo.
        corte = partir_cursor(desde) if desde is not None else None

        if not self._raiz.is_dir():
            return []

        achadas: list[Conversa] = []
        for pasta in self._raiz.iterdir():
            if not pasta.is_dir():
                continue
            meta = self._ler_meta(pasta)
            if meta is None:
                continue
            achadas.append(self._para_conversa(meta, self._ler_turnos_crus(pasta)))

        if kind is not None:
            achadas = [c for c in achadas if c.kind == kind]
        if not incluir_arquivadas:
            achadas = [c for c in achadas if c.archived_at is None]

        # Desempate por `id` DESC, igual ao outro backend. Sem ele, duas
        # conversas com o mesmo `updated_at` sairiam em ordem indefinida e a
        # paginacao por cursor poderia repetir ou perder item.
        achadas.sort(key=lambda c: (c.updated_at, c.id), reverse=True)

        if corte is not None:
            # Comparacao pela TUPLA, igual a ordenacao. Filtrar so pelo instante
            # descartaria todas as conversas que compartilham o segundo do cursor
            # — ver a nota de `store.cursor`.
            achadas = [c for c in achadas if (c.updated_at, c.id) < corte]

        return achadas[:limite]

    async def _atualizar(self, conversa_id: str, mudanca: dict, agora: str | None) -> None:
        pasta = self._pasta(conversa_id)
        meta = self._ler_meta(pasta)
        if meta is None:
            # `KeyError` porque o endpoint traduz para 404 — e uma atualizacao
            # que nao acha nada em silencio deixaria a tela achar que renomeou.
            raise KeyError(conversa_id)
        meta.update(mudanca)
        meta["updated_at"] = self._quando(agora)
        self._gravar_meta(pasta, meta)

    async def renomear(
        self, conversa_id: str, titulo: str | None, *, agora: str | None = None
    ) -> None:
        # `"  "` NAO e titulo. Guardar branco faria a tela desenhar cabecalho
        # vazio em vez de cair no titulo provisorio.
        await self._atualizar(
            conversa_id, {"title": (titulo or "").strip() or None}, agora
        )

    async def arquivar(self, conversa_id: str, *, agora: str | None = None) -> None:
        quando = self._quando(agora)
        await self._atualizar(conversa_id, {"archived_at": quando}, quando)

    async def desarquivar(self, conversa_id: str, *, agora: str | None = None) -> None:
        await self._atualizar(conversa_id, {"archived_at": None}, agora)

    async def apagar(self, conversa_id: str) -> None:
        pasta = self._pasta(conversa_id)
        if not (pasta / META).is_file():
            raise KeyError(conversa_id)
        shutil.rmtree(pasta)

    async def gravar_turno(
        self,
        conversa_id: str,
        *,
        question: str,
        answers: list[dict],
        route: dict | None = None,
        delivered_by: str | None = None,
        seed: int | None = None,
        agora: str | None = None,
    ) -> int:
        pasta = self._pasta(conversa_id)
        meta = self._ler_meta(pasta)
        if meta is None:
            raise KeyError(conversa_id)

        existentes = self._ler_turnos_crus(pasta)
        ordinal = (existentes[-1]["ordinal"] if existentes else 0) + 1
        quando = self._quando(agora)

        turno = {
            "ordinal": ordinal,
            "created_at": quando,
            "question": question,
            "route": route,
            "delivered_by": delivered_by,
            "seed": seed,
            "answers": [_normalizar_resposta(a) for a in answers],
        }

        # PRIMEIRO o turno, com fsync. Depois o indice. Ver a nota do modulo.
        self._acrescentar_turno(pasta, turno)
        meta["updated_at"] = quando
        self._gravar_meta(pasta, meta)
        return ordinal

    async def turnos(self, conversa_id: str) -> list[TurnoGravado]:
        pasta = self._pasta(conversa_id)
        if self._ler_meta(pasta) is None:
            raise KeyError(conversa_id)
        return [_para_turno(t) for t in self._ler_turnos_crus(pasta)]

    async def historico_entregue(self, conversa_id: str) -> list[dict]:
        historico: list[dict] = []
        for turno in await self.turnos(conversa_id):
            historico.append({"role": "user", "content": turno.question})
            entregue = _resposta_entregue(turno)
            if entregue is not None:
                historico.append({"role": "assistant", "content": entregue.text})
        return historico


# ── conversao ───────────────────────────────────────────────────────────────


def _normalizar_resposta(bruta: dict) -> dict:
    return {
        "role": bruta["role"],
        "text": bruta.get("text") or "",
        "model": bruta.get("model"),
        "timings": bruta.get("timings"),
        "error": bruta.get("error"),
        "tool_calls": [
            _normalizar_chamada(c, indice)
            for indice, c in enumerate(bruta.get("tool_calls") or [], 1)
        ],
        # Ordenado e sem repeticao, igual ao outro backend: la a chave primaria
        # de `answer_asset` e (answer_id, asset_sha), entao o mesmo digest duas
        # vezes colapsa e a ordem vem do indice. Guardar verbatim aqui divergiria.
        "assets": sorted(set(bruta.get("assets") or [])),
    }


def _normalizar_chamada(bruta: dict, indice: int) -> dict:
    """Todas as quatro chaves, sempre presentes.

    Guardar a chamada verbatim parecia mais simples e divergia do outro backend:
    no Postgres as colunas existem, entao `result` volta como `None`; aqui a
    chave simplesmente faltava, e o consumidor levava `KeyError` em disco e nao
    em banco. A suite de contrato pegou isso na primeira execucao — e e
    exatamente o desvio que ela existe para achar.
    """
    return {
        "ordinal": bruta.get("ordinal", indice),
        "tool": bruta["tool"],
        "arguments": bruta.get("arguments") or {},
        "result": bruta.get("result"),
    }


def _para_turno(bruto: dict) -> TurnoGravado:
    return TurnoGravado(
        ordinal=bruto["ordinal"],
        created_at=para_iso(bruto["created_at"]),
        question=bruto["question"],
        route=bruto.get("route"),
        delivered_by=bruto.get("delivered_by"),
        seed=bruto.get("seed"),
        answers=[
            RespostaGravada(
                role=a["role"],
                text=a.get("text") or "",
                model=a.get("model"),
                timings=a.get("timings"),
                error=a.get("error"),
                tool_calls=list(a.get("tool_calls") or []),
                assets=list(a.get("assets") or []),
            )
            for a in bruto.get("answers") or []
        ],
    )


def _resposta_entregue(turno: TurnoGravado) -> RespostaGravada | None:
    """Qual das respostas entrou no historico.

    `delivered_by` manda. Sem ele — Arena, onde nao ha entrega — cai na primeira,
    e uma resposta com `error` nao serve de historico porque nao houve texto que
    o modelo pudesse ter lido.
    """
    validas = [a for a in turno.answers if a.error is None and a.text]
    if not validas:
        return None
    if turno.delivered_by:
        for resposta in validas:
            if resposta.role == turno.delivered_by:
                return resposta
    return validas[0]
