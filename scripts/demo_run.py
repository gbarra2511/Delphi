"""Gera um run SINTETICO para ver a interface sem GPU e sem API.

Isto nao e um run de estudo e nao pretende ser: os textos sao inventados e os
vereditos vem de um gerador pseudoaleatorio com semente fixa. O que ele produz
de verdade e o RELATORIO — `report.json` sai do `analyze` real, entao os
intervalos, a matriz de confusao e a tabela de ordens sao a matematica de
producao rodando sobre dados de brinquedo.

Existe porque a interface de leitura de run so mostra o que sabe fazer quando
tem um run para ler, e o caminho normal — `delphi generate` + `judge` — custa
GPU e credencial. O run nasce com `demo` no identificador e no rotulo dos
modelos, para que ninguem confunda a tela com resultado.

    uv run python scripts/demo_run.py

`runs/` esta no .gitignore, entao nada disto entra no versionamento.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

from delphi.analysis.preregistration import Preregistration
from delphi.annotation import Annotation
from delphi.run.schema import CaseRecord, ModelFingerprint, RunManifest, Sample, VerdictRecord
from delphi.run.store import RunStore
from delphi.stages.analyze import analyze, write_report

SEMENTE = 20260825

#: Os runs gerados. Cobrem os estados que a interface precisa saber desenhar —
#: uma demo com um run so mostra metade dos componentes.
#:
#: `efeito` e a probabilidade de o modelo B ganhar. O caso `inconclusivo` usa
#: 0,56 de proposito: com 20 conversas o intervalo atravessa o nulo, e essa e a
#: leitura HONESTA que a plataforma existe para produzir — a barra hachurada e
#: o rotulo "atravessa o nulo" nao sao estado de erro, sao o resultado.
RUNS = (
    {
        "sufixo": "decisivo",
        "efeito": 0.80,
        "inconsistencia": 0.0,
        "clusters": 20,
        "quick": False,
        "analisar": True,
    },
    {
        "sufixo": "inconclusivo-honesto",
        "efeito": 0.56,
        "inconsistencia": 0.0,
        "clusters": 20,
        "quick": False,
        "analisar": True,
    },
    {
        "sufixo": "efeito-forte",
        "efeito": 0.80,
        "inconsistencia": 0.12,
        "clusters": 20,
        "quick": False,
        "analisar": True,
    },
    {
        "sufixo": "inconclusivo",
        "efeito": 0.56,
        "inconsistencia": 0.12,
        "clusters": 20,
        "quick": False,
        "analisar": True,
    },
    {
        "sufixo": "sem-analise",
        "efeito": 0.62,
        "inconsistencia": 0.12,
        "clusters": 12,
        "quick": False,
        "analisar": False,
    },
    {
        "sufixo": "modo-rapido",
        "efeito": 0.62,
        "inconsistencia": 0.12,
        "clusters": 4,
        "quick": True,
        "analisar": False,
    },
)

#: Perguntas por conversa. O bootstrap reamostra de fora para dentro, e precisa
#: de mais de um cluster para ter o que reamostrar no nivel de cima.
_PARES = [
    ["Qual o preco do plano de 600?", "E o de 1 Gbps?"],
    ["Quanto tempo leva a instalacao?", "Tem taxa?"],
    ["Minha luz PON esta vermelha", "Preciso reiniciar o modem?"],
    ["Quero cancelar", "Tenho multa?"],
    ["Quais formas de pagamento?", "Posso trocar o vencimento?"],
]

#: Vinte conversas, nao cinco.
#:
#: A primeira versao tinha cinco, e o intervalo saiu [0,18–0,89] — largo o
#: bastante para atravessar o nulo apesar de o efeito plantado ser 0,62. Isso
#: esta CORRETO e e a licao da plataforma: 30 pares nao detectam uma diferenca
#: de 62/38. Mas uma demo em que a barra so sabe dizer "inconclusivo" nao mostra
#: metade do componente, entao aqui ha volume para o efeito aparecer — que e o
#: unico jeito honesto de estreitar um intervalo.
CLUSTERS = {
    f"conversa-{101 + i}": _PARES[i % len(_PARES)]
    for i in range(20)
}

N_AMOSTRAS = 3


def _fingerprints() -> list[ModelFingerprint]:
    return [
        ModelFingerprint(
            key="a",
            label="Sem augmentation (demo)",
            ollama_name="demo-base",
            gguf_path="/demo/a.gguf",
            sha256="a" * 64,
            architecture="qwen3",
            quantization="Q4_K_M",
            chat_template_sha256="c" * 64,
        ),
        ModelFingerprint(
            key="b",
            label="Com augmentation (demo)",
            ollama_name="demo-aug",
            gguf_path="/demo/b.gguf",
            sha256="b" * 64,
            architecture="qwen3",
            quantization="Q4_K_M",
            chat_template_sha256="c" * 64,
        ),
    ]


def _resposta(rng: random.Random, modelo: str, pergunta: str) -> str:
    """Texto de brinquedo, com comprimento que varia por modelo.

    O comprimento importa: a analise correlaciona diferenca de tamanho com
    veredito para medir vies de verbosidade do juiz, e com textos de tamanho
    identico essa metrica sairia vazia e a tela nao mostraria nada.

    A identidade NAO entra no texto. O manifesto ja marca o run como demo; um
    prefixo "modelo A/B" dentro da resposta atravessaria legitimamente a API e
    quebraria o cegamento justamente na tela usada para demonstrá-lo.
    """
    base = f"Sobre '{pergunta}': "
    frases = [
        "consultei as informacoes da Aurora Fibra.",
        "o plano Avancado custa R$ 129,90 por mes.",
        "a instalacao leva ate 5 dias uteis.",
        "posso transferir para um atendente humano se preferir.",
    ]
    quantas = rng.randint(1, 3) + (1 if modelo == "b" else 0)
    return base + " ".join(rng.sample(frases, min(quantas, len(frases))))


def _reply(ordem: str, vencedor_no_prompt: str) -> dict:
    """Uma resposta crua do juiz, no espaco do PROMPT.

    A analise reconstroi a tabela 3x3 a partir daqui, e nao do veredito
    agregado — o agregado ja colapsou as duas ordens, e e justamente a diferenca
    entre elas que a tabela mede.
    """
    return {
        "request": {"meta": {"order": ordem, "juror": "j1", "model": "demo-juiz"}},
        "judgment": {
            "winner": vencedor_no_prompt,
            "scores": [
                {"criterion": "fidelidade ao contexto", "a": 2, "b": 2},
                {"criterion": "nao alucinar", "a": 2, "b": 2},
            ],
            "rationale": "Racional sintetico: este run existe para exercitar a interface.",
        },
    }


def _desinverte(vencedor_no_prompt: str, ordem: str) -> str:
    if vencedor_no_prompt in ("empate", "tie"):
        return "empate"
    if ordem == "ab":
        return vencedor_no_prompt
    return "b" if vencedor_no_prompt == "a" else "a"


def construir(
    raiz: Path,
    sufixo: str,
    efeito: float,
    clusters: int,
    quick: bool,
    inconsistencia: float = 0.12,
) -> RunStore:
    rng = random.Random(SEMENTE)
    run_id = f"2026-08-25T09-14-02--demo-{sufixo}"
    store = RunStore.create(raiz, run_id)

    casos: list[CaseRecord] = []
    for cluster, perguntas in list(CLUSTERS.items())[:clusters]:
        for i, pergunta in enumerate(perguntas):
            casos.append(
                CaseRecord(
                    id=f"{cluster}-c{i}",
                    title=pergunta[:40],
                    message=pergunta,
                    axis="conversational",
                    expect={"criteria": ["fidelidade ao contexto", "nao alucinar"]},
                    cluster_id=cluster,
                )
            )
    store.freeze_cases(casos)

    for caso in casos:
        for indice in range(N_AMOSTRAS):
            for modelo in ("a", "b"):
                store.append_sample(
                    Sample(
                        case_id=caso.id,
                        model_key=modelo,
                        index=indice,
                        seed=SEMENTE + indice,
                        text=_resposta(rng, modelo, caso.message),
                        timings={"tokens_per_second": round(rng.uniform(38, 74), 1)},
                    )
                )

    # Vereditos. O modelo B ganha com probabilidade 0,62 — um efeito plausivel,
    # nao esmagador, para a barra de intervalo ter algo interessante a mostrar.
    # Em ~12% dos pares as duas ordens discordam, que e a faixa que a literatura
    # reporta para juizes reais.
    for caso in casos:
        for indice in range(N_AMOSTRAS):
            b_ganha = rng.random() < efeito
            vencedor_conteudo = "b" if b_ganha else "a"
            inconsistente = rng.random() < inconsistencia
            empate = rng.random() < 0.08

            if empate:
                replies = [_reply("ab", "empate"), _reply("ba", "empate")]
                agregado = "empate"
            elif inconsistente:
                # Ordem ab escolhe a primeira posicao, ordem ba tambem — o juiz
                # que prefere quem aparece antes.
                replies = [_reply("ab", "a"), _reply("ba", "a")]
                agregado = "inconsistente"
            else:
                no_prompt_ab = vencedor_conteudo
                no_prompt_ba = "a" if vencedor_conteudo == "b" else "b"
                replies = [_reply("ab", no_prompt_ab), _reply("ba", no_prompt_ba)]
                agregado = _desinverte(no_prompt_ab, "ab")

            store.append_verdict(
                VerdictRecord(
                    case_id=caso.id,
                    sample_index=indice,
                    protocol="pairwise",
                    verdict={
                        "winner": agregado,
                        "position_consistent": agregado != "inconsistente",
                        "replies": replies,
                    },
                )
            )

    # Gold set: dois anotadores, mais reteste, sobre um terco dos pares. O juiz
    # acerta a maioria e erra o suficiente para a matriz de confusao nao ser
    # degenerada — sem erro nenhum a correcao seria a identidade e a tela nao
    # mostraria o deslocamento que ela existe para mostrar.
    vereditos = {(v.case_id, v.sample_index): v.verdict["winner"] for v in store.read_verdicts()}

    # O humano sempre da um rotulo real. `inconsistente` e um estado do JUIZ
    # — significa que as duas ordens discordaram — e nao existe no vocabulario
    # da anotacao; o schema recusa, e com razao.
    def rotulo_humano(chave, prob_concordar: float) -> str:
        do_juiz = vereditos[chave]
        if inconsistencia == 0 and do_juiz in ("a", "b", "empate"):
            # Os demos de leitura honesta usam uma referencia humana estável;
            # o ruído deliberado fica nos demos de instrumento enviesado.
            return do_juiz
        if do_juiz in ("a", "b", "empate") and rng.random() < prob_concordar:
            return do_juiz
        return rng.choice(["a", "b", "empate"])

    alvos = sorted(vereditos)[::3]

    for chave in alvos:
        caso_id, indice = chave
        for anotador in ("ana", "bruno"):
            store.append_annotation(
                Annotation(
                    case_id=caso_id,
                    sample_index=indice,
                    annotator=anotador,
                    winner=rotulo_humano(chave, 0.78 if anotador == "ana" else 0.72),
                    scores={},
                    confidence=rng.choice(["baixa", "media", "alta"]),
                    presented_order=rng.choice(["ab", "ba"]),
                    is_retest=False,
                )
            )

    # Reteste: o mesmo par, de novo, para o teto da tarefa ser estimavel.
    for chave in alvos[::2]:
        caso_id, indice = chave
        store.append_annotation(
            Annotation(
                case_id=caso_id, sample_index=indice, annotator="ana",
                winner=rotulo_humano(chave, 0.85),
                scores={}, confidence="media", presented_order="ab", is_retest=True,
            )
        )

    manifesto = RunManifest(
        run_id=run_id,
        created_at="2026-08-25T09:14:02Z",
        finished_at="2026-08-25T09:41:37Z",
        quick=quick,
        models=_fingerprints(),
        generation={
            "temperature": 0.7, "top_p": 0.8, "top_k": 20,
            "num_ctx": 8192, "seed": SEMENTE, "n_samples": N_AMOSTRAS,
        },
        battery_sha256="d" * 64,
        profile_sha256="e" * 64,
        contamination={
            "checked_against": len(casos),
            "excluded_by_id": [],
            "excluded_by_similarity": [],
            "threshold": 0.8,
            "kept": len(casos),
        },
        git_sha="0" * 40,
        git_dirty=False,
        platform={"os": "Darwin", "python": "3.13", "machine": "arm64"},
        acceleration={"using_gpu": True, "warning": None},
        ollama_version="0.32.14",
        rubric_id="demo-pareada",
        rubric_sha256="f" * 64,
        protocol={
            "name": "pairwise",
            "swap": not quick,
            "criteria": ["fidelidade ao contexto", "não alucinar"],
            "gold_fraction": 1.0,
        },
        jurors=[{"key": "j1", "backend": "anthropic", "model": "demo-juiz", "family": "anthropic"}],
    )
    manifesto.validate_for_judge()
    store.write_manifest(manifesto)
    return store


def main() -> int:
    raiz = Path("runs")

    plano = Preregistration(
        primary_endpoint=(
            "Taxa de vitoria do modelo B (com augmentation) contra A, "
            "por julgamento pareado com swap de posicao."
        ),
        tie_handling="excluir",
        exclusions=["Casos cuja conversa de origem aparece no treino."],
        secondary_endpoints=["Latencia por token", "Taxa de chamada correta de ferramenta"],
        null_result_acceptable=True,
        notes="Run SINTETICO para exercitar a interface. Nao e resultado de estudo.",
    )

    for spec in RUNS:
        destino = raiz / f"2026-08-25T09-14-02--demo-{spec['sufixo']}"
        if destino.exists():
            # Os DADOS sinteticos continuam imutaveis; o relatorio, porem, deve
            # acompanhar o analisador atual. Sem isto uma demo criada antes de
            # `decision`/`by_category` fica presa no layout legado e deixa de
            # demonstrar justamente a promessa da tela inicial.
            store = RunStore(destino)
            manifesto = store.read_manifest()
            manifesto.contamination = {
                **manifesto.contamination,
                "checked_against": int(manifesto.contamination.get("kept", 0)),
            }
            manifesto.protocol = {
                **manifesto.protocol,
                "criteria": ["fidelidade ao contexto", "não alucinar"],
                "gold_fraction": 1.0,
            }
            store.write_manifest(manifesto)
        else:
            store = construir(
                raiz,
                spec["sufixo"],
                spec["efeito"],
                spec["clusters"],
                spec["quick"],
                spec["inconsistencia"],
            )
        linha = f"  {spec['sufixo']:<14}"

        if not spec["analisar"]:
            # `quick` e recusado pelo `analyze` de proposito por estar marcado
            # como nao publicavel; o run sem analise existe para a tela mostrar
            # o estado vazio com o comando que falta rodar.
            print(
                linha
                + "sem relatorio"
                + (" · modo rapido" if spec["quick"] else "")
            )
            continue

        relatorio = analyze(store, plano, seed=SEMENTE, iterations=2000, positive="b")
        write_report(store, relatorio)
        boot = relatorio["primary_endpoint"]["bootstrap"] or {}
        if boot:
            print(
                linha
                + f"{boot['estimate']:.3f} [{boot['ci_low']:.3f}, {boot['ci_high']:.3f}] "
                + relatorio["decision"]["verdict"].upper()
            )

    print("\nAbra http://localhost:8000/runs\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
