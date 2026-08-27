# Arena, Relay e a procedência dos modelos — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tornar funcionais as três telas do design `Arena Relay Telas.dc.html`:
escolher modelos de cinco procedências (incluindo Hugging Face), conversar no
Relay com abas, e ler a subaba Analytics com limiar retroativo e custo.

**Architecture:** Três subsistemas independentes, executáveis em qualquer
ordem. **A** acrescenta procedências de modelo reaproveitando o `ollama pull`
que já existe — o Hugging Face entra como formato de nome, não como
integração. **B** extrai os primitivos de conversa para `shared/ui` e reorganiza
o Relay em abas. **C** persiste a conversa do Relay e calcula rota e custo
retroativamente a partir da nota já guardada por turno.

**Tech Stack:** Python 3.13 · FastAPI · httpx · Ollama · React 19 · TypeScript ·
Vite · TailwindCSS 3.4 · pytest

**Spec:** `/Users/gbarra2511/Downloads/Arena Relay Telas.dc.html` (design), mais
`specs/2026-08-27-refatorar-arena-relay-e-layout.md` (o brief de diagnóstico) e
`frontend/ARCHITECTURE.md` (o canônico).

## Global Constraints

- **Acromático carrega dado.** Matiz aplicado a identidade de modelo é o viés
  que a plataforma mede. Séries se separam por FORMA (`ModelSeal` cheio/vazado,
  filete `solid`/`dashed`), nunca por cor.
- **Cromático carrega estado epistêmico.** Âmbar = degradado ou custa dinheiro.
  Verde = intervalo exclui o nulo. Vermelho = não sustenta afirmação. O acento
  azul é chrome e nunca encosta em número.
- **Ação primária é `bg-action` + `text-action-fg`.** Nunca `text-white`.
- **Todo texto de interface passa pelo dicionário** `shared/i18n/dicionario.ts`,
  nos dois idiomas. Chave faltando no PT é erro de compilação.
- **Nunca traduzir:** nome de comando, nome de arquivo, chave de variável de
  ambiente, identificador de rodada, hash, nome de métrica consagrada.
- **Credencial entra pela API e nunca sai.** Nenhuma rota devolve valor de
  chave. `test_no_credential_ever_crosses_the_api` cobre três rotas.
- **`data/` de uma rodada nunca é publicado.** A API serve só contagens.
- **Verificação de cada tarefa:** `cd frontend && npx tsc -b --force && npm run
  build && npx prettier --write "src/**/*.{ts,tsx}"` e `uv run pytest -q`.

---

## 0. Viabilidade — as três perguntas, respondidas antes do escopo

### 0.1 Hugging Face: viável, e mais barato do que parece

**Sim, e quase sem código novo.** O download hoje é
`src/delphi_app/setup.py:179` — `pull_model(name)` faz `POST /api/pull` no
Ollama com `{"model": name}` e repassa o progresso. **O Ollama aceita repositório
do Hugging Face como nome de modelo:**

```
ollama pull hf.co/unsloth/Qwen3-4B-GGUF:Q4_K_M
```

Ou seja: o Hugging Face não precisa de cliente de download, de barra de
progresso nova, nem de gestão de cache. Precisa de **duas** coisas:

1. **Busca** — listar o que existe, para a pessoa não digitar o repositório de
   cabeça. A API pública do HF resolve: `GET /api/models?filter=gguf&search=…`
   para os repositórios, `GET /api/models/{repo}` para os arquivos (as
   quantizações estão em `siblings[].rfilename`).
2. **Montagem do nome** — `hf.co/{repo}:{quant}`, e a quantização vem do nome
   do arquivo (`Qwen3-4B-Q4_K_M.gguf` → `Q4_K_M`).

O que **não** é grátis: repositório com licença aceita (`gated: true`) precisa
de token do HF. A tela tem de dizer isso em vez de deixar o pull falhar com
mensagem do Ollama.

### 0.2 Unsloth: não é integração, é um filtro

**O Unsloth não tem registry próprio.** Ele é uma biblioteca de fine-tuning, e
o que existe de "modelo Unsloth" são os GGUF que a organização publica **no
próprio Hugging Face**, em `huggingface.co/unsloth` — inclusive as quantizações
dinâmicas (`UD-Q4_K_XL` e afins), que é o motivo real de alguém querer.

Então "Unsloth" na tela é **`author=unsloth` na mesma busca do HF**. Uma linha
de query, não um segundo integrador. O design mostra os dois como botões
irmãos, e isso está certo do ponto de vista de quem usa — a implementação é que
não deve duplicar.

Se um dia o Unsloth publicar um índice próprio, o ponto de extensão é a mesma
função de busca com outra fonte.

### 0.3 Marketplace gratuito: sim, e já há backend para ele

A plataforma **já tem** um backend genérico OpenAI-compatível —
`src/delphi/backends.py`, provedor `openai-compat`, configurado por
`JUDGE_BASE_URL` + `JUDGE_API_KEY` + `JUDGE_MODEL`. Todo serviço abaixo fala
esse protocolo, então **entrar com qualquer um deles é preencher três campos, não
escrever backend**:

| Serviço | Como entra | O que oferece de graça |
|---|---|---|
| **OpenRouter** | `https://openrouter.ai/api/v1` | agrega dezenas de provedores; vários modelos com sufixo `:free`, com limite de taxa |
| **Groq** | `https://api.groq.com/openai/v1` | camada gratuita generosa, inferência muito rápida |
| **Cerebras** | `https://api.cerebras.ai/v1` | camada gratuita, modelos abertos |
| **HF Inference Providers** | `https://router.huggingface.co/v1` | camada gratuita, roteia para provedores |
| **Together / Mistral / Google AI Studio** | endpoint próprio | camadas gratuitas com limite |

**A recomendação:** OpenRouter como padrão sugerido. Um endereço dá acesso a
muitos modelos, e o `:free` permite testar o Relay inteiro sem cartão.

**Duas ressalvas que a tela tem de carregar, e não são detalhe:**

1. **Agregador não serve para o JÚRI.** A lei do painel exige jurados de
   famílias distintas, e num agregador você não sabe qual provedor atendeu —
   dois "jurados diferentes" podem ser o mesmo peso. Agregador serve para o
   **alvo remoto do roteamento** e para **candidato na Arena**; para o júri, o
   provedor tem de ser declarado.
2. **Camada gratuita costuma treinar com o que você manda.** A plataforma
   promete que `data/` nunca sai; mandar caso de estudo para um `:free` quebra
   essa promessa por fora. A tela precisa dizer isso onde a pessoa escolhe.

### 0.4 O que estas respostas mudam no escopo

- Hugging Face e Unsloth viram **uma** tarefa de busca + **uma** de montagem de
  nome. Não há tarefa de download.
- Marketplace gratuito vira **uma lista de presets** na tela de chaves, sem
  backend novo.
- O **terceiro assento** é o item caro escondido: `group_samples`
  (`src/delphi/stages/judge.py:113`) levanta para `arity ∉ {1,2}`, então três
  modelos no ESTUDO exige protocolo novo de julgamento. Três colunas na Arena
  (conversa) é barato. **Este plano faz o assento III só na conversa**, e a
  tarefa 4 escreve a fronteira.

---
## Estrutura de arquivos

```
src/delphi_app/
  hub.py                      NOVO  busca no Hugging Face + montagem do nome do pull
  hub_api.py                  NOVO  GET /api/hub/search, GET /api/hub/files
  relay_store.py              NOVO  persistência da conversa do relay (JSON, um por sessão)
  relay.py                    MOD   grava cada turno via relay_store
  api.py                      MOD   monta os routers novos
  config.py                   MOD   `energia_por_hora` nos parâmetros

src/delphi/
  routing/custo.py            NOVO  custo local (GPU × tarifa) e remoto (tokens × preço)

frontend/src/shared/ui/
  ChatComposer.tsx            NOVO  o compositor, hoje duplicado nas duas telas
  MessageBubble.tsx           NOVO  a bolha do usuário, hoje em três arquivos
  Field.tsx                   NOVO  rótulo + campo + erro, hoje à mão em 9 arquivos

frontend/src/features/models/           NOVA FEATURE
  api.ts                      busca no hub, tipos
  SeletorDeModelo.tsx         o diálogo com as cinco procedências
  ProcedenciaHub.tsx          a aba Hugging Face / Unsloth

frontend/src/features/arena/
  ArenaPage.tsx               MOD   assentos vazios, começar desabilitado
  components/Assentos.tsx     NOVO  os dois obrigatórios + o opcional

frontend/src/features/relay/
  RelayPage.tsx               MOD   abas, e cai para menos de 200 linhas
  components/Conversa.tsx     NOVO  a aba de conversa
  components/Analytics.tsx    NOVO  a subaba, com limiar retroativo
  components/LinhaDaMensagem.tsx NOVO uma linha da tabela: msg × dificuldade × rota
```

---

# PARTE A — a procedência dos modelos

Entrega isolada: ao fim da Parte A dá para escolher um modelo do Hugging Face
pela interface e ele aparece na lista de instalados. Nada da Parte B ou C é
necessário.

### Task 1: Busca no Hugging Face

**Files:**
- Create: `src/delphi_app/hub.py`
- Test: `tests/test_hub.py`

**Interfaces:**
- Produces: `buscar(consulta: str, autor: str | None = None, limite: int = 20) -> list[Repositorio]`,
  `arquivos(repo: str) -> list[Quantizacao]`,
  `nome_do_pull(repo: str, quant: str) -> str`,
  `Repositorio(id: str, downloads: int, gated: bool)`,
  `Quantizacao(arquivo: str, rotulo: str, bytes: int | None)`

- [ ] **Step 1: Escrever o teste que falha**

```python
# tests/test_hub.py
from delphi_app.hub import nome_do_pull, quantizacao_do_arquivo


def test_o_nome_do_pull_e_o_que_o_ollama_entende():
    """`hf.co/{repo}:{quant}` — o Ollama baixa do Hugging Face com isto.

    E o motivo de o Hugging Face nao precisar de cliente de download proprio:
    `pull_model` ja manda o nome cru para `POST /api/pull` do Ollama, e o
    Ollama resolve o repositorio. Uma string, nao uma integracao.
    """
    assert (
        nome_do_pull("unsloth/Qwen3-4B-GGUF", "Q4_K_M")
        == "hf.co/unsloth/Qwen3-4B-GGUF:Q4_K_M"
    )


def test_a_quantizacao_sai_do_nome_do_arquivo():
    """`Qwen3-4B-Q4_K_M.gguf` -> `Q4_K_M`.

    O HF nao expoe a quantizacao como campo: ela esta no nome do arquivo, por
    convencao do llama.cpp. Ler o nome e o unico caminho, e por isso ele e uma
    funcao com teste em vez de um regex enterrado.
    """
    assert quantizacao_do_arquivo("Qwen3-4B-Q4_K_M.gguf") == "Q4_K_M"
    assert quantizacao_do_arquivo("model.UD-Q4_K_XL.gguf") == "UD-Q4_K_XL"
    assert quantizacao_do_arquivo("qualquer-coisa.gguf") is None
    assert quantizacao_do_arquivo("leiame.md") is None
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_hub.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'delphi_app.hub'`

- [ ] **Step 3: Implementar**

```python
# src/delphi_app/hub.py
"""Busca de GGUF no Hugging Face.

## Por que isto e pequeno

Porque o download NAO passa por aqui. `setup.pull_model` manda o nome cru para
`POST /api/pull` do Ollama, e o Ollama sabe resolver `hf.co/{repo}:{quant}` —
ele baixa, converte e registra sozinho. O que faltava era so DESCOBRIR o nome:
qual repositorio existe, e quais quantizacoes ele publica.

## Unsloth e um autor, nao um integrador

`huggingface.co/unsloth` publica os GGUF (inclusive as quantizacoes dinamicas
`UD-*`), e nao ha registry separado. Entao "Unsloth" na tela e `autor="unsloth"`
nesta mesma busca. Duas fontes na interface, uma no codigo.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import httpx

API = "https://huggingface.co/api"

#: As quantizacoes do llama.cpp, como aparecem no nome do arquivo. `UD-` e o
#: prefixo das dinamicas do Unsloth, e vem antes por ser mais especifico.
_QUANT = re.compile(
    r"\.((?:UD-)?(?:IQ|Q)\d+(?:_[A-Z0-9]+)*|F16|F32|BF16)\.gguf$", re.IGNORECASE
)


@dataclass(frozen=True)
class Repositorio:
    id: str
    downloads: int
    #: Licenca a aceitar no site antes de baixar. Sem token, o pull falha — e a
    #: tela precisa dizer isso ANTES, nao depois.
    gated: bool


@dataclass(frozen=True)
class Quantizacao:
    arquivo: str
    rotulo: str
    bytes: int | None


def quantizacao_do_arquivo(nome: str) -> str | None:
    """`Qwen3-4B-Q4_K_M.gguf` -> `Q4_K_M`. `None` se nao for GGUF quantizado."""
    achado = _QUANT.search(nome)
    return achado.group(1) if achado else None


def nome_do_pull(repo: str, quant: str) -> str:
    """O nome que o Ollama entende. Ver a nota do modulo."""
    return f"hf.co/{repo}:{quant}"


def buscar(
    consulta: str, autor: str | None = None, limite: int = 20
) -> list[Repositorio]:
    """Repositorios com GGUF, ordenados por download."""
    parametros = {
        "filter": "gguf",
        "sort": "downloads",
        "direction": "-1",
        "limit": str(limite),
    }
    if consulta:
        parametros["search"] = consulta
    if autor:
        parametros["author"] = autor

    with httpx.Client(timeout=15) as cliente:
        resp = cliente.get(f"{API}/models", params=parametros)
        resp.raise_for_status()
        bruto = resp.json()

    return [
        Repositorio(
            id=m["id"],
            downloads=int(m.get("downloads") or 0),
            gated=bool(m.get("gated")),
        )
        for m in bruto
        if isinstance(m, dict) and m.get("id")
    ]


def arquivos(repo: str) -> list[Quantizacao]:
    """As quantizacoes publicadas num repositorio, da menor para a maior."""
    with httpx.Client(timeout=15) as cliente:
        resp = cliente.get(f"{API}/models/{repo}")
        resp.raise_for_status()
        bruto = resp.json()

    saida = []
    for irmao in bruto.get("siblings") or []:
        nome = irmao.get("rfilename") or ""
        rotulo = quantizacao_do_arquivo(nome)
        if rotulo:
            saida.append(Quantizacao(arquivo=nome, rotulo=rotulo, bytes=None))
    return sorted(saida, key=lambda q: q.rotulo)
```

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/test_hub.py -v`
Expected: PASS, 2 testes

- [ ] **Step 5: Commit**

```bash
git add src/delphi_app/hub.py tests/test_hub.py
git commit -m "feat(hub): busca de GGUF no Hugging Face

O download nao passa por aqui: \`pull_model\` ja manda o nome cru para o
Ollama, e o Ollama resolve \`hf.co/{repo}:{quant}\` sozinho. O que faltava
era descobrir o nome.

Unsloth e \`autor=unsloth\` nesta mesma busca — nao ha registry separado,
so a organizacao no proprio HF. Duas fontes na tela, uma no codigo."
```

---

### Task 2: As rotas do hub

**Files:**
- Create: `src/delphi_app/hub_api.py`
- Modify: `src/delphi_app/api.py` (monta o router)
- Test: `tests/test_hub_api.py`

**Interfaces:**
- Consumes: `hub.buscar`, `hub.arquivos`, `hub.nome_do_pull` (Task 1)
- Produces: `GET /api/hub/search?q=&author=` → `[{id, downloads, gated}]`;
  `GET /api/hub/files?repo=` → `{repo, gated, quants: [{arquivo, rotulo, pull}]}`

- [ ] **Step 1: Escrever o teste que falha**

```python
# tests/test_hub_api.py
from fastapi import FastAPI
from fastapi.testclient import TestClient

from delphi_app import hub
from delphi_app.hub_api import create_hub_router


def _cliente(monkeypatch, repos=None, quants=None):
    monkeypatch.setattr(hub, "buscar", lambda *a, **k: repos or [])
    monkeypatch.setattr(hub, "arquivos", lambda repo: quants or [])
    app = FastAPI()
    app.include_router(create_hub_router())
    return TestClient(app)


def test_a_busca_devolve_o_repositorio_e_se_ele_e_gated(monkeypatch):
    cliente = _cliente(
        monkeypatch,
        repos=[hub.Repositorio(id="unsloth/Qwen3-4B-GGUF", downloads=900, gated=False)],
    )
    corpo = cliente.get("/api/hub/search?q=qwen").json()
    assert corpo == [
        {"id": "unsloth/Qwen3-4B-GGUF", "downloads": 900, "gated": False}
    ]


def test_cada_quantizacao_ja_vem_com_o_nome_do_pull(monkeypatch):
    """A tela nao monta string.

    Montar `hf.co/{repo}:{quant}` no frontend duplicaria a regra em duas
    linguagens, e a duplicada seria a que ninguem testa.
    """
    cliente = _cliente(
        monkeypatch,
        quants=[hub.Quantizacao(arquivo="Q.Q4_K_M.gguf", rotulo="Q4_K_M", bytes=None)],
    )
    corpo = cliente.get("/api/hub/files?repo=unsloth/Qwen3-4B-GGUF").json()
    assert corpo["quants"][0]["pull"] == "hf.co/unsloth/Qwen3-4B-GGUF:Q4_K_M"


def test_uma_falha_do_hub_e_502_e_nao_500(monkeypatch):
    """O Hugging Face fora do ar nao e o servidor quebrado.

    500 le como "o Delphi caiu" e manda a pessoa procurar no lugar errado.
    """
    import httpx

    def explode(*a, **k):
        raise httpx.ConnectError("sem rede")

    monkeypatch.setattr(hub, "buscar", explode)
    app = FastAPI()
    app.include_router(create_hub_router())
    resp = TestClient(app, raise_server_exceptions=False).get("/api/hub/search?q=x")
    assert resp.status_code == 502
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_hub_api.py -v`
Expected: FAIL — `No module named 'delphi_app.hub_api'`

- [ ] **Step 3: Implementar**

```python
# src/delphi_app/hub_api.py
"""Rotas de busca no Hugging Face.

Somente leitura, e nada daqui baixa nada: quem baixa e `POST /api/pull`, que ja
existia. Estas rotas so descobrem o NOME que aquela rota vai receber.
"""

from __future__ import annotations

import httpx
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from . import hub


class RepositorioSaida(BaseModel):
    id: str
    downloads: int
    gated: bool


class QuantizacaoSaida(BaseModel):
    arquivo: str
    rotulo: str
    #: O nome pronto para `POST /api/pull`. A tela nao monta string.
    pull: str


class ArquivosSaida(BaseModel):
    repo: str
    gated: bool
    quants: list[QuantizacaoSaida]


def create_hub_router() -> APIRouter:
    router = APIRouter(prefix="/api/hub")

    @router.get("/search")
    def buscar(
        q: str = Query(default=""),
        author: str | None = Query(default=None),
    ) -> list[RepositorioSaida]:
        try:
            achados = hub.buscar(q, autor=author)
        except httpx.HTTPError as exc:
            # 502 e nao 500: o Hugging Face fora do ar nao e o Delphi quebrado,
            # e 500 manda a pessoa procurar no lugar errado.
            raise HTTPException(502, f"Hugging Face indisponivel: {exc}")
        return [RepositorioSaida(**vars(r)) for r in achados]

    @router.get("/files")
    def arquivos(repo: str = Query(min_length=3)) -> ArquivosSaida:
        try:
            quants = hub.arquivos(repo)
        except httpx.HTTPError as exc:
            raise HTTPException(502, f"Hugging Face indisponivel: {exc}")
        return ArquivosSaida(
            repo=repo,
            gated=False,
            quants=[
                QuantizacaoSaida(
                    arquivo=q.arquivo,
                    rotulo=q.rotulo,
                    pull=hub.nome_do_pull(repo, q.rotulo),
                )
                for q in quants
            ],
        )

    return router
```

E em `src/delphi_app/api.py`, junto dos outros `include_router`:

```python
from delphi_app.hub_api import create_hub_router
...
    # Busca no Hugging Face. Somente leitura: quem baixa e `POST /api/pull`,
    # que ja existia — o hub so descobre o nome que ele vai receber.
    app.include_router(create_hub_router())
```

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/test_hub_api.py -v && uv run pytest -q`
Expected: PASS, 3 testes novos, suíte inteira verde

- [ ] **Step 5: Commit**

```bash
git add src/delphi_app/hub_api.py src/delphi_app/api.py tests/test_hub_api.py
git commit -m "feat(hub): rotas de busca, com o nome do pull ja montado

A tela nao monta \`hf.co/{repo}:{quant}\`: montar no frontend duplicaria a
regra em duas linguagens, e a duplicada seria a que ninguem testa.

Hugging Face fora do ar e 502, nao 500 — 500 le como \"o Delphi caiu\" e
manda a pessoa procurar no lugar errado."
```

---
### Task 3: O seletor de modelo com as cinco procedências

**Files:**
- Create: `frontend/src/features/models/api.ts`
- Create: `frontend/src/features/models/SeletorDeModelo.tsx`
- Create: `frontend/src/features/models/ProcedenciaHub.tsx`
- Modify: `frontend/src/shared/i18n/dicionario.ts` (namespace `procedencia`)
- Test: `tests/test_frontend_architecture.py` (a lista de procedências não pode divergir)

**Interfaces:**
- Consumes: `GET /api/hub/search`, `GET /api/hub/files` (Task 2), `POST /api/pull` (já existe)
- Produces: `<SeletorDeModelo aberto onFechar onEscolher={(spec: EscolhaDeModelo) => void} />`,
  `type Procedencia = "instalado" | "arquivo" | "huggingface" | "unsloth" | "api"`,
  `type EscolhaDeModelo = { procedencia: Procedencia; nome: string; pull?: string; caminho?: string }`

- [ ] **Step 1: Escrever o teste que falha**

```python
# em tests/test_frontend_architecture.py, no fim
def test_unsloth_e_um_filtro_do_hub_e_nao_um_segundo_integrador():
    """Unsloth nao tem registry proprio.

    O que existe de "modelo Unsloth" sao os GGUF que a organizacao publica no
    proprio Hugging Face — inclusive as quantizacoes dinamicas `UD-*`, que sao
    o motivo real de alguem querer. Nao ha API separada.

    Entao a tela mostra duas procedencias e o codigo tem UMA busca, com
    `author=unsloth`. Se alguem escrever um cliente separado, este teste falha
    — e o custo daquele cliente seria manter dois caminhos que resolvem o
    mesmo repositorio.
    """
    fonte = (SRC / "features/models/ProcedenciaHub.tsx").read_text(encoding="utf-8")
    limpo = _sem_comentario(fonte)

    assert 'author=unsloth' in limpo or '"unsloth"' in limpo, (
        "a procedencia Unsloth deixou de ser um filtro da busca do hub"
    )
    assert "unsloth.ai" not in limpo and "api.unsloth" not in limpo, (
        "apareceu um cliente separado para o Unsloth; ele nao tem registry"
    )
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_frontend_architecture.py::test_unsloth_e_um_filtro_do_hub_e_nao_um_segundo_integrador -v`
Expected: FAIL — `FileNotFoundError: features/models/ProcedenciaHub.tsx`

- [ ] **Step 3: Implementar o cliente**

```ts
// frontend/src/features/models/api.ts
import { json, asPost } from "../../shared/lib/http";

/**
 * As cinco procedências de um modelo.
 *
 * `huggingface` e `unsloth` são a MESMA busca com autor diferente — o Unsloth
 * não tem registry próprio, só a organização no HF. Duas procedências na tela
 * porque a pessoa procura por marca; uma no código porque é um endpoint só.
 */
export type Procedencia =
  | "instalado"
  | "arquivo"
  | "huggingface"
  | "unsloth"
  | "api";

export type EscolhaDeModelo = {
  procedencia: Procedencia;
  /** O rótulo que vai para o assento. */
  nome: string;
  /** Para `huggingface`/`unsloth`: o nome pronto para `POST /api/pull`. */
  pull?: string;
  /** Para `arquivo`: o caminho do `.gguf` no disco. */
  caminho?: string;
};

export type RepositorioDoHub = {
  id: string;
  downloads: number;
  gated: boolean;
};

export type QuantizacaoDoHub = {
  arquivo: string;
  rotulo: string;
  pull: string;
};

export const hubApi = {
  buscar: (q: string, autor?: string) =>
    json<RepositorioDoHub[]>(
      `/api/hub/search?q=${encodeURIComponent(q)}` +
        (autor ? `&author=${encodeURIComponent(autor)}` : "")
    ),

  arquivos: (repo: string) =>
    json<{ repo: string; gated: boolean; quants: QuantizacaoDoHub[] }>(
      `/api/hub/files?repo=${encodeURIComponent(repo)}`
    ),

  /** Reusa `POST /api/pull`, que já existe e já tem progresso. */
  puxar: (nome: string) => json<{ status: string }>("/api/pull", asPost({ name: nome })),
};
```

- [ ] **Step 4: Implementar a aba do hub**

```tsx
// frontend/src/features/models/ProcedenciaHub.tsx
import { useState } from "react";
import { hubApi, type QuantizacaoDoHub, type RepositorioDoHub } from "./api";
import { ActionButton, SearchIcon, StatusBadge } from "../../shared/ui";
import { useT } from "../../shared/i18n";
import { contagem } from "../../shared/lib/format";

/**
 * Hugging Face e Unsloth — a MESMA busca, com `author` diferente.
 *
 * O Unsloth não publica registry: o que existe são os GGUF da organização
 * `huggingface.co/unsloth`, incluindo as quantizações dinâmicas `UD-*`, que são
 * o motivo real de alguém procurar por eles. Um cliente separado manteria dois
 * caminhos resolvendo o mesmo repositório. Há teste para isto.
 */
export function ProcedenciaHub({
  autor,
  aoEscolher,
}: {
  /** `"unsloth"` filtra a busca. `undefined` busca o hub inteiro. */
  autor?: string;
  aoEscolher: (repo: string, quant: QuantizacaoDoHub) => void;
}) {
  const t = useT();
  const [consulta, setConsulta] = useState("");
  const [repos, setRepos] = useState<RepositorioDoHub[] | null>(null);
  const [aberto, setAberto] = useState<string | null>(null);
  const [quants, setQuants] = useState<QuantizacaoDoHub[]>([]);
  const [erro, setErro] = useState<string | null>(null);

  async function procurar() {
    setErro(null);
    try {
      setRepos(await hubApi.buscar(consulta, autor));
    } catch (e) {
      setErro((e as Error).message);
    }
  }

  async function abrir(repo: string) {
    setAberto(repo);
    setErro(null);
    try {
      setQuants((await hubApi.arquivos(repo)).quants);
    } catch (e) {
      setErro((e as Error).message);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <input
          value={consulta}
          onChange={(e) => setConsulta(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") void procurar();
          }}
          placeholder={t.procedencia.placeholderBusca}
          aria-label={t.procedencia.placeholderBusca}
          className="min-w-0 flex-1 rounded-lg border border-default bg-page px-3 py-2 text-sm text-primary placeholder:text-tertiary"
        />
        <ActionButton
          size="md"
          icon={<SearchIcon size={15} />}
          onClick={() => void procurar()}
        >
          {t.procedencia.procurar}
        </ActionButton>
      </div>

      {erro && <p className="text-sm text-invalid-fg">{erro}</p>}

      <ul className="space-y-1">
        {(repos ?? []).map((r) => (
          <li key={r.id}>
            <button
              type="button"
              onClick={() => void abrir(r.id)}
              className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left hover:bg-raised"
            >
              <span className="mono min-w-0 flex-1 truncate text-sm text-primary">
                {r.id}
              </span>
              {/*
                `gated` ANTES do clique, não depois.
                
                Repositório com licença a aceitar precisa de token do HF; sem
                ele o `pull` falha com mensagem do Ollama, três telas adiante
                do lugar onde a pessoa poderia ter entendido.
              */}
              {r.gated && (
                <StatusBadge status="degradado" size="sm">
                  {t.procedencia.precisaAceitar}
                </StatusBadge>
              )}
              <span className="mono flex-none text-2xs text-tertiary">
                {contagem(r.downloads)}
              </span>
            </button>

            {aberto === r.id && (
              <div className="flex flex-wrap gap-2 px-3 pb-3 pt-1">
                {quants.map((q) => (
                  <ActionButton
                    key={q.arquivo}
                    variant="outline"
                    size="sm"
                    onClick={() => aoEscolher(r.id, q)}
                  >
                    {q.rotulo}
                  </ActionButton>
                ))}
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

export default ProcedenciaHub;
```

- [ ] **Step 5: Rodar e ver passar**

Run: `cd frontend && npx tsc -b --force && npm run build && cd .. && uv run pytest -q`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add frontend/src/features/models tests/test_frontend_architecture.py \
        frontend/src/shared/i18n/dicionario.ts
git commit -m "feat(models): as procedencias Hugging Face e Unsloth

Uma busca so, com \`author\` diferente: o Unsloth nao tem registry proprio,
o que existe sao os GGUF da organizacao no proprio HF — inclusive as
quantizacoes dinamicas \`UD-*\`, que sao o motivo real de alguem procurar.
Duas procedencias na tela porque a pessoa procura por marca; uma no codigo
porque e um endpoint so. Ha teste que falha se aparecer um cliente
separado.

\`gated\` aparece ANTES do clique. Repositorio com licenca a aceitar precisa
de token, e sem o aviso o \`pull\` falha com mensagem do Ollama tres telas
adiante do lugar onde daria para entender."
```

---

### Task 4: Os assentos da Arena, e a fronteira do terceiro

**Files:**
- Create: `frontend/src/features/arena/components/Assentos.tsx`
- Modify: `frontend/src/features/arena/ArenaPage.tsx`
- Test: `tests/test_assentos.py`

**Interfaces:**
- Consumes: `SeletorDeModelo`, `EscolhaDeModelo` (Task 3)
- Produces: `<Assentos escolhas onEscolher onLimpar />`, com `escolhas: (EscolhaDeModelo | null)[]` de tamanho 3

- [ ] **Step 1: Escrever o teste que falha**

```python
# tests/test_assentos.py
import pytest

from delphi.stages.judge import group_samples


def test_o_juri_recusa_tres_modelos_e_a_recusa_e_a_fronteira():
    """O terceiro assento vale para a CONVERSA, nao para o estudo.

    `group_samples` aceita aridade 1 (pontual) e 2 (pareado), e levanta para
    qualquer outra. Nao e limitacao acidental: com tres modelos o protocolo de
    julgamento muda — ou vira tres comparacoes pareadas, ou vira ranking, e as
    duas mudam a estatistica do desfecho primario.

    A Arena e o Relay podem ter um terceiro assento porque ali ninguem julga:
    e conversa. O estudo continua em dois, e este teste e onde essa fronteira
    esta escrita — para a proxima pessoa nao "consertar" o `arity` achando que
    e um limite arbitrario.
    """
    with pytest.raises(ValueError, match="arity"):
        group_samples([], ["a", "b", "c"], arity=3)
```

- [ ] **Step 2: Rodar e ver passar imediatamente**

Run: `uv run pytest tests/test_assentos.py -v`
Expected: PASS — este teste documenta um limite que já existe. É o caso raro em
que o teste nasce verde de propósito: ele não pede código novo, ele impede que
alguém apague o limite sem ler o motivo.

- [ ] **Step 3: Implementar os assentos**

```tsx
// frontend/src/features/arena/components/Assentos.tsx
import { ActionButton, ModelSeal, PlusIcon } from "../../../shared/ui";
import { useT } from "../../../shared/i18n";
import type { EscolhaDeModelo } from "../../models/api";

/**
 * Dois assentos obrigatórios e um terceiro opcional.
 *
 * ## O terceiro só vale na conversa
 *
 * `group_samples` (`src/delphi/stages/judge.py`) aceita aridade 1 e 2 e levanta
 * para qualquer outra. Não é limite arbitrário: com três modelos o protocolo de
 * julgamento muda — ou vira três comparações pareadas, ou vira ranking — e as
 * duas mudam a estatística do desfecho primário.
 *
 * Aqui ninguém julga: é conversa. Então o terceiro assento existe, e o estudo
 * continua em dois. `tests/test_assentos.py` guarda a fronteira.
 *
 * ## O vazio é tracejado, o preenchido é sólido
 *
 * Forma, não cor. O assento que falta e o assento que está lá se distinguem
 * pela borda, do mesmo jeito que o modelo A e o B se distinguem pelo selo.
 */
export function Assentos({
  escolhas,
  aoEscolher,
}: {
  escolhas: (EscolhaDeModelo | null)[];
  aoEscolher: (indice: number) => void;
}) {
  const t = useT();
  const chaves = ["a", "b", "c"] as const;

  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-[1fr_1fr_10.5rem]">
      {chaves.map((chave, i) => {
        const escolha = escolhas[i] ?? null;
        const opcional = i === 2;

        if (opcional && !escolha) {
          return (
            <button
              key={chave}
              type="button"
              onClick={() => aoEscolher(i)}
              className="grid place-items-center gap-1 rounded-lg border border-dashed border-default p-4 text-center hover:border-strong"
            >
              <span className="text-2xs font-semibold uppercase tracking-wider text-muted">
                {t.arena.assento(i + 1)}
              </span>
              <span className="text-xs text-tertiary">{t.arena.opcional}</span>
            </button>
          );
        }

        return (
          <div
            key={chave}
            className={`grid content-start gap-2.5 rounded-lg p-4 ${
              escolha
                ? "border border-default bg-sunken"
                : "border border-dashed border-strong"
            }`}
          >
            <div className="flex items-center gap-2.5">
              <ModelSeal modelKey={chave} size={20} />
              <span className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
                {t.arena.assento(i + 1)}
              </span>
            </div>

            {escolha ? (
              <div className="grid gap-0.5">
                <span className="font-heading text-sm font-semibold text-primary">
                  {escolha.nome}
                </span>
                <span className="mono text-2xs text-tertiary">
                  {escolha.procedencia}
                </span>
              </div>
            ) : (
              <span className="text-sm text-secondary">
                {t.arena.nenhumEscolhido}
              </span>
            )}

            <div className="pt-0.5">
              <ActionButton
                variant={escolha ? "outline" : "primary"}
                size="sm"
                icon={escolha ? undefined : <PlusIcon size={14} />}
                onClick={() => aoEscolher(i)}
              >
                {escolha ? t.arena.trocar : t.arena.escolher}
              </ActionButton>
            </div>
          </div>
        );
      })}
    </div>
  );
}

export default Assentos;
```

- [ ] **Step 4: Ligar na ArenaPage, com o Começar desabilitado**

Em `frontend/src/features/arena/ArenaPage.tsx`, no estado vazio:

```tsx
const prontoParaComecar = Boolean(escolhas[0] && escolhas[1]);

<div className="flex flex-wrap items-center gap-3.5 border-t border-subtle pt-5">
  <ActionButton
    size="lg"
    iconAfter={<ChevronRightIcon size={16} />}
    disabled={!prontoParaComecar}
    onClick={comecar}
  >
    {t.arena.comecar}
  </ActionButton>
  {/*
    O motivo do desabilitado fica VISÍVEL, ao lado.

    Botão desabilitado sem motivo escrito é a forma mais cara de dizer não:
    a pessoa clica, nada acontece, e ela procura o erro nela.
  */}
  {!prontoParaComecar && (
    <span className="text-xs text-tertiary">{t.arena.faltaAssentoII}</span>
  )}
</div>
```

- [ ] **Step 5: Verificar**

Run: `cd frontend && npx tsc -b --force && npm run build && cd .. && uv run pytest -q`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add frontend/src/features/arena tests/test_assentos.py \
        frontend/src/shared/i18n/dicionario.ts
git commit -m "feat(arena): dois assentos obrigatorios e um terceiro opcional

O terceiro vale SO na conversa. \`group_samples\` aceita aridade 1 e 2 e
levanta para qualquer outra, e nao e limite arbitrario: com tres modelos o
protocolo de julgamento muda — ou vira tres comparacoes pareadas, ou vira
ranking — e as duas mudam a estatistica do desfecho primario. Aqui ninguem
julga, entao o terceiro assento existe; o estudo continua em dois, e
\`tests/test_assentos.py\` guarda a fronteira para a proxima pessoa nao
\"consertar\" o \`arity\`.

Vazio e tracejado, preenchido e solido: forma, nao cor.

O motivo do Comecar desabilitado fica visivel ao lado. Botao desabilitado
sem motivo escrito e a forma mais cara de dizer nao — a pessoa clica, nada
acontece, e ela procura o erro nela."
```

---
# PARTE B — o Relay como conversa

Entrega isolada: ao fim da Parte B a conversa está limpa, a duplicação entre
Arena e Relay acabou, e a aba Analytics existe vazia dizendo o que virá.

### Task 5: Os primitivos de conversa

**Files:**
- Create: `frontend/src/shared/ui/ChatComposer.tsx`
- Create: `frontend/src/shared/ui/MessageBubble.tsx`
- Modify: `frontend/src/shared/ui/index.ts`
- Modify: `frontend/src/features/arena/ArenaPage.tsx`, `features/relay/RelayPage.tsx`, `features/annotate/components/Annotate.tsx`
- Test: `tests/test_frontend_architecture.py`

**Interfaces:**
- Produces: `<ChatComposer valor onMudar onEnviar ocupado placeholder ariaLabel />`,
  `<MessageBubble>{texto}</MessageBubble>`

- [ ] **Step 1: Escrever o teste que falha**

```python
# em tests/test_frontend_architecture.py, no fim
def test_o_compositor_de_chat_nao_e_escrito_a_mao():
    """A string do compositor estava DUPLICADA caractere por caractere.

    `ArenaPage` e `RelayPage` tinham a mesma:

        flex items-end gap-2 rounded-2xl bg-inverse px-4 py-2.5 shadow-md
        transition-shadow duration-200 focus-within:shadow-lg

    E a bolha da mensagem estava em TRES arquivos. Nao e hipotese de
    manutencao — ja custou: a correcao de `text-white` para `text-action-fg`
    teve de ser feita em quatro lugares, e enquanto isso a bolha ficou branca
    sobre branco no tema escuro.

    O dono e `shared/ui/ChatComposer` e `shared/ui/MessageBubble`.
    """
    donos = {"shared/ui/ChatComposer.tsx", "shared/ui/MessageBubble.tsx"}

    compositor = "rounded-2xl bg-inverse"
    bolha = "rounded-2xl rounded-br-md bg-action"

    ofensores = []
    for arquivo in _fontes("features") + _fontes("app"):
        rel = str(arquivo.relative_to(SRC))
        if rel in donos:
            continue
        texto = _sem_comentario(arquivo.read_text(encoding="utf-8"))
        if compositor in texto:
            ofensores.append(f"{rel}: compositor a mao")
        if bolha in texto:
            ofensores.append(f"{rel}: bolha a mao")

    assert ofensores == [], "primitivo de conversa reinventado em:\n  " + "\n  ".join(
        ofensores
    )
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_frontend_architecture.py::test_o_compositor_de_chat_nao_e_escrito_a_mao -v`
Expected: FAIL, listando `features/arena/ArenaPage.tsx`, `features/relay/RelayPage.tsx` e `features/annotate/components/Annotate.tsx`

- [ ] **Step 3: Implementar o compositor**

```tsx
// frontend/src/shared/ui/ChatComposer.tsx
import { useRef } from "react";
import { ActionButton } from "./ActionButton";
import { SendIcon, SpinnerIcon } from "./Icons";

/**
 * O compositor de conversa. Um só, para as duas telas que conversam.
 *
 * ## Por que ele existe
 *
 * A string estava duplicada caractere por caractere entre `ArenaPage` e
 * `RelayPage`, e a bolha da mensagem estava em três arquivos. Já custou: a
 * correção de `text-white` para `text-action-fg` teve de ser feita em quatro
 * lugares, e enquanto isso a bolha ficou branca sobre branco no tema escuro.
 *
 * ## A superfície é INVERTIDA, e o texto tem de acompanhar
 *
 * `bg-inverse` é claro no tema escuro e escuro no claro — é o que faz o campo
 * de digitação ser a coisa mais presente da tela. Por isso o texto é
 * `text-inverse` e o placeholder é `text-inverse-muted`: os dois invertem
 * junto. `text-primary` aqui some no tema escuro.
 *
 * ## `Enter` envia, `Shift+Enter` quebra linha
 *
 * A convenção de todo chat. Sem ela a pessoa que escreve dois parágrafos manda
 * o primeiro por engano, e o turno já custou dinheiro.
 */
export function ChatComposer({
  valor,
  aoMudar,
  aoEnviar,
  ocupado = false,
  placeholder,
  ariaLabel,
  desabilitado = false,
}: {
  valor: string;
  aoMudar: (v: string) => void;
  aoEnviar: () => void;
  ocupado?: boolean;
  placeholder: string;
  ariaLabel: string;
  desabilitado?: boolean;
}) {
  const campo = useRef<HTMLTextAreaElement | null>(null);

  function enviar() {
    if (!valor.trim() || ocupado || desabilitado) return;
    aoEnviar();
    campo.current?.focus();
  }

  return (
    <div className="flex items-end gap-2 rounded-2xl bg-inverse px-4 py-2.5 shadow-md transition-shadow duration-200 focus-within:shadow-lg">
      <textarea
        ref={campo}
        rows={1}
        value={valor}
        disabled={desabilitado}
        onChange={(e) => aoMudar(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            enviar();
          }
        }}
        placeholder={placeholder}
        aria-label={ariaLabel}
        className="max-h-40 min-w-0 flex-1 resize-none border-0 bg-transparent px-1 py-1.5 text-base leading-relaxed text-inverse outline-none placeholder:text-inverse-muted focus-visible:ring-0"
      />
      <ActionButton
        size="md"
        aria-label={ariaLabel}
        disabled={!valor.trim() || ocupado || desabilitado}
        icon={
          ocupado ? (
            <SpinnerIcon size={16} className="animate-spin" />
          ) : (
            <SendIcon size={16} />
          )
        }
        onClick={enviar}
      />
    </div>
  );
}

export default ChatComposer;
```

- [ ] **Step 4: Implementar a bolha**

```tsx
// frontend/src/shared/ui/MessageBubble.tsx
import type { ReactNode } from "react";

/**
 * A mensagem de quem pergunta. A posição substitui o rótulo.
 *
 * Não há "Você:" escrito em lugar nenhum: alinhado à direita, com o canto
 * inferior direito recortado, é a convenção universal de "isto fui eu". Um
 * rótulo aqui seria a mesma informação dita duas vezes.
 *
 * **`text-action-fg`, nunca `text-white`.** `bg-action` é tinta no claro e
 * `grey-100` no escuro — a ação primária inverte com a superfície para
 * continuar sendo a coisa de maior contraste. `text-white` não inverte, e o
 * resultado no escuro é branco sobre quase-branco: o texto fica lá, mesmo
 * tamanho, mesma posição, invisível. Há teste.
 */
export function MessageBubble({ children }: { children: ReactNode }) {
  return (
    <div className="flex justify-end">
      <p className="m-0 max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-action px-4 py-2.5 text-base leading-relaxed text-action-fg [overflow-wrap:anywhere] sm:max-w-[70%]">
        {children}
      </p>
    </div>
  );
}

export default MessageBubble;
```

- [ ] **Step 5: Trocar os três call sites e reexportar**

Em `frontend/src/shared/ui/index.ts`:

```ts
export { ChatComposer } from "./ChatComposer";
export { MessageBubble } from "./MessageBubble";
```

Em `ArenaPage.tsx`, `RelayPage.tsx` e `annotate/components/Annotate.tsx`,
substituir o bloco escrito à mão por `<ChatComposer …/>` e `<MessageBubble>`.

- [ ] **Step 6: Rodar e ver passar**

Run: `cd frontend && npx tsc -b --force && npm run build && cd .. && uv run pytest -q`
Expected: PASS — o teste do passo 1 fica verde, e nenhum outro quebra

- [ ] **Step 7: Commit**

```bash
git add frontend/src/shared/ui frontend/src/features tests/test_frontend_architecture.py
git commit -m "refactor(ui): o compositor e a bolha viram primitivos

A string do compositor estava duplicada CARACTERE POR CARACTERE entre
\`ArenaPage\` e \`RelayPage\`, e a bolha estava em tres arquivos. Nao e
hipotese de manutencao — ja custou: a correcao de \`text-white\` para
\`text-action-fg\` teve de ser feita em quatro lugares, e enquanto isso a
bolha ficou branca sobre branco no tema escuro.

Entra um teste que falha se qualquer tela reinventar um dos dois."
```

---

### Task 6: As abas do Relay, e a conversa isolada

**Files:**
- Create: `frontend/src/features/relay/components/Conversa.tsx`
- Modify: `frontend/src/features/relay/RelayPage.tsx` (cai para < 200 linhas)
- Test: `tests/test_frontend_architecture.py`

**Interfaces:**
- Consumes: `ChatComposer`, `MessageBubble` (Task 5), `useRelay` (existe)
- Produces: `<Conversa turnos limiar remotoLabel aoEnviar ocupado />`

- [ ] **Step 1: Escrever o teste que falha**

```python
# em tests/test_frontend_architecture.py, no fim
def test_a_pagina_do_relay_nao_volta_a_ser_um_arquivo_unico():
    """`RelayPage.tsx` tinha 564 linhas e CINCO componentes internos.

    Metade era composicao que pertence a arquivos proprios: a conversa, a
    subaba de analytics, a abertura, a vista de um turno. Um arquivo desse
    tamanho e onde a proxima mudanca de layout se esconde — e onde um agente
    de traducao parou no meio, deixando componentes-filhos exigindo uma prop
    que o pai nao passava.

    O limite e generoso de proposito: 200 linhas ainda cabem numa leitura.
    """
    fonte = (SRC / "features/relay/RelayPage.tsx").read_text(encoding="utf-8")
    linhas = len(fonte.splitlines())
    assert linhas < 200, f"RelayPage voltou a ter {linhas} linhas"
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_frontend_architecture.py::test_a_pagina_do_relay_nao_volta_a_ser_um_arquivo_unico -v`
Expected: FAIL — `RelayPage voltou a ter 564 linhas`

- [ ] **Step 3: Extrair a conversa**

```tsx
// frontend/src/features/relay/components/Conversa.tsx
import {
  ActionButton,
  ChatComposer,
  CopyIcon,
  MessageBubble,
  StatusBadge,
  UndoIcon,
} from "../../../shared/ui";
import { useT, type Dicionario } from "../../../shared/i18n";
import type { Turno } from "../useRelay";

/**
 * A aba de conversa. Só se lê a conversa e a rota.
 *
 * ## O que saiu daqui
 *
 * Nota, limiar e custo foram para a subaba Analytics. Eram três leituras
 * numéricas no meio de um chat, e ninguém lê número enquanto conversa — quem
 * quer a medição vai buscá-la, e quem quer conversar não tropeça nela.
 *
 * ## O filete diz QUEM ENTREGOU
 *
 * `solid` quando o local entregou, `dashed` quando o remoto entregou. É a mesma
 * gramática do `ModelSeal` e do trilho da Arena: forma separa séries, cor não.
 *
 * O âmbar aparece num caso só, e é epistêmico: o roteador mandou para o remoto
 * e a entrega ficou local, porque não havia credencial. A decisão e a entrega
 * discordaram, e esconder isso faria a fita mentir sobre o que o roteador fez.
 */
export function Conversa({
  turnos,
  remotoLabel,
  aoEnviar,
  ocupado,
  texto,
  aoMudarTexto,
  aoCopiar,
  aoRefazer,
}: {
  turnos: Turno[];
  remotoLabel: string | null;
  aoEnviar: () => void;
  ocupado: boolean;
  texto: string;
  aoMudarTexto: (v: string) => void;
  aoCopiar: (t: Turno) => void;
  aoRefazer: (t: Turno) => void;
}) {
  const t = useT();

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="min-h-0 flex-1 space-y-5 overflow-y-auto scrollbar-thin p-5">
        {turnos.map((turno) => (
          <article key={turno.id} className="grid min-w-0 gap-3">
            <MessageBubble>{turno.question}</MessageBubble>

            <div
              className={`grid min-w-0 gap-2.5 border-l-2 pl-4 ${
                turno.destino === "remote"
                  ? "border-dashed border-tertiary"
                  : "border-solid border-tertiary"
              }`}
            >
              <div className="flex flex-wrap items-center gap-2.5">
                <StatusBadge
                  status={turno.divergiu ? "degradado" : "dado"}
                  size="sm"
                  title={motivo(turno, t, remotoLabel)}
                >
                  {rotulo(turno, t)}
                </StatusBadge>
                <span className="text-2xs text-tertiary">
                  {turno.divergiu ? t.relay.semCredencialNota : t.relay.notaRota}
                </span>
              </div>

              <p className="m-0 max-w-[80ch] whitespace-pre-wrap text-base leading-relaxed text-primary [overflow-wrap:anywhere]">
                {turno.answer}
              </p>

              <div className="flex flex-wrap items-center gap-1.5">
                <ActionButton
                  variant="ghost"
                  size="sm"
                  icon={<CopyIcon size={14} />}
                  onClick={() => aoCopiar(turno)}
                >
                  {t.relay.copiar}
                </ActionButton>
                <ActionButton
                  variant="ghost"
                  size="sm"
                  icon={<UndoIcon size={14} />}
                  onClick={() => aoRefazer(turno)}
                >
                  {t.relay.refazerNoOutro}
                </ActionButton>
              </div>
            </div>
          </article>
        ))}
      </div>

      <div className="flex-none p-5 pt-0">
        <ChatComposer
          valor={texto}
          aoMudar={aoMudarTexto}
          aoEnviar={aoEnviar}
          ocupado={ocupado}
          placeholder={t.relay.perguntarPronto}
          ariaLabel={t.relay.enviar}
        />
      </div>
    </div>
  );
}

function rotulo(turno: Turno, t: Dicionario): string {
  if (turno.divergiu) return t.relay.roteouRemotoEntregouLocal;
  return turno.destino === "remote"
    ? t.relay.remotoEntregou
    : t.relay.localEntregou;
}

function motivo(turno: Turno, t: Dicionario, remoto: string | null): string {
  if (turno.divergiu) return t.relay.semCredencialDica;
  return t.relay.dificuldadeContraLimiar(
    turno.rota?.confidence ?? 0,
    turno.rota?.threshold ?? 0,
    remoto ?? ""
  );
}

export default Conversa;
```

- [ ] **Step 4: `RelayPage` vira só composição**

```tsx
// o miolo de RelayPage.tsx
const [aba, setAba] = useState<"conversa" | "analytics">("conversa");

<SegmentedControl
  ariaLabel={t.relay.aba}
  value={aba}
  onChange={(v) => setAba(v === "analytics" ? "analytics" : "conversa")}
  options={[
    { value: "conversa", label: t.relay.abaConversa },
    { value: "analytics", label: t.relay.abaAnalytics },
  ]}
/>

{aba === "conversa" ? (
  <Conversa {...} />
) : (
  <Analytics turnos={turnos} limiar={limiar} aoMudarLimiar={setLimiar} />
)}
```

- [ ] **Step 5: Verificar**

Run: `cd frontend && npx tsc -b --force && npm run build && cd .. && uv run pytest -q`
Expected: PASS, e o teste do passo 1 verde

- [ ] **Step 6: Commit**

```bash
git add frontend/src/features/relay tests/test_frontend_architecture.py \
        frontend/src/shared/i18n/dicionario.ts
git commit -m "refactor(relay): abas, e a conversa em arquivo proprio

Nota, limiar e custo sairam da conversa e foram para a subaba Analytics.
Eram tres leituras numericas no meio de um chat, e ninguem le numero
enquanto conversa: quem quer a medicao vai busca-la, quem quer conversar
nao tropeca nela.

O filete diz QUEM ENTREGOU — solido para o local, tracejado para o remoto.
Mesma gramatica do \`ModelSeal\`: forma separa series, cor nao. O ambar
aparece num caso so, e e epistemico: o roteador mandou para o remoto e a
entrega ficou local por falta de credencial.

\`RelayPage\` sai de 564 linhas para menos de 200, com teste no limite."
```

---
# PARTE C — a subaba Analytics

Entrega isolada: ao fim da Parte C a conversa do Relay sobrevive a um F5, o
limiar reescreve a coluna de rota sem gerar nada, e o custo aparece com a
ressalva de que é estimativa.

### Task 7: Persistir a conversa do Relay

**Files:**
- Create: `src/delphi_app/relay_store.py`
- Modify: `src/delphi_app/relay.py`
- Test: `tests/test_relay_store.py`

**Interfaces:**
- Produces: `RelayStore(diretorio: Path)`, `.gravar(sessao: str, turno: dict) -> None`,
  `.ler(sessao: str) -> list[dict]`, `.listar() -> list[str]`

- [ ] **Step 1: Escrever o teste que falha**

```python
# tests/test_relay_store.py
import pytest

from delphi_app.relay_store import RelayStore


def test_o_turno_guarda_a_NOTA_e_nao_so_a_rota(tmp_path):
    """A nota e o que torna o limiar retroativo possivel.

    Guardar so "escalou / nao escalou" faria a subaba Analytics ter de gerar de
    novo para responder "e se o limiar fosse 0,7?" — e gerar de novo custa
    dinheiro e muda a resposta, porque o modelo nao e deterministico.

    Com a nota guardada, mover o limiar e uma comparacao: `nota < limiar`.
    Nenhuma chamada, nenhum custo, e a mesma conversa.
    """
    store = RelayStore(tmp_path)
    store.gravar("s1", {"id": "t1", "confidence": 0.26, "threshold": 0.5,
                        "escalate": False, "question": "q", "answer": "a"})

    guardado = store.ler("s1")
    assert guardado[0]["confidence"] == 0.26


def test_uma_sessao_com_nome_hostil_e_recusada(tmp_path):
    """`../` no nome da sessao escreveria fora do diretorio.

    E a mesma guarda de `run_lookup.abrir_run`, pelo mesmo motivo: esta e uma
    familia de rotas que ESCREVE.
    """
    store = RelayStore(tmp_path)
    for ruim in ("..", "../fora", "a/b", ".oculto"):
        with pytest.raises(ValueError):
            store.gravar(ruim, {"id": "t"})


def test_ler_uma_sessao_que_nao_existe_devolve_lista_vazia(tmp_path):
    """Sessao nova nao e erro: e uma conversa que ainda nao comecou."""
    assert RelayStore(tmp_path).ler("nunca-existiu") == []
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_relay_store.py -v`
Expected: FAIL — `No module named 'delphi_app.relay_store'`

- [ ] **Step 3: Implementar**

```python
# src/delphi_app/relay_store.py
"""Persistencia da conversa do relay. JSONL, um arquivo por sessao.

## Por que persistir

O relay nao guardava nada: a conversa vivia na memoria do navegador e sumia num
F5. Isso bastava enquanto a tela so mostrava o turno atual. A subaba Analytics
muda o requisito — ela le a conversa INTEIRA, recalcula rota com outro limiar e
soma custo — e nada disso existe se o historico morre com a aba.

## Por que JSONL e nao o `SessionStore`

`sessions.py` grava um JSON por sessao, reescrito inteiro a cada turno. Aqui o
acesso e append-only e a leitura e sempre integral; JSONL evita reescrever a
conversa a cada turno e sobrevive a uma interrupcao no meio — a linha truncada
se perde, as anteriores nao.

## A nota vai junto, e e o ponto

`confidence` guardado e o que faz o limiar da Analytics ser retroativo: mover o
controle vira `nota < limiar`, sem chamar nada. Guardar so a decisao obrigaria
a gerar de novo para responder "e se fosse 0,7?" — o que custa dinheiro e muda
a resposta, porque o modelo nao e deterministico.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

_SEGURO = re.compile(r"^[A-Za-z0-9_-]+$")


class RelayStore:
    def __init__(self, diretorio: Path) -> None:
        self._dir = Path(diretorio)

    def _caminho(self, sessao: str) -> Path:
        # A mesma guarda de `run_lookup.abrir_run`, pelo mesmo motivo: esta e
        # uma familia de rotas que ESCREVE, e `../` sairia do diretorio.
        if not _SEGURO.match(sessao):
            raise ValueError(f"Identificador de sessao invalido: {sessao!r}")
        return self._dir / f"{sessao}.jsonl"

    def gravar(self, sessao: str, turno: dict) -> None:
        caminho = self._caminho(sessao)
        caminho.parent.mkdir(parents=True, exist_ok=True)
        with caminho.open("a", encoding="utf-8") as saida:
            saida.write(json.dumps(turno, ensure_ascii=False) + "\n")

    def ler(self, sessao: str) -> list[dict]:
        caminho = self._caminho(sessao)
        try:
            bruto = caminho.read_text(encoding="utf-8")
        except FileNotFoundError:
            # Sessao nova nao e erro: e uma conversa que ainda nao comecou.
            return []

        saida = []
        for linha in bruto.splitlines():
            if not linha.strip():
                continue
            try:
                saida.append(json.loads(linha))
            except json.JSONDecodeError:
                # Linha truncada por interrupcao no meio da escrita. As
                # anteriores continuam validas, e derrubar a leitura inteira
                # por causa da ultima perderia a conversa toda.
                continue
        return saida

    def listar(self) -> list[str]:
        if not self._dir.is_dir():
            return []
        return sorted(p.stem for p in self._dir.glob("*.jsonl"))
```

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/test_relay_store.py -v`
Expected: PASS, 3 testes

- [ ] **Step 5: Commit**

```bash
git add src/delphi_app/relay_store.py tests/test_relay_store.py
git commit -m "feat(relay): a conversa passa a sobreviver a um F5

O relay nao guardava nada — a conversa vivia na memoria do navegador. Isso
bastava enquanto a tela so mostrava o turno atual; a subaba Analytics muda
o requisito, porque ela le a conversa INTEIRA.

A NOTA vai junto, e e o ponto: \`confidence\` guardado e o que faz o limiar
ser retroativo. Guardar so a decisao obrigaria a gerar de novo para
responder \"e se fosse 0,7?\" — o que custa dinheiro E muda a resposta,
porque o modelo nao e deterministico.

JSONL e nao JSON reescrito: append-only, e uma interrupcao no meio perde a
ultima linha em vez da conversa."
```

---

### Task 8: O limiar retroativo

**Files:**
- Create: `src/delphi/routing/retroativo.py`
- Test: `tests/test_retroativo.py`

**Interfaces:**
- Consumes: os turnos de `RelayStore.ler` (Task 7)
- Produces: `reroteia(turnos: list[dict], limiar: float) -> list[Rota]`,
  `Rota(id: str, confidence: float | None, escalate: bool, divergiu: bool)`

- [ ] **Step 1: Escrever o teste que falha**

```python
# tests/test_retroativo.py
from delphi.routing.retroativo import reroteia


def test_mover_o_limiar_reescreve_a_rota_sem_gerar_nada():
    """A pergunta da subaba: "e se o limiar fosse outro?".

    Ela e respondivel porque a NOTA esta guardada. Com limiar 0,5 duas das tres
    mensagens ficam locais; com 0,2, so uma.
    """
    turnos = [
        {"id": "t1", "confidence": 0.26},
        {"id": "t2", "confidence": 0.76},
        {"id": "t3", "confidence": 0.10},
    ]

    em_meio = [r.escalate for r in reroteia(turnos, 0.5)]
    assert em_meio == [True, False, True]

    em_baixo = [r.escalate for r in reroteia(turnos, 0.2)]
    assert em_baixo == [False, False, True]


def test_abstencao_escala_por_precaucao_em_qualquer_limiar():
    """Sem nota nao ha o que comparar, e "sem nota" nao e "nota zero".

    Zero e "a resposta e ruim"; ausencia e "o juiz nao disse". Escalar por
    precaucao e a leitura conservadora, e ela nao depende do limiar.
    """
    turnos = [{"id": "t1", "confidence": None}]
    assert reroteia(turnos, 0.9)[0].escalate is True
    assert reroteia(turnos, 0.0)[0].escalate is True


def test_a_divergencia_e_marcada_quando_a_entrega_contradiz_a_decisao():
    """Escalou e entregou local: sem credencial remota.

    A fita e a tabela leem a DECISAO, nao a entrega — senao a alternancia
    sumiria exatamente quando o roteador estava trabalhando. Mas a divergencia
    e informacao, e ela e marcada.
    """
    turnos = [{"id": "t1", "confidence": 0.9, "entregue_por": "local"}]
    rota = reroteia(turnos, 0.5)[0]
    assert rota.escalate is True
    assert rota.divergiu is True
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_retroativo.py -v`
Expected: FAIL — `No module named 'delphi.routing.retroativo'`

- [ ] **Step 3: Implementar**

```python
# src/delphi/routing/retroativo.py
"""Recalcular a rota de uma conversa ja acontecida, com outro limiar.

## O que isto e, e o que nao e

E uma pergunta contrafactual: "com limiar 0,7, quantas mensagens teriam ficado
locais?". A resposta sai da NOTA guardada por turno — uma comparacao, sem
chamada nenhuma.

E NAO e uma reexecucao. As respostas na tela continuam sendo as que foram
geradas com o limiar original. Mover o controle reescreve a coluna de rota e as
barras de custo; nao reescreve o que os modelos disseram. A tela precisa dizer
isso, senao a leitura vira "o Delphi refez a conversa", que e falso e caro.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Rota:
    id: str
    confidence: float | None
    escalate: bool
    #: A decisao foi escalar e a entrega ficou local — sem credencial remota.
    divergiu: bool


def reroteia(turnos: list[dict], limiar: float) -> list[Rota]:
    saida = []
    for turno in turnos:
        nota = turno.get("confidence")

        if nota is None:
            # Sem nota nao ha o que comparar, e "sem nota" nao e "nota zero":
            # zero e "a resposta e ruim", ausencia e "o juiz nao disse".
            # Escalar por precaucao e a leitura conservadora, e ela nao depende
            # do limiar.
            escalar = True
        else:
            escalar = float(nota) < limiar

        divergiu = escalar and turno.get("entregue_por") == "local"
        saida.append(
            Rota(
                id=str(turno.get("id", "")),
                confidence=None if nota is None else float(nota),
                escalate=escalar,
                divergiu=divergiu,
            )
        )
    return saida
```

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/test_retroativo.py -v`
Expected: PASS, 3 testes

- [ ] **Step 5: Commit**

```bash
git add src/delphi/routing/retroativo.py tests/test_retroativo.py
git commit -m "feat(routing): limiar retroativo, sem gerar nada

Uma pergunta contrafactual — \"com limiar 0,7, quantas teriam ficado
locais?\" — respondida pela NOTA guardada. Uma comparacao, sem chamada.

E NAO e reexecucao: as respostas na tela continuam sendo as que foram
geradas com o limiar original. Mover o controle reescreve a coluna de rota
e o custo, nao o que os modelos disseram, e a tela tem de dizer isso: a
leitura \"o Delphi refez a conversa\" e falsa e cara.

Abstencao escala em qualquer limiar. Sem nota nao ha o que comparar, e
\"sem nota\" nao e \"nota zero\" — zero e \"a resposta e ruim\", ausencia e
\"o juiz nao disse\"."
```

---

### Task 9: O custo, e a palavra que a tela não usa

**Files:**
- Create: `src/delphi/routing/custo.py`
- Modify: `src/delphi_app/config.py` (`energia_por_hora`)
- Test: `tests/test_custo.py`

**Interfaces:**
- Produces: `custo_local(segundos_gpu: float, tarifa_por_hora: float) -> float`,
  `custo_remoto(tokens_entrada: int, tokens_saida: int, preco: PrecoPorMilhao) -> float`,
  `PrecoPorMilhao(entrada: float, saida: float)`

- [ ] **Step 1: Escrever o teste que falha**

```python
# tests/test_custo.py
from delphi.routing.custo import PrecoPorMilhao, custo_local, custo_remoto


def test_o_custo_local_e_tempo_de_gpu_vezes_tarifa():
    """42 s a R$ 0,80/h."""
    assert custo_local(42, 0.80) == round(42 / 3600 * 0.80, 6)


def test_o_custo_remoto_separa_entrada_de_saida():
    """Os dois precos sao diferentes em todo provedor, e a saida custa mais.

    Somar tudo com um preco unico erra por um fator de 3 a 5 numa conversa
    tipica, onde a entrada cresce a cada turno e a saida nao.
    """
    preco = PrecoPorMilhao(entrada=0.15, saida=0.60)
    assert custo_remoto(1_000_000, 0, preco) == 0.15
    assert custo_remoto(0, 1_000_000, preco) == 0.60


def test_sem_tarifa_configurada_o_custo_local_e_None_e_nao_zero():
    """Zero afirmaria que rodar local nao custa nada.

    Custa: custa GPU e tempo. `None` diz "nao medido", que e a verdade, e a
    tela desenha o `—` de medida ausente em vez de uma barra vazia que le como
    "de graca".
    """
    assert custo_local(42, 0.0) is None
    assert custo_local(42, None) is None
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_custo.py -v`
Expected: FAIL — `No module named 'delphi.routing.custo'`

- [ ] **Step 3: Implementar**

```python
# src/delphi/routing/custo.py
"""Custo de um turno: o local em energia, o remoto em chamada.

## A palavra que esta tela nao usa e "fatura"

O custo local e ESTIMATIVA: tempo de GPU vezes uma tarifa de energia que a
pessoa digitou. Nao contabiliza depreciacao, refrigeracao, nem o custo de
oportunidade da maquina ocupada. Chamar isso de fatura seria dar precisao que o
numero nao tem, e a comparacao "1/40 do custo do remoto" ficaria com aparencia
de medicao quando e uma ordem de grandeza.

A ordem de grandeza e util — e o que responde "vale a pena manter local?" — e a
tela tem de entregar isso como ordem de grandeza.

## Entrada e saida tem precos diferentes

Em todo provedor, e a saida custa de 3 a 5 vezes mais. Somar com um preco unico
erra por essa margem numa conversa, onde a entrada cresce a cada turno (o
contexto inteiro reenviado) e a saida nao.
"""

from __future__ import annotations

from dataclasses import dataclass

SEGUNDOS_POR_HORA = 3600


@dataclass(frozen=True)
class PrecoPorMilhao:
    """Preco por milhao de tokens, como todo provedor publica."""

    entrada: float
    saida: float


def custo_local(segundos_gpu: float, tarifa_por_hora: float | None) -> float | None:
    """Energia consumida, ou `None` se nao houver tarifa configurada.

    `None` e nao zero: zero afirmaria que rodar local nao custa nada, e custa —
    custa GPU e tempo. `None` diz "nao medido", que e a verdade, e a tela
    desenha o `—` de medida ausente em vez de uma barra que le como "de graca".
    """
    if not tarifa_por_hora:
        return None
    return round(segundos_gpu / SEGUNDOS_POR_HORA * tarifa_por_hora, 6)


def custo_remoto(
    tokens_entrada: int, tokens_saida: int, preco: PrecoPorMilhao
) -> float:
    return round(
        tokens_entrada / 1_000_000 * preco.entrada
        + tokens_saida / 1_000_000 * preco.saida,
        6,
    )
```

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/test_custo.py -v`
Expected: PASS, 3 testes

- [ ] **Step 5: Commit**

```bash
git add src/delphi/routing/custo.py src/delphi_app/config.py tests/test_custo.py
git commit -m "feat(routing): custo local e remoto, e a palavra que a tela nao usa

O custo local e ESTIMATIVA — tempo de GPU vezes uma tarifa que a pessoa
digitou. Nao contabiliza depreciacao nem refrigeracao. Chamar de fatura
daria precisao que o numero nao tem, e a comparacao \"1/40 do custo do
remoto\" ficaria com cara de medicao quando e ordem de grandeza. A ordem de
grandeza e util; e ela que responde \"vale manter local?\".

Sem tarifa o custo e \`None\`, nao zero: zero afirmaria que rodar local nao
custa nada.

Entrada e saida tem precos diferentes em todo provedor, e a saida custa de
3 a 5 vezes mais. Somar com preco unico erra por essa margem numa conversa,
onde a entrada cresce a cada turno e a saida nao."
```

---

### Task 10: A subaba Analytics

**Files:**
- Create: `frontend/src/features/relay/components/Analytics.tsx`
- Create: `frontend/src/features/relay/components/LinhaDaMensagem.tsx`
- Modify: `frontend/src/shared/i18n/dicionario.ts`

**Interfaces:**
- Consumes: `reroteia` via `GET /api/relay/{sessao}/rotas?limiar=` (Task 8), custo (Task 9)
- Produces: `<Analytics turnos limiar aoMudarLimiar />`

- [ ] **Step 1: A linha da tabela**

```tsx
// frontend/src/features/relay/components/LinhaDaMensagem.tsx
import { StatusBadge } from "../../../shared/ui";
import { useT } from "../../../shared/i18n";

/**
 * Uma mensagem: o texto, a dificuldade contra o limiar, e a rota.
 *
 * ## O trilho é a mesma ideia do `IntervalBar`
 *
 * Uma posição contra uma linha de referência. Lá o nulo é 50%, aqui é o limiar;
 * lá a pergunta é "o intervalo cruza o nulo?", aqui é "a dificuldade passou do
 * limiar?". A gramática visual é a mesma de propósito: quem aprendeu a ler uma
 * já sabe ler a outra.
 *
 * ## O ponto é CHEIO quando ficou local
 *
 * Forma, não cor: cheio = local entregou, vazado = remoto entregou. É a mesma
 * distinção do `ModelSeal`. A borda âmbar aparece só na divergência, e ali é
 * estado epistêmico — a decisão e a entrega discordaram.
 */
export function LinhaDaMensagem({
  texto,
  dificuldade,
  limiar,
  escalou,
  divergiu,
}: {
  texto: string;
  dificuldade: number | null;
  limiar: number;
  escalou: boolean;
  divergiu: boolean;
}) {
  const t = useT();
  const posicao = dificuldade === null ? null : `${dificuldade * 100}%`;

  return (
    <div className="grid grid-cols-1 items-center gap-2 border-b border-subtle px-5 py-3 sm:grid-cols-[minmax(0,1fr)_13rem_10.5rem]">
      <span className="min-w-0 pr-5 text-sm text-primary [overflow-wrap:anywhere]">
        {texto}
      </span>

      {/* O trilho. Ver a nota do módulo. */}
      <div className="relative mr-5 h-6" aria-hidden="true">
        <span className="absolute inset-x-0 top-1/2 h-px -translate-y-1/2 bg-pressed" />
        <span
          className="absolute inset-y-0 w-px bg-tertiary"
          style={{ left: `${limiar * 100}%` }}
        />
        {posicao !== null && (
          <span
            className={`absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-[1.5px] ${
              divergiu
                ? "border-degraded-dot bg-transparent"
                : escalou
                  ? "border-[color:var(--text-primary)] bg-transparent"
                  : "border-[color:var(--text-primary)] bg-[color:var(--text-primary)]"
            }`}
            style={{ left: posicao }}
          />
        )}
      </div>

      <StatusBadge status={divergiu ? "degradado" : "dado"} size="sm">
        {divergiu
          ? t.relay.roteouRemotoEntregouLocal
          : escalou
            ? t.relay.papelRemoto
            : t.relay.papelLocal}
      </StatusBadge>
    </div>
  );
}

export default LinhaDaMensagem;
```

- [ ] **Step 2: A subaba, com a frase que responde**

```tsx
// o miolo de Analytics.tsx
<h3 className="balance max-w-[46ch] font-heading text-xl font-semibold text-primary">
  {t.relay.resumo(locais, total, razaoDeCusto)}
</h3>

{/*
  A RESSALVA vem colada no controle, não num rodapé.

  Mover o limiar reescreve a rota e o custo; NÃO reescreve o que os modelos
  disseram. Sem a frase, a leitura vira "o Delphi refez a conversa" — falsa, e
  cara se alguém acreditar.
*/}
<div className="flex flex-wrap items-center gap-4 p-5 pt-4">
  <div className="flex items-center gap-3 rounded-lg border border-default bg-sunken px-3.5 py-2">
    <span className="text-xs text-secondary">{t.relay.limiarRotulo}</span>
    <input
      type="range"
      min={0}
      max={1}
      step={0.01}
      value={limiar}
      onChange={(e) => aoMudarLimiar(Number(e.target.value))}
      aria-label={t.relay.limiarAriaLabel}
      className="w-32"
    />
    <span className="mono text-sm font-semibold tabular-nums text-primary">
      {limiar.toFixed(2)}
    </span>
  </div>
  <span className="max-w-[46ch] text-xs leading-relaxed text-tertiary">
    {t.relay.limiarRetroativoRessalva}
  </span>
</div>
```

- [ ] **Step 3: Verificar**

Run: `cd frontend && npx tsc -b --force && npm run build && cd .. && uv run pytest -q`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add frontend/src/features/relay frontend/src/shared/i18n/dicionario.ts
git commit -m "feat(relay): a subaba Analytics, com limiar retroativo

Uma pergunta so: ate onde vale usar o local. A frase responde, as duas
barras mostram o custo, e a tabela da uma linha por mensagem.

O trilho e a mesma ideia do \`IntervalBar\` — uma posicao contra uma linha
de referencia. La o nulo e 50%, aqui e o limiar. A gramatica visual e a
mesma de proposito: quem aprendeu a ler uma ja sabe ler a outra.

Ponto cheio = local entregou, vazado = remoto. Forma, nao cor. Borda ambar
so na divergencia, e ali e estado epistemico.

A ressalva do retroativo fica COLADA no controle, nao num rodape: sem ela a
leitura vira \"o Delphi refez a conversa\", que e falsa e cara se alguem
acreditar."
```

---

## Self-review

**Cobertura do design.** Tela 01 (Arena vazia, assentos, cinco procedências,
Começar desabilitado) → Tasks 1–4. Tela 02 (Relay conversa, abas, filete,
Copiar/Refazer) → Tasks 5–6. Tela 03 (Analytics, frase, barras de custo, tabela,
limiar) → Tasks 7–10.

**Duas coisas do design que este plano NÃO faz, e por quê:**

1. **"Conectar API" como procedência de CANDIDATO.** Hoje o modelo remoto só
   existe como juiz e como alvo do roteamento; o candidato da Arena é sempre
   Ollama. Pôr um modelo remoto como candidato exige o `Orchestrator` aceitar um
   backend não-Ollama por assento, e isso é um subsistema — não uma tarefa. A
   procedência aparece na tela desabilitada, com o motivo escrito.
2. **"Exportar rodada".** Depende do formato do pacote de exportação, que já
   está desenhado no plano de armazenamento
   (`docs/superpowers/plans/2026-08-26-armazenamento-de-conversas-e-ativos.md`).
   Fazer um exportador ad-hoc aqui criaria um segundo formato.

**Consistência de tipos.** `EscolhaDeModelo` (Task 3) é consumida por `Assentos`
(Task 4). `Rota` (Task 8) tem os mesmos campos que `LinhaDaMensagem` (Task 10)
consome. `RelayStore.ler` (Task 7) devolve os `dict` que `reroteia` (Task 8) lê,
e o campo é `confidence` nos dois.

**Risco maior:** a Parte C depende de o turno guardar `confidence` e
`entregue_por`. Se a Task 7 for executada sem a Task 8 em mente, o formato do
turno sai incompleto e a Parte C fica sem dado. As duas tarefas dizem os nomes
dos campos.
