"""Ponto de entrada.

`delphi` sozinho sobe o servidor da arena — o comportamento que ja existia.
`delphi generate|judge|analyze` roda o pipeline de avaliacao (ver `cli.py`).

O despacho fica aqui e nao no `cli.py` para que subir a interface continue
sendo o caminho de menor atrito: quem so quer conversar com os modelos nao
precisa saber que existe subcomando.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import uvicorn

from delphi_app.api import create_app
from delphi_app.bootstrap import check_environment
from delphi_app.config import AppConfig, load_config
from delphi_app.runtime.ollama import OllamaRuntime
from delphi_app.tools.registry import ToolRegistry

ROOT = Path(__file__).resolve().parent.parent.parent


#: Subcomandos do pipeline. Qualquer outro argumento cai no servidor.
#: `db` entra aqui porque `delphi db migrate` precisa rodar SEM subir o
#: servidor — em pipeline de deploy, migrar e passo separado.
#: `doctor` entra aqui pelo mesmo motivo que `db`: ele responde "o que acontece
#: se eu rodar isto agora", e subir um servidor para responder inverteria a
#: ordem — a pergunta e feita ANTES de a pessoa ter o ambiente de pe.
#: `export` entra porque escreve em stdout quando nao recebe `--out`, e e isso
#: que faz `delphi export ... > pares.jsonl` funcionar. Fora desta tupla o
#: subcomando cai no servidor: a pessoa pede pares de treino e ganha uvicorn
#: segurando o terminal, sem mensagem de erro nenhuma.
PIPELINE = (
    "generate",
    "judge",
    "analyze",
    "label",
    "remote",
    "route",
    "db",
    "doctor",
    "export",
)


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] in PIPELINE:
        from delphi_app.cli import main as cli_main

        return cli_main(sys.argv[1:])
    return serve()


PORTA_PADRAO = 8000


def _porta() -> int:
    """A porta do servidor, configuravel por `DELPHI_PORT`.

    Era cravada em 8000, e isso passou a doer quando o repositorio ganhou
    WORKTREES: dois agentes trabalhando em paralelo tem duas copias da arvore, e
    a segunda a subir morria com `address already in use` — erro de socket, longe
    de qualquer coisa que explique o que fazer.

    Nao ha descoberta automatica de porta livre de proposito. A URL do Delphi e
    colada em chat e documentada no README; um servidor que escolhe a porta
    sozinho produz um endereco diferente a cada subida, e ai o link nao vale.
    Quem quer duas instancias diz qual porta quer.
    """
    import os

    bruto = (os.environ.get("DELPHI_PORT") or "").strip()
    if not bruto:
        return PORTA_PADRAO
    try:
        porta = int(bruto)
    except ValueError:
        print(
            f"\nDELPHI_PORT must be an integer, got {bruto!r}. "
            f"Using {PORTA_PADRAO}.\n",
            file=sys.stderr,
        )
        return PORTA_PADRAO
    if not (1 <= porta <= 65535):
        print(
            f"\nDELPHI_PORT must be between 1 and 65535, got {porta}. "
            f"Using {PORTA_PADRAO}.\n",
            file=sys.stderr,
        )
        return PORTA_PADRAO
    return porta


def _perfil_ativo() -> Path:
    """Perfil usado por Arena/Juri/Roteamento durante esta subida.

    O Study escolhe o proprio perfil por rodada. As superficies ao vivo precisam
    de um contexto estavel, mas cravar ``profiles/delphi`` fazia uma demo Morada
    ser julgada silenciosamente com a rubrica da Aurora Fibra. A variavel aceita
    somente o NOME de um diretorio existente — nunca um caminho arbitrario.
    """
    import os

    raiz = ROOT / "profiles"
    configurado = os.environ.get("DELPHI_PROFILE")
    nome = (configurado or "delphi").strip()
    disponiveis = {
        p.name: p
        for p in raiz.iterdir()
        if p.is_dir() and (p / "profile.yaml").is_file()
    }
    if nome in disponiveis:
        return disponiveis[nome]

    raise SystemExit(
        f"DELPHI_PROFILE {nome!r} does not exist. Available profiles: "
        + ", ".join(sorted(disponiveis))
        + "."
    )


def _store_runtime():
    """O runtime do armazenamento. SEMPRE um objeto, nunca `None`.

    Configuracao invalida nao impede o servidor de subir — ela e reportada e o
    Delphi segue no backend em disco. Mas devolver `None` aqui era um defeito, e
    ele era exatamente a armadilha que o README registra sobre o servidor
    recusar subir: com `store_runtime=None` nao ha objeto para a tela de
    Armazenamento consertar, e ela responde "desabilitado" para a pessoa que
    veio justamente arrumar a URL errada. A ferramenta exigiria o problema
    resolvido para poder ajudar a resolve-lo.

    Configuracao ruim cai no modo disco, que funciona, e a tela conserta.
    """
    import os

    from delphi_app.store import api as store_api
    from delphi_app.store.runtime import StoreRuntime
    from delphi_app.store.settings import ConfiguracaoInvalida, StoreSettings

    # A URL que a pessoa salvou pela tela tem de voltar no boot. Isto roda ANTES
    # de ler o ambiente, e nao depois: `create_app` so chama
    # `credenciais.carregar_do_disco()` mais tarde, e ai o runtime ja teria sido
    # construido sem a URL.
    store_api.carregar_url_do_disco()

    try:
        return StoreRuntime(StoreSettings.from_env(dict(os.environ)))
    except ConfiguracaoInvalida as exc:
        print(f"\n{exc}\n", file=sys.stderr)
        # Sem a URL invalida, e nao sem armazenamento.
        return StoreRuntime(StoreSettings())


def serve() -> int:
    """Sobe o servidor — inclusive quando o ambiente NAO esta pronto.

    Antes, faltar `models.yaml` ou o Ollama estar parado era saida com codigo 1.
    Isso deixava a plataforma num impasse: a tela que ensina a configurar so
    existe dentro do servidor, e o servidor se recusava a subir justamente para
    quem ainda nao configurou. A unica saida era editar YAML a mao — ou seja, a
    ferramenta exigia que o problema ja estivesse resolvido para poder ajudar a
    resolve-lo.

    Agora o modo incompleto e um estado legitimo: o servidor sobe, a interface
    manda para a Configuracao, e o que depende de modelo fica indisponivel ate
    haver modelo. O diagnostico continua saindo no terminal para quem prefere a
    linha de comando.
    """
    config_path = ROOT / "models.yaml"
    runtime = OllamaRuntime()

    try:
        config = load_config(config_path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"\n{exc}\n", file=sys.stderr)
        # `AppConfig()` vazio e valido: nenhum modelo declarado. As rotas que
        # dependem de modelo respondem em branco, e a tela usa isso para saber
        # que precisa comecar pela Configuracao.
        config = AppConfig()
    else:
        report = asyncio.run(check_environment(config, runtime))
        print(report.summary())
        if not report.ready:
            print(
                f"\nOpen http://localhost:{_porta()}/start to fix it in the "
                "interface.\n",
                file=sys.stderr,
            )

    porta = _porta()

    registry = ToolRegistry.load(ROOT / "tools.json")

    # `serve()` le o ambiente e injeta; `create_app` nao le ambiente nem abre
    # conexao na construcao sincrona. O pool abre no `lifespan`, e uma URL
    # invalida vira estado publicado em vez de impedir o servidor de subir —
    # pela mesma razao que faltar `models.yaml` deixou de ser saida com erro.
    store_runtime = _store_runtime()

    app = create_app(
        config,
        runtime,
        registry,
        ROOT / "scenarios" / "example.json",
        # `battery_path` e `judge_cache_path` sairam junto com o Bench: a bateria
        # e o cache de julgamento pertencem ao pipeline de verdade
        # (`delphi generate/judge`), que le do PERFIL e nao da aplicacao web.
        #
        # Nomeados de agora em diante. Eram seis caminhos posicionais em fila, e
        # a fila cobrou: a fixture de `test_api_edges` passava um argumento a
        # mais e TODOS os caminhos depois dele ficaram deslocados por uma
        # posicao — `runs_dir` apontava para um arquivo de cache e `annotators`
        # recebia um `Path`. Nada falhou, porque nenhum daqueles testes toca os
        # caminhos que sairam trocados.
        runs_dir=ROOT / "runs",
        models_yaml=config_path,
        profile_path=_perfil_ativo(),
        store_runtime=store_runtime,
        tools_path=ROOT / "tools.json",
    )

    print(f"\nDelphi em http://localhost:{porta}\n")
    uvicorn.run(app, host="127.0.0.1", port=porta, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
