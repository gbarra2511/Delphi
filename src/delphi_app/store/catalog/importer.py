"""Validação determinística do CSV antes de qualquer escrita no banco."""

from __future__ import annotations

import csv
import hashlib
import re
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

from delphi_app.store.catalog.models import CatalogRow, ParsedCatalog

__all__ = ["parse_csv", "price_to_centavos", "sanitize_condo_fee"]

_REQUIRED_COLUMNS = frozenset(
    {
        "_merge_key", "transaction_type", "property_type", "price_sale_brl",
        "rent_monthly_brl", "city", "state", "neighborhood", "title",
        "_quality_score", "_bad_flag_count", "_source_snapshot_date",
    }
)
_PROPERTY_TYPES = frozenset({"apartamento", "casa", "cobertura", "outro"})
#: Termos que identificam anuncio NAO residencial pelo titulo.
#:
#: O catalogo traz "Conjunto de Salas" e "Casa Comercial" com
#: `property_type='casa'` e `bedrooms` nulo, e a origem perdeu
#: `flag_commercial_or_land` (todas as 656 linhas vem `False`). O titulo e o
#: unico campo que ainda carrega a informacao, entao e por ele que se filtra.
_TITULO_COMERCIAL = re.compile(
    r"\b(conjunto de salas?|sala comercial|salas? comerciais|casa comercial|"
    r"pr[ée]dio comercial|loja|lojas|galp[ãa]o|dep[óo]sito|terreno|lote|"
    r"pousada|hotel|fazenda|s[íi]tio|ch[áa]cara|garagem|vaga de garagem)\b",
    re.IGNORECASE,
)

#: Area minima plausivel para um residencial com dois ou mais quartos.
_AREA_MINIMA_MULTIQUARTO = Decimal("25")
#: Acima disto, vaga de garagem em residencial e anuncio comercial disfarcado.
_VAGAS_MAXIMAS = 8

_MOTIVO_NAO_RESIDENCIAL = "commercial or non-residential listing"
_MOTIVO_VAGAS_IMPLAUSIVEIS = "implausible parking count for a residential listing"
_MOTIVO_AREA_IMPLAUSIVEL = "implausible area for the declared bedroom count"
_MOTIVO_SEM_QUARTOS = "residential listing with no bedroom count"
_MOTIVOS_SANIDADE = frozenset(
    {
        _MOTIVO_NAO_RESIDENCIAL,
        _MOTIVO_VAGAS_IMPLAUSIVEIS,
        _MOTIVO_AREA_IMPLAUSIVEL,
        _MOTIVO_SEM_QUARTOS,
    }
)

#: No DF nao existe municipio alem de Brasilia: o resto sao regioes
#: administrativas. O catalogo as gravou como cidade, e quem pedia "Brasilia"
#: recebia 11 imoveis de 87.
#:
#: A normalizacao e por UF e nao por nome porque ha homonimo real: Cruzeiro e
#: regiao administrativa do DF e tambem municipio de Sao Paulo.
_DF = "DF"
_BRASILIA = "Brasília"
_TITLE_LOCATION = re.compile(
    r",\s*([^,]+?)\s+-\s*([^,]+),\s*([A-Z]{2})\s+-\s*\d",
    re.IGNORECASE,
)
_TITLE_NEIGHBORHOOD = re.compile(
    r"\bno bairro\s+(.+?)(?=,\s*\d+(?:[.,]\d+)?\s*m(?:²|2)\b|\s+-\s+|$)",
    re.IGNORECASE,
)
_CONDO_FEE_MAX_CENTAVOS = 1_000_000
_DESCRIPTION_MAX_LENGTH = 4_000


def _cidade_canonica(city: str, state: str) -> str:
    if (state or "").strip().upper() == _DF:
        return _BRASILIA
    return city


def _linha_insegura(
    title: str,
    property_type: str,
    area_m2: Decimal | None,
    bedrooms: int | None,
    parking_spaces: int | None,
) -> str | None:
    """O motivo para quarentenar a linha, ou `None` quando ela passa.

    A origem perdeu as flags de qualidade, entao o criterio e recalculado aqui.
    Funcao pura e separada do parser de proposito: ela e a regra que precisa de
    teste, e testa-la atraves de um CSV inteiro esconderia qual clausula pegou
    a linha.

    **Dado AUSENTE nunca quarentena.** Area desconhecida e ignorancia, nao erro;
    derrubar por ela tiraria do catalogo anuncio bom com preenchimento parcial.
    """
    if _TITULO_COMERCIAL.search(title or ""):
        return _MOTIVO_NAO_RESIDENCIAL

    if parking_spaces is not None and parking_spaces > _VAGAS_MAXIMAS:
        return _MOTIVO_VAGAS_IMPLAUSIVEIS

    if (
        area_m2 is not None
        and bedrooms is not None
        and bedrooms >= 2
        and area_m2 < _AREA_MINIMA_MULTIQUARTO
    ):
        return _MOTIVO_AREA_IMPLAUSIVEL

    # Residencial sem quarto e, na pratica, anuncio comercial que escapou do
    # titulo. `property_type='outro'` fica de fora: ele ja declara que nao sabe.
    if property_type in {"apartamento", "casa", "cobertura"} and bedrooms is None:
        return _MOTIVO_SEM_QUARTOS

    return None


def price_to_centavos(value: str | None) -> int:
    if value is None or not value.strip():
        return 0
    try:
        decimal = Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValueError("Price must be a decimal number.") from exc
    if not decimal.is_finite() or decimal < 0:
        raise ValueError("Price must be a non-negative decimal number.")
    return int(decimal * 100)


def sanitize_condo_fee(value: str | None, merge_key: str = "") -> int:
    fee, _ = _sanitize_condo_fee(value, merge_key)
    return fee


def parse_csv(path: Path) -> ParsedCatalog:
    """Analisa, corrige localização explícita e põe linhas inseguras em quarentena."""
    source_path = Path(path)
    raw = source_path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("Catalog CSV must be UTF-8 encoded.") from exc

    reader = csv.DictReader(text.splitlines())
    headers = set(reader.fieldnames or ())
    missing = sorted(_REQUIRED_COLUMNS - headers)
    if missing:
        raise ValueError(f"Catalog CSV is missing required columns: {', '.join(missing)}.")

    rows: list[CatalogRow] = []
    warnings: list[str] = []
    seen: set[str] = set()
    source_dates: list[date] = []
    rejected = sanity_rejected = condo_sanitized = description_null = url_null = 0
    location_corrected = city_corrected = state_corrected = neighborhood_corrected = 0

    for line_number, raw_row in enumerate(reader, start=2):
        parsed, row_date, quarantine = _parse_row(raw_row, line_number)
        if row_date is not None:
            source_dates.append(row_date)
        if quarantine is not None:
            rejected += 1
            sanity_rejected += any(
                quarantine.endswith(f"{motivo}.") for motivo in _MOTIVOS_SANIDADE
            )
            warnings.append(quarantine)
            continue
        assert parsed is not None and row_date is not None
        if parsed.merge_key in seen:
            rejected += 1
            warnings.append(
                f"Row {line_number}: duplicate merge key '{parsed.merge_key}' quarantined."
            )
            continue
        seen.add(parsed.merge_key)
        rows.append(parsed)
        warnings.extend(parsed.warnings)
        fields = {
            field
            for field in ("city", "state", "neighborhood")
            if any(f"title corrected {field} " in warning for warning in parsed.warnings)
        }
        city_corrected += "city" in fields
        state_corrected += "state" in fields
        neighborhood_corrected += "neighborhood" in fields
        location_corrected += bool(fields)
        condo_sanitized += any("condo_fee_brl sanitized" in w for w in parsed.warnings)
        description_null += parsed.description is None
        url_null += parsed.url is None

    if not rows:
        raise ValueError("Catalog CSV must contain at least one accepted row.")
    if not source_dates:
        raise ValueError("Catalog CSV must contain a valid source date.")
    return ParsedCatalog(
        rows=tuple(rows), csv_hash=digest,
        source_date_min=min(source_dates), source_date_max=max(source_dates),
        warnings=tuple(warnings), rejected_count=rejected,
        sanity_rejected_count=sanity_rejected,
        condo_sanitized_count=condo_sanitized,
        description_null_count=description_null, url_null_count=url_null,
        location_corrected_count=location_corrected,
        city_corrected_count=city_corrected,
        state_corrected_count=state_corrected,
        neighborhood_corrected_count=neighborhood_corrected,
    )


def _parse_row(
    row: dict[str, str | None], line_number: int
) -> tuple[CatalogRow | None, date | None, str | None]:
    def required(name: str) -> str:
        value = (row.get(name) or "").strip()
        if not value:
            raise ValueError(f"Row {line_number}: '{name}' must not be blank.")
        return value

    merge_key = required("_merge_key")
    purpose = required("transaction_type").lower()
    if purpose not in {"sale", "rent"}:
        raise ValueError(f"Row {line_number}: transaction_type must be 'sale' or 'rent'.")
    property_type = (row.get("property_type") or "").strip().lower()
    row_warnings: list[str] = []
    if not property_type:
        property_type = "outro"
        row_warnings.append(f"Row {line_number}: blank property_type mapped to 'outro'.")
    elif property_type not in _PROPERTY_TYPES:
        raise ValueError(f"Row {line_number}: property_type is unsupported.")

    source_date = _source_date(row.get("_source_snapshot_date"), line_number)
    bad_flags = _decimal(row.get("_bad_flag_count"), "_bad_flag_count", line_number)
    if bad_flags < 0:
        raise ValueError(f"Row {line_number}: _bad_flag_count must be non-negative.")
    if bad_flags > 0:
        return None, source_date, f"Row {line_number}: quality flags quarantined the row."

    price_field = "price_sale_brl" if purpose == "sale" else "rent_monthly_brl"
    raw_price = row.get(price_field)
    price_centavos = price_to_centavos(raw_price)
    if raw_price is None or not raw_price.strip():
        row_warnings.append(f"Row {line_number}: missing {price_field} mapped to zero.")

    title = required("title")
    city, state, neighborhood, corrections = _resolved_location(
        city=required("city"), state=required("state"),
        neighborhood=required("neighborhood"), title=title,
    )
    for field, old, new in corrections:
        row_warnings.append(
            f"Row {line_number}: title corrected {field} ({old!r} -> {new!r}); title is explicit."
        )

    cidade_normalizada = _cidade_canonica(city, state)
    if cidade_normalizada != city:
        row_warnings.append(
            f"Row {line_number}: city normalized ({city!r} -> {cidade_normalizada!r}); "
            "the Federal District has no municipality other than Brasília."
        )
        city = cidade_normalizada

    area_m2 = _optional_decimal(row.get("area_m2"), "area_m2", line_number)
    bedrooms = _optional_integer(row.get("bedrooms"), "bedrooms", line_number)
    parking_spaces = _optional_integer(
        row.get("parking_spaces"), "parking_spaces", line_number
    )
    insegura = _linha_insegura(
        title=title,
        property_type=property_type,
        area_m2=area_m2,
        bedrooms=bedrooms,
        parking_spaces=parking_spaces,
    )
    if insegura is not None:
        return None, source_date, f"Row {line_number}: {insegura}."

    condo_fee_centavos, condo_was_sanitized = _sanitize_condo_fee(
        row.get("condo_fee_brl"), merge_key
    )
    if condo_was_sanitized:
        row_warnings.append(f"Row {line_number}: condo_fee_brl sanitized to zero.")

    return CatalogRow(
        merge_key=merge_key, purpose=purpose, property_type=property_type,
        price_centavos=price_centavos, city=city, state=state,
        neighborhood=neighborhood, title=title,
        quality_score=_decimal(row.get("_quality_score"), "_quality_score", line_number),
        url=_optional(row.get("url")),
        area_m2=area_m2,
        bedrooms=bedrooms,
        bathrooms=_optional_integer(row.get("bathrooms"), "bathrooms", line_number),
        suites=_optional_integer(row.get("suites"), "suites", line_number),
        parking_spaces=parking_spaces,
        condo_fee_centavos=condo_fee_centavos,
        iptu_centavos=price_to_centavos(row.get("iptu_brl")),
        description=_truncate(_optional(row.get("description")), _DESCRIPTION_MAX_LENGTH),
        accepts_pets=None, accepts_fgts=None, warnings=tuple(row_warnings),
    ), source_date, None


def _resolved_location(
    *, city: str, state: str, neighborhood: str, title: str
) -> tuple[str, str, str, list[tuple[str, str, str]]]:
    """Título Lugarcerto explícito prevalece sobre colunas estruturadas divergentes."""
    match = _TITLE_LOCATION.search(title)
    if match:
        title_neighborhood, title_city, title_state = (
            part.strip(" ,-") for part in match.groups()
        )
        resolved = (title_city, title_state.upper(), title_neighborhood)
    else:
        resolved_neighborhood = neighborhood
        if _normalized(neighborhood) == _normalized(city):
            fallback = _TITLE_NEIGHBORHOOD.search(title)
            if fallback is not None:
                resolved_neighborhood = fallback.group(1).strip(" ,-")
        resolved = (city, state, resolved_neighborhood)

    corrections: list[tuple[str, str, str]] = []
    for field, old, new in zip(("city", "state", "neighborhood"), (city, state, neighborhood), resolved):
        if _normalized(old) != _normalized(new):
            corrections.append((field, old, new))
    return (*resolved, corrections)


def _normalized(value: str) -> str:
    text = unicodedata.normalize("NFKD", value)
    return " ".join(
        "".join(char for char in text if not unicodedata.combining(char)).casefold().split()
    )


def _source_date(value: str | None, line_number: int) -> date:
    try:
        return date.fromisoformat((value or "").strip()[:10])
    except ValueError as exc:
        raise ValueError(f"Row {line_number}: _source_snapshot_date must be an ISO date.") from exc


def _decimal(value: str | None, field: str, line_number: int) -> Decimal:
    try:
        parsed = Decimal((value or "").strip())
    except InvalidOperation as exc:
        raise ValueError(f"Row {line_number}: {field} must be a decimal number.") from exc
    if not parsed.is_finite():
        raise ValueError(f"Row {line_number}: {field} must be finite.")
    return parsed


def _optional_decimal(value: str | None, field: str, line_number: int) -> Decimal | None:
    if value is None or not value.strip():
        return None
    parsed = _decimal(value, field, line_number)
    if parsed < 0:
        raise ValueError(f"Row {line_number}: {field} must be non-negative.")
    return parsed


def _optional_integer(value: str | None, field: str, line_number: int) -> int | None:
    parsed = _optional_decimal(value, field, line_number)
    if parsed is None:
        return None
    if parsed != parsed.to_integral_value():
        raise ValueError(f"Row {line_number}: {field} must be an integer.")
    return int(parsed)


def _optional(value: str | None) -> str | None:
    cleaned = (value or "").strip()
    return cleaned or None


def _truncate(value: str | None, maximum: int) -> str | None:
    return None if value is None else value[:maximum]


def _sanitize_condo_fee(value: str | None, _merge_key: str) -> tuple[int, bool]:
    if value is None or not value.strip():
        return 0, False
    try:
        raw = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("Condominium fee must be a decimal number.") from exc
    if not raw.is_finite():
        return 0, False
    fee = price_to_centavos(value)
    return (0, True) if fee > _CONDO_FEE_MAX_CENTAVOS else (fee, False)
