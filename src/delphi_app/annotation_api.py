"""Rotas da tela de anotacao.

Modulo proprio, e nao mais um bloco em `api.py`, por uma razao especifica: a
propriedade que importa aqui e o que a resposta NAO carrega. Concentrar isso
num arquivo pequeno torna a garantia auditavel de relance — e ela e testada em
`tests/test_api_annotation.py`.

Tres coisas nunca chegam a tela, e cada uma contaminaria o rotulo de um jeito:

- **qual modelo produziu qual resposta** — preferencia previa
- **o veredito do juiz** — ancoragem; o kappa passaria a medir concordancia
  induzida em vez de concordancia genuina
- **se aquele par e reteste** — memoria deliberada em vez de confiabilidade
"""

from __future__ import annotations

import random
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from delphi.annotation import (
    CONFIDENCE_LEVELS,
    WINNERS,
    Annotation,
    build_assignments,
    unswap_winner,
)
from delphi.run.store import RunStore
from delphi.goldset import stratify

from .run_lookup import abrir_run
from delphi.stages.judge import pair_samples


class AnnotationSubmission(BaseModel):
    """O que a tela devolve. `winner` esta no espaco da TELA, nao dos modelos."""

    assignment_id: str
    #: `first` ou `second` — a pessoa nao sabe que existe "modelo a".
    winner: str = Field(description='"first", "second" ou "empate"')
    scores: dict = Field(default_factory=dict)
    confidence: str = "media"
    note: str | None = None


#: Traducao do vocabulario da tela para o do juiz. A tela fala em posicao
#: porque e o que a pessoa ve; o resto do sistema fala em modelo.
_SCREEN_TO_SEAT = {"first": "a", "second": "b", "empate": "empate"}


def _unswap_scores(scores: dict, presented_order: str) -> dict:
    """Desinverte as notas por criterio junto com o vencedor.

    A tela pontua `{criterio: {"first": n, "second": n}}` porque a pessoa ve
    posicao, nao modelo. Sem esta traducao o registro ficaria com o VENCEDOR no
    espaco dos modelos e as NOTAS no espaco da tela — e o kappa por criterio
    passaria a medir posicao.
    """
    saida: dict = {}
    for criterio, valores in (scores or {}).items():
        if not isinstance(valores, dict):
            continue
        primeira, segunda = valores.get("first"), valores.get("second")
        pontuadas = {}
        if presented_order == "ab":
            if primeira is not None:
                pontuadas["a"] = primeira
            if segunda is not None:
                pontuadas["b"] = segunda
        else:
            if segunda is not None:
                pontuadas["a"] = segunda
            if primeira is not None:
                pontuadas["b"] = primeira
        if pontuadas:
            saida[criterio] = pontuadas
    return saida


def create_annotation_router(
    runs_dir: Path,
    *,
    annotators: list[str],
    retest_fraction: float = 0.15,
    seed: int = 20260821,
    allow_any_annotator: bool = False,
) -> APIRouter:
    """`allow_any_annotator` libera nome livre.

    Isto roda em localhost e a protecao que importa e o CEGAMENTO, nao
    autenticacao. Travar a lista obrigaria a reiniciar o servidor para
    acrescentar alguem — e o custo disso e alguem anotar numa planilha por
    fora, que e o pior resultado possivel.
    """
    router = APIRouter(prefix="/api/annotate")

    def _fila_de(annotator: str) -> list[str]:
        return [annotator] if allow_any_annotator else annotators

    def _conhecido(annotator: str) -> bool:
        return allow_any_annotator or annotator in annotators

    def _store(run_id: str) -> RunStore:
        # FALTAVA A GUARDA DE TRAVESSIA, e esta rota ESCREVE no disco.
        #
        # O codigo antigo copiou de `runs_api._store` a protecao do nome longo e
        # deixou a de travessia atras, com um comentario mandando "ver a nota em
        # `runs_api._store`" — a metade nao copiada era a que importava.
        # `/api/annotate/%2e%2e/progress` devolvia 200 enquanto
        # `/api/runs/%2e%2e` devolvia 400, para o mesmo id; e `/submit` chama
        # `append_annotation`, que faz `mkdir(parents=True)` antes de escrever.
        return abrir_run(runs_dir, run_id)

    def _chaves_do_run(store: RunStore) -> list[str]:
        """As chaves dos modelos comparados, lidas do MANIFESTO do run.

        Estava cravado `["a", "b"]`. `Profile.model_keys` e configuravel, entao
        um estudo com `model_keys: [base, tuned]` produzia **fila de anotacao
        vazia** — `pair_samples` nao achava par nenhum, `build_assignments`
        recebia lista vazia, e a tela dizia "nada para anotar" sem erro nenhum.

        Na pratica o gold set humano so existia em run cujas chaves fossem
        literalmente `a` e `b`, e nada avisava o contrario. Um silencio caro: sem
        gold set nao ha calibracao, e sem calibracao a taxa de vitoria e crua.

        A fonte e o MANIFESTO e nao um perfil injetado no servidor porque o run e
        o artefato: dois runs no mesmo disco podem ter comparado chaves
        diferentes, e o perfil de hoje nao descreve o run de ontem.

        Manifesto ilegivel ou sem modelos cai em `["a", "b"]` — o default
        historico, que mantem funcionando todo run gravado antes deste campo ser
        lido.
        """
        try:
            chaves = [m.key for m in store.read_manifest().models if m.key]
        except Exception:  # noqa: BLE001 — manifesto ausente nao derruba a fila
            chaves = []
        return chaves or ["a", "b"]

    def _fila(run_id: str, quem: list[str] | None = None) -> list:
        """Reconstroi a fila. Deterministica, entao nao precisa ser persistida."""
        store = _store(run_id)
        casos = {c.id: c for c in store.read_cases()}
        pares = pair_samples(store.read_samples(), _chaves_do_run(store))
        try:
            manifesto = store.read_manifest()
            criterios = list((manifesto.protocol or {}).get("criteria") or [])
            gold_fraction = (manifesto.protocol or {}).get("gold_fraction")
        except Exception:  # noqa: BLE001 — runs antigos podem nao ter manifesto
            criterios = []
            gold_fraction = None
        criterios_por_caso: dict[str, list[str]] | None = None
        if not criterios:
            # Compatibilidade com runs anteriores ao congelamento da rubrica:
            # os criterios especificos do caso ainda estao dentro do run. Eles
            # permanecem POR CASO: unir a bateria inteira mostrava ao anotador
            # criterios que nao se aplicavam ao par que estava na tela.
            criterios_por_caso = {
                caso.id: list((caso.expect or {}).get("criteria", []))
                for caso in casos.values()
            }
        pares_do_gold = pares
        if (
            isinstance(gold_fraction, (int, float))
            and 0.0 < gold_fraction < 1.0
        ):
            # Um par por caso, depois amostragem estratificada pela diferença
            # entre as respostas. Assim a fila realiza o MESMO orçamento que o
            # preflight anuncia (`casos × gold_fraction`) mesmo quando o estudo
            # gerou várias amostras por modelo.
            por_caso: dict[str, list[tuple]] = {}
            for par in pares:
                por_caso.setdefault(par[0], []).append(par)
            rng = random.Random(f"{seed}:gold-pair")
            candidato = {
                case_id: rng.choice(sorted(itens, key=lambda p: p[1]))
                for case_id, itens in sorted(por_caso.items())
                if case_id in casos
            }
            respostas = {
                case_id: tuple(par[2][k] for k in sorted(par[2]))
                for case_id, par in candidato.items()
            }
            alvo = max(1, round(len(candidato) * float(gold_fraction)))
            selecionados, _ = stratify(
                [casos[case_id] for case_id in candidato],
                respostas,
                n=alvo,
                seed=seed,
            )
            ids = {caso.id for caso in selecionados}
            pares_do_gold = [candidato[case_id] for case_id in sorted(ids)]

        return build_assignments(
            pares_do_gold,
            quem or annotators,
            retest_fraction=retest_fraction,
            seed=seed,
            message_of={cid: c.message for cid, c in casos.items()},
            criteria=criterios,
            criteria_by_case=criterios_por_caso,
        )

    @router.get("/runs")
    def runs() -> list[dict]:
        """Runs com pares completos para anotar.

        `quick` vem junto: um run do modo rapido pode ser anotado para treinar
        a mao, mas o relatorio recusa produzir tabela a partir dele — melhor a
        pessoa saber antes de gastar tres horas.
        """
        raiz = Path(runs_dir)
        if not raiz.is_dir():
            return []

        saida = []
        for caminho in sorted(p for p in raiz.iterdir() if p.is_dir()):
            try:
                store = RunStore.open(caminho)
                manifesto = store.read_manifest()
                # As chaves saem do manifesto DESTE run, e nao de `["a", "b"]`
                # cravado. Aqui o defeito era mais grave que na fila: sem par, o
                # `continue` abaixo tira o run da LISTA — ele nao aparecia na
                # tela de anotacao, e nao havia como chegar nele nem por engano.
                chaves = [m.key for m in manifesto.models if m.key] or ["a", "b"]
                pares = pair_samples(store.read_samples(), chaves)
            except (FileNotFoundError, OSError, KeyError):
                continue  # diretorio incompleto nao derruba a listagem
            if not pares:
                continue
            saida.append(
                {
                    "run_id": manifesto.run_id,
                    "created_at": manifesto.created_at,
                    "pairs": len(pares),
                    "quick": manifesto.quick,
                }
            )
        # A antessala escolhe o primeiro item quando a URL ainda nao carrega um
        # run. Retornar em ordem alfabetica crescente fazia uma importacao nova
        # parecer ter falhado: a tela continuava abrindo a rodada mais antiga,
        # frequentemente a demo historica de um unico par. `created_at` faz
        # parte do manifesto e `run_id` desempata artefatos antigos.
        saida.sort(
            key=lambda item: (item.get("created_at") or "", item["run_id"]),
            reverse=True,
        )
        return saida

    @router.get("/{run_id}/next")
    def proximo(run_id: str, annotator: str) -> dict:
        """O proximo par ainda nao anotado por esta pessoa."""
        if not _conhecido(annotator):
            raise HTTPException(400, f"Anotador desconhecido: {annotator}")

        store = _store(run_id)
        feitos = {
            (a.case_id, a.sample_index, a.is_retest)
            for a in store.read_annotations()
            if a.annotator == annotator
        }

        fila = [a for a in _fila(run_id, _fila_de(annotator)) if a.annotator == annotator]
        # Original e reteste sao duas unidades da fila. Comparar sempre contra
        # `False` fazia o reteste desaparecer assim que o original era feito;
        # pior, a fila ainda anunciava o total com o reteste, terminando em
        # "8 de 9". A marca permanece somente no servidor — a tela continua
        # cega quanto a qual item se repetiu.
        pendentes = [
            a
            for a in fila
            if (a.case_id, a.sample_index, a.is_retest) not in feitos
        ]

        if not pendentes:
            return {"done": True, "completed": len(feitos), "total": len(fila)}

        return {
            "done": False,
            "completed": len(feitos),
            "total": len(fila),
            "assignment": pendentes[0].to_screen(),
        }

    @router.post("/{run_id}/submit")
    def submeter(run_id: str, envio: AnnotationSubmission) -> dict:
        store = _store(run_id)

        # O prefixo do assignment_id e o nome do anotador — e o que permite
        # reconstruir a fila certa sem o cliente reenviar quem ele e.
        quem = envio.assignment_id.rsplit(":", 1)[0]
        alvo = next(
            (
                a
                for a in _fila(run_id, _fila_de(quem))
                if a.assignment_id == envio.assignment_id
            ),
            None,
        )
        if alvo is None:
            raise HTTPException(404, f"Atribuicao '{envio.assignment_id}' does not exist.")

        assento = _SCREEN_TO_SEAT.get(envio.winner)
        if assento is None:
            raise HTTPException(
                400, f'winner deve ser "first", "second" ou "empate", veio {envio.winner!r}'
            )
        if envio.confidence not in CONFIDENCE_LEVELS:
            raise HTTPException(
                400, f"confidence deve ser um de {CONFIDENCE_LEVELS}"
            )

        # Duas traducoes, nesta ordem: tela -> assento, assento -> modelo.
        vencedor = unswap_winner(assento, alvo.presented_order)
        if vencedor not in WINNERS:  # defesa; unswap so devolve valores validos
            raise HTTPException(500, f"Veredito invalido apos traducao: {vencedor}")

        store.append_annotation(
            Annotation(
                case_id=alvo.case_id,
                sample_index=alvo.sample_index,
                annotator=alvo.annotator,
                winner=vencedor,
                scores=_unswap_scores(envio.scores, alvo.presented_order),
                confidence=envio.confidence,
                presented_order=alvo.presented_order,
                is_retest=alvo.is_retest,
                note=envio.note,
            )
        )
        return {"ok": True}

    @router.get("/{run_id}/progress")
    def progresso(run_id: str) -> dict:
        """Contagem por anotador. NAO revela quais itens sao reteste.

        ## Quem aparece aqui sai do DISCO, e nao da configuracao

        Isto iterava `annotators`, a lista configurada. Quando ninguem configura
        nada — o caso normal desta plataforma, porque o nome digitado na tela e
        que define a fila — essa lista e `["*"]`, um curinga de PERMISSAO e nao
        uma pessoa. Nenhuma anotacao tem `annotator == "*"`, entao:

        - `completed` saia 0 para o curinga, sempre;
        - `total` saia 0 para qualquer pessoa real, porque a fila era construida
          para `"*"`;
        - e o trabalho ja feito ficava INVISIVEL.

        Achado num run de demonstracao com 60 anotacoes de `ana` e `bruno` no
        disco: a tela dizia "0 de 82".

        Numa ferramenta local a lista configurada nao e a verdade — o disco e.
        Quem rotulou esta escrito em `annotations.jsonl`. A lista configurada
        continua entrando, para que alguem convidado e que ainda nao comecou
        apareca com zero em vez de nao existir.
        """
        store = _store(run_id)
        anotacoes = store.read_annotations()

        # O curinga nao e pessoa: ele diz "qualquer nome serve", e nao "existe
        # alguem chamado asterisco".
        configurados = [quem for quem in annotators if quem != "*"]
        do_disco = sorted({a.annotator for a in anotacoes if a.annotator})
        pessoas = list(dict.fromkeys(configurados + do_disco))

        return {
            "annotators": [
                {
                    "annotator": quem,
                    "completed": sum(1 for a in anotacoes if a.annotator == quem),
                    # A fila de CADA pessoa, e nao a do curinga: com `"*"` na
                    # construcao, todo item saia atribuido ao curinga e o total
                    # de qualquer pessoa real era 0 — "3 de 0" nao e fracao, e
                    # sugere que ela fez mais do que existia.
                    "total": sum(
                        1 for a in _fila(run_id, [quem]) if a.annotator == quem
                    ),
                }
                for quem in pessoas
            ]
        }

    return router
