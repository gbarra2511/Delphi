"""Coleta do que carimba um run.

Proveniencia e o que separa um historico de experimentos de uma pasta de
numeros orfaos. Tudo aqui degrada em vez de derrubar: um run sem git ainda e
util, um run que nao roda porque `git` nao esta no PATH nao e.
"""

from __future__ import annotations

import hashlib
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from delphi.gguf import read_gguf_header, sha256_file
from delphi.run.schema import ModelFingerprint, RunManifest


def git_state(repo: Path) -> tuple[str, bool]:
    """Devolve `(sha, arvore_suja)`.

    Fora de um repositorio devolve `("", True)`: sem SHA, a unica leitura
    honesta e "nao sei de que codigo isto veio", que merece o mesmo grau de
    desconfianca de uma arvore suja.
    """

    def _git(*args: str) -> str | None:
        try:
            saida = subprocess.run(
                ["git", *args], cwd=repo, capture_output=True, text=True, check=True
            )
        except (subprocess.CalledProcessError, FileNotFoundError, NotADirectoryError):
            return None
        return saida.stdout.strip()

    sha = _git("rev-parse", "HEAD")
    if sha is None:
        return "", True

    return sha, bool(_git("status", "--porcelain"))


def platform_info() -> dict:
    return {
        "os": platform.system(),
        "os_release": platform.release(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "implementation": sys.implementation.name,
    }


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_path(path: Path) -> str:
    """Hash de arquivo ou de diretorio inteiro.

    Para diretorio, os caminhos entram ORDENADOS e o caminho relativo entra no
    hash junto com o conteudo. Sem a ordenacao, o hash de um perfil mudaria
    conforme o sistema de arquivos resolvesse listar; sem o caminho, trocar
    dois arquivos de nome passaria despercebido.
    """
    caminho = Path(path)
    if caminho.is_file():
        return sha256_file(caminho)

    h = hashlib.sha256()
    for item in sorted(p for p in caminho.rglob("*") if p.is_file()):
        h.update(str(item.relative_to(caminho)).encode("utf-8"))
        h.update(item.read_bytes())
    return h.hexdigest()


def fingerprint_model(
    key: str, label: str, ollama_name: str, gguf_path: str | Path
) -> ModelFingerprint:
    caminho = Path(gguf_path)
    header = read_gguf_header(caminho)
    return ModelFingerprint(
        key=key,
        label=label,
        ollama_name=ollama_name,
        gguf_path=str(caminho),
        sha256=sha256_file(caminho),
        architecture=header.architecture,
        quantization=header.quantization,
        # Guardamos o HASH do template, nao o template: ele tem quilobytes e a
        # unica pergunta que importa e se e o mesmo nos dois modelos.
        chat_template_sha256=(
            sha256_text(header.chat_template) if header.chat_template else None
        ),
    )


def check_model_compatibility(fingerprints: list[ModelFingerprint]) -> list[str]:
    """R9: os candidatos precisam diferir apenas pelo treino.

    Base, quantizacao ou chat template divergentes fazem a comparacao medir
    outra coisa — arquitetura, compressao ou formatacao — e a diferenca
    observada deixa de ser atribuivel ao data augmentation.
    """
    if len(fingerprints) < 2:
        return []

    problemas: list[str] = []
    referencia = fingerprints[0]
    campos = (
        ("architecture", "arquitetura"),
        ("quantization", "quantizacao"),
        ("chat_template_sha256", "chat template"),
    )

    for outro in fingerprints[1:]:
        for atributo, nome in campos:
            esperado = getattr(referencia, atributo)
            achado = getattr(outro, atributo)
            if esperado != achado:
                problemas.append(
                    f"{nome} divergente entre '{referencia.key}' e '{outro.key}': "
                    f"{esperado} != {achado}"
                )
    return problemas


def build_manifest(
    *,
    run_id: str,
    models: list[ModelFingerprint],
    generation: dict,
    battery_sha256: str,
    profile_sha256: str,
    contamination,
    acceleration: dict,
    repo: Path,
    quick: bool = False,
    ollama_version: str | None = None,
    assets: list[str] | None = None,
) -> RunManifest:
    """Monta o manifesto colhendo git e plataforma na hora.

    `contamination` e um `ContaminationReport`, tipado de forma frouxa para que
    este modulo nao dependa de `delphi.contamination` — a dependencia util e a
    inversa.

    `assets` segue o mesmo padrao, e por motivo mais forte: e uma lista de
    digests ja colhida pelo chamador em `delphi_app`. Este modulo vive no
    nucleo, que nao pode importar `delphi_app` nem psycopg, entao ele nunca le
    ativo de store nenhum — recebe dado puro.

    Nao chama `validate()`: montar e validar sao passos separados para que o
    chamador possa inspecionar um manifesto incompleto antes de decidir o que
    fazer com ele.
    """
    git_sha, git_dirty = git_state(repo)
    return RunManifest(
        run_id=run_id,
        created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        quick=quick,
        models=models,
        generation=generation,
        battery_sha256=battery_sha256,
        profile_sha256=profile_sha256,
        contamination=contamination.to_dict(),
        git_sha=git_sha,
        git_dirty=git_dirty,
        platform=platform_info(),
        acceleration=acceleration,
        ollama_version=ollama_version,
        # Ordenado e sem repeticao: a lista responde QUAIS ativos a rodada
        # podia mostrar, nao quantas vezes cada um apareceu.
        assets=sorted(set(assets or [])),
    )
