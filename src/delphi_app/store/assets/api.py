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

from fastapi import APIRouter, HTTPException, Path, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from delphi_app.store.assets.conteudo import ArmazemDeBytes
from delphi_app.store.assets.diagnostico import avisos_do_catalogo
from delphi_app.store.assets.models import AtivoRejeitado
from delphi_app.store.cursor import montar as montar_cursor
from delphi_app.tools.midias import linha_de_midia

__all__ = ["create_assets_router"]


class MidiaDoCatalogo(BaseModel):
    """O que se afirma ao catalogar: ESTE ativo e a ordem N do imovel X.

    Os tres campos sao obrigatorios porque as tres colunas sao `NOT NULL`, e por
    uma razao anterior a do schema: `tipo` e `categoria` sao o que o catalogo em
    TEXTO mostra ao modelo (`- T: {tipo}, O: {ordem}, C: {categoria};`).
    Um default aqui inventaria a metade da linha que o modelo le.
    """

    #: 'foto', 'planta', 'video'… E o `T` da linha do catalogo.
    tipo: str = Field(min_length=1)
    #: O `C` da linha. Prosa curta: "Fachada", "Planta Tipo".
    categoria: str = Field(min_length=1)
    #: O digest do ativo. 64 hex — validado aqui e DE NOVO no store, que e quem
    #: transforma digest em caminho e portanto quem nao pode confiar em ninguem.
    asset_sha: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")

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

    @router.get("/api/catalog")
    async def imoveis_catalogados() -> dict:
        """Quais imoveis TEM catalogo, e quantas midias cada um.

        Acrescentada para a visao de curadoria: sem ela a tela so conseguiria
        abrir um imovel cujo identificador a pessoa ja soubesse de cor — e quem
        cataloga as cegas hoje e exatamente quem nao sabe.

        Devolve a CONTAGEM junto porque ela custa zero (o snapshot ja esta em
        memoria) e responde a pergunta seguinte sem uma segunda ida ao servidor:
        um imovel com uma midia so quase sempre e catalogo pela metade.
        """
        snapshot = await store().catalogo()
        return {
            "properties": [
                {"property_id": imovel, "media": len(snapshot.midias(imovel))}
                for imovel in snapshot.imoveis
            ]
        }

    @router.get("/api/catalog/{property_id}")
    async def catalogo(property_id: str) -> dict:
        """As midias de um imovel, a LINHA que cada uma produz, e o que esta ruim.

        ## Por que `lines` e paralelo a `media`, e nao um campo dentro dela

        `media` e a linha GRAVADA — as quatro colunas de `property_media`, e nada
        mais. `lines[i]` e DERIVADO de `media[i]` pelo mesmo `linha_de_midia` que
        a ferramenta usa. Enfiar o derivado dentro do registro faria a tela (e o
        proximo leitor da rota) tratar como armazenado algo que e calculado, e o
        primeiro efeito seria alguem tentar PUTar `linha` de volta.

        ## Por que a linha vem do servidor, e nao e montada na tela

        Ela e o formato de fio: os modelos foram fine-tunados lendo
        `- T: {tipo}, O: {ordem}, C: {categoria};` byte a byte. Uma segunda
        interpolacao no TypeScript seria uma segunda definicao do formato, e o
        modo de falha de uma divergencia aqui e mudo — a tela mostraria uma linha
        e o modelo leria outra, que e pior do que a tela nao mostrar nada.
        """
        snapshot = await store().catalogo()
        midias = snapshot.midias(property_id)
        return {
            "property_id": property_id,
            "media": midias,
            "lines": [
                linha_de_midia(
                    tipo=m["tipo"], ordem=m["ordem"], categoria=m["categoria"]
                )
                for m in midias
            ],
            "warnings": avisos_do_catalogo(midias),
        }

    @router.put("/api/catalog/{property_id}/{ordem}")
    async def catalogar(
        body: MidiaDoCatalogo,
        property_id: str,
        # `ge=1` no proprio parametro: o `CHECK` do schema tambem impoe, mas la o
        # sintoma seria um erro de restricao do Postgres com o nome da constraint
        # dentro. Ordem 0 produziria `O: 0` no catalogo em texto, que os modelos
        # nunca viram — a recusa pertence a borda.
        ordem: int = Path(ge=1),
    ) -> dict:
        """Diz que um ativo E a ordem N de um imovel. Idempotente por (imovel, ordem).

        ## PUT, e nao POST

        O store faz `ON CONFLICT (property_id, ordem) DO UPDATE`: catalogar duas
        vezes a mesma posicao substitui, e nao acumula. Isso e um PUT — o par
        `(imovel, ordem)` e o recurso, e o corpo e o estado dele. Com POST, quem
        corrigisse um erro de digitacao criaria uma segunda linha e a tela
        mostraria duas fotos para a ordem 3.

        Trocar a foto de uma posicao e OPERACAO LEGITIMA, e e exatamente por isso
        que a trilha `answer_asset` guarda digest: as conversas de ontem
        continuam afirmando os bytes que mostraram.

        ## O ativo precisa existir AGORA, mas nao e foreign key

        A checagem abaixo e o unico momento em que a existencia dos bytes e
        exigida, e ela evita o erro de digitacao que so apareceria como imagem
        faltando numa conversa, semanas depois. Depois de gravado o vinculo e
        DIGEST solto, de proposito: uma trilha de auditoria que quebrasse quando
        alguem poda a tabela `asset` nao seria trilha de auditoria — e a bolha
        aguenta digest sem bytes justamente porque esse estado e possivel.
        """
        alvo = store()
        if await alvo.obter(body.asset_sha) is None:
            raise HTTPException(
                status_code=422,
                detail=(
                    "No asset with that digest is in the store. Upload the image "
                    "first — the catalogue points at bytes, not at a filename."
                ),
            )

        try:
            await alvo.registrar_midia(
                property_id,
                ordem=ordem,
                tipo=body.tipo,
                categoria=body.categoria,
                asset_sha=body.asset_sha,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        return {
            "property_id": property_id,
            "ordem": ordem,
            "tipo": body.tipo,
            "categoria": body.categoria,
            "asset_sha": body.asset_sha,
        }

    @router.delete("/api/catalog/{property_id}/{ordem}", status_code=204)
    async def descatalogar(property_id: str, ordem: int = Path(ge=1)) -> Response:
        """Tira a midia da posicao. Existe para que MOVER seja mover.

        Sem ela, corrigir a ordem de uma midia na tela de curadoria — dizer que a
        planta e a 3 e nao a 2 — so poderia ser um PUT na 3, e a linha na 2
        continuaria la apontando para os mesmos bytes. O imovel passaria a ter a
        mesma foto em duas posicoes, e a tela que existe para achar catalogo
        errado seria a que o produz.

        204 e nao 404 quando nao havia nada: apagar e idempotente, e o unico
        efeito de distinguir seria a tela mostrar erro para quem clicou duas vezes
        no que ja estava do jeito que ele queria.

        **Nao mexe no ativo.** Os bytes continuam no acervo e as conversas que
        mostraram aquela foto continuam afirmando o digest — e a razao inteira de
        `answer_asset` guardar digest em vez de chave estrangeira.
        """
        await store().remover_midia(property_id, ordem=ordem)
        return Response(status_code=204)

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
