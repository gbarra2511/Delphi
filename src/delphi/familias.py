"""A familia de um assento de juri, e quando o painel nao se sustenta.

## Por que este modulo existe

`JuryProtocol` exige chaves unicas de jurado — e nada mais. Sentar tres jurados
da mesma familia passa em silencio, e o efeito e o pior tipo de erro que esta
plataforma pode cometer: o painel de tres vira um jurado contado tres vezes, a
concordancia entre jurados sai alta por CONSTRUCAO em vez de por acordo genuino,
e o relatorio reporta esse numero como se fosse evidencia.

A lei vivia so na validacao do perfil, longe da tela que monta o juri. Este
modulo a traz para onde a escolha e feita.

## Familia e sempre DECLARADA por quem sabe, nunca inferida por nos

E a decisao registrada em `backends.py`: um mapa de nome-de-modelo para familia
envelhece em semanas; o provedor, nao. Este modulo a estende em vez de
contorna-la, e as tres fontes sao todas declaracoes:

- **Provedor remoto** — a tabela de `delphi.provedores`. Claude e `anthropic`
  mesmo que o modelo troque de nome tres vezes no ano.
- **Modelo local** — o proprio Ollama, em `/api/tags -> details.family`
  (conferido: um `qwen3:4b` volta `family='qwen3'`). Quem mantem esse mapa e o
  Ollama, e nao este repositorio.
- **Agregador** — `None`, e essa recusa NAO e sobrescrivel. Ver abaixo.

## `None` significa "nao da para afirmar", e nao "pode passar"

Dois assentos com familia desconhecida podem ser a mesma familia ou nao. "Nao se
sabe" nao e o mesmo que "sao diferentes", e o painel exige a afirmacao POSITIVA
de decorrelacao. Tratar desconhecido como distinto seria assumir o melhor caso
exatamente onde o custo de errar e o resultado do estudo.
"""

from __future__ import annotations

from dataclasses import dataclass

from delphi.provedores import PROVEDORES

__all__ = ["Assento", "colisoes", "familia", "painel_se_sustenta"]

#: O valor que a tabela usa para dizer "a familia vem do MODELO, nao de mim".
#: Sentinela, e nao familia: o Ollama serve Llama, Qwen, Mistral e o que se
#: baixar, entao `provedor == "ollama"` nao diz nada sobre correlacao de erro.
_SENTINELA_LOCAL = "local"

_POR_NOME = {p.nome: p for p in PROVEDORES}


@dataclass(frozen=True)
class Assento:
    """Um lugar no juri, ou um candidato sendo julgado."""

    rotulo: str
    provedor: str
    #: A familia que a FONTE declarou — para local, o que o Ollama respondeu.
    #: Ignorada quando o provedor ja e autoridade sobre a propria familia, e
    #: ignorada de proposito no agregador.
    declarada: str | None = None


def familia(assento: Assento) -> str | None:
    """A familia do assento, ou `None` quando nao da para afirmar.

    Levanta `KeyError` para provedor desconhecido. Erro de digitacao e `None`
    produzem o mesmo silencio e tem consequencias opostas: um e um fato sobre o
    modelo, o outro e um bug que faria o painel ser recusado por um motivo
    inexistente.
    """
    provedor = _POR_NOME[assento.provedor]

    if provedor.familia is None:
        # AGREGADOR: a recusa e a informacao, e declarar por cima seria mentir.
        #
        # Nao se sabe qual provedor atendeu a chamada. Alguem poderia olhar o
        # nome do modelo, ver `claude-sonnet` e declarar `anthropic` — e no dia
        # em que o agregador roteasse para outro peso, o painel viraria dois
        # jurados iguais sem nada mudar na tela. Por isso `declarada` nao entra
        # aqui: e o unico lugar do modulo onde ignorar a declaracao e o certo.
        return None

    if provedor.familia == _SENTINELA_LOCAL:
        return assento.declarada or None

    return provedor.familia


def colisoes(assentos: list[Assento]) -> list[tuple[str, str, str]]:
    """Pares de assentos que compartilham familia: `(familia, um, outro)`.

    Os NOMES dos dois assentos entram no resultado, e nao so a familia:
    "familia repetida: anthropic" manda a pessoa procurar qual dos tres
    assentos trocar, e os nomes dizem onde mexer.
    """
    achadas: list[tuple[str, str, str]] = []
    vistas: dict[str, str] = {}
    for assento in assentos:
        f = familia(assento)
        if f is None:
            continue  # desconhecida nao colide; ela e tratada em `painel_se_sustenta`
        if f in vistas:
            achadas.append((f, vistas[f], assento.rotulo))
        else:
            vistas[f] = assento.rotulo
    return achadas


def painel_se_sustenta(
    jurados: list[Assento], candidatos: list[Assento]
) -> tuple[bool, str | None]:
    """`(True, None)` quando o painel e decorrelacionado. Senao, o motivo.

    O motivo e uma frase para a tela, e nao um codigo: quem monta o juri precisa
    saber QUAL assento trocar, e por que.
    """
    if len(jurados) < 2:
        # Um juiz unico e instrumento legitimo — so nao e painel, e a diferenca
        # aparece no relatorio: sem painel nao existe concordancia entre
        # jurados para medir. Recusar seria pior que nomear.
        return False, (
            "Com um jurado so nao ha painel: e um juiz unico. O relatorio nao "
            "tera concordancia entre jurados para medir."
        )

    desconhecidas = [j.rotulo for j in jurados if familia(j) is None]
    if desconhecidas:
        return False, (
            "Familia desconhecida em: "
            + ", ".join(desconhecidas)
            + ". Nao se sabe se estes assentos sao decorrelacionados, e "
            "desconhecido nao e o mesmo que distinto."
        )

    repetidas = colisoes(jurados)
    if repetidas:
        f, um, outro = repetidas[0]
        return False, (
            f"'{um}' e '{outro}' sao da mesma familia ({f}). Dois jurados com "
            "erro correlacionado contam como um, e a concordancia entre eles "
            "sai alta por construcao."
        )

    familias_dos_candidatos = {
        familia(c): c.rotulo for c in candidatos if familia(c) is not None
    }
    for jurado in jurados:
        f = familia(jurado)
        if f in familias_dos_candidatos:
            return False, (
                f"'{jurado.rotulo}' e da mesma familia ({f}) do candidato "
                f"'{familias_dos_candidatos[f]}'. Parte do que ele mediria e "
                "afinidade com o proprio treino, e o relatorio nao tem como "
                "descontar isso depois."
            )

    return True, None
