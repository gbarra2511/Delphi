"""Os provedores, com o endereco onde a chave nasce.

## O que esta tabela guarda, e o que ela RECUSA guardar

Guarda: nome, rotulo, URL do console, base URL, se fala o protocolo da OpenAI,
a familia, e se ha camada gratuita.

NAO guarda preco, limite de taxa nem lista de modelos. Os tres envelhecem em
semanas, e uma tela que afirma "5 milhoes de tokens por dia" fica errada sem
que ninguem edite — errada sobre dinheiro, que e o pior lugar para estar
errado. A interface LINKA para o console; a autoridade sobre o termo fica com
quem a tem. Ha teste para essa recusa.

CONFERIDO EM: 2026-08-27. Endereco de console muda; quando um quebrar, o
conserto e aqui e em nenhum outro lugar.

## `familia = None` num agregador e uma RECUSA, nao um vazio

A lei do juri (`protocols/jury.py`) exige jurados de familias diferentes entre
si e diferentes dos candidatos: erro correlacionado entre jurados faz o painel
de tres virar um jurado contado tres vezes, e a concordancia entre eles — que o
relatorio mede — sai alta por construcao em vez de por acordo genuino.

Num agregador nao se sabe qual provedor atendeu a chamada. Entao `familia` e
`None`, e a interface oferece agregador como ALVO REMOTO do roteamento e como
CANDIDATO na Arena — onde ninguem julga — e nunca como jurado.

## `local` nao entra em `podem_ser_jurados`, e nao por desconfianca

Um modelo local PODE julgar: a lei e sobre familia, e um Llama local julgando
candidatos Qwen a satisfaz por inteiro. O que nao da e decidir isso pelo NOME DO
PROVEDOR — o Ollama serve Llama, Qwen, Mistral e o que se baixar, entao a
familia dele e propriedade do MODELO. Ver a Parte F do plano.
"""

from __future__ import annotations

from dataclasses import dataclass

from delphi.backends import ollama_base_url

CONFERIDO_EM = "2026-09-03"


@dataclass(frozen=True)
class Provedor:
    nome: str
    rotulo: str
    #: Onde a chave nasce. `None` so para o que e local.
    console: str | None
    #: `None` quando usa SDK proprio ou quando o endpoint pertence ao recurso
    #: da pessoa e precisa ser informado na configuracao.
    base_url: str | None
    compativel_openai: bool
    #: `None` em agregador. Ver a nota do modulo.
    familia: str | None
    #: A tela mostra isto como CONVITE, nao como promessa mensuravel.
    tem_camada_gratis: bool


PROVEDORES: tuple[Provedor, ...] = (
    # Os agregadores primeiro: sao a porta de entrada de quem nao tem cartao.
    Provedor(
        nome="openrouter",
        rotulo="OpenRouter",
        console="https://openrouter.ai/keys",
        base_url="https://openrouter.ai/api/v1",
        compativel_openai=True,
        familia=None,
        tem_camada_gratis=True,
    ),
    Provedor(
        nome="groq",
        rotulo="Groq",
        console="https://console.groq.com/keys",
        base_url="https://api.groq.com/openai/v1",
        compativel_openai=True,
        familia=None,
        tem_camada_gratis=True,
    ),
    Provedor(
        nome="cerebras",
        rotulo="Cerebras",
        console="https://cloud.cerebras.ai/platform/",
        base_url="https://api.cerebras.ai/v1",
        compativel_openai=True,
        familia=None,
        tem_camada_gratis=True,
    ),
    Provedor(
        nome="huggingface",
        rotulo="Hugging Face",
        console="https://huggingface.co/settings/tokens",
        base_url="https://router.huggingface.co/v1",
        compativel_openai=True,
        familia=None,
        tem_camada_gratis=True,
    ),
    Provedor(
        nome="together",
        rotulo="Together",
        console="https://api.together.xyz/settings/api-keys",
        base_url="https://api.together.xyz/v1",
        compativel_openai=True,
        familia=None,
        tem_camada_gratis=True,
    ),
    # Os de familia declarada: estes podem ocupar assento no juri.
    Provedor(
        nome="anthropic",
        rotulo="Claude API",
        console="https://console.anthropic.com/settings/keys",
        base_url=None,  # SDK proprio: structured outputs e cache sao GA la
        compativel_openai=False,
        familia="anthropic",
        tem_camada_gratis=False,
    ),
    # O Foundry vem colado na Anthropic de proposito: eles COMPARTILHAM familia.
    #
    # `familia="anthropic"` e a correcao que importa nesta entrada. O Foundry e um
    # DEPLOYMENT de Claude, nao um modelo novo — se ele tivesse familia propria, a
    # lei do painel aprovaria um juri com Claude API e Claude via Foundry como se
    # fossem independentes, quando sao o mesmo peso atras de duas portas. O erro
    # correlacionado seria total, a concordancia entre eles sairia perfeita, e o
    # relatorio mostraria isso como acordo genuino.
    Provedor(
        nome="foundry",
        rotulo="Claude via Microsoft Foundry",
        # A chave nasce no portal da Azure AI, e nao no console da Anthropic:
        # quem procura no lugar errado nao encontra, porque o recurso e da Azure.
        console="https://ai.azure.com/",
        base_url=None,  # SDK proprio (`anthropic.AnthropicFoundry`)
        compativel_openai=False,
        familia="anthropic",
        tem_camada_gratis=False,
    ),
    # Deployments OpenAI no Foundry falam `chat/completions`, mas cada recurso
    # recebe seu proprio endpoint. `base_url=None` aqui significa "a pessoa
    # informa o endpoint", nao SDK proprio; `compativel_openai` preserva a
    # escolha correta do backend e `familia` preserva a lei do juri.
    Provedor(
        nome="foundry-openai",
        rotulo="OpenAI via Microsoft Foundry",
        console="https://ai.azure.com/",
        base_url=None,
        compativel_openai=True,
        familia="openai",
        tem_camada_gratis=False,
    ),
    Provedor(
        nome="openai",
        rotulo="OpenAI",
        console="https://platform.openai.com/api-keys",
        base_url="https://api.openai.com/v1",
        compativel_openai=True,
        familia="openai",
        tem_camada_gratis=False,
    ),
    Provedor(
        nome="gemini",
        rotulo="Gemini",
        console="https://aistudio.google.com/apikey",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        compativel_openai=True,
        familia="google",
        tem_camada_gratis=True,
    ),
    Provedor(
        nome="mistral",
        rotulo="Mistral",
        console="https://console.mistral.ai/api-keys",
        base_url="https://api.mistral.ai/v1",
        compativel_openai=True,
        familia="mistral",
        tem_camada_gratis=True,
    ),
    # Local. A familia sai do MODELO, nao do provedor — ver a nota do modulo.
    Provedor(
        nome="ollama",
        rotulo="Ollama",
        console=None,
        # Deriva do dono do endereco: cravar aqui daria uma quarta copia, e
        # esta e a que a tela leria.
        base_url=ollama_base_url(),
        compativel_openai=True,
        familia="local",
        tem_camada_gratis=True,
    ),
)


def por_nome(nome: str) -> Provedor:
    return next(p for p in PROVEDORES if p.nome == nome)


def podem_ser_jurados() -> tuple[Provedor, ...]:
    """Provedores cuja familia da para afirmar pelo NOME DO PROVEDOR.

    Fora ficam os agregadores (opacos — ver a nota do modulo) e o `local`, cuja
    familia e propriedade do modelo e nao do provedor. Nenhum dos dois casos e
    desconfianca do servico.
    """
    return tuple(p for p in PROVEDORES if p.familia and p.familia != "local")
