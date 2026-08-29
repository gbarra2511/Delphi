"""O catalogo de midias como SNAPSHOT em memoria.

## Por que snapshot, e nao leitura ao vivo

O plano de 26/08 faria os mocks lerem o catalogo direto do banco. Isso exigiria
tornar `tools/mocks.py` e o executor do `ToolRegistry` assincronos — territorio
do ciclo de vida de ferramentas, que esta fora de escopo do MVP.

O snapshot e menor **e** mais correto para o proposito: uma rodada fixa UMA visao
do catalogo em vez de ler um que muda no meio da medicao. Se alguem subir uma foto
nova durante uma bateria, a rodada continua medindo contra o catalogo com que
comecou — e o manifesto pode registrar exatamente quais digests eram.

Ler ao vivo tornaria a rodada irreproduzivel por construcao, o que contradiz a
unica coisa que o Delphi existe para garantir.
"""

from __future__ import annotations

__all__ = ["CatalogoEmMemoria"]


class CatalogoEmMemoria:
    """Um `Catalogo` sincrono sobre um dicionario ja carregado.

    Serve as duas fontes: o `tools.json` de hoje e o store. Quem constroi decide
    de onde vem; os mocks nao sabem a diferenca, e e o ponto.
    """

    def __init__(self, por_imovel: dict[str, list[dict]] | None = None) -> None:
        # Ordena na CONSTRUCAO e nao na leitura: `midias()` e chamado no caminho
        # da geracao, uma vez por chamada de ferramenta, e ordenar ali pagaria o
        # custo a cada turno de uma bateria inteira.
        self._por_imovel = {
            imovel: sorted(itens, key=lambda m: m["ordem"])
            for imovel, itens in (por_imovel or {}).items()
        }

    def midias(self, property_id: str) -> list[dict]:
        """Lista vazia para imovel sem midia, nunca excecao.

        Imovel sem foto e caso normal do dataset, e levantar aqui faria o mock
        estourar no meio de uma geracao — o modelo receberia erro em vez de a
        ferramenta responder "nao ha midias".
        """
        return list(self._por_imovel.get(property_id, ()))

    @property
    def imoveis(self) -> list[str]:
        return sorted(self._por_imovel)

    def digests(self) -> list[str]:
        """Todo digest que este snapshot referencia, ordenado e sem repeticao.

        E o que o manifesto da rodada registra: os ativos que aquela medicao
        podia ter mostrado.
        """
        achados = {
            midia["asset_sha"]
            for itens in self._por_imovel.values()
            for midia in itens
            if midia.get("asset_sha")
        }
        return sorted(achados)
