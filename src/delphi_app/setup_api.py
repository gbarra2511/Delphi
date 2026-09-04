"""Rotas da tela de Configuracao — o passo zero.

Este e o unico router que ESCREVE fora de `runs/`: ele grava `models.yaml`. A
excecao e deliberada e limitada a um arquivo, que aponta para caminhos da
maquina local e ja esta no `.gitignore`. Nao ha aqui nada que dispare geracao,
julgamento ou analise — esses continuam na CLI, porque e la que a proveniencia
existe.

O que este modulo NAO faz, e por que:

- **Nao navega no sistema de arquivos.** Um endpoint que lista diretorios
  arbitrarios e uma porta aberta para ler o disco inteiro, e a plataforma nao
  precisa disso: o caminho do `.gguf` e digitado ou colado, e a validacao le o
  header daquele arquivo especifico.
- **Nao apaga modelo do Ollama.** Destruir dado de fora do proprio artefato nao
  cabe numa tela de configuracao.
"""

from __future__ import annotations

import json
from contextlib import aclosing
from pathlib import Path
from typing import Callable

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from delphi.battery import load_battery
from delphi.profile import load_profile
from delphi_app.setup import (
    SUGESTOES,
    Slot,
    compare_slots,
    inspect_gguf,
    list_local_models,
    pull_model,
    save_models_yaml,
)


class SlotIn(BaseModel):
    key: str = Field(min_length=1, max_length=16)
    label: str = Field(min_length=1, max_length=120)
    ollama_name: str = Field(min_length=1, max_length=200)
    gguf_path: str = Field(min_length=1)


class SalvarModelos(BaseModel):
    slots: list[SlotIn] = Field(min_length=1)


class InspecionarPedido(BaseModel):
    path: str = Field(min_length=1)


class BaixarPedido(BaseModel):
    name: str = Field(min_length=1, max_length=200)


def create_profiles_router(profiles_dir: Path) -> APIRouter:
    """Os perfis de estudo disponiveis no disco.

    Somente leitura, e so o que a tela precisa para MONTAR o comando: nome,
    quantos casos, quantos jurados. O conteudo dos casos nao sai — um perfil de
    estudo real carrega texto derivado do dataset, e a mesma regra do `data/`
    do run vale aqui.
    """
    router = APIRouter(prefix="/api/profiles")

    @router.get("")
    def listar() -> list[dict]:
        raiz = Path(profiles_dir)
        if not raiz.is_dir():
            return []

        saida = []
        for caminho in sorted(p for p in raiz.iterdir() if p.is_dir()):
            if not (caminho / "profile.yaml").is_file():
                continue
            try:
                perfil = load_profile(caminho)
            except Exception:  # noqa: BLE001 — perfil quebrado nao derruba a lista
                saida.append(
                    {
                        "name": caminho.name,
                        "path": str(caminho),
                        "ok": False,
                        "cases": 0,
                        "jurors": 0,
                        "models": [],
                        "swap": None,
                    }
                )
                continue

            try:
                casos = len(load_battery(perfil.battery_path))
            except Exception:  # noqa: BLE001
                casos = 0

            saida.append(
                {
                    "name": perfil.name,
                    "path": str(caminho),
                    "ok": True,
                    "cases": casos,
                    "jurors": len(perfil.jurors),
                    "models": list(perfil.model_keys),
                    "swap": perfil.swap,
                }
            )
        return saida

    return router


def create_setup_router(
    models_yaml: Path,
    runtime,
    on_models_saved: Callable[[list[Slot]], None] | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/setup")

    @router.get("/status")
    async def status() -> dict:
        """Onde a configuracao esta — e o que falta para ela ficar pronta.

        O Ollama e checado a cada chamada, e nao no boot: quem esta nesta tela
        acabou de rodar `ollama serve` no outro terminal, e um estado em cache
        diria que continua parado.
        """
        ollama_ok, ollama_erro = True, None
        try:
            await runtime.health_check()
        except Exception as exc:  # noqa: BLE001 — vira mensagem, nao stacktrace
            ollama_ok, ollama_erro = False, str(exc)

        configurados: list[dict] = []
        problemas: list[str] = []
        if models_yaml.exists():
            from delphi_app.config import load_config

            try:
                cfg = load_config(models_yaml)
                for m in cfg.models:
                    insp = inspect_gguf(m.gguf_path)
                    configurados.append(
                        {
                            "key": m.key,
                            "label": m.label,
                            "ollama_name": m.ollama_name,
                            "gguf_path": m.gguf_path,
                            "gguf_ok": insp.error is None,
                            "architecture": insp.architecture,
                            "quantization": insp.quantization,
                        }
                    )
                problemas = compare_slots(
                    [
                        Slot(m.key, m.label, m.ollama_name, m.gguf_path)
                        for m in cfg.models
                    ]
                )
            except (FileNotFoundError, ValueError) as exc:
                problemas = [str(exc)]

        arquivos_ok = bool(configurados) and all(m["gguf_ok"] for m in configurados)
        return {
            "ollama": {"available": ollama_ok, "error": ollama_erro},
            "models_yaml": str(models_yaml),
            "models_yaml_exists": models_yaml.exists(),
            "configured": configurados,
            "warnings": problemas,
            # Divergencia entre arquiteturas/templates e um alerta sobre o que
            # se pode CONCLUIR, nao uma falha de configuracao: Qwen x Phi ainda
            # e uma comparacao descritiva valida. Arquivo ausente ou corrompido
            # continua coberto por `arquivos_ok` e permanece bloqueante.
            "ready": ollama_ok and arquivos_ok,
        }

    @router.get("/ollama-models")
    async def modelos_locais() -> list[dict]:
        try:
            modelos = await list_local_models()
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(503, f"Could not list the Ollama models: {exc}") from exc
        return [m.to_dict() for m in modelos]

    @router.get("/suggestions")
    def sugestoes() -> list[dict]:
        """Sugestao, nunca restricao — qualquer nome do registry funciona."""
        return [
            {"name": s.name, "label": s.label, "size_hint": s.size_hint, "note": s.note}
            for s in SUGESTOES
        ]

    @router.post("/inspect")
    def inspecionar(pedido: InspecionarPedido) -> dict:
        """Le o header de um `.gguf` para a tela poder mostrar o que e.

        Antes de aceitar o arquivo, e nao depois: arquitetura e quantizacao
        divergentes mudam o escopo da conclusao. A comparacao descritiva ainda
        vale, mas nao pode ser apresentada como efeito isolado do treinamento.
        """
        return inspect_gguf(pedido.path).to_dict()

    @router.post("/pull")
    async def baixar(pedido: BaixarPedido) -> StreamingResponse:
        """Baixa um modelo do registry, transmitindo o progresso como SSE.

        Streaming e obrigatorio aqui: sao gigabytes, e uma requisicao que fica
        muda por dez minutos e indistinguivel de uma que travou.
        """

        async def stream():
            # O AbortController do navegador fecha esta resposta. O `aclosing`
            # garante que esse fechamento atravesse o proxy e encerre também a
            # conexão HTTP aberta com o Ollama, em vez de apenas esconder a
            # barra enquanto o modelo continua baixando em segundo plano.
            async with aclosing(pull_model(pedido.name)) as fluxo:
                async for evento in fluxo:
                    yield f"data: {json.dumps(evento, ensure_ascii=False)}\n\n"

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @router.put("/models")
    def salvar(pedido: SalvarModelos) -> dict:
        """Grava `models.yaml`. Valida os arquivos ANTES de escrever.

        Escrever primeiro e validar depois deixaria a plataforma num estado em
        que ela recusa subir e a tela que corrige e a mesma que quebrou.
        """
        chaves = [s.key for s in pedido.slots]
        if len(set(chaves)) != len(chaves):
            raise HTTPException(422, f"Repeated model keys: {chaves}")

        for s in pedido.slots:
            insp = inspect_gguf(s.gguf_path)
            if insp.error:
                raise HTTPException(422, f"Modelo '{s.key}': {insp.error}")

        slots = [Slot(s.key, s.label, s.ollama_name, s.gguf_path) for s in pedido.slots]
        avisos = compare_slots(slots)

        try:
            save_models_yaml(slots, models_yaml)
        except OSError as exc:
            raise HTTPException(500, f"Could not write {models_yaml}: {exc}") from exc

        # O servidor web mantem uma AppConfig em memoria para a Arena. Salvar
        # apenas o YAML fazia a tela confirmar B=Phi enquanto a conversa ainda
        # usava o modelo B antigo ate o proximo boot.
        if on_models_saved is not None:
            on_models_saved(slots)

        return {
            "ok": True,
            "models_yaml": str(models_yaml),
            "warnings": avisos,
            "restart_required": on_models_saved is None,
        }

    return router
