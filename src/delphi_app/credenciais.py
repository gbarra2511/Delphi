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
    for provedor, chave in _ler_arquivo().items():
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
