"""O armazem de bytes. UMA implementacao, exercitada uma vez.

Esta e a parte perigosa do desenho de dois backends — hash, dedupe, atomicidade,
travessia de caminho — e ela e compartilhada justamente para ter um teste em vez
de dois que divergem.

A propriedade que este arquivo protege e a IDENTIDADE: o mesmo arquivo tem o
mesmo nome, sempre, em qualquer maquina. E a mesma propriedade que a impressao
digital do GGUF da a um modelo, e por isso e o que permite a uma rodada afirmar
que mostrou a mesma imagem que outra.
"""

from __future__ import annotations

import hashlib

import pytest

from delphi_app.store.assets.conteudo import ArmazemDeBytes


@pytest.fixture
def armazem(tmp_path):
    return ArmazemDeBytes(tmp_path)


# ── identidade ──────────────────────────────────────────────────────────────


def test_o_digest_e_o_sha256_do_conteudo(armazem):
    dados = b"uns bytes quaisquer"
    assert armazem.guardar(dados) == hashlib.sha256(dados).hexdigest()


def test_o_mesmo_conteudo_produz_o_mesmo_caminho(armazem):
    a = armazem.guardar(b"foto")
    b = armazem.guardar(b"foto")
    assert a == b
    assert armazem.caminho(a) == armazem.caminho(b)


def test_conteudos_diferentes_nao_colidem(armazem):
    assert armazem.guardar(b"foto A") != armazem.guardar(b"foto B")


def test_os_bytes_voltam_identicos(armazem):
    dados = bytes(range(256)) * 4
    assert armazem.ler(armazem.guardar(dados)) == dados


# ── dedupe por construcao ───────────────────────────────────────────────────


def test_guardar_duas_vezes_nao_cria_dois_arquivos(armazem, tmp_path):
    """Dedupe POR CONSTRUCAO, e nao por comparacao de tamanho.

    E a diferenca que decide contra `BYTEA`: la a foto repetida seria N copias, e
    a unica forma de saber que sao a mesma seria comparar os bytes.
    """
    armazem.guardar(b"a mesma foto")
    armazem.guardar(b"a mesma foto")
    arquivos = [p for p in (tmp_path / "sha256").rglob("*") if p.is_file()]
    assert len(arquivos) == 1


def test_o_layout_espalha_em_dois_niveis(armazem, tmp_path):
    """`sha256/ab/cd/<digest>`, o mesmo desenho que o Ollama usa para blobs.

    Sem os niveis, dezenas de milhares de arquivos num diretorio so degradam
    listagem e, em alguns sistemas, param de funcionar.
    """
    sha = armazem.guardar(b"foto")
    caminho = armazem.caminho(sha)
    assert caminho.parent.name == sha[2:4]
    assert caminho.parent.parent.name == sha[:2]
    assert caminho.name == sha
    assert caminho.relative_to(tmp_path).parts[0] == "sha256"


# ── atomicidade ─────────────────────────────────────────────────────────────


def test_nao_sobra_temporario_depois_de_guardar(armazem, tmp_path):
    """A escrita e temporario + `os.replace`.

    Sem isso, um upload interrompido deixaria arquivo truncado sob um nome que
    AFIRMA ser o sha256 do conteudo completo — e um digest que mente e pior que
    um ausente: a rodada seguinte compararia 64 caracteres, veria igualdade, e
    teria mostrado bytes diferentes.
    """
    armazem.guardar(b"foto")
    escondidos = [p.name for p in (tmp_path / "sha256").rglob(".*")]
    assert escondidos == []


def test_uma_falha_no_meio_nao_deixa_arquivo_sob_o_digest(armazem, monkeypatch):
    """`os.replace` falhando e o unico jeito de simular a queda entre escrever e
    publicar. O temporario tem de sair, e o digest nao pode existir."""
    import os as _os

    def explodir(*_args, **_kwargs):
        raise OSError("disco cheio")

    monkeypatch.setattr(_os, "replace", explodir)
    with pytest.raises(OSError):
        armazem.guardar(b"foto")
    assert not armazem.existe(hashlib.sha256(b"foto").hexdigest())


def test_existe_e_falso_antes_e_verdadeiro_depois(armazem):
    sha = hashlib.sha256(b"foto").hexdigest()
    assert armazem.existe(sha) is False
    armazem.guardar(b"foto")
    assert armazem.existe(sha) is True


# ── travessia de caminho ────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "hostil",
    [
        "../../etc/passwd",
        "..",
        "/etc/passwd",
        "abc",
        "",
        "G" * 64,  # nao e hex
        "A" * 64,  # hex mas MAIUSCULO
        "a" * 63,  # curto
        "a" * 65,  # longo
        "a" * 32 + "/" + "b" * 31,
    ],
)
def test_um_digest_invalido_e_recusado_antes_de_virar_caminho(armazem, hostil):
    """A guarda mais importante deste modulo.

    O digest chega pela URL — `GET /api/assets/{sha}/bytes` — entao ele e entrada
    externa direta. Sem esta validacao, `../../` num "sha" leria qualquer arquivo
    que o processo alcanca.

    Maiusculo e recusado tambem: aceitar as duas formas daria dois caminhos para
    o mesmo conteudo e quebraria o dedupe.
    """
    with pytest.raises(ValueError):
        armazem.caminho(hostil)


def test_a_recusa_vale_para_ler_e_para_existir(armazem):
    with pytest.raises(ValueError):
        armazem.ler("../fora")
    with pytest.raises(ValueError):
        armazem.existe("../fora")


# ── inventario ──────────────────────────────────────────────────────────────


def test_digests_lista_o_que_esta_em_disco(armazem):
    esperados = sorted(armazem.guardar(f"foto {i}".encode()) for i in range(3))
    assert armazem.digests() == esperados


def test_digests_ignora_sidecar_e_temporario(armazem, tmp_path):
    """`digests()` conta ATIVOS, e o sidecar de metadado do backend em disco vive
    ao lado dos bytes. Contar `<sha>.json` como ativo dobraria o inventario."""
    sha = armazem.guardar(b"foto")
    caminho = armazem.caminho(sha)
    caminho.with_name(f"{sha}.json").write_text("{}", encoding="utf-8")
    caminho.with_name(f".{sha}.tmp").write_bytes(b"parcial")
    assert armazem.digests() == [sha]


def test_digests_num_armazem_vazio_e_lista_vazia(armazem):
    assert armazem.digests() == []
