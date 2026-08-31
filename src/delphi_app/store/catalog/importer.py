"""Deterministic CSV validation before any database write."""

from __future__ import annotations

import csv
import hashlib
import re
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

from delphi_app.store.catalog.models import CatalogRow, ParsedCatalog

__all__ = ["parse_csv", "price_to_centavos", "sanitize_condo_fee"]

_REQUIRED_COLUMNS = frozenset(
    {
        "_merge_key",
        "transaction_type",
        "property_type",
        "price_sale_brl",
        "rent_monthly_brl",
        "city",
        "state",
        "neighborhood",
        "title",
        "_quality_score",
        "_bad_flag_count",
        "_source_snapshot_date",
    }
)
_PROPERTY_TYPES = frozenset({"apartamento", "casa", "cobertura", "outro"})
_DESCRIPTION_NEIGHBORHOOD = re.compile(r"\bno bairro\s+(.+?)\s+em\s+[^.!]+\.", re.IGNORECASE)
_TITLE_NEIGHBORHOOD = re.compile(r"\bno bairro\s+(.+?)(?:,|\s+-|$)", re.IGNORECASE)
_CONDO_FEE_MAX_CENTAVOS = 1_000_000
_DESCRIPTION_MAX_LENGTH = 500


def price_to_centavos(value: str | None) -> int:
    """Convert a decimal BRL amount to centavos without float rounding error."""
    if value is None or not value.strip():
        return 0
    try:
        decimal = Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValueError("Price must be a decimal number.") from exc
    if not decimal.is_finite() or decimal < 0:
        raise ValueError("Price must be a non-negative decimal number.")
    return int(decimal * 100)


def sanitize_condo_fee(value: str | None, merge_key: str) -> int:
    """Convert a valid condominium fee to centavos or mark an outlier as unknown."""
    fee_centavos, _ = _sanitize_condo_fee(value, merge_key)
    return fee_centavos


def parse_csv(path: Path) -> ParsedCatalog:
    """Parse a catalog and quarantine rows marked unsafe by source metadata.

    Structural corruption remains fail-fast. Rows with source quality flags or
    duplicate merge keys are counted and omitted before any later database I/O.
    """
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
    all_warnings: list[str] = []
    seen_keys: set[str] = set()
    source_dates: list[date] = []
    rejected_count = 0
    condo_sanitized_count = 0
    description_null_count = 0
    url_null_count = 0
    for line_number, row in enumerate(reader, start=2):
        parsed, row_date, quarantine_warning = _parse_row(row, line_number)
        if row_date is not None:
            source_dates.append(row_date)
        if quarantine_warning is not None:
            rejected_count += 1
            all_warnings.append(quarantine_warning)
            continue
        assert parsed is not None
        assert row_date is not None
        if parsed.merge_key in seen_keys:
            rejected_count += 1
            all_warnings.append(
                f"Row {line_number}: duplicate merge key '{parsed.merge_key}' quarantined."
            )
            continue
        seen_keys.add(parsed.merge_key)
        rows.append(parsed)
        all_warnings.extend(parsed.warnings)
        condo_sanitized_count += sum(
            "condo_fee_brl sanitized" in warning for warning in parsed.warnings
        )
        description_null_count += parsed.description is None
        url_null_count += parsed.url is None

    if not rows:
        raise ValueError("Catalog CSV must contain at least one accepted row.")
    return ParsedCatalog(
        rows=tuple(rows),
        csv_hash=digest,
        source_date_min=min(source_dates),
        source_date_max=max(source_dates),
        warnings=tuple(all_warnings),
        rejected_count=rejected_count,
        condo_sanitized_count=condo_sanitized_count,
        description_null_count=description_null_count,
        url_null_count=url_null_count,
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
    transaction_type = required("transaction_type").lower()
    if transaction_type not in {"sale", "rent"}:
        raise ValueError(f"Row {line_number}: transaction_type must be 'sale' or 'rent'.")
    property_type = (row.get("property_type") or "").strip().lower()
    warnings: list[str] = []
    if not property_type:
        property_type = "outro"
        warnings.append(f"Row {line_number}: blank property_type mapped to 'outro'.")
    elif property_type not in _PROPERTY_TYPES:
        raise ValueError(f"Row {line_number}: property_type is unsupported.")

    source_date = _source_date(row.get("_source_snapshot_date"), line_number)
    bad_flags = _decimal(row.get("_bad_flag_count"), "_bad_flag_count", line_number)
    if bad_flags < 0:
        raise ValueError(f"Row {line_number}: _bad_flag_count must be non-negative.")
    if bad_flags > 0:
        return None, source_date, f"Row {line_number}: quality flags quarantined the row."

    price_field = "price_sale_brl" if transaction_type == "sale" else "rent_monthly_brl"
    raw_price = row.get(price_field)
    price_centavos = price_to_centavos(raw_price)
    if raw_price is None or not raw_price.strip():
        warnings.append(f"Row {line_number}: missing {price_field} mapped to zero.")

    city = required("city")
    neighborhood = _correct_neighborhood(
        row,
        city=city,
        neighborhood=required("neighborhood"),
    )
    condo_fee_centavos, condo_sanitized = _sanitize_condo_fee(
        row.get("condo_fee_brl"), merge_key
    )
    if condo_sanitized:
        warnings.append(f"Row {line_number}: condo_fee_brl sanitized to zero.")

    return (
        CatalogRow(
            merge_key=merge_key,
            transaction_type=transaction_type,
            property_type=property_type,
            price_centavos=price_centavos,
            city=city,
            state=required("state"),
            neighborhood=neighborhood,
            title=required("title"),
            quality_score=_decimal(row.get("_quality_score"), "_quality_score", line_number),
            url=_optional(row.get("url")),
            area_m2=_optional_decimal(row.get("area_m2"), "area_m2", line_number),
            bedrooms=_optional_integer(row.get("bedrooms"), "bedrooms", line_number),
            bathrooms=_optional_integer(row.get("bathrooms"), "bathrooms", line_number),
            suites=_optional_integer(row.get("suites"), "suites", line_number),
            parking_spaces=_optional_integer(
                row.get("parking_spaces"), "parking_spaces", line_number
            ),
            condo_fee_centavos=condo_fee_centavos,
            iptu_centavos=price_to_centavos(row.get("iptu_brl")),
            description=_truncate(_optional(row.get("description")), _DESCRIPTION_MAX_LENGTH),
            accepts_pets=None,
            accepts_fgts=None,
            warnings=tuple(warnings),
        ),
        source_date,
        None,
    )


def _correct_neighborhood(
    row: dict[str, str | None], *, city: str, neighborhood: str
) -> str:
    """Replace a city placeholder only when the same record names a neighborhood."""
    if _normalized(neighborhood) != _normalized(city):
        return neighborhood

    description = (row.get("description") or "").strip()
    match = _DESCRIPTION_NEIGHBORHOOD.search(description)
    if match is None and not description:
        match = _TITLE_NEIGHBORHOOD.search((row.get("title") or "").strip())
    if match is None:
        return neighborhood

    corrected = match.group(1).strip()
    return corrected if _normalized(corrected) != _normalized(neighborhood) else neighborhood


def _normalized(value: str) -> str:
    return " ".join(value.casefold().split())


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


def _sanitize_condo_fee(value: str | None, merge_key: str) -> tuple[int, bool]:
    """Return stored cents and whether an excessive source value was removed."""
    if value is None or not value.strip():
        return 0, False
    try:
        raw_value = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("Condominium fee must be a decimal number.") from exc
    if not raw_value.is_finite():
        return 0, False
    fee_centavos = price_to_centavos(value)
    if fee_centavos > _CONDO_FEE_MAX_CENTAVOS:
        return 0, True
    return fee_centavos, False
