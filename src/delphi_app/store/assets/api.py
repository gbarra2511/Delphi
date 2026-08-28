"""As rotas de ativo, incluindo a unica da aplicacao onde `immutable` e verdade.

## Por que o upload recebe o corpo CRU e nao multipart

`UploadFile` do FastAPI exige `python-multipart`, e a spec limita o projeto a uma
dependencia nova — que ja foi gasta no Psycopg. Corpo cru resolve sem custo, e
aqui ele e ate melhor: o tipo e decidido pelo CONTEUDO (`AST-004`), entao o nome
de arquivo e o `Content-Type` que o multipart carregaria nunca foram confiaveis.
No navegador, `fetch(url, {method: "POST", body: file})` envia os bytes crus.

O nome original, quando interessa, vem por `?source=` — e rastro, nao chave.

## O teto e imposto ENQUANTO le, nao depois

`await request.body()` bufferizaria o corpo inteiro antes de qualquer checagem, e
um POST de 2 GB derrubaria o processo por memoria antes de a validacao rodar.
O laco abaixo acumula no maximo `teto + 1` bytes e para — a resposta e 413 sem
nunca ter tido o arquivo em memoria.

`Content-Length` e checado antes como atalho, mas nao e confiado: ele vem do
cliente, e um cliente hostil mente.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse

from delphi_app.store.assets.conteudo import ArmazemDeBytes
from delphi_app.store.assets.models import AtivoRejeitado
from delphi_app.store.cursor import montar as montar_cursor

__all__ = ["create_assets_router"]

LIMITE_MAXIMO = 200

#: Um ano. Correto porque o conteudo sob um digest NAO PODE mudar por definicao —
#: e o unico lugar da aplicacao onde `immutable` nao e uma aposta.
CACHE = "public, max-age=31536000, immutable"


def create_assets_router(store_runtime) -> APIRouter:
    """`store_runtime` precisa de `.assets()`, `.status` e `.settings`."""
    router = APIRouter(tags=["assets"])

    def store():
        atual = store_runtime.assets() if store_runtime else None
        if atual is None:
            estado = store_runtime.status.state if store_runtime else "disabled"
            razao = store_runtime.status.reason if store_runtime else None
            raise HTTPException(
                status_code=503,
                detail={
                    "state": estado,
                    "reason": razao,
                    "hint": (
                        "Storage is unavailable. Check the Storage screen, or run "
                        "`delphi db status`."
                    ),
                },
            )
        return atual

    def _teto() -> int:
        return store_runtime.settings.asset_max_bytes

    def _como_dict(ativo) -> dict:
        return {
            "sha256": ativo.sha256,
            "media_type": ativo.media_type,
            "bytes": ativo.bytes,
            "width": ativo.width,
            "height": ativo.height,
            "created_at": ativo.created_at,
            "source": ativo.source,
        }

    async def _ler_corpo(request: Request, teto: int) -> bytes:
        declarado = request.headers.get("content-length")
        if declarado and declarado.isdigit() and int(declarado) > teto:
            # Atalho barato. Nao confiado — o laco abaixo impoe de verdade.
            raise HTTPException(
                status_code=413,
                detail=f"Upload declares {declarado} bytes, above the {teto} limit.",
            )

        pedacos: list[bytes] = []
        total = 0
        async for pedaco in request.stream():
            total += len(pedaco)
            if total > teto:
                raise HTTPException(
                    status_code=413,
                    detail=(
                        f"Upload exceeds the {teto} byte limit. Raise "
                        "DELPHI_ASSET_MAX_BYTES if this is deliberate."
                    ),
                )
            pedacos.append(pedaco)
        return b"".join(pedacos)

    @router.post("/api/assets")
    async def enviar(
        request: Request, response: Response, source: str | None = None
    ) -> dict:
        alvo = store()
        dados = await _ler_corpo(request, _teto())

        # Pergunta ANTES de gravar. Custa uma leitura indexada, e e o unico jeito
        # honesto de distinguir 201 de 200 — `guardar` e idempotente e devolve o
        # mesmo `Ativo` nos dois casos, por desenho.
        ja_existia = await alvo.obter(ArmazemDeBytes.digest(dados)) is not None

        try:
            ativo = await alvo.guardar(dados, source=source)
        except AtivoRejeitado as exc:
            # 422 e nao 400: o corpo chegou inteiro e bem formado, e o CONTEUDO e
            # que nao serve. A mensagem do store ja e acionavel.
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        # 200 quando o digest ja estava no acervo. A tela usa isso para dizer
        # "essa imagem ja existia" em vez de fingir um envio novo — que e
        # informacao util quando alguem arrasta a mesma pasta duas vezes.
        response.status_code = 200 if ja_existia else 201
        return _como_dict(ativo)

    @router.get("/api/assets")
    async def listar(
        limit: int = Query(default=100, ge=1, le=LIMITE_MAXIMO),
        since: str | None = None,
    ) -> dict:
        try:
            achados = await store().listar(limite=limit, desde=since)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        proximo = (
            montar_cursor(achados[-1].created_at, achados[-1].sha256)
            if len(achados) == limit
            else None
        )
        return {
            "assets": [_como_dict(a) for a in achados],
            "next_cursor": proximo,
        }

    @router.get("/api/assets/{sha}")
    async def obter(sha: str) -> dict:
        ativo = await store().obter(sha)
        if ativo is None:
            raise HTTPException(status_code=404, detail="Asset not found.")
        return _como_dict(ativo)

    @router.get("/api/assets/{sha}/bytes")
    async def bytes_do_ativo(sha: str, request: Request):
        alvo = store()
        ativo = await alvo.obter(sha)
        if ativo is None:
            raise HTTPException(status_code=404, detail="Asset not found.")

        # As aspas FAZEM PARTE do valor do ETag e voltam identicas no
        # `If-None-Match`. Omiti-las e o erro comum que faz o cache nunca casar.
        etag = f'"{sha}"'
        cabecalhos = {"ETag": etag, "Cache-Control": CACHE}

        if _casa_etag(request.headers.get("if-none-match"), sha):
            # 304 sem corpo. Aqui e quase decorativo — com `immutable` o
            # navegador nem revalida —, mas proxy e CDN revalidam, e a resposta
            # vazia e o que economiza a transferencia.
            return Response(status_code=304, headers=cabecalhos)

        caminho = alvo.caminho(sha)
        if not caminho.is_file():
            # Linha sem bytes: o unico estado inconsistente possivel, e ele vem da
            # ordem de escrita (bytes primeiro). Se acontecer, e porque alguem
            # apagou `assets/` sem apagar o banco — e 404 diz isso melhor que 500.
            raise HTTPException(
                status_code=404,
                detail=(
                    "Asset metadata exists but its bytes are missing from "
                    "DELPHI_ASSETS_DIR."
                ),
            )
        return FileResponse(
            caminho, media_type=ativo.media_type, headers=cabecalhos
        )

    @router.get("/api/catalog/{property_id}")
    async def catalogo(property_id: str) -> dict:
        snapshot = await store().catalogo()
        return {"property_id": property_id, "media": snapshot.midias(property_id)}

    return router


def _casa_etag(cabecalho: str | None, sha: str) -> bool:
    """`If-None-Match` pode trazer varios valores, e prefixo `W/`.

    Tolerar as duas formas e o que faz o 304 funcionar atras de proxy, que
    reescreve o cabecalho com mais liberdade que o navegador.
    """
    if not cabecalho:
        return False
    for bruto in cabecalho.split(","):
        valor = bruto.strip()
        if valor.startswith("W/"):
            valor = valor[2:]
        if valor.strip('"') == sha or valor == "*":
            return True
    return False
