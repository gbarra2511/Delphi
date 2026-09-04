"""Small deterministic memory for the real-estate chat.

Models still decide how to answer and whether to call a tool.  This module only
restates constraints the user explicitly supplied, so a short follow-up such as
``comprar`` can complete the preceding ``em Sao Paulo`` without relying on a
small model to rediscover both slots from prose.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Iterable
from decimal import Decimal, InvalidOperation

_CITY_ALIASES = {
    "belo horizonte": ("belo horizonte", "bh"),
    "são paulo": ("sao paulo", "sp", "sampa"),
    "rio de janeiro": ("rio de janeiro", "rj"),
    "brasília": ("brasilia", "df"),
    "curitiba": ("curitiba",),
    "porto alegre": ("porto alegre",),
    "salvador": ("salvador",),
    "recife": ("recife",),
    "fortaleza": ("fortaleza",),
    "goiânia": ("goiania",),
    "campinas": ("campinas",),
}

#: Cidades que o catalogo carregado de fato tem.
#:
#: `_CITY_ALIASES` continua existindo porque carrega apelido que catalogo nenhum
#: ensina — "sampa", "bh", "rj". O que ela NAO pode continuar sendo e a lista
#: completa: ela tinha 11 nomes e o catalogo tem 28, entao Manaus (44 imoveis) e
#: Sao Luis (31) eram invisiveis. O cliente pedia, o extrator nao reconhecia,
#: `search_properties` nunca recebia `city`, e a busca simplesmente nao
#: acontecia.
#:
#: Substitui em vez de acumular: trocar o catalogo tem que trocar as cidades,
#: senao um snapshot antigo continuaria sendo reconhecido depois de removido.
_CIDADES_DO_CATALOGO: tuple[str, ...] = ()

_PURPOSE_ALIASES = {
    "sale": ("comprar", "compra", "venda", "adquirir", "financiar"),
    "rent": ("alugar", "aluguel", "locacao", "locar"),
}

_PROPERTY_TYPE_ALIASES = {
    "apartamento": ("apartamento", "apartamentos"),
    "casa": ("casa", "casas"),
    "cobertura": ("cobertura", "coberturas"),
}

_SEARCH_WORDS = (
    "imovel",
    "imoveis",
    "apartamento",
    "apartamentos",
    "casa",
    "casas",
    "disponivel",
    "disponiveis",
    "buscar",
    "busque",
    "procurar",
    "procure",
    "mostrar",
    "mostre",
)

_DETAIL_WORDS = (
    "detalhe",
    "detalhes",
    "foto",
    "fotos",
    "imagem",
    "imagens",
    "primeiro",
    "primeira",
    "segundo",
    "segunda",
)

#: As regras do fluxo, injetadas DEPOIS do system prompt em `build_messages`.
#:
#: Por vir depois, elas ganham quando discordam dele — e a regra de visita
#: discordava. Ela dizia que "um pedido de visita sem imóvel identificado começa
#: pela busca ou identificação do imóvel", e um modelo de 4B lia "sem imóvel
#: identificado" como "sem imóvel citado NESTA mensagem". Medido: depois de
#: mostrar as fotos de um imóvel, "quero agendar uma visita" produzia "preciso
#: saber qual imóvel" em 4 de 4 execuções, nos dois modelos, com a instrução
#: contrária já escrita no system prompt.
#:
#: A regra continua existindo — pedir visita antes de qualquer imóvel de fato
#: começa pela busca. O que mudou é dizer que um imóvel JÁ TRATADO na conversa
#: conta como identificado, que é o que um corretor humano entenderia.
CONSULTANT_WORKFLOW = (
    "Regras do fluxo imobiliário: use as restrições explícitas mais recentes do "
    "cliente ao longo da conversa. Não pergunte novamente um dado que já consta "
    "no estado da conversa. Assim que cidade e finalidade estiverem disponíveis, "
    "chame search_properties; filtros opcionais como bairro, preço e quartos não "
    "devem impedir a busca. "
    "Um pedido de visita, proposta ou contato humano sobre um imóvel que já "
    "apareceu na conversa é sobre ESSE imóvel: chame handoff_to_broker com o "
    "property_id dele, sem perguntar qual imóvel de novo. Só quando nenhum "
    "imóvel tiver aparecido é que o pedido começa pela busca. "
    "Peça dados de contato somente depois "
    "que um imóvel for selecionado e o cliente ainda quiser visita ou contato humano."
)


def registrar_cidades(nomes: Iterable[str]) -> None:
    """Declara as cidades do catalogo ativo. Chamada no boot, substitui tudo."""
    global _CIDADES_DO_CATALOGO
    _CIDADES_DO_CATALOGO = tuple(
        dict.fromkeys(
            nome.strip()
            for nome in nomes
            if isinstance(nome, str) and nome.strip()
        )
    )


def cidades_conhecidas() -> tuple[str, ...]:
    return _CIDADES_DO_CATALOGO


def _normalized(value: str) -> str:
    text = unicodedata.normalize("NFKD", value)
    text = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join(text.casefold().split())


def _mentions(text: str, phrase: str) -> bool:
    words = re.sub(r"[^a-z0-9]+", " ", _normalized(text)).strip()
    target = re.sub(r"[^a-z0-9]+", " ", _normalized(phrase)).strip()
    return bool(target) and bool(re.search(rf"(?<!\w){re.escape(target)}(?!\w)", words))


def _numero(raw: str) -> int | float | None:
    """Converte numero escrito no formato brasileiro sem adivinhar unidade."""
    try:
        valor = Decimal(raw.replace(".", "").replace(",", "."))
    except InvalidOperation:
        return None
    if not valor.is_finite() or valor < 0:
        return None
    return int(valor) if valor == valor.to_integral_value() else float(valor)


def _intervalo(text: str, substantivo: str) -> tuple[str, int | float] | None:
    """Extrai exato, minimo ou maximo somente quando a unidade esta explicita."""
    numero = r"(\d+(?:[.,]\d+)?)"
    minimo = re.search(
        rf"\b(?:pelo menos|minimo(?: de)?|a partir de)\s+{numero}\s+{substantivo}\b",
        text,
    )
    if minimo and (valor := _numero(minimo.group(1))) is not None:
        return "min", valor
    maximo = re.search(
        rf"\b(?:ate|no maximo)\s+{numero}\s+{substantivo}\b", text
    )
    if maximo and (valor := _numero(maximo.group(1))) is not None:
        return "max", valor
    exato = re.search(rf"\b{numero}\s+{substantivo}\b", text)
    if exato and (valor := _numero(exato.group(1))) is not None:
        return "exact", valor
    return None


def _aplicar_intervalo(
    state: dict[str, object],
    resultado: tuple[str, int | float] | None,
    *,
    exact: str,
    minimum: str,
    maximum: str,
) -> None:
    if resultado is None:
        return
    tipo, valor = resultado
    for chave in (exact, minimum, maximum):
        state.pop(chave, None)
    state[{"exact": exact, "min": minimum, "max": maximum}[tipo]] = valor


def _orcamento_maximo(text: str) -> int | float | None:
    """Reconhece teto monetario, mas nunca confunde quantidade com preco."""
    encontrado = re.search(
        r"\b(?P<rotulo>ate|no maximo|orcamento(?: maximo)?|preco maximo|valor maximo)"
        r"(?:\s+de)?\s*(?P<moeda>r\s*\$\s*)?"
        r"(?P<numero>\d[\d.]*(?:,\d+)?)\s*"
        r"(?P<escala>milhoes?|milhao|mil)?\b",
        text,
    )
    if encontrado is None:
        return None
    # "ate 3 opcoes" tem a mesma abertura de um teto, mas nao e dinheiro.
    if not encontrado.group("moeda") and not encontrado.group("escala") and not any(
        palavra in encontrado.group("rotulo")
        for palavra in ("orcamento", "preco", "valor")
    ):
        return None
    valor = _numero(encontrado.group("numero"))
    if valor is None:
        return None
    escala = encontrado.group("escala") or ""
    multiplicador = 1_000_000 if escala.startswith("milhao") else 1_000 if escala == "mil" else 1
    total = Decimal(str(valor)) * multiplicador
    return int(total) if total == total.to_integral_value() else float(total)


def explicit_search_state(history: list[dict], message: str) -> dict[str, object]:
    """Retorna somente filtros sustentados literalmente pelas falas do cliente."""

    user_messages = [
        str(item.get("content") or "")
        for item in history
        if item.get("role") == "user"
    ]
    user_messages.append(message)
    state: dict[str, object] = {}
    for text in user_messages:
        mentioned_cities = [
            canonical
            for canonical, aliases in _CITY_ALIASES.items()
            if any(_mentions(text, alias) for alias in aliases)
        ]
        mentioned_cities += [
            nome.casefold()
            for nome in _CIDADES_DO_CATALOGO
            if _mentions(text, nome) and nome.casefold() not in _CITY_ALIASES
        ]
        if mentioned_cities:
            # A neighborhood belongs to the previous city.  Keeping Savassi
            # after "agora em São Paulo" silently turns a valid new search
            # into zero results.
            state.pop("neighborhood", None)
            state["city"] = mentioned_cities[-1]
        for canonical, aliases in _PURPOSE_ALIASES.items():
            if any(_mentions(text, alias) for alias in aliases):
                state["purpose"] = canonical
        normalized = _normalized(text)
        for canonical, aliases in _PROPERTY_TYPE_ALIASES.items():
            if any(_mentions(normalized, alias) for alias in aliases):
                state["property_type"] = canonical

        _aplicar_intervalo(
            state,
            _intervalo(normalized, "quartos?"),
            exact="bedrooms",
            minimum="min_bedrooms",
            maximum="max_bedrooms",
        )
        _aplicar_intervalo(
            state,
            _intervalo(normalized, "banheiros?"),
            exact="bathrooms",
            minimum="min_bathrooms",
            maximum="max_bathrooms",
        )
        _aplicar_intervalo(
            state,
            _intervalo(normalized, "vagas?"),
            exact="parking_spaces",
            minimum="min_parking_spaces",
            maximum="max_parking_spaces",
        )
        _aplicar_intervalo(
            state,
            _intervalo(normalized, "m2"),
            exact="area_m2",
            minimum="min_area_m2",
            maximum="max_area_m2",
        )

        if (orcamento := _orcamento_maximo(normalized)) is not None:
            state.pop("price_brl", None)
            state.pop("min_price_brl", None)
            state["max_price_brl"] = orcamento

        limite = re.search(
            r"\b(?:mostre|liste|traga|quero|exiba)\s+(?:ate\s+)?(\d+)\s+"
            r"(?:opcoes|resultados|imoveis|apartamentos|casas)\b",
            normalized,
        )
        if limite is not None and 1 <= int(limite.group(1)) <= 20:
            state["limit"] = int(limite.group(1))

        # O BAIRRO TERMINA ONDE A PROXIMA PREPOSICAO COMECA, e "em" faltava.
        #
        # A lista era `com|por|ate|de`. "no bairro centro em belo horizonte"
        # capturava "centro em belo horizonte", a busca filtrava por um bairro
        # que nao existe, e devolvia zero — com o Centro tendo 11 imoveis de
        # venda no catalogo. Com virgula funcionava, o que fazia o defeito
        # depender de pontuacao: o pior tipo para descobrir ao vivo.
        neighborhood = re.search(
            r"\b(?:no|na)\s+(?:bairro|barro)\s+(.+?)"
            r"(?=\s+(?:em|com|por|para|pra|ate|de|perto|proximo|proxima)\b"
            r"|[,.;!?]|$)",
            normalized,
        )
        if neighborhood:
            bairro = _sem_a_cidade(neighborhood.group(1).strip())
            if bairro:
                state["neighborhood"] = bairro
    return state


def _sem_a_cidade(bairro: str) -> str:
    """Corta o nome de uma cidade CONHECIDA colada no fim do bairro.

    A lista de preposicoes nao cobre "no bairro centro belo horizonte", sem
    preposicao nenhuma — e um cliente escreve assim. Cortar por cidade conhecida
    cobre, e usa o MESMO registro que o extrator de cidade consulta: nao ha
    segunda fonte de verdade sobre quais cidades existem.

    Corta so no FIM: um bairro que por acaso comece com nome de cidade
    ("Vila São Paulo") continua inteiro, porque o que se remove e o sufixo.
    """
    candidatos = [*_CITY_ALIASES, *(n.casefold() for n in _CIDADES_DO_CATALOGO)]
    for nome in candidatos:
        alvo = _normalized(nome)
        if not alvo:
            continue
        sufixo = f" {alvo}"
        if bairro.endswith(sufixo):
            return bairro[: -len(sufixo)].strip()
    return bairro


def render_conversation_state(history: list[dict], message: str) -> str | None:
    state = explicit_search_state(history, message)
    if not state:
        return None
    values = ", ".join(f"{key}={value}" for key, value in state.items())
    return (
        "Estado da conversa extraído somente das mensagens explícitas do cliente; "
        f"o valor explícito mais recente prevalece: {values}. Use esses valores "
        "ao chamar search_properties e não peça que o cliente os repita."
    )


def should_search_properties(history: list[dict], message: str) -> bool:
    """Whether this turn completes or directly asks for a catalog search.

    A bare ``comprar``/``alugar`` completes the immediately preceding search
    question.  A later request for details or photos must not retrigger search.
    """

    current = _normalized(message)
    if any(_mentions(current, word) for word in _DETAIL_WORDS):
        return False
    if any(_mentions(current, word) for word in _SEARCH_WORDS):
        return True

    # A MENSAGEM QUE JA TRAZ OS DOIS FILTROS OBRIGATORIOS.
    #
    # "quero comprar em Belo Horizonte" tem cidade e finalidade — e tudo que a
    # busca precisa — e nao disparava nada, porque faltava a palavra "imovel".
    # Uma conversa inteira rodava sem imovel nenhum, e o sintoma aparecia tres
    # turnos adiante como "o modelo nao encaminha para o corretor".
    #
    # Sobre a mensagem SO, e nao sobre o estado acumulado: com o estado, "quero
    # agendar uma visita" herdaria cidade e finalidade dos turnos anteriores e
    # viraria uma busca no lugar de um encaminhamento.
    if set(explicit_search_state([], message)) >= {"city", "purpose"}:
        return True

    purpose_only = any(
        _mentions(current, alias)
        for aliases in _PURPOSE_ALIASES.values()
        for alias in aliases
    )
    if not purpose_only:
        return False
    if re.search(r"\b(?:no|na)\s+(?:bairro|barro)\b", current):
        return True
    previous_users = [
        str(item.get("content") or "")
        for item in history
        if item.get("role") == "user"
    ]
    return bool(previous_users) and any(
        _mentions(previous_users[-1], word) for word in _SEARCH_WORDS
    )


def handoff_arguments(message: str, catalog_context: str | None) -> dict | None:
    """Resolve um pedido explícito de contato sem inventar o imóvel.

    O contexto do catálogo é produzido pela própria aplicação e contém a
    posição e o identificador exatos. Usá-lo aqui torna a ação operacional
    determinística; os modelos continuam livres para explicar o resultado.
    """

    normalized = _normalized(message)
    if re.search(r"\b(?:agendar|visitar|visita)\b", normalized):
        reason = "agendar visita"
    elif re.search(r"\b(?:negociar|negociacao)\b", normalized):
        reason = "negociar preço"
    elif re.search(r"\b(?:proposta)\b", normalized):
        reason = "fazer proposta"
    elif re.search(r"\b(?:corretor|atendente|pessoa)\b", normalized):
        reason = "falar com corretor"
    else:
        return None

    if not catalog_context:
        return None
    marker = '{"properties":'
    start = catalog_context.find(marker)
    if start < 0:
        return None
    try:
        properties = json.loads(catalog_context[start:]).get("properties", [])
    except (json.JSONDecodeError, AttributeError):
        return None
    positions = {
        item.get("position"): item.get("property_id")
        for item in properties
        if isinstance(item, dict)
        and isinstance(item.get("position"), int)
        and isinstance(item.get("property_id"), str)
    }

    property_id = next(
        (
            candidate
            for candidate in positions.values()
            if candidate.casefold() in message.casefold()
        ),
        None,
    )
    ordinals = {
        1: ("primeiro", "primeira", "1"),
        2: ("segundo", "segunda", "2"),
        3: ("terceiro", "terceira", "3"),
        4: ("quarto", "quarta", "4"),
        5: ("quinto", "quinta", "5"),
    }
    if property_id is None:
        for position, aliases in ordinals.items():
            if any(_mentions(normalized, alias) for alias in aliases):
                property_id = positions.get(position)
                break
    if property_id is None:
        focus = re.search(
            r"The property currently in focus is ([A-Za-z0-9._:/-]+)",
            catalog_context,
        )
        focused_id = focus.group(1).rstrip(".") if focus else None
        if focused_id in positions.values():
            property_id = focused_id
    if property_id is None:
        return None

    arguments = {"reason": reason, "property_id": property_id}
    requested_time = re.search(
        r"\b(?:hoje|amanhã|amanha|segunda(?:-feira)?|terça(?:-feira)?|"
        r"terca(?:-feira)?|quarta(?:-feira)?|quinta(?:-feira)?|sexta(?:-feira)?|"
        r"sábado|sabado|domingo)(?:\s+(?:às|as)?\s*\d{1,2}(?::\d{2})?\s*h?)?",
        message,
        flags=re.IGNORECASE,
    )
    if requested_time is None:
        requested_time = re.search(
            r"\b(?:às|as)\s*\d{1,2}(?::\d{2})?\s*h?\b",
            message,
            flags=re.IGNORECASE,
        )
    if requested_time is not None:
        arguments["requested_time"] = requested_time.group(0).strip()
    return arguments
