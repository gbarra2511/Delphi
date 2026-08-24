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

from typing import Callable

#: Como o dataset real formata o catalogo de midias. Nao e escolha estetica: os
#: modelos foram fine-tunados lendo exatamente esta forma, e mudar o formato
#: mediria a capacidade deles de ler um formato novo.
_MEDIA_LINE = "- T: {tipo}, O: {ordem}, C: {categoria};"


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
        _MEDIA_LINE.format(tipo=m["tipo"], ordem=m["ordem"], categoria=m["categoria"])
        for m in sorted(catalogo["midias"], key=lambda m: m["ordem"])
    ]
    return (
        f"Nome do empreendimento: {catalogo['nome']}\n"
        "Midias disponiveis (Tipo (T), Ordem (O) e Categoria (C)): \n"
        + "\n".join(linhas)
    )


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
        "medias": [
            {
                "type": por_ordem[_to_int(o)]["mime"],
                "filename": por_ordem[_to_int(o)]["arquivo"],
                "categoria": por_ordem[_to_int(o)]["categoria"],
            }
            for o in pedidas
        ],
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
    "buscar": buscar,
    "detalhes": detalhes,
    "confirmar": confirmar,
}
