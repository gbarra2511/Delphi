"""Rodar o estudo pela interface — um LANCADOR, nao um segundo pipeline.

## A premissa que caiu, e a que ficou

A fronteira era "`generate/judge/analyze` vivem no CLI, porque a impressao
digital dos GGUF so existe onde o comando roda". Metade dela caiu: o servidor E a
maquina da pessoa, entao a impressao digital acontece no mesmo lugar de qualquer
forma, e obrigar a copiar comando para um terminal era pedir trabalho manual sem
ganho.

O que **nao** mudou: o CLI continua sendo a UNICA implementacao do pipeline. Esta
rota monta o comando e repassa a saida. Reimplementar `generate` dentro do
servidor daria dois produtores para o mesmo artefato, com dois tratamentos de
erro, e o que divergisse seria justamente o que ninguem roda.

## O comando tem UM dono, e e aqui

`panorama.ts` cravava `delphi generate --profile profiles/delphi --quick` na
tela. Quem tem `profiles/meu-estudo` recebia instrucao para rodar um perfil que
nao existe no disco dele, e descobria no terminal depois de copiar e colar. O
plano abaixo sai do perfil REAL, e a tela passa a exibi-lo em vez de adivinhar.

## O perfil vem por NOME, e e resolvido contra o disco

Esta e a superficie mais perigosa da plataforma: uma rota HTTP que dispara
processo. Rodar em localhost ajuda e nao basta — qualquer pagina aberta no
navegador consegue fazer um POST para localhost.

Entao: o nome e procurado entre os diretorios que existem, e nada dele e
interpolado em caminho ou linha de comando. Nome com `..`, com barra ou com
metacaractere simplesmente nao casa com nenhum perfil e morre no 404, antes de
existir qualquer `argv`. E o `argv` e sempre uma LISTA — nunca uma string de
shell, porque `shell=True` transformaria qualquer argumento em codigo. Ha teste
que le o fonte procurando `shell=True`, `os.system` e `os.popen`: a ausencia e o
que importa, e uma porta que nenhum teste de comportamento exercita continua
sendo uma porta.

## Um estudo por vez

Dois `generate` sobre o mesmo perfil escrevem no mesmo diretorio de run. O
segundo sobrescreveria arquivos do primeiro no meio da escrita, e o artefato
resultante seria uma mistura sem nada indicando isso. A segunda chamada recebe
409 com o motivo.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

#: O que cada passo consome. A tela pede autorizacao por natureza de custo, e
#: nao um "ok" generico para tres coisas diferentes.
#:
#: - `gpu`: minutos de placa, sem dinheiro envolvido.
#: - `money`: chamada paga a provedor.
#: - `none`: so le o artefato do disco.
CUSTOS = {"generate": "gpu", "judge": "money", "analyze": "none"}


@dataclass(frozen=True)
class Passo:
    name: str
    argv: list[str]
    cost: str

    def to_dict(self) -> dict:
        return {"name": self.name, "argv": list(self.argv), "cost": self.cost}


class UmPorVez:
    """A guarda de "um estudo por vez", com nome proprio para poder ser testada.

    Ela existe separada por uma razao pratica: o `TestClient` do Starlette **nao
    faz streaming de verdade** — o `ASGITransport` roda a aplicacao inteira antes
    de devolver a resposta. Um teste que abrisse dois POST concorrentes por ali
    estaria medindo o cliente, e nao o servidor: o primeiro stream ja terminou
    quando o segundo comeca, e o 409 nunca aconteceria.

    Com a guarda nomeada, o teste a segura na mao e faz UM pedido, que e a
    pergunta de verdade — "com um estudo em andamento, o proximo e recusado?".
    """

    def __init__(self) -> None:
        self._tranca = threading.Lock()

    def tentar_entrar(self) -> bool:
        return self._tranca.acquire(blocking=False)

    def sair(self) -> None:
        if self._tranca.locked():
            self._tranca.release()

    @property
    def em_andamento(self) -> bool:
        return self._tranca.locked()


class PedidoDeEstudo(BaseModel):
    #: NOME do perfil, nunca caminho. Ver a nota do modulo.
    profile: str | None = Field(default=None, max_length=120)
    quick: bool = False
    #: Ultima etapa a rodar. `None` roda as tres.
    #:
    #: Existe porque o botao "rodar os tres" ficava habilitado com o `judge`
    #: BLOQUEADO — sem credencial de jurado, a sequencia gerava por horas e
    #: falhava no segundo passo. O tempo de GPU ia embora por um impedimento que
    #: a plataforma conhecia antes de comecar.
    #:
    #: Com isto a tela oferece "rodar so o generate" em vez de barrar: gerar nao
    #: precisa de chave nenhuma, e a pessoa pode resolver a credencial enquanto a
    #: GPU trabalha. Entregar o que DA para entregar e melhor que recusar.
    until: str | None = Field(default=None, max_length=20)
    #: A interface oferece um caminho exploratorio explicito para ensaios e
    #: demonstracoes. O default continua estrito para clientes antigos: sem
    #: esta escolha, os dois portoes metodologicos do CLI permanecem de pe.
    exploratory: bool = False


def _perfis_disponiveis(raiz: Path) -> list[str]:
    if not raiz.is_dir():
        return []
    return sorted(
        p.name for p in raiz.iterdir() if p.is_dir() and (p / "profile.yaml").is_file()
    )


def _resolver(
    raiz: Path, nome: str | None, *, exigir: bool = True
) -> tuple[str | None, Path | None]:
    """O perfil pedido, ou o unico que existe. Levanta 404 com a lista.

    A resolucao e por CASAMENTO EXATO contra os nomes do disco. Nao ha
    `raiz / nome` em lugar nenhum deste modulo: e o que torna travessia de
    diretorio impossivel por construcao, e nao por validacao — validacao esquece
    um caso, casamento exato nao tem caso para esquecer.
    """
    disponiveis = _perfis_disponiveis(raiz)

    # LER TOLERA AMBIGUIDADE; AGIR EXIGE A ESCOLHA. `exigir=False` e a leitura.
    #
    # Isto respondia 503 (sem perfil) e 422 (varios perfis) nos dois casos, e
    # confundia "nao consigo adivinhar" com "voce pediu algo invalido". Nenhum
    # dos dois e erro de quem pediu: diretorio vazio e o primeiro estado de todo
    # mundo, e ter dois estudos e normal.
    #
    # E o custo nao era teorico: a tela faz `if (plano.status !== "ready") return
    # null`, entao o botao de rodar DESAPARECIA sem explicacao — inclusive para
    # quem ainda nao configurou nada, que e quem mais precisa de instrucao.
    if not disponiveis:
        if not exigir:
            return None, None
        raise HTTPException(
            503,
            f"Nenhum perfil de estudo em {raiz}. Um perfil e o diretorio com "
            "`profile.yaml`, a bateria e a rubrica.",
        )

    if nome is None:
        # Sem pedido explicito: se ha um so, ele e obvio. Com varios, escolher
        # por ordem alfabetica seria adivinhar qual estudo a pessoa quer rodar —
        # e o proximo passo gasta minutos de GPU.
        if len(disponiveis) == 1:
            escolhido = disponiveis[0]
        elif not exigir:
            return None, None
        else:
            raise HTTPException(
                422,
                "Ha mais de um perfil; diga qual: " + ", ".join(disponiveis),
            )
    elif nome in disponiveis:
        escolhido = nome
    else:
        raise HTTPException(
            404,
            f"Perfil {nome!r} nao existe. Os que existem: "
            + ", ".join(disponiveis),
        )

    # O caminho sai da ITERACAO do disco, e nao de concatenacao com a entrada.
    caminho = next(p for p in Path(raiz).iterdir() if p.name == escolhido)
    return escolhido, caminho


def plano_do_estudo(
    caminho: Path, quick: bool, *, exploratory: bool = False
) -> list[Passo]:
    """Os tres passos, com o comando exato de cada um.

    `--run` de `judge` e `analyze` fica como `<run-id>` porque o id so existe
    depois de `generate` rodar; a execucao substitui pelo run recem-criado. A
    tela mostra o placeholder de proposito: inventar um id daria a impressao de
    que ele ja existe.
    """
    gerar = ["delphi", "generate", "--profile", str(caminho)]
    if quick:
        gerar.append("--quick")
    if exploratory:
        gerar.append("--allow-uncontaminated")

    analisar = ["delphi", "analyze", "--run", "<run-id>"]
    if exploratory:
        analisar.append("--exploratory")

    return [
        Passo("generate", gerar, CUSTOS["generate"]),
        Passo(
            "judge",
            ["delphi", "judge", "--run", "<run-id>", "--profile", str(caminho)],
            CUSTOS["judge"],
        ),
        Passo("analyze", analisar, CUSTOS["analyze"]),
    ]


#: Variaveis cujo VALOR nunca pode aparecer no log repassado a tela.
#:
#: O `judge` recebe a chave pelo ambiente, e um passo que imprimisse a propria
#: configuracao poria a credencial no log — que a tela mostra e que a pessoa
#: manda numa captura de tela pedindo ajuda. A redacao e por VALOR e nao por
#: nome de variavel: o vazamento pode vir de qualquer linha, com qualquer
#: formato em volta.
_SEGREDOS = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_FOUNDRY_API_KEY",
    "OPENAI_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "JUDGE_API_KEY",
)


def redigir(linha: str) -> str:
    """Troca qualquer valor de credencial presente na linha por `[redigido]`.

    Curto de proposito: chaves curtas ou vazias nao entram, senao um valor de
    um caractere transformaria o log inteiro em `[redigido]`.
    """
    saida = linha
    for nome in _SEGREDOS:
        valor = os.environ.get(nome)
        if valor and len(valor) >= 8:
            saida = saida.replace(valor, "[redigido]")
    return saida


_RUN_ID = re.compile(r"\brun[_-]?id[:=\s]+([A-Za-z0-9._-]{4,})", re.IGNORECASE)


def run_id_da_linha(linha: str) -> str | None:
    """O `run_id` que o `generate` imprime, para os passos seguintes usarem.

    Ler a saida em vez de pedir `--run-id` na chamada e deliberado: quem gera o
    id e o CLI, e passar um id de fora criaria uma segunda convencao de nome que
    envelheceria em silencio.
    """
    achado = _RUN_ID.search(linha)
    return achado.group(1) if achado else None


def _executar(
    argv: list[str], ao_sair: Callable[[int], None] | None = None, cwd: Path | None = None
) -> Iterator[str]:
    """Roda o comando e rende cada linha. Sem shell — ver a nota do modulo."""
    proc = subprocess.Popen(  # noqa: S603 - argv e lista, montada aqui
        argv,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        # ENCODING EXPLICITO, e nao o padrao do sistema.
        #
        # `text=True` sem `encoding` usa `locale.getpreferredencoding()`: cp1252
        # no Windows. O CLI imprime UTF-8 — nomes de perfil, mensagens com acento,
        # os proprios avisos desta plataforma —, e o resultado la e mojibake no
        # log, ou um `UnicodeDecodeError` que derruba o stream SSE no MEIO da
        # rodada. Perder o log de um `generate` de dez minutos por causa de um
        # acento e o tipo de falha que nao se atribui a codificacao.
        #
        # `errors="replace"` porque log truncado e pior que log com um caractere
        # errado: o objetivo dele e contar o que aconteceu.
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        cwd=str(cwd) if cwd else None,
    )
    try:
        assert proc.stdout is not None
        for linha in proc.stdout:
            yield linha.rstrip("\n")
    finally:
        proc.stdout and proc.stdout.close()
        codigo = proc.wait()
        if ao_sair:
            ao_sair(codigo)


def create_study_router(
    profiles_dir: Path,
    executor: Callable[..., Iterator[str]] | None = None,
) -> APIRouter:
    """`executor` e injetavel para o teste nao disparar processo de verdade."""
    router = APIRouter(prefix="/api/study")
    rodar_comando = executor or _executar

    # Uma execucao por processo de servidor. Ver a nota do modulo.
    guarda = UmPorVez()
    router.guarda = guarda  # type: ignore[attr-defined]  # o teste a segura

    @router.get("/preflight")
    async def preflight(
        profile: str | None = Query(default=None, max_length=120),
        models: str = Query(default="models.yaml", max_length=200),
        exploratory: bool = Query(default=False),
    ) -> dict:
        """O que acontece se eu rodar este estudo agora.

        A MESMA resposta do `delphi doctor`, pela mesma funcao pura — a tela e o
        terminal nao podem discordar sobre se da para rodar. Duas implementacoes
        da mesma pergunta divergem, e a divergencia aparece no pior momento.

        Nunca levanta por ambiente ruim: 200 com a lista de problemas e a
        resposta certa, porque o primeiro uso desta rota e justamente com tudo
        por configurar. Levantar 503 deixaria a tela sem o que desenhar
        exatamente para quem mais precisa dela.
        """
        from delphi.battery import load_battery
        from delphi.profile import ProfileError, load_profile
        from delphi_app.config import load_config
        from delphi_app.prontidao import (
            avaliar,
            coletar_modelos_do_ollama,
            credenciais_configuradas,
        )

        nome, caminho = _resolver(Path(profiles_dir), profile, exigir=False)
        if caminho is None:
            return {"profile": None, "checks": [], "budget": None, "stages": {}}

        try:
            perfil = load_profile(caminho)
            casos = load_battery(perfil.battery_path)
        # Captura AMPLA de proposito, e este e o unico lugar do modulo onde ela
        # se justifica. Um perfil malformado atravessa `load_profile` como
        # `TypeError` cru — `jurors: [anthropic]` em vez de uma lista de mapas ja
        # produziu exatamente isso. Um diagnostico que responde 500 quando o
        # ambiente esta ruim e pior que inutil: ele falha justamente no caso que
        # existe para explicar, e a tela volta a nao ter o que desenhar.
        except Exception as exc:  # noqa: BLE001 — vira linha do relatorio
            return {
                "profile": nome,
                "checks": [
                    {
                        "code": "perfil-ilegivel",
                        "severity": "impede",
                        "title": f"O perfil nao carregou: {exc}",
                        "action": "Confira profile.yaml, rubrica.yaml e bateria.json",
                        "stage": "generate",
                    }
                ],
                "budget": None,
                "stages": {},
            }

        try:
            config = load_config(Path(models))
            modelos = config.models
        except (FileNotFoundError, ValueError):
            # `models.yaml` ausente e o estado inicial de quem acabou de clonar,
            # e nao um erro: sem ele nao ha o que checar sobre modelo, e o resto
            # do relatorio continua util.
            modelos = []

        p = avaliar(
            perfil=perfil,
            casos=len(casos),
            modelos=modelos,
            modelos_no_ollama=await coletar_modelos_do_ollama(),
            credenciais=credenciais_configuradas(),
            tem_training_ids=exploratory,
            tem_preregistro=exploratory,
        )

        return {
            "profile": nome,
            "checks": [
                {
                    "code": c.codigo,
                    "severity": c.gravidade,
                    # `title` e `action` sao a frase pronta em ingles, e existem
                    # para quem NAO tem dicionario. A tela usa `code` + `data` e
                    # monta a frase no idioma dela — mandar prosa fazia o painel
                    # aparecer em ingles no meio de uma interface em portugues.
                    "title": c.titulo,
                    "action": c.acao,
                    "stage": c.etapa,
                    "data": c.dados,
                }
                for c in p.checagens
            ],
            "budget": {
                "cases": p.orcamento.casos,
                "generations": p.orcamento.geracoes,
                "judge_calls": p.orcamento.chamadas_de_juiz,
                "pairs_to_label": p.orcamento.pares_para_anotar,
            },
            "stages": {
                etapa: {
                    "ready": p.pode_rodar(etapa),
                    "decisions": [c.codigo for c in p.decisoes_de(etapa)],
                }
                for etapa in ("generate", "judge", "analyze")
            },
        }

    @router.get("/plan")
    def plano(
        profile: str | None = Query(default=None, max_length=120),
        exploratory: bool = Query(default=False),
    ) -> dict:
        """O comando exato que rodaria, e o que cada passo custa."""
        nome, caminho = _resolver(Path(profiles_dir), profile, exigir=False)
        return {
            "profile": nome,
            "path": str(caminho) if caminho else None,
            "available": _perfis_disponiveis(Path(profiles_dir)),
            # Sem perfil resolvido nao ha comando para mostrar. Lista vazia e nao
            # um passo com placeholder: um comando incompleto na tela convida a
            # copiar e colar algo que nao roda.
            "steps": (
                [
                    p.to_dict()
                    for p in plano_do_estudo(
                        caminho, quick=False, exploratory=exploratory
                    )
                ]
                if caminho
                else []
            ),
        }

    @router.post("/run")
    def rodar(pedido: PedidoDeEstudo) -> StreamingResponse:
        nome, caminho = _resolver(Path(profiles_dir), pedido.profile)

        if not guarda.tentar_entrar():
            raise HTTPException(
                409,
                "Ja ha um estudo em andamento. Dois `generate` sobre o mesmo "
                "perfil escrevem no mesmo diretorio de run, e o artefato sairia "
                "misturado sem nada indicando isso.",
            )

        passos = plano_do_estudo(
            caminho, quick=pedido.quick, exploratory=pedido.exploratory
        )

        if pedido.until:
            nomes = [p.name for p in passos]
            if pedido.until not in nomes:
                raise HTTPException(
                    422,
                    f"Unknown stage {pedido.until!r}. The study has: "
                    + ", ".join(nomes),
                )
            # Corta DEPOIS da etapa pedida, e nao antes: `until="generate"`
            # significa "rode ate o generate, inclusive".
            passos = passos[: nomes.index(pedido.until) + 1]

        def stream():
            try:
                yield _sse(
                    {
                        "type": "plan",
                        "profile": nome,
                        "steps": [p.to_dict() for p in passos],
                    }
                )

                run_id: str | None = None
                falhou: str | None = None

                for passo in passos:
                    # O `<run-id>` e substituido pelo run que o `generate`
                    # acabou de criar. Se ele nao apareceu na saida, os passos
                    # seguintes nao tem o que julgar — e seguir em frente daria
                    # tres erros para um problema.
                    argv = [
                        run_id if a == "<run-id>" and run_id else a for a in passo.argv
                    ]
                    if "<run-id>" in argv:
                        falhou = passo.name
                        yield _sse(
                            {
                                "type": "line",
                                "step": passo.name,
                                "text": (
                                    "Nao encontrei o run_id na saida do generate; "
                                    "sem ele nao ha run para julgar."
                                ),
                            }
                        )
                        break

                    yield _sse(
                        {"type": "step", "name": passo.name, "argv": argv, "cost": passo.cost}
                    )

                    codigo = {"valor": 0}
                    for linha in rodar_comando(
                        argv, ao_sair=lambda c: codigo.update(valor=c)
                    ):
                        limpa = redigir(linha)
                        if run_id is None:
                            achado = run_id_da_linha(limpa)
                            if achado:
                                run_id = achado
                        yield _sse(
                            {"type": "line", "step": passo.name, "text": limpa}
                        )

                    if codigo["valor"] != 0:
                        falhou = passo.name
                        break

                yield _sse(
                    {
                        "type": "done",
                        "ok": falhou is None,
                        "failed_step": falhou,
                        "run_id": run_id,
                    }
                )
            finally:
                guarda.sair()

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return router


def _sse(evento: dict) -> str:
    return f"data: {json.dumps(evento, ensure_ascii=False)}\n\n"
