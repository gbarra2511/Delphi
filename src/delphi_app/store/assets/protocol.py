"""O contrato dos ativos, e o do catalogo de midias.

Duas implementacoes atendem `AssetStore` — Postgres e disco —, e a suite
parametrizada afirma cada propriedade uma vez e verifica duas.

O que este contrato deliberadamente NAO oferece: "quais respostas mostraram esta
imagem". A pergunta e respondivel em Postgres, com uma junção, e nao em disco sem
varrer todas as conversas. Expo-la aqui seria prometer o que um backend nao
cumpre — e a critica ao padrao repositorio e exatamente essa: a interface tem de
ser a intersecao honesta, ou os detalhes voltam a vazar para o chamador.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from delphi_app.store.assets.models import Ativo

__all__ = ["AssetStore", "Catalogo"]


class AssetStore(Protocol):
    async def guardar(
        self, dados: bytes, *, source: str | None = None, agora: str | None = None
    ) -> Ativo:
        """Valida, grava os bytes e a linha, e devolve o `Ativo`.

        Idempotente: o mesmo conteudo duas vezes produz um digest, um caminho e
        uma linha. O dedupe e por construcao.

        Levanta `AtivoRejeitado` para formato nao aceito, dimensao ilegivel ou
        tamanho acima do teto.
        """
        ...

    async def obter(self, sha: str) -> Ativo | None:
        """`None` e nao excecao: a rota traduz para 404."""
        ...

    async def listar(
        self, *, limite: int = 100, desde: str | None = None
    ) -> list[Ativo]:
        """Mais recentes primeiro, paginada por cursor sobre `created_at`."""
        ...

    async def ler(self, sha: str) -> bytes: ...

    def caminho(self, sha: str) -> Path:
        """Sincrono porque e aritmetica de caminho, sem I/O.

        Serve a rota que devolve o arquivo direto, sem passar os bytes pela
        memoria do processo.
        """
        ...


class Catalogo(Protocol):
    """Quais midias um imovel tem, e em que ordem.

    **Sincrono, e resolvido para um snapshot em memoria.** Os mocks de ferramenta
    em `tools/mocks.py` sao sincronos, e torna-los assincronos arrastaria o
    executor do `ToolRegistry` junto — territorio do ciclo de vida de
    ferramentas, que esta fora de escopo.

    O snapshot tambem e mais correto para o proposito: uma rodada fixa UMA visao
    do catalogo, em vez de ler um que muda no meio da medicao.
    """

    def midias(self, property_id: str) -> list[dict]:
        """Cada item traz `ordem`, `tipo`, `categoria` e `asset_sha`.

        O formato de fio que os mocks produzem a partir disto —
        `- T: {tipo}, O: {ordem}, C: {categoria};` — permanece byte a byte
        identico. Os modelos foram fine-tunados lendo esse formato; trocar a
        FONTE dos dados e permitido, trocar o formato mediria a capacidade deles
        de ler um formato novo em vez do efeito do augmentation.
        """
        ...
