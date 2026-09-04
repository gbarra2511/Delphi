"""Colocar um modelo para rodar — o passo zero da plataforma.

Antes disto, o unico caminho era editar `models.yaml` a mao, adivinhar o
caminho do `.gguf` e descobrir o erro so quando o servidor recusava subir. Este
modulo existe para que a pergunta "como eu comeco?" tenha resposta na tela.

Tres origens de modelo, e as tres terminam no MESMO lugar — um caminho de
arquivo `.gguf` no disco:

1. **Ja esta no Ollama.** O modelo foi registrado antes; resolvemos o blob.
2. **Baixar do registry.** `POST /api/pull`, com progresso; depois resolvemos
   o blob igual ao caso 1.
3. **Arquivo local.** O caminho vem de quem esta configurando.

A convergencia importa: `fingerprint_model` exige o `.gguf` para calcular o
sha256 e ler arquitetura, quantizacao e template do header — e e disso que sai
a checagem R9, que recusa comparar modelos que diferem em algo que nao e
treino. Um modelo baixado que nao resolvesse para um arquivo entraria no estudo
sem proveniencia, e a recusa nao teria como acontecer.

**Nao usamos `POST /api/create` para importar `.gguf` do disco.** A rota exige
enviar o arquivo inteiro como blob por HTTP antes de referencia-lo pelo digest
— gigabytes atravessando o loopback para chegar a um arquivo que ja esta na
mesma maquina. O CLI `ollama create -f Modelfile` importa direto do disco, e e
o que `OllamaRuntime.ensure_model` ja faz.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import AsyncIterator

import httpx
import yaml

from delphi.backends import ollama_host
from delphi.gguf import GGUFError, read_gguf_header
from delphi.run.provenance import check_model_compatibility, sha256_text
from delphi.run.schema import ModelFingerprint

#: Mesmo dono de `runtime/ollama.py`: `delphi.backends.ollama_host`, que le
#: `OLLAMA_HOST`. Ter duas constantes fazia metade da tela achar o Ollama.
DEFAULT_HOST = ollama_host()

#: Onde o Ollama guarda manifestos e blobs. `OLLAMA_MODELS` sobrescreve, e quem
#: mexeu nisso tem razoes proprias — ler a variavel e mais barato que explicar
#: depois por que a plataforma nao acha os modelos.
def models_root() -> Path:
    bruto = os.environ.get("OLLAMA_MODELS")
    if bruto:
        return Path(bruto).expanduser()
    return Path.home() / ".ollama" / "models"


#: A camada do manifesto que aponta para o GGUF. As outras sao system e params.
_MODEL_LAYER = "application/vnd.ollama.image.model"


@dataclass(frozen=True)
class Sugestao:
    """Um modelo que vale sugerir a quem esta comecando.

    A lista e SUGESTAO, nunca restricao: o campo de texto aceita qualquer nome
    do registry. Um catalogo fechado envelheceria e viraria mentira — modelo
    novo sai toda semana, e este arquivo nao.
    """

    name: str
    label: str
    size_hint: str
    note: str


#: A dica de tamanho fala em RAM/VRAM porque e a restricao que decide de fato: um
#: modelo que nao cabe roda em CPU e as metricas de tokens/s deixam de significar
#: o que parecem significar. Nao ha promessa de desempenho — so o piso do que
#: cabe.
#:
#: Em INGLES, e nao metade em portugues: estas notas vao CRUAS para a tela, que
#: tem dois idiomas. Tres delas estavam em portugues e apareciam no meio de uma
#: interface em ingles.
SUGESTOES: tuple[Sugestao, ...] = (
    Sugestao("qwen3:4b", "Qwen3 4B", "~2.5 GB", "Fits in 8 GB of RAM. A good starting point."),
    Sugestao("qwen3:8b", "Qwen3 8B", "~5 GB", "Better quality, still runs on a desktop."),
    Sugestao("llama3.2:3b", "Llama 3.2 3B", "~2 GB", "The smallest useful one. Fast for poking around."),
    Sugestao("gemma3:4b", "Gemma 3 4B", "~3 GB", "A different family — useful as a juror."),
    Sugestao("phi4-mini", "Phi-4 mini", "~2.5 GB", "Strong at reasoning for its size."),
)


def resolve_gguf_path(ollama_name: str, raiz: Path | None = None) -> Path | None:
    """O arquivo `.gguf` por tras de um modelo registrado no Ollama.

    Le o manifesto e segue a camada de modelo ate o blob. Devolve `None` quando
    o modelo nao existe localmente ou o manifesto nao tem camada de modelo —
    nunca levanta, porque a listagem nao pode cair por causa de um registro
    estranho entre vinte bons.
    """
    raiz = raiz or models_root()
    nome, _, tag = ollama_name.partition(":")
    tag = tag or "latest"

    # O REGISTRY DE ORIGEM ENTRA NO CAMINHO, e o nome e quem o carrega.
    #
    # O Ollama indexa manifesto por registry: `qwen3:4b` veio de `ollama.com` e
    # fica em `manifests/registry.ollama.ai/library/qwen3/4b`, enquanto
    # `hf.co/bartowski/X:Q4_K_M` fica em `manifests/hf.co/bartowski/X/Q4_K_M`.
    #
    # Este bloco procurava so sob `registry.ollama.ai`, e por isso NENHUM modelo
    # baixado do Hugging Face era encontrado. O defeito era caro e mudo: os
    # gigabytes estavam no disco, o `gguf_path` voltava `None`, o modelo aparecia
    # como "sem .gguf resolvido" e nao podia entrar em estudo — sem erro em lugar
    # nenhum, so um caminho inexistente sendo procurado.
    #
    # O primeiro segmento e tratado como HOST quando tem ponto. Isso e o
    # criterio do proprio Ollama, e enumerar hosts conhecidos faria o proximo
    # espelho de modelos falhar do mesmo jeito silencioso.
    candidatos = []
    primeiro, barra, resto = nome.partition("/")
    if barra and "." in primeiro:
        candidatos.append(raiz / "manifests" / primeiro / resto / tag)

    candidatos += [
        raiz / "manifests" / "registry.ollama.ai" / "library" / nome / tag,
        raiz / "manifests" / "registry.ollama.ai" / nome / tag,
    ]
    if "/" in nome:  # usuario/modelo
        dono, _, curto = nome.partition("/")
        candidatos.append(raiz / "manifests" / "registry.ollama.ai" / dono / curto / tag)

    for manifesto in candidatos:
        if not manifesto.is_file():
            continue
        try:
            dados = json.loads(manifesto.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        for camada in dados.get("layers") or []:
            if camada.get("mediaType") != _MODEL_LAYER:
                continue
            digest = str(camada.get("digest") or "")
            if not digest.startswith("sha256:"):
                continue
            blob = raiz / "blobs" / digest.replace(":", "-", 1)
            return blob if blob.is_file() else None
    return None


@dataclass(frozen=True)
class ModeloLocal:
    """Um modelo que o Ollama ja tem, com o que a tela precisa para escolher."""

    name: str
    size_bytes: int
    family: str | None
    parameter_size: str | None
    quantization: str | None
    gguf_path: str | None

    @property
    def usable(self) -> bool:
        """Sem `.gguf` resolvido, serve para conversar mas nao para o estudo.

        A distincao aparece na tela em vez de virar erro tres passos adiante:
        `delphi generate` precisa do arquivo para a impressao digital, e
        descobrir isso depois de escolher os dois modelos e frustrante.
        """
        return self.gguf_path is not None

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "size_bytes": self.size_bytes,
            "family": self.family,
            "parameter_size": self.parameter_size,
            "quantization": self.quantization,
            "gguf_path": self.gguf_path,
            "usable": self.usable,
        }


async def list_local_models(host: str = DEFAULT_HOST) -> list[ModeloLocal]:
    """O que o Ollama tem no disco, com o `.gguf` de cada um resolvido."""
    async with httpx.AsyncClient(base_url=host, timeout=10.0) as http:
        resp = await http.get("/api/tags")
        resp.raise_for_status()
        dados = resp.json()

    saida = []
    for m in dados.get("models") or []:
        detalhes = m.get("details") or {}
        nome = m.get("name") or m.get("model") or ""
        caminho = resolve_gguf_path(nome)
        saida.append(
            ModeloLocal(
                name=nome,
                size_bytes=int(m.get("size") or 0),
                family=detalhes.get("family"),
                parameter_size=detalhes.get("parameter_size"),
                quantization=detalhes.get("quantization_level"),
                gguf_path=str(caminho) if caminho else None,
            )
        )
    return sorted(saida, key=lambda m: m.name)


async def pull_model(name: str, host: str = DEFAULT_HOST) -> AsyncIterator[dict]:
    """Baixa um modelo, rendendo o progresso cru do Ollama.

    Os eventos trazem `status` e, durante a transferencia, `digest`, `total` e
    `completed`. `completed` pode faltar nos primeiros eventos de uma camada, e
    a tela precisa tratar isso como "0 de total", nao como "sem progresso" —
    senao a barra pisca a cada camada nova.
    """
    async with httpx.AsyncClient(base_url=host, timeout=None) as http:
        async with http.stream("POST", "/api/pull", json={"model": name}) as resp:
            if resp.status_code >= 400:
                corpo = (await resp.aread()).decode("utf-8", "replace")
                yield {"status": "error", "error": _erro_de_pull(name, resp.status_code, corpo)}
                return
            async for linha in resp.aiter_lines():
                if not linha.strip():
                    continue
                try:
                    yield json.loads(linha)
                except json.JSONDecodeError:
                    continue

    caminho = resolve_gguf_path(name)
    yield {"status": "resolved", "gguf_path": str(caminho) if caminho else None}


def _erro_de_pull(name: str, status: int, corpo: str) -> str:
    if status == 404:
        return (
            f"Ollama could not find '{name}' in the registry.\n"
            "Check the name and tag at https://ollama.com/library — the format "
            "is `model:tag`, for example `qwen3:4b`."
        )
    return f"Ollama refused to download '{name}' (HTTP {status}): {corpo[:200]}"


@dataclass(frozen=True)
class InspecaoGGUF:
    """O que se sabe de um arquivo antes de aceita-lo no estudo."""

    path: str
    exists: bool
    size_bytes: int = 0
    architecture: str | None = None
    quantization: str | None = None
    chat_template_sha256: str | None = None
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "path": self.path,
            "exists": self.exists,
            "size_bytes": self.size_bytes,
            "architecture": self.architecture,
            "quantization": self.quantization,
            "chat_template_sha256": self.chat_template_sha256,
            "error": self.error,
        }


def inspect_gguf(caminho: str) -> InspecaoGGUF:
    """Le o header e devolve identidade — ou a razao de nao dar.

    Validar aqui, e nao no `save`, e o que permite a tela mostrar arquitetura e
    quantizacao ANTES de a pessoa confirmar. Sem isso, dois modelos
    incompativeis so seriam recusados por `delphi generate`, depois de a bateria
    inteira ter sido preparada.
    """
    p = Path(caminho).expanduser()
    # `is_file()` LEVANTA em vez de devolver `False` quando o nome nao cabe no
    # sistema de arquivos: um caminho de 600 caracteres dava
    # `OSError: [Errno 63] File name too long` e a tela recebia 500, que le como
    # "o servidor quebrou" quando o que houve foi um caminho que nao existe.
    #
    # E o mesmo defeito que `runs_api` ja tinha corrigido para `is_dir()`, no
    # mesmo mes, sem que ninguem procurasse os outros `is_*` do projeto.
    try:
        existe = p.is_file()
    except OSError:
        existe = False
    if not existe:
        return InspecaoGGUF(
            path=str(p),
            exists=False,
            error=f"File not found: {p}",
        )
    try:
        tamanho = p.stat().st_size
        header = read_gguf_header(p)
    except (GGUFError, OSError) as exc:
        return InspecaoGGUF(path=str(p), exists=True, error=str(exc))

    return InspecaoGGUF(
        path=str(p),
        exists=True,
        size_bytes=tamanho,
        architecture=header.architecture,
        quantization=header.quantization,
        chat_template_sha256=(
            sha256_text(header.chat_template) if header.chat_template else None
        ),
    )


@dataclass(frozen=True)
class Slot:
    """Um assento da comparacao, como a tela o envia."""

    key: str
    label: str
    ollama_name: str
    gguf_path: str


@dataclass(frozen=True)
class SlotDiagnostics:
    """Diagnostico tipado: falha tecnica nao pode virar mero aviso por texto."""

    read_errors: list[str]
    divergences: list[str]

    @property
    def problems(self) -> list[str]:
        return [*self.read_errors, *self.divergences]


def diagnose_slots(slots: list[Slot]) -> SlotDiagnostics:
    """Falhas de proveniencia e divergencias que NAO sao treino (R9).

    Usa a mesma impressao digital e o mesmo comparador do `delphi generate`.
    Manter uma leitura simplificada do GGUF aqui fez o preflight aprovar modelos
    cujo chat template divergente seria recusado pelo comando real. Falha de
    leitura tambem e um problema, e nao um assento que deve sumir da comparacao.
    """
    falhas: list[str] = []
    fingerprints: list[ModelFingerprint] = []
    for slot in slots:
        inspecao = inspect_gguf(slot.gguf_path)
        if inspecao.error:
            falhas.append(
                f"Could not fingerprint model '{slot.key}' at "
                f"'{slot.gguf_path}': {inspecao.error}"
            )
            continue
        fingerprints.append(
            ModelFingerprint(
                key=slot.key,
                label=slot.label,
                ollama_name=slot.ollama_name,
                gguf_path=slot.gguf_path,
                # Compatibilidade nao compara o digest dos pesos. O preflight
                # le apenas o header; calcular SHA-256 de varios GB a cada
                # abertura do launcher congelaria a interface.
                sha256="preflight-header-only",
                architecture=inspecao.architecture,
                quantization=inspecao.quantization,
                chat_template_sha256=inspecao.chat_template_sha256,
            )
        )

    return SlotDiagnostics(
        read_errors=falhas,
        divergences=check_model_compatibility(fingerprints),
    )


def compare_slots(slots: list[Slot]) -> list[str]:
    """API legada para telas: devolve todas as mensagens em uma lista."""
    return diagnose_slots(slots).problems


def save_models_yaml(slots: list[Slot], destino: Path, params: dict | None = None) -> None:
    """Escreve `models.yaml`, preservando os parametros que ja existiam.

    Sobrescrever os parametros junto com os modelos apagaria uma configuracao de
    geracao ajustada — e quem trocou um modelo raramente quis zerar a
    temperatura junto.
    """
    destino = Path(destino)
    anteriores: dict = {}
    if destino.exists():
        try:
            anteriores = yaml.safe_load(destino.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError:
            anteriores = {}

    corpo: dict = {
        "models": [
            {
                "key": s.key,
                "label": s.label,
                "ollama_name": s.ollama_name,
                "gguf_path": s.gguf_path,
            }
            for s in slots
        ]
    }
    mantidos = params if params is not None else anteriores.get("params")
    if mantidos:
        corpo["params"] = mantidos

    cabecalho = (
        "# Generated by the Delphi Settings screen.\n"
        "# This file points at paths on this machine and is in .gitignore.\n"
    )
    destino.write_text(
        cabecalho + yaml.safe_dump(corpo, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
