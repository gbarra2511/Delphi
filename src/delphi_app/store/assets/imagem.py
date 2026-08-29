"""Tipo e dimensao a partir do cabecalho binario. Sem Pillow.

O repositorio ja le cabecalho binario a mao em `delphi/gguf.py`, pelo mesmo
motivo: uma dependencia de imagem inteira para ler oito bytes seria o custo
errado, e a spec limita o projeto a uma dependencia nova.

**JPEG e PNG cobrem foto de imovel, e o resto e recusado explicitamente.**
Aceitar um formato cuja dimensao nao sabemos ler produziria linha com `width`
nulo, e a tela desenharia buraco onde deveria haver dado — pior que a recusa,
porque o problema apareceria depois do upload.

O tipo e decidido pelo CONTEUDO, nunca pelo nome do arquivo nem pelo
`Content-Type` da request: os dois vem do cliente, e um `.jpg` que e PDF passaria.
"""

from __future__ import annotations

__all__ = ["TIPOS_ACEITOS", "dimensoes", "esta_completo", "tipo_de_midia"]

TIPOS_ACEITOS: tuple[str, ...] = ("image/jpeg", "image/png")

_ASSINATURA_PNG = b"\x89PNG\r\n\x1a\n"

#: Os marcadores SOF (Start Of Frame) do JPEG carregam altura e largura.
#: `0xC4` (DHT), `0xC8` (JPG) e `0xCC` (DAC) caem na mesma faixa e NAO sao SOF —
#: tratar um deles como SOF leria tabela de Huffman como dimensao.
_SOF = frozenset(
    {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
)

#: Marcadores sem carga: nao tem campo de tamanho para pular.
_SEM_CARGA = frozenset({0x01, 0xD0, 0xD1, 0xD2, 0xD3, 0xD4, 0xD5, 0xD6, 0xD7, 0xD8})


def tipo_de_midia(dados: bytes) -> str | None:
    """O tipo pelo conteudo, ou `None` quando nao e formato aceito."""
    if dados.startswith(_ASSINATURA_PNG):
        return "image/png"
    if dados.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    return None


def esta_completo(dados: bytes) -> bool:
    """O arquivo TERMINA onde o formato diz que termina.

    Ler o `IHDR` prova que o cabecalho e PNG — nao que a imagem existe. Um upload
    cortado no meio da transferencia produz exatamente o caso ruim: assinatura
    valida, dimensao legivel, `IDAT` ausente. A validacao aceitava, a linha
    entrava no banco com largura e altura corretas, e a TELA desenhava buraco.

    Isso foi encontrado rodando a aplicacao, nao pelos testes — porque as
    fixtures dos testes eram elas mesmas so-cabecalho, e o que elas exercitavam
    era truncar o cabecalho, nao truncar depois dele.

    E o mesmo furo que o `AST-005` fecha, pelo outro lado: la a dimensao era
    ilegivel e a recusa vinha dai; aqui ela e legivel e mente sobre haver imagem.
    """
    tipo = tipo_de_midia(dados)
    if tipo == "image/png":
        # `IEND` e o ultimo chunk, e ele e obrigatorio. Procurar no fim e nao no
        # meio: `IEND` como bytes pode aparecer dentro de dados comprimidos.
        return dados[-8:].endswith(b"IEND\xae\x42\x60\x82")
    if tipo == "image/jpeg":
        # `EOI`. Alguns codificadores deixam lixo depois do marcador, entao a
        # busca e numa cauda curta em vez de exigir os dois ultimos bytes.
        return b"\xff\xd9" in dados[-16:]
    return False


def dimensoes(dados: bytes) -> tuple[int, int] | None:
    """`(largura, altura)`, ou `None` se nao der para ler com certeza.

    `None` nunca e palpite. Um arquivo truncado, um formato desconhecido ou um
    cabecalho que nao casa devolvem `None`, e quem chama recusa o upload — em vez
    de gravar uma dimensao inventada que a tela usaria para dimensionar caixa.
    """
    tipo = tipo_de_midia(dados)
    if tipo == "image/png":
        return _png(dados)
    if tipo == "image/jpeg":
        return _jpeg(dados)
    return None


def _png(dados: bytes) -> tuple[int, int] | None:
    """PNG e facil: o `IHDR` e obrigatoriamente o primeiro chunk.

    Assinatura (8) + tamanho do chunk (4) + `"IHDR"` (4) + largura (4) +
    altura (4) = os 24 primeiros bytes.
    """
    if len(dados) < 24 or dados[12:16] != b"IHDR":
        return None
    largura = int.from_bytes(dados[16:20], "big")
    altura = int.from_bytes(dados[20:24], "big")
    return (largura, altura) if largura and altura else None


def _jpeg(dados: bytes) -> tuple[int, int] | None:
    """JPEG exige percorrer os segmentos ate achar um SOF.

    A dimensao nao esta em posicao fixa: EXIF, perfil de cor e miniatura vem
    antes, e cada um tem tamanho proprio. Por isso o laco pula segmento por
    segmento em vez de indexar um offset — indexar funciona no arquivo de teste
    e falha na foto que veio do celular.
    """
    fim = len(dados)
    i = 2  # depois do SOI
    while i + 1 < fim:
        if dados[i] != 0xFF:
            # Byte de preenchimento ou lixo entre segmentos: anda um.
            i += 1
            continue
        marcador = dados[i + 1]
        if marcador == 0xFF:
            # Sequencia de 0xFF e preenchimento legal antes de um marcador.
            i += 1
            continue
        if marcador in _SEM_CARGA:
            i += 2
            continue
        if marcador == 0xD9:  # EOI — acabou sem SOF
            return None
        if i + 4 > fim:
            return None
        tamanho = int.from_bytes(dados[i + 2 : i + 4], "big")
        if tamanho < 2:
            # Tamanho invalido: seguir somaria zero ou negativo e o laco nao
            # terminaria.
            return None
        if marcador in _SOF:
            if i + 9 > fim:
                return None
            altura = int.from_bytes(dados[i + 5 : i + 7], "big")
            largura = int.from_bytes(dados[i + 7 : i + 9], "big")
            return (largura, altura) if largura and altura else None
        i += 2 + tamanho
    return None
