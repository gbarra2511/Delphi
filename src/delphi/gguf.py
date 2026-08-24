"""Leitura do header GGUF e impressao digital de arquivo.

O manifesto precisa de arquitetura e quantizacao lidas do header (spec §9.1),
e o R9 exige comparar base, quantizacao e chat template entre os candidatos
antes de qualquer run valer — dois modelos com template divergente nao estao
sendo comparados pelo treino, e sim pela formatacao.

Le so o header: os tensores ficam intocados, entao o custo independe do
tamanho do arquivo.
"""

from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

_MAGIC = b"GGUF"

# Tipos de valor do GGUF. Os que NAO lemos ainda precisam ser pulados com o
# tamanho certo: errar um byte desalinha o cursor e tudo que vem depois vira
# lixo silenciosamente.
_UINT8, _INT8, _UINT16, _INT16 = 0, 1, 2, 3
_UINT32, _INT32, _FLOAT32, _BOOL = 4, 5, 6, 7
_STRING, _ARRAY = 8, 9
_UINT64, _INT64, _FLOAT64 = 10, 11, 12

_FIXED_WIDTH = {
    _UINT8: 1,
    _INT8: 1,
    _UINT16: 2,
    _INT16: 2,
    _UINT32: 4,
    _INT32: 4,
    _FLOAT32: 4,
    _BOOL: 1,
    _UINT64: 8,
    _INT64: 8,
    _FLOAT64: 8,
}

#: Subconjunto dos file_type conhecidos. Deliberadamente incompleto: a lista
#: cresce a cada quantizacao nova, e um valor ausente degrada para rotulo cru
#: em vez de derrubar o run.
FILE_TYPES = {
    0: "F32",
    1: "F16",
    2: "Q4_0",
    3: "Q4_1",
    7: "Q8_0",
    8: "Q5_0",
    9: "Q5_1",
    10: "Q2_K",
    11: "Q3_K_S",
    12: "Q3_K_M",
    13: "Q3_K_L",
    14: "Q4_K_S",
    15: "Q4_K_M",
    16: "Q5_K_S",
    17: "Q5_K_M",
    18: "Q6_K",
}

_WANTED = ("general.architecture", "general.file_type", "tokenizer.chat_template")


class GGUFError(RuntimeError):
    """Falha de leitura com mensagem acionavel, nunca stacktrace (spec v1 §9)."""


@dataclass(frozen=True)
class GGUFHeader:
    architecture: str | None = None
    file_type: int | None = None
    quantization: str | None = None
    chat_template: str | None = None


def _unpack(f: BinaryIO, fmt: str):
    tamanho = struct.calcsize(fmt)
    bruto = f.read(tamanho)
    if len(bruto) != tamanho:
        raise GGUFError("Header GGUF truncado.")
    return struct.unpack(fmt, bruto)[0]


def _read_string(f: BinaryIO) -> str:
    n = _unpack(f, "<Q")
    return f.read(n).decode("utf-8", errors="replace")


def _skip_value(f: BinaryIO, vtype: int) -> None:
    if vtype in _FIXED_WIDTH:
        f.seek(_FIXED_WIDTH[vtype], 1)
    elif vtype == _STRING:
        f.seek(_unpack(f, "<Q"), 1)
    elif vtype == _ARRAY:
        elem_type = _unpack(f, "<I")
        count = _unpack(f, "<Q")
        if elem_type in _FIXED_WIDTH:
            f.seek(_FIXED_WIDTH[elem_type] * count, 1)  # atalho: largura fixa
        else:
            for _ in range(count):
                _skip_value(f, elem_type)
    else:
        raise GGUFError(f"Tipo de valor GGUF desconhecido: {vtype}")


def read_gguf_header(path: Path) -> GGUFHeader:
    """Le os campos de identidade do header. Nao toca nos tensores."""
    caminho = Path(path)
    if not caminho.exists():
        raise GGUFError(f"Arquivo GGUF nao encontrado: {caminho}")

    with caminho.open("rb") as f:
        if f.read(4) != _MAGIC:
            raise GGUFError(f"{caminho} nao parece um arquivo GGUF (magic invalido).")
        _versao = _unpack(f, "<I")
        _tensores = _unpack(f, "<Q")
        kv_count = _unpack(f, "<Q")

        achados: dict = {}
        for _ in range(kv_count):
            chave = _read_string(f)
            vtype = _unpack(f, "<I")
            if chave not in _WANTED:
                _skip_value(f, vtype)
            elif vtype == _STRING:
                achados[chave] = _read_string(f)
            elif vtype == _UINT32:
                achados[chave] = _unpack(f, "<I")
            else:
                _skip_value(f, vtype)

    file_type = achados.get("general.file_type")
    return GGUFHeader(
        architecture=achados.get("general.architecture"),
        file_type=file_type,
        quantization=(
            None if file_type is None else FILE_TYPES.get(file_type, f"file_type={file_type}")
        ),
        chat_template=achados.get("tokenizer.chat_template"),
    )


def sha256_file(path: Path, chunk: int = 1024 * 1024) -> str:
    """Hash do arquivo inteiro, em blocos — o GGUF tem gigabytes."""
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for bloco in iter(lambda: f.read(chunk), b""):
            h.update(bloco)
    return h.hexdigest()
