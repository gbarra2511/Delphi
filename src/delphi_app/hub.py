"""Busca de GGUF no Hugging Face.

## Por que este modulo e pequeno

Porque o DOWNLOAD nao passa por aqui. `POST /api/setup/pull` manda o nome cru
para o `/api/pull` do Ollama, e o Ollama sabe resolver `hf.co/{repo}:{quant}` —
ele baixa, converte para o formato dele e registra, com progresso. Nao ha
cliente de download para escrever, nem cache para gerir, nem retomada para
implementar.

O que faltava era DESCOBRIR o nome: qual repositorio existe, e quais
quantizacoes ele publica. Duas chamadas de leitura na API publica do Hugging
Face, e a montagem de uma string.

## A quantizacao esta no NOME DO ARQUIVO

O Hugging Face nao expoe a quantizacao como campo — ela esta no nome, por
convencao do llama.cpp (`Qwen3-4B-Q4_K_M.gguf`). Ler o nome e o unico caminho,
e por isso e uma funcao nomeada com teste em vez de um regex enterrado num laco.

## A ordem da lista e por TAMANHO, nao por alfabeto

Alfabeticamente `IQ2_XXS` vem depois de `Q8_0`, e `Q4_K_M` antes de `Q4_K_S`.
Parece certo e nao e: quem escolhe quantizacao esta escolhendo quanto de VRAM
gastar, e a lista precisa ler nessa ordem — do menor para o maior.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import httpx

API = "https://huggingface.co/api"

#: Tempo de espera. Curto de proposito: e uma busca interativa, e uma tela que
#: fica trinta segundos parada e indistinguivel de uma que travou.
TIMEOUT = 12.0

#: O sufixo de GGUF PARTIDO, opcional e fora da captura.
#:
#: Quantizacao grande e justamente a que nao cabe num arquivo: um 30B em BF16
#: chega como `-00001-of-00002.gguf`. Sem reconhecer isso, o leitor devolvia
#: `None` e a tela perdia em silencio as opcoes de maior qualidade — e "opcao
#: ausente" nao parece defeito, parece um repositorio que nao publicou aquilo.
#:
#: O pull nao precisa da parte: `hf.co/{repo}:BF16` resolve o conjunto, e o
#: Ollama junta.
_PARTE = r"(?:-\d{5}-of-\d{5})?"

#: As quantizacoes do llama.cpp, como aparecem no nome do arquivo.
#:
#: A ordem das alternativas importa: `IQ\d` antes de `Q\d` porque o segundo
#: casaria dentro do primeiro e devolveria `Q2_XXS` para um `IQ2_XXS`.
#:
#: `UD-` e opcional e fica DENTRO do grupo de captura: as quantizacoes dinamicas
#: publicadas no hub tem esse prefixo na propria tag do pull
#: (`hf.co/{repo}:UD-Q4_K_XL`), e devolver `Q4_K_XL` faria a tela oferecer uma
#: tag inexistente.
#:
#: `TQ` e a familia ternaria — a menor de todas, e existe de verdade no hub.
_QUANT = re.compile(
    r"[.\-_]((?:UD-)?(?:IQ|TQ|Q)\d+(?:_[A-Z0-9]+)*|BF16|F16|F32)"
    + _PARTE
    + r"\.gguf$",
    re.IGNORECASE,
)

#: Bits aproximados por peso, para ordenar por tamanho. Nao e precisao — e
#: ordem, e a unica coisa que a lista precisa.
_BITS = {
    "tq1": 1.2, "tq2": 2.0,
    "iq1": 1.6, "iq2": 2.2, "iq3": 3.2, "iq4": 4.3,
    "q2": 2.6, "q3": 3.4, "q4": 4.5, "q5": 5.5, "q6": 6.6, "q8": 8.5,
    "bf16": 16.0, "f16": 16.0, "f32": 32.0,
}


@dataclass(frozen=True)
class Repositorio:
    id: str
    downloads: int
    #: Licenca a aceitar no site antes de baixar. Sem token do HF o pull falha,
    #: e a tela precisa dizer isso ANTES do clique — nao depois, com a mensagem
    #: crua do Ollama.
    gated: bool


@dataclass(frozen=True)
class Quantizacao:
    arquivo: str
    rotulo: str


def quantizacao_do_arquivo(nome: str) -> str | None:
    """`Qwen3-4B-Q4_K_M.gguf` -> `Q4_K_M`. `None` quando nao da para afirmar.

    `None` e nao um palpite: um repositorio traz `README.md`, `config.json` e as
    vezes um `.gguf` sem sufixo. Palpite faria a tela oferecer uma quantizacao
    que o pull nao encontra.
    """
    if not nome:
        return None
    achado = _QUANT.search(nome)
    return achado.group(1) if achado else None


def peso_da_quantizacao(rotulo: str) -> float:
    """Bits por peso, aproximado. Serve para ORDENAR, nao para medir.

    Desconhecido vai para o fim: uma quantizacao que este modulo nao reconhece
    ainda pode existir, e esconde-la seria pior que lista-la por ultimo.

    O `UD-` sai antes da consulta porque ele diz COMO a quantizacao foi feita,
    nao com quantos bits — uma `UD-Q4_K_XL` ocupa o lugar de uma `Q4` na lista.
    """
    achatado = rotulo.lower().removeprefix("ud-")
    for prefixo, bits in _BITS.items():
        if achatado.startswith(prefixo):
            return bits
    return 99.0


def buscar(
    consulta: str, autor: str | None = None, limite: int = 20
) -> list[Repositorio]:
    """Repositorios com GGUF, ordenados por download.

    Ordenar por download nao e popularidade por popularidade: e a melhor proxy
    barata de "este repositorio funciona". Um GGUF quebrado nao acumula
    download.
    """
    parametros: dict[str, str] = {
        "filter": "gguf",
        "sort": "downloads",
        "direction": "-1",
        "limit": str(limite),
    }
    if consulta:
        parametros["search"] = consulta
    if autor:
        parametros["author"] = autor

    with httpx.Client(timeout=TIMEOUT) as cliente:
        resp = cliente.get(f"{API}/models", params=parametros)
        resp.raise_for_status()
        bruto = resp.json()

    if not isinstance(bruto, list):
        return []

    return [
        Repositorio(
            id=m["id"],
            downloads=int(m.get("downloads") or 0),
            gated=bool(m.get("gated")),
        )
        for m in bruto
        if isinstance(m, dict) and m.get("id")
    ]


def quantizacoes_dos_nomes(nomes: list[str]) -> list[Quantizacao]:
    """Uma entrada por QUANTIZACAO, da menor para a maior.

    Uma por quantizacao e nao uma por arquivo: um peso partido em duas partes
    apareceria duas vezes, e os dois botoes mandariam o mesmo `pull` — a pessoa
    leria como "ha duas variantes" e escolheria uma a esmo.

    Funcao separada de `arquivos` para poder ser testada sem rede, que e onde
    esta a regra que erra.
    """
    vistos: dict[str, Quantizacao] = {}
    for nome in nomes:
        rotulo = quantizacao_do_arquivo(nome)
        if rotulo and rotulo not in vistos:
            vistos[rotulo] = Quantizacao(arquivo=nome, rotulo=rotulo)

    return sorted(vistos.values(), key=lambda q: peso_da_quantizacao(q.rotulo))


def arquivos(repo: str) -> tuple[list[Quantizacao], bool]:
    """As quantizacoes de um repositorio, da menor para a maior, e se e gated."""
    with httpx.Client(timeout=TIMEOUT) as cliente:
        resp = cliente.get(f"{API}/models/{repo}")
        resp.raise_for_status()
        bruto = resp.json()

    nomes = [
        irmao.get("rfilename") or "" for irmao in (bruto.get("siblings") or [])
    ]
    return quantizacoes_dos_nomes(nomes), bool(bruto.get("gated"))


def nome_do_pull(repo: str, quant: str) -> str:
    """O nome que o Ollama entende. Ver a nota do modulo."""
    return f"hf.co/{repo}:{quant}"
