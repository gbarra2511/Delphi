"""O fio entre a ferramenta que MOSTRA e o turno que GRAVA.

Tres coisas moram aqui, e elas moram juntas porque sao as duas pontas do mesmo
contrato: quem escreve o digest no retorno da ferramenta (`mocks`) e quem o le de
volta para gravar na resposta (`api`, `relay`). Enquanto o nome do campo estava
escrito em cada ponta, nada impedia uma delas de mudar sozinha — e o modo de
falha e silencioso: a ferramenta continua respondendo, o turno continua gravando,
e `assets` sai vazio para sempre. Nenhum teste de rota quebra; so a imagem some.

## Por que o catalogo do store so contribui o DIGEST

`aplicar_catalogo` projeta o snapshot do store sobre o `mock_data` das
ferramentas, e escreve UM campo: `asset_sha`. `tipo`, `categoria`, `ordem` e o
nome do empreendimento continuam vindo do perfil, intactos.

Isso nao e timidez, e a regra que a migration `0002_assets.sql` crava:

    "Os modelos foram fine-tunados lendo esse formato; trocar a FONTE dos dados
     e permitido, trocar o formato mediria a capacidade deles de ler formato
     novo."

O texto que `discoverAvailableMedias` devolve e montado com `tipo`, `ordem` e
`categoria`. Se catalogar um ativo pudesse mexer nesses tres, um erro de digitacao
na tela de Ativos — "Fachda" em vez de "Fachada" — passaria a alterar o prompt no
meio de uma bateria, e a rodada mediria leitura de um catalogo que ninguem
revisou. Com a projecao limitada ao digest, a propriedade fica demonstravel:
**catalogar nao muda um byte do que o modelo le.**

O custo esta declarado: catalogar `(imovel, ordem)` que o perfil NAO declara nao
faz a ferramenta mostrar nada. O catalogo do store diz de que ARQUIVO e a ordem 3;
quem diz que existe uma ordem 3 continua sendo o estudo.

## Por que a remocao tambem e aplicada

`aplicar_catalogo` faz `pop` quando o store nao tem digest para aquela ordem. Sem
isso ela seria acumulativa: descatalogar um ativo deixaria o digest velho colado
no `mock_data` do processo, e a ferramenta continuaria devolvendo o sha de uma
foto que ninguem mais afirma ser aquela ordem — a mentira mais cara possivel numa
trilha de auditoria, porque ela e plausivel.
"""

from __future__ import annotations

__all__ = [
    "CAMPO_DIGEST",
    "CAMPO_MIDIAS",
    "CHAVE_DO_CATALOGO",
    "FORMATO_DA_LINHA",
    "aplicar_catalogo",
    "digests_de_resultado",
    "digests_mostrados",
    "linha_de_midia",
]

#: Como o dataset real formata UMA midia no catalogo em texto. Nao e escolha
#: estetica: os modelos foram fine-tunados lendo exatamente esta forma, e mudar o
#: formato mediria a capacidade deles de ler um formato novo.
#:
#: Mora aqui, e nao em `mocks.py`, porque ganhou um SEGUNDO leitor: a rota
#: `GET /api/catalog/{property_id}` devolve a linha pronta para a tela de
#: curadoria mostrar. Duas telas ou duas camadas interpolando a mesma frase e
#: como uma delas passa a divergir — e a divergencia aqui e muda, porque uma
#: virgula a mais continua respondendo, continua gerando, e so muda o que a
#: rodada mede. `mocks._MEDIA_LINE` continua existindo como apelido: e o nome que
#: o teste que congela o formato procura.
FORMATO_DA_LINHA = "- T: {tipo}, O: {ordem}, C: {categoria};"

#: A lista de midias no retorno de `present_property`.
CAMPO_MIDIAS = "medias"

#: O digest de cada midia apresentada. **Acrescentado**, nunca no lugar de
#: `filename` ou `type`: os dois ja fazem parte do que o modelo ve, e trocar um
#: deles mediria a capacidade dele de ler um retorno novo.
CAMPO_DIGEST = "sha256"

#: Onde o `mock_data` guarda o catalogo por imovel. E o nome que o perfil usa.
CHAVE_DO_CATALOGO = "imoveis"


def linha_de_midia(*, tipo, ordem, categoria) -> str:
    """UMA linha do catalogo em texto, do jeito que o modelo a le.

    Funcao e nao `FORMATO_DA_LINHA.format(...)` espalhado: com a interpolacao
    escrita em cada chamador, acrescentar um campo amanha significa achar todos —
    e o que ficar para tras nao quebra, so passa a produzir uma linha diferente
    da que o modelo viu no fine-tuning.

    Os argumentos sao por NOME de proposito. `tipo` e `categoria` sao ambos texto
    curto, e trocar um pelo outro numa chamada posicional produziria
    `- T: Fachada, O: 1, C: foto;` — uma linha bem formada, aceita por tudo, e
    errada.
    """
    return FORMATO_DA_LINHA.format(tipo=tipo, ordem=ordem, categoria=categoria)


def digests_de_resultado(resultado) -> list[str]:
    """Os digests que UM retorno de ferramenta mostrou, em ordem e sem repeticao.

    Tolera qualquer forma: o resultado de uma ferramenta e dado externo do ponto
    de vista deste modulo — vem de `mock_result` escrito pela interface, de um
    handler de terceiro, ou de um erro (`{"error": ...}`). Levantar aqui
    derrubaria o turno inteiro por causa de uma ferramenta que respondeu outra
    coisa, e a resposta que ja esta na tela seria perdida para gravar um campo
    acessorio.

    Ordem preservada porque ela e a que o modelo PEDIU — `orders: [2, 1]` mostra
    a planta antes da fachada, e a bolha desenha nessa ordem.
    """
    if not isinstance(resultado, dict):
        return []
    midias = resultado.get(CAMPO_MIDIAS)
    if not isinstance(midias, list):
        return []

    saida: list[str] = []
    vistos: set[str] = set()
    for midia in midias:
        if not isinstance(midia, dict):
            continue
        digest = midia.get(CAMPO_DIGEST)
        # Digest ausente e o caso NORMAL: midia sem ativo correspondente. So o
        # `str` nao vazio entra, senao um `None` viraria a string "None" e a
        # bolha pediria bytes de um ativo com esse nome.
        if isinstance(digest, str) and digest and digest not in vistos:
            vistos.add(digest)
            saida.append(digest)
    return saida


def digests_mostrados(tool_calls) -> list[str]:
    """O mesmo, para a lista inteira de chamadas de UMA resposta.

    E daqui que sai `RespostaGravada.assets`. Deriva do RESULTADO e nao dos
    argumentos de proposito: o modelo pede ordens, e a ordem 3 e um indice que
    aponta para arquivos diferentes em momentos diferentes. Gravar o indice faria
    trocar a foto de um imovel reescrever retroativamente o que toda conversa
    passada mostrou — a nota inteira de `answer_asset` na migration.
    """
    saida: list[str] = []
    vistos: set[str] = set()
    for chamada in tool_calls or []:
        if not isinstance(chamada, dict):
            continue
        for digest in digests_de_resultado(chamada.get("result")):
            if digest not in vistos:
                vistos.add(digest)
                saida.append(digest)
    return saida


def _ordem(valor) -> int | None:
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def aplicar_catalogo(registry, catalogo) -> int:
    """Projeta o snapshot do store sobre o `mock_data`. Devolve quantos casaram.

    Idempotente e total: aplicar duas vezes o mesmo snapshot da o mesmo estado, e
    uma ordem que o store nao cataloga perde o `asset_sha` que porventura tinha.
    Ver a nota do modulo sobre por que so o digest atravessa.

    `catalogo` e o `Catalogo` sincrono do store (`CatalogoEmMemoria`), e nao o
    store: quem resolve o snapshot e quem chama, uma vez por turno, fora do laco
    das ferramentas.
    """
    aplicados = 0
    for tool in registry.list():
        imoveis = (tool.mock_data or {}).get(CHAVE_DO_CATALOGO)
        if not isinstance(imoveis, dict):
            continue

        for property_id, ficha in imoveis.items():
            if not isinstance(ficha, dict):
                continue
            do_store = {
                ordem: item.get("asset_sha")
                for item in catalogo.midias(str(property_id))
                if (ordem := _ordem(item.get("ordem"))) is not None
            }
            for midia in ficha.get("midias") or []:
                if not isinstance(midia, dict):
                    continue
                digest = do_store.get(_ordem(midia.get("ordem")))
                if digest:
                    midia["asset_sha"] = digest
                    aplicados += 1
                else:
                    midia.pop("asset_sha", None)
    return aplicados
