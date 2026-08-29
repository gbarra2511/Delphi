"""Os bytes, endereçados por conteudo. UMA implementacao, nos dois backends.

Endereçamento por conteudo **e** filesystem por natureza — e o argumento inteiro
de por que as imagens ficam fora do banco. Entao os bytes sao identicos nos dois
backends, e este modulo e compartilhado: `PgAssetStore` e `FsAssetStore` diferem
so em onde mora a linha de metadado.

Isso contem o custo dos dois backends onde ele mais doeria: a parte perigosa —
hash, dedupe, atomicidade, travessia de caminho — tem uma implementacao e um
teste, em vez de duas que divergem em silencio.

## Por que fora do banco

O requisito e reprodutibilidade: a rodada N tem de poder provar que mostrou a
mesma imagem que a rodada M. E o mesmo requisito que a impressao digital do GGUF
resolve, e a resposta e a mesma. `BYTEA` daria N copias da foto repetida,
`SELECT *` puxando megabytes por engano, `pg_dump` de gigabytes, e sair do
Postgres viraria migracao de dados. Aqui, **o digest nao depende de onde os bytes
estao** — trocar disco por S3 e trocar esta classe.
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

__all__ = ["ArmazemDeBytes", "DIGEST"]

#: Um digest e 64 hex minusculos. Validado ANTES de virar caminho: esta e uma
#: familia de operacoes que escreve, e `../` num "sha" escreveria fora da raiz.
DIGEST = re.compile(r"^[0-9a-f]{64}$")


class ArmazemDeBytes:
    """Os bytes em `<raiz>/sha256/ab/cd/<digest>`.

    Os dois primeiros pares de hex viram diretorio para nao por dezenas de
    milhares de arquivos num nivel so — o mesmo desenho que o Ollama usa para
    blobs de modelo.

    Sincrono, e isso e escolha: e I/O de arquivo local limitado pelo teto de
    upload, na ordem de milissegundos, e nao uma ida a rede. O motivo que tornou
    async obrigatorio no caminho Postgres — bloquear o event loop durante
    streaming SSE — nao se aplica. Se o teto subir muito, a saida e
    `run_in_executor` no store, nao espalhar async pela aritmetica de caminho.
    """

    def __init__(self, raiz: Path) -> None:
        self._raiz = Path(raiz)

    @staticmethod
    def digest(dados: bytes) -> str:
        return hashlib.sha256(dados).hexdigest()

    def caminho(self, sha: str) -> Path:
        if not DIGEST.match(sha or ""):
            raise ValueError(
                f"Invalid digest: {sha!r}. Expected 64 lowercase hex characters."
            )
        return self._raiz / "sha256" / sha[:2] / sha[2:4] / sha

    def existe(self, sha: str) -> bool:
        return self.caminho(sha).is_file()

    def ler(self, sha: str) -> bytes:
        return self.caminho(sha).read_bytes()

    def guardar(self, dados: bytes) -> str:
        """Grava e devolve o digest. Idempotente por construcao.

        A escrita e ATOMICA — temporario no mesmo diretorio, depois `os.replace`.
        Sem isso, um upload interrompido deixaria arquivo truncado sob um nome
        que AFIRMA ser o sha256 do conteudo completo. Um digest que mente e pior
        que um ausente: a rodada seguinte compararia 64 caracteres, veria
        igualdade, e teria mostrado bytes diferentes.
        """
        sha = self.digest(dados)
        destino = self.caminho(sha)
        if destino.is_file():
            # Mesmo conteudo, mesmo caminho. Reescrever seria trabalho puro, e
            # o dedupe e por construcao e nao por verificacao de tamanho.
            return sha

        destino.parent.mkdir(parents=True, exist_ok=True)
        # Temporario no MESMO diretorio: `os.replace` so e atomico dentro do
        # mesmo sistema de arquivos, e `/tmp` costuma ser outro.
        temporario = destino.with_name(f".{sha}.tmp")
        try:
            with temporario.open("wb") as arquivo:
                arquivo.write(dados)
                arquivo.flush()
                os.fsync(arquivo.fileno())
            os.replace(temporario, destino)
        except BaseException:
            temporario.unlink(missing_ok=True)
            raise
        return sha

    def digests(self) -> list[str]:
        """Todo digest presente em disco, ordenado.

        Serve ao inventario e a colheita futura. Nao le os bytes.
        """
        pasta = self._raiz / "sha256"
        if not pasta.is_dir():
            return []
        return sorted(
            caminho.name
            for caminho in pasta.rglob("*")
            if caminho.is_file() and DIGEST.match(caminho.name)
        )
