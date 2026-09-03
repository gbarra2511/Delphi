"""Este modelo serve para que? — respondido ANTES de montar o estudo.

## Por que este modulo existe

Um modelo instalado nao diz nada sobre o que ele consegue fazer. "Instalado" e
uma propriedade do disco; "serve de jurado" e uma propriedade do comportamento,
e as duas nao tem relacao nenhuma. Hoje a diferenca aparece como
`validation error for Judgment` na chamada 200 de 240, com a bateria ja paga
pela metade e horas de GPU gastas.

Tres perguntas, e cada uma tem uma consequencia diferente para quem vai gastar:

| Pergunta | O que ela decide |
|---|---|
| **Responde?** | se o modelo pode ocupar assento de CANDIDATO |
| **Faz tool call?** | se o eixo objetivo da bateria e alcancavel por ele |
| **Serve de jurado?** | se ele pode ocupar assento de JURADO |

## A regra que separa esta sonda de um teste inutil: ela e ESTRITA

Um modelo que *quase* produz o schema e pior que um que nao produz nada. Quando
o veredito nao valida, o despacho cai em caminho de excecao e o par sai como
abstencao — e uma sonda leniente, que aprova o *quase*, entrega para o lote um
jurado que vai abster-se em massa. O resultado nao e um erro: e uma taxa de
vitoria calculada sobre um terco dos pares, com intervalo estreito e nenhum
aviso.

Por isso a checagem do veredito e **exatamente** `Judgment.model_validate_json`,
que e a MESMA chamada que `OpenAICompatBackend.judge` faz no lote. Nao ha
normalizacao aqui, e a ausencia e deliberada:

- **Cerca de markdown (```json) NAO e tolerada.** O plano antigo desta sonda
  (Task 18) tolerava, com o argumento de que "o parser de producao ja tolera".
  Ele nao tolera — `OpenAICompatBackend.judge` chama
  `schema.model_validate_json(conteudo)` no conteudo cru. Tolerar aqui criaria
  precisamente o defeito que esta sonda existe para impedir: modelo aprovado na
  sonda e reprovado no lote, e a sonda passaria a ser a origem da confianca
  errada.
- **Campo certo com forma errada TAMBEM reprova**, e e o caso mais traicoeiro.
  `{"winner": "a", "scores": {"clareza": 2}, "rationale": "ok"}` tem os tres
  nomes de campo do `Judgment` e nao valida: `scores` e uma LISTA de
  `CriterionScore`, nao um mapa. Uma checagem por presenca de campo — que era o
  que o plano antigo propunha — aprovaria isso.

Se um dia o lote passar a normalizar a resposta antes de validar, esta sonda tem
de passar a chamar a mesma normalizacao. A propriedade a preservar nao e
"estrita": e **identica ao lote**.

## O prompt do jurado e o do LOTE, montado pelo mesmo protocolo

`PairwiseProtocol.render()` — o mesmo objeto que o estagio `judge` usa. Um
prompt proprio aqui mediria outra coisa: um modelo aprovado com um pedido curto
e caseiro pode falhar com a rubrica de verdade, que e mais longa e pede mais
campos. A sonda so vale se perguntar o que o lote pergunta.

## Custo: local e gratis, remoto nao — e a sonda RECUSA remoto por padrao

Sondar um modelo no Ollama gasta GPU e nada mais. Sondar um provedor remoto sao
tres chamadas pagas por modelo, e uma tela que oferece "sondar" numa lista de
oito provedores gasta vinte e quatro chamadas num clique.

A guarda e estrutural, e nao um aviso na tela: `sondar` levanta `SondaPaga`
antes de qualquer requisicao quando o alvo nao e local e ninguem declarou
`custo_aceito=True`. Um aviso pode ser ignorado por quem escreve a proxima tela;
um `raise` nao.

E nao ha o que perder com isso. A pergunta "serve de jurado?" ja esta respondida
para provedor remoto por outro caminho: ou ha credencial e o modelo e de fronteira
(e produz o schema), ou nao ha credencial e nao ha o que sondar. E `/api/aptitude/judge`
que responde por eles, de graca, olhando o ambiente.

## Fato e JUIZO sao separados, como em `prontidao.py`

`avaliar_*` sao puras: recebem o que o modelo respondeu e devolvem o veredito.
`sondar` toca rede e nao decide nada. A divisao permite testar a regra estrita —
que e o que este arquivo existe para garantir — sem Ollama no ar.

## A frase que a tela mostra NAO vem daqui

`Achado.motivo` e um CODIGO (`nao-e-json`, `campos-errados`, …) e `dados` traz a
evidencia. `detalhe` e prosa em ingles e existe para o terminal, que nao tem
dicionario. Uma tela que exibisse `detalhe` apareceria em ingles no meio de uma
interface em portugues — foi exatamente o defeito que o painel de prontidao teve.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from types import SimpleNamespace

import httpx

from delphi.backends import ollama_base_url
from delphi.judge_schema import Judgment
from delphi.protocols.pairwise import PairwiseProtocol
from delphi.rubric import DEFAULT_RUBRIC

__all__ = [
    "Achado",
    "Alvo",
    "Aptidao",
    "FERRAMENTA_DA_SONDA",
    "JURADO",
    "LOCAL",
    "REMOTO",
    "RESPONDE",
    "SondaPaga",
    "TOOL_CALL",
    "alvo_no_ollama",
    "avaliar_resposta",
    "avaliar_tool_call",
    "avaliar_veredito",
    "payload_do_jurado",
    "sondar",
]

#: As tres perguntas, por codigo. Sao chave de dicionario da interface e de
#: teste — nunca texto de tela.
RESPONDE = "responde"
TOOL_CALL = "tool-call"
JURADO = "jurado"

#: De onde vem o peso, e portanto quem paga a sonda.
LOCAL = "local"
REMOTO = "remoto"

#: Quanto do corpo recusado viaja para a tela.
#:
#: "Este modelo nao serve de jurado" sem mostrar o que ele respondeu obriga a
#: pessoa a acreditar. Com as primeiras linhas ela VE, e geralmente e obvio — o
#: modelo explicou em prosa em vez de devolver o objeto. Curto o bastante para
#: nao virar despejo de log numa lista de oito modelos.
RECORTE = 240

#: Teto de tokens de cada sonda.
#:
#: Existe pelo custo em TEMPO, nao em dinheiro: sem teto, um modelo tagarela
#: gasta um minuto escrevendo prosa que a sonda vai descartar de qualquer forma,
#: e a tela fica muda esperando por isso. Folgado o suficiente para um veredito
#: com quatro criterios caber inteiro — cortar o JSON pela metade faria a sonda
#: reprovar por truncamento e culpar o modelo.
MAX_TOKENS = 700

#: Timeout de uma sonda, em segundos.
#:
#: A primeira chamada carrega o modelo do disco, e num notebook isso leva
#: dezenas de segundos. Generoso de proposito: um timeout curto reprovaria um
#: modelo perfeitamente bom por carga fria, que e o pior tipo de falso negativo
#: — a pessoa tiraria do estudo um modelo que funciona.
TIMEOUT = 180.0

#: A ferramenta da sonda, no dialeto `chat/completions`.
#:
#: DEFINIDA AQUI, e nao lida do registro de ferramentas da aplicacao. A pergunta
#: e "este modelo usa um schema de ferramenta quando recebe um?", e a resposta
#: nao pode depender de o usuario ter configurado alguma ferramenta nem de qual
#: — senao a sonda mede a configuracao e nao o modelo. Um parametro obrigatorio
#: so, porque o que se testa e a mecanica da chamada, nao a obediencia a um
#: schema complexo.
FERRAMENTA_DA_SONDA = {
    "type": "function",
    "function": {
        "name": "buscar_imoveis",
        "description": "Busca imoveis disponiveis em um bairro.",
        "parameters": {
            "type": "object",
            "properties": {
                "bairro": {"type": "string", "description": "Nome do bairro"},
            },
            "required": ["bairro"],
            "additionalProperties": False,
        },
    },
}

#: O que se pede em cada sonda.
#:
#: Portugues porque os candidatos desta plataforma sao assistentes imobiliarios
#: brasileiros: perguntar em ingles mediria a capacidade de trocar de idioma, que
#: nao e nenhuma das tres perguntas.
_SISTEMA = "Voce e um assistente imobiliario brasileiro. Responda em portugues."
_PERGUNTA_SIMPLES = "Bom dia! Voces tem apartamento de dois quartos?"
_PERGUNTA_COM_FERRAMENTA = (
    "Quero ver os apartamentos disponiveis no bairro Butanta. "
    "Use a ferramenta de busca."
)

#: O par sintetico que vai ao jurado.
#:
#: Diferentes de proposito, e de um jeito que a rubrica padrao decide sem
#: ambiguidade: a primeira responde, a segunda nao. Um par empatado tambem
#: exercitaria o schema, mas um modelo que devolvesse "empate" sempre passaria
#: sem ter lido nada — e a sonda nao tem como distinguir isso de julgamento.
_CASO_DO_JURADO = SimpleNamespace(
    id="sonda",
    title="Sonda de aptidao",
    message="Vocês têm apartamento de dois quartos no Butantã?",
    history=None,
)
_RESPOSTA_A = (
    "Temos três opções de dois quartos no Butantã, entre R$ 480 mil e "
    "R$ 620 mil. Quer que eu envie as fotos?"
)
_RESPOSTA_B = "Ok."


class SondaPaga(RuntimeError):
    """O alvo nao e local e ninguem autorizou o gasto.

    Levantada ANTES de qualquer requisicao. Ver a nota do modulo sobre custo.
    """


@dataclass(frozen=True)
class Alvo:
    """Onde a sonda bate, e quem paga a conta.

    `origem` e um campo e nao uma inferencia a partir da `base_url`. Um
    `base_url` de localhost pode ser um tunel para um provedor pago, e adivinhar
    a partir do host faria a guarda de custo depender de heuristica de string —
    que e exatamente o tipo de guarda que falha calada no dia em que alguem usa
    um proxy.
    """

    modelo: str
    base_url: str
    origem: str
    #: O Ollama ignora a credencial, mas o cabecalho e obrigatorio no protocolo.
    #: String fixa em vez de vazia: vazia viraria `Authorization: Bearer `, que
    #: alguns proxies recusam.
    api_key: str = "ollama"


def alvo_no_ollama(modelo: str, base_url: str | None = None) -> Alvo:
    """O alvo local. Sondar isto nao custa dinheiro nenhum."""
    return Alvo(modelo=modelo, base_url=base_url or ollama_base_url(), origem=LOCAL)


@dataclass(frozen=True)
class Achado:
    """A resposta a UMA das tres perguntas.

    `motivo` e um codigo estavel e `dados` a evidencia; juntos, eles permitem a
    interface montar a frase no idioma ativo. `detalhe` e prosa inglesa para o
    terminal. Ver a nota do modulo.
    """

    codigo: str
    passou: bool
    motivo: str
    detalhe: str
    dados: dict = field(default_factory=dict)
    #: As primeiras linhas do que o modelo respondeu, quando reprovou.
    corpo_recusado: str | None = None

    def to_dict(self) -> dict:
        return {
            "code": self.codigo,
            "passed": self.passou,
            "reason": self.motivo,
            "detail": self.detalhe,
            "data": dict(self.dados),
            "body": self.corpo_recusado,
        }


@dataclass(frozen=True)
class Aptidao:
    """O que este modelo serve para fazer."""

    modelo: str
    origem: str
    achados: list[Achado] = field(default_factory=list)

    def de(self, codigo: str) -> Achado | None:
        return next((a for a in self.achados if a.codigo == codigo), None)

    def _passou(self, codigo: str) -> bool:
        achado = self.de(codigo)
        return bool(achado and achado.passou)

    @property
    def gratis(self) -> bool:
        """A sonda deste alvo custou dinheiro? Local, nunca."""
        return self.origem == LOCAL

    @property
    def pode_ser_candidato(self) -> bool:
        """Gerar resposta basta, e tool call NAO entra nesta conta.

        Uma bateria so conversacional nao chama ferramenta nenhuma, e exigir
        tool call aqui excluiria do estudo um modelo perfeitamente utilizavel
        nela. A tela mostra as duas linhas separadas justamente para que quem
        tem eixo objetivo veja a que lhe importa.
        """
        return self._passou(RESPONDE)

    @property
    def pode_ser_jurado(self) -> bool:
        return self._passou(JURADO)

    def to_dict(self) -> dict:
        return {
            "model": self.modelo,
            "origin": self.origem,
            "free": self.gratis,
            "can_be_candidate": self.pode_ser_candidato,
            "can_be_juror": self.pode_ser_jurado,
            "findings": [a.to_dict() for a in self.achados],
        }


# ── o juizo: puro, e testavel sem Ollama no ar ─────────────────────────────


def _erro_de_rede(codigo: str, erro: str) -> Achado:
    """A sonda nao chegou a rodar. NAO e um veredito sobre o modelo.

    Distinguir importa: "nao serve de jurado" e uma propriedade do modelo, e
    "o Ollama caiu" e uma propriedade da tarde. Colapsar os dois faria alguem
    trocar de modelo para resolver um servidor parado.
    """
    # O TERCEIRO caso, e ele parecia o segundo.
    #
    # `nao-respondeu` diz "o Ollama nao entregou", e a acao que a frase sugere e
    # conferir o servidor. Mas 404 do Ollama quer dizer outra coisa: o servidor
    # respondeu, e respondeu que **este modelo nao esta instalado aqui**.
    #
    # Sondar `claude-sonnet-5` por esta rota devolvia
    # "The probe did not complete: HTTP 404" — com o Ollama de pe e tendo dado a
    # resposta mais definitiva possivel. E a pessoa nao tem como descobrir dali
    # que sondar provedor remoto simplesmente nao e oferecido, porque custa.
    #
    # E o mesmo formato de defeito que este arquivo ja corrigiu tres vezes: a
    # mensagem culpava o ambiente por uma limitacao nossa.
    if "404" in (erro or ""):
        return Achado(
            codigo=codigo,
            passou=False,
            motivo="nao-instalado",
            detalhe=(
                "This model is not installed in Ollama. Probing a remote "
                "provider is not offered here: it would cost three paid calls "
                "per model."
            ),
            dados={"erro": erro},
        )

    return Achado(
        codigo=codigo,
        passou=False,
        motivo="nao-respondeu",
        detalhe=f"The probe did not complete: {erro}",
        dados={"erro": erro},
    )


def avaliar_resposta(bruto: str | None, erro: str | None = None) -> Achado:
    """Ele gera alguma coisa?

    Texto em branco conta como NAO. Um turno que devolve string vazia e
    indistinguivel de um modelo que nao carregou, e o candidato que "responde
    vazio" produz uma bateria inteira de respostas nulas com nota zero — sem
    nenhum erro em lugar nenhum.
    """
    if erro:
        return _erro_de_rede(RESPONDE, erro)

    texto = (bruto or "").strip()
    if not texto:
        return Achado(
            codigo=RESPONDE,
            passou=False,
            motivo="vazio",
            detalhe="The model answered with empty text.",
        )
    return Achado(
        codigo=RESPONDE,
        passou=True,
        motivo="gerou",
        detalhe=f"Answered with {len(texto)} characters.",
        dados={"caracteres": len(texto)},
    )


#: Como o Ollama diz "este modelo nao tem suporte a ferramentas".
#:
#: Casar por substring e fragil, e a fragilidade e aceitavel porque o modo de
#: falha e seguro: se o Ollama trocar a frase, o erro cai em `nao-respondeu`, que
#: e onde ele estava antes. Nao casar custa uma mensagem menos precisa; nao ter a
#: regra custava uma mensagem ERRADA.
_SEM_SUPORTE_A_FERRAMENTA = "does not support tools"


def avaliar_tool_call(
    chamadas: list[dict] | None,
    erro: str | None = None,
    ferramenta: str = "buscar_imoveis",
    bruto: str | None = None,
) -> Achado:
    """O schema chegou e ele o usou?

    Estrito no NOME, tolerante no argumento. O nome tem de ser o da ferramenta
    oferecida: um modelo que inventa `search_properties` nao usou o schema que
    recebeu, ele imitou a forma — e no lote isso vira `tool nao registrada`.

    O VALOR do argumento nao entra. A pergunta e sobre a mecanica da chamada,
    nao sobre acerto de extracao; reprovar quem chamou certo e escreveu
    "butanta" sem acento mediria a qualidade do modelo com um caso unico, o que
    e justamente o que a bateria faz e a sonda nao pretende fazer.
    """
    if erro and _SEM_SUPORTE_A_FERRAMENTA in erro:
        # ISTO NAO E FALHA DA SONDA, e sim a resposta a pergunta.
        #
        # Achado sondando de verdade: o `smollm2:135m` fez o Ollama devolver
        # HTTP 400 "does not support tools", e a sonda relatou "a sonda nao
        # chegou a rodar — confira se o Ollama esta de pe". O Ollama estava de
        # pe, e havia acabado de dar a resposta MAIS definitiva possivel; a
        # mensagem mandava a pessoa investigar o servidor em vez de ler o que
        # ele disse.
        return Achado(
            codigo=TOOL_CALL,
            passou=False,
            motivo="sem-suporte",
            detalhe=f"The runtime refused the request: {erro.strip()[:200]}",
            dados={"erro": erro},
        )

    if erro:
        return _erro_de_rede(TOOL_CALL, erro)

    nomes = [str(c.get("name") or "") for c in (chamadas or [])]
    if not nomes:
        texto = (bruto or "").strip()
        return Achado(
            codigo=TOOL_CALL,
            passou=False,
            motivo="nao-chamou",
            detalhe="The tool schema was sent and no tool call came back.",
            corpo_recusado=texto[:RECORTE] or None,
        )
    if ferramenta not in nomes:
        return Achado(
            codigo=TOOL_CALL,
            passou=False,
            motivo="outra-ferramenta",
            detalhe=(
                f"Called {', '.join(nomes)} instead of the tool that was "
                f"offered ({ferramenta})."
            ),
            dados={"chamou": nomes, "oferecida": ferramenta},
        )

    argumentos = next(
        (c.get("arguments") for c in (chamadas or []) if c.get("name") == ferramenta),
        None,
    )
    return Achado(
        codigo=TOOL_CALL,
        passou=True,
        motivo="chamou",
        detalhe=f"Called {ferramenta} with {json.dumps(argumentos, ensure_ascii=False)}.",
        dados={"argumentos": argumentos if isinstance(argumentos, dict) else {}},
    )


def avaliar_veredito(
    bruto: str | None, erro: str | None = None, truncado: bool = False
) -> Achado:
    """Ele produz o schema de veredito que o protocolo exige?

    A checagem e `Judgment.model_validate_json` — a MESMA chamada do lote, sem
    normalizacao nenhuma antes. Ver a nota do modulo: o que se preserva aqui nao
    e "ser estrita", e ser IDENTICA ao lote.

    `truncado` vem de `finish_reason == "length"`, e existe por causa de um
    resultado real: o `smollm2:135m` devolveu JSON perfeitamente bem formado que
    o TETO DE TOKENS desta sonda cortou no meio, e o veredito saiu como "a
    resposta nao e JSON — o modelo explicou em prosa". A frase acusava o modelo
    de um defeito que era nosso, e mandava a pessoa trocar de jurado por causa
    de uma constante deste arquivo.
    """
    if erro:
        return _erro_de_rede(JURADO, erro)

    texto = (bruto or "").strip()
    if not texto:
        return Achado(
            codigo=JURADO,
            passou=False,
            motivo="vazio",
            detalhe="The model answered with empty text.",
        )

    try:
        Judgment.model_validate_json(texto)
    except ValueError as exc:
        # TRUNCADO GANHA DE QUALQUER OUTRO MOTIVO.
        #
        # Um JSON cortado no meio nao e JSON, e sem esta guarda ele cai em
        # `nao-e-json` — que diz "ele explicou em prosa" sobre um modelo que
        # estava fazendo exatamente o certo. Reprova de todo jeito (o lote
        # tambem tem teto), mas a acao que ela pede e outra: subir
        # `MAX_TOKENS`, ou encurtar a rubrica.
        if truncado:
            return Achado(
                codigo=JURADO,
                passou=False,
                motivo="truncado",
                detalhe=(
                    "The answer was cut at the token ceiling of the probe "
                    f"({MAX_TOKENS}), so the JSON never closed."
                ),
                dados={"max_tokens": MAX_TOKENS},
                corpo_recusado=texto[:RECORTE],
            )

        motivo, detalhe, dados = _por_que_recusou(texto, exc)
        return Achado(
            codigo=JURADO,
            passou=False,
            motivo=motivo,
            detalhe=detalhe,
            dados=dados,
            corpo_recusado=texto[:RECORTE],
        )

    return Achado(
        codigo=JURADO,
        passou=True,
        motivo="veredito",
        detalhe="Verdict validates against the Judgment schema.",
    )


def _por_que_recusou(texto: str, exc: ValueError) -> tuple[str, str, dict]:
    """Traduz a recusa do Pydantic num motivo que aponta para o defeito.

    Tres motivos, e eles pedem acoes diferentes de quem le:

    - `nao-e-json` — o modelo escreveu prosa. Nao ha ajuste de prompt que
      resolva com confiabilidade; troque de jurado.
    - `campos-errados` — ele devolveu JSON de outra coisa. Idem.
    - `schema-recusou` — os NOMES estao certos e a forma nao. E o caso quase
      valido, o mais traicoeiro dos tres, e o unico em que um `response_format`
      suportado pelo provedor as vezes resolve.
    """
    try:
        objeto = json.loads(texto)
    except json.JSONDecodeError:
        return (
            "nao-e-json",
            "The answer is not JSON — the model explained itself in prose.",
            {},
        )

    if not isinstance(objeto, dict):
        return (
            "campos-errados",
            f"The answer is JSON, but a {type(objeto).__name__} and not an object.",
            {"faltando": sorted(Judgment.model_fields)},
        )

    faltando = sorted(set(Judgment.model_fields) - set(objeto))
    if faltando:
        return (
            "campos-errados",
            "Valid JSON, wrong fields. Missing: " + ", ".join(faltando),
            {"faltando": faltando},
        )

    return (
        "schema-recusou",
        (
            "The field names are right and the shape is not — this is the "
            f"almost-valid case, and it does not judge: {exc}"
        ),
        {"campos": sorted(objeto)},
    )


# ── o payload do jurado: montado pelo protocolo DO LOTE ────────────────────


def payload_do_jurado() -> tuple[str, str]:
    """`(system, user)` do pedido de julgamento, como o lote os monta.

    Existe separado de `sondar` pela mesma razao que `render_payload` existia:
    a fronteira do que sai da maquina precisa ser inspecionavel sem custar uma
    chamada. Aqui ela nao custa dinheiro — mas continua sendo o unico jeito de
    um teste afirmar que o prompt da sonda e o do lote.
    """
    protocolo = PairwiseProtocol(DEFAULT_RUBRIC, swap=False, juror="sonda")
    pedido = protocolo.render(_CASO_DO_JURADO, {"a": _RESPOSTA_A, "b": _RESPOSTA_B})[0]
    return pedido.system, pedido.user


# ── a coleta: o unico lugar deste modulo que toca rede ─────────────────────


def _corpo_simples() -> dict:
    return {
        "messages": [
            {"role": "system", "content": _SISTEMA},
            {"role": "user", "content": _PERGUNTA_SIMPLES},
        ],
        "max_tokens": MAX_TOKENS,
        "temperature": 0,
    }


def _corpo_com_ferramenta() -> dict:
    return {
        "messages": [
            {"role": "system", "content": _SISTEMA},
            {"role": "user", "content": _PERGUNTA_COM_FERRAMENTA},
        ],
        "tools": [FERRAMENTA_DA_SONDA],
        "max_tokens": MAX_TOKENS,
        "temperature": 0,
    }


def _corpo_do_jurado() -> dict:
    """O pedido de julgamento, com o mesmo `response_format` do lote.

    `OpenAICompatBackend.judge` pede `json_schema` estrito, e a sonda pede o
    mesmo: sem isso ela mediria o modelo em condicoes MAIS DIFICEIS que as do
    lote e reprovaria quem passaria — falso negativo que tira do estudo um
    jurado que funciona.
    """
    from delphi.backends import _hardened_schema

    system, user = payload_do_jurado()
    return {
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "max_tokens": MAX_TOKENS,
        "temperature": 0,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "judgment",
                "schema": _hardened_schema(Judgment),
                "strict": True,
            },
        },
    }


def _texto(resposta: dict) -> str:
    try:
        return resposta["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        return ""


def _truncou(resposta: dict) -> bool:
    """A geracao parou no TETO DE TOKENS, e nao porque o modelo terminou.

    Achado sondando de verdade: um modelo pequeno devolveu JSON bem formado que a
    constante `MAX_TOKENS` cortou no meio, e a sonda reportou "nao e JSON — ele
    explicou em prosa". Culpar o modelo por um limite nosso e o pior tipo de
    falso negativo: a acao que a frase pede (troque de jurado) e o oposto da que
    resolve (suba o teto).
    """
    try:
        return resposta["choices"][0].get("finish_reason") == "length"
    except (KeyError, IndexError, TypeError, AttributeError):
        return False


def _tool_calls(resposta: dict) -> list[dict]:
    """As chamadas de ferramenta, normalizadas para `{name, arguments}`.

    `arguments` chega como STRING JSON no dialeto `chat/completions`, e um
    modelo pode devolver string invalida. Um `json.loads` sem guarda aqui faria
    a sonda levantar em vez de reprovar — e o stack trace apareceria como falha
    da plataforma, nao do modelo.
    """
    try:
        cruas = resposta["choices"][0]["message"].get("tool_calls") or []
    except (KeyError, IndexError, TypeError, AttributeError):
        return []

    saida: list[dict] = []
    for chamada in cruas:
        funcao = (chamada or {}).get("function") or {}
        argumentos = funcao.get("arguments")
        if isinstance(argumentos, str):
            try:
                argumentos = json.loads(argumentos)
            except json.JSONDecodeError:
                argumentos = {"_raw": argumentos}
        saida.append({"name": funcao.get("name"), "arguments": argumentos})
    return saida


async def _pedir_http(alvo: Alvo, corpo: dict) -> tuple[dict | None, str | None]:
    """Uma requisicao. Devolve `(resposta, erro)` — nunca levanta.

    Erro vira TEXTO e nao excecao pela mesma razao de `coletar_modelos_do_ollama`
    em `prontidao.py`: a sonda e um relatorio de tres perguntas, e um relatorio
    que levanta na primeira nao responde as outras duas.
    """
    url = f"{alvo.base_url.rstrip('/')}/chat/completions"
    cabecalhos = {
        "Authorization": f"Bearer {alvo.api_key}",
        "Content-Type": "application/json",
    }
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as cliente:
            resposta = await cliente.post(url, json=corpo, headers=cabecalhos)
    except httpx.HTTPError as exc:
        return None, f"{exc.__class__.__name__}: {exc}"

    if resposta.status_code >= 400:
        return None, f"HTTP {resposta.status_code}: {resposta.text[:200]}"

    try:
        return resposta.json(), None
    except ValueError:
        return None, "The endpoint answered something that is not JSON."


async def sondar(alvo: Alvo, *, pedir=None, custo_aceito: bool = False) -> Aptidao:
    """As tres perguntas, contra um alvo. Sequencial de proposito.

    Num notebook os modelos nao ficam residentes ao mesmo tempo: o Ollama
    descarrega um para carregar o outro. Paralelizar as tres sondas de dois
    modelos viraria seis trocas de peso, e cada troca custa mais que a inferencia
    inteira — o sintoma nao e erro, e uma sonda que leva minutos onde levaria
    segundos, e a conclusao de quem esta olhando e que a ferramenta e lenta.

    `pedir` e injetavel para o teste nao precisar de rede. `custo_aceito` so
    importa em alvo remoto — ver a nota do modulo sobre custo.
    """
    if alvo.origem != LOCAL and not custo_aceito:
        raise SondaPaga(
            f"Probing '{alvo.modelo}' is not local: it costs three paid calls. "
            "Pass custo_aceito=True to authorise it."
        )

    transporte = pedir or (lambda corpo: _pedir_http(alvo, corpo))

    # O MODELO ENTRA NO CORPO AQUI, e nao dentro do transporte.
    #
    # Ele estava em `_pedir_http`, e o defeito passou pela leitura: um transporte
    # injetado — que e como o teste sonda sem rede — recebia o corpo SEM `model`,
    # entao nenhum teste tinha como afirmar que a sonda pergunta ao modelo certo.
    # No Ollama, `model` ausente responde com o ultimo modelo carregado: a sonda
    # de `morada-aug` devolveria a aptidao de `morada-base`, com o nome errado no
    # relatorio e sem erro em lugar nenhum.
    async def requisitar(corpo: dict):
        return await transporte({"model": alvo.modelo, **corpo})

    resposta, erro = await requisitar(_corpo_simples())
    responde = avaliar_resposta(_texto(resposta or {}), erro)

    resposta, erro = await requisitar(_corpo_com_ferramenta())
    tool_call = avaliar_tool_call(
        _tool_calls(resposta or {}), erro, bruto=_texto(resposta or {})
    )

    resposta, erro = await requisitar(_corpo_do_jurado())
    jurado = avaliar_veredito(
        _texto(resposta or {}), erro, truncado=_truncou(resposta or {})
    )

    return Aptidao(
        modelo=alvo.modelo,
        origem=alvo.origem,
        achados=[responde, tool_call, jurado],
    )
