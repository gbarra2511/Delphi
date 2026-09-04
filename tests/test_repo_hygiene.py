"""Guarda contra vazamento de dados e pesos no repositorio publico."""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
    )
    return out.stdout.splitlines()


def test_no_gguf_is_tracked():
    assert [f for f in _tracked_files() if f.endswith(".gguf")] == []


def test_no_jsonl_is_tracked():
    assert [f for f in _tracked_files() if f.endswith(".jsonl")] == []


def test_no_models_yaml_is_tracked():
    """models.yaml aponta para caminhos da maquina local."""
    assert "models.yaml" not in _tracked_files()


def test_only_example_scenario_is_tracked():
    assert [f for f in _tracked_files() if f.startswith("scenarios/")] == [
        "scenarios/example.json"
    ]


def test_gitignore_blocks_the_dangerous_patterns():
    content = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for pattern in ("*.gguf", "*.jsonl", "data/", "models.yaml"):
        assert pattern in content, f"padrao ausente no .gitignore: {pattern}"


def test_readme_exists_and_mentions_ollama():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Ollama" in readme
    assert "uv" in readme


def test_gitignore_blocks_runs_and_the_morada_profile():
    """runs/ contem copias de casos, texto gerado e anotacoes humanas.

    E um vetor de vazamento que a v1 nao tinha (spec §9.3).
    """
    content = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for pattern in ("runs/", "profiles/*"):
        assert pattern in content, f"padrao ausente no .gitignore: {pattern}"


def test_no_run_artifact_is_tracked():
    assert [f for f in _tracked_files() if f.startswith("runs/")] == []


def test_only_ficticious_profiles_are_tracked():
    """Perfil de estudo carrega caso derivado de dataset real.

    So perfil FICTICIO de ponta a ponta e versionado — a Aurora Fibra nao
    existe, e os imoveis dos perfis Morada tambem nao. Nenhum deles deriva de
    dado real de cliente.
    """
    permitidos = (
        "profiles/delphi/",
        "profiles/morada/",
        "profiles/morada-controle/",
        "profiles/morada-poc/",
        # Recorte de quatro casos de `morada` para a rotulagem cega ao vivo.
        # Mesmo imovel ficticio, nenhum dado de cliente.
        "profiles/morada-demo/",
    )
    perfis = [f for f in _tracked_files() if f.startswith("profiles/")]
    assert all(f.startswith(permitidos) for f in perfis), perfis


def test_no_real_client_api_surface_in_the_tree():
    """Nome de ferramenta de cliente e superficie de API dele.

    O levantamento do dataset esta em `data/`, gitignored, e diz "nao commitar,
    nao colar em issue publica". A arvore versionada segue a mesma regra —
    ferramentas de estudo real vivem no PERFIL, fora do git.
    """
    import subprocess

    # Montados em tempo de execucao de proposito: escritos literais, o proprio
    # teste apareceria no grep e reprovaria a si mesmo.
    proibidos = (
        "search" + "Properties",
        "update" + "_lead_data",
        "getProperties" + "Details",
    )
    achados = []
    for termo in proibidos:
        out = subprocess.run(
            ["git", "grep", "-l", termo, "--", "src/", "tests/", "profiles/"],
            cwd=ROOT, capture_output=True, text=True,
        )
        if out.stdout.strip():
            achados.append(f"{termo}: {out.stdout.strip()}")
    assert achados == [], "superficie de API de cliente na arvore: " + "; ".join(achados)


# ── o inverso: o que DEVERIA estar versionado e nao esta ─────────────────
#
# Os testes acima impedem vazamento. Este impede o erro oposto, que e mais
# silencioso: uma regra do .gitignore engolir codigo-fonte.
#
# Aconteceu de verdade. A linha `runs/`, sem barra inicial, casa com qualquer
# diretorio chamado `runs` em QUALQUER profundidade — e levou junto a feature
# `frontend/src/features/runs/` inteira. O `git add -A` a pulou sem dizer nada,
# os commits pareciam completos, e quem clonou recebeu um `routes.tsx`
# importando arquivos inexistentes.
#
# Nada local acusa: os arquivos estao no disco, entao `tsc`, `pytest` e
# `npm run build` passam. So um clone limpo revelaria — ou este teste.

#: Onde mora codigo-fonte. Diretorios de build e dependencia ficam de fora.
_FONTES = ("src", "frontend/src", "tests", "scripts")
_EXTENSOES = (".py", ".ts", ".tsx", ".css", ".js")
_IGNORADOS_DE_PROPOSITO = ("node_modules", "__pycache__", "dist", ".venv")


def _arquivos_de_fonte() -> list[Path]:
    saida: list[Path] = []
    for raiz in _FONTES:
        base = ROOT / raiz
        if not base.is_dir():
            continue
        for caminho in base.rglob("*"):
            if caminho.suffix not in _EXTENSOES or not caminho.is_file():
                continue
            if any(parte in _IGNORADOS_DE_PROPOSITO for parte in caminho.parts):
                continue
            saida.append(caminho)
    return saida


def test_no_source_file_is_swallowed_by_gitignore():
    """Uma regra de ignore nao pode comer codigo-fonte.

    O modo de falha e pior que um erro: e a AUSENCIA de um erro. Tudo passa
    localmente, e o repositorio publicado nao compila.
    """
    fontes = _arquivos_de_fonte()
    assert fontes, "nao achei fonte nenhuma — o teste esta olhando no lugar errado"

    relativos = [str(p.relative_to(ROOT)) for p in fontes]
    out = subprocess.run(
        ["git", "check-ignore", "--stdin"],
        cwd=ROOT,
        input="\n".join(relativos),
        capture_output=True,
        text=True,
    )
    engolidos = [linha for linha in out.stdout.splitlines() if linha.strip()]
    assert engolidos == [], (
        "arquivos de codigo ignorados pelo .gitignore:\n  "
        + "\n  ".join(engolidos)
        + "\n\nProvavelmente uma regra sem barra inicial casando em profundidade. "
        "Ancore a regra na raiz (`/runs/` em vez de `runs/`)."
    )


def test_every_source_file_is_tracked():
    """Ignorado e uma causa; nao-rastreado e o sintoma que chega ao GitHub.

    Um arquivo pode escapar do `.gitignore` e mesmo assim nunca ter sido
    adicionado. Este teste falha com o nome dele em vez de deixar a descoberta
    para o proximo `git clone`.
    """
    rastreados = set(_tracked_files())
    faltando = sorted(
        str(p.relative_to(ROOT))
        for p in _arquivos_de_fonte()
        if str(p.relative_to(ROOT)) not in rastreados
    )
    assert faltando == [], (
        "codigo-fonte fora do versionamento:\n  " + "\n  ".join(faltando)
    )


# ── o README nao pode citar o que nao existe ─────────────────────────────
#
# Ele mandava `delphi analyze --preregistration plano.yaml`, e `plano.yaml`
# nunca existiu. Quem seguiu o passo a passo bateu num erro na ultima etapa,
# depois de ja ter pago GPU e API. Documentacao apodrece em silencio porque
# nada a executa — entao estes testes a executam.

import re


def _readme() -> str:
    return (ROOT / "README.md").read_text(encoding="utf-8")


def test_every_repo_file_the_readme_cites_exists():
    """Caminhos citados em crase ou em link markdown precisam existir.

    So checamos o que PARECE caminho deste repositorio — com barra ou com
    extensao conhecida. `qwen3:4b` e `models.yaml` do exemplo de outra maquina
    ficam de fora por construcao.
    """
    texto = _readme()

    candidatos: set[str] = set()
    # `caminho/arquivo.ext` em crase
    candidatos.update(re.findall(r"`([\w./-]+\.(?:yaml|json|md|py|ts|tsx|txt))`", texto))
    # links markdown relativos
    candidatos.update(re.findall(r"\]\((?!https?:)([\w./-]+)\)", texto))

    ignorar = {
        # Arquivos que o USUARIO cria seguindo o passo a passo, nao o repo.
        "models.yaml", "preregistro.yaml", "treino.txt", "tools.json",
        "bateria.json", "profile.yaml", "contexto.md", "rubrica.yaml",
        "rubrica-suficiencia.yaml", "ferramentas.json",
        # Saidas de run. Existem DENTRO de `runs/<id>/`, nunca na raiz — e a
        # lista estava incompleta: `deferral.json` e `decisions.jsonl` sao
        # gravados pelo `route` do mesmo jeito que `report.json` pelo `analyze`,
        # e o teste os acusava como citacao quebrada quando o README passou a
        # mencionar de onde vem a curva.
        "report.json", "manifest.json", "cases.jsonl", "samples.jsonl",
        "verdicts.jsonl", "annotations.jsonl", "deferral.json",
        "decisions.jsonl",
    }

    faltando = sorted(
        c for c in candidatos if c not in ignorar and not (ROOT / c).exists()
    )
    assert faltando == [], (
        "o README cita arquivos que nao existem:\n  " + "\n  ".join(faltando)
    )


def test_every_cli_subcommand_the_readme_shows_is_real():
    """`delphi <sub>` no README tem que ser um subcomando de verdade."""
    from delphi_app.__main__ import PIPELINE

    # Posicao de COMANDO, nao qualquer ocorrencia da palavra: `delphi (\w+)`
    # solto casava `cp -r profiles/delphi profiles/meu-estudo` e acusava um
    # subcomando chamado "profiles".
    citados = set(
        re.findall(r"(?:^|\n)\s*(?:uv run )?delphi (\w+)", _readme())
    )

    desconhecidos = sorted(c for c in citados if c not in PIPELINE)
    assert desconhecidos == [], (
        f"subcomandos citados que nao existem: {desconhecidos}. "
        f"Reais: {sorted(PIPELINE)}"
    )


def test_the_example_preregistration_actually_loads():
    """O passo a passo manda copiar este arquivo — ele precisa carregar.

    Sem isto, um campo renomeado no `Preregistration` deixaria o exemplo
    invalido e ninguem saberia ate alguem tentar usa-lo.
    """
    from delphi.analysis.preregistration import load_preregistration

    prereg = load_preregistration(ROOT / "preregistro.example.yaml")
    assert prereg.primary_endpoint.strip(), "o exemplo precisa de desfecho primario"
    assert prereg.sha256


def test_every_npm_script_the_readme_shows_exists():
    import json as _json

    pkg = _json.loads((ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
    citados = set(re.findall(r"npm --prefix frontend run ([\w:]+)", _readme()))
    faltando = sorted(c for c in citados if c not in pkg.get("scripts", {}))
    assert faltando == [], f"scripts npm citados que nao existem: {faltando}"
