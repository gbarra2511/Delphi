"""A recusa na entrada, identica nos dois backends.

Vive fora dos stores porque as duas implementacoes tem de recusar exatamente as
mesmas coisas. Duplicar isto seria a divergencia mais provavel do desenho de dois
backends: um aceitaria um GIF que o outro nega, e a suite de contrato acusaria
uma diferenca que ninguem escolheu.
"""

from __future__ import annotations

from delphi_app.store.assets.imagem import (
    TIPOS_ACEITOS,
    dimensoes,
    esta_completo,
    tipo_de_midia,
)
from delphi_app.store.assets.models import AtivoRejeitado

__all__ = ["inspecionar"]


def inspecionar(dados: bytes, *, teto: int) -> tuple[str, int, int]:
    """`(media_type, largura, altura)`, ou levanta `AtivoRejeitado`.

    A ordem das checagens importa: TAMANHO primeiro. Um arquivo de 500 MB nao
    deve ser decodificado para descobrirmos que era grande demais.
    """
    if not dados:
        raise AtivoRejeitado("Empty upload: there are no bytes to store.")

    if len(dados) > teto:
        raise AtivoRejeitado(
            f"Upload is {len(dados)} bytes, above the {teto} byte limit. "
            "Raise DELPHI_ASSET_MAX_BYTES if this is deliberate."
        )

    tipo = tipo_de_midia(dados)
    if tipo is None:
        aceitos = ", ".join(TIPOS_ACEITOS)
        raise AtivoRejeitado(
            f"Unsupported image format. Delphi accepts {aceitos}, decided by "
            "content and not by file name."
        )

    medida = dimensoes(dados)
    if medida is None:
        # Formato certo e cabecalho ilegivel: quase sempre arquivo truncado.
        # Gravar com dimensao nula deixaria a tela desenhando buraco.
        raise AtivoRejeitado(
            f"Could not read the dimensions of this {tipo}. The file is likely "
            "truncated."
        )

    if not esta_completo(dados):
        # Dimensao legivel NAO prova que ha imagem. Este e o caso do upload
        # cortado no meio da transferencia: cabecalho valido, `IDAT` ausente. Sem
        # esta checagem a linha entrava com largura e altura corretas e a tela
        # desenhava buraco — o mesmo sintoma que o `AST-005` evita quando a
        # dimensao e ilegivel.
        raise AtivoRejeitado(
            f"This {tipo} is incomplete: the end-of-image marker is missing. "
            "The upload was most likely cut short — try sending it again."
        )

    return tipo, medida[0], medida[1]
