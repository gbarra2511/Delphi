"""CLI dos três estágios: `delphi generate`, `judge`, `analyze`.

Isto existe porque sem ele nada do framework é executável. Os estágios eram
funções de biblioteca que nenhum ponto de entrada chamava — 400 testes verdes e
zero runs possíveis.

Fica em `delphi_app/` e não em `delphi/` de propósito: o CLI precisa do runtime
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
from delphi.export import FORMATS, PREFERENCE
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
from delphi.stages.analyze import (
    QuickRunRefused,
    UnsupportedTieHandling,
    analyze,
    write_report,
)
from delphi.stages.generate import generate
from delphi.protocols.pointwise import PointwiseProtocol
from delphi.routing.loader import (
    MissingStage,
    samples_by_unit,
    slm_confidences,
    sufficiency_labels,
    units_from_run,
)
from delphi.routing.policy import (
    AlwaysLocal,
    AlwaysRemote,
    OraclePolicy,
    RandomPolicy,
    SlmConfidencePolicy,
    apply,
)
from delphi.analysis.deferral import curve_points, deferral_curve, quality_at_budget
from delphi.stages.judge import VerdictCache, judge
from delphi.stages.remote import generate_remote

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
            f"Run not found: {caminho}\n"
            "List available runs with `ls runs/`, or generate a new one with "
            "`delphi generate --profile <profile>`."
        )
        return None


# ── generate ─────────────────────────────────────────────────────────────


def cmd_generate(args) -> int:
    from delphi_app.config import load_config
    from delphi_app.orchestrator import Orchestrator
    from delphi_app.runtime.ollama import OllamaRuntime
    from delphi_app.tools.registry import ToolRegistry

    try:
        profile = load_profile(Path(args.profile))
    except ProfileError as exc:
        return _fail(str(exc))

    try:
        config = load_config(Path(args.models))
    except (FileNotFoundError, ValueError) as exc:
        return _fail(str(exc))

    # Os parametros de geracao vem do PERFIL, nao do models.yaml. O perfil
    # descreve o estudo por completo (spec 1 §3), e o system prompt e parte do
    # estudo — deixar o default do models.yaml prevalecer fazia o modelo
    # responder como outra coisa e ninguem notava, porque o manifesto gravava
    # o do perfil enquanto o runtime usava o outro.
    try:
        config = _config_com_perfil(config, profile)
    except (TypeError, ValueError) as exc:
        return _fail(f"Invalid generation parameters in the profile: {exc}")

    # A compatibilidade e lida ANTES da geracao para que o escopo da conclusao
    # fique explicito. Modelos de arquiteturas diferentes podem ser comparados
    # quanto as respostas; o que nao podem sustentar e a atribuicao causal da
    # diferenca ao data augmentation.
    print("Lendo os headers GGUF...")
    try:
        fingerprints = [
            fingerprint_model(m.key, m.label, m.ollama_name, m.gguf_path)
            for m in config.models
            if m.key in profile.model_keys
        ]
    except Exception as exc:  # noqa: BLE001 — mensagem acionavel, nao stacktrace
        return _fail(f"Falha ao ler GGUF: {exc}")

    divergencias = check_model_compatibility(fingerprints)
    problema_de_identidade = _validate_model_weights(fingerprints, profile.design)
    if problema_de_identidade:
        return _fail(problema_de_identidade)
    if divergencias:
        print("\n".join(f"  ! {d}" for d in divergencias), file=sys.stderr)
        print(
            "  Proceeding with a descriptive response comparison. Do not "
            "attribute the observed difference solely to data augmentation.\n",
            file=sys.stderr,
        )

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
        return _fail("Every case was excluded by the contamination check.")

    # Ambiente.
    runtime = OllamaRuntime()
    # Antes de gerar, nenhum modelo esta carregado e `/api/ps` vem vazio — a
    # deteccao devolve None, que significa "nao sei", nao "sem GPU". So avisa
    # quando ja da para saber; a resposta definitiva vem depois da geracao.
    aceleracao = asyncio.run(_acceleration(runtime))
    if aceleracao.get("using_gpu") is False:
        print(f"  ! {aceleracao.get('warning') or 'Ollama with no GPU.'}", file=sys.stderr)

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
        study_design=profile.design,
    )
    manifesto.rubric_id = profile.rubric.id
    manifesto.rubric_sha256 = profile.rubric.sha256
    manifesto.protocol = {
        "name": "pairwise",
        "swap": profile.swap,
        "criteria": list(profile.rubric.criteria),
        "gold_fraction": profile.gold_fraction,
        "model_divergences": divergencias,
    }
    try:
        manifesto.validate()
    except ManifestIncomplete as exc:
        return _fail(str(exc))
    store.write_manifest(manifesto)

    print(f"Run: {store.root}")
    print(f"  {len(registros)} cases · {args.n or profile.n_samples} samples per model")

    # O perfil e a fonte mais especifica: quando declara ferramentas, elas sao
    # parte do protocolo do estudo. Sem declaracao, usa o mesmo `tools.json`
    # editado pela interface; antes o lote ignorava a tela e voltava sempre as
    # sementes, portanto "Ferramentas" so configurava a conversa, nao o estudo.
    registry = (
        ToolRegistry.from_profile(profile.tools)
        if profile.tools
        else ToolRegistry.load(Path(args.models).resolve().parent / "tools.json")
    )
    # `config`, nao `config.params`: o orquestrador resolve o modelo por chave
    # (`by_key`), o que exige o AppConfig inteiro. Passar so os parametros de
    # geracao rendia AttributeError na primeira mensagem.
    orquestrador = Orchestrator(runtime, config, registry)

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

    # Agora os modelos estao carregados e a pergunta tem resposta. Reescreve o
    # manifesto: gravar `using_gpu: None` faria a analise suprimir os desfechos
    # de latencia como se fosse run em CPU — descartar dado bom em silencio.
    definitiva = asyncio.run(_acceleration(runtime))
    if definitiva.get("using_gpu") is not None:
        manifesto.acceleration = definitiva
        store.write_manifest(manifesto)
        if definitiva["using_gpu"] is False:
            print(f"  ! {definitiva.get('warning')}", file=sys.stderr)

    print(f"\nDone. Judge it with:\n  delphi judge --run {store.root}\n")
    return 0


def _validate_model_weights(fingerprints, design: str) -> str | None:
    """Garante que o desenho declarado corresponde aos bytes selecionados."""
    if len(fingerprints) < 2:
        return None
    pesos_identicos = len({m.sha256 for m in fingerprints}) == 1
    if design == "comparison" and pesos_identicos:
        return (
            "The selected seats contain the same model weights. Use distinct "
            "checkpoints for a comparison, or declare design: identity_control."
        )
    if design == "identity_control" and not pesos_identicos:
        return (
            "The profile declares an identity control, but the selected seats "
            "contain different model weights."
        )
    return None


def _config_com_perfil(config, profile):
    """Sobrepoe os parametros do perfil sobre os do models.yaml.

    O models.yaml aponta ARQUIVOS; o perfil descreve o ESTUDO. Quando os dois
    falam de temperatura ou system prompt, o estudo manda — senao dois perfis
    diferentes produziriam a mesma geracao e a comparacao entre eles nao
    significaria nada.
    """
    from dataclasses import replace

    if not profile.generation:
        return config
    conhecidos = {
        c for c in ("temperature", "top_p", "top_k", "num_ctx", "seed", "system_prompt")
    }
    patch = {k: v for k, v in profile.generation.items() if k in conhecidos}
    return replace(config, params=replace(config.params, **patch))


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
            "Without --training-ids the contamination check does not run, and a "
            "run that declares itself clean without having checked is worse than "
            "no run at all.\n"
            "Pass the file with the conversation_id values used in training, or "
            "--allow-uncontaminated for an EXPLORATORY run (which the analysis "
            "will mark as such)."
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
    print(f"  contamination by id: {len(por_id)} case(s) removed")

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
    from delphi.backends import FAMILY_OF, JudgeError, build_backend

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
        return _fail(f"{exc}\nThis run was not produced by `delphi generate`.")

    if not profile.jurors:
        return _fail(
            "The profile declares no jurors. The jury needs families different "
            "from the candidates and different from each other (spec §6.2)."
        )

    # Um backend por jurado, CADA UM do provedor que o assento declara.
    #
    # Antes, todos recebiam o mesmo backend detectado do ambiente. Isso fazia o
    # juri ser o mesmo modelo respondendo N vezes — erros perfeitamente
    # correlacionados, painel de fachada —, e fazia em silencio: o manifesto
    # registrava `backend: gemini` no assento que na pratica rodou Claude.
    try:
        backends = {j.key: build_backend(j.backend, j.model) for j in profile.jurors}
    except JudgeError as exc:
        return _fail(str(exc))

    familias = {
        j.key: j.family or FAMILY_OF.get(j.backend, j.backend)
        for j in profile.jurors
    }
    repetidas = {f for f in familias.values() if list(familias.values()).count(f) > 1}
    if repetidas and len(profile.jurors) > 1:
        # Aviso, nao erro: um perfil pode querer dois assentos da mesma familia
        # com modelos diferentes para MEDIR a correlacao. O que nao pode e isso
        # acontecer sem ninguem notar.
        print(
            "Warning: repeated families in the jury — "
            + ", ".join(sorted(repetidas))
            + ".\n  Erros correlacionados inflam a concordancia aparente entre "
            "jurados (spec §6.2)."
        )

    membros = [
        PairwiseProtocol(profile.rubric, swap=profile.swap, juror=j.key)
        for j in profile.jurors
    ]
    protocolo = membros[0] if len(membros) == 1 else JuryProtocol(membros)

    manifesto.protocol = {
        "name": protocolo.name,
        "swap": profile.swap,
        "criteria": list(profile.rubric.criteria),
        # A fila humana pertence ao desenho congelado no generate. Se o perfil
        # mudar antes do judge, não se altera retroativamente o orçamento nem a
        # amostra desta rodada.
        "gold_fraction": (manifesto.protocol or {}).get(
            "gold_fraction", profile.gold_fraction
        ),
        # Preserva no artefato a ressalva registrada antes da geracao. O judge
        # atualiza o protocolo, mas nao pode apagar o escopo da inferencia.
        "model_divergences": (manifesto.protocol or {}).get(
            "model_divergences", []
        ),
    }
    # O modelo gravado e o RESOLVIDO, nao o declarado.
    #
    # O perfil pode omitir `model` e receber o default do provedor. Gravar
    # `model: null` deixaria o manifesto dizendo "nao sei qual modelo julgou" —
    # e um default muda com o tempo, entao reler o run em seis meses daria outro
    # juiz sem que nada no artefato registrasse a troca.
    manifesto.jurors = [
        {**j.to_dict(), "model": backends[j.key].model, "family": familias[j.key]}
        for j in profile.jurors
    ]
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
    print(f"\nDone. Analyze it with:\n  delphi analyze --run {store.root}\n")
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
            primary_endpoint="EXPLORATORY — no preregistration",
            tie_handling="excluir",
            notes="Run analyzed with no preregistered plan. Not usable for a paper.",
        )
    else:
        return _fail(
            "Without --preregistration no report is produced. The primary "
            "endpoint has to be fixed before anyone sees the result (spec §8.6).\n"
            "Use --exploratory for a cut that will NOT go into the paper."
        )

    try:
        relatorio = analyze(
            store, prereg, seed=args.seed, iterations=args.iterations
        )
    except (QuickRunRefused, UnsupportedTieHandling) as exc:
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
    print(f"  judge inconsistency: {_fmt(inc.get('rate'))}")
    print(json.dumps({"gold_set": relatorio["gold_set"]["n"]}, ensure_ascii=False))
    return 0


def _fmt(v) -> str:
    return "not estimable" if v is None else f"{v:.3f}"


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


# ── doctor ───────────────────────────────────────────────────────────────


#: O simbolo de cada gravidade. ASCII de proposito: esta saida vai para print de
#: terminal, log de CI e captura de tela colada em chat, e emoji quebra em pelo
#: menos um dos tres.
_SIMBOLO = {"impede": "x", "decida": "?", "avisa": "!", "ok": "."}

#: `impede` e ambiente quebrado; `decida` e bifurcacao. O verbo muda porque a
#: acao muda: "trava" manda procurar o que consertar, e nao ha nada quebrado
#: quando a unica pendencia e escolher entre run publicavel e exploratorio.
_VERBO = {"impede": "blocks", "decida": "decide before"}


def cmd_doctor(args) -> int:
    """Tudo que impede, dito de uma vez, antes de gastar.

    Existe porque os portoes do Delphi eram descobertos EM SERIE: rode, leve a
    recusa da contaminacao, resolva, rode de novo, leve a recusa do pre-registro.
    Cada parede custava uma ida ao terminal para aprender uma regra que a
    plataforma ja sabia desde o comeco.

    **Nunca falha por estar tudo errado.** O codigo de saida e 0 mesmo com
    impedimento, porque isto e um relatorio e nao um portao — o primeiro uso e
    justamente com tudo por configurar. Sai diferente de zero so quando nao deu
    para PRODUZIR o relatorio (perfil ilegivel, bateria ausente).
    """
    from delphi_app.config import load_config
    from delphi_app.setup import Slot, diagnose_slots
    from delphi_app.prontidao import (
        avaliar,
        coletar_modelos_do_ollama,
        credenciais_configuradas,
    )

    try:
        profile = load_profile(Path(args.profile))
    except ProfileError as exc:
        return _fail(str(exc))

    try:
        config = load_config(Path(args.models))
    except (FileNotFoundError, ValueError) as exc:
        return _fail(str(exc))

    casos = load_battery(profile.battery_path)
    if not casos:
        return _fail(f"Bateria vazia ou ausente: {profile.battery_path}")

    modelos = [m for m in config.models if m.key in profile.model_keys]
    diagnostico = diagnose_slots(
        [Slot(m.key, m.label, m.ollama_name, m.gguf_path) for m in modelos]
    )
    prontidao = avaliar(
        perfil=profile,
        casos=len(casos),
        modelos=modelos,
        modelos_no_ollama=asyncio.run(coletar_modelos_do_ollama()),
        credenciais=credenciais_configuradas(),
        tem_training_ids=bool(args.training_ids),
        tem_preregistro=bool(args.preregistration),
        incompatibilidades_modelos=diagnostico.divergences,
        falhas_modelos=diagnostico.read_errors,
    )

    print(f"\nStudy: {profile.name}  ({len(casos)} cases)\n")

    for c in prontidao.checagens:
        verbo = _VERBO.get(c.gravidade)
        onde = f"  [{verbo} {c.etapa}]" if c.etapa and verbo else ""
        print(f"  {_SIMBOLO.get(c.gravidade, '?')} {c.titulo}{onde}")
        if c.acao:
            print(f"      -> {c.acao}")

    if not prontidao.checagens:
        print("  . all clear")

    o = prontidao.orcamento
    print("\n  Size of the study")
    print(f"    {o.geracoes:>6} local generations     GPU, which is time")
    print(f"    {o.chamadas_de_juiz:>6} judge calls           usually costs money")
    print(f"    {o.pares_para_anotar:>6} pairs to label        your own work")

    # A ordem e a do PIPELINE, nao a alfabetica: a pergunta e "ate onde da para
    # ir hoje", e isso e uma sequencia.
    print("\n  Right now:")
    for etapa in ("generate", "judge", "analyze"):
        if not prontidao.pode_rodar(etapa):
            print(f"    {etapa:<10} blocked")
            continue
        pendentes = prontidao.decisoes_de(etapa)
        if pendentes:
            print(f"    {etapa:<10} ready, once you decide: {pendentes[0].codigo}")
        else:
            print(f"    {etapa:<10} ready")
    print()
    return 0


# ── export ───────────────────────────────────────────────────────────────


def cmd_export(args) -> int:
    """Os pares de preferência do run, no formato que uma biblioteca de treino lê.

    **Sem `--out`, escreve em stdout**, e é por isso que o resumo vai para
    stderr: `delphi export ... > pares.jsonl` tem de produzir um JSONL válido, e
    uma linha de resumo no meio do arquivo o quebraria — silenciosamente, porque
    o arquivo continuaria carregando até a linha ruim.

    O resumo não é enfeite. Quem exporta 200 pares e recebe 160 sem saber por quê
    treina achando que tem 200, e o que falta não é amostra aleatória: é
    exatamente a região onde o juiz se contradisse.
    """
    from delphi.export import EXCLUSION_REASONS, UnknownFormat, export_preferences

    store = _open_run(args.run)
    if store is None:
        return 1

    try:
        registros, relatorio = export_preferences(store, fmt=args.format)
    except UnknownFormat as exc:
        return _fail(str(exc))

    linhas = "".join(
        json.dumps(r, ensure_ascii=False) + "\n" for r in registros
    )
    if args.out:
        destino = Path(args.out)
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(linhas, encoding="utf-8")
    else:
        sys.stdout.write(linhas)

    _imprimir_exportacao(relatorio, EXCLUSION_REASONS, destino=args.out)
    return 0


def _imprimir_exportacao(relatorio, motivos: dict, *, destino: str | None) -> None:
    """O resumo, sempre em stderr. Ver `cmd_export` para o porquê."""
    print(f"\n{relatorio.records} record(s) · {relatorio.pairs} pair(s)", file=sys.stderr)
    for fonte, quantos in relatorio.by_source.items():
        print(f"  {quantos:>6}  from {fonte}", file=sys.stderr)

    peso = relatorio.weight
    if peso.value is None:
        # O aviso que impede o pior desfecho deste comando: treinar em par
        # sintético como se fosse padrão-ouro porque ninguém mediu o juiz.
        print(
            f"\n  ! Synthetic pairs carry weight: null — {peso.explanation}.",
            file=sys.stderr,
        )
    else:
        print(
            f"\n  weight of the synthetic pairs: {peso.value} "
            f"({peso.explanation}, n={peso.units})",
            file=sys.stderr,
        )

    if relatorio.excluded:
        print(f"\n  {relatorio.total_excluded} excluded:", file=sys.stderr)
        for motivo, quantos in relatorio.excluded.items():
            print(f"  {quantos:>6}  {motivo}", file=sys.stderr)
            print(f"          {motivos.get(motivo, '')}", file=sys.stderr)

    if destino:
        print(f"\nWritten to {destino}\n", file=sys.stderr)
    else:
        print(file=sys.stderr)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="delphi",
        description="Delphi — evaluating language models by judgment.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate", help="generate the answers (costs GPU)")
    g.add_argument("--profile", required=True, help="profile directory")
    g.add_argument("--models", default="models.yaml")
    g.add_argument("--runs-dir", default=str(DEFAULT_RUNS_DIR))
    g.add_argument("--run-id", default=None)
    g.add_argument("--n", type=int, default=None, help="samples per model")
    g.add_argument("--training-ids", default=None, help="file with the training conversation_id values")
    g.add_argument("--training-corpus", default=None, help="corpus for near-duplicate checking")
    g.add_argument(
        "--allow-uncontaminated",
        action="store_true",
        help="run without the contamination check (EXPLORATORY run)",
    )
    g.add_argument("--quick", action="store_true", help="quick mode; does not produce a paper table")
    g.add_argument(
        "--force",
        action="store_true",
        help="deprecated compatibility flag; model divergences are recorded as warnings",
    )
    g.set_defaults(func=cmd_generate)

    j = sub.add_parser("judge", help="judge the pairs (costs money)")
    j.add_argument("--run", required=True)
    j.add_argument("--profile", required=True)
    j.add_argument("--cache", default=str(DEFAULT_CACHE))
    j.add_argument("--concurrency", type=int, default=4)
    j.set_defaults(func=cmd_judge)

    lb = sub.add_parser("label", help="label sufficiency per message (costs money)")
    lb.add_argument("--run", required=True)
    lb.add_argument("--profile", required=True)
    lb.add_argument("--cache", default=str(DEFAULT_CACHE))
    lb.add_argument("--concurrency", type=int, default=4)
    lb.set_defaults(func=cmd_label)

    rm = sub.add_parser("remote", help="generate the remote answers (costs money)")
    rm.add_argument("--run", required=True)
    rm.add_argument("--profile", required=True)
    rm.add_argument("--concurrency", type=int, default=4)
    rm.add_argument("--max-tokens", type=int, default=1024)
    rm.add_argument(
        "--system",
        default="Responda a mensagem do cliente de forma objetiva e correta.",
    )
    rm.set_defaults(func=cmd_remote)

    rt = sub.add_parser("route", help="the deferral curve (costs nothing)")
    rt.add_argument("--run", required=True)
    rt.add_argument("--profile", required=True)
    rt.add_argument("--local", default=None, help="key of the local model; defaults to the first")
    rt.add_argument("--budget", type=float, default=0.30, help="orcamento de escalacao")
    rt.add_argument("--seed", type=int, default=20260824)
    rt.add_argument("--iterations", type=int, default=2000)
    rt.add_argument("--exploratory", action="store_true")
    rt.set_defaults(func=cmd_route)

    a = sub.add_parser("analyze", help="produce report.json (costs nothing)")
    a.add_argument("--run", required=True)
    a.add_argument("--preregistration", default=None)
    a.add_argument("--exploratory", action="store_true")
    a.add_argument("--seed", type=int, default=20260821)
    a.add_argument("--iterations", type=int, default=10_000)
    a.set_defaults(func=cmd_analyze)

    ex = sub.add_parser(
        "export", help="the preference pairs, ready for training (costs nothing)"
    )
    ex.add_argument("--run", required=True)
    # `dest="format"` porque `as` é palavra reservada: sem isto o valor cairia em
    # `args.as`, que não é acessível de dentro do Python.
    ex.add_argument(
        "--as",
        dest="format",
        default=PREFERENCE,
        choices=list(FORMATS),
        help="TRL format of the records",
    )
    ex.add_argument(
        "--out", default=None, help="destination file; without it, stdout"
    )
    ex.set_defaults(func=cmd_export)

    dr = sub.add_parser(
        "doctor", help="what happens if I run this study now (costs nothing)"
    )
    dr.add_argument("--profile", required=True, help="profile directory")
    dr.add_argument("--models", default="models.yaml")
    dr.add_argument("--training-ids", default=None)
    dr.add_argument("--preregistration", default=None)
    dr.set_defaults(func=cmd_doctor)

    db = sub.add_parser("db", help="the database, when there is one")
    db_sub = db.add_subparsers(dest="db_cmd", required=True)

    db_status = db_sub.add_parser("status", help="read-only; never changes anything")
    db_status.set_defaults(func=cmd_db_status)

    db_migrate = db_sub.add_parser("migrate", help="apply pending migrations")
    db_migrate.set_defaults(func=cmd_db_migrate)

    db_catalog = db_sub.add_parser(
        "import-catalog", help="import a property CSV as the active snapshot"
    )
    db_catalog.add_argument("--csv", default="catalogo_imoveis.csv")
    db_catalog.set_defaults(func=cmd_db_import_catalog)

    # Nao existem `db reset`, `db seed` nem `db drop`. Sao destrutivos ou
    # dependem de dominio, e um comando que apaga o banco a um `--help` de
    # distancia do que voce queria rodar e um acidente esperando acontecer.

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


# ── label ────────────────────────────────────────────────────────────────


def cmd_label(args) -> int:
    """Rotula suficiencia de cada resposta, por mensagem e por modelo."""
    from delphi.backends import detect_backend

    try:
        profile = load_profile(Path(args.profile))
    except ProfileError as exc:
        return _fail(str(exc))

    if profile.sufficiency_rubric is None:
        return _fail(
            "The profile has no `rubrica-suficiencia.yaml`.\n"
            "It answers a different question from the pairwise rubric — 'is this "
            "answer enough?' rather than 'which of the two is better?' — and "
            "reusing the pairwise one would judge something else."
        )

    store = _open_run(args.run)
    if store is None:
        return 1

    info = detect_backend()
    if info.backend is None:
        return _fail(info.reason or "No credential for the judge.")

    modelos = list(profile.model_keys)
    if profile.remote:
        modelos.append(profile.remote.key)

    protocolo = PointwiseProtocol(profile.sufficiency_rubric, juror="j1")
    cache = VerdictCache(Path(args.cache))
    print(f"Rotulando {store.root} — modelos: {', '.join(modelos)}")

    async def rodar() -> None:
        async for evento in judge(
            store,
            protocolo,
            {"j1": info.backend},
            model_keys=modelos,
            rubric_sha=profile.sufficiency_rubric.sha256,
            cache=cache,
            concurrency=args.concurrency,
        ):
            _print_progress(evento)

    asyncio.run(rodar())
    print(f"\nDone. Generate the remote side with:\n  delphi remote --run {store.root} --profile {args.profile}\n")
    return 0


# ── remote ───────────────────────────────────────────────────────────────


def cmd_remote(args) -> int:
    """Gera a resposta do destino remoto para cada mensagem."""
    from delphi.backends import detect_backend

    try:
        profile = load_profile(Path(args.profile))
    except ProfileError as exc:
        return _fail(str(exc))

    if profile.remote is None:
        return _fail(
            "The profile declares no `remote`. With no remote target there is "
            "nothing to route — and its price table is what makes the saving "
            "verifiable."
        )

    store = _open_run(args.run)
    if store is None:
        return 1

    # A MESMA resolucao que o Relay usa. Isto chamava `detect_backend()` direto,
    # ignorando o `backend` declarado no perfil — entao o lote rodava com
    # qualquer credencial enquanto a tela exigia a exata. Duas respostas para a
    # mesma pergunta.
    from delphi.backends import resolver_remoto

    info = resolver_remoto(profile.remote.backend, profile.remote.model)
    if info.backend is None:
        return _fail(info.reason or "No credential for the remote target.")

    sistema = profile.generation.get("system_prompt") or args.system
    if info.substituiu:
        # Em stderr e antes de gastar: a identidade do destino remoto e parte da
        # medicao, e descobri-la lendo o artefato depois e descobrir tarde.
        print(
            f"  ! O perfil pede '{info.substituiu}' e esta maquina tem "
            f"{info.label}. E ele que vai responder.",
            file=sys.stderr,
        )
    print(f"Gerando remoto ({info.label} · {info.model}) em {store.root}")

    async def rodar() -> None:
        async for evento in generate_remote(
            store,
            info.backend,
            model_key=profile.remote.key,
            system=sistema,
            concurrency=args.concurrency,
            max_tokens=args.max_tokens,
        ):
            _print_progress(evento)

    asyncio.run(rodar())
    print(f"\nDone. Trace the curve with:\n  delphi route --run {store.root} --profile {args.profile}\n")
    return 0


# ── route ────────────────────────────────────────────────────────────────

#: Limiares varridos para as politicas parametrizaveis. Denso o bastante para
#: interpolar o desfecho primario sem inventar, esparso o bastante para o
#: bootstrap nao virar minutos.
SWEEP = [i / 20 for i in range(21)]


def cmd_route(args) -> int:
    """A curva de deferral com os baselines. Nao custa nada e e repetivel."""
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
        return _fail(f"{exc}\nThis run was not produced by `delphi generate`.")
    if manifesto.quick and not args.exploratory:
        return _fail(
            f"Run '{manifesto.run_id}' was generated in quick mode and does not "
            "support a paper table. Use --exploratory for a cut that will NOT go "
            "into the paper."
        )

    if profile.remote is None:
        return _fail("The profile declares no `remote`.")

    # A curva de deferimento e sobre CUSTO por taxa de escalacao: sem tabela de
    # preco nao ha eixo vertical. O perfil pode declarar destino sem afirmar
    # custo — e valido para rotear ao vivo —, e este comando e o unico lugar em
    # que a ausencia impede o trabalho, entao e aqui que ela e dita.
    if profile.remote.price is None:
        return _fail(
            "The profile's `remote` declares no `price`, and the deferral curve "
            "reports cost saved per escalation rate. Add `price` with "
            "input_per_mtok, output_per_mtok, source and retrieved_at."
        )

    local_key = args.local or profile.model_keys[0]
    remote_key = profile.remote.key

    unidades = units_from_run(store)
    rotulos = sufficiency_labels(store)

    try:
        _exigir_estagios(unidades, rotulos, local_key, remote_key, args)
    except MissingStage as exc:
        return _fail(str(exc))

    amostras = samples_by_unit(store)
    politicas = _politicas(rotulos, local_key, remote_key, store, args.seed)

    resultado: dict = {"local": local_key, "remote": remote_key, "policies": {}}
    for nome, (factory, limiares) in politicas.items():
        curva = deferral_curve(
            unidades, factory, limiares, rotulos,
            local_key=local_key, remote_key=remote_key,
            seed=args.seed, iterations=args.iterations,
            samples_by_unit=amostras, remote_table=profile.remote.price,
        )
        if curva is None:
            continue
        resultado["policies"][nome] = curva
        no_orcamento = quality_at_budget(curva, args.budget)
        if no_orcamento:
            resultado["policies"][nome]["at_budget"] = no_orcamento

    if not resultado["policies"]:
        return _fail(
            "No curve produced. With fewer than two conversations the bootstrap "
            "has nothing to resample."
        )

    # As decisoes da configuracao REPORTADA — nao de cada ponto da varredura.
    for nome, (factory, limiares) in politicas.items():
        if nome in resultado["policies"]:
            store.write_decisions(nome, apply(factory(limiares[0]), unidades))

    _imprimir_curva(resultado, args.budget)
    caminho = store.root / "deferral.json"
    caminho.write_text(json.dumps(resultado, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nCurva: {caminho}\n")
    return 0


def _exigir_estagios(unidades, rotulos, local_key, remote_key, args) -> None:
    if not unidades:
        raise MissingStage("Run with no frozen cases.")
    if not rotulos:
        raise MissingStage(
            "No sufficiency labels. Run this first:\n"
            f"  delphi label --run {args.run} --profile {args.profile}"
        )
    com_remoto = sum(1 for r in rotulos.values() if remote_key in r)
    if com_remoto == 0:
        raise MissingStage(
            "No message carries a label for the remote target. Without it, every "
            "escalating baseline has no answer to deliver — and assuming the "
            "remote always solves it would inflate the curve.\n"
            f"  delphi remote --run {args.run} --profile {args.profile}\n"
            f"  delphi label  --run {args.run} --profile {args.profile}"
        )
    com_local = sum(1 for r in rotulos.values() if local_key in r)
    if com_local == 0:
        raise MissingStage(f"No message carries a label for the local model '{local_key}'.")


def _politicas(rotulos, local_key, remote_key, store, seed) -> dict:
    """As cinco politicas de baseline, com os limiares de cada uma."""
    saida = {
        "sempre-local": (lambda _t: AlwaysLocal(), [None]),
        "sempre-remoto": (lambda _t: AlwaysRemote(), [None]),
        "aleatorio": (lambda t: RandomPolicy(t, seed=seed), SWEEP),
        "oraculo": (
            lambda _t: OraclePolicy(rotulos, local=local_key, remote=remote_key),
            [None],
        ),
    }
    confiancas = slm_confidences(store, local_key)
    if confiancas:
        saida["confianca-slm"] = (
            lambda t: SlmConfidencePolicy(confiancas, threshold=t),
            SWEEP,
        )
    return saida


def _imprimir_curva(resultado: dict, orcamento: float) -> None:
    print(f"\n{'politica':<16} {'escala':>8} {'qualidade':>10} {'IC 95%':>18} {'US$':>9}")
    for nome, curva in resultado["policies"].items():
        no_orcamento = curva.get("at_budget")
        if no_orcamento:
            q = no_orcamento["quality"]
            baixo, alto = no_orcamento["quality_ci_low"], no_orcamento["quality_ci_high"]
            taxa = orcamento
            dinheiro = no_orcamento["money"]
        else:
            p = curva["points"][0]
            q, taxa, dinheiro = p["quality"], p["escalation_rate"], p["money"]
            baixo, alto = p["quality_ci_low"], p["quality_ci_high"]
        faixa = f"[{baixo:.3f}, {alto:.3f}]" if baixo is not None else "—"
        print(f"{nome:<16} {taxa:>8.3f} {q:>10.3f} {faixa:>18} {dinheiro:>9.4f}")


# ── db ───────────────────────────────────────────────────────────────────────
#
# `status` nunca muda nada; `migrate` aplica o que falta sob o mesmo advisory
# lock do startup; `import-catalog` promove explicitamente um snapshot validado.
# Nenhum deles apaga banco ou tabela.


def _rodar(corrotina):
    """Ponte para o mundo sincrono da CLI.

    A fundacao e assincrona porque as rotas que gravam sao `async def` com
    `yield`. A CLI nao tem event loop, entao ela abre um so para o comando.
    """
    import asyncio

    return asyncio.run(corrotina)


def _runtime():
    import os

    from delphi_app.store.runtime import StoreRuntime
    from delphi_app.store.settings import StoreSettings

    return StoreRuntime(StoreSettings.from_env(dict(os.environ)))


def cmd_db_status(args) -> int:
    from delphi_app.store.settings import ConfiguracaoInvalida

    try:
        runtime = _runtime()
    except ConfiguracaoInvalida as exc:
        return _fail(str(exc))

    async def ver():
        try:
            return await runtime.start()
        finally:
            await runtime.stop()

    status = _rodar(ver())

    print(f"state:    {status.state}")
    if status.state == "filesystem":
        # Nao e erro, e nao vale codigo de saida diferente de zero: e o modo de
        # quem ainda nao precisa de banco, e o comando existe para dizer isso.
        print("backend:  on-disk (DELPHI_DATABASE_URL is not set)")
        return 0

    print(f"database: {runtime.settings.mascarada}")
    print(f"version:  {status.current_version} of {status.latest_version}")
    if status.reason:
        print(f"reason:   {status.reason}")
    pendentes = (status.latest_version or 0) - (status.current_version or 0)
    if pendentes > 0:
        print(f"pending:  {pendentes} migration(s)")

    # `status` e read-only, entao ele RELATA em vez de julgar: so estado
    # inequivocamente quebrado sai diferente de zero, para servir de healthcheck.
    return 0 if status.serve else 1


def cmd_db_migrate(args) -> int:
    from delphi_app.store.settings import ConfiguracaoInvalida

    try:
        runtime = _runtime()
    except ConfiguracaoInvalida as exc:
        return _fail(str(exc))

    if not runtime.settings.enabled:
        # Migrar sem banco nao e no-op silencioso: quem digitou isto esperava um
        # banco, e o mais provavel e que a variavel nao esteja no ambiente deste
        # shell.
        return _fail(
            "DELPHI_DATABASE_URL is not set; there is no database to migrate. "
            "Bring one up with `docker compose up -d db` and export the URL, "
            "or configure it on the Storage screen."
        )

    async def migrar():
        try:
            # `start()` ja aplica as pendencias sob o lock, e republica o estado
            # depois de conferir. Um caminho separado aqui divergiria do do boot
            # no dia em que um dos dois mudasse.
            return await runtime.start()
        finally:
            await runtime.stop()

    status = _rodar(migrar())

    print(f"state:    {status.state}")
    print(f"version:  {status.current_version} of {status.latest_version}")
    if status.reason:
        print(f"reason:   {status.reason}")

    if status.state != "ready":
        return _fail(f"migration did not complete: {status.state}")
    return 0


def cmd_db_import_catalog(args) -> int:
    """Importa e promove um snapshot completo, com proveniencia e validacao."""
    from delphi_app.store.catalog import PgCatalogRepository, parse_csv
    from delphi_app.store.settings import ConfiguracaoInvalida

    csv_path = Path(args.csv)
    if not csv_path.is_file():
        return _fail(f"Catalog CSV not found: {csv_path}")
    try:
        runtime = _runtime()
    except ConfiguracaoInvalida as exc:
        return _fail(str(exc))
    if not runtime.settings.enabled:
        return _fail(
            "DELPHI_DATABASE_URL is not set; catalog import requires PostgreSQL."
        )

    try:
        parsed = parse_csv(csv_path)
    except (OSError, ValueError) as exc:
        return _fail(f"Invalid catalog CSV: {exc}")

    async def importar():
        try:
            status = await runtime.start()
            if status.state != "ready" or runtime.database() is None:
                return status, None
            report = await PgCatalogRepository(runtime.database()).import_snapshot(
                parsed, csv_path=csv_path
            )
            return status, report
        finally:
            await runtime.stop()

    status, report = _rodar(importar())
    if report is None:
        return _fail(
            f"catalog import did not start: {status.state}"
            + (f" ({status.reason})" if status.reason else "")
        )
    print(f"snapshot:  {report.snapshot_id}")
    print(f"accepted:  {report.accepted_count}")
    print(f"rejected:  {report.rejected_count}")
    print(f"sha256:    {report.csv_hash}")
    print(f"corrected: {report.location_corrected_count} location(s)")
    return 0
