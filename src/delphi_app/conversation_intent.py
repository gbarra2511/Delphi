"""Small deterministic memory for the real-estate chat.

Models still decide how to answer and whether to call a tool.  This module only
restates constraints the user explicitly supplied, so a short follow-up such as
``comprar`` can complete the preceding ``em Sao Paulo`` without relying on a
small model to rediscover both slots from prose.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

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


def explicit_search_state(history: list[dict], message: str) -> dict[str, str]:
    """Return only city/purpose values literally supported by user messages."""

    user_messages = [
        str(item.get("content") or "")
        for item in history
        if item.get("role") == "user"
    ]
    user_messages.append(message)
    state: dict[str, str] = {}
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
        neighborhood = re.search(
            r"\b(?:no|na)\s+(?:bairro|barro)\s+(.+?)"
            r"(?=\s+(?:com|por|ate|de)\b|[,.;!?]|$)",
            normalized,
        )
        if neighborhood:
            state["neighborhood"] = neighborhood.group(1).strip()
    return state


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
