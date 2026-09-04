# Briefing Codex — camada de dados do catálogo imobiliário

> Você está trabalhando em paralelo com outro agente. **Este documento é a
> totalidade do seu escopo.** Arquivos fora da lista "seus arquivos" pertencem
> ao outro agente e um toque neles gera conflito de merge.

## Contexto mínimo

Delphi é uma plataforma local (Python 3.12, `uv`, FastAPI, Ollama, Postgres via
`psycopg` 3 async) que compara modelos de linguagem. Sobre ela roda uma PoC de
consultor imobiliário: dois fine-tunes Qwen3-4B atendem clientes e chamam
ferramentas contra um catálogo de imóveis real.

**A apresentação é amanhã.** As três telas que precisam estar impecáveis são
Arena (dois modelos lado a lado), Routing (local + juiz + remoto) e Label
(revisão cega). Você não mexe em nenhuma delas — você conserta **o dado que elas
mostram**, que hoje é a maior fonte de resposta ruim.

Leia `AGENTS.md` na raiz antes de começar.

## Constraints globais (de `AGENTS.md`, valem para toda tarefa)

- Python 3.12+. `uv sync` para instalar, `uv run pytest` para testar.
- **`psycopg` 3, async apenas. Nunca `psycopg2`.**
- **Sem dependência nova.** Se achar que precisa de uma, pare e pergunte.
- Tabelas vêm de migrations numeradas em `src/delphi_app/store/migrations/`.
  Correção é migration **nova** — editar uma aplicada é recusado por checksum.
  As últimas são `0005_leads.sql` e `0006_tool_call_ids.sql`.
- **`src/delphi/` é o núcleo reusável e não pode importar `delphi_app`,
  `psycopg` ou FastAPI.** Isso é testado por `tests/test_delphi_boundary.py`.
  Todo o seu trabalho fica em `src/delphi_app/`, então isso não deve te
  atrapalhar — mas não tente contornar.
- Texto de interface e de erro em **inglês**; comentários e nomes internos em
  **português**.
- `uv run pytest` verde antes de cada commit. Baseline atual: **1591 passed,
  85 skipped**. `tests/test_repo_hygiene.py` pode falhar por arquivo não
  rastreado — isso é pré-existente e não é seu.

## Seus arquivos

Criar ou modificar **apenas** estes:

- `src/delphi_app/store/catalog/importer.py`
- `src/delphi_app/store/catalog/postgres.py`
- `src/delphi_app/store/catalog/models.py`
- `src/delphi_app/tools/catalog.py`
- `src/delphi_app/conversation_intent.py`
- `tests/test_catalog_tools.py`, `tests/test_diagnostico_do_catalogo.py`,
  `tests/test_import_property_images.py` e novos arquivos `tests/test_*.py`
  que você criar

**NÃO TOQUE**, em nenhuma hipótese: `src/delphi/backends.py`,
`src/delphi_app/sonda.py`, `src/delphi_app/relay.py`, `src/delphi_app/api.py`,
`src/delphi_app/orchestrator.py`, `src/delphi_app/runtime/**`,
`src/delphi_app/tools/registry.py`, `src/delphi_app/tools/execution.py`,
`tools.json`, `models.yaml`, `profiles/**`, `frontend/**`.

---

## O problema, com evidência medida

O catálogo tem **656 imóveis** em `catalog_properties`. Consultei o banco
diretamente e encontrei o seguinte.

### Problema 1 — anúncios comerciais entram como residenciais

Os três primeiros resultados de uma busca por São Paulo / aluguel são:

| título | property_type | area_m2 | bedrooms | parking_spaces |
|---|---|---|---|---|
| `Conjunto de Salas para alugar, Mirandópolis…` | `casa` | 15.0 | `NULL` | **19** |
| `Conjunto de Salas para alugar, Vila Mariana…` | `casa` | 38.0 | `NULL` | 1 |
| `Casa Comercial para alugar, Pinheiros…` | `casa` | **8.0** | 3 | 2 |

O modelo então responde ao cliente "Casa, 8 m², 3 quartos, 2 vagas" — que é
relato fiel de dado podre, e na tela parece alucinação.

### Problema 2 — a quarentena existe e nunca dispara

`importer.py:147-151` já quarentena a linha quando `_bad_flag_count > 0`:

```python
bad_flags = _decimal(row.get("_bad_flag_count"), "_bad_flag_count", line_number)
if bad_flags < 0:
    raise ValueError(f"Row {line_number}: _bad_flag_count must be non-negative.")
if bad_flags > 0:
    return None, source_date, f"Row {line_number}: quality flags quarantined the row."
```

Mas no `catalogo_imoveis.csv` da raiz do repo **todas as flags estão `False` nas
656 linhas** (`flag_commercial_or_land`, `flag_bad_area`, `flag_bad_rooms`,
`flag_bad_sale_price`, `flag_bad_rent`), e `_bad_flag_count` é `0` em 100%
delas. A quarentena nunca roda. O mecanismo está certo; falta o **critério
computado**, porque a origem perdeu as flags.

### Problema 3 — `quality_score` não separa nada

Vai de 5 a 11, média 8.91. As três linhas ruins da tabela acima têm score **9**
— igual ou maior que os apartamentos legítimos. Ordenar por ela não ajuda.

### Problema 4 — a ordenação premia foto acima de tudo

`postgres.py:105-115`:

```python
media_order = "media_count DESC, " if filters.prefer_with_media else ""
...
ORDER BY {media_order}p.quality_score DESC, p.price_centavos ASC, p.id ASC
```

Só **6 imóveis dos 656 têm foto** (26 linhas em `property_media`), e os seis são
de Belo Horizonte, todos de venda. Então `media_count DESC` quase nunca separa
nada — e quando separa, empurra para o topo exatamente o registro comercial.

### Problema 5 — cidade não normalizada

O catálogo tem 28 valores distintos de `city`, porque as regiões
administrativas do DF entraram como cidades:

```
Brasília (11), Brasília/Plano Piloto (23), Águas Claras (23), Taguatinga (8),
Samambaia (10), Guará (3), Sobradinho (3), Ceilândia (2), Gama (1),
Cruzeiro (1), Candangolândia (1), Núcleo Bandeirante (1)
```

Quem busca "Brasília" recebe **11 de 87** imóveis do DF.

### Problema 6 — a lista de cidades reconhecidas é fixa e desatualizada

`conversation_intent.py:14-26` tem `_CITY_ALIASES` com **11 cidades**
hardcoded. O catálogo tem 28. Ficam invisíveis, entre outras: **Manaus (44
imóveis)**, **São Luís (31)**, Águas Claras (23), Guarulhos (15), Belém (2),
Londrina (1). Se o cliente disser "quero em Manaus", o extrator de estado não
reconhece a cidade, `search_properties` nunca recebe `city`, e a busca não
acontece.

### Problema 7 — não existe ferramenta que responda "quais cidades vocês têm?"

`search_properties` exige `city` **e** `purpose` (`required_filters` em
`tools.json`). A pergunta de abertura mais natural de uma demo — *"qual cidade
tem imóvel na sua base?"* — é literalmente irrespondível, e o modelo inventa
uma lista de capitais. Isso aconteceu na frente do time.

---

## Tarefas

### Task 1: quarentena por critério computado no importador

**Arquivos:**
- Modificar: `src/delphi_app/store/catalog/importer.py`
- Modificar: `src/delphi_app/store/catalog/models.py` (contador novo em `ParsedCatalog`)
- Criar: `tests/test_saneamento_do_catalogo.py`

**Interfaces:**
- Produz: `_linha_insegura(title: str, property_type: str, area_m2: Decimal | None, bedrooms: int | None, parking_spaces: int | None) -> str | None` — devolve o motivo da quarentena, ou `None` quando a linha passa.
- Produz: `ParsedCatalog.sanity_rejected_count: int` — quantas linhas caíram por este critério (separado de `rejected_count`, que já conta as flags de origem).

- [ ] **Step 1: escreva o teste que falha**

```python
# tests/test_saneamento_do_catalogo.py
from decimal import Decimal

import pytest

from delphi_app.store.catalog.importer import _linha_insegura


@pytest.mark.parametrize(
    "titulo",
    [
        "Conjunto de Salas para alugar, Mirandópolis - São Paulo, SP - 15m² - ID 352620953",
        "Casa Comercial para alugar, Pinheiros - São Paulo, SP - 8m² - ID 352620734",
        "Loja para alugar, Centro - Belo Horizonte, MG - 40m²",
        "Galpão para alugar, Distrito Industrial - Contagem, MG",
        "Terreno à venda, Alphaville - Barueri, SP",
        "Sala Comercial à venda, Savassi - Belo Horizonte, MG",
    ],
)
def test_titulo_comercial_e_quarentenado(titulo):
    assert _linha_insegura(titulo, "casa", Decimal("40"), 2, 1) is not None


def test_area_minuscula_com_varios_quartos_e_quarentenada():
    # 8 m² com 3 quartos e fisicamente impossivel; era o pior registro de SP.
    motivo = _linha_insegura("Casa à venda, Pinheiros", "casa", Decimal("8"), 3, 2)
    assert motivo is not None


def test_vagas_absurdas_sao_quarentenadas():
    # 19 vagas num imovel de 15 m2 e anuncio comercial disfarcado.
    motivo = _linha_insegura("Casa para alugar, Mirandópolis", "casa", Decimal("15"), None, 19)
    assert motivo is not None


def test_residencial_sem_quartos_e_quarentenado():
    motivo = _linha_insegura("Apartamento para alugar, Sé", "apartamento", Decimal("36"), None, 1)
    assert motivo is not None


def test_apartamento_legitimo_passa():
    titulo = "Apartamento 2 quartos para alugar, Vila Clementino - São Paulo, SP - 60m²"
    assert _linha_insegura(titulo, "apartamento", Decimal("60"), 2, 2) is None


def test_casa_legitima_sem_vaga_passa():
    assert _linha_insegura("Casa 3 quartos à venda, Savassi", "casa", Decimal("120"), 3, 0) is None


def test_campos_ausentes_nao_quarentenam():
    # Dado faltando nao e dado errado: area desconhecida nao pode derrubar a linha.
    assert _linha_insegura("Apartamento 1 quarto à venda, Sé", "apartamento", None, 1, None) is None
```

- [ ] **Step 2: rode e confirme que falha**

```bash
uv run pytest tests/test_saneamento_do_catalogo.py -v
```

Esperado: `ImportError: cannot import name '_linha_insegura'`.

- [ ] **Step 3: implemente**

Em `importer.py`, logo abaixo de `_PROPERTY_TYPES`:

```python
#: Termos que identificam anuncio NAO residencial pelo titulo.
#:
#: O catalogo traz "Conjunto de Salas" e "Casa Comercial" com
#: `property_type='casa'` e `bedrooms` nulo, e a origem perdeu
#: `flag_commercial_or_land` (todas as 656 linhas vem `False`). O titulo e o
#: unico campo que ainda carrega a informacao, entao e por ele que se filtra.
_TITULO_COMERCIAL = re.compile(
    r"\b(conjunto de salas?|sala comercial|salas? comerciais|casa comercial|"
    r"pr[ée]dio comercial|loja|lojas|galp[ãa]o|dep[óo]sito|terreno|lote|"
    r"pousada|hotel|fazenda|s[íi]tio|ch[áa]cara|garagem|vaga de garagem)\b",
    re.IGNORECASE,
)

#: Area minima plausivel para um residencial com dois ou mais quartos.
_AREA_MINIMA_MULTIQUARTO = Decimal("25")
#: Acima disto, vaga de garagem em residencial e anuncio comercial disfarcado.
_VAGAS_MAXIMAS = 8


def _linha_insegura(
    title: str,
    property_type: str,
    area_m2: Decimal | None,
    bedrooms: int | None,
    parking_spaces: int | None,
) -> str | None:
    """O motivo para quarentenar a linha, ou `None` quando ela passa.

    A origem perdeu as flags de qualidade, entao o criterio e recalculado aqui.
    Funcao pura e separada do parser de proposito: ela e a regra que precisa de
    teste, e testa-la atraves de um CSV inteiro esconderia qual clausula pegou
    a linha.

    **Dado AUSENTE nunca quarentena.** Area desconhecida e ignorancia, nao erro;
    derrubar por ela tiraria do catalogo anuncio bom com preenchimento parcial.
    """
    if _TITULO_COMERCIAL.search(title or ""):
        return "commercial or non-residential listing"

    if parking_spaces is not None and parking_spaces > _VAGAS_MAXIMAS:
        return "implausible parking count for a residential listing"

    if (
        area_m2 is not None
        and bedrooms is not None
        and bedrooms >= 2
        and area_m2 < _AREA_MINIMA_MULTIQUARTO
    ):
        return "implausible area for the declared bedroom count"

    # Residencial sem quarto e, na pratica, anuncio comercial que escapou do
    # titulo. `property_type='outro'` fica de fora: ele ja declara que nao sabe.
    if property_type in {"apartamento", "casa", "cobertura"} and bedrooms is None:
        return "residential listing with no bedroom count"

    return None
```

- [ ] **Step 4: rode e confirme que passa**

```bash
uv run pytest tests/test_saneamento_do_catalogo.py -v
```

- [ ] **Step 5: ligue ao parser**

Em `_parse_row`, **depois** do bloco de `bad_flags` (hoje linhas 147-151) e
**depois** de `title`, `city`, `neighborhood` já estarem resolvidos — ou seja,
logo após o loop `for field, old, new in corrections:`. Insira:

```python
    insegura = _linha_insegura(
        title=title,
        property_type=property_type,
        area_m2=area_m2,
        bedrooms=bedrooms,
        parking_spaces=parking_spaces,
    )
    if insegura is not None:
        return None, source_date, f"Row {line_number}: {insegura}."
```

Se `area_m2`, `bedrooms` ou `parking_spaces` ainda não estiverem em variáveis
locais nesse ponto, mova a leitura deles para antes desta checagem — eles já são
lidos mais abaixo com `_optional_decimal` / `_optional_integer`.

Em `models.py`, acrescente a `ParsedCatalog`:

```python
    sanity_rejected_count: int = 0
```

E em `parse_csv`, conte separadamente as linhas rejeitadas cujo aviso termina
com um dos motivos de `_linha_insegura`, preenchendo `sanity_rejected_count` no
`ParsedCatalog(...)` retornado. Não remova `rejected_count`: ele continua sendo
o total.

- [ ] **Step 6: teste o efeito agregado sobre o CSV real**

```python
# acrescente a tests/test_saneamento_do_catalogo.py
from pathlib import Path

from delphi_app.store.catalog.importer import parse_csv


def test_csv_real_perde_os_comerciais_e_mantem_a_maioria():
    csv = Path(__file__).resolve().parents[1] / "catalogo_imoveis.csv"
    if not csv.exists():
        import pytest

        pytest.skip("catalogo_imoveis.csv nao esta neste checkout")

    catalogo = parse_csv(csv)
    titulos = [linha.title.casefold() for linha in catalogo.rows]

    assert not [t for t in titulos if "conjunto de salas" in t]
    assert not [t for t in titulos if "casa comercial" in t]
    # O saneamento nao pode esvaziar o catalogo: e filtro, nao truncagem.
    assert len(catalogo.rows) > 400
    assert catalogo.sanity_rejected_count > 0
```

```bash
uv run pytest tests/test_saneamento_do_catalogo.py -v
```

- [ ] **Step 7: rode a suíte inteira**

```bash
uv run pytest -q
```

Alguns testes existentes de importação podem contar linhas aceitas. Se
quebrarem, **ajuste a expectativa do teste**, não afrouxe o filtro — mas leia o
teste antes: se ele afirma um comportamento de negócio diferente, pare e
pergunte.

- [ ] **Step 8: commit**

```bash
git add src/delphi_app/store/catalog/importer.py src/delphi_app/store/catalog/models.py tests/test_saneamento_do_catalogo.py
git commit -m "fix: quarentena anuncio comercial e implausivel no import do catalogo"
```

---

### Task 2: normalizar as regiões administrativas do DF para Brasília

**Arquivos:**
- Modificar: `src/delphi_app/store/catalog/importer.py`
- Modificar: `tests/test_saneamento_do_catalogo.py`

**Interfaces:**
- Produz: `_cidade_canonica(city: str, state: str) -> str`

- [ ] **Step 1: escreva o teste que falha**

```python
from delphi_app.store.catalog.importer import _cidade_canonica


def test_regioes_administrativas_do_df_viram_brasilia():
    for bruto in (
        "Brasília/Plano Piloto", "Águas Claras", "Taguatinga", "Samambaia",
        "Guará", "Sobradinho", "Ceilândia", "Gama", "Cruzeiro",
        "Candangolândia", "Núcleo Bandeirante",
    ):
        assert _cidade_canonica(bruto, "DF") == "Brasília"


def test_brasilia_permanece_brasilia():
    assert _cidade_canonica("Brasília", "DF") == "Brasília"


def test_cidade_fora_do_df_nao_e_tocada():
    # Cruzeiro tambem e municipio de SP: a normalizacao e por UF, nao por nome.
    assert _cidade_canonica("Cruzeiro", "SP") == "Cruzeiro"
    assert _cidade_canonica("Guarulhos", "SP") == "Guarulhos"
    assert _cidade_canonica("Belo Horizonte", "MG") == "Belo Horizonte"
```

- [ ] **Step 2: rode e confirme que falha**

```bash
uv run pytest tests/test_saneamento_do_catalogo.py -k cidade -v
```

- [ ] **Step 3: implemente**

```python
#: No DF nao existe municipio alem de Brasilia: o resto sao regioes
#: administrativas. O catalogo as gravou como cidade, e quem pedia "Brasilia"
#: recebia 11 imoveis de 87.
#:
#: A normalizacao e por UF e nao por nome porque ha homonimo real: Cruzeiro e
#: regiao administrativa do DF e tambem municipio de Sao Paulo.
_DF = "DF"
_BRASILIA = "Brasília"


def _cidade_canonica(city: str, state: str) -> str:
    if (state or "").strip().upper() == _DF:
        return _BRASILIA
    return city
```

- [ ] **Step 4: ligue ao parser**

Em `_parse_row`, depois de `_resolved_location(...)` devolver `city, state,
neighborhood, corrections`:

```python
    cidade_normalizada = _cidade_canonica(city, state)
    if cidade_normalizada != city:
        row_warnings.append(
            f"Row {line_number}: city normalized ({city!r} -> {cidade_normalizada!r}); "
            "the Federal District has no municipality other than Brasília."
        )
        city = cidade_normalizada
```

- [ ] **Step 5: rode**

```bash
uv run pytest tests/test_saneamento_do_catalogo.py -v && uv run pytest -q
```

- [ ] **Step 6: commit**

```bash
git add src/delphi_app/store/catalog/importer.py tests/test_saneamento_do_catalogo.py
git commit -m "fix: normaliza regioes administrativas do DF para Brasilia"
```

---

### Task 3: tirar `media_count` da frente da ordenação

**Arquivos:**
- Modificar: `src/delphi_app/store/catalog/postgres.py:105-115`
- Modificar: `src/delphi_app/store/catalog/models.py` (`SearchFilters.prefer_with_media`)
- Criar: `tests/test_ordenacao_da_busca.py`

Hoje `media_count DESC` é o **primeiro** critério. Com 6 imóveis fotografados
em 656, ele quase nunca desempata — e quando desempata, é para subir um
registro ruim. Foto continua sendo desempate, mas **depois** de preço.

- [ ] **Step 1: escreva o teste que falha**

```python
# tests/test_ordenacao_da_busca.py
from delphi_app.store.catalog.postgres import _clausula_de_ordenacao


def test_preco_vem_antes_de_foto():
    ordem = _clausula_de_ordenacao(prefer_with_media=True)
    assert ordem.index("price_centavos") < ordem.index("media_count")


def test_sem_preferencia_por_midia_a_foto_sai_da_ordem():
    ordem = _clausula_de_ordenacao(prefer_with_media=False)
    assert "media_count" not in ordem


def test_a_ordem_e_sempre_determinista():
    # Sem desempate final por id, duas buscas iguais podem devolver ordens
    # diferentes, e a demo mostraria listas que mudam sozinhas.
    for preferir in (True, False):
        assert _clausula_de_ordenacao(prefer_with_media=preferir).rstrip().endswith("p.id ASC")
```

- [ ] **Step 2: rode e confirme que falha**

```bash
uv run pytest tests/test_ordenacao_da_busca.py -v
```

- [ ] **Step 3: implemente**

Extraia a cláusula para uma função pura e use-a na query:

```python
def _clausula_de_ordenacao(*, prefer_with_media: bool) -> str:
    """A ordem dos resultados da busca.

    `media_count` era o PRIMEIRO criterio. Com 6 imoveis fotografados em 656 ele
    quase nunca desempata, e quando desempata sobe justamente o anuncio
    comercial — que e o que a plateia via primeiro. Foto continua valendo, so
    que como desempate depois do preco.

    `p.id ASC` fecha a ordem sempre: sem ele o Postgres pode devolver ordens
    diferentes para a mesma busca, e a lista mudaria sozinha entre dois turnos.
    """
    media = ", p.media_count DESC" if prefer_with_media else ""
    return f"p.quality_score DESC, p.price_centavos ASC{media}, p.id ASC"
```

Na query de busca, substitua o `ORDER BY` atual por:

```python
        ORDER BY {_clausula_de_ordenacao(prefer_with_media=filters.prefer_with_media)}
```

Cuidado: `media_count` precisa estar disponível como coluna ou expressão no
`SELECT`/`JOIN` desse ponto — hoje `media_order` já a referenciava, então o
alias existe. Confirme rodando a suíte.

- [ ] **Step 4: rode**

```bash
uv run pytest tests/test_ordenacao_da_busca.py -v && uv run pytest -q
```

- [ ] **Step 5: commit**

```bash
git add src/delphi_app/store/catalog/postgres.py tests/test_ordenacao_da_busca.py
git commit -m "fix: preco antes de foto na ordenacao da busca de imoveis"
```

---

### Task 4: aliases de cidade derivados do catálogo, não de lista fixa

**Arquivos:**
- Modificar: `src/delphi_app/conversation_intent.py`
- Criar: `tests/test_aliases_de_cidade.py`

`_CITY_ALIASES` (linhas 14-26) tem 11 cidades hardcoded; o catálogo tem 28.
Manaus (44 imóveis) e São Luís (31) são invisíveis: o cliente pede, o extrator
não reconhece, `search_properties` nunca recebe `city`, a busca não acontece.

A lista fixa continua existindo — ela carrega apelidos que nenhum catálogo
ensina (`sampa`, `bh`, `rj`). O que muda é que ela passa a ser **complementada**
por cidades registradas em tempo de boot.

**Não** importe `psycopg` nem faça I/O aqui: este módulo é puro e precisa
continuar assim. Exponha uma função de registro que o outro agente chamará no
boot.

**Interfaces:**
- Produz: `registrar_cidades(nomes: Iterable[str]) -> None`
- Produz: `cidades_conhecidas() -> tuple[str, ...]`
- O outro agente chamará `registrar_cidades(...)` a partir de `api.py`. **Não
  edite `api.py`** — apenas deixe a função pronta e documente a assinatura aqui.

- [ ] **Step 1: escreva o teste que falha**

```python
# tests/test_aliases_de_cidade.py
import pytest

from delphi_app.conversation_intent import (
    cidades_conhecidas,
    explicit_search_state,
    registrar_cidades,
)


@pytest.fixture(autouse=True)
def _limpa():
    registrar_cidades([])
    yield
    registrar_cidades([])


def test_cidade_do_catalogo_passa_a_ser_reconhecida():
    assert explicit_search_state([], "quero alugar em Manaus") == {"purpose": "rent"}
    registrar_cidades(["Manaus", "São Luís", "Guarulhos"])
    estado = explicit_search_state([], "quero alugar em Manaus")
    assert estado["city"] == "manaus"
    assert estado["purpose"] == "rent"


def test_acento_e_caixa_nao_importam():
    registrar_cidades(["São Luís"])
    assert explicit_search_state([], "comprar em sao luis")["city"] == "são luís"


def test_apelidos_fixos_continuam_valendo():
    registrar_cidades(["Belo Horizonte"])
    assert explicit_search_state([], "quero comprar em BH")["city"] == "belo horizonte"
    assert explicit_search_state([], "alugar em sampa")["city"] == "são paulo"


def test_registrar_de_novo_substitui_em_vez_de_acumular():
    registrar_cidades(["Manaus"])
    registrar_cidades(["Recife"])
    assert "Manaus" not in cidades_conhecidas()
    assert "Recife" in cidades_conhecidas()


def test_nome_vazio_ou_invalido_e_ignorado():
    registrar_cidades(["", "   ", None, "Recife"])  # type: ignore[list-item]
    assert cidades_conhecidas() == ("Recife",)
```

- [ ] **Step 2: rode e confirme que falha**

```bash
uv run pytest tests/test_aliases_de_cidade.py -v
```

- [ ] **Step 3: implemente**

```python
#: Cidades que o catalogo carregado de fato tem.
#:
#: `_CITY_ALIASES` continua existindo porque carrega apelido que catalogo nenhum
#: ensina — "sampa", "bh", "rj". O que ela NAO pode continuar sendo e a lista
#: completa: ela tinha 11 nomes e o catalogo tem 28, entao Manaus (44 imoveis) e
#: Sao Luis (31) eram invisiveis. O cliente pedia, o extrator nao reconhecia,
#: `search_properties` nunca recebia `city`, e a busca simplesmente nao
#: acontecia.
#:
#: Substitui em vez de acumular: trocar o catalogo tem que trocar as cidades,
#: senao um snapshot antigo continuaria sendo reconhecido depois de removido.
_CIDADES_DO_CATALOGO: tuple[str, ...] = ()


def registrar_cidades(nomes: Iterable[str]) -> None:
    """Declara as cidades do catalogo ativo. Chamada no boot, substitui tudo."""
    global _CIDADES_DO_CATALOGO
    _CIDADES_DO_CATALOGO = tuple(
        dict.fromkeys(
            nome.strip()
            for nome in nomes
            if isinstance(nome, str) and nome.strip()
        )
    )


def cidades_conhecidas() -> tuple[str, ...]:
    return _CIDADES_DO_CATALOGO
```

Acrescente `from typing import Iterable` (ou `from collections.abc import
Iterable`) ao topo.

Em `explicit_search_state`, troque a varredura de `_CITY_ALIASES` por uma que
consulte os dois conjuntos. O apelido fixo tem precedência sobre o nome do
catálogo quando os dois casam, porque ele é o canônico já normalizado:

```python
        mentioned_cities = [
            canonical
            for canonical, aliases in _CITY_ALIASES.items()
            if any(_mentions(text, alias) for alias in aliases)
        ]
        mentioned_cities += [
            nome.casefold()
            for nome in _CIDADES_DO_CATALOGO
            if _mentions(text, nome)
            and nome.casefold() not in _CITY_ALIASES
        ]
```

`_mentions` já normaliza acento e caixa, então "sao luis" casa com "São Luís"
sem trabalho extra.

- [ ] **Step 4: rode**

```bash
uv run pytest tests/test_aliases_de_cidade.py -v && uv run pytest -q
```

- [ ] **Step 5: commit**

```bash
git add src/delphi_app/conversation_intent.py tests/test_aliases_de_cidade.py
git commit -m "feat: reconhece cidade do catalogo alem dos apelidos fixos"
```

---

### Task 5: executor da ferramenta `list_available_cities`

**Arquivos:**
- Modificar: `src/delphi_app/tools/catalog.py`
- Criar: `tests/test_cidades_disponiveis.py`

A pergunta de abertura de qualquer demo — *"qual cidade tem imóvel na sua
base?"* — não tem resposta possível hoje, e o modelo inventa uma lista de
capitais. Esta ferramenta resolve.

**Você entrega apenas o executor e os testes.** A ligação em `api.py`, a entrada
em `tools.json` e o registro no `ToolRegistry` são do outro agente — esses
arquivos não são seus. Combine a interface exatamente como abaixo, porque é
contra ela que o outro agente vai ligar.

**Interfaces:**
- Produz: `class AvailableCitiesExecutor` com `__init__(self, repository)` e
  `async def run(self, arguments: dict) -> dict`.
- O `repository` é o mesmo objeto já passado a `PropertySearchExecutor`.
- Retorno: `{"cities": [{"city": str, "state": str, "sale": int, "rent": int, "total": int}, ...]}`,
  ordenado por `total` decrescente. Em erro, o mesmo formato dos outros
  executores: `{"error": ..., "message": ...}`.

- [ ] **Step 1: escreva o teste que falha**

```python
# tests/test_cidades_disponiveis.py
import pytest

from delphi_app.tools.catalog import AvailableCitiesExecutor


class _RepoFalso:
    def __init__(self, linhas):
        self._linhas = linhas
        self.chamadas = 0

    async def cities(self):
        self.chamadas += 1
        return self._linhas


@pytest.mark.asyncio
async def test_agrupa_por_cidade_e_finalidade():
    repo = _RepoFalso([
        {"city": "Belo Horizonte", "state": "MG", "purpose": "sale", "total": 60},
        {"city": "Belo Horizonte", "state": "MG", "purpose": "rent", "total": 45},
        {"city": "Manaus", "state": "AM", "purpose": "rent", "total": 44},
    ])
    resultado = await AvailableCitiesExecutor(repo).run({})

    assert resultado["cities"][0] == {
        "city": "Belo Horizonte", "state": "MG",
        "sale": 60, "rent": 45, "total": 105,
    }
    assert resultado["cities"][1]["city"] == "Manaus"
    assert resultado["cities"][1]["sale"] == 0


@pytest.mark.asyncio
async def test_ordena_por_total_decrescente():
    repo = _RepoFalso([
        {"city": "Recife", "state": "PE", "purpose": "sale", "total": 10},
        {"city": "Goiânia", "state": "GO", "purpose": "sale", "total": 90},
    ])
    cidades = (await AvailableCitiesExecutor(repo).run({}))["cities"]
    assert [c["city"] for c in cidades] == ["Goiânia", "Recife"]


@pytest.mark.asyncio
async def test_catalogo_vazio_devolve_lista_vazia_e_nao_erro():
    # Lista vazia e um fato sobre o catalogo; erro faria o modelo pedir desculpa
    # por uma falha que nao houve.
    assert await AvailableCitiesExecutor(_RepoFalso([])).run({}) == {"cities": []}


@pytest.mark.asyncio
async def test_argumentos_sao_ignorados_sem_quebrar():
    # O modelo as vezes manda argumento inventado numa ferramenta sem parametro.
    repo = _RepoFalso([{"city": "Recife", "state": "PE", "purpose": "rent", "total": 3}])
    assert (await AvailableCitiesExecutor(repo).run({"city": "qualquer"}))["cities"]


@pytest.mark.asyncio
async def test_falha_do_repositorio_vira_payload_de_erro():
    class _Explode:
        async def cities(self):
            raise RuntimeError("banco fora")

    resultado = await AvailableCitiesExecutor(_Explode()).run({})
    assert resultado["error"] == "catalog_unavailable"
```

- [ ] **Step 2: rode e confirme que falha**

```bash
uv run pytest tests/test_cidades_disponiveis.py -v
```

- [ ] **Step 3: implemente o executor**

Em `src/delphi_app/tools/catalog.py`, acrescente ao `__all__` e ao fim do
arquivo:

```python
class AvailableCitiesExecutor:
    """Responde "quais cidades voces tem?" — a pergunta que abre toda demo.

    Sem ela, `search_properties` exige `city` + `purpose` e a pergunta nao tem
    resposta possivel: o modelo inventa uma lista de capitais. Aconteceu na
    frente do time.

    Devolve venda e locacao separados porque "tem imovel em Manaus" e verdade
    para aluguel e mentira para venda, e um total unico esconderia isso.
    """

    def __init__(self, repository) -> None:
        self._repository = repository

    async def run(self, arguments: dict) -> dict:
        try:
            linhas = await self._repository.cities()
        except Exception:  # noqa: BLE001 - fronteira de capability
            return {
                "error": "catalog_unavailable",
                "message": "Property catalog is temporarily unavailable.",
            }

        agregado: dict[tuple[str, str], dict] = {}
        for linha in linhas or []:
            if not isinstance(linha, dict):
                continue
            cidade = (linha.get("city") or "").strip()
            uf = (linha.get("state") or "").strip()
            if not cidade:
                continue
            item = agregado.setdefault(
                (cidade, uf),
                {"city": cidade, "state": uf, "sale": 0, "rent": 0, "total": 0},
            )
            quantidade = linha.get("total")
            if not isinstance(quantidade, int) or isinstance(quantidade, bool):
                continue
            finalidade = (linha.get("purpose") or "").strip()
            if finalidade in {"sale", "rent"}:
                item[finalidade] += quantidade
            item["total"] += quantidade

        cidades = sorted(
            agregado.values(), key=lambda item: (-item["total"], item["city"])
        )
        return {"cities": cidades}
```

- [ ] **Step 4: implemente `cities()` no repositório Postgres**

Em `src/delphi_app/store/catalog/postgres.py`, acrescente ao repositório o
método que o executor consome:

```python
    async def cities(self) -> list[dict]:
        """Cidades do snapshot ativo, com a contagem por finalidade."""
        sql = """
            SELECT p.city, p.state, p.transaction_type AS purpose, COUNT(*) AS total
              FROM catalog_properties p
             WHERE p.snapshot_id = %(snapshot_id)s
             GROUP BY p.city, p.state, p.transaction_type
             ORDER BY total DESC, p.city ASC
        """
```

Siga exatamente o padrão de conexão, de resolução de `snapshot_id` e de
`row_factory` que os outros métodos deste arquivo já usam — não invente um
caminho novo de acesso ao pool.

- [ ] **Step 5: rode**

```bash
uv run pytest tests/test_cidades_disponiveis.py -v && uv run pytest -q
```

Se `pytest-asyncio` não estiver configurado com `asyncio_mode = auto`, veja
como os testes async existentes deste repositório são marcados e siga o mesmo
padrão. **Não adicione dependência.**

- [ ] **Step 6: commit**

```bash
git add src/delphi_app/tools/catalog.py src/delphi_app/store/catalog/postgres.py tests/test_cidades_disponiveis.py
git commit -m "feat: executor de cidades disponiveis no catalogo"
```

---

## Quando terminar

1. `uv run pytest -q` — verde, exceto `test_repo_hygiene` se ele já falhava.
2. Reimporte o catálogo e relate os números: quantas linhas entraram, quantas
   foram quarentenadas por flag de origem, quantas pelo critério computado.
3. **Não faça push e não abra PR.** Deixe os commits locais e escreva um
   resumo com: número de linhas antes e depois, as cidades resultantes após a
   normalização do DF, e a assinatura final de `AvailableCitiesExecutor` e de
   `registrar_cidades` — o outro agente precisa dos dois para ligar.
4. Se algo neste briefing conflitar com o que você encontrar no código, **pare
   e pergunte** em vez de decidir sozinho: o outro agente está mexendo nas
   camadas vizinhas ao mesmo tempo.
