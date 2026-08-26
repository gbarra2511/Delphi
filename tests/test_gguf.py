"""Leitura do header GGUF.

Os testes montam headers sinteticos em bytes. Depender de um .gguf real de
2,5 GB tornaria o teste inversionavel e irrodavel em CI.
"""

import struct

import pytest

from delphi.gguf import GGUFError, GGUFHeader, read_gguf_header, sha256_file

_STRING = 8
_UINT32 = 4
_ARRAY = 9


def _str(valor: str) -> bytes:
    bruto = valor.encode("utf-8")
    return struct.pack("<Q", len(bruto)) + bruto


def _kv_string(chave: str, valor: str) -> bytes:
    return _str(chave) + struct.pack("<I", _STRING) + _str(valor)


def _kv_uint32(chave: str, valor: int) -> bytes:
    return _str(chave) + struct.pack("<I", _UINT32) + struct.pack("<I", valor)


def _kv_array_of_strings(chave: str, valores: list[str]) -> bytes:
    corpo = struct.pack("<I", _STRING) + struct.pack("<Q", len(valores))
    for v in valores:
        corpo += _str(v)
    return _str(chave) + struct.pack("<I", _ARRAY) + corpo


def _kv_array_of_uint32(chave: str, valores: list[int]) -> bytes:
    corpo = struct.pack("<I", _UINT32) + struct.pack("<Q", len(valores))
    for v in valores:
        corpo += struct.pack("<I", v)
    return _str(chave) + struct.pack("<I", _ARRAY) + corpo


def _gguf(*pares: bytes, version: int = 3) -> bytes:
    cabeca = b"GGUF" + struct.pack("<I", version)
    cabeca += struct.pack("<Q", 0)  # tensor_count
    cabeca += struct.pack("<Q", len(pares))  # metadata_kv_count
    return cabeca + b"".join(pares)


def test_reads_architecture_file_type_and_template(tmp_path):
    arquivo = tmp_path / "m.gguf"
    arquivo.write_bytes(
        _gguf(
            _kv_string("general.architecture", "qwen3"),
            _kv_uint32("general.file_type", 15),
            _kv_string("tokenizer.chat_template", "{{ bos }}<|im_start|>"),
        )
    )

    header = read_gguf_header(arquivo)
    assert header.architecture == "qwen3"
    assert header.file_type == 15
    assert header.quantization == "Q4_K_M"
    assert header.chat_template.startswith("{{ bos }}")


def test_skips_string_arrays_without_losing_the_cursor(tmp_path):
    """Pular valor de tipo desconhecido desalinharia tudo que vem depois.

    A chave util vem DEPOIS de um array de strings — se o pulo errar um byte,
    `general.architecture` nunca e encontrado.
    """
    arquivo = tmp_path / "m.gguf"
    arquivo.write_bytes(
        _gguf(
            _kv_array_of_strings("tokenizer.ggml.tokens", ["a", "bb", "ccc", "dddd"]),
            _kv_uint32("some.count", 7),
            _kv_string("general.architecture", "qwen3"),
        )
    )
    assert read_gguf_header(arquivo).architecture == "qwen3"


def test_skips_fixed_width_arrays_via_the_shortcut(tmp_path):
    """O atalho de largura fixa pula N*width de uma vez.

    Vocabularios reais tem 150 mil entradas; pular uma a uma seria lento, e o
    atalho e onde um erro de aritmetica passaria despercebido.
    """
    arquivo = tmp_path / "m.gguf"
    arquivo.write_bytes(
        _gguf(
            _kv_array_of_uint32("tokenizer.ggml.token_type", [1, 2, 3, 4, 5]),
            _kv_string("general.architecture", "qwen3"),
        )
    )
    assert read_gguf_header(arquivo).architecture == "qwen3"


def test_unknown_file_type_degrades_instead_of_crashing(tmp_path):
    """Quantizacao nova nao pode derrubar o run; vira rotulo cru."""
    arquivo = tmp_path / "m.gguf"
    arquivo.write_bytes(_gguf(_kv_uint32("general.file_type", 999)))
    assert read_gguf_header(arquivo).quantization == "file_type=999"


def test_missing_keys_come_back_as_none(tmp_path):
    arquivo = tmp_path / "m.gguf"
    arquivo.write_bytes(_gguf(_kv_string("general.name", "x")))
    assert read_gguf_header(arquivo) == GGUFHeader(
        architecture=None, file_type=None, quantization=None, chat_template=None
    )


def test_a_file_that_is_not_gguf_fails_with_an_actionable_message(tmp_path):
    arquivo = tmp_path / "nao.gguf"
    arquivo.write_bytes(b"ISSO NAO E UM GGUF")
    with pytest.raises(GGUFError, match="does not look like a GGUF file"):
        read_gguf_header(arquivo)


def test_a_missing_file_fails_with_an_actionable_message(tmp_path):
    with pytest.raises(GGUFError, match="not found"):
        read_gguf_header(tmp_path / "sumido.gguf")


def test_a_truncated_header_fails_instead_of_returning_garbage(tmp_path):
    arquivo = tmp_path / "m.gguf"
    arquivo.write_bytes(b"GGUF" + struct.pack("<I", 3))  # acaba antes dos contadores
    with pytest.raises(GGUFError, match="Truncated GGUF header"):
        read_gguf_header(arquivo)


def test_sha256_of_a_known_payload(tmp_path):
    arquivo = tmp_path / "x.bin"
    arquivo.write_bytes(b"abc")
    # sha256("abc"), valor publicado do algoritmo.
    assert sha256_file(arquivo) == (
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )


def test_sha256_is_chunk_size_independent(tmp_path):
    """O hash e lido em blocos porque o GGUF tem gigabytes.

    Se o tamanho do bloco mudasse o resultado, a identidade do modelo mudaria
    conforme a maquina — e o manifesto deixaria de identificar coisa nenhuma.
    """
    arquivo = tmp_path / "x.bin"
    arquivo.write_bytes(b"a" * 5000)
    assert sha256_file(arquivo, chunk=7) == sha256_file(arquivo, chunk=4096)
