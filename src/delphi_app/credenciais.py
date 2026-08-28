"""Guardar credencial de provedor sem que ela volte pela API.

## A regra mudou, e vale registrar exatamente o que mudou

A regra era: chave de API vive so no ambiente do shell, nunca em arquivo, e
nunca atravessa a API HTTP. Ela existia por um bom motivo — uma chave que passa
pelo navegador aparece em log de proxy, em historico de DevTools e em captura de
tela, e uma chave em arquivo aparece em `git status` no dia em que alguem salva
no lugar errado.

Mas ela tornava a plataforma inutilizavel para o caso principal: configurar o
juiz e o alvo remoto do roteamento. Sem chave, `judge` nao roda, `remote` nao
roda, e a curva de deferimento nao existe — e a unica saida era `export` num
shell e reiniciar o servidor. Uma regra de seguranca que obriga a pessoa a
reiniciar o processo para usar a ferramenta e uma regra que vai ser contornada.

O que mudou: a chave ENTRA pela API. O que **nao** mudou, e e a metade que
importa mais: ela nunca SAI. Nenhuma rota devolve valor de credencial — so o
nome da variavel, um booleano e a origem. `test_no_credential_ever_crosses_the_api`
continua valendo, e continua sendo sobre respostas.

## Onde a chave fica

`os.environ` do processo do servidor. E o ponto de insercao certo porque TODO o
codigo de backend le de `os.environ` — `detect_backend`, `build_backend`, o juri,
o alvo remoto do roteamento. Nenhum caminho existente precisou mudar.

E, opcionalmente, `~/.delphi/credentials.json` com permissao 0600. Fora do
repositorio de proposito: dentro dele, um `.gitignore` mal editado ou um `git add
-A` distraido publica a chave, e nao ha como despublicar. Fora dele isso e
impossivel por construcao, nao por disciplina.

## O shell ganha do arquivo

Na leitura de boot, variavel que JA existe no ambiente nao e sobrescrita. Quem
exportou no shell fez a escolha mais explicita das duas, e uma sessao de estudo
que precisa de uma chave especifica nao pode ser silenciosamente trocada por
algo que ficou salvo semanas atras.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from delphi.backends import PROVIDERS

__all__ = [
    "ARQUIVO",
    "SituacaoDoFoundry",
    "apagar_foundry",
    "guardar_foundry",
    "situacao_do_foundry",
    "Situacao",
    "apagar",
    "carregar_do_disco",
    "guardar",
    "situacao",
]

#: Fora do repositorio. Ver a nota do modulo.
ARQUIVO = Path.home() / ".delphi" / "credentials.json"

#: `provedor -> variavel` que este modulo escreve. Sempre a PRIMEIRA da lista de
#: `key_envs`: ela e a preferida do provedor, e escrever uma alternativa faria a
#: interface reportar "configurado" por uma variavel que o `detect_backend`
#: consulta depois.
_VARIAVEL = {p.name: p.key_envs[0] for p in PROVIDERS}

#: Todas as variaveis que contam como credencial de cada provedor. A situacao
#: reporta "configurado" se QUALQUER uma estiver de pe — senao a tela diria
#: "falta chave" para quem exportou a alternativa e esta funcionando.
_ALTERNATIVAS = {p.name: p.key_envs for p in PROVIDERS}


@dataclass(frozen=True)
class Situacao:
    """O que a interface pode saber. Nunca o valor."""

    provider: str
    label: str
    #: A variavel que a plataforma escreve quando voce salva por aqui.
    env: str
    configured: bool
    #: `"shell"`, `"file"` ou `None`. E o que explica por que apagar por aqui
    #: pode nao ter efeito: chave exportada no shell nao e nossa para remover.
    source: str | None


def _ler_arquivo() -> dict[str, str]:
    try:
        bruto = ARQUIVO.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return {}
    try:
        dados = json.loads(bruto)
    except json.JSONDecodeError:
        # Arquivo corrompido nao derruba o servidor. Ele volta a ser escrito na
        # proxima gravacao, e a tela mostra "nao configurado" — que e verdade.
        return {}
    if not isinstance(dados, dict):
        return {}
    return {k: v for k, v in dados.items() if isinstance(k, str) and isinstance(v, str)}


def _escrever_arquivo(dados: dict[str, str]) -> None:
    ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
    # 0600 ANTES do conteudo: criar com o padrao do sistema e ajustar depois
    # deixa uma janela em que o arquivo com a chave e legivel por outro usuario.
    descritor = os.open(ARQUIVO, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descritor, "w", encoding="utf-8") as saida:
        json.dump(dados, saida, indent=2, sort_keys=True)
    os.chmod(ARQUIVO, 0o600)


def carregar_do_disco() -> list[str]:
    """Popula `os.environ` com o que estiver salvo. Devolve o que carregou.

    Chamado no boot do servidor. Variavel que ja existe no ambiente NAO e
    sobrescrita — ver a nota do modulo.
    """
    carregadas = []
    dados = _ler_arquivo()

    # O slot compat vem de uma chave reservada, e nao de um provedor: ele grava
    # tres variaveis em vez de uma, e o provedor escolhido junto.
    # O slot do Foundry, pela mesma razao do compat: ele grava DUAS variaveis
    # em vez de uma, entao nao cabe no laco de `provedor -> variavel`.
    bruto_foundry = dados.pop("_foundry", None)
    if bruto_foundry:
        try:
            salvo = json.loads(bruto_foundry)
        except json.JSONDecodeError:
            salvo = None
        # O SHELL GANHA: variavel ja exportada nao e sobrescrita.
        if salvo and not os.environ.get(_FOUNDRY_KEY):
            try:
                guardar_foundry(
                    salvo["key"], recurso=salvo.get("resource", ""), persistir=False
                )
                carregadas.append("foundry")
            except (KeyError, ValueError):
                # Recurso vazio no arquivo. O servidor sobe sem ele em vez de
                # recusar subir — e melhor que gravar meia configuracao.
                pass

    bruto = dados.pop("_compat", None)
    if bruto:
        try:
            salvo = json.loads(bruto)
        except json.JSONDecodeError:
            salvo = None
        if salvo and not os.environ.get("JUDGE_BASE_URL"):
            try:
                guardar_compat(
                    salvo["provider"],
                    salvo["key"],
                    modelo=salvo.get("model", ""),
                    persistir=False,
                )
                carregadas.append(f"compat:{salvo['provider']}")
            except (KeyError, ValueError):
                # Provedor removido da tabela, ou modelo vazio no arquivo. O
                # servidor sobe sem ele em vez de recusar subir.
                pass

    for provedor, chave in dados.items():
        nome = _VARIAVEL.get(provedor)
        if not nome or not chave:
            continue
        if os.environ.get(nome):
            continue  # o shell ganha
        os.environ[nome] = chave
        carregadas.append(provedor)
    return carregadas


def guardar(provedor: str, chave: str, *, persistir: bool = True) -> None:
    """Aplica a chave AGORA e, se pedido, guarda para o proximo boot.

    Levanta `KeyError` para provedor desconhecido — a rota traduz em 404. Chave
    vazia e recusada com `ValueError`: salvar string vazia deixaria a interface
    dizendo "configurado" para uma credencial que nao autentica nada.
    """
    nome = _VARIAVEL[provedor]
    chave = chave.strip()
    if not chave:
        raise ValueError("a chave esta vazia")

    os.environ[nome] = chave
    if persistir:
        dados = _ler_arquivo()
        dados[provedor] = chave
        _escrever_arquivo(dados)


def apagar(provedor: str) -> Situacao:
    """Remove do processo e do arquivo. Devolve a situacao resultante.

    A situacao resultante importa: se a chave tambem estava exportada no shell,
    ela volta a valer no proximo boot e a interface precisa dizer isso em vez de
    afirmar que apagou.
    """
    nome = _VARIAVEL[provedor]
    os.environ.pop(nome, None)

    dados = _ler_arquivo()
    if dados.pop(provedor, None) is not None:
        _escrever_arquivo(dados)

    return _situacao_de(provedor)


def _situacao_de(provedor: str) -> Situacao:
    alvo = next(p for p in PROVIDERS if p.name == provedor)
    do_arquivo = _ler_arquivo()
    presente = next(
        (nome for nome in _ALTERNATIVAS[provedor] if os.environ.get(nome)), None
    )

    if presente is None:
        origem = None
    elif do_arquivo.get(provedor) == os.environ.get(presente):
        origem = "file"
    else:
        origem = "shell"

    return Situacao(
        provider=provedor,
        label=alvo.label,
        env=_VARIAVEL[provedor],
        configured=presente is not None,
        source=origem,
    )


def situacao() -> list[Situacao]:
    """A situacao de cada provedor conhecido. **Nunca** o valor da chave."""
    return [_situacao_de(p.name) for p in PROVIDERS]

# ── O SLOT `compat`: conectar agregador sem saber a base URL ───────────────
#
# `openai-compat` le tres variaveis: `JUDGE_BASE_URL`, `JUDGE_API_KEY` e
# `JUDGE_MODEL`. Preencher a mao exige saber que a base do OpenRouter e
# `https://openrouter.ai/api/v1` — um dado que esta no console dele, a tres
# cliques de distancia, num lugar que quem esta comecando nao sabe procurar.
#
# A tabela de `delphi.provedores` JA tem o endereco. Pedir para digitar seria
# pedir para copiar um dado que o Delphi possui.
#
# UM SLOT SO, e isso e limitacao real: as tres variaveis sao globais, entao nao
# da para ter OpenRouter e Groq ligados ao mesmo tempo. Um juri de tres
# agregadores tambem nao faria sentido — agregador nao pode ser jurado, porque
# nao se sabe qual provedor atendeu. O slot serve para o ALVO REMOTO do
# roteamento e para candidato, e para isso um basta.

#: Qual provedor esta no slot. Nao e credencial — e o rotulo que a tela mostra,
#: e sem ele `JUDGE_BASE_URL` sozinho nao diz nada a quem le.
_COMPAT_ESCOLHIDO = "DELPHI_COMPAT_PROVIDER"


@dataclass(frozen=True)
class SituacaoDoCompat:
    """O slot compativel. Nunca o valor da chave."""

    provider: str | None
    label: str | None
    base_url: str | None
    model: str | None
    configured: bool


def guardar_compat(
    provedor: str, chave: str, *, modelo: str, persistir: bool = True
) -> None:
    """Liga um provedor compativel, preenchendo a base URL pela tabela.

    Levanta `KeyError` para provedor desconhecido e `ValueError` quando o
    provedor usa SDK proprio (nao ha base URL) ou quando falta modelo.
    """
    from delphi.provedores import PROVEDORES

    alvo = next((p for p in PROVEDORES if p.nome == provedor), None)
    if alvo is None:
        raise KeyError(provedor)

    if not alvo.compativel_openai or not alvo.base_url:
        # Aceitar gravaria `JUDGE_BASE_URL` vazio, e o erro apareceria na
        # primeira chamada falando de variavel em vez de da escolha.
        raise ValueError(
            f"{alvo.rotulo} usa SDK proprio, nao `chat/completions`. "
            "Conecte-o pelo provedor de mesmo nome."
        )

    modelo = modelo.strip()
    if not modelo:
        # Sem modelo o backend levanta na primeira chamada. Recusar aqui troca
        # um erro no meio do lote por um erro no formulario.
        raise ValueError("Escolha um modelo: o backend compativel exige um.")

    chave = chave.strip()
    if not chave:
        raise ValueError("a chave esta vazia")

    os.environ["JUDGE_BASE_URL"] = alvo.base_url
    os.environ["JUDGE_API_KEY"] = chave
    os.environ["JUDGE_MODEL"] = modelo
    os.environ[_COMPAT_ESCOLHIDO] = provedor

    if persistir:
        dados = _ler_arquivo()
        dados["_compat"] = json.dumps(
            {"provider": provedor, "key": chave, "model": modelo}
        )
        _escrever_arquivo(dados)


def situacao_do_compat() -> SituacaoDoCompat:
    """O que a tela pode saber do slot. **Nunca** a chave."""
    from delphi.provedores import PROVEDORES

    nome = os.environ.get(_COMPAT_ESCOLHIDO)
    ligado = bool(os.environ.get("JUDGE_BASE_URL") and os.environ.get("JUDGE_API_KEY"))
    alvo = next((p for p in PROVEDORES if p.nome == nome), None)

    return SituacaoDoCompat(
        provider=nome,
        label=alvo.rotulo if alvo else None,
        base_url=os.environ.get("JUDGE_BASE_URL"),
        model=os.environ.get("JUDGE_MODEL"),
        configured=ligado,
    )


def apagar_compat() -> SituacaoDoCompat:
    """Desliga o slot e limpa o arquivo."""
    for nome in ("JUDGE_BASE_URL", "JUDGE_API_KEY", "JUDGE_MODEL", _COMPAT_ESCOLHIDO):
        os.environ.pop(nome, None)

    dados = _ler_arquivo()
    if dados.pop("_compat", None) is not None:
        _escrever_arquivo(dados)

    return situacao_do_compat()


# ── O SLOT `foundry`: chave E recurso, porque uma sozinha nao liga nada ────
#
# O Foundry ja funcionava como juiz — `detect_backend` cai nele quando a chave
# esta no ambiente. O que faltava era ser CONFIGURAVEL: a lista de provedores
# desta API sai de `delphi.backends.PROVIDERS`, que tem tres entradas, e o
# Foundry nao e uma delas. A unica forma de ligar era `export` num shell e
# reiniciar o servidor, que e exatamente a regra que este modulo abandonou.
#
# Ele nao cabe em `guardar(provedor, chave)` porque precisa de DOIS valores. Sem
# o segundo, o SDK levanta na primeira chamada falando de variavel de ambiente
# para quem acabou de preencher um formulario.

_FOUNDRY_KEY = "ANTHROPIC_FOUNDRY_API_KEY"
_FOUNDRY_RECURSO = "ANTHROPIC_FOUNDRY_RESOURCE"
_FOUNDRY_BASE_URL = "ANTHROPIC_FOUNDRY_BASE_URL"


@dataclass(frozen=True)
class SituacaoDoFoundry:
    """O slot do Foundry. Nunca o valor da chave."""

    configured: bool
    #: O nome do recurso, quando foi assim que se configurou.
    resource: str | None
    #: A URL completa, quando foi assim. Um dos dois, nunca os dois.
    base_url: str | None
    source: str | None


def guardar_foundry(chave: str, *, recurso: str, persistir: bool = True) -> None:
    """Liga o Claude via Microsoft Foundry.

    `recurso` aceita o NOME do recurso ou a URL completa — o backend ja lia as
    duas variaveis, e exigir o nome de quem tem a URL faria a pessoa desmontar um
    endereco para a plataforma remontar.

    Grava UM dos dois, nunca os dois: com `RESOURCE` e `BASE_URL` presentes ao
    mesmo tempo, qual vale depende da ordem de leitura do SDK, e isso nao pode
    ser decidido por acidente.
    """
    chave = chave.strip()
    recurso = recurso.strip()

    if not chave:
        raise ValueError("a chave esta vazia")
    if not recurso:
        # Recusar ANTES de gravar a chave. Gravar so a chave e o pior dos dois
        # estados: `detect_backend` passa a ESCOLHER o Foundry, e a falhar.
        raise ValueError(
            "Falta o recurso do Foundry: o nome do recurso da Azure AI ou a URL "
            "completa do endpoint. So a chave nao liga nada."
        )

    os.environ[_FOUNDRY_KEY] = chave
    e_url = recurso.startswith("http://") or recurso.startswith("https://")
    if e_url:
        os.environ[_FOUNDRY_BASE_URL] = recurso
        os.environ.pop(_FOUNDRY_RECURSO, None)
    else:
        os.environ[_FOUNDRY_RECURSO] = recurso
        os.environ.pop(_FOUNDRY_BASE_URL, None)

    if persistir:
        dados = _ler_arquivo()
        dados["_foundry"] = json.dumps({"key": chave, "resource": recurso})
        _escrever_arquivo(dados)


def situacao_do_foundry() -> SituacaoDoFoundry:
    """O que a tela pode saber. **Nunca** a chave."""
    chave = os.environ.get(_FOUNDRY_KEY)
    recurso = os.environ.get(_FOUNDRY_RECURSO)
    base = os.environ.get(_FOUNDRY_BASE_URL)

    if not chave:
        origem = None
    else:
        salvo = _ler_arquivo().get("_foundry")
        do_arquivo = None
        if salvo:
            try:
                do_arquivo = json.loads(salvo).get("key")
            except json.JSONDecodeError:
                do_arquivo = None
        origem = "file" if do_arquivo == chave else "shell"

    return SituacaoDoFoundry(
        # `configured` exige os DOIS: so a chave nao liga nada, e dizer
        # "configurado" para meia configuracao e o mesmo que mentir.
        configured=bool(chave and (recurso or base)),
        resource=recurso,
        base_url=base,
        source=origem,
    )


def apagar_foundry() -> SituacaoDoFoundry:
    """Desliga as duas variaveis e limpa o arquivo."""
    for nome in (_FOUNDRY_KEY, _FOUNDRY_RECURSO, _FOUNDRY_BASE_URL):
        os.environ.pop(nome, None)

    dados = _ler_arquivo()
    if dados.pop("_foundry", None) is not None:
        _escrever_arquivo(dados)

    return situacao_do_foundry()
