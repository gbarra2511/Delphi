"""Handlers de mock que respondem AOS ARGUMENTOS.

A versao anterior do registro devolvia sempre a mesma coisa, confundindo
"deterministico" com "constante". Um modelo que chamava a ferramenta com
argumentos errados recebia o mesmo retorno de um que acertou, e o erro ficava
invisivel no resto do turno — justamente a diferenca que a avaliacao existe para
capturar.

Aqui o mock e **funcao pura dos argumentos**: mesmos argumentos, mesmo
resultado, sempre. Determinismo preservado, discriminacao recuperada.

Os handlers sao GENERICOS e os dados vem do perfil (`mock_data`). E o que
permite as ferramentas do estudo real viverem fora do versionamento enquanto o
mecanismo fica no codigo.
"""

from __future__ import annotations

import csv
import math
import re
import unicodedata
from pathlib import Path
from typing import Callable

from delphi_app.tools.midias import (
    CAMPO_DIGEST,
    CAMPO_MIDIAS,
    FORMATO_DA_LINHA,
    linha_de_midia,
)

#: Como o dataset real formata o catalogo de midias. Nao e escolha estetica: os
#: modelos foram fine-tunados lendo exatamente esta forma, e mudar o formato
#: mediria a capacidade deles de ler um formato novo.
#:
#: A definicao MUDOU DE CASA para `tools/midias.py` quando a rota de catalogo
#: passou a devolver a linha pronta para a tela de curadoria: com a string escrita
#: em dois lugares, a copia esquecida seria a que continua produzindo a linha
#: velha. O apelido fica porque e por este nome que o teste que congela o formato
#: procura — e ele e o unico guarda que essa string tem.
_MEDIA_LINE = FORMATO_DA_LINHA

#: Caminhos relativos declarados no `tools.json` da aplicacao partem da raiz do
#: projeto, a mesma raiz da qual `__main__.py` carrega o registro. Caminho
#: absoluto continua aceito para perfis locais fora do repositorio.
_PROJECT_ROOT = Path(__file__).resolve().parents[3]

#: O handler recusa um CSV parecido, mas incompativel, em vez de transformar
#: coluna ausente em uma busca vazia — vazio pareceria uma resposta valida do
#: catalogo e esconderia a causa no turno do modelo.
_PROPERTY_COLUMNS = {
    "_merge_key",
    "source_listing_id",
    "source_name",
    "url",
    "title",
    "description",
    "transaction_type",
    "property_type",
    "price_sale_brl",
    "rent_monthly_brl",
    "condo_fee_brl",
    "iptu_brl",
    "area_m2",
    "bedrooms",
    "bathrooms",
    "parking_spaces",
    "city",
    "state",
    "neighborhood",
    "_source_snapshot_date",
}

_TEXT_FILTERS = {
    "city": "city",
    "state": "state",
    "neighborhood": "neighborhood",
    "purpose": "transaction_type",
    "property_type": "property_type",
}

_EXACT_NUMERIC_FILTERS = {
    "bedrooms": "bedrooms",
    "bathrooms": "bathrooms",
    "parking_spaces": "parking_spaces",
}

_MIN_FILTERS = {
    "min_price": None,
    "min_bedrooms": "bedrooms",
    "min_bathrooms": "bathrooms",
    "min_parking_spaces": "parking_spaces",
    "min_area_m2": "area_m2",
}

_MAX_FILTERS = {
    "max_price": None,
    "max_bedrooms": "bedrooms",
    "max_bathrooms": "bathrooms",
    "max_parking_spaces": "parking_spaces",
    "max_area_m2": "area_m2",
}

_INTEGER_FILTERS = {
    "bedrooms",
    "bathrooms",
    "parking_spaces",
    "min_bedrooms",
    "max_bedrooms",
    "min_bathrooms",
    "max_bathrooms",
    "min_parking_spaces",
    "max_parking_spaces",
}

_FILTER_RANGES = (
    ("min_price", "max_price"),
    ("min_bedrooms", "max_bedrooms"),
    ("min_bathrooms", "max_bathrooms"),
    ("min_parking_spaces", "max_parking_spaces"),
    ("min_area_m2", "max_area_m2"),
)

_PURPOSE_WORDS = {
    "sale": ("comprar", "compra", "venda", "adquirir", "financiar"),
    "rent": ("alugar", "aluguel", "locacao", "locar"),
}

_PROPERTY_TYPE_WORDS = {
    "apartamento": ("apartamento", "apartamentos", "apto"),
    "casa": ("casa", "casas"),
    "cobertura": ("cobertura", "coberturas"),
}

_CITY_ALIASES = {
    "belo horizonte": ("bh",),
    "sao paulo": ("sampa",),
    "rio de janeiro": ("rio de janeiro",),
}


def _catalog_path(data: dict) -> Path | None:
    configured = data.get("catalog_path")
    if not isinstance(configured, str) or not configured.strip():
        return None
    path = Path(configured).expanduser()
    return path if path.is_absolute() else _PROJECT_ROOT / path


def _load_property_catalog(data: dict) -> tuple[list[dict] | None, dict | None]:
    """Carrega o snapshot configurado sem transformar falha em lista vazia."""
    path = _catalog_path(data)
    if path is None:
        return None, {
            "error": "catalog_path_missing",
            "message": "The tool has no configured catalog_path.",
        }

    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            fields = set(reader.fieldnames or [])
            missing = sorted(_PROPERTY_COLUMNS - fields)
            if missing:
                return None, {
                    "error": "invalid_catalog_schema",
                    "message": "The property catalog is missing required columns.",
                    "missing_columns": missing,
                }
            rows = list(reader)
    except (OSError, UnicodeError, csv.Error) as exc:
        return None, {
            "error": "catalog_unavailable",
            "message": f"The configured property catalog could not be read: {exc}.",
        }

    keys = [row.get("_merge_key", "").strip() for row in rows]
    duplicates = sorted(key for key, count in _counts(keys).items() if key and count > 1)
    if any(not key for key in keys) or duplicates:
        return None, {
            "error": "invalid_catalog_keys",
            "message": "Every property must have one unique, non-empty _merge_key.",
            "duplicate_keys": duplicates,
            "missing_key_rows": sum(not key for key in keys),
        }
    return rows, None


def _counts(values: list[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return counts


def _normalized(value) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    without_accents = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join(without_accents.casefold().split())


def _words(value) -> str:
    """Texto normalizado com pontuação removida e limites estáveis."""
    return " " + re.sub(r"[^a-z0-9]+", " ", _normalized(value)).strip() + " "


def _mentions(text: str, value: str) -> bool:
    phrase = _words(value).strip()
    return bool(phrase) and f" {phrase} " in text


def _numbers_mentioned(messages: list[str]) -> set[float]:
    """Números efetivamente escritos pelo cliente, incluindo ``500 mil``."""
    values: set[float] = set()
    for message in messages:
        normalized = _normalized(message)
        for match in re.finditer(
            r"(?<!\w)(\d{1,3}(?:\.\d{3})+|\d+(?:,\d+)?)\s*"
            r"(milhoes?|milhao|mil|k)?\b",
            normalized,
        ):
            raw, scale = match.groups()
            number = float(raw.replace(".", "").replace(",", "."))
            if scale in {"mil", "k"}:
                number *= 1_000
            elif scale in {"milhao", "milhoes"}:
                number *= 1_000_000
            values.add(number)
    return values


def _number(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _property_price(row: dict) -> float | None:
    field = "price_sale_brl" if row.get("transaction_type") == "sale" else "rent_monthly_brl"
    return _number(row.get(field))


def _title_location(row: dict) -> tuple[str, str, str] | None:
    """Extrai ``bairro - cidade, UF`` dos títulos padronizados do Lugarcerto."""
    match = re.search(
        r",\s*([^,]+?)\s+-\s*([^,]+),\s*([A-Z]{2})\s+-\s*\d",
        str(row.get("title") or ""),
    )
    if not match:
        return None
    return tuple(part.strip(" ,-") for part in match.groups())


def _property_city(row: dict) -> str:
    location = _title_location(row)
    return location[1] if location else str(row.get("city") or "").strip()


def _property_state(row: dict) -> str:
    location = _title_location(row)
    return location[2] if location else str(row.get("state") or "").strip()


def _property_neighborhood(row: dict) -> str | None:
    """Resolve o bairro sem aceitar o fallback de cidade do Lugarcerto.

    Nesse snapshot, vários anúncios trazem ``Belo Horizonte`` também na coluna
    ``neighborhood``. O título, porém, conserva o bairro em um de dois formatos
    estáveis: ``no bairro X, 68m²`` ou ``à venda, X - Belo Horizonte``. Usar o
    valor bruto fazia um filtro por bairro retornar zero justamente nos imóveis
    mais úteis para a PoC.
    """
    location = _title_location(row)
    if location:
        return location[0] or None

    neighborhood = str(row.get("neighborhood") or "").strip()
    city = _property_city(row)
    if neighborhood and _normalized(neighborhood) != _normalized(city):
        return neighborhood

    title = str(row.get("title") or "")
    by_label = re.search(
        r"\bno bairro\s+(.+?)(?=,\s*\d+(?:[.,]\d+)?\s*m(?:²|2)\b|\s+-\s+|$)",
        title,
        flags=re.IGNORECASE,
    )
    if by_label:
        return by_label.group(1).strip(" ,-") or None

    return None


def validar_busca_imoveis(
    arguments: dict, data: dict, user_messages: list[str]
) -> dict | None:
    """Recusa filtros que não têm origem em uma fala do cliente.

    O modelo continua escolhendo a ferramenta e montando os argumentos — isso é
    dado da comparação. A guarda só impede que uma suposição, como escolher São
    Paulo sem a pessoa dizer onde procura, seja convertida em cinco anúncios
    reais e ganhe aparência de verdade.
    """
    if not user_messages:
        return None

    rows, catalog_error = _load_property_catalog(data)
    if catalog_error:
        return catalog_error
    assert rows is not None

    texts = [_words(message) for message in user_messages]
    all_text = " ".join(texts)

    cities: dict[str, str] = {}
    city_states: dict[str, set[str]] = {}
    neighborhoods: dict[str, set[str]] = {}
    for row in rows:
        city = _property_city(row)
        state = _property_state(row)
        neighborhood = _property_neighborhood(row)
        if city:
            city_key = _normalized(city)
            cities.setdefault(city_key, city)
            if state:
                city_states.setdefault(city_key, set()).add(_normalized(state))
        if city and neighborhood:
            neighborhoods.setdefault(_normalized(neighborhood), set()).add(city_key)

    # A menção mais recente de localização ganha. Isso permite "na verdade,
    # Belo Horizonte" sem aceitar a cidade abandonada de um turno anterior.
    allowed_cities: set[str] = set()
    allowed_neighborhoods: set[str] = set()
    location_text = ""
    for text in reversed(texts):
        mentioned_cities = {
            key
            for key, display in cities.items()
            if _mentions(text, display)
            or any(_mentions(text, alias) for alias in _CITY_ALIASES.get(key, ()))
        }
        mentioned_neighborhoods = {
            key for key in neighborhoods if _mentions(text, key)
        }
        # Bairro só determina cidade quando o catálogo o associa a uma única
        # cidade. "Centro", por exemplo, nunca autoriza escolher uma delas.
        inferred_cities = set().union(
            *(
                neighborhoods[key]
                for key in mentioned_neighborhoods
                if len(neighborhoods[key]) == 1
            )
        )
        if mentioned_cities or inferred_cities:
            allowed_cities = mentioned_cities | inferred_cities
            allowed_neighborhoods = mentioned_neighborhoods
            location_text = text
            break

    unsupported: dict[str, object] = {}
    city_argument = arguments.get("city")
    if (
        city_argument not in (None, "")
        and _normalized(city_argument) not in allowed_cities
    ):
        unsupported["city"] = city_argument

    neighborhood_argument = arguments.get("neighborhood")
    if (
        neighborhood_argument not in (None, "")
        and _normalized(neighborhood_argument) not in allowed_neighborhoods
        and not _mentions(all_text, str(neighborhood_argument))
    ):
        unsupported["neighborhood"] = neighborhood_argument

    state_argument = arguments.get("state")
    if state_argument not in (None, ""):
        state_key = _normalized(state_argument)
        states_from_city = (
            set().union(*(city_states.get(city, set()) for city in allowed_cities))
            if allowed_cities
            else set()
        )
        if state_key not in states_from_city and not _mentions(location_text, state_key):
            unsupported["state"] = state_argument

    purpose_argument = arguments.get("purpose")
    if purpose_argument not in (None, "") and not any(
        _mentions(all_text, word)
        for word in _PURPOSE_WORDS.get(_normalized(purpose_argument), ())
    ):
        unsupported["purpose"] = purpose_argument

    type_argument = arguments.get("property_type")
    if type_argument not in (None, "") and not any(
        _mentions(all_text, word)
        for word in _PROPERTY_TYPE_WORDS.get(_normalized(type_argument), ())
    ):
        unsupported["property_type"] = type_argument

    mentioned_numbers = _numbers_mentioned(user_messages)
    for field in {
        *_EXACT_NUMERIC_FILTERS,
        *_MIN_FILTERS,
        *_MAX_FILTERS,
    }:
        value = arguments.get(field)
        if value is None:
            continue
        number = _number(value)
        if number is not None and not any(
            math.isclose(number, mentioned, rel_tol=0, abs_tol=1e-9)
            for mentioned in mentioned_numbers
        ):
            unsupported[field] = value

    if not unsupported:
        return None
    return {
        "error": "unsupported_filter_values",
        "message": (
            "A busca não foi executada porque estes filtros não foram "
            "informados pelo cliente. Peça somente os dados necessários e não "
            "invente valores."
        ),
        "unsupported_filters": unsupported,
        "action": "ask_user_for_missing_information",
    }


def _positive_integer(value, *, default: int, maximum: int) -> int | None:
    if value is None:
        return default
    if isinstance(value, bool):
        return None
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    if parsed <= 0 or parsed != _number(value):
        return None
    return min(parsed, maximum)


def _property_summary(row: dict, *, media_ready_ids: set[str] | None = None) -> dict:
    neighborhood = _property_neighborhood(row)
    return {
        "property_id": row["_merge_key"],
        "source_listing_id": row["source_listing_id"],
        "title": row["title"],
        "purpose": row["transaction_type"],
        "property_type": row["property_type"] or None,
        "price_brl": _property_price(row),
        "area_m2": _number(row["area_m2"]),
        "bedrooms": _number(row["bedrooms"]),
        "bathrooms": _number(row["bathrooms"]),
        "parking_spaces": _number(row["parking_spaces"]),
        "city": _property_city(row),
        "state": _property_state(row),
        "neighborhood": neighborhood,
        "source": f"{row['source_name']} · snapshot {row['_source_snapshot_date']}",
        "snapshot_date": row["_source_snapshot_date"],
        "availability_status": "not_verified",
        "has_images": row["_merge_key"] in media_ready_ids if media_ready_ids else False,
    }


def buscar_imoveis_csv(arguments: dict, data: dict) -> dict:
    """Busca deterministica no snapshot CSV configurado pela ferramenta.

    Filtros textuais sao igualdade sem acento e sem diferenca entre maiusculas;
    nao ha fuzzy matching escondido. O resultado e ordenado por preco e chave,
    portanto a mesma entrada e o mesmo arquivo sempre produzem a mesma pagina.
    """
    rows, error = _load_property_catalog(data)
    if error:
        return error
    assert rows is not None

    required = data.get("required_filters") or []
    missing = [name for name in required if arguments.get(name) in (None, "")]
    if missing:
        return {
            "error": "missing_required_filters",
            "message": "Required search filters are missing.",
            "missing_filters": missing,
        }

    default_limit = int(data.get("default_limit") or 5)
    maximum_limit = int(data.get("max_limit") or 20)
    limit = _positive_integer(
        arguments.get("limit"), default=default_limit, maximum=maximum_limit
    )
    if limit is None:
        return {
            "error": "invalid_limit",
            "message": "limit must be a positive integer.",
        }

    applied: dict = {}
    for argument, column in _TEXT_FILTERS.items():
        value = arguments.get(argument)
        if value in (None, ""):
            continue
        target = _normalized(value)
        def value_for(row: dict) -> object:
            if argument == "neighborhood":
                return _property_neighborhood(row)
            if argument == "city":
                return _property_city(row)
            if argument == "state":
                return _property_state(row)
            return row.get(column)

        rows = [row for row in rows if _normalized(value_for(row)) == target]
        applied[argument] = value

    numeric_filters = {
        **_EXACT_NUMERIC_FILTERS,
        **_MIN_FILTERS,
        **_MAX_FILTERS,
    }
    invalid_numeric: list[str] = []
    parsed_numeric: dict[str, float] = {}
    for argument, column in numeric_filters.items():
        value = arguments.get(argument)
        if value is None:
            continue
        number = _number(value)
        if (
            number is None
            or number < 0
            or (argument in _INTEGER_FILTERS and not number.is_integer())
        ):
            invalid_numeric.append(argument)
            continue
        parsed_numeric[argument] = number
        field_value = (
            _property_price
            if column is None
            else lambda row, c=column: _number(row.get(c))
        )
        if argument in _EXACT_NUMERIC_FILTERS:
            rows = [
                row
                for row in rows
                if (current := field_value(row)) is not None and current == number
            ]
        elif argument in _MIN_FILTERS:
            rows = [
                row
                for row in rows
                if (current := field_value(row)) is not None and current >= number
            ]
        else:
            rows = [
                row
                for row in rows
                if (current := field_value(row)) is not None and current <= number
            ]
        applied[argument] = number

    if invalid_numeric:
        return {
            "error": "invalid_filters",
            "message": "Numeric filters must be finite, non-negative numbers.",
            "invalid_filters": sorted(invalid_numeric),
        }

    invalid_ranges = [
        [minimum, maximum]
        for minimum, maximum in _FILTER_RANGES
        if minimum in parsed_numeric
        and maximum in parsed_numeric
        and parsed_numeric[minimum] > parsed_numeric[maximum]
    ]
    if invalid_ranges:
        return {
            "error": "invalid_filter_ranges",
            "message": "Minimum filters cannot be greater than maximum filters.",
            "invalid_ranges": invalid_ranges,
        }

    media_ready_ids = {
        str(item)
        for item in data.get("media_ready_property_ids") or []
        if isinstance(item, str)
    }
    ordered = sorted(
        rows,
        key=lambda row: (
            bool(media_ready_ids) and row["_merge_key"] not in media_ready_ids,
            _property_price(row) is None,
            _property_price(row) or 0.0,
            row["_merge_key"],
        ),
    )
    return {
        "total": len(ordered),
        "returned": min(len(ordered), limit),
        "limit": limit,
        "sort": (
            "media_ready_desc,price_asc,property_id_asc"
            if media_ready_ids
            else "price_asc,property_id_asc"
        ),
        "media_coverage": {
            "curated_results_first": bool(media_ready_ids),
            "catalog_properties_with_images": len(media_ready_ids),
        },
        "filters_applied": applied,
        "properties": [
            _property_summary(row, media_ready_ids=media_ready_ids)
            for row in ordered[:limit]
        ],
    }


def _media_catalog(data: dict) -> dict:
    direct = data.get("imoveis")
    if isinstance(direct, dict):
        return direct
    nested = data.get("catalogo")
    if isinstance(nested, dict):
        if isinstance(nested.get("imoveis"), dict):
            return nested["imoveis"]
        return nested
    return {}


def _property_medias(row: dict, data: dict) -> list[dict]:
    catalog = _media_catalog(data)
    entry = catalog.get(row["_merge_key"]) or catalog.get(row["source_listing_id"])
    if not isinstance(entry, dict):
        return []

    required = ("mime", "arquivo", "categoria", "ordem")
    valid = [
        media
        for media in entry.get("midias") or []
        if isinstance(media, dict) and all(field in media for field in required)
    ]
    medias: list[dict] = []
    for media in sorted(valid, key=lambda item: _to_int(item.get("ordem"))):
        rendered = _midia_apresentada(media)
        rendered["ordem"] = _to_int(media["ordem"])
        medias.append(rendered)
    return medias


def detalhes_imovel_csv(arguments: dict, data: dict) -> dict:
    """Devolve a ficha real do snapshot por `_merge_key`, nunca por posicao."""
    property_id = str(arguments.get("property_id") or "").strip()
    if not property_id:
        return {
            "error": "missing_property_id",
            "message": "property_id is required and must be a catalog _merge_key.",
        }

    rows, error = _load_property_catalog(data)
    if error:
        return error
    assert rows is not None
    row = next((item for item in rows if item["_merge_key"] == property_id), None)
    if row is None:
        return {
            "error": "unknown_property",
            "message": f"Property {property_id} was not found in the configured snapshot.",
        }

    condo = _number(row["condo_fee_brl"])
    sale_price = _number(row["price_sale_brl"])
    warnings = ["availability_not_verified", "suites_excluded_unreliable_source"]
    if condo is not None and (
        condo > 20_000 or (sale_price is not None and condo >= sale_price)
    ):
        condo = None
        warnings.append("condo_fee_excluded_as_suspicious")
    if row["neighborhood"] and _normalized(row["neighborhood"]) == _normalized(
        row["city"]
    ) and _property_neighborhood(row) is None:
        warnings.append("neighborhood_may_be_city_fallback")

    details = {
        **_property_summary(row),
        "description": row["description"] or None,
        "charges": {
            "condo_fee_brl": condo,
            "iptu_brl": _number(row["iptu_brl"]),
            "iptu_period": "not_declared",
        },
        "source": {
            "name": row["source_name"],
            "url": row["url"],
            "scraped_at": row.get("scraped_at") or None,
        },
        "data_warnings": warnings,
    }
    medias = _property_medias(row, data)
    if medias:
        details["has_images"] = True
        details[CAMPO_MIDIAS] = medias
    return details


def catalogo_de_midias(arguments: dict, data: dict) -> str:
    """`discoverAvailableMedias` — devolve o catalogo em TEXTO.

    Texto e nao JSON porque e assim que o dataset real responde. O campo `O`
    (ordem) e a chave: e o indice que `present_property` consome depois.
    """
    imovel_id = str(arguments.get("id") or "")
    catalogo = (data.get("imoveis") or {}).get(imovel_id)
    if not catalogo:
        return f"Nenhuma midia encontrada para o imovel {imovel_id}."

    linhas = [
        linha_de_midia(tipo=m["tipo"], ordem=m["ordem"], categoria=m["categoria"])
        for m in sorted(catalogo["midias"], key=lambda m: m["ordem"])
    ]
    return (
        f"Nome do empreendimento: {catalogo['nome']}\n"
        "Midias disponiveis (Tipo (T), Ordem (O) e Categoria (C)): \n"
        + "\n".join(linhas)
    )


def _midia_apresentada(midia: dict) -> dict:
    """Uma midia como o modelo (e a conversa) a recebem.

    `type` e `filename` sao o que o dataset real ja devolvia, e continuam
    primeiro e com o mesmo nome: o modelo foi fine-tunado lendo este retorno, e
    renomear um campo mediria a capacidade dele de ler um retorno novo.

    `sha256` e ACRESCENTADO, e so quando ha ativo correspondente. Sem ele a
    conversa nao tem como saber quais BYTES a resposta mostrou — `filename` e
    rastro, nao identidade: o mesmo `fachada.png` pode ser outra foto amanha, e
    uma rodada que afirmou "o modelo apresentou a fachada" viraria inverificavel.

    Ausente e nao `None` quando nao ha ativo. `None` seria um terceiro valor com
    o mesmo significado, e o modelo leria uma chave que nao diz nada — enquanto a
    ausencia e exatamente o que o catalogo esta afirmando.
    """
    apresentada = {
        "type": midia["mime"],
        "filename": midia["arquivo"],
        "categoria": midia["categoria"],
    }
    digest = midia.get("asset_sha")
    if digest:
        apresentada[CAMPO_DIGEST] = digest
    return apresentada


def apresentar_imovel(arguments: dict, data: dict) -> dict:
    """`present_property` — devolve as midias das ordens pedidas.

    **Ordem inexistente vira erro nomeando o indice invalido.** E o ponto
    inteiro do handler: sem isso, escolher a imagem errada teria exatamente o
    mesmo efeito que escolher a certa, e a diferenca ficaria invisivel.
    """
    imovel_id = str(arguments.get("property_id") or "")
    catalogo = (data.get("imoveis") or {}).get(imovel_id)
    if not catalogo:
        return {"error": "unknown_property", "message": f"Imovel {imovel_id} nao existe."}

    por_ordem = {int(m["ordem"]): m for m in catalogo["midias"]}
    pedidas = arguments.get("orders")
    if not isinstance(pedidas, list) or not pedidas:
        return {
            "error": "missing_orders",
            "message": "`orders` precisa ser uma lista de ordens do catalogo.",
        }

    invalidas = [o for o in pedidas if _to_int(o) not in por_ordem]
    if invalidas:
        return {
            "error": "invalid_order",
            "message": (
                f"Ordem(ns) inexistente(s) no imovel {imovel_id}: "
                f"{', '.join(str(o) for o in invalidas)}. "
                f"Disponiveis: {', '.join(str(o) for o in sorted(por_ordem))}."
            ),
        }

    return {
        "property_id": imovel_id,
        CAMPO_MIDIAS: [_midia_apresentada(por_ordem[_to_int(o)]) for o in pedidas],
    }


def buscar(arguments: dict, data: dict) -> dict:
    """Busca generica: filtra uma lista do perfil pelos argumentos que vierem.

    Filtra de verdade — um modelo que busca na cidade errada recebe lista
    vazia, e isso e o dado que distingue quem extraiu o campo certo.
    """
    itens = list(data.get("itens") or [])
    filtros = {
        k: v
        for k, v in (arguments or {}).items()
        if k in (data.get("filtros") or []) and v not in (None, "", [])
    }

    for campo, valor in filtros.items():
        if isinstance(valor, (int, float)) and not isinstance(valor, bool):
            itens = [i for i in itens if _num(i.get(campo)) is not None and _num(i[campo]) <= valor]
        else:
            alvo = str(valor).strip().lower()
            itens = [i for i in itens if alvo in str(i.get(campo, "")).strip().lower()]

    return {"total": len(itens), "itens": itens, "filtros_aplicados": filtros}


def detalhes(arguments: dict, data: dict) -> dict:
    """Detalhes por id. Aceita lista ou valor unico, como o dataset real."""
    pedidos = arguments.get("ids") or arguments.get("propertiesIds") or arguments.get("id")
    if isinstance(pedidos, str):
        pedidos = [pedidos]
    if not isinstance(pedidos, list) or not pedidos:
        return {"error": "missing_ids", "message": "Nenhum identificador informado."}

    fichas = data.get("fichas") or {}
    achados = [fichas[str(i)] for i in pedidos if str(i) in fichas]
    faltando = [str(i) for i in pedidos if str(i) not in fichas]
    saida: dict = {"itens": achados}
    if faltando:
        saida["nao_encontrados"] = faltando
    return saida


def confirmar(arguments: dict, data: dict) -> dict:
    """Confirma o que recebeu — util para ferramentas de atualizacao.

    Devolve os campos EFETIVAMENTE recebidos, e nao um `ok` fixo: e o que
    permite ver quais campos o modelo extraiu.
    """
    recebidos = {k: v for k, v in (arguments or {}).items() if v not in (None, "", [])}
    return {"status": "ok", "atualizado": bool(recebidos), "campos": sorted(recebidos)}


def _to_int(valor) -> int:
    try:
        return int(valor)
    except (TypeError, ValueError):
        return -1


def _num(valor):
    try:
        return float(str(valor).replace(",", "."))
    except (TypeError, ValueError):
        return None


#: Registro dos handlers. O nome e o que o perfil declara em `mock_handler`.
HANDLERS: dict[str, Callable[[dict, dict], dict | str]] = {
    "catalogo_de_midias": catalogo_de_midias,
    "apresentar_imovel": apresentar_imovel,
    "buscar_imoveis_csv": buscar_imoveis_csv,
    "detalhes_imovel_csv": detalhes_imovel_csv,
    "buscar": buscar,
    "detalhes": detalhes,
    "confirmar": confirmar,
}

# Guardas recebem também as mensagens do usuário. A execução direta do handler
# continua disponível para testes determinísticos e importações offline.
GUARDS: dict[str, Callable[[dict, dict, list[str]], dict | None]] = {
    "buscar_imoveis_csv": validar_busca_imoveis,
}
