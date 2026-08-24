"""Leitura e escrita do artefato de run.

Duas propriedades governam este modulo:

1. **O run e imutavel depois de congelado.** A bateria e copiada para dentro
   dele; recongelar reescreveria a base do experimento sob os proprios pes.
2. **A divisao publicavel / nao publicavel e estrutural.** Manifesto e
   relatorio ficam na raiz; todo conteudo derivado do dataset desce para
   `data/`. Publicar e copiar a raiz (spec §4.2, §9.3). Projetar isso agora
   custa uma linha de layout; extrair depois custa auditoria com risco de
   vazamento.
"""

from __future__ import annotations

import json
from pathlib import Path

from delphi.run.schema import CaseRecord, RunManifest, Sample, VerdictRecord

CASES_FILE = "cases.jsonl"
SAMPLES_FILE = "samples.jsonl"
VERDICTS_FILE = "verdicts.jsonl"
ANNOTATIONS_FILE = "annotations.jsonl"
DECISIONS_FILE = "decisions.jsonl"
MANIFEST_FILE = "manifest.json"
REPORT_FILE = "report.json"

#: O que pode sair da maquina. Tudo o mais vive em `data/` e nunca e publicado.
PUBLISHABLE = (MANIFEST_FILE, REPORT_FILE)


class RunFrozen(RuntimeError):
    """Tentativa de reescrever a parte imutavel de um run."""


def _append_jsonl(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    linhas = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(linha) for linha in linhas if linha.strip()]


class RunStore:
    """Um diretorio de run, com o layout da spec §4.2."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.data_dir = self.root / "data"

    @classmethod
    def create(cls, runs_dir: Path, run_id: str) -> RunStore:
        store = cls(Path(runs_dir) / run_id)
        store.data_dir.mkdir(parents=True, exist_ok=True)
        return store

    @classmethod
    def open(cls, root: Path) -> RunStore:
        root = Path(root)
        if not root.is_dir():
            raise FileNotFoundError(f"Run nao encontrado: {root}")
        return cls(root)

    # ── bateria congelada ────────────────────────────────────────────────

    def freeze_cases(self, cases: list[CaseRecord]) -> None:
        destino = self.data_dir / CASES_FILE
        if destino.exists():
            raise RunFrozen(
                f"A bateria deste run ja foi congelada em {destino}. "
                "Crie um run novo em vez de reescrever este."
            )
        for case in cases:
            _append_jsonl(destino, case.to_dict())

    def read_cases(self) -> list[CaseRecord]:
        return [CaseRecord.from_dict(d) for d in _read_jsonl(self.data_dir / CASES_FILE)]

    # ── amostras ─────────────────────────────────────────────────────────

    def append_sample(self, sample: Sample) -> None:
        """Append-only de proposito: uma bateria interrompida no caso 180 nao
        perde os 179 anteriores (spec §4.3)."""
        _append_jsonl(self.data_dir / SAMPLES_FILE, sample.to_dict())

    def read_samples(self) -> list[Sample]:
        return [Sample.from_dict(d) for d in _read_jsonl(self.data_dir / SAMPLES_FILE)]

    # ── vereditos ────────────────────────────────────────────────────────

    def append_verdict(self, verdict: VerdictRecord) -> None:
        """Append-only pelo mesmo motivo das amostras: julgamento custa
        dinheiro, e uma bateria interrompida nao pode cobrar de novo o que ja
        foi pago."""
        _append_jsonl(self.data_dir / VERDICTS_FILE, verdict.to_dict())

    def read_verdicts(self) -> list[VerdictRecord]:
        return [
            VerdictRecord.from_dict(d) for d in _read_jsonl(self.data_dir / VERDICTS_FILE)
        ]

    # ── anotacoes humanas ────────────────────────────────────────────────

    def append_annotation(self, annotation) -> None:
        """Grava DENTRO do run, nao em planilha a parte.

        Juiz e humano precisam julgar exatamente o mesmo texto, senao a matriz
        de confusao vira ficcao (spec §7).
        """
        _append_jsonl(self.data_dir / ANNOTATIONS_FILE, annotation.to_dict())

    def read_annotations(self) -> list:
        from delphi.annotation import Annotation

        return [
            Annotation.from_dict(d) for d in _read_jsonl(self.data_dir / ANNOTATIONS_FILE)
        ]

    # ── decisoes de roteamento ───────────────────────────────────────────

    def write_decisions(self, policy: str, decisions: dict) -> None:
        """Grava as decisoes da configuracao REPORTADA.

        Nao de cada ponto da varredura: varrer o limiar produz centenas de
        conjuntos de decisao e nenhum deles e o que se audita. O que se audita e
        a politica no orcamento do desfecho primario.
        """
        caminho = self.data_dir / DECISIONS_FILE
        for chave, decisao in sorted(decisions.items()):
            _append_jsonl(
                caminho,
                {
                    "policy": policy,
                    "case_id": chave[0],
                    "sample_index": chave[1],
                    **decisao.to_dict(),
                },
            )

    def read_decisions(self) -> list[dict]:
        return _read_jsonl(self.data_dir / DECISIONS_FILE)

    # ── manifesto ────────────────────────────────────────────────────────

    def write_manifest(self, manifest: RunManifest) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / MANIFEST_FILE).write_text(
            json.dumps(manifest.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def read_manifest(self) -> RunManifest:
        caminho = self.root / MANIFEST_FILE
        if not caminho.exists():
            raise FileNotFoundError(f"Run sem manifesto: {caminho}")
        return RunManifest.from_dict(json.loads(caminho.read_text(encoding="utf-8")))

    # ── publicacao ───────────────────────────────────────────────────────

    def publishable_files(self) -> list[Path]:
        """Os arquivos que podem sair da maquina. `data/` nunca entra."""
        return [self.root / nome for nome in PUBLISHABLE if (self.root / nome).exists()]
