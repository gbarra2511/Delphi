"""As formas que vivem dentro de um run.

Tudo aqui e serializavel para JSON e volta identico. Nao e detalhe: o
relatorio do artigo e recomputado a partir destes arquivos meses depois, sem
GPU e sem API, e qualquer campo perdido na ida e volta e um resultado que nao
pode mais ser reproduzido.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from delphi.battery import Case


class ManifestIncomplete(ValueError):
    """Proveniencia faltando. Falha o run em vez de gravar campo vazio."""


@dataclass(frozen=True)
class CaseRecord:
    """Um caso, COPIADO para dentro do run.

    Copia e nao ponteiro: a bateria vai mudar entre rodadas, e um run que
    referenciasse o arquivo vivo viraria nao-interpretavel no dia em que
    alguem editasse um caso (spec §4.2).
    """

    id: str
    title: str
    message: str
    axis: str
    history: list[dict] = field(default_factory=list)
    expect: dict = field(default_factory=dict)
    #: Conversa de origem. Alimenta o bootstrap por cluster (spec §8.3) —
    #: varios casos saem da mesma conversa e nao sao independentes.
    cluster_id: str | None = None

    @classmethod
    def from_case(cls, case: Case, cluster_id: str | None = None) -> CaseRecord:
        bruto = case.to_dict()
        return cls(
            id=bruto["id"],
            title=bruto["title"],
            message=bruto["message"],
            axis=bruto["axis"],
            history=bruto["history"],
            expect=bruto["expect"],
            cluster_id=cluster_id,
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "message": self.message,
            "axis": self.axis,
            "history": self.history,
            "expect": self.expect,
            "cluster_id": self.cluster_id,
        }

    @classmethod
    def from_dict(cls, d: dict) -> CaseRecord:
        return cls(
            id=d["id"],
            title=d["title"],
            message=d["message"],
            axis=d["axis"],
            history=d.get("history", []),
            expect=d.get("expect", {}),
            cluster_id=d.get("cluster_id"),
        )


@dataclass(frozen=True)
class Sample:
    """Uma geracao. Ha `n` por (caso, modelo).

    `seed` e por amostra, nao por run: com a mesma seed as `n` amostras
    sairiam identicas e a variancia que o bootstrap mede (spec §8.3) seria
    zero por construcao.
    """

    case_id: str
    model_key: str
    index: int
    seed: int
    text: str = ""
    tool_calls: list[dict] = field(default_factory=list)
    error: str | None = None
    timings: dict | None = None

    def to_dict(self) -> dict:
        return {
            "case_id": self.case_id,
            "model_key": self.model_key,
            "index": self.index,
            "seed": self.seed,
            "text": self.text,
            "tool_calls": self.tool_calls,
            "error": self.error,
            "timings": self.timings,
        }

    @classmethod
    def from_dict(cls, d: dict) -> Sample:
        return cls(
            case_id=d["case_id"],
            model_key=d["model_key"],
            index=d["index"],
            seed=d["seed"],
            text=d.get("text", ""),
            tool_calls=d.get("tool_calls", []),
            error=d.get("error"),
            timings=d.get("timings"),
        )


@dataclass(frozen=True)
class ModelFingerprint:
    """Identidade de um modelo avaliado.

    `sha256` e a identidade real; o resto vem do header GGUF e serve ao R9 —
    base, quantizacao e template precisam bater entre os candidatos, senao a
    comparacao nao mede treino.
    """

    key: str
    label: str
    ollama_name: str
    gguf_path: str
    sha256: str
    architecture: str | None = None
    quantization: str | None = None
    chat_template_sha256: str | None = None

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "label": self.label,
            "ollama_name": self.ollama_name,
            "gguf_path": self.gguf_path,
            "sha256": self.sha256,
            "architecture": self.architecture,
            "quantization": self.quantization,
            "chat_template_sha256": self.chat_template_sha256,
        }

    @classmethod
    def from_dict(cls, d: dict) -> ModelFingerprint:
        return cls(
            key=d["key"],
            label=d["label"],
            ollama_name=d["ollama_name"],
            gguf_path=d["gguf_path"],
            sha256=d["sha256"],
            architecture=d.get("architecture"),
            quantization=d.get("quantization"),
            chat_template_sha256=d.get("chat_template_sha256"),
        )


#: Campos sem os quais um run de GERACAO nao vale. Os planos 2 e 3 acrescentam
#: os seus (rubrica, protocolo, jurados, gold set) nas proprias constantes.
#:
#: `quick` e `git_dirty` ficam FORA de proposito: sao booleanos, e `False` e um
#: valor legitimo que um teste de preenchimento reprovaria.
REQUIRED_FOR_GENERATE = (
    "run_id",
    "created_at",
    "models",
    "generation",
    "battery_sha256",
    "profile_sha256",
    "contamination",
    "git_sha",
    "platform",
    "acceleration",
)


@dataclass
class RunManifest:
    """Proveniencia do run. Sem isto o resultado nao e reproduzivel."""

    run_id: str
    created_at: str
    quick: bool
    models: list[ModelFingerprint]
    generation: dict
    battery_sha256: str
    profile_sha256: str
    contamination: dict
    git_sha: str
    git_dirty: bool
    platform: dict
    acceleration: dict
    finished_at: str | None = None
    ollama_version: str | None = None

    def validate(self) -> None:
        """Levanta se algum campo obrigatorio estiver vazio.

        Vazio inclui `""` e `[]`: um manifesto com `models: []` passaria num
        teste de presenca de chave e nao serviria para nada.
        """
        faltando = [campo for campo in REQUIRED_FOR_GENERATE if not getattr(self, campo)]
        if faltando:
            raise ManifestIncomplete(
                "Manifesto incompleto, run invalido. Campos vazios: " + ", ".join(faltando)
            )

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "created_at": self.created_at,
            "finished_at": self.finished_at,
            "quick": self.quick,
            "models": [m.to_dict() for m in self.models],
            "generation": self.generation,
            "battery_sha256": self.battery_sha256,
            "profile_sha256": self.profile_sha256,
            "contamination": self.contamination,
            "git_sha": self.git_sha,
            "git_dirty": self.git_dirty,
            "platform": self.platform,
            "acceleration": self.acceleration,
            "ollama_version": self.ollama_version,
        }

    @classmethod
    def from_dict(cls, d: dict) -> RunManifest:
        return cls(
            run_id=d["run_id"],
            created_at=d["created_at"],
            finished_at=d.get("finished_at"),
            quick=d.get("quick", False),
            models=[ModelFingerprint.from_dict(m) for m in d.get("models", [])],
            generation=d.get("generation", {}),
            battery_sha256=d.get("battery_sha256", ""),
            profile_sha256=d.get("profile_sha256", ""),
            contamination=d.get("contamination", {}),
            git_sha=d.get("git_sha", ""),
            git_dirty=d.get("git_dirty", False),
            platform=d.get("platform", {}),
            acceleration=d.get("acceleration", {}),
            ollama_version=d.get("ollama_version"),
        )
