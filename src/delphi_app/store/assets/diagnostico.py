"""O que esta ERRADO num catalogo de imovel, e por que ninguem percebia.

## O catalogo e um indice de busca, e nao uma lista de arquivos

O modelo faz busca agentica por midia em duas etapas: `discoverAvailableMedias`
devolve o catalogo em TEXTO — uma linha por midia,
`- T: {tipo}, O: {ordem}, C: {categoria};` — e ele escolhe as ordens pela
CATEGORIA, que e a unica coisa dali que descreve o conteudo. Depois pede
`present_property(orders=[...])`.

Logo: **a categoria e o indice**. Uma categoria que nao descreve — `foto`, `img`,
`IMG_2043` — nao quebra nada visivel. A ferramenta responde, o modelo escolhe uma
ordem qualquer, a rodada termina, e o numero que sai mede a sorte dele em vez da
capacidade de casar semantica com indice. E o defeito caro deste dominio, e o
mais silencioso.

## Por que os avisos moram no SERVIDOR

A tela poderia calcula-los enquanto se digita, e a primeira versao deste trabalho
ia por ai. O problema e que o criterio viraria logica de TypeScript sem runner de
teste no projeto — e um criterio sem teste que o exercite e uma opiniao.

Aqui ele e funcao pura sobre a lista de midias, com teste que reintroduz cada
defeito. A tela recebe CODIGO e dados, nunca a frase pronta, pela mesma razao que
`Prontidao.tsx`: sentenca montada no servidor nao tem como ser traduzida.

## O criterio de categoria fraca, e por que ele e pequeno de proposito

Um aviso que erra muito ensina a ignorar avisos, e ai ele custa mais do que
valia. Entao o criterio nao tenta julgar se a prosa e BOA — ele pega tres formas
que nao sao prosa nenhuma, e passa tudo o mais:

1. **Vazia** (so espaco). Nao ha o que ler.
2. **Nome de arquivo**: termina em extensao de midia conhecida. `roteador.png` e
   o defeito de quem colou o nome do arquivo no campo — o nome ja viaja em
   `filename`, e repeti-lo no indice nao acrescenta uma palavra descritiva.
3. **Palavra generica, com ou sem numero no fim**: `foto`, `img`, `imagem 2`,
   `IMG_2043`, `1`. A lista de genericas e FECHADA e a comparacao e por igualdade
   depois de tirar o numero — `foto da fachada` passa, e tem de passar.

O que ele deliberadamente NAO faz: exigir tamanho minimo, contar palavras, ou
procurar generica no MEIO da frase. `Sacada` tem seis letras e uma palavra e
descreve; `Foto aerea do condominio` comeca com uma generica e descreve. Reprovar
qualquer um dos dois seria o alarme falso que gasta o aviso inteiro.
"""

from __future__ import annotations

import re
import unicodedata

__all__ = [
    "BURACO_NA_SEQUENCIA",
    "CATEGORIA_FRACA",
    "avisos_do_catalogo",
    "categoria_fraca",
    "ordens_faltando",
]

#: Uma ordem cuja categoria nao serve de indice de busca. Traz `ordem`.
CATEGORIA_FRACA = "categoria-fraca"

#: A sequencia de ordens tem furo. Traz `missing`, e nao `ordem`: o aviso e do
#: IMOVEL, nao de uma linha — nao ha linha na posicao que falta.
BURACO_NA_SEQUENCIA = "buraco-na-sequencia"

#: Extensoes de midia. Fechada de proposito: `Planta 3.5` nao pode virar aviso
#: por ter ponto, e um `\.\w{2,4}$` generico faria exatamente isso.
_EXTENSAO = re.compile(
    r"\.(png|jpe?g|gif|webp|bmp|svg|tiff?|heic|pdf|mp4|mov|avi|webm)$"
)

#: O numero do fim, com o separador que vier: `foto1`, `foto 2`, `IMG_2043`,
#: `img-3`. Tirar o numero antes de comparar e o que faz uma unica lista fechada
#: cobrir as duas formas, em vez de uma lista com todas as numeracoes possiveis.
_SUFIXO_NUMERICO = re.compile(r"[\s_\-.]*\d+$")

#: As palavras que nomeiam o CONTINENTE em vez do conteudo. Igualdade exata, e
#: nunca substring: `foto` reprova, `foto da fachada` passa.
_GENERICAS = frozenset(
    {
        "foto",
        "fotos",
        "photo",
        "photos",
        "imagem",
        "imagens",
        "image",
        "images",
        "img",
        "midia",
        "midias",
        "media",
        "medias",
        "arquivo",
        "arquivos",
        "file",
        "files",
        "anexo",
        "anexos",
        "screenshot",
        "captura",
        "item",
        "itens",
        "outro",
        "outros",
        "sem categoria",
        "sem",
        "na",
        "n/a",
        "teste",
        "test",
        "tmp",
        "temp",
    }
)


def _normalizar(texto: str) -> str:
    """Minuscula, sem acento, com os espacos internos colapsados.

    Sem acento porque `midia` e `mídia` sao a mesma palavra digitada por duas
    pessoas, e uma lista que so pega uma das grafias reprova metade dos casos —
    que e o pior dos dois mundos: nao guarda, e ainda parece arbitraria.
    """
    sem_acento = "".join(
        c
        for c in unicodedata.normalize("NFD", texto)
        if unicodedata.category(c) != "Mn"
    )
    return " ".join(sem_acento.casefold().split())


def categoria_fraca(categoria: str) -> bool:
    """A categoria serve de indice de busca? Ver o criterio na nota do modulo."""
    normal = _normalizar(categoria or "")
    if not normal:
        return True
    if _EXTENSAO.search(normal):
        return True

    # `strip` depois de tirar o numero: `img_2043` vira `img_`, e o separador
    # sobrando faria a comparacao com a lista falhar por um caractere.
    raiz = _SUFIXO_NUMERICO.sub("", normal).strip(" _-.")
    if not raiz:
        # So digito e separador: `1`, `2043`, `-`. Nao ha palavra nenhuma.
        return True
    return raiz in _GENERICAS


def ordens_faltando(ordens) -> list[int]:
    """As ordens ausentes entre 1 e a maior catalogada.

    Comeca em 1 e nao na menor ordem presente: um catalogo que comeca no 2 TAMBEM
    tem furo. O modelo pede as ordens que leu, e nunca pediria a 1 — mas quem
    curou quase certamente quis dizer 1, 2, e o `ON CONFLICT DO UPDATE` nao tem
    como saber disso.
    """
    presentes = {int(o) for o in ordens}
    if not presentes:
        return []
    return [n for n in range(1, max(presentes) + 1) if n not in presentes]


def avisos_do_catalogo(midias) -> list[dict]:
    """Os avisos de UM imovel, como codigo mais dados — nunca frase pronta.

    Ordem estavel: primeiro o do imovel inteiro, depois um por linha, na ordem do
    catalogo. Sem isso a lista mudaria de ordem entre dois GETs identicos e a tela
    piscaria os avisos de lugar a cada salvamento.

    A ordem REPETIDA nao aparece aqui, e a ausencia e deliberada: o par
    `(imovel, ordem)` e unico no armazenamento, entao o estado que se quer avisar
    — "salvar isto vai substituir a linha que ja esta na ordem 2" — so existe no
    rascunho da tela, antes do PUT. Calcula-lo sobre o que ja esta gravado seria
    responder sempre "nao ha", que e o aviso que nunca dispara.
    """
    avisos: list[dict] = []

    faltando = ordens_faltando(m["ordem"] for m in midias)
    if faltando:
        avisos.append({"code": BURACO_NA_SEQUENCIA, "missing": faltando})

    for midia in midias:
        if categoria_fraca(midia.get("categoria") or ""):
            avisos.append({"code": CATEGORIA_FRACA, "ordem": midia["ordem"]})

    return avisos
