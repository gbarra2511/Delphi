"""Tipo e dimensao a partir do cabecalho, sem Pillow.

O repositorio ja le cabecalho binario a mao em `delphi/gguf.py`, pela mesma
razao: uma dependencia de imagem inteira para ler oito bytes seria o custo
errado, e a spec limita o projeto a uma dependencia nova.

O teste que carrega mais decisao e `test_um_jpeg_com_exif_antes_do_sof`: a
dimensao do JPEG NAO esta em posicao fixa, e indexar um offset funciona no
arquivo sintetico do teste e falha na foto que veio do celular.
"""

from __future__ import annotations

import struct
import zlib

from delphi_app.store.assets.imagem import (
    TIPOS_ACEITOS,
    dimensoes,
    tipo_de_midia,
)


def png(largura: int = 4, altura: int = 3) -> bytes:
    """PNG minimo VALIDO: assinatura + IHDR com CRC correto."""
    ihdr = struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0)
    bloco = b"IHDR" + ihdr
    return (
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I", len(ihdr))
        + bloco
        + struct.pack(">I", zlib.crc32(bloco))
    )


def jpeg(largura: int = 6, altura: int = 5, *, antes: bytes = b"") -> bytes:
    """JPEG minimo: SOI, segmentos opcionais, e um SOF0 com as dimensoes."""
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 17, 8, altura, largura, 3) + b"\x00" * 9
    return b"\xff\xd8\xff" + antes + sof + b"\xff\xd9"


def app0(carga: bytes) -> bytes:
    """Um APP0 (JFIF) qualquer, para empurrar o SOF para longe do inicio."""
    return b"\xff\xe0" + struct.pack(">H", len(carga) + 2) + carga


# ── tipo pelo conteudo ──────────────────────────────────────────────────────


def test_os_tipos_aceitos_sao_jpeg_e_png():
    """Cobrem foto de imovel. O resto e recusado explicitamente, porque aceitar
    formato cuja dimensao nao sabemos ler produziria `width` nulo."""
    assert TIPOS_ACEITOS == ("image/jpeg", "image/png")


def test_o_tipo_vem_do_CONTEUDO_e_nao_do_nome():
    assert tipo_de_midia(png()) == "image/png"
    assert tipo_de_midia(jpeg()) == "image/jpeg"


def test_um_arquivo_que_nao_e_imagem_devolve_none():
    """Nome e `Content-Type` vem do cliente, entao um `.jpg` que e PDF passaria
    se confiassemos neles."""
    assert tipo_de_midia(b"%PDF-1.7\n%%EOF\n") is None
    assert tipo_de_midia(b"GIF89a" + b"\x00" * 20) is None
    assert tipo_de_midia(b"") is None


def test_bytes_que_so_comecam_como_jpeg_nao_bastam():
    """`\\xff\\xd8` sem o terceiro byte de marcador nao e JPEG valido."""
    assert tipo_de_midia(b"\xff\xd8") is None


# ── PNG ─────────────────────────────────────────────────────────────────────


def test_a_dimensao_do_png_sai_do_ihdr():
    assert dimensoes(png(1920, 1080)) == (1920, 1080)


def test_um_png_truncado_devolve_none():
    """`None` nunca e palpite. Truncado devolve `None`, quem chama recusa o
    upload, e a dimensao inventada nunca chega ao banco."""
    assert dimensoes(png()[:20]) is None


def test_um_png_sem_ihdr_no_lugar_devolve_none():
    """A assinatura casa e o chunk nao e `IHDR`: arquivo malformado ou outro
    formato se passando por PNG."""
    quebrado = bytearray(png())
    quebrado[12:16] = b"XXXX"
    assert dimensoes(bytes(quebrado)) is None


def test_um_png_de_dimensao_zero_devolve_none():
    """Zero passaria o `CHECK (width > 0)` do schema? Nao — e recusar aqui da a
    mensagem certa em vez de um erro de restricao do banco."""
    assert dimensoes(png(0, 10)) is None


# ── JPEG ────────────────────────────────────────────────────────────────────


def test_a_dimensao_do_jpeg_sai_do_sof():
    assert dimensoes(jpeg(800, 600)) == (800, 600)


def test_um_jpeg_com_exif_antes_do_sof():
    """A decisao central do parser de JPEG.

    EXIF, perfil de cor e miniatura vem antes do SOF, e cada um tem tamanho
    proprio. Indexar um offset fixo funciona no arquivo sintetico e falha na foto
    do celular — por isso o laco pula segmento por segmento.
    """
    dados = jpeg(1024, 768, antes=app0(b"JFIF\x00" + b"\x00" * 200))
    assert dimensoes(dados) == (1024, 768)


def test_um_jpeg_com_varios_segmentos_antes():
    dados = jpeg(320, 240, antes=app0(b"a" * 50) + app0(b"b" * 100) + app0(b"c" * 10))
    assert dimensoes(dados) == (320, 240)


def test_preenchimento_de_ff_entre_segmentos_e_tolerado():
    """Sequencia de `0xFF` antes de um marcador e legal no formato."""
    dados = jpeg(64, 48, antes=b"\xff\xff\xff" + app0(b"x" * 8))
    assert dimensoes(dados) == (64, 48)


def test_um_jpeg_sem_sof_devolve_none():
    """So SOI e EOI: nao ha quadro, entao nao ha dimensao a afirmar."""
    assert dimensoes(b"\xff\xd8\xff" + app0(b"nada") + b"\xff\xd9") is None


def test_um_jpeg_truncado_no_meio_do_sof_devolve_none():
    assert dimensoes(jpeg(100, 100)[:6]) is None


def test_um_segmento_com_tamanho_invalido_nao_trava_o_laco():
    """Tamanho menor que 2 faria o laco somar zero e girar para sempre.

    Um arquivo corrompido nao pode pendurar o processo que le o upload.
    """
    dados = b"\xff\xd8\xff" + b"\xff\xe0" + struct.pack(">H", 0) + b"\x00" * 10
    assert dimensoes(dados) is None


def test_um_marcador_dht_na_faixa_do_sof_nao_e_lido_como_sof():
    """`0xC4` (DHT) cai entre `0xC0` e `0xCF` e NAO e SOF.

    Trata-lo como SOF leria tabela de Huffman como largura e altura — e o valor
    sairia plausivel, que e o pior tipo de erro: passaria pela validacao e a tela
    dimensionaria a caixa errada.
    """
    dht = b"\xff\xc4" + struct.pack(">H", 20) + b"\x00" * 18
    assert dimensoes(jpeg(200, 100, antes=dht)) == (200, 100)


def test_dimensao_de_algo_que_nao_e_imagem_devolve_none():
    assert dimensoes(b"%PDF-1.7") is None
    assert dimensoes(b"") is None
