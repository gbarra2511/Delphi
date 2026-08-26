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
PIPELINE = ("generate", "judge", "analyze", "label", "remote", "route")


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] in PIPELINE:
        from delphi_app.cli import main as cli_main

        return cli_main(sys.argv[1:])
    return serve()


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
                "\nOpen http://localhost:8000/start to fix it in the interface.\n",
                file=sys.stderr,
            )

    registry = ToolRegistry.load(ROOT / "tools.json")
    app = create_app(
        config,
        runtime,
        registry,
        ROOT / "scenarios" / "example.json",
        ROOT / "sessions",
        ROOT / "battery" / "example.json",
        ROOT / ".judge-cache.json",
        ROOT / "runs",
        config_path,
        ROOT / "profiles" / "delphi",
    )

    print("\nDelphi em http://localhost:8000\n")
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
