"""A configuracao do armazenamento: lida do ambiente, validada na entrada.

Duas propriedades vivem aqui.

A primeira e que **URL ausente nao e erro**. Ela seleciona o backend em disco,
que e modo suportado e nao degradacao — `DB-BACK-001`. Uma configuracao que
levantasse aqui obrigaria Docker para abrir a Arena, e revogaria a promessa do
README de que `uv run delphi` basta.

A segunda e que **a senha nunca sai**. `DB-CONF-004`: log vai para lugares que
ninguem auditou, entao a forma que vai para log e a mascarada — nao a original
com um `replace` esperancoso no meio do caminho.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from delphi_app.store.settings import ConfiguracaoInvalida, StoreSettings


# ── DB-CONF-001: ausencia seleciona o disco ─────────────────────────────────


def test_sem_url_a_configuracao_e_valida_e_escolhe_o_disco():
    """`DB-BACK-001`. Ausencia e uma ESCOLHA, nao uma falta.

    O plano de 26/08 levantava `ConfiguracaoInvalida` aqui. Essa era a decisao
    que tornava o banco obrigatorio para abrir a aplicacao.
    """
    s = StoreSettings.from_env({})
    assert s.url is None
    assert s.enabled is False
    assert s.mascarada is None


def test_url_vazia_ou_so_espacos_conta_como_ausente():
    """`DELPHI_DATABASE_URL=` num `.env` e a forma mais comum de desligar."""
    for vazio in ("", "   ", "\t"):
        assert StoreSettings.from_env({"DELPHI_DATABASE_URL": vazio}).enabled is False


def test_a_url_vem_do_ambiente():
    s = StoreSettings.from_env({"DELPHI_DATABASE_URL": "postgresql://u:p@h:5432/d"})
    assert s.url == "postgresql://u:p@h:5432/d"
    assert s.enabled is True


# ── DB-CONF-002: so postgresql:// ───────────────────────────────────────────


def test_uma_url_que_nao_e_postgres_e_recusada():
    """`sqlite://` recusado explicitamente.

    A spec decidiu Postgres como unico motor relacional. Uma URL de outro
    dialeto passaria a validacao e falharia na primeira consulta, com erro de
    sintaxe SQL — que nao aponta para a configuracao.
    """
    with pytest.raises(ConfiguracaoInvalida) as erro:
        StoreSettings.from_env({"DELPHI_DATABASE_URL": "sqlite:///local.db"})
    assert "postgresql://" in str(erro.value)


def test_o_esquema_postgres_curto_ensina_o_que_trocar():
    """`postgres://` e o que Heroku, Render e Supabase emitem.

    Recusar sem dizer o que fazer mandaria o usuario procurar. A mensagem
    nomeia os dois esquemas para que a correcao seja obvia.
    """
    with pytest.raises(ConfiguracaoInvalida) as erro:
        StoreSettings.from_env({"DELPHI_DATABASE_URL": "postgres://u@h/d"})
    texto = str(erro.value)
    assert "postgres://" in texto
    assert "postgresql://" in texto


def test_a_recusa_nao_ecoa_a_url_inteira():
    """`DB-CONF-003`: o nome da variavel entra na mensagem, o valor nao.

    Uma URL invalida ainda pode ter senha dentro. Reclamar dela ecoando o valor
    poria a senha no traceback, que e o lugar de onde ela mais viaja.
    """
    with pytest.raises(ConfiguracaoInvalida) as erro:
        StoreSettings.from_env({"DELPHI_DATABASE_URL": "mysql://gustavo:s3cr3t@h/d"})
    assert "s3cr3t" not in str(erro.value)


# ── DB-CONF-004: a senha nunca sai ──────────────────────────────────────────


def test_a_senha_nunca_aparece_na_forma_mascarada():
    s = StoreSettings.from_env(
        {"DELPHI_DATABASE_URL": "postgresql://gustavo:s3cr3t@db:5432/delphi"}
    )
    assert "s3cr3t" not in s.mascarada
    assert "gustavo" in s.mascarada
    assert "db:5432/delphi" in s.mascarada


def test_a_forma_mascarada_sobrevive_a_url_sem_senha():
    """URL sem senha e comum em desenvolvimento com trust local."""
    s = StoreSettings.from_env(
        {"DELPHI_DATABASE_URL": "postgresql://gustavo@localhost/delphi"}
    )
    assert "gustavo@localhost/delphi" in s.mascarada


def test_a_senha_nao_aparece_no_repr_nem_no_str():
    """`DB-CONF-004` cobre `repr`, e nao so a forma mascarada.

    Um `dataclass` normal poe todo campo no `repr`, e `repr` e o que aparece em
    log de excecao, em depurador e em `print` de debug esquecido.
    """
    s = StoreSettings.from_env(
        {"DELPHI_DATABASE_URL": "postgresql://gustavo:s3cr3t@db:5432/delphi"}
    )
    assert "s3cr3t" not in repr(s)
    assert "s3cr3t" not in str(s)


# ── limites do pool ─────────────────────────────────────────────────────────


def test_o_pool_tem_defaults_e_eles_sao_sensatos():
    """Maximo 10: `max_connections` do Postgres e 100 por padrao, e pool grande
    em varios processos estoura o SERVIDOR — longe da causa."""
    s = StoreSettings.from_env({})
    assert s.pool_min == 1
    assert s.pool_max == 10


def test_o_tamanho_do_pool_e_ajustavel_e_validado():
    s = StoreSettings.from_env({"DELPHI_DATABASE_POOL_MAX": "4"})
    assert s.pool_max == 4

    with pytest.raises(ConfiguracaoInvalida):
        StoreSettings.from_env({"DELPHI_DATABASE_POOL_MAX": "0"})
    with pytest.raises(ConfiguracaoInvalida):
        StoreSettings.from_env({"DELPHI_DATABASE_POOL_MAX": "nao-e-numero"})


def test_o_minimo_do_pool_aceita_zero_mas_nao_passa_do_maximo():
    """`0 <= min <= max`. Zero e valido: pool que so abre conexao sob demanda."""
    assert StoreSettings.from_env({"DELPHI_DATABASE_POOL_MIN": "0"}).pool_min == 0

    with pytest.raises(ConfiguracaoInvalida) as erro:
        StoreSettings.from_env(
            {"DELPHI_DATABASE_POOL_MIN": "11", "DELPHI_DATABASE_POOL_MAX": "10"}
        )
    assert "DELPHI_DATABASE_POOL_MIN" in str(erro.value)


def test_numero_invalido_nomeia_a_variavel():
    """`DB-CONF-003`: sem o nome, a pessoa procura em dez variaveis."""
    with pytest.raises(ConfiguracaoInvalida) as erro:
        StoreSettings.from_env({"DELPHI_DATABASE_STATEMENT_TIMEOUT_MS": "abc"})
    assert "DELPHI_DATABASE_STATEMENT_TIMEOUT_MS" in str(erro.value)


# ── booleano estrito ────────────────────────────────────────────────────────


def test_a_migracao_no_boot_pode_ser_desligada():
    """Ligada por padrao porque em desenvolvimento o contrario e pegadinha:
    voce sobe, consulta, e recebe "relation does not exist"."""
    assert StoreSettings.from_env({}).migrate_on_startup is True
    desligada = StoreSettings.from_env({"DELPHI_DATABASE_MIGRATE_ON_STARTUP": "false"})
    assert desligada.migrate_on_startup is False


def test_booleano_ambiguo_e_recusado_em_vez_de_adivinhado():
    """`DELPHI_DATABASE_MIGRATE_ON_STARTUP=talvez` nao vira `False` em silencio.

    Adivinhar aqui trocaria migracao automatica por `incompatible_schema` numa
    subida futura, e o erro apareceria longe da causa.
    """
    with pytest.raises(ConfiguracaoInvalida):
        StoreSettings.from_env({"DELPHI_DATABASE_MIGRATE_ON_STARTUP": "talvez"})


# ── diretorios, que valem nos dois backends ─────────────────────────────────


def test_os_diretorios_tem_default_e_sao_configuraveis():
    padrao = StoreSettings.from_env({})
    assert padrao.assets_dir == Path("assets")
    assert padrao.conversations_dir == Path("conversations")

    custom = StoreSettings.from_env(
        {"DELPHI_ASSETS_DIR": "/tmp/a", "DELPHI_CONVERSATIONS_DIR": "/tmp/c"}
    )
    assert custom.assets_dir == Path("/tmp/a")
    assert custom.conversations_dir == Path("/tmp/c")


def test_o_diretorio_de_ativos_vale_mesmo_com_banco_ligado():
    """Os bytes vivem em disco nos DOIS backends — e o §14 inteiro.

    So o metadado muda de lugar. Um `assets_dir` que so valesse sem banco faria
    o backend Postgres nao ter onde por os bytes.
    """
    s = StoreSettings.from_env(
        {"DELPHI_DATABASE_URL": "postgresql://h/d", "DELPHI_ASSETS_DIR": "/tmp/a"}
    )
    assert s.enabled is True
    assert s.assets_dir == Path("/tmp/a")


def test_o_teto_do_upload_tem_default_de_dez_mebibytes():
    assert StoreSettings.from_env({}).asset_max_bytes == 10 * 1024 * 1024
