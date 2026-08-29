"""A configuracao do armazenamento: do ambiente, validada na entrada.

Tres propriedades vivem aqui.

**URL ausente nao e erro.** Ela seleciona o backend em disco, que e modo
suportado e nao degradacao (`DB-BACK-001`). Levantar aqui obrigaria Docker para
abrir a Arena e revogaria a promessa do README de que `uv run delphi` basta.

**Falta de configuracao falha com mensagem acionavel.** Um `KeyError` num
traceback de dez quadros nao diz o que fazer; o nome da variavel e o formato
esperado dizem.

**A senha nunca sai.** Log vai para lugares que ninguem auditou, entao a forma
que vai para log e a mascarada — nao a original com um `replace` esperancoso no
meio do caminho. Por isso `url` fica fora do `repr` do dataclass: `repr` aparece
em log de excecao, em depurador e em `print` de debug esquecido.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

__all__ = ["ConfiguracaoInvalida", "StoreSettings"]

#: 10 MiB. Foto de imovel cabe com folga, e o teto existe para que um upload
#: gigante nao seja lido inteiro na memoria antes de ser recusado.
TETO_PADRAO_DO_ATIVO = 10 * 1024 * 1024


class ConfiguracaoInvalida(ValueError):
    """Configuracao que nao da para usar, com o que fazer na mensagem."""


@dataclass(frozen=True)
class StoreSettings:
    #: `repr=False` porque a URL carrega senha. Ver a nota do modulo.
    url: str | None = field(default=None, repr=False)
    assets_dir: Path = Path("assets")
    conversations_dir: Path = Path("conversations")
    asset_max_bytes: int = TETO_PADRAO_DO_ATIVO
    pool_min: int = 1
    #: 10, e o teto importa: `max_connections` do Postgres e 100 por padrao, e
    #: pool grande em varios processos estoura o SERVIDOR — nao o cliente, o que
    #: faz o sintoma aparecer longe da causa.
    pool_max: int = 10
    connect_timeout_seconds: float = 5.0
    statement_timeout_ms: int = 5000
    #: Ligada por padrao. Em desenvolvimento o contrario e pegadinha: voce sobe,
    #: consulta, e recebe "relation does not exist". Em producao a migracao
    #: costuma ser passo separado do deploy, e ai se desliga.
    migrate_on_startup: bool = True

    @classmethod
    def from_env(cls, ambiente: Mapping[str, str]) -> StoreSettings:
        url = (ambiente.get("DELPHI_DATABASE_URL") or "").strip() or None
        if url is not None:
            _exigir_esquema_postgresql(url)

        pool_min = _inteiro(ambiente, "DELPHI_DATABASE_POOL_MIN", 1, minimo=0)
        pool_max = _inteiro(ambiente, "DELPHI_DATABASE_POOL_MAX", 10, minimo=1)
        if pool_min > pool_max:
            raise ConfiguracaoInvalida(
                f"DELPHI_DATABASE_POOL_MIN ({pool_min}) must not exceed "
                f"DELPHI_DATABASE_POOL_MAX ({pool_max})."
            )

        return cls(
            url=url,
            assets_dir=_caminho(ambiente, "DELPHI_ASSETS_DIR", "assets"),
            conversations_dir=_caminho(
                ambiente, "DELPHI_CONVERSATIONS_DIR", "conversations"
            ),
            asset_max_bytes=_inteiro(
                ambiente, "DELPHI_ASSET_MAX_BYTES", TETO_PADRAO_DO_ATIVO, minimo=1
            ),
            pool_min=pool_min,
            pool_max=pool_max,
            connect_timeout_seconds=_numero(
                ambiente, "DELPHI_DATABASE_CONNECT_TIMEOUT_SECONDS", 5.0
            ),
            statement_timeout_ms=_inteiro(
                ambiente, "DELPHI_DATABASE_STATEMENT_TIMEOUT_MS", 5000, minimo=1
            ),
            migrate_on_startup=_booleano(
                ambiente, "DELPHI_DATABASE_MIGRATE_ON_STARTUP", True
            ),
        )

    @property
    def enabled(self) -> bool:
        """Ha URL configurada. NAO afirma que o banco responde.

        A distincao e o `DB-BACK-002`: o backend e escolhido pela configuracao,
        nunca pela saude. Quem quer saber se responde le o `StoreStatus`.
        """
        return self.url is not None

    @property
    def mascarada(self) -> str | None:
        """A URL sem a senha. E esta que vai para log e para a tela."""
        if self.url is None:
            return None
        partes = urlsplit(self.url)
        if partes.password is None:
            return self.url
        usuario = partes.username or ""
        hospedeiro = partes.hostname or ""
        porta = f":{partes.port}" if partes.port else ""
        return urlunsplit(
            (
                partes.scheme,
                f"{usuario}:***@{hospedeiro}{porta}",
                partes.path,
                partes.query,
                partes.fragment,
            )
        )


def _exigir_esquema_postgresql(url: str) -> None:
    """Somente `postgresql://`.

    `postgres://` e recusado com mensagem propria porque e o que Heroku, Render
    e Supabase emitem — e uma recusa generica mandaria a pessoa procurar a
    diferenca de tres letras.

    A mensagem nunca ecoa a URL: uma URL invalida ainda pode ter senha dentro, e
    o traceback e o lugar de onde ela mais viaja (`DB-CONF-003`).
    """
    if url.startswith("postgresql://"):
        return
    if url.startswith("postgres://"):
        raise ConfiguracaoInvalida(
            "DELPHI_DATABASE_URL uses the postgres:// scheme. Delphi requires "
            "postgresql:// — add the missing 'ql' and keep the rest unchanged."
        )
    esquema = url.split("://", 1)[0] if "://" in url else "(none)"
    raise ConfiguracaoInvalida(
        f"DELPHI_DATABASE_URL must be a postgresql:// URL, got {esquema}://. "
        "PostgreSQL is the only relational engine Delphi supports; leave the "
        "variable unset to use the on-disk backend instead."
    )


def _caminho(ambiente: Mapping[str, str], chave: str, padrao: str) -> Path:
    return Path((ambiente.get(chave) or "").strip() or padrao)


def _inteiro(
    ambiente: Mapping[str, str], chave: str, padrao: int, *, minimo: int
) -> int:
    bruto = (ambiente.get(chave) or "").strip()
    if not bruto:
        return padrao
    try:
        valor = int(bruto)
    except ValueError:
        raise ConfiguracaoInvalida(
            f"{chave} must be an integer, got {bruto!r}."
        ) from None
    if valor < minimo:
        raise ConfiguracaoInvalida(f"{chave} must be at least {minimo}, got {valor}.")
    return valor


def _numero(ambiente: Mapping[str, str], chave: str, padrao: float) -> float:
    bruto = (ambiente.get(chave) or "").strip()
    if not bruto:
        return padrao
    try:
        valor = float(bruto)
    except ValueError:
        raise ConfiguracaoInvalida(
            f"{chave} must be a number, got {bruto!r}."
        ) from None
    if valor <= 0:
        raise ConfiguracaoInvalida(f"{chave} must be positive, got {valor}.")
    return valor


def _booleano(ambiente: Mapping[str, str], chave: str, padrao: bool) -> bool:
    bruto = (ambiente.get(chave) or "").strip().lower()
    if not bruto:
        return padrao
    if bruto in ("1", "true", "yes", "on"):
        return True
    if bruto in ("0", "false", "no", "off"):
        return False
    raise ConfiguracaoInvalida(
        f"{chave} must be a boolean (true/false), got {bruto!r}."
    )
