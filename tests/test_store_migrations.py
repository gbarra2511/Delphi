"""Descoberta, ordenacao e checksum das migrations. Sem banco.

O que este arquivo protege e a metade que roda ANTES de conectar. Conjunto local
invalido — numero repetido, nome repetido, nome fora do formato — tem de ser
recusado sem custar uma conexao e sem aplicar metade dele.

O teste que carrega mais decisao e
`test_whitespace_conta_para_o_checksum`: normalizar o conteudo antes de somar
abriria a porta para "mudei so a indentacao" numa migration ja aplicada — e a
consequencia e maquinas com schemas diferentes achando que estao iguais.
"""

from __future__ import annotations

import hashlib

import pytest

from delphi_app.store.migrations import (
    CHAVE_DO_LOCK,
    MigrationInvalida,
    descobrir,
)


def _escrever(pasta, nome: str, sql: str = "SELECT 1;") -> None:
    # Hash and persist the exact same UTF-8 bytes.  Text mode can translate
    # newlines on Windows, making the test's expected digest platform-specific.
    (pasta / nome).write_bytes(sql.encode("utf-8"))


# ── descoberta e ordenacao ──────────────────────────────────────────────────


def test_um_diretorio_que_nao_existe_nao_e_erro(tmp_path):
    """Projeto sem migration nenhuma e estado valido, nao falha."""
    assert descobrir(tmp_path / "nao-existe") == []


def test_a_ordem_e_pela_VERSAO_e_nao_pelo_nome(tmp_path):
    """`0010` vem depois de `0009`, e ordenacao lexicografica ja acertaria aqui
    — mas ela erraria se alguem escrevesse `10_` sem zeros. A ordenacao e
    numerica de proposito, e o formato de quatro digitos e exigido."""
    _escrever(tmp_path, "0002_beta.sql")
    _escrever(tmp_path, "0010_kappa.sql")
    _escrever(tmp_path, "0001_alfa.sql")
    assert [m.version for m in descobrir(tmp_path)] == [1, 2, 10]
    assert [m.name for m in descobrir(tmp_path)] == [
        "0001_alfa.sql",
        "0002_beta.sql",
        "0010_kappa.sql",
    ]


def test_arquivo_que_nao_e_sql_e_ignorado(tmp_path):
    """O `README.md` do diretorio nao pode virar migration."""
    _escrever(tmp_path, "0001_alfa.sql")
    (tmp_path / "README.md").write_text("# nao sou migration", encoding="utf-8")
    assert len(descobrir(tmp_path)) == 1


def test_nome_fora_do_formato_e_recusado(tmp_path):
    """`DB-MIG-*` depende do numero. Um `.sql` sem numero nao tem lugar na
    ordem, e aceita-lo em silencio o deixaria de fora sem ninguem notar."""
    _escrever(tmp_path, "cria_tabela.sql")
    with pytest.raises(MigrationInvalida) as erro:
        descobrir(tmp_path)
    assert "NNNN_slug.sql" in str(erro.value)


# ── conjunto invalido, recusado antes de conectar ───────────────────────────


def test_numero_duplicado_e_recusado_nomeando_os_dois_arquivos(tmp_path):
    """Duas branches que criam `0003` colidem.

    Aplicar uma e ignorar a outra deixaria um banco com metade da mudanca e o
    registro afirmando que a versao 3 esta aplicada.
    """
    _escrever(tmp_path, "0003_alfa.sql")
    _escrever(tmp_path, "0003_beta.sql")
    with pytest.raises(MigrationInvalida) as erro:
        descobrir(tmp_path)
    texto = str(erro.value)
    assert "0003_alfa.sql" in texto and "0003_beta.sql" in texto


def test_nome_duplicado_em_versoes_diferentes_e_recusado(tmp_path):
    """A tabela de registro tem `name TEXT NOT NULL UNIQUE`.

    Sem esta checagem o conflito so apareceria no meio da aplicacao, com a
    primeira migration ja confirmada e a segunda estourando por unicidade.
    """
    _escrever(tmp_path, "0001_conversations.sql")
    _escrever(tmp_path, "0002_conversations.sql")
    with pytest.raises(MigrationInvalida) as erro:
        descobrir(tmp_path)
    assert "conversations" in str(erro.value)


# ── checksum ────────────────────────────────────────────────────────────────


def test_o_checksum_e_o_sha256_dos_bytes_exatos(tmp_path):
    conteudo = "CREATE TABLE t (id INT);\n"
    _escrever(tmp_path, "0001_alfa.sql", conteudo)
    esperado = hashlib.sha256(conteudo.encode("utf-8")).hexdigest()
    assert descobrir(tmp_path)[0].checksum == esperado


def test_o_checksum_e_deterministico(tmp_path):
    _escrever(tmp_path, "0001_alfa.sql", "CREATE TABLE t (id INT);\n")
    assert descobrir(tmp_path)[0].checksum == descobrir(tmp_path)[0].checksum


def test_whitespace_conta_para_o_checksum(tmp_path):
    """A decisao central deste modulo.

    Normalizar antes de somar deixaria "mudei so a indentacao" passar numa
    migration ja aplicada — e o resultado sao maquinas com schemas diferentes
    que acham que estao iguais, que e o modo de falha que o checksum existe para
    tornar observavel.
    """
    _escrever(tmp_path, "0001_alfa.sql", "CREATE TABLE t (id INT);\n")
    antes = descobrir(tmp_path)[0].checksum
    _escrever(tmp_path, "0001_alfa.sql", "CREATE  TABLE t (id INT);\n")
    assert descobrir(tmp_path)[0].checksum != antes


# ── as migrations reais do projeto ──────────────────────────────────────────


def test_as_migrations_do_projeto_sao_validas():
    """O conjunto que vai para o banco passa pelas mesmas regras.

    Se alguem acrescentar um arquivo com numero repetido, este teste falha antes
    de qualquer pessoa subir o servidor.
    """
    achadas = descobrir()
    assert achadas, "o projeto deve ter ao menos a 0001"
    assert [m.version for m in achadas] == sorted(m.version for m in achadas)


def test_nenhuma_migration_usa_create_index_concurrently():
    """Ele nao roda dentro de transacao, e o runner poe tudo dentro de uma.

    O erro so apareceria na aplicacao, contra um banco de verdade, depois de a
    migration anterior ja ter sido confirmada.
    """
    for m in descobrir():
        assert "CONCURRENTLY" not in m.sql.upper(), m.name


def test_nenhuma_migration_abre_transacao_por_conta_propria():
    """Quem abre a transacao e o runner. Um `BEGIN` dentro do arquivo criaria
    transacao aninhada e mudaria o que o `COMMIT` do runner confirma."""
    for m in descobrir():
        corpo = m.sql.upper()
        assert "BEGIN;" not in corpo, m.name
        assert "COMMIT;" not in corpo, m.name


def test_a_chave_do_lock_e_estavel():
    """Dois processos com chaves diferentes nao se veem, e o lock nao serve para
    nada. Mudar este numero e mudar o contrato de exclusao mutua entre versoes
    do Delphi que rodem contra o mesmo banco."""
    assert CHAVE_DO_LOCK == 3301924849
