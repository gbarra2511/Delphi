"""CLI dos três estágios: `delphi generate`, `judge`, `analyze`.

Isto existe porque sem ele nada do framework é executável. Os estágios eram
funções de biblioteca que nenhum ponto de entrada chamava — 400 testes verdes e
zero runs possíveis.

Fica em `arena/` e não em `delphi/` de propósito: o CLI precisa do runtime
Ollama e do orquestrador, que são da aplicação. O núcleo continua sem saber que
existe linha de comando.

**Cada estágio é um comando separado**, e não etapas de um só, porque os custos
são diferentes: gerar custa GPU, julgar custa dinheiro, analisar não custa nada.
Um comando único obrigaria a pagar os três para refazer o terceiro.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from delphi.analysis.preregistration import (
    Preregistration,
    load_preregistration,
    log_analysis,
)
from delphi.battery import load_battery
from delphi.contamination import (
    ContaminationReport,
    MissingProvenance,
    exclude_by_similarity,
    exclude_by_training_ids,
)
from delphi.profile import Profile, ProfileError, load_profile
from delphi.protocols.jury import JuryProtocol
from delphi.protocols.pairwise import PairwiseProtocol
from delphi.run.provenance import (
    build_manifest,
    check_model_compatibility,
    fingerprint_model,
    sha256_path,
)
from delphi.run.schema import CaseRecord, ManifestIncomplete
from delphi.run.store import RunStore
from delphi.stages.analyze import QuickRunRefused, analyze, write_report
from delphi.stages.generate import generate
from delphi.stages.judge import VerdictCache, judge

DEFAULT_RUNS_DIR = Path("runs")
DEFAULT_CACHE = Path(".judge-cache.json")


def _now_id(profile_name: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S")
    return f"{stamp}--{profile_name}"


def _fail(msg: str) -> int:
    print(f"\n{msg}\n", file=sys.stderr)
    return 1


def _open_run(caminho: str) -> RunStore | None:
    """Abre o run ou devolve `None` depois de explicar o que faltou.

    Existe porque a regra do projeto e que toda falha resolve em mensagem
    acionavel, nunca em stacktrace — e run inexistente e o erro mais provavel
    de quem digita o comando a mao.
    """
    try:
        return RunStore.open(Path(caminho))
    except FileNotFoundError:
        _fail(
            f"Run nao encontrado: {caminho}\n"
            "Liste os runs disponiveis com `ls runs/`, ou gere um novo com "
            "`delphi generate --profile <perfil>`."
        )
        return None


# ── generate ─────────────────────────────────────────────────────────────


def cmd_generate(args) -> int:
    from arena.config import load_config
    from arena.orchestrator import Orchestrator
    from arena.runtime.ollama import OllamaRuntime
    from arena.tools.registry import ToolRegistry

    try:
        profile = load_profile(Path(args.profile))
    except ProfileError as exc:
        return _fail(str(exc))

    try:
        config = load_config(Path(args.models))
    except (FileNotFoundError, ValueError) as exc:
        return _fail(str(exc))

    # R9: os candidatos precisam diferir apenas pelo treino. Isto roda ANTES de
    # qualquer geracao porque um run com modelos incompativeis nao vale nada, e
    # descobrir isso depois custa a bateria inteira.
    print("Lendo os headers GGUF...")
    try:
        fingerprints = [
            fingerprint_model(m.key, m.label, m.ollama_name, m.gguf_path)
            for m in config.models
        ]
    except Exception as exc:  # noqa: BLE001 — mensagem acionavel, nao stacktrace
        return _fail(f"Falha ao ler GGUF: {exc}")

    divergencias = check_model_compatibility(fingerprints)
    if divergencias:
        print("\n".join(f"  ! {d}" for d in divergencias), file=sys.stderr)
        if not args.force:
            return _fail(
                "Os modelos divergem em algo que nao e treino (R9). A diferenca "
                "observada nao seria atribuivel ao data augmentation.\n"
                "Use --force se a divergencia for deliberada e documentada."
            )
        print("  (--force: seguindo com a divergencia acima)\n", file=sys.stderr)

    # Bateria e contaminacao.
    casos = load_battery(profile.battery_path)
    if not casos:
        return _fail(f"Bateria vazia ou ausente: {profile.battery_path}")

    registros = [CaseRecord.from_case(c, cluster_id=_cluster_of(c)) for c in casos]

    try:
        relatorio = _check_contamination(registros, profile, args)
    except MissingProvenance as exc:
        return _fail(str(exc))
    registros = relatorio[0]
    contaminacao = relatorio[1]

    if not registros:
        return _fail("Todos os casos foram excluidos pela checagem de contaminacao.")

    # Ambiente.
    runtime = OllamaRuntime()
    aceleracao = asyncio.run(_acceleration(runtime))
    if not aceleracao.get("using_gpu"):
        print(
            f"  ! {aceleracao.get('warning') or 'Ollama sem GPU.'}",
            file=sys.stderr,
        )

    run_id = args.run_id or _now_id(profile.name)
    store = RunStore.create(Path(args.runs_dir), run_id)
    store.freeze_cases(registros)

    manifesto = build_manifest(
        run_id=run_id,
        models=fingerprints,
        generation={
            **profile.generation,
            "n_samples": args.n or profile.n_samples,
            "base_seed": profile.base_seed,
        },
        battery_sha256=sha256_path(profile.battery_path),
        profile_sha256=sha256_path(profile.root),
        contamination=contaminacao,
        acceleration=aceleracao,
        repo=Path.cwd(),
        quick=args.quick,
    )
    manifesto.rubric_id = profile.rubric.id
    manifesto.rubric_sha256 = profile.rubric.sha256
    try:
        manifesto.validate()
    except ManifestIncomplete as exc:
        return _fail(str(exc))
    store.write_manifest(manifesto)

    print(f"Run: {store.root}")
    print(f"  {len(registros)} casos · {args.n or profile.n_samples} amostras por modelo")

    registry = ToolRegistry()
    orquestrador = Orchestrator(runtime, config.params, registry)

    async def rodar() -> None:
        async for evento in generate(
            store,
            orquestrador,
            profile.model_keys,
            n_samples=args.n or profile.n_samples,
            base_seed=profile.base_seed,
        ):
            _print_progress(evento)

    asyncio.run(rodar())
    print(f"\nPronto. Julgue com:\n  delphi judge --run {store.root}\n")
    return 0


def _cluster_of(case) -> str:
    """Conversa de origem. Sem ela a contaminacao nao e checavel (§9.2).

    Convencao: o caso declara `cluster_id` no `expect`, ou herda o proprio id —
    o que trata cada caso como conversa propria e e a leitura CONSERVADORA para
    o bootstrap por cluster (nao agrupa o que nao sabe agrupar).
    """
    bruto = case.to_dict()
    return bruto.get("cluster_id") or bruto["id"]


def _check_contamination(
    registros: list[CaseRecord], profile: Profile, args
) -> tuple[list[CaseRecord], ContaminationReport]:
    """Exclusao por id e por quase-duplicata. Recusa rodar sem as listas."""
    if not args.training_ids and not args.allow_uncontaminated:
        raise MissingProvenance(
            "Sem --training-ids a checagem de contaminacao nao roda, e um run "
            "que se declara limpo sem ter checado e pior que nenhum run.\n"
            "Passe o arquivo com os conversation_id usados no treino, ou "
            "--allow-uncontaminated para um run EXPLORATORIO (que a analise vai "
            "marcar como tal)."
        )

    if not args.training_ids:
        return registros, ContaminationReport(
            kept=len(registros), threshold=0.0, checked_against=0
        )

    ids = {
        linha.strip()
        for linha in Path(args.training_ids).read_text(encoding="utf-8").splitlines()
        if linha.strip()
    }
    limpos, por_id = exclude_by_training_ids(registros, ids)
    print(f"  contaminacao por id: {len(por_id)} caso(s) removido(s)")

    por_similaridade: list[dict] = []
    if args.training_corpus:
        corpus = [
            (str(i), linha)
            for i, linha in enumerate(
                Path(args.training_corpus).read_text(encoding="utf-8").splitlines()
            )
            if linha.strip()
        ]
        limpos, por_similaridade = exclude_by_similarity(
            limpos, corpus, threshold=profile.duplicate_threshold
        )
        print(f"  quase-duplicata: {len(por_similaridade)} caso(s) removido(s)")

    return limpos, ContaminationReport(
        excluded_by_id=por_id,
        excluded_by_similarity=por_similaridade,
        threshold=profile.duplicate_threshold,
        kept=len(limpos),
        checked_against=len(ids),
    )


async def _acceleration(runtime) -> dict:
    try:
        report = await runtime.detect_acceleration()
        return {"using_gpu": report.using_gpu, "warning": report.warning}
    except Exception as exc:  # noqa: BLE001
        return {"using_gpu": None, "warning": f"Deteccao falhou: {exc}"}


# ── judge ────────────────────────────────────────────────────────────────


def cmd_judge(args) -> int:
    from delphi.backends import detect_backend

    try:
        profile = load_profile(Path(args.profile))
    except ProfileError as exc:
        return _fail(str(exc))

    store = _open_run(args.run)
    if store is None:
        return 1
    try:
        manifesto = store.read_manifest()
    except FileNotFoundError as exc:
        return _fail(f"{exc}\nEste run nao foi gerado por `delphi generate`.")

    if not profile.jurors:
        return _fail(
            "O perfil nao declara jurado nenhum. O juri precisa de familias "
            "diferentes dos candidatos e diferentes entre si (spec §6.2)."
        )

    info = detect_backend()
    if info.backend is None:
        return _fail(info.reason or "Sem credencial para o juiz.")

    # Um backend por jurado. Hoje todos saem da mesma deteccao de ambiente; o
    # perfil ja carrega `backend` e `model` por assento para quando houver mais
    # de um provedor configurado.
    backends = {j.key: info.backend for j in profile.jurors}

    membros = [
        PairwiseProtocol(profile.rubric, swap=profile.swap, juror=j.key)
        for j in profile.jurors
    ]
    protocolo = membros[0] if len(membros) == 1 else JuryProtocol(membros)

    manifesto.protocol = {"name": protocolo.name, "swap": profile.swap}
    manifesto.jurors = [j.to_dict() for j in profile.jurors]
    manifesto.rubric_id = profile.rubric.id
    manifesto.rubric_sha256 = profile.rubric.sha256
    try:
        manifesto.validate_for_judge()
    except ManifestIncomplete as exc:
        return _fail(str(exc))
    store.write_manifest(manifesto)

    cache = VerdictCache(Path(args.cache))
    print(f"Julgando {store.root} com {protocolo.name} ({len(profile.jurors)} jurado(s))")

    async def rodar() -> None:
        async for evento in judge(
            store,
            protocolo,
            backends,
            model_keys=profile.model_keys,
            rubric_sha=profile.rubric.sha256,
            cache=cache,
            concurrency=args.concurrency,
        ):
            _print_progress(evento)

    asyncio.run(rodar())
    print(f"\nPronto. Analise com:\n  delphi analyze --run {store.root}\n")
    return 0


# ── analyze ──────────────────────────────────────────────────────────────


def cmd_analyze(args) -> int:
    store = _open_run(args.run)
    if store is None:
        return 1

    if args.preregistration:
        try:
            prereg = load_preregistration(Path(args.preregistration))
        except Exception as exc:  # noqa: BLE001
            return _fail(str(exc))
    elif args.exploratory:
        prereg = Preregistration(
            primary_endpoint="EXPLORATORIO — sem pre-registro",
            tie_handling="categoria-propria",
            notes="Run analisado sem plano pre-registrado. Nao serve para artigo.",
        )
    else:
        return _fail(
            "Sem --preregistration o relatorio nao e gerado. O desfecho primario "
            "tem que estar fixado antes de alguem ver o resultado (spec §8.6).\n"
            "Use --exploratory para um corte que NAO vai para o artigo."
        )

    try:
        relatorio = analyze(
            store, prereg, seed=args.seed, iterations=args.iterations
        )
    except QuickRunRefused as exc:
        return _fail(str(exc))

    write_report(store, relatorio)
    log_analysis(
        store,
        prereg.sha256,
        {"seed": args.seed, "iterations": args.iterations, "exploratory": args.exploratory},
        timestamp=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )

    primario = relatorio["primary_endpoint"]
    boot = primario.get("bootstrap")
    print(f"\nRelatorio: {store.root / 'report.json'}")
    print(f"  observado: {_fmt(primario.get('observed'))}")
    if boot:
        print(f"  IC 95%:    [{_fmt(boot['ci_low'])}, {_fmt(boot['ci_high'])}]")
        corrigido = boot.get("corrected") or (relatorio.get("corrected") or {})
        if isinstance(corrigido, dict) and corrigido.get("estimate") is not None:
            print(f"  corrigido: {_fmt(corrigido['estimate'])}")
    saude = relatorio["judge_health"]
    inc = saude.get("inconsistency") or {}
    print(f"  inconsistencia do juiz: {_fmt(inc.get('rate'))}")
    print(json.dumps({"gold_set": relatorio["gold_set"]["n"]}, ensure_ascii=False))
    return 0


def _fmt(v) -> str:
    return "nao estimavel" if v is None else f"{v:.3f}"


def _print_progress(evento: dict) -> None:
    tipo = evento.get("type")
    if tipo == "start":
        feitos = evento.get("already_done", 0)
        extra = f" ({feitos} ja feitos)" if feitos else ""
        print(f"  {evento.get('total', 0)} itens{extra}")
    elif tipo in ("sample", "verdict"):
        print(f"\r  {evento.get('done', 0)}/{evento.get('total', 0)}", end="", flush=True)
    elif tipo == "done":
        print()


# ── parser ───────────────────────────────────────────────────────────────


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="delphi",
        description="Delphi — avaliacao de modelos de linguagem por julgamento.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate", help="gera as respostas (custa GPU)")
    g.add_argument("--profile", required=True, help="diretorio do perfil")
    g.add_argument("--models", default="models.yaml")
    g.add_argument("--runs-dir", default=str(DEFAULT_RUNS_DIR))
    g.add_argument("--run-id", default=None)
    g.add_argument("--n", type=int, default=None, help="amostras por modelo")
    g.add_argument("--training-ids", default=None, help="arquivo com conversation_id de treino")
    g.add_argument("--training-corpus", default=None, help="corpus para quase-duplicata")
    g.add_argument(
        "--allow-uncontaminated",
        action="store_true",
        help="roda sem checar contaminacao (run EXPLORATORIO)",
    )
    g.add_argument("--quick", action="store_true", help="modo rapido; nao gera tabela de artigo")
    g.add_argument("--force", action="store_true", help="ignora divergencia entre modelos (R9)")
    g.set_defaults(func=cmd_generate)

    j = sub.add_parser("judge", help="julga os pares (custa dinheiro)")
    j.add_argument("--run", required=True)
    j.add_argument("--profile", required=True)
    j.add_argument("--cache", default=str(DEFAULT_CACHE))
    j.add_argument("--concurrency", type=int, default=4)
    j.set_defaults(func=cmd_judge)

    a = sub.add_parser("analyze", help="produz o report.json (nao custa nada)")
    a.add_argument("--run", required=True)
    a.add_argument("--preregistration", default=None)
    a.add_argument("--exploratory", action="store_true")
    a.add_argument("--seed", type=int, default=20260821)
    a.add_argument("--iterations", type=int, default=10_000)
    a.set_defaults(func=cmd_analyze)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))
