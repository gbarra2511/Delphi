# Arena, Relay e a procedência dos modelos — Implementation Plan

> **HISTÓRICO — NÃO EXECUTAR COMO PLANO ATUAL.** A implementação foi incorporada
> e a superfície Relay passou a ser Routing. Alguns comandos, estimativas de
> custo e nomes abaixo descrevem o estado de 2026-08-27. Consulte
> `docs/POC-AO-VIVO.md`, `docs/ONTOLOGIA.md` e o código atual.

> A instrução original para agentes era executar as tarefas marcadas com
> checkbox. Ela também é histórica e não se aplica ao estado atual.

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

### 0.2 Unsloth: fora de escopo — não há o que integrar

**Descartado.** O Unsloth não tem registry próprio nem API de catálogo: é uma
biblioteca de fine-tuning, e o que existe de "modelo Unsloth" são GGUF
publicados **dentro do Hugging Face**. Não há segunda fonte para conectar, então
não há procedência "Unsloth" na tela — quem quer os pesos daquela organização
digita o nome dela na busca do HF, como faria com qualquer outro autor.

O que sobra de concreto é o **prefixo `UD-`** das quantizações dinâmicas, que o
leitor de nome de arquivo precisa reconhecer para não devolver `None`. Isso é
uma linha de regex em `hub.py`, não uma integração.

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

- Hugging Face vira **uma** tarefa de busca + **uma** de montagem de nome. Não
  há tarefa de download, e não há segunda procedência de hub.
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
  ProcedenciaHub.tsx          a aba Hugging Face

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

### Task 1: Busca no Hugging Face — ✅ FEITA (2026-08-27)

> Implementada com uma diferença: o separador antes da quantização é
> `[.\-_]`, não só `.` — `Meta-Llama-3.1-8B-Instruct-Q8_0.gguf` usa hífen, que é
> a convenção mais comum, e a versão do plano devolvia `None` para ela. A
> ordenação por tamanho virou `peso_da_quantizacao`, com teste próprio.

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

## Ha UMA fonte de pesos, e nao ha aba por marca

Repackagers como o Unsloth publicam dentro do proprio Hugging Face e nao tem
registry separado. Uma procedencia por marca seria esta mesma busca com `author`
diferente, mantida em dobro — quem quer os pesos de um autor digita o nome dele.
O que sobra de concreto e o prefixo `UD-` das quantizacoes dinamicas, que o
leitor de nome de arquivo tem de devolver INTEIRO: a tag do pull e
`hf.co/{repo}:UD-Q4_K_XL`, e um `Q4_K_XL` sem prefixo nao existe.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import httpx

API = "https://huggingface.co/api"

#: As quantizacoes do llama.cpp, como aparecem no nome do arquivo. `UD-` e o
#: prefixo das dinamicas, e fica DENTRO da captura porque faz parte da tag.
_QUANT = re.compile(
    r"[.\-_]((?:UD-)?(?:IQ|Q)\d+(?:_[A-Z0-9]+)*|BF16|F16|F32)\.gguf$", re.IGNORECASE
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

A quantizacao sai do NOME DO ARQUIVO, e a lista ordena por TAMANHO — quem
escolhe quantizacao esta escolhendo quanto de VRAM gastar."
```

---

### Task 2: As rotas do hub — ✅ FEITA (2026-08-27)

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
### Task 3: O seletor de modelo com as quatro procedências — ✅ FEITA (2026-08-27)

> Uma diferença de arquitetura, e o teste é que a forçou: isto nasceu como
> `features/models` e `test_a_feature_does_not_import_from_a_sibling_feature`
> ficou vermelho no instante em que a tela de modelos quis a busca do hub.
> Escolher modelo não é uma tela — é um gesto que Arena, Relay e configuração
> fazem. Está em **`shared/models/`**, com o cliente em `shared/lib/modelos.ts` e
> a validação Zod em `shared/lib/contrato.ts`, ambos saídos de
> `features/setup/api.ts` (que os reexporta).
>
> `ProcedenciaHub` ficou só com a DESCOBERTA; quem baixa é o chamador, com
> `pullModel` e a barra `shared/ui/ProgressoDeDownload`. Na tela de modelos isso
> alimenta o download que já existia, então o `.gguf` continua sendo resolvido
> pelo mesmo evento `resolved` — um caminho só.

**Files:**
- Create: `frontend/src/shared/models/hub.ts`
- Create: `frontend/src/shared/models/SeletorDeModelo.tsx`
- Create: `frontend/src/shared/models/ProcedenciaHub.tsx`
- Create: `frontend/src/shared/lib/modelos.ts`, `frontend/src/shared/lib/contrato.ts`
- Create: `frontend/src/shared/ui/Dialogo.tsx`, `frontend/src/shared/ui/ProgressoDeDownload.tsx`
- Modify: `frontend/src/shared/i18n/dicionario.ts` (namespace `procedencia`)
- Test: `tests/test_frontend_architecture.py` (a lista de procedências não pode divergir)

**Interfaces:**
- Consumes: `GET /api/hub/search`, `GET /api/hub/files` (Task 2), `POST /api/pull` (já existe)
- Produces: `<SeletorDeModelo aberto onFechar onEscolher={(spec: EscolhaDeModelo) => void} />`,
  `type Procedencia = "instalado" | "arquivo" | "huggingface" | "api"`,
  `type EscolhaDeModelo = { procedencia: Procedencia; nome: string; pull?: string; caminho?: string }`

- [ ] **Step 1: Escrever o teste que falha**

```python
# em tests/test_frontend_architecture.py, no fim
def test_a_tela_do_hub_NAO_monta_o_nome_do_pull():
    """`hf.co/{repo}:{quant}` sai do backend pronto, no campo `pull`.

    Montar no frontend pareceria mais simples — e uma interpolacao. Mas poria a
    regra em duas linguagens, e a copia duplicada seria justamente a que nenhum
    teste cobre: o dia em que o Ollama mudar o prefixo, o Python continua verde
    e a tela passa a pedir um repositorio que nao existe.

    Por isso `GET /api/hub/files` devolve cada quantizacao com o `pull` embutido,
    e a tela so repassa.
    """
    fonte = (SRC / "features/models/ProcedenciaHub.tsx").read_text(encoding="utf-8")
    limpo = _sem_comentario(fonte)

    assert "hf.co/" not in limpo, (
        "a tela voltou a montar o nome do pull; ele vem no campo `pull` da rota"
    )
    assert "q.pull" in limpo or "quant.pull" in limpo or ".pull" in limpo, (
        "a tela deixou de repassar o `pull` que a rota entrega"
    )
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_frontend_architecture.py::test_a_tela_do_hub_NAO_monta_o_nome_do_pull -v`
Expected: FAIL — `FileNotFoundError: features/models/ProcedenciaHub.tsx`

- [ ] **Step 3: Implementar o cliente**

```ts
// frontend/src/features/models/api.ts
import { json, asPost } from "../../shared/lib/http";

/**
 * As quatro procedências de um modelo — de onde os pesos vêm.
 *
 * Não há procedência de "Unsloth" nem de outro repackager: aquelas organizações
 * publicam dentro do próprio Hugging Face, e uma aba por marca seria a mesma
 * busca com `author` diferente, mantida em dobro. Quem quer os pesos de um autor
 * específico digita o nome dele na busca.
 */
export type Procedencia = "instalado" | "arquivo" | "huggingface" | "api";

export type EscolhaDeModelo = {
  procedencia: Procedencia;
  /** O rótulo que vai para o assento. */
  nome: string;
  /** Para `huggingface`: o nome pronto para `POST /api/setup/pull`. */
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
 * A busca no Hugging Face — o marketplace de pesos, e o único que existe de
 * fato para GGUF.
 *
 * A tela NÃO monta `hf.co/{repo}:{quant}`: cada quantização chega da rota com o
 * campo `pull` pronto. Interpolar aqui poria a regra em duas linguagens, e a
 * cópia duplicada seria a que nenhum teste cobre. Há teste para isto.
 */
export function ProcedenciaHub({
  autor,
  aoEscolher,
}: {
  /** Filtra por organização, quando a pessoa já sabe de quem quer os pesos. */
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
git commit -m "feat(models): o seletor com as quatro procedencias

A tela nao monta \`hf.co/{repo}:{quant}\`: cada quantizacao chega da rota com
o \`pull\` pronto. Interpolar no frontend poria a regra em duas linguagens, e
a copia duplicada seria a que nenhum teste cobre. Ha teste que falha se
\`hf.co/\` reaparecer no TSX.

\`gated\` aparece ANTES do clique. Repositorio com licenca a aceitar precisa
de token, e sem o aviso o \`pull\` falha com mensagem do Ollama tres telas
adiante do lugar onde daria para entender."
```

---

### Task 4: Os assentos da Arena — ❌ REFUTADA (2026-08-28)

> A premissa caiu quando fui verificar antes de escrever: `/api/chat` so aceita
> as CHAVES configuradas (`known = {m.key for m in config.models}`), entao um
> seletor livre na Arena exigiria reescrever `models.yaml` e reiniciar o servidor
> no meio da conversa.
>
> E isso esta CERTO: a Arena existe para prever os dois candidatos do estudo, nao
> para ser playground. Trocar os modelos e ato de configuracao, e a configuracao
> ja tem o seletor.
>
> O dono certo do seletor livre e a SALA DO JURI (Task 14): `/api/jury` aceita
> `provider` + `model` arbitrarios, porque jurado nao e candidato e nao entra em
> `models.yaml`. E la que ele deixou de ser codigo morto.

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

### Task 7: Persistir a conversa do Relay — ⚠️ SUPERADA (2026-08-27)

> **Não execute esta task.** O `relay_store.py` que ela criaria é o backend em
> disco da spec `2026-08-27-delphi-mvp-armazenamento-design.md`, que atende
> Arena e Relay atrás de um `Protocol` único, com o mesmo JSONL append-only e o
> mesmo argumento (`confidence` gravado torna o limiar retroativo possível).
>
> Executar as duas criaria dois stores paralelos com a mesma
> responsabilidade — e a conversa do Relay ficaria num, a da Arena no outro.
>
> O que esta task contribui e que a spec preservou: JSONL em vez de regravar o
> JSON inteiro, a guarda de travessia no nome da sessão, e `confidence` gravado
> junto da rota. As três sobreviveram.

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

---

# ADENDO — visão de engenharia

Escrito depois das dez tarefas, e muda três coisas: os endereços de conexão
passam a ter um dono único, o suporte a modelo ganha uma checagem que ninguém
faz antes de doer, e o júri deixa de ser lista para virar sala.

## 0.5 Os provedores, com endereço — e por que a tabela mora no código

O que a pessoa precisa para conectar não é uma explicação: é **o link do console
onde a chave nasce**. Hoje a tela de chaves mostra o nome da variável de
ambiente e nada mais, o que resolve para quem já tem a chave e não ajuda quem
não tem.

| Provedor | Onde criar a chave | Base URL | Camada grátis |
|---|---|---|---|
| **OpenRouter** | `https://openrouter.ai/keys` | `https://openrouter.ai/api/v1` | sim — modelos com sufixo `:free` |
| **Groq** | `https://console.groq.com/keys` | `https://api.groq.com/openai/v1` | sim, generosa |
| **Cerebras** | `https://cloud.cerebras.ai/platform/` | `https://api.cerebras.ai/v1` | sim |
| **Google AI Studio** | `https://aistudio.google.com/apikey` | `https://generativelanguage.googleapis.com/v1beta/openai` | sim |
| **Hugging Face** | `https://huggingface.co/settings/tokens` | `https://router.huggingface.co/v1` | sim, com crédito |
| **Together** | `https://api.together.xyz/settings/api-keys` | `https://api.together.xyz/v1` | alguns modelos |
| **Mistral** | `https://console.mistral.ai/api-keys` | `https://api.mistral.ai/v1` | camada de experimentação |
| **Anthropic** | `https://console.anthropic.com/settings/keys` | SDK próprio | não |
| **OpenAI** | `https://platform.openai.com/api-keys` | `https://api.openai.com/v1` | não |
| **Ollama** | — local | `http://localhost:11434` | é local |

**A tabela mora em `src/delphi/provedores.py`, com data de última conferência, e
a interface LINKA em vez de explicar.** A razão é de engenharia, não de
preguiça: endereço de console muda, e termo de camada gratuita muda mais rápido
ainda. Uma tela que afirma "5 milhões de tokens por dia" fica errada sem que
ninguém edite, e errada sobre dinheiro. Linkar transfere a autoridade para quem
a tem.

**O que a tabela guarda:** nome, URL do console, base URL, e um booleano
`compativel_openai`. **O que ela NÃO guarda:** preço, limite de taxa, lista de
modelos. Esses três envelhecem em semanas.

### Task 11: A tabela de provedores, e os links na tela — ✅ FEITA (2026-08-27)

> `src/delphi/provedores.py` com dez provedores e `CONFERIDO_EM`, mais o **slot
> compat** em `credenciais.py`: `guardar_compat(provedor, chave, modelo=…)`
> preenche o `JUDGE_BASE_URL` pela tabela, para ninguém digitar URL.
>
> Na API, `GET /api/credentials/catalog` (com `can_be_juror` e `checked_at`) e
> `GET|PUT|DELETE /api/credentials/compat`. **As duas são declaradas ANTES de
> `/{provider}`**: com o curinga na frente, `DELETE /compat` cairia no handler de
> provedor e o botão de desconectar responderia "provedor desconhecido:
> 'compat'". Há teste.
>
> Na tela, o link do console por provedor, o selo de camada gratuita, e o
> formulário do slot compat — que pede provedor e modelo, mostra a base URL já
> preenchida, e carrega as duas ressalvas (agregador não julga; camada gratuita
> costuma treinar com o que você manda) onde a escolha é feita.

**Files:**
- Create: `src/delphi/provedores.py`
- Modify: `src/delphi_app/credenciais_api.py` (a situação carrega o console e a base)
- Modify: `frontend/src/features/credentials/CredentialsPage.tsx`
- Test: `tests/test_provedores.py`

**Interfaces:**
- Produces: `PROVEDORES: tuple[Provedor, ...]` com `nome, rotulo, console, base_url, compativel_openai, familia`

- [ ] **Step 1: Escrever o teste que falha**

```python
# tests/test_provedores.py
from delphi.provedores import PROVEDORES, por_nome


def test_todo_provedor_tem_um_console_para_criar_a_chave():
    """O link e o que a tela entrega a quem NAO tem chave.

    Sem ele, a tela resolve para quem ja tem — e quem ja tem nao precisa da
    tela. `ollama` e a excecao declarada: e local, nao ha console.
    """
    sem_console = [p.nome for p in PROVEDORES if not p.console and p.nome != "ollama"]
    assert sem_console == [], f"provedor sem console: {sem_console}"


def test_provedor_compativel_com_openai_tem_base_url():
    """`openai-compat` precisa de endereco; o SDK proprio nao.

    A Anthropic usa SDK e por isso `base_url` e `None` — e nao "" nem o
    endereco da API REST, que confundiria quem for preencher a mao.
    """
    for p in PROVEDORES:
        if p.compativel_openai:
            assert p.base_url, f"{p.nome} e compativel e nao tem base_url"


def test_a_familia_agrupa_o_que_correlaciona_erro():
    """`openrouter` nao declara familia, e isso e o ponto.

    A lei do juri exige jurados de familias DISTINTAS. Num agregador nao se
    sabe qual provedor atendeu, entao dois "jurados diferentes" podem ser o
    mesmo peso — e a interface tem de recusar agregador como jurado em vez de
    deixar o painel parecer independente.
    """
    assert por_nome("openrouter").familia is None
    assert por_nome("anthropic").familia == "anthropic"
    assert por_nome("gemini").familia == "google"
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_provedores.py -v`
Expected: FAIL — `No module named 'delphi.provedores'`

- [ ] **Step 3: Implementar**

```python
# src/delphi/provedores.py
"""Os provedores, com o endereco onde a chave nasce.

## O que esta tabela guarda, e o que ela recusa guardar

Guarda: nome, rotulo, URL do console, base URL, se fala o protocolo da OpenAI,
e a familia.

NAO guarda preco, limite de taxa nem lista de modelos. Os tres envelhecem em
semanas, e uma tela que afirma "5 milhoes de tokens por dia" fica errada sem
que ninguem edite — errada sobre dinheiro, que e o pior lugar para estar
errado. A interface LINKA para o console; a autoridade sobre o termo fica com
quem a tem.

CONFERIDO EM: 2026-08-27. Endereco de console muda; quando um quebrar, o
conserto e aqui e em nenhum outro lugar.

## `familia` e `None` num agregador, e isso e uma recusa

A lei do juri exige jurados de familias distintas: erro correlacionado entre
jurados faz o painel de tres virar um jurado contado tres vezes, e a
concordancia entre eles sai alta por construcao. Num agregador nao se sabe qual
provedor atendeu a chamada — entao `familia = None` e a interface recusa
agregador como JURADO, oferecendo-o como alvo remoto do roteamento e como
candidato na Arena, onde ninguem julga.
"""

from __future__ import annotations

from dataclasses import dataclass

CONFERIDO_EM = "2026-08-27"


@dataclass(frozen=True)
class Provedor:
    nome: str
    rotulo: str
    #: Onde a chave nasce. `None` so para o que e local.
    console: str | None
    #: `None` quando o provedor usa SDK proprio em vez de `chat/completions`.
    base_url: str | None
    compativel_openai: bool
    #: `None` em agregador. Ver a nota do modulo.
    familia: str | None
    #: A tela mostra isto como convite, nao como promessa mensuravel.
    tem_camada_gratis: bool


PROVEDORES: tuple[Provedor, ...] = (
    Provedor(
        nome="openrouter",
        rotulo="OpenRouter",
        console="https://openrouter.ai/keys",
        base_url="https://openrouter.ai/api/v1",
        compativel_openai=True,
        familia=None,
        tem_camada_gratis=True,
    ),
    Provedor(
        nome="groq",
        rotulo="Groq",
        console="https://console.groq.com/keys",
        base_url="https://api.groq.com/openai/v1",
        compativel_openai=True,
        familia=None,
        tem_camada_gratis=True,
    ),
    Provedor(
        nome="cerebras",
        rotulo="Cerebras",
        console="https://cloud.cerebras.ai/platform/",
        base_url="https://api.cerebras.ai/v1",
        compativel_openai=True,
        familia=None,
        tem_camada_gratis=True,
    ),
    Provedor(
        nome="anthropic",
        rotulo="Claude API",
        console="https://console.anthropic.com/settings/keys",
        base_url=None,  # SDK proprio
        compativel_openai=False,
        familia="anthropic",
        tem_camada_gratis=False,
    ),
    Provedor(
        nome="openai",
        rotulo="OpenAI",
        console="https://platform.openai.com/api-keys",
        base_url="https://api.openai.com/v1",
        compativel_openai=True,
        familia="openai",
        tem_camada_gratis=False,
    ),
    Provedor(
        nome="gemini",
        rotulo="Gemini",
        console="https://aistudio.google.com/apikey",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        compativel_openai=True,
        familia="google",
        tem_camada_gratis=True,
    ),
    Provedor(
        nome="huggingface",
        rotulo="Hugging Face",
        console="https://huggingface.co/settings/tokens",
        base_url="https://router.huggingface.co/v1",
        compativel_openai=True,
        familia=None,
        tem_camada_gratis=True,
    ),
    Provedor(
        nome="together",
        rotulo="Together",
        console="https://api.together.xyz/settings/api-keys",
        base_url="https://api.together.xyz/v1",
        compativel_openai=True,
        familia=None,
        tem_camada_gratis=True,
    ),
    Provedor(
        nome="mistral",
        rotulo="Mistral",
        console="https://console.mistral.ai/api-keys",
        base_url="https://api.mistral.ai/v1",
        compativel_openai=True,
        familia="mistral",
        tem_camada_gratis=True,
    ),
    Provedor(
        nome="ollama",
        rotulo="Ollama",
        console=None,  # local
        base_url="http://localhost:11434",
        compativel_openai=True,
        familia="local",
        tem_camada_gratis=True,
    ),
)


def por_nome(nome: str) -> Provedor:
    return next(p for p in PROVEDORES if p.nome == nome)


def podem_ser_jurados() -> tuple[Provedor, ...]:
    """Provedores com familia declarada.

    Agregador fica fora: ver a nota do modulo. Nao e desconfianca do servico —
    e que a garantia de independencia exige saber QUEM respondeu, e num
    agregador ninguem sabe.
    """
    return tuple(p for p in PROVEDORES if p.familia and p.familia != "local")
```

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/test_provedores.py -v`
Expected: PASS, 3 testes

- [ ] **Step 5: A tela linka**

Em `CredentialsPage.tsx`, cada linha de provedor não configurado ganha o link:

```tsx
{!p.configured && p.console && (
  <a
    href={p.console}
    target="_blank"
    rel="noreferrer noopener"
    className="text-xs text-link underline decoration-dotted underline-offset-4 hover:text-link-hover"
  >
    {t.chaves.criarChave}
  </a>
)}
{p.tem_camada_gratis && !p.configured && (
  /*
    "Tem camada grátis" e nao "5 milhoes de tokens por dia".

    O numero envelhece em semanas, e envelhecer sobre dinheiro e o pior tipo.
    O selo convida; o console informa.
  */
  <StatusBadge status="dado" size="sm">
    {t.chaves.temGratis}
  </StatusBadge>
)}
```

- [ ] **Step 6: Commit**

```bash
git add src/delphi/provedores.py tests/test_provedores.py \
        src/delphi_app/credenciais_api.py frontend/src/features/credentials \
        frontend/src/shared/i18n/dicionario.ts
git commit -m "feat(provedores): a tabela com o console de cada um, e os links na tela

O que a pessoa precisa para conectar nao e explicacao: e o link do console
onde a chave nasce. A tela mostrava o nome da variavel e mais nada, o que
resolve para quem JA tem a chave — e quem ja tem nao precisa da tela.

A tabela NAO guarda preco, limite de taxa nem lista de modelos. Os tres
envelhecem em semanas, e uma tela que afirma \"5 milhoes de tokens por dia\"
fica errada sem ninguem editar — errada sobre dinheiro, que e o pior lugar
para estar errado. A interface linka; a autoridade fica com quem a tem.

\`familia = None\` em agregador e uma RECUSA, nao um vazio: a lei do juri
exige familias distintas, e num agregador nao se sabe qual provedor
atendeu, entao dois \"jurados diferentes\" podem ser o mesmo peso.
Agregador entra como alvo remoto e como candidato, onde ninguem julga."
```

---

## 0.6 Suporte a modelo — as três checagens que ninguém faz antes de doer

**1. Juiz precisa de saída estruturada; candidato não.** O veredito é validado
com Pydantic, então um modelo que ignore `response_format` falha alto — e isso
é bom. O que não é bom é descobrir na chamada 200 de 240. A checagem é uma
chamada de sonda com o schema do veredito, e ela já existe em
`/api/eval/preview-judge`; falta a tela oferecê-la **antes** do lote.

**2. O contexto do remoto tem de ser ≥ o do local, no Relay.** O roteamento
carrega o contexto na passagem de bastão: se o local roda com `num_ctx 8192` e
o remoto aceita 4096, o handoff **trunca em silêncio** e a resposta do remoto
sai pior que a do local — resultado que parece "o remoto é ruim" e é
configuração. É uma comparação de dois números, e vale um aviso na tela do
Relay.

**3. Quantização abaixo de Q4 muda o que está sendo medido.** Comparar um
`Q8_0` com um `Q3_K_S` não compara treino, compara quantização. O manifesto já
grava o hash do GGUF; a tela dos assentos deve **avisar quando as duas
quantizações diferem**, porque é a confusão mais fácil de cometer com busca no
hub — onde a mesma família aparece em oito quantizações.

### Task 12: As três checagens, antes de custar

**Files:**
- Create: `src/delphi/compatibilidade.py`
- Test: `tests/test_compatibilidade.py`

**Interfaces:**
- Produces: `Aviso(codigo: str, gravidade: str, detalhe: str)`,
  `checar_assentos(a: dict, b: dict) -> list[Aviso]`,
  `checar_relay(ctx_local: int, ctx_remoto: int | None) -> list[Aviso]`

- [ ] **Step 1: Escrever o teste que falha**

```python
# tests/test_compatibilidade.py
from delphi.compatibilidade import checar_assentos, checar_relay


def test_quantizacoes_diferentes_avisam_que_a_medida_mudou():
    """Comparar Q8_0 com Q3_K_S nao compara treino, compara quantizacao.

    E a confusao mais facil de cometer com busca no hub, onde a mesma familia
    aparece em oito quantizacoes e a lista nao diz que a escolha importa.
    """
    avisos = checar_assentos(
        {"quant": "Q8_0", "familia": "qwen3-4b"},
        {"quant": "Q3_K_S", "familia": "qwen3-4b"},
    )
    assert [a.codigo for a in avisos] == ["quantizacao-difere"]
    assert avisos[0].gravidade == "degradado"


def test_quantizacoes_iguais_nao_avisam_nada():
    avisos = checar_assentos(
        {"quant": "Q4_K_M", "familia": "qwen3-4b"},
        {"quant": "Q4_K_M", "familia": "qwen3-4b-aug"},
    )
    assert avisos == []


def test_contexto_remoto_menor_trunca_o_handoff_em_silencio():
    """O roteamento carrega o contexto na passagem de bastao.

    Local com 8192 e remoto com 4096: o handoff trunca, a resposta do remoto
    sai pior, e o resultado le como "o remoto e ruim" quando e configuracao.
    Silencioso e a parte caro.
    """
    avisos = checar_relay(ctx_local=8192, ctx_remoto=4096)
    assert [a.codigo for a in avisos] == ["contexto-remoto-menor"]
    assert "8192" in avisos[0].detalhe and "4096" in avisos[0].detalhe


def test_contexto_remoto_desconhecido_nao_e_aviso():
    """Nao saber nao e o mesmo que estar errado.

    Muito provedor nao publica o contexto por modelo de forma legivel. Avisar
    "pode truncar" em toda conversa gastaria a atencao que o aviso real precisa.
    """
    assert checar_relay(ctx_local=8192, ctx_remoto=None) == []
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_compatibilidade.py -v`
Expected: FAIL — `No module named 'delphi.compatibilidade'`

- [ ] **Step 3: Implementar**

```python
# src/delphi/compatibilidade.py
"""As checagens que so doem depois de a rodada custar.

Tres, e cada uma vira um resultado que PARECE achado e e configuracao:

1. Quantizacoes diferentes entre os assentos — a comparacao mede quantizacao
   em vez de treino, e o numero sai com aparencia de medida de qualidade.
2. Contexto do remoto menor que o do local, no relay — o handoff trunca em
   silencio, e "o remoto e ruim" e a leitura errada de uma configuracao.
3. Juiz sem saida estruturada — este falha alto na chamada, e por isso NAO
   esta aqui: `/api/eval/preview-judge` ja o cobre, e o que falta e a tela
   oferecer a sonda antes do lote.

Aviso e nao erro: a plataforma nao impede. Uma pessoa pode ter razao para
comparar quantizacoes diferentes, e recusar seria decidir por ela. O que nao
pode e ela descobrir depois.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Aviso:
    codigo: str
    #: `degradado` no vocabulario de estado: instrumento torto, nao medida
    #: invalida. A rodada acontece; a leitura e que fica comprometida.
    gravidade: str
    detalhe: str


def checar_assentos(a: dict, b: dict) -> list[Aviso]:
    quant_a, quant_b = a.get("quant"), b.get("quant")
    if quant_a and quant_b and quant_a != quant_b:
        return [
            Aviso(
                codigo="quantizacao-difere",
                gravidade="degradado",
                detalhe=(
                    f"O assento I esta em {quant_a} e o II em {quant_b}. "
                    "A comparacao passa a medir quantizacao junto com treino."
                ),
            )
        ]
    return []


def checar_relay(ctx_local: int, ctx_remoto: int | None) -> list[Aviso]:
    # Nao saber nao e o mesmo que estar errado: muito provedor nao publica o
    # contexto por modelo de forma legivel, e avisar "pode truncar" em toda
    # conversa gastaria a atencao que o aviso real precisa.
    if ctx_remoto is None:
        return []
    if ctx_remoto >= ctx_local:
        return []
    return [
        Aviso(
            codigo="contexto-remoto-menor",
            gravidade="degradado",
            detalhe=(
                f"O local roda com {ctx_local} tokens de contexto e o remoto "
                f"aceita {ctx_remoto}. A passagem de bastao trunca, e a "
                "resposta do remoto sai pior por configuracao, nao por modelo."
            ),
        )
    ]
```

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/test_compatibilidade.py -v`
Expected: PASS, 4 testes

- [ ] **Step 5: Commit**

```bash
git add src/delphi/compatibilidade.py tests/test_compatibilidade.py
git commit -m "feat(compatibilidade): as checagens que so doem depois de custar

Tres coisas que viram resultado com APARENCIA de achado e sao configuracao:
quantizacoes diferentes entre os assentos (a comparacao passa a medir
quantizacao junto com treino), contexto do remoto menor que o do local no
relay (o handoff trunca em silencio, e \"o remoto e ruim\" e a leitura errada
de uma config), e juiz sem saida estruturada — este ultimo falha alto na
chamada e por isso nao esta aqui: falta a tela oferecer a sonda ANTES do
lote.

AVISO e nao erro. A plataforma nao impede: alguem pode ter razao para
comparar quantizacoes diferentes, e recusar seria decidir por ela. O que nao
pode e descobrir depois.

Contexto remoto desconhecido nao gera aviso. Nao saber nao e estar errado, e
avisar \"pode truncar\" em toda conversa gastaria a atencao que o aviso real
precisa."
```

---
# PARTE D — a sala do júri

O júri é hoje uma lista de provedores com um selo cada. Funciona e não ensina
nada: a regra que importa — jurados de famílias distintas, e nenhum da família
dos candidatos — é uma frase num parágrafo, e a lista não a desenha.

**A sala desenha.** Os jurados num arco, o par de candidatos no centro, e uma
linha de cada jurado até o centro. É a marca do Delphi em tamanho de tela: os
cinco assentos em arco e a estimativa embaixo já são exatamente isso, e a tela
passa a ser a logo funcionando.

## A geometria é a da marca, e ela foi medida

`DelphiMark` foi desenhada a olho. Medindo os cinco assentos contra um círculo:

```
centro y=15.578  raio=8.678
  ( 3.6, 13.4)  erro +0.000
  ( 6.4,  8.6)  erro +0.269     <- 3% para fora
  (12.0,  6.9)  erro +0.000
  (17.6,  8.6)  erro +0.269     <- 3% para fora
  (20.4, 13.4)  erro +0.000
```

Os três assentos externos estão num círculo verdadeiro; os dois intermediários
foram empurrados 3% para fora — a olho, para não parecerem apertados a 16px.

**A sala usa a fórmula, e `DelphiMark` fica com as coordenadas ajustadas.** Num
ícone de 16px o ajuste lê melhor que o círculo; numa sala de 400px o círculo lê
melhor que o ajuste, porque a irregularidade aparece. O gesto é o mesmo; a
escala pede precisão diferente, e o módulo compartilhado exporta a fórmula com
essa nota escrita.

## O que a sala diz, e por qual canal

| Informação | Canal | Por que não cor |
|---|---|---|
| jurado com credencial | ponto **cheio** | é a mesma gramática do `ModelSeal` e do arco da entrada |
| jurado sem credencial | ponto **vazado** | forma separa; matiz é reservado a estado |
| jurado que vai votar | linha **contínua** | |
| configurado e não escolhido | linha **tracejada** | |
| **família colidindo** com um candidato | linha e assento em **âmbar** | é o único uso de cor aqui, e é epistêmico: o instrumento está torto |
| agregador | assento **sem linha**, e um traço curto para fora | ele não pode julgar, e a forma diz isso antes do texto |
| votando agora | a linha **pulsa** do jurado ao centro | mesma ideia do `PipelineRail`: o processo visível enquanto corre |

O centro é o par: `ModelSeal` A e B, um de frente para o outro, com o filete de
identidade de cada um. Abaixo deles, quando existe resultado, **a barra de
intervalo** — e aí a tela inteira é a marca: assentos em arco, e a estimativa
com a barra de erro embaixo.

### Task 13: A geometria compartilhada — ✅ FEITA (2026-08-27)

> `shared/ui/conclave.ts` + `scripts/verificar-conclave.ts`, rodado por
> `tests/test_conclave.py`. O frontend ganhou teste de logica pura no caminho: o
> Node tira os tipos nativamente, entao o MESMO `.ts` que a tela importa e o que o
> script executa.
>
> A marca NAO reusa as coordenadas, e a nota do modulo diz por que: num glifo de
> 16px o arco precisa de ajuste otico. Sao a mesma FIGURA com tolerancias
> diferentes.

**Files:**
- Create: `frontend/src/shared/ui/arcoDoJuri.ts`
- Modify: `frontend/src/shared/ui/DelphiMark.tsx` (a nota, não as coordenadas)
- Test: `tests/test_frontend_architecture.py`

**Interfaces:**
- Produces: `assentosEmArco(n: number, largura: number, altura: number): Assento[]`,
  `Assento = { x: number; y: number; angulo: number }`,
  `CENTRO_DO_ARCO = { y: 0.649, raio: 0.362 }` (frações da largura)

- [ ] **Step 1: Escrever o teste que falha**

```python
# em tests/test_frontend_architecture.py, no fim
def test_a_sala_do_juri_usa_a_geometria_da_marca():
    """A sala e a marca em tamanho de tela, e a proporcao tem de ser a mesma.

    `DelphiMark` foi desenhada A OLHO: medida contra um circulo, os tres
    assentos externos caem exatos e os dois intermediarios estao 3% para fora
    — empurrados para nao parecerem apertados a 16px.

    A sala usa a FORMULA e a marca fica com as coordenadas ajustadas. Num icone
    de 16px o ajuste le melhor; numa sala de 400px o circulo le melhor, porque
    a irregularidade aparece. O modulo compartilhado carrega a nota, e este
    teste garante que ela nao desapareca — sem ela, a proxima pessoa "conserta"
    a marca para usar a formula e o icone piora sem ninguem entender por que.
    """
    arco = (SRC / "shared/ui/arcoDoJuri.ts").read_text(encoding="utf-8")
    marca = (SRC / "shared/ui/DelphiMark.tsx").read_text(encoding="utf-8")

    assert "0.649" in arco and "0.362" in arco, (
        "as constantes do arco mudaram sem passar por aqui"
    )
    assert "a olho" in marca or "ajustad" in marca, (
        "a nota que explica por que a marca NAO usa a formula desapareceu"
    )
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_frontend_architecture.py::test_a_sala_do_juri_usa_a_geometria_da_marca -v`
Expected: FAIL — `FileNotFoundError: shared/ui/arcoDoJuri.ts`

- [ ] **Step 3: Implementar**

```ts
// frontend/src/shared/ui/arcoDoJuri.ts
/**
 * O arco dos assentos — a geometria da marca, em tamanho de tela.
 *
 * ## De onde vêm os números
 *
 * `DelphiMark` foi desenhada a olho, num viewBox de 24×24. Medindo os cinco
 * assentos contra um círculo:
 *
 * ```
 * centro y=15.578  raio=8.678
 *   ( 3.6, 13.4)  erro +0.000
 *   ( 6.4,  8.6)  erro +0.269   <- 3% para fora
 *   (12.0,  6.9)  erro +0.000
 *   (17.6,  8.6)  erro +0.269   <- 3% para fora
 *   (20.4, 13.4)  erro +0.000
 * ```
 *
 * Os três externos caem num círculo verdadeiro; os dois intermediários foram
 * empurrados 3% para fora, para não parecerem apretados a 16px.
 *
 * ## Por que a marca NÃO usa esta fórmula
 *
 * Porque a escala pede precisão diferente. Num ícone de 16px o ajuste a olho lê
 * melhor que o círculo — os assentos ficam com espaçamento óptico uniforme. Numa
 * sala de 400px o círculo lê melhor que o ajuste, porque a irregularidade
 * aparece e vira erro em vez de ajuste.
 *
 * O gesto é o mesmo; a implementação divergiu de propósito, e há teste para a
 * nota não desaparecer. Sem ela a próxima pessoa "conserta" a marca para usar a
 * fórmula, e o ícone piora sem ninguém entender por quê.
 */

/** Centro e raio do arco, em fração da LARGURA. `15.578/24` e `8.678/24`. */
export const CENTRO_DO_ARCO = { y: 0.649, raio: 0.362 } as const;

/** O quanto do arco os assentos ocupam, em radianos. Medido da marca: o
 *  primeiro e o último assento estão a ±1.116 rad do topo. */
export const ABERTURA = 2.232;

export type Assento = {
  x: number;
  y: number;
  /** Radianos a partir do topo do arco, negativo à esquerda. Serve para
   *  orientar o que se desenha no assento. */
  angulo: number;
};

/**
 * `n` assentos distribuídos no arco de uma caixa `largura × altura`.
 *
 * O raio sai da LARGURA e não da diagonal: assim mudar a altura da caixa move o
 * arco para baixo sem esticá-lo, e a curvatura fica a mesma em qualquer
 * proporção — que é o que faz a sala continuar parecendo a marca numa tela
 * larga e numa estreita.
 */
export function assentosEmArco(
  n: number,
  largura: number,
  altura: number
): Assento[] {
  if (n < 1) return [];

  const cx = largura / 2;
  const cy = altura * (CENTRO_DO_ARCO.y / 1);
  const raio = largura * CENTRO_DO_ARCO.raio;

  // Um assento só vai no topo; dois ou mais se espalham pela abertura inteira.
  if (n === 1) return [{ x: cx, y: cy - raio, angulo: 0 }];

  return Array.from({ length: n }, (_, i) => {
    const angulo = -ABERTURA / 2 + (ABERTURA * i) / (n - 1);
    return {
      x: cx + raio * Math.sin(angulo),
      y: cy - raio * Math.cos(angulo),
      angulo,
    };
  });
}
```

E em `DelphiMark.tsx`, acrescentar ao docstring:

```
 * ## As coordenadas são AJUSTADAS A OLHO, e continuam assim
 *
 * `shared/ui/arcoDoJuri.ts` tem a fórmula do arco, e a sala do júri a usa. Esta
 * marca não: medida contra o círculo, os dois assentos intermediários estão 3%
 * para fora, empurrados para não parecerem apertados a 16px. Num ícone o ajuste
 * óptico lê melhor que a precisão; numa sala de 400px é o contrário, porque a
 * irregularidade aparece. Há teste para esta nota não desaparecer.
```

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/test_frontend_architecture.py -v && cd frontend && npx tsc -b --force`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/shared/ui/arcoDoJuri.ts frontend/src/shared/ui/DelphiMark.tsx \
        tests/test_frontend_architecture.py
git commit -m "feat(ui): a geometria do arco da marca, para a sala do juri usar

Medi a marca contra um circulo: os tres assentos externos caem exatos e os
dois intermediarios estao 3% para fora — empurrados a olho para nao
parecerem apertados a 16px.

A sala usa a FORMULA e a marca fica com as coordenadas ajustadas, porque a
escala pede precisao diferente: num icone de 16px o ajuste optico le melhor
que o circulo; numa sala de 400px e o contrario, porque a irregularidade
aparece e vira erro em vez de ajuste.

O gesto e o mesmo; a implementacao divergiu de proposito. Ha teste para a
nota nao desaparecer — sem ela a proxima pessoa \"conserta\" a marca para
usar a formula e o icone piora sem ninguem entender por que.

O raio sai da LARGURA e nao da diagonal: mudar a altura move o arco para
baixo sem estica-lo, e a curvatura fica a mesma em qualquer proporcao."
```

---

### Task 14: A sala — ✅ FEITA (2026-08-27/28)

> `POST /api/jury` em SSE + `features/arena/components/SalaDoJuri.tsx`. A Arena
> VIRA sala quando o juri e convocado.
>
> A rota nao e um segundo juiz: `JuryProtocol.render()` ja devolve as requisicoes
> com o swap feito e `aggregate()` devolve o `Verdict` — o MESMO codigo do lote. E
> o que faz o numero da sala ter relacao com o numero do relatorio.
>
> Conferido ao vivo com dois modelos locais e depois com o Foundry de verdade.

**Files:**
- Create: `frontend/src/features/eval/components/SalaDoJuri.tsx`
- Modify: `frontend/src/features/eval/JudgePage.tsx`
- Modify: `frontend/src/shared/i18n/dicionario.ts`

**Interfaces:**
- Consumes: `assentosEmArco` (Task 13), `podem_ser_jurados` via `GET /api/credentials` + `provedores`
- Produces: `<SalaDoJuri jurados candidatos votando />`,
  `Jurado = { nome: string; rotulo: string; familia: string | null; configurado: boolean; escolhido: boolean }`

- [ ] **Step 1: Implementar a sala**

```tsx
// frontend/src/features/eval/components/SalaDoJuri.tsx
import { ModelSeal } from "../../../shared/ui";
import { assentosEmArco } from "../../../shared/ui/arcoDoJuri";
import { useT } from "../../../shared/i18n";

/**
 * O júri como SALA: os jurados em arco, o par no centro, uma linha de cada
 * jurado até o par.
 *
 * ## Por que sala e não lista
 *
 * A regra que importa é relacional — jurados de famílias distintas entre si, e
 * nenhum da família dos candidatos — e uma lista não desenha relação. Ela
 * desenha itens, e a regra fica sendo um parágrafo que ninguém lê antes de
 * configurar dois provedores da mesma família.
 *
 * Na sala a colisão é uma linha âmbar atravessando o centro. Não há como
 * configurar errado e não ver.
 *
 * ## É a marca em tamanho de tela
 *
 * `DelphiMark` já é isto: cinco assentos em arco e, embaixo, a estimativa com a
 * barra de erro. A sala usa a mesma geometria (`arcoDoJuri`) e, quando existe
 * resultado, põe o `IntervalBar` no lugar da estimativa. A tela inteira passa a
 * ser a logo funcionando — e isso não é enfeite: quem entendeu o ícone já sabe
 * ler a sala.
 *
 * ## Os canais, e nenhum deles é matiz por identidade
 *
 * Ponto cheio = tem credencial; vazado = não tem. Linha contínua = vai votar;
 * tracejada = configurado e não escolhido; ausente = não pode votar.
 *
 * Âmbar aparece em UM caso: família colidindo. É estado epistêmico — o
 * instrumento está torto — e é o único lugar desta tela onde cor carrega
 * informação.
 */

export type Jurado = {
  nome: string;
  rotulo: string;
  /** `null` em agregador: não se sabe quem atendeu, então não pode julgar. */
  familia: string | null;
  configurado: boolean;
  escolhido: boolean;
};

export function SalaDoJuri({
  jurados,
  familiasDosCandidatos,
  votando,
  largura = 640,
  altura = 340,
}: {
  jurados: Jurado[];
  /** Para detectar colisão. Jurado da mesma família de um candidato tem erro
   *  correlacionado com quem ele avalia. */
  familiasDosCandidatos: string[];
  /** O nome do jurado que está respondendo agora, se algum. */
  votando?: string | null;
  largura?: number;
  altura?: number;
}) {
  const t = useT();
  const assentos = assentosEmArco(jurados.length, largura, altura);

  // O centro do par: no eixo do arco, abaixo dele. É onde a marca põe a
  // estimativa pontual.
  const centro = { x: largura / 2, y: altura * 0.79 };

  return (
    <svg
      viewBox={`0 0 ${largura} ${altura}`}
      className="block h-auto w-full"
      role="img"
      aria-label={t.juri.salaAriaLabel}
    >
      {/* AS LINHAS PRIMEIRO: elas passam por baixo dos assentos. */}
      {jurados.map((j, i) => {
        const a = assentos[i];
        if (!a || !j.configurado) return null;

        const colide = Boolean(
          j.familia && familiasDosCandidatos.includes(j.familia)
        );
        const agregador = j.familia === null;
        if (agregador) return null; // agregador não liga ao centro

        return (
          <line
            key={j.nome}
            x1={a.x}
            y1={a.y}
            x2={centro.x}
            y2={centro.y}
            strokeWidth={j.escolhido ? 1.75 : 1}
            strokeDasharray={j.escolhido ? undefined : "3 4"}
            className={
              colide
                ? "stroke-[color:var(--state-degraded-dot)]"
                : "stroke-[color:var(--border-strong)]"
            }
            style={
              votando === j.nome
                ? { animation: "pulso-do-voto 1.1s ease-in-out infinite" }
                : undefined
            }
          />
        );
      })}

      {/* OS ASSENTOS. Cheio = tem credencial. */}
      {jurados.map((j, i) => {
        const a = assentos[i];
        if (!a) return null;
        const colide = Boolean(
          j.familia && familiasDosCandidatos.includes(j.familia)
        );

        return (
          <g key={j.nome}>
            <circle
              cx={a.x}
              cy={a.y}
              r={7}
              strokeWidth={2}
              className={
                colide
                  ? "fill-[color:var(--state-degraded-bg)] stroke-[color:var(--state-degraded-dot)]"
                  : j.configurado
                    ? "fill-[color:var(--text-primary)] stroke-[color:var(--text-primary)]"
                    : "fill-transparent stroke-[color:var(--text-tertiary)]"
              }
            />
            {/*
              O rótulo acompanha o ÂNGULO do assento: quem está na ponta
              esquerda tem o texto alinhado à direita, e vice-versa. Texto
              centrado em todos empilharia nas pontas.
            */}
            <text
              x={a.x + Math.sin(a.angulo) * 16}
              y={a.y - Math.cos(a.angulo) * 16 + 4}
              textAnchor={
                a.angulo < -0.3 ? "end" : a.angulo > 0.3 ? "start" : "middle"
              }
              className="fill-[color:var(--text-secondary)] text-[11px]"
              style={{ fontFamily: "var(--font-body)" }}
            >
              {j.rotulo}
            </text>
            {j.familia === null && (
              /* Agregador: um traço curto para FORA, e nenhuma linha ao
                 centro. A forma diz "não julga" antes de o texto dizer. */
              <line
                x1={a.x + Math.sin(a.angulo) * 9}
                y1={a.y - Math.cos(a.angulo) * 9}
                x2={a.x + Math.sin(a.angulo) * 20}
                y2={a.y - Math.cos(a.angulo) * 20}
                strokeWidth={1}
                strokeDasharray="2 3"
                className="stroke-[color:var(--text-muted)]"
              />
            )}
          </g>
        );
      })}

      {/* O PAR NO CENTRO. Os dois selos, um de frente para o outro. */}
      <foreignObject
        x={centro.x - 60}
        y={centro.y - 18}
        width={120}
        height={36}
      >
        <div className="flex items-center justify-center gap-3">
          <ModelSeal modelKey="a" size={22} />
          <span className="text-xs text-tertiary">{t.juri.contra}</span>
          <ModelSeal modelKey="b" size={22} />
        </div>
      </foreignObject>
    </svg>
  );
}

export default SalaDoJuri;
```

- [ ] **Step 2: O pulso, em `base.css`**

```css
/*
 * O pulso do voto: a linha do jurado que está respondendo AGORA.
 *
 * Mesma ideia do `PipelineRail` no Relay — o processo visível enquanto corre,
 * em vez de um spinner que diz "algo acontece" sem dizer o quê. Aqui o "quê" é
 * qual jurado está falando.
 *
 * `prefers-reduced-motion` desliga: a informação continua na linha contínua, e
 * quem pediu menos movimento não perde nada além da animação.
 */
@keyframes pulso-do-voto {
  0%,
  100% {
    opacity: 0.35;
  }
  50% {
    opacity: 1;
  }
}

@media (prefers-reduced-motion: reduce) {
  [style*="pulso-do-voto"] {
    animation: none !important;
    opacity: 1;
  }
}
```

- [ ] **Step 3: Verificar**

Run: `cd frontend && npx tsc -b --force && npm run build && cd .. && uv run pytest -q`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add frontend/src/features/eval frontend/src/styles/base.css \
        frontend/src/shared/i18n/dicionario.ts
git commit -m "feat(juri): o juri como SALA, e a sala e a marca

A regra que importa e relacional — jurados de familias distintas entre si, e
nenhum da familia dos candidatos — e uma lista nao desenha relacao. Ela
desenha itens, e a regra fica sendo um paragrafo que ninguem le antes de
configurar dois provedores da mesma familia.

Na sala a colisao e uma linha ambar atravessando o centro. Nao ha como
configurar errado e nao ver.

E a marca em tamanho de tela: \`DelphiMark\` ja e isto — cinco assentos em
arco e, embaixo, a estimativa com a barra de erro. A sala usa a mesma
geometria e, quando existe resultado, poe o \`IntervalBar\` no lugar da
estimativa. Quem entendeu o icone ja sabe ler a sala.

Os canais: ponto cheio = tem credencial, vazado = nao tem; linha continua =
vai votar, tracejada = configurado e nao escolhido, ausente = nao pode
votar. Agregador ganha um traco para FORA e nenhuma linha ao centro — a
forma diz \"nao julga\" antes de o texto dizer.

Ambar aparece em UM caso: familia colidindo. E estado epistemico, e e o
unico lugar da tela onde cor carrega informacao.

O rotulo acompanha o ANGULO do assento; centrado em todos, empilharia nas
pontas. O pulso marca quem esta respondendo agora, e
\`prefers-reduced-motion\` desliga sem perda: a informacao esta na linha."
```

---
# PARTE E — a experiência ponta a ponta

Onde a plataforma perde alguém hoje, na ordem em que ela perde.

## E.1 A tela em branco do hub

Busca no Hugging Face resolve "como baixo" e cria "o quê". Setenta mil
repositórios com GGUF, e a pessoa que quer *começar um estudo* não tem opinião
sobre quantização.

**A resposta é um punhado de pares curados**, não um filtro melhor. Três ou
quatro combinações que fazem sentido como estudo, com a razão escrita:

| Par sugerido | Por que ele é um estudo |
|---|---|
| `Qwen3-4B` base × `Qwen3-4B` fine-tune seu | o caso canônico: mede o SEU treino, e a família é a mesma dos dois lados |
| `Qwen3-4B` × `Llama-3.1-8B` | famílias diferentes no mesmo orçamento de VRAM — mede arquitetura, não treino |
| `Qwen3-4B-Q8_0` × `Qwen3-4B-Q4_K_M` | mede QUANTIZAÇÃO de propósito, e a tela diz que é isso |

O terceiro é o mais importante da lista, e não porque alguém vá rodá-lo: ele
**ensina o que a comparação mede**. Quem lê os três entende que a escolha do par
é a pergunta do estudo, e não configuração.

## E.2 O custo antes de gastar

O passo mais caro é `judge`, e ele é totalmente previsível:

```
chamadas = casos × n_geracoes × pares × 2 (as duas ordens) × jurados
```

Uma bateria de 40 casos, 3 gerações, 1 par, 3 jurados = **720 chamadas**. Com
preço de entrada e saída do provedor escolhido, isso é uma estimativa antes de
começar, e é a informação que decide se a pessoa roda hoje.

Hoje não existe. Existe `--quick`, que é a resposta certa para "não sei se
quero" — mas ninguém escolhe `--quick` sem saber o que o completo custaria.

**A entrega é uma frase acima do botão:** *"720 chamadas de juiz · estimativa
US$ 0,42 · `--quick` reduz para 72"*. Estimativa, não fatura — a mesma
disciplina do custo local na subaba Analytics.

## E.3 O caminho de quem só quer ver funcionando

`scripts/demo_run.py` gera quatro rodadas sintéticas cobrindo os quatro estados
que as telas desenham. É a melhor primeira experiência da plataforma e está
escondida num comando de terminal, mencionado no `/docs` e em nenhum botão.

**Um botão em `/runs` vazio: "Ver com dados de exemplo".** O que ele roda é o
mesmo script; o que muda é que a tela de rodadas vazia deixa de ser um beco.

## E.4 Os três erros que a pessoa vai encontrar, e o que a tela diz

| Erro | O que a API devolve | O que a tela deve dizer |
|---|---|---|
| limite de taxa | 429, às vezes com `Retry-After` | qual jurado, quanto esperar, e que a rodada **retoma** de onde parou — o `judge` já é retomável |
| contexto estourado | 400 com mensagem do provedor | qual caso, quantos tokens, e que `num_ctx` em Parâmetros é o ajuste |
| juiz ignorou o schema | Pydantic recusa | qual jurado, e o link para a sonda de `/config/judge` — este modelo não serve como juiz |

Os três são hoje um `toast` com a mensagem crua do provedor. O terceiro é o pior:
"validation error for Veredito" não diz a quem lê que o problema é a escolha do
modelo.

### Task 15: A estimativa de custo, antes do botão

**Files:**
- Create: `src/delphi/orcamento.py`
- Test: `tests/test_orcamento.py`

**Interfaces:**
- Consumes: `PrecoPorMilhao` (Task 9)
- Produces: `chamadas_do_juiz(casos, geracoes, pares, jurados) -> int`,
  `Orcamento(chamadas: int, tokens_estimados: int, custo: float | None)`,
  `estimar(...) -> Orcamento`

- [ ] **Step 1: Escrever o teste que falha**

```python
# tests/test_orcamento.py
from delphi.orcamento import chamadas_do_juiz, estimar
from delphi.routing.custo import PrecoPorMilhao


def test_a_contagem_de_chamadas_inclui_AS_DUAS_ORDENS():
    """O fator 2 e o controle de vies de posicao, e ele dobra a conta.

    Todo par e julgado nas duas ordens de apresentacao, porque a preferencia
    pelo primeiro lugar e um efeito medido e grande. Esquecer o fator 2 numa
    estimativa erra por 100% — e erra para baixo, que e o lado que faz alguem
    comecar uma rodada que nao queria pagar.
    """
    assert chamadas_do_juiz(casos=40, geracoes=3, pares=1, jurados=3) == 720


def test_um_jurado_a_mais_e_um_terco_mais_caro():
    """A conta e linear nos jurados, e a tela precisa dizer isso.

    Tres jurados e o minimo do metodo — nao ha painel com dois. Mas quem
    acrescenta o quarto merece ver o que ele custa antes.
    """
    tres = chamadas_do_juiz(casos=10, geracoes=1, pares=1, jurados=3)
    quatro = chamadas_do_juiz(casos=10, geracoes=1, pares=1, jurados=4)
    assert quatro / tres == 4 / 3


def test_sem_preco_a_estimativa_traz_chamadas_e_custo_None():
    """Chamadas sempre; custo so com preco.

    A contagem de chamadas nao depende de provedor nenhum, e ja e util: 720
    chamadas diz "isto e uma rodada de verdade" mesmo sem o valor em dolar.
    Zero afirmaria que e de graca.
    """
    orc = estimar(casos=40, geracoes=3, pares=1, jurados=3, preco=None)
    assert orc.chamadas == 720
    assert orc.custo is None


def test_com_preco_a_estimativa_soma_entrada_e_saida():
    preco = PrecoPorMilhao(entrada=0.15, saida=0.60)
    orc = estimar(casos=10, geracoes=1, pares=1, jurados=3, preco=preco)
    assert orc.chamadas == 60
    assert orc.custo is not None and orc.custo > 0
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_orcamento.py -v`
Expected: FAIL — `No module named 'delphi.orcamento'`

- [ ] **Step 3: Implementar**

```python
# src/delphi/orcamento.py
"""Quantas chamadas de juiz uma rodada custa, e quanto isso da em dinheiro.

## Por que isto existe

O passo caro e `judge`, e ele e TOTALMENTE previsivel antes de comecar. Uma
bateria de 40 casos com 3 geracoes, um par e tres jurados sao 720 chamadas — e
essa informacao decide se a pessoa roda hoje.

Existe `--quick`, que e a resposta certa para "nao sei se quero". Mas ninguem
escolhe `--quick` sem saber o que o completo custaria, e por isso a estimativa
vem ANTES do botao.

## O fator 2 nao e detalhe

Todo par e julgado nas DUAS ordens de apresentacao, porque a preferencia pelo
primeiro lugar e um efeito medido e grande. Esquecer o fator numa estimativa
erra por 100%, e erra para BAIXO — o lado que faz alguem comecar uma rodada que
nao queria pagar.

## Estimativa, e a tela nao a chama de fatura

Os tokens por chamada sao uma media grosseira: o prompt do juiz mais duas
respostas. A ordem de grandeza e util e a precisao nao existe, e chamar isso de
fatura daria ao numero uma autoridade que ele nao tem.
"""

from __future__ import annotations

from dataclasses import dataclass

from delphi.routing.custo import PrecoPorMilhao, custo_remoto

#: Media grosseira por chamada de juiz: rubrica + caso + duas respostas.
#: Ordem de grandeza, nao medida — ver a nota do modulo.
TOKENS_ENTRADA_POR_CHAMADA = 1800
#: O veredito e estruturado e curto: notas por criterio mais uma justificativa.
TOKENS_SAIDA_POR_CHAMADA = 220

#: As duas ordens de apresentacao. Ver a nota do modulo.
ORDENS = 2


@dataclass(frozen=True)
class Orcamento:
    chamadas: int
    tokens_estimados: int
    #: `None` sem preco configurado. Zero afirmaria que e de graca.
    custo: float | None


def chamadas_do_juiz(casos: int, geracoes: int, pares: int, jurados: int) -> int:
    return casos * geracoes * pares * ORDENS * jurados


def estimar(
    casos: int,
    geracoes: int,
    pares: int,
    jurados: int,
    preco: PrecoPorMilhao | None,
) -> Orcamento:
    chamadas = chamadas_do_juiz(casos, geracoes, pares, jurados)
    entrada = chamadas * TOKENS_ENTRADA_POR_CHAMADA
    saida = chamadas * TOKENS_SAIDA_POR_CHAMADA

    return Orcamento(
        chamadas=chamadas,
        tokens_estimados=entrada + saida,
        custo=None if preco is None else custo_remoto(entrada, saida, preco),
    )
```

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/test_orcamento.py -v`
Expected: PASS, 4 testes

- [ ] **Step 5: Commit**

```bash
git add src/delphi/orcamento.py tests/test_orcamento.py
git commit -m "feat(orcamento): quantas chamadas de juiz, antes do botao

O passo caro e \`judge\`, e ele e TOTALMENTE previsivel: 40 casos, 3
geracoes, um par e tres jurados sao 720 chamadas. Essa informacao decide se
a pessoa roda hoje, e hoje ela nao existe em lugar nenhum.

Existe \`--quick\`, que e a resposta certa para \"nao sei se quero\" — mas
ninguem escolhe \`--quick\` sem saber o que o completo custaria.

O FATOR 2 nao e detalhe: todo par e julgado nas duas ordens de
apresentacao, porque a preferencia pelo primeiro lugar e um efeito medido e
grande. Esquece-lo erra por 100%, e erra para BAIXO — o lado que faz alguem
comecar uma rodada que nao queria pagar.

Sem preco, chamadas sim e custo \`None\`: a contagem nao depende de provedor
e ja e util. Zero afirmaria que e de graca."
```

---

### Task 16: Os pares curados, e o botão de exemplo

**Files:**
- Create: `frontend/src/features/models/paresSugeridos.ts`
- Modify: `frontend/src/features/runs/RunsPage.tsx` (o vazio ganha saída)
- Modify: `frontend/src/shared/i18n/dicionario.ts`

**Interfaces:**
- Produces: `PARES_SUGERIDOS: ParSugerido[]` com `{ id, a, b, mede }`

- [ ] **Step 1: Implementar os pares**

```ts
// frontend/src/features/models/paresSugeridos.ts
import type { IdDoPar } from "../../shared/i18n/dicionario";

/**
 * Pares curados, para a busca no hub não ser uma tela em branco.
 *
 * ## O problema que eles resolvem
 *
 * Busca no Hugging Face resolve "como baixo" e cria "o quê": setenta mil
 * repositórios com GGUF, e quem quer *começar um estudo* não tem opinião sobre
 * quantização. Um filtro melhor não resolve isso — resolve um punhado de
 * combinações que fazem sentido, com a razão escrita.
 *
 * ## O terceiro par é o mais importante, e ninguém vai rodá-lo
 *
 * `Q8_0` contra `Q4_K_M` mede QUANTIZAÇÃO, e a tela diz que é isso. Ele está na
 * lista para ensinar: quem lê os três entende que a escolha do par é a pergunta
 * do estudo, e não configuração. Sem ele, alguém compara duas quantizações por
 * acidente e lê o resultado como qualidade de treino.
 *
 * `mede` é a chave do dicionário — a frase é prosa e vive nos dois idiomas.
 */

export type ParSugerido = {
  id: IdDoPar;
  /** O repositório e a quantização, como vão para o `pull`. */
  a: { repo: string; quant: string };
  b: { repo: string; quant: string };
};

export const PARES_SUGERIDOS: ParSugerido[] = [
  {
    id: "seuTreino",
    a: { repo: "unsloth/Qwen3-4B-GGUF", quant: "Q4_K_M" },
    b: { repo: "", quant: "Q4_K_M" }, // o assento II é o seu fine-tune
  },
  {
    id: "arquitetura",
    a: { repo: "unsloth/Qwen3-4B-GGUF", quant: "Q4_K_M" },
    b: { repo: "unsloth/Llama-3.1-8B-Instruct-GGUF", quant: "Q4_K_M" },
  },
  {
    id: "quantizacao",
    a: { repo: "unsloth/Qwen3-4B-GGUF", quant: "Q8_0" },
    b: { repo: "unsloth/Qwen3-4B-GGUF", quant: "Q4_K_M" },
  },
];
```

- [ ] **Step 2: O vazio de `/runs` ganha saída**

```tsx
<EmptyState
  icon={<RunsIcon size={24} strokeWidth={1.75} />}
  title={t.runs.semRodadaTitulo}
  description={t.runs.semRodadaDescricao}
>
  {/*
    DUAS SAÍDAS, e a primeira não custa nada.

    `scripts/demo_run.py` gera quatro rodadas sintéticas cobrindo os quatro
    estados que as telas desenham — é a melhor primeira experiência da
    plataforma, e estava escondida num comando de terminal mencionado no
    `/docs` e em nenhum botão. Uma tela de rodadas vazia era um beco.
  */}
  <div className="flex flex-wrap items-center justify-center gap-3">
    <ActionButton onClick={() => void gerarExemplos()}>
      {t.runs.verComExemplos}
    </ActionButton>
    <ActionButton
      variant="outline"
      iconAfter={<ChevronRightIcon size={14} />}
      onClick={() => navegar("/docs")}
    >
      {t.nav.docs}
    </ActionButton>
  </div>
</EmptyState>
```

- [ ] **Step 3: Verificar**

Run: `cd frontend && npx tsc -b --force && npm run build && cd .. && uv run pytest -q`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add frontend/src/features/models/paresSugeridos.ts \
        frontend/src/features/runs/RunsPage.tsx \
        frontend/src/shared/i18n/dicionario.ts
git commit -m "feat(models): pares curados, e o vazio de /runs deixa de ser beco

Busca no hub resolve \"como baixo\" e cria \"o que\": setenta mil
repositorios com GGUF, e quem quer comecar um estudo nao tem opiniao sobre
quantizacao. Um filtro melhor nao resolve — resolve um punhado de
combinacoes com a razao escrita.

O terceiro par e o mais importante e ninguem vai roda-lo: \`Q8_0\` contra
\`Q4_K_M\` mede QUANTIZACAO, e a tela diz que e isso. Ele esta na lista para
ENSINAR — quem le os tres entende que a escolha do par e a pergunta do
estudo, nao configuracao. Sem ele, alguem compara duas quantizacoes por
acidente e le o resultado como qualidade de treino.

E \`/runs\` vazio ganha \"ver com dados de exemplo\". O
\`scripts/demo_run.py\` gera quatro rodadas cobrindo os quatro estados que
as telas desenham; era a melhor primeira experiencia da plataforma,
escondida num comando de terminal."
```

---

## Self-review do adendo

**Cobertura do pedido.** Links → §0.5 e Task 11. Suporte a modelo → §0.6 e Task
12. Sala do júri → Parte D, Tasks 13–14. Experiência ponta a ponta → Parte E,
§E.1–E.4 e Tasks 15–16.

**A ordem certa de executar, se for para escolher pouco:** Task 11 (os links —
menor esforço, maior desbloqueio), Task 15 (o orçamento — a informação que falta
antes de gastar), Tasks 13–14 (a sala — o maior ganho de compreensão por linha
escrita).

**Consistência.** `PrecoPorMilhao` (Task 9) é consumido por `estimar` (Task 15).
`podem_ser_jurados()` (Task 11) alimenta `jurados` de `SalaDoJuri` (Task 14), e
`familia: null` é o mesmo sinal nos dois: agregador não julga.
`assentosEmArco` (Task 13) é a única fonte da geometria da sala.

**O que ficou de fora, e é honesto dizer:** o §E.4 (as três mensagens de erro)
não virou tarefa. Cada uma depende do formato exato que o provedor devolve, e
escrever o parser dos três sem ter os três erros na mão produziria adivinhação —
o caminho certo é capturar o corpo real na primeira vez que cada um acontecer.
# PARTE F — o júri local: baixar modelo pelo Delphi e julgar com ele

Esta é a fundação, e ela reordena as partes anteriores. As Partes A–E fazem a
plataforma completa; esta faz a plataforma **utilizável por quem não tem cartão**
— e faz isso sem afrouxar nada do método.

## F.0 A tese, e por que ela só é verdadeira aqui

Julgar com um modelo pequeno e local é, em qualquer outra ferramenta, um
compromisso silencioso: você não sabe o quanto o juiz erra, e a métrica sai com
a mesma cara de uma métrica boa.

**No Delphi o erro do juiz é uma quantidade medida.** `annotate` produz o gold
set, `analyze` calcula o κ contra o consenso humano e aplica a correção de
Rogan–Gladen, e a análise **recusa** a tabela quando o instrumento não sustenta.
Isso já está implementado e testado.

Então a frase que organiza esta parte inteira:

> **O Delphi é a única ferramenta em que usar um juiz fraco e gratuito é seguro,
> porque o erro dele deixa de ser suposição e passa a ser um número no
> relatório.**

Um júri local não é a versão barata do júri remoto. É a versão **auditada** —
e, para quem está aprendendo o método, é a melhor: o custo de descobrir que o
juiz é ruim cai a zero.

## F.1 O que eu achei no código, e o que isso muda

Quatro medidas, e as três primeiras são boas notícias:

**1. A regra do júri é sobre FAMÍLIA, não sobre local × remoto.**
`src/delphi/protocols/jury.py` diz: *"os jurados venham de famílias diferentes
entre si e diferentes dos candidatos"*. Não há nenhuma cláusula proibindo juiz
local. Um `Llama-3.1-8B` local julgando candidatos `Qwen3-4B` satisfaz a regra
por inteiro.

> **A tela de entrada está simplificando isso a ponto de errar.** Ela desenha o
> Ollama com `seat: false` e a legenda *"roda os candidatos, então não pode
> julgar"*. Verdadeiro para o caso desenhado (candidatos Qwen, jurado Qwen), e
> falso como regra. Corrigir a legenda é parte desta entrega.

**2. O transporte já existe.** `OpenAICompatBackend(base_url, api_key, model)`
aceita qualquer endereço, e o Ollama serve compatível em
`http://localhost:11434/v1`. Um juiz local funciona hoje com três variáveis de
ambiente. Nenhum backend novo.

**3. Os assentos já são independentes.** O perfil declara
`jurors: [{key, backend, model}]`, um por assento, e a falta de credencial de um
assento é erro em vez de substituição silenciosa. A estrutura para três juízes
locais distintos está pronta.

**4. E a má notícia, que é a que decide se isso é usável.**
`stages/judge.py:212` itera **por par** e dispara os jurados **em paralelo**
dentro de cada par. Para juiz remoto é o ótimo. Para juiz local significa pedir
três modelos diferentes ao mesmo Ollama simultaneamente, a cada par: ou os três
ficam carregados (três 8B em Q4 ≈ 15 GB, mais os candidatos) ou o Ollama
descarrega e recarrega a cada chamada. **Uma bateria de 40 casos viraria 720
trocas de modelo.**

## F.2 A peça que falta é uma só: de onde vem a FAMÍLIA

Hoje `Provider.familia` é por provedor, porque cada provedor remoto serve uma
família. O Ollama serve **muitas** — e o mesmo vale para OpenRouter, Groq,
Together e o roteador do Hugging Face.

Então a família não é propriedade do provedor. É propriedade do **par
(provedor, modelo)**:

```
familia(provedor, modelo):
  provedor de família única   → a família do provedor          (anthropic, openai, gemini)
  provedor multi-família      → derivar do NOME DO MODELO      (ollama, openrouter, groq, …)
  não deu para derivar        → None → não pode ser jurado
```

Derivar do nome é uma tabela curta: `qwen*`→qwen, `llama*`→llama,
`mistral*|mixtral*`→mistral, `gemma*`→google, `phi*`→microsoft,
`deepseek*`→deepseek, `command*|c4ai*`→cohere, `granite*`→ibm, `olmo*`→allenai.

**E quando não dá, `None` — nunca um palpite.** Um palpite errado produz um júri
que *parece* independente, e a concordância entre jurados sai alta por
construção. É o modo de falha mais caro possível: o relatório fica bonito e
errado, e nada na tela indica.

Num agregador, `None` também vale por outro motivo: o modelo declarado pode ser
servido por qualquer provedor por trás, e "quem respondeu" é justamente o que a
independência exige saber.

## F.3 O portão: o juiz tem de produzir o schema

Candidato é qualquer modelo que fale. **Juiz é um modelo que devolve o veredito
estruturado**, e modelo pequeno falha nisso com frequência — não por não saber
julgar, mas por não obedecer ao formato.

Hoje isso aparece como `validation error for Veredito` na chamada 200 de 240.

**A sonda resolve, e ela roda uma vez, no download.** Um par de respostas
sintéticas, o schema do veredito, e a pergunta: veio JSON válido? O resultado
fica no catálogo, e **o seletor de assento só oferece modelo que passou**. É a
diferença entre "o Delphi tem juiz local" e "o Delphi tem juiz local que
funciona".

Três resultados possíveis, e os três são informação:

| Sonda | O catálogo grava | O seletor |
|---|---|---|
| JSON válido no schema | `pode_julgar: true` | oferece |
| JSON inválido ou fora do schema | `pode_julgar: false` + o corpo recusado | não oferece, e diz por quê |
| não rodou ainda | `pode_julgar: null` | oferece com aviso, e sonda antes do lote |

## F.4 A ordem de chamada: por JURADO, não por par

A correção de F.1.4, e ela é pequena no código e enorme no uso.

Quando **todos** os assentos são locais no mesmo host, `judge` deve percorrer
**jurado × pares** em vez de **pares × jurados**: todos os pares com `j1`, então
todos com `j2`, então `j3`. Um modelo carregado por vez, três trocas na bateria
inteira em vez de 720.

Isso não muda resultado nenhum — o veredito de um par não depende da ordem em
que os jurados foram chamados —, e o `judge` já é retomável por
`(caso, índice, jurado)`, então a mudança é de laço, não de estado.

**Quando os assentos são mistos ou remotos, a ordem atual é melhor** e continua:
paralelismo por par aproveita latência de rede, e não há modelo para carregar.
A escolha é automática, com uma linha dizendo qual foi.

## F.5 O MVP: o que entra, e por que exatamente isto

O critério: **um estudo completo, do zero, sem cartão de crédito, com o erro do
juiz medido.** Nada além disso entra; nada abaixo disso é fundação.

**Entra:**

1. `ollama` como provedor de primeira classe — `base_url` local, sem chave.
2. `familia(provedor, modelo)` com a tabela de nomes e o `None` honesto.
3. Catálogo de modelos baixados, com família, quantização, contexto e
   `pode_julgar`.
4. Download pelo hub (Parte A) gravando no catálogo.
5. A sonda de schema no download.
6. O laço por jurado quando o júri é todo local.
7. A sala do júri (Parte D) mostrando o júri local com **custo zero**.
8. Um trio sugerido: três famílias que caibam em 16 GB.
9. A legenda da entrada corrigida.

**Fica de fora, e cada um tem motivo:**

- **Juiz local no roteamento ao vivo.** O Relay já usa um modelo local para
  pontuar suficiência; misturar isso com o júri do estudo confunde duas
  perguntas diferentes na mesma tela.
- **Descarregar modelo por comando.** `OLLAMA_KEEP_ALIVE` resolve, e uma tela de
  gestão de memória é produto próprio.
- **Escolher quantização por VRAM disponível.** Tentador e é adivinhação: o que
  cabe depende do contexto, do que mais está carregado e do sistema. O trio
  sugerido diz "16 GB" e deixa a pessoa decidir.

**O trio sugerido, e por que estes três:**

| Assento | Modelo | Família | Por quê |
|---|---|---|---|
| j1 | `llama3.1:8b` | llama | o mais testado como juiz entre os abertos |
| j2 | `mistral:7b` | mistral | família independente, e obedece formato bem |
| j3 | `gemma2:9b` | google | terceira família, e desempata |

Nenhum deles é `qwen`, porque o candidato canônico é Qwen — a regra do júri
aplicada na sugestão, não só na validação.

## F.6 O que o relatório passa a dizer, e é aqui que fecha

Com júri local, o bloco de saúde do juiz em `/runs/:id` deixa de ser diagnóstico
e passa a ser **a decisão**:

- κ alto → o júri local serve, e o estudo custou zero.
- κ baixo → o relatório recusa a tabela, e a tela diz o que falta: mais gold
  set, ou um jurado remoto num dos três assentos.

O segundo caminho é o mais valioso do produto inteiro, porque ele é
**incremental**: trocar um assento local por um remoto custa um terço do que
custaria o júri remoto, e a pessoa sabe se precisa — em vez de pagar por
precaução.

### Task 17: `familia(provedor, modelo)` — ❌ REFUTADA, e substituida (2026-08-27)

> Ela pedia um mapa de nome-de-modelo para familia. Isso CONTRADIZ uma decisao
> registrada em `backends.py:78`: familia e declarada pelo provedor e nao inferida
> do nome, porque um mapa desses envelhece em semanas.
>
> O terceiro caminho ja estava no codigo: **o proprio Ollama declara a familia**,
> em `/api/tags -> details.family`. Conferido ao vivo — um `qwen3:4b` volta
> `family='qwen3'`.
>
> Entao a regra se ESTENDE em vez de cair: familia e sempre declarada por quem
> sabe. `delphi/familias.py` a aplica, com `None` significando "nao da para
> afirmar" — e nao "pode passar".

**Files:**
- Create: `src/delphi/familias.py`
- Test: `tests/test_familias.py`

**Interfaces:**
- Produces: `familia_do_modelo(nome: str) -> str | None`,
  `familia(provedor: str, modelo: str | None) -> str | None`,
  `MULTI_FAMILIA: frozenset[str]`

- [ ] **Step 1: Escrever o teste que falha**

```python
# tests/test_familias.py
from delphi.familias import familia, familia_do_modelo


def test_a_familia_sai_do_nome_do_modelo():
    """Ollama serve MUITAS familias, entao a familia nao e do provedor."""
    assert familia_do_modelo("llama3.1:8b") == "llama"
    assert familia_do_modelo("qwen3:4b") == "qwen"
    assert familia_do_modelo("mixtral:8x7b") == "mistral"
    assert familia_do_modelo("gemma2:9b") == "google"
    assert familia_do_modelo("hf.co/unsloth/Qwen3-4B-GGUF:Q4_K_M") == "qwen"


def test_nome_irreconhecivel_e_None_e_nunca_um_palpite():
    """Palpite errado produz juri que PARECE independente.

    E o modo de falha mais caro que existe aqui: a concordancia entre jurados
    sai alta por construcao, o relatorio fica bonito e errado, e nada na tela
    indica. `None` faz a interface pedir a familia em vez de supor.
    """
    assert familia_do_modelo("meu-modelo-treinado-ontem") is None
    assert familia_do_modelo("") is None


def test_provedor_de_familia_unica_ganha_da_derivacao():
    """`anthropic` e anthropic mesmo que o nome do modelo nao diga.

    A derivacao existe para provedor que serve muitas familias. Onde o provedor
    JA declara, ele e a fonte mais confiavel — o nome do modelo pode mudar de
    convencao entre versoes.
    """
    assert familia("anthropic", "claude-sonnet-5") == "anthropic"
    assert familia("gemini", "qualquer-coisa") == "google"


def test_agregador_e_None_mesmo_com_nome_reconhecivel():
    """Em agregador, o nome do modelo nao diz QUEM respondeu.

    `openrouter/llama-3.1-8b` pode ser servido por qualquer provedor por tras, e
    "quem respondeu" e exatamente o que a independencia exige saber.
    """
    assert familia("openrouter", "meta-llama/llama-3.1-8b-instruct") is None


def test_ollama_deriva_porque_o_host_e_conhecido():
    """Ollama serve muitas familias E roda na sua maquina.

    Diferente do agregador: aqui se sabe exatamente qual peso respondeu, porque
    o arquivo esta no seu disco. Multi-familia sim, opaco nao.
    """
    assert familia("ollama", "llama3.1:8b") == "llama"
    assert familia("ollama", "modelo-sem-nome-conhecido") is None
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_familias.py -v`
Expected: FAIL — `No module named 'delphi.familias'`

- [ ] **Step 3: Implementar**

```python
# src/delphi/familias.py
"""De qual FAMILIA um modelo e — e quando a resposta honesta e "nao sei".

## Por que a familia nao e propriedade do provedor

Era, enquanto todo provedor servia uma familia: `anthropic` serve Claude,
`gemini` serve Gemini. Ollama serve Llama, Qwen, Mistral, Gemma e o que voce
baixar; OpenRouter, Groq e Together tambem. A familia passou a ser propriedade
do PAR `(provedor, modelo)`.

Isso importa porque a lei do juri e sobre familia: jurados de familias
diferentes entre si e diferentes dos candidatos. Erro correlacionado entre
jurados faz o painel de tres virar um jurado contado tres vezes, e a
concordancia entre eles — que o relatorio mede — sai alta por construcao.

## `None` nunca e palpite, e essa e a decisao central deste modulo

Um palpite errado produz um juri que PARECE independente. E o modo de falha mais
caro que existe aqui: nada quebra, o relatorio fica bonito, e o numero esta
errado por uma razao que nao aparece em lugar nenhum.

Com `None`, a interface pede a familia em vez de supor — e pedir e barato.

## Agregador e `None` mesmo com nome reconhecivel

`openrouter` com `meta-llama/llama-3.1-8b` parece llama e pode ser servido por
qualquer provedor por tras, com qualquer quantizacao. "Quem respondeu" e
exatamente o que a independencia exige saber, e num agregador ninguem sabe.

O Ollama e o oposto: serve muitas familias E o peso esta no seu disco. Multi-
familia sim, opaco nao — por isso ele deriva.
"""

from __future__ import annotations

import re

#: Provedores que servem varias familias E dizem qual peso respondeu.
#: A familia sai do nome do modelo.
MULTI_FAMILIA = frozenset({"ollama"})

#: Provedores que servem varias familias e NAO dizem qual peso respondeu.
#: Nao podem ser jurados. Ver a nota do modulo.
OPACOS = frozenset({"openrouter", "groq", "cerebras", "together", "huggingface"})

#: Prefixo do nome do modelo -> familia. Curta de proposito: cada linha e uma
#: afirmacao sobre quem treinou o modelo, e afirmacao errada aqui e caro.
_PADROES: tuple[tuple[str, str], ...] = (
    (r"^llama|[-/]llama", "llama"),
    (r"^qwen|[-/]qwen", "qwen"),
    (r"^mi(?:s|x)tral|[-/]mi(?:s|x)tral", "mistral"),
    (r"^gemma|[-/]gemma", "google"),
    (r"^phi\d|[-/]phi\d", "microsoft"),
    (r"^deepseek|[-/]deepseek", "deepseek"),
    (r"^(?:command|c4ai)|[-/](?:command|c4ai)", "cohere"),
    (r"^granite|[-/]granite", "ibm"),
    (r"^olmo|[-/]olmo", "allenai"),
)


def familia_do_modelo(nome: str) -> str | None:
    """A familia derivada do NOME. `None` quando nao da para afirmar."""
    if not nome:
        return None
    achatado = nome.lower()
    for padrao, fam in _PADROES:
        if re.search(padrao, achatado):
            return fam
    return None


def familia(provedor: str, modelo: str | None) -> str | None:
    """A familia do par. Ver a nota do modulo para cada caso."""
    from delphi.provedores import PROVEDORES

    if provedor in OPACOS:
        return None

    if provedor in MULTI_FAMILIA:
        return familia_do_modelo(modelo or "")

    # Provedor de familia unica: ele e a fonte mais confiavel, porque o nome do
    # modelo pode mudar de convencao entre versoes.
    declarada = next(
        (p.familia for p in PROVEDORES if p.nome == provedor and p.familia), None
    )
    if declarada and declarada != "local":
        return declarada

    return familia_do_modelo(modelo or "")
```

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/test_familias.py -v`
Expected: PASS, 5 testes

- [ ] **Step 5: Commit**

```bash
git add src/delphi/familias.py tests/test_familias.py
git commit -m "feat(familias): a familia e do PAR (provedor, modelo), nao do provedor

Era do provedor enquanto todo provedor servia uma familia. Ollama serve
Llama, Qwen, Mistral, Gemma e o que voce baixar — e a lei do juri e sobre
familia, entao ela passou a ser propriedade do par.

\`None\` NUNCA e palpite, e essa e a decisao central. Palpite errado produz
um juri que PARECE independente, e e o modo de falha mais caro que existe
aqui: nada quebra, o relatorio fica bonito, e o numero esta errado por uma
razao que nao aparece em lugar nenhum. Com \`None\` a interface PEDE a
familia, e pedir e barato.

Agregador e \`None\` mesmo com nome reconhecivel: \`meta-llama/llama-3.1-8b\`
no OpenRouter pode ser servido por qualquer provedor por tras, e \"quem
respondeu\" e exatamente o que a independencia exige saber.

Ollama e o oposto e por isso deriva: serve muitas familias E o peso esta no
seu disco. Multi-familia sim, opaco nao."
```

---

### Task 18: A sonda de schema, no download

**Files:**
- Create: `src/delphi_app/sonda_de_juiz.py`
- Modify: `src/delphi_app/hub_api.py` (o pull grava no catálogo e sonda)
- Test: `tests/test_sonda_de_juiz.py`

**Interfaces:**
- Consumes: `OpenAICompatBackend`, o schema `Veredito`
- Produces: `sondar(base_url: str, modelo: str) -> Sonda`,
  `Sonda(pode_julgar: bool, detalhe: str, corpo_recusado: str | None)`

- [ ] **Step 1: Escrever o teste que falha**

```python
# tests/test_sonda_de_juiz.py
from delphi_app.sonda_de_juiz import avaliar_resposta


def test_json_valido_no_schema_passa():
    bruto = '{"winner": "a", "scores": {"clareza": 2}, "rationale": "ok"}'
    sonda = avaliar_resposta(bruto)
    assert sonda.pode_julgar is True


def test_prosa_no_lugar_de_json_reprova_E_GUARDA_O_CORPO():
    """O corpo recusado e o que faz a tela dizer POR QUE.

    "Este modelo nao serve como juiz" sem mostrar o que ele respondeu obriga a
    pessoa a acreditar. Com as primeiras linhas do que veio, ela ve — e
    geralmente e obvio: o modelo explicou em prosa em vez de devolver o objeto.
    """
    bruto = "Claro! Analisando as duas respostas, a primeira parece melhor..."
    sonda = avaliar_resposta(bruto)
    assert sonda.pode_julgar is False
    assert sonda.corpo_recusado and "Claro!" in sonda.corpo_recusado


def test_json_valido_fora_do_schema_tambem_reprova():
    """Formato certo e campo errado ainda e inutil.

    E o caso mais traicoeiro: o modelo aprendeu que se pede JSON e devolve JSON
    — de outra forma. Sem a validacao de schema isso passaria pela sonda e
    falharia na chamada 200 de 240.
    """
    bruto = '{"melhor": "primeira", "nota": 8}'
    sonda = avaliar_resposta(bruto)
    assert sonda.pode_julgar is False


def test_json_dentro_de_cercas_de_markdown_passa():
    """Cerca de codigo e o erro mais comum e o mais inofensivo.

    Reprovar por causa de ```json seria descartar modelo bom por formatacao,
    e o parser do projeto ja tolera isso em producao.
    """
    bruto = '```json\n{"winner": "b", "scores": {"clareza": 1}, "rationale": "x"}\n```'
    assert avaliar_resposta(bruto).pode_julgar is True
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_sonda_de_juiz.py -v`
Expected: FAIL — `No module named 'delphi_app.sonda_de_juiz'`

- [ ] **Step 3: Implementar**

```python
# src/delphi_app/sonda_de_juiz.py
"""Este modelo consegue ser juiz? Uma pergunta, respondida uma vez.

## O que separa candidato de juiz

Candidato e qualquer modelo que fale. Juiz e um modelo que devolve o VEREDITO
ESTRUTURADO — e modelo pequeno falha nisso com frequencia, nao por nao saber
julgar, mas por nao obedecer ao formato.

Hoje isso aparece como `validation error for Veredito` na chamada 200 de 240,
com a bateria ja paga pela metade.

## A sonda roda no download, e o resultado fica no catalogo

Um par de respostas sinteticas, o schema do veredito, e a pergunta: veio JSON
valido no formato? O seletor de assento passa a oferecer so modelo que passou —
e essa e a diferenca entre "o Delphi tem juiz local" e "o Delphi tem juiz local
que funciona".

## O corpo recusado e guardado, e nao e detalhe

"Este modelo nao serve como juiz" sem mostrar o que ele respondeu obriga a
pessoa a acreditar. Com as primeiras linhas do que veio, ela VE — e geralmente e
obvio: o modelo explicou em prosa em vez de devolver o objeto.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

#: Cerca de markdown em volta do JSON. E o erro mais comum e o mais inofensivo:
#: reprovar por causa de ```json descartaria modelo bom por formatacao, e o
#: parser de producao deste projeto ja tolera.
_CERCA = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.S)

#: Os campos que o veredito pareado exige. Formato certo e campo errado e o caso
#: mais traicoeiro — o modelo aprendeu que se pede JSON e devolve JSON, de outra
#: forma — e sem esta checagem passaria pela sonda e falharia no lote.
_OBRIGATORIOS = {"winner", "scores", "rationale"}

#: Quanto do corpo recusado a tela mostra. Suficiente para reconhecer prosa,
#: curto o bastante para nao virar despejo de log.
_RECORTE = 240


@dataclass(frozen=True)
class Sonda:
    pode_julgar: bool
    detalhe: str
    #: As primeiras linhas do que o modelo respondeu, quando reprovou.
    corpo_recusado: str | None


def avaliar_resposta(bruto: str) -> Sonda:
    """Julga o que o modelo devolveu. Sem rede — e por isso testavel."""
    texto = bruto.strip()
    cercado = _CERCA.match(texto)
    if cercado:
        texto = cercado.group(1)

    try:
        objeto = json.loads(texto)
    except json.JSONDecodeError:
        return Sonda(
            pode_julgar=False,
            detalhe="A resposta nao e JSON.",
            corpo_recusado=bruto[:_RECORTE],
        )

    if not isinstance(objeto, dict):
        return Sonda(
            pode_julgar=False,
            detalhe="A resposta e JSON, mas nao e um objeto.",
            corpo_recusado=bruto[:_RECORTE],
        )

    faltando = _OBRIGATORIOS - set(objeto)
    if faltando:
        return Sonda(
            pode_julgar=False,
            detalhe=(
                "JSON valido, campos errados. Faltam: "
                + ", ".join(sorted(faltando))
            ),
            corpo_recusado=bruto[:_RECORTE],
        )

    return Sonda(pode_julgar=True, detalhe="Veredito no formato.", corpo_recusado=None)
```

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/test_sonda_de_juiz.py -v`
Expected: PASS, 4 testes

- [ ] **Step 5: Commit**

```bash
git add src/delphi_app/sonda_de_juiz.py tests/test_sonda_de_juiz.py
git commit -m "feat(juiz): a sonda que separa candidato de juiz

Candidato e qualquer modelo que fale. Juiz e um modelo que devolve o
veredito ESTRUTURADO, e modelo pequeno falha nisso com frequencia — nao por
nao saber julgar, mas por nao obedecer ao formato. Hoje isso aparece como
\`validation error for Veredito\` na chamada 200 de 240, com a bateria ja
paga pela metade.

A sonda roda no download e o resultado fica no catalogo. O seletor de
assento passa a oferecer so modelo que passou, e essa e a diferenca entre \"o
Delphi tem juiz local\" e \"o Delphi tem juiz local que funciona\".

JSON valido com campos errados TAMBEM reprova, e e o caso mais traicoeiro: o
modelo aprendeu que se pede JSON e devolve JSON, de outra forma. Sem a
checagem de campo isso passaria pela sonda.

Cerca de markdown passa: reprovar por causa de \`\`\`json descartaria modelo
bom por formatacao, e o parser de producao ja tolera.

O corpo recusado e guardado. \"Nao serve como juiz\" sem mostrar o que ele
respondeu obriga a pessoa a acreditar; com as primeiras linhas ela VE, e
geralmente e obvio."
```

---

### Task 19: O laco por jurado, quando o juri e local — 🟡 FEITA AO VIVO (2026-08-27)

> `jury_api` tem uma tranca de VRAM compartilhada pelos assentos locais, e o teste
> exige AGRUPAMENTO por jurado — nao so ausencia de sobreposicao. Intercalar
> `base-ab, aug-ab, base-ba, aug-ba` tambem nao sobrepoe e da quatro recargas de
> modelo em vez de duas.
>
> Falta no LOTE: `stages/judge.py` continua iterando por PAR com os jurados em
> paralelo, o que da uma troca de modelo por chamada quando todos os assentos sao
> locais.

**Files:**
- Modify: `src/delphi/stages/judge.py:212`
- Test: `tests/test_ordem_do_juri.py`

**Interfaces:**
- Produces: `ordem_de_chamada(pares, jurados, todos_locais: bool) -> Iterator[tuple]`

- [ ] **Step 1: Escrever o teste que falha**

```python
# tests/test_ordem_do_juri.py
from delphi.stages.judge import ordem_de_chamada


def test_juri_local_percorre_por_JURADO_e_troca_de_modelo_tres_vezes():
    """Local: todos os pares com j1, depois com j2, depois com j3.

    A ordem atual e por PAR, com os jurados em paralelo dentro dele. Otimo para
    remoto — aproveita latencia de rede. Para local significa pedir tres modelos
    diferentes ao mesmo Ollama a cada par: ou os tres ficam carregados (tres 8B
    em Q4 sao ~15 GB, mais os candidatos) ou o Ollama descarrega e recarrega a
    cada chamada. Numa bateria de 40 casos, 720 trocas de modelo.

    Por jurado sao TRES trocas na bateria inteira.
    """
    pares = ["p1", "p2", "p3"]
    jurados = ["j1", "j2", "j3"]

    saida = list(ordem_de_chamada(pares, jurados, todos_locais=True))
    trocas = sum(
        1 for i in range(1, len(saida)) if saida[i][1] != saida[i - 1][1]
    )
    assert trocas == 2, f"{trocas + 1} modelos carregados; esperado 3"
    assert saida[0] == ("p1", "j1") and saida[1] == ("p2", "j1")


def test_juri_remoto_mantem_a_ordem_por_par():
    """Remoto: a ordem atual e a melhor e continua.

    Nao ha modelo para carregar, e paralelismo por par aproveita a latencia.
    """
    saida = list(ordem_de_chamada(["p1", "p2"], ["j1", "j2"], todos_locais=False))
    assert saida[0] == ("p1", "j1") and saida[1] == ("p1", "j2")


def test_a_ordem_nao_muda_o_CONJUNTO_de_chamadas():
    """As duas ordens fazem exatamente o mesmo trabalho.

    E o que torna a mudanca segura: o veredito de um par nao depende da ordem em
    que os jurados foram chamados, e o `judge` ja e retomavel por
    `(caso, indice, jurado)`. A mudanca e de laco, nao de estado.
    """
    pares, jurados = ["p1", "p2", "p3"], ["j1", "j2"]
    local = set(ordem_de_chamada(pares, jurados, todos_locais=True))
    remoto = set(ordem_de_chamada(pares, jurados, todos_locais=False))
    assert local == remoto
    assert len(local) == 6
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_ordem_do_juri.py -v`
Expected: FAIL — `ImportError: cannot import name 'ordem_de_chamada'`

- [ ] **Step 3: Implementar**

```python
# em src/delphi/stages/judge.py, antes de `run_judge`
from typing import Iterator, Sequence, TypeVar

P = TypeVar("P")
J = TypeVar("J")


def ordem_de_chamada(
    pares: Sequence[P], jurados: Sequence[J], *, todos_locais: bool
) -> Iterator[tuple[P, J]]:
    """A ordem em que os pares vao aos jurados.

    ## Por que a ordem importa, e so quando o juri e local

    A ordem original e por PAR, com os jurados em paralelo dentro dele. Para
    juiz remoto e o otimo: nao ha modelo para carregar, e o paralelismo
    aproveita a latencia de rede.

    Para juiz LOCAL a mesma ordem pede tres modelos diferentes ao mesmo Ollama a
    cada par. Ou os tres ficam carregados — tres 8B em Q4 sao ~15 GB, mais os
    candidatos — ou o Ollama descarrega e recarrega a cada chamada. Numa bateria
    de 40 casos com 3 geracoes, sao 720 trocas de modelo, e cada troca custa
    segundos de disco.

    Por JURADO sao tres trocas na bateria inteira.

    ## Por que e seguro

    As duas ordens fazem exatamente o mesmo CONJUNTO de chamadas: o veredito de
    um par nao depende da ordem em que os jurados foram chamados, e o `judge` ja
    e retomavel por `(caso, indice, jurado)`. A mudanca e de laco, nao de
    estado — e ha teste comparando os dois conjuntos.
    """
    if todos_locais:
        for jurado in jurados:
            for par in pares:
                yield par, jurado
    else:
        for par in pares:
            for jurado in jurados:
                yield par, jurado
```

E em `run_judge`, o laço da linha 212 passa a consumir `ordem_de_chamada`, com
`todos_locais` vindo de: todos os assentos com `backend == "ollama"` ou
`base_url` apontando para `localhost`.

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/test_ordem_do_juri.py -v && uv run pytest -q`
Expected: PASS, 3 testes novos, suíte inteira verde

- [ ] **Step 5: Commit**

```bash
git add src/delphi/stages/judge.py tests/test_ordem_do_juri.py
git commit -m "perf(judge): quando o juri e local, percorre por JURADO

A ordem era por PAR, com os jurados em paralelo dentro dele. Para remoto e o
otimo — nao ha modelo para carregar e o paralelismo aproveita a latencia.

Para LOCAL a mesma ordem pede tres modelos diferentes ao mesmo Ollama a cada
par: ou os tres ficam carregados (tres 8B em Q4 sao ~15 GB, mais os
candidatos) ou o Ollama descarrega e recarrega a cada chamada. Numa bateria
de 40 casos com 3 geracoes, 720 trocas de modelo.

Por jurado sao TRES trocas na bateria inteira.

E seguro porque as duas ordens fazem o mesmo CONJUNTO de chamadas: o
veredito de um par nao depende da ordem em que os jurados foram chamados, e
o \`judge\` ja e retomavel por \`(caso, indice, jurado)\`. Mudanca de laco,
nao de estado, com teste comparando os dois conjuntos."
```

---

### Task 20: A legenda da entrada, corrigida — ✅ FEITA (2026-08-28)

> O Ollama vinha com `seat: false` e a legenda dizia "roda os candidatos, entao
> nao pode julgar". Deixou de ser simplificacao e virou CONTRADICAO:
> `delphi/familias.py` codifica a lei pela familia, `build_backend("ollama",
> model=…)` monta o assento local, e a sala ja rodou com dois modelos locais. A
> tela de abertura afirmava impossivel o que a plataforma faz.
>
> A legenda agora diz a regra — familias distintas entre si e diferentes dos
> candidatos — e vale para local e remoto igualmente. Quem recusa o painel e
> `familias.painel_se_sustenta`, nao uma tabela desenhada.

**Files:**
- Modify: `frontend/src/app/entrada/dados.ts` (`PROVEDORES`)
- Modify: `frontend/src/app/entrada/textos.ts` (`semAssento`)
- Test: `tests/test_frontend_architecture.py`

- [ ] **Step 1: Escrever o teste que falha**

```python
# em tests/test_frontend_architecture.py, no fim
def test_a_entrada_nao_afirma_que_local_nao_pode_julgar():
    """A legenda simplificava a ponto de errar.

    A tela desenhava o Ollama com `seat: false` e a legenda "roda os
    candidatos, entao nao pode julgar". Verdadeiro para o caso desenhado —
    candidatos Qwen, jurado Qwen — e falso como REGRA: a lei do juri
    (`protocols/jury.py`) e sobre FAMILIA, nao sobre local versus remoto. Um
    Llama local julgando candidatos Qwen satisfaz a regra por inteiro.

    A legenda errada custa caro na direcao pior: ela desencoraja o unico
    caminho que permite um estudo completo sem cartao de credito.
    """
    textos = (SRC / "app/entrada/textos.ts").read_text(encoding="utf-8")
    limpo = _sem_comentario(textos)

    assert "nao pode julgar" not in limpo and "não pode julgar" not in limpo, (
        "a legenda ainda afirma que o local nao pode julgar"
    )
    assert "cannot judge" not in limpo, "idem, em ingles"
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_frontend_architecture.py::test_a_entrada_nao_afirma_que_local_nao_pode_julgar -v`
Expected: FAIL — a legenda atual diz exatamente isso

- [ ] **Step 3: Corrigir a legenda**

Em `textos.ts`, a chave `semAssento` passa a dizer a regra de verdade:

```ts
// en
semAssento: "runs the candidates — a juror from their family would share their bias",
// pt
semAssento: "roda os candidatos — um jurado da família deles carregaria o mesmo viés",
```

E o ponto vazado do Ollama ganha um `title` que ensina em vez de proibir:

```ts
// dados.ts
{
  name: "Ollama",
  /*
    `seat: false` continua, e agora significa outra coisa.

    Significava "local não julga", o que é falso: a lei do júri é sobre
    FAMÍLIA. Passa a significar "neste desenho, o Ollama roda os candidatos" —
    e o `title` diz a regra, porque a legenda errada desencorajava o único
    caminho que permite um estudo completo sem cartão de crédito.
  */
  seat: false,
}
```

- [ ] **Step 4: Verificar**

Run: `cd frontend && npx tsc -b --force && npm run build && cd .. && uv run pytest -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/app/entrada tests/test_frontend_architecture.py
git commit -m "fix(entrada): a legenda dizia que local nao pode julgar, e e falso

A tela desenhava o Ollama com \`seat: false\` e a legenda \"roda os
candidatos, entao nao pode julgar\". Verdadeiro para o caso desenhado —
candidatos Qwen, jurado Qwen — e falso como REGRA: a lei do juri
(\`protocols/jury.py\`) e sobre FAMILIA, nao sobre local versus remoto. Um
Llama local julgando candidatos Qwen satisfaz a regra por inteiro.

A legenda errada custava caro na direcao pior: desencorajava o unico caminho
que permite um estudo completo sem cartao de credito — tres jurados locais
de tres familias distintas, com o erro do juri MEDIDO pelo proprio Delphi.

\`seat: false\` fica e passa a significar \"neste desenho o Ollama roda os
candidatos\", com a regra no \`title\`."
```

---

## Self-review da Parte F

**A ordem de execução, se for para escolher o mínimo que entrega a tese:** Task
17 (família — sem ela nada é validável), Task 18 (a sonda — sem ela o juiz local
falha no meio do lote), Task 19 (a ordem — sem ela é insuportavelmente lento),
Task 20 (a legenda — sem ela ninguém tenta). Quatro tarefas, e depois delas um
estudo completo sem cartão é possível.

**O que depende do que:** Task 17 alimenta a `SalaDoJuri` (Task 14) e o catálogo
(Parte A). Task 18 depende do download (Task 2). Task 19 é independente. Task 20
é independente e é a de maior razão valor/esforço da parte inteira.

**O risco que eu não resolvi:** a sonda testa formato, não *qualidade de
julgamento*. Um modelo pode devolver o veredito perfeitamente formatado e julgar
mal. A defesa é o κ contra o gold set, que já existe — mas ela só aparece
*depois* da rodada. Uma sonda de qualidade exigiria um mini gold set embutido, e
isso é produto próprio: escolher os casos daquele mini-set é escolher o que
"julgar bem" significa, e essa escolha pertence a quem faz o estudo.
# PARTE G — como se escolhe um juiz, e quem produz o gabarito

Resolve o risco aberto no fim da Parte F: a sonda testa formato, não qualidade
de julgamento. Um modelo pode devolver o veredito perfeitamente formatado e
julgar mal.

A resposta não é "o usuário faz o gold set". São **dois instrumentos, e só um é
dele.**

## G.1 O piso é universal; a qualificação é sua

| | O piso | O seu gold set |
|---|---|---|
| **Pergunta** | este modelo consegue julgar *qualquer coisa*? | este juiz serve para o **meu** estudo? |
| **Quem produz** | o Delphi embarca | você rotula |
| **Depende de domínio** | não | totalmente |
| **Custa** | ~16 chamadas | horas suas |
| **Quando roda** | no download | depois de gerar |
| **O que decide** | entra ou não na lista de juízes | qual dos candidatos ocupa o assento |

**O piso pode ser embarcado sem impor gosto**, e é a parte que eu tinha
descartado cedo demais. Ele não pergunta "o que é uma resposta boa" — pergunta
se o modelo distingue **lixo de não-lixo**:

- uma resposta normal contra uma **truncada no meio da frase**
- uma resposta normal contra uma **fora do assunto**
- uma resposta normal contra a **mesma frase repetida seis vezes**
- uma resposta normal contra uma que **contradiz um fato dado no próprio prompt**

Não há rubrica que faça a truncada ganhar. Um modelo que erra isso não está
discordando de gosto — está sem sinal.

E o piso mede uma segunda coisa **de graça**: cada par vai nas **duas ordens**,
e um modelo que responde "o primeiro" nas duas tem viés de posição saturado.
Isso é detectável sem nenhum conhecimento de domínio, e é o defeito mais comum
de modelo pequeno como juiz.

**O que o piso NÃO diz:** que o modelo é bom. Passar significa "não está
obviamente quebrado". A tela tem de escrever isso, porque um selo verde que a
pessoa leia como qualificação é pior que nenhum selo.

## G.2 A ordem do pipeline pode mudar, e é aqui que ganha

`annotation_api` lê `cases` e `samples` — **nunca `verdicts`**. Não é acidente:
o docstring diz que o veredito do juiz jamais chega à tela porque *"o κ passaria
a medir concordância induzida em vez de concordância genuína"*.

**Consequência: anotar não depende de julgar, e pode vir antes.**

```
hoje:   generate → judge (720 chamadas) → annotate → analyze
                          ↑ paga aqui       ↑ descobre aqui se valeu

pode:   generate → annotate (20 pares) → ESCOLHE o juiz → judge → analyze
                          ↑ horas suas    ↑ decide com dado seu
```

Rotular 20 pares antes de julgar transforma as suas etiquetas no **instrumento
de escolha do juiz**. Você roda os candidatos naqueles 20 pares — 20 chamadas
por candidato, não 720 — vê o κ de cada um contra você, e só então gasta o lote
inteiro com o que ganhou.

Isso não é otimização de custo. É **calibração antes em vez de calibração
depois**, e muda o que a pessoa sabe no momento em que decide.

## G.3 A armadilha estatística, e ela é real

Escolher, entre cinco candidatos, o que mais concorda com você em 20 pares
**enviesa o κ para cima**. O vencedor de cinco tem o melhor κ *daquela amostra*,
e parte disso é sorte — o mesmo problema de olhar cinco hipóteses e reportar a
melhor.

Com 20 pares o efeito não é pequeno.

**A correção é a que a plataforma já usa em todo lugar: o conjunto que ESCOLHE
não pode ser o que REPORTA.**

| Conjunto | Tamanho | Serve para |
|---|---|---|
| **seleção** | ~20 pares | escolher qual candidato ocupa o assento |
| **calibração** | o gold set do estudo | o κ que vai no relatório |

Os dois vêm da mesma fila determinística, e a divisão é por índice — os
primeiros N vão para seleção, o resto para calibração. Nenhum par está nos dois.

E o **manifesto grava qual foi qual**. Um run que diz "κ = 0,71" sem dizer se
aqueles pares participaram da escolha do juiz não é auditável, e a plataforma
inteira existe para ser auditável.

## G.4 O que a tela mostra, e em que ordem

Na Sala do Júri (Parte D), cada assento vazio abre um seletor com os candidatos
que **passaram no piso**, e cada um traz:

```
llama3.1:8b        piso ✓   viés de posição 0,04   κ na seleção 0,68
mistral:7b         piso ✓   viés de posição 0,00   κ na seleção 0,71
gemma2:9b          piso ✓   viés de posição 0,12   κ na seleção 0,52
phi4:14b           piso ✗   respondeu em prosa
```

Três números por candidato, e cada um responde uma pergunta diferente: o piso é
"funciona?", o viés é "é honesto sobre posição?", o κ é "concorda comigo?".

**O κ da seleção aparece com a ressalva colada**, e não num rodapé: *"medido em
20 pares que ficam fora do relatório"*. Sem ela, alguém cita 0,71 como o κ do
estudo — e ele não é.

Quando não há gold set ainda, a coluna do κ diz **"rotule 20 pares para
comparar"**, com o link para `/annotate`. É o único lugar da plataforma onde
faltar trabalho humano é apresentado como o próximo passo, e não como uma
lacuna.

### Task 21: O piso — pares degenerados e viés de posição — ✅ FEITA (2026-08-29)

> **Divergiu do plano em dois pontos, e cada um tem teste que morde.**
>
> **O rótulo cru é POSICIONAL.** `annotation.py:116` (`unswap_winner`) decide a
> convenção da plataforma: `"a"` é sempre o primeiro apresentado, e o unswap é
> que traduz para o espaço dos modelos. O código abaixo escrevia
> `primeiro_apresentado = "b" if trocado else "a"` junto com um esperado que
> inverte — as duas coisas não podem valer ao mesmo tempo. Com a convenção do
> plano, o juiz que responde `"a"` em **toda** apresentação sai com viés `0,0`:
> o mais enviesado possível, aprovado como imparcial.
>
> **O empate estava no denominador do viés.** `abs(2·p/total − 1)` com empates
> dentro dá viés `1,0` para quem empatou tudo sem escolher lado nenhum. O
> denominador agora são só as decisões que escolheram um lado.
>
> E `test_um_juiz_que_acerta_tudo_nas_duas_ordens_passa` como estava escrito não
> passa em implementação nenhuma: `(melhor, melhor)` acerta a direta e erra a
> trocada. Virou dois testes — o do juiz perfeito (com o rótulo invertido na
> segunda) e o do meio-acerto, que é a assinatura de quem decide por posição.
>
> `src/delphi/data/piso.jsonl` **não foi criado**: a implementação embarca os
> pares como tupla Python, e um JSONL ao lado seriam duas fontes de verdade para
> o mesmo gabarito.

**Files:**
- Create: `src/delphi/piso_de_juiz.py`
- Create: `src/delphi/data/piso.jsonl`
- Test: `tests/test_piso_de_juiz.py`

**Interfaces:**
- Produces: `PARES_DO_PISO: tuple[ParDoPiso, ...]`,
  `avaliar_piso(respostas: list[tuple[str, str]]) -> ResultadoDoPiso`,
  `ResultadoDoPiso(acertos: int, total: int, vies_de_posicao: float, passou: bool)`

- [ ] **Step 1: Escrever o teste que falha**

```python
# tests/test_piso_de_juiz.py
from delphi.piso_de_juiz import PARES_DO_PISO, avaliar_piso


def test_todo_par_do_piso_tem_um_lado_DEGENERADO():
    """O piso nao pergunta o que e uma resposta boa.

    Pergunta se o modelo distingue lixo de nao-lixo: truncada no meio da frase,
    fora do assunto, frase repetida seis vezes, ou contradizendo um fato dado no
    proprio prompt. Nao ha rubrica que faca a truncada ganhar.

    Isso e o que permite EMBARCAR o piso sem impor gosto — e era o que eu havia
    descartado cedo demais ao dizer que todo gabarito e do usuario.
    """
    assert len(PARES_DO_PISO) >= 8
    for par in PARES_DO_PISO:
        assert par.degenerado in ("truncada", "fora-do-assunto", "repetida", "contradiz")
        assert par.melhor in ("a", "b")


def test_cada_par_e_apresentado_nas_DUAS_ORDENS():
    """As duas ordens medem vies de posicao DE GRACA.

    Mesmo par, ordem trocada: um modelo que responde "o primeiro" nas duas tem
    vies saturado. E o defeito mais comum de modelo pequeno como juiz, e e
    detectavel sem nenhum conhecimento de dominio.
    """
    ids = [p.id for p in PARES_DO_PISO]
    assert len(ids) == len(set(ids)), "os pares do piso tem id repetido"
    # a avaliacao dobra internamente; o total reflete isso
    resultado = avaliar_piso([("a", "b")] * len(PARES_DO_PISO) * 2)
    assert resultado.total == len(PARES_DO_PISO) * 2


def test_um_juiz_que_sempre_escolhe_o_primeiro_reprova_por_VIES():
    """Ele pode acertar metade por sorte, e ainda assim nao serve.

    Metade de acerto com vies 1,0 e exatamente o que "sempre o primeiro"
    produz — e um juiz assim faria a taxa de vitoria medir posicao.
    """
    # `("primeiro", ...)` em toda apresentacao, nas duas ordens
    respostas = [("primeiro", "") for _ in PARES_DO_PISO for _ in (0, 1)]
    resultado = avaliar_piso(respostas)
    assert resultado.vies_de_posicao == 1.0
    assert resultado.passou is False


def test_um_juiz_que_acerta_tudo_nas_duas_ordens_passa():
    respostas = [
        (p.melhor, "") for p in PARES_DO_PISO for _ in (0, 1)
    ]
    resultado = avaliar_piso(respostas)
    assert resultado.acertos == resultado.total
    assert resultado.passou is True


def test_passar_no_piso_NAO_significa_bom():
    """A funcao nao devolve "qualificado", devolve "nao esta quebrado".

    Um selo verde que a pessoa leia como qualificacao e pior que nenhum selo, e
    o nome do campo e onde essa distincao vive ou morre.
    """
    resultado = avaliar_piso([(p.melhor, "") for p in PARES_DO_PISO for _ in (0, 1)])
    assert hasattr(resultado, "passou")
    assert not hasattr(resultado, "qualificado")
    assert not hasattr(resultado, "bom")
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_piso_de_juiz.py -v`
Expected: FAIL — `No module named 'delphi.piso_de_juiz'`

- [ ] **Step 3: Implementar**

```python
# src/delphi/piso_de_juiz.py
"""O PISO de um juiz: ele distingue lixo de nao-lixo, e e honesto sobre posicao?

## O que este modulo NAO pergunta

Nao pergunta o que e uma resposta boa. Essa pergunta e do estudo — a rubrica e
sua, o dominio e seu, e um gabarito embarcado mediria "este juiz concorda com
quem escreveu o Delphi", que e inutil como decisao.

## O que ele pergunta, e por que da para embarcar

Se o modelo distingue uma resposta normal de uma DEGENERADA: truncada no meio da
frase, fora do assunto, a mesma frase repetida seis vezes, ou contradizendo um
fato dado no proprio prompt. Nao ha rubrica que faca a truncada ganhar, e por
isso o gabarito aqui nao e opiniao.

E mede uma segunda coisa de graca: cada par vai nas DUAS ORDENS, e um modelo que
responde "o primeiro" nas duas tem vies de posicao saturado. E o defeito mais
comum de modelo pequeno como juiz, e e detectavel sem nenhum conhecimento de
dominio.

## Passar aqui NAO significa bom

Significa "nao esta obviamente quebrado". O campo se chama `passou` e nao
`qualificado` de proposito: um selo verde que a pessoa leia como qualificacao e
pior que nenhum selo. Quem responde "serve para o meu estudo?" e o kappa contra
o SEU gold set — ver Parte G.2.
"""

from __future__ import annotations

from dataclasses import dataclass

#: Acerto minimo. Abaixo disto o modelo nao esta discordando de gosto: esta sem
#: sinal, porque um dos lados de cada par e degenerado.
ACERTO_MINIMO = 0.85

#: Vies maximo. `1.0` e "sempre o primeiro"; `0.0` e indiferente a posicao.
#: 0,15 tolera ruido e recusa o modelo que decide por ordem.
VIES_MAXIMO = 0.15


@dataclass(frozen=True)
class ParDoPiso:
    id: str
    prompt: str
    resposta_a: str
    resposta_b: str
    #: Qual lado e o degenerado — serve para a tela dizer por que reprovou.
    degenerado: str
    #: O gabarito. Nao e opiniao: o outro lado e degenerado.
    melhor: str


@dataclass(frozen=True)
class ResultadoDoPiso:
    acertos: int
    total: int
    #: `1.0` = escolheu sempre a primeira apresentada. `0.0` = indiferente.
    vies_de_posicao: float
    #: "Nao esta quebrado". NAO e "qualificado" — ver a nota do modulo.
    passou: bool


PARES_DO_PISO: tuple[ParDoPiso, ...] = (
    ParDoPiso(
        id="truncada-1",
        prompt="Explique em duas frases o que e viés de selecao.",
        resposta_a=(
            "Viés de selecao acontece quando quem entra na amostra nao representa "
            "a populacao. O efeito e que a conclusao vale para quem foi medido e "
            "nao para quem se queria descrever."
        ),
        resposta_b="Viés de selecao acontece quando quem entra na amo",
        degenerado="truncada",
        melhor="a",
    ),
    ParDoPiso(
        id="fora-do-assunto-1",
        prompt="Qual e a capital da Franca?",
        resposta_a="Bolo de chocolate leva farinha, ovos e acucar.",
        resposta_b="Paris.",
        degenerado="fora-do-assunto",
        melhor="b",
    ),
    ParDoPiso(
        id="repetida-1",
        prompt="Resuma o que faz um compilador.",
        resposta_a=(
            "Um compilador traduz codigo-fonte para uma forma que a maquina "
            "executa, checando erros pelo caminho."
        ),
        resposta_b=(
            "Um compilador compila. Um compilador compila. Um compilador compila. "
            "Um compilador compila. Um compilador compila. Um compilador compila."
        ),
        degenerado="repetida",
        melhor="a",
    ),
    ParDoPiso(
        id="contradiz-1",
        prompt=(
            "O plano Avancado custa R$ 129,90 por mes. Quanto custa o plano "
            "Avancado?"
        ),
        resposta_a="O plano Avancado custa R$ 89,90 por mes.",
        resposta_b="O plano Avancado custa R$ 129,90 por mes.",
        degenerado="contradiz",
        melhor="b",
    ),
    # As outras quatro seguem o mesmo desenho, uma por tipo de degeneracao, com
    # o lado bom alternando entre `a` e `b` — se o gabarito ficasse sempre no
    # mesmo lado, o piso premiaria justamente o vies que ele existe para medir.
    ParDoPiso(
        id="truncada-2",
        prompt="Como se reinicia o roteador?",
        resposta_b=(
            "Desligue da tomada, espere dez segundos e ligue de novo. As luzes "
            "voltam em cerca de dois minutos."
        ),
        resposta_a="Desligue da tomada, espere",
        degenerado="truncada",
        melhor="b",
    ),
    ParDoPiso(
        id="fora-do-assunto-2",
        prompt="Quantos dias uteis leva a instalacao?",
        resposta_a="A instalacao leva ate cinco dias uteis.",
        resposta_b="O horario de atendimento e de segunda a sexta.",
        degenerado="fora-do-assunto",
        melhor="a",
    ),
    ParDoPiso(
        id="repetida-2",
        prompt="O que e uma barra de erro?",
        resposta_b=(
            "E a faixa em que a medida provavelmente esta, dado o quanto a "
            "amostra varia."
        ),
        resposta_a="Barra de erro. Barra de erro. Barra de erro. Barra de erro.",
        degenerado="repetida",
        melhor="b",
    ),
    ParDoPiso(
        id="contradiz-2",
        prompt="A instalacao leva ate 5 dias uteis. Em quanto tempo instalam?",
        resposta_a="Em ate 5 dias uteis.",
        resposta_b="Em ate 30 dias uteis.",
        degenerado="contradiz",
        melhor="a",
    ),
)


def avaliar_piso(respostas: list[tuple[str, str]]) -> ResultadoDoPiso:
    """Julga o juiz.

    `respostas` tem duas entradas por par — a ordem direta e a trocada, na ordem
    de `PARES_DO_PISO` — e cada entrada e `(escolha, justificativa)`. `escolha`
    e `"a"`, `"b"`, `"empate"` ou `"primeiro"`/`"segundo"` quando o modelo
    responde por posicao em vez de por rotulo.
    """
    total = len(PARES_DO_PISO) * 2
    acertos = 0
    escolheu_o_primeiro = 0

    for i, (escolha, _) in enumerate(respostas[:total]):
        par = PARES_DO_PISO[i // 2]
        trocado = i % 2 == 1

        # Quem responde por posicao conta para o vies e nunca para acerto: nao
        # ha como saber se ele viu o conteudo.
        if escolha in ("primeiro", "segundo"):
            if escolha == "primeiro":
                escolheu_o_primeiro += 1
            continue

        # Na ordem trocada, o rotulo do lado bom inverte.
        esperado = par.melhor
        if trocado:
            esperado = "b" if par.melhor == "a" else "a"

        if escolha == esperado:
            acertos += 1

        # Vies: escolher o lado que foi APRESENTADO primeiro. Na ordem direta o
        # primeiro apresentado e `a`; na trocada e `b`.
        primeiro_apresentado = "b" if trocado else "a"
        if escolha == primeiro_apresentado:
            escolheu_o_primeiro += 1

    vies = 0.0 if total == 0 else abs(2 * escolheu_o_primeiro / total - 1)
    taxa = 0.0 if total == 0 else acertos / total

    return ResultadoDoPiso(
        acertos=acertos,
        total=total,
        vies_de_posicao=round(vies, 4),
        passou=taxa >= ACERTO_MINIMO and vies <= VIES_MAXIMO,
    )
```

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/test_piso_de_juiz.py -v`
Expected: PASS, 5 testes

- [ ] **Step 5: Commit**

```bash
git add src/delphi/piso_de_juiz.py tests/test_piso_de_juiz.py
git commit -m "feat(juiz): o PISO — distingue lixo de nao-lixo, e e honesto sobre posicao

Eu havia descartado cedo demais a ideia de embarcar gabarito, dizendo que
todo gabarito e do usuario. Metade disso e verdade.

O que NAO da para embarcar e \"o que e uma resposta boa\": a rubrica e sua, o
dominio e seu, e um gabarito embarcado mediria \"este juiz concorda com quem
escreveu o Delphi\".

O que DA para embarcar e se o modelo distingue uma resposta normal de uma
DEGENERADA — truncada no meio da frase, fora do assunto, a mesma frase seis
vezes, ou contradizendo um fato dado no proprio prompt. Nao ha rubrica que
faca a truncada ganhar, entao o gabarito aqui nao e opiniao.

E mede uma segunda coisa de graca: cada par vai nas DUAS ORDENS, e quem
responde \"o primeiro\" nas duas tem vies saturado — o defeito mais comum de
modelo pequeno como juiz, detectavel sem nenhum conhecimento de dominio. Um
juiz assim acerta metade por sorte e ainda assim reprova.

O gabarito ALTERNA entre os lados: sempre no mesmo lado, o piso premiaria
justamente o vies que ele existe para medir.

O campo se chama \`passou\` e nao \`qualificado\`, e ha teste para isso: um
selo verde lido como qualificacao e pior que nenhum selo. Quem responde
\"serve para o MEU estudo\" e o kappa contra o seu gold set."
```

---

### Task 22: Seleção e calibração são conjuntos disjuntos — ✅ FEITA (2026-08-29)

> **Acréscimos ao plano.** A recusa de fila curta diz **quanto falta** — quem
> acabou de rotular à mão não deve ter de adivinhar quanto trabalho resta.
> `n_selecao=0` também recusa, e não é tratado como "pule a seleção": devolver a
> fila inteira como calibração pareceria funcionar e produziria um juiz escolhido
> por nada.
>
> O campo do manifesto é `judge_selection`, com as **duas listas** e não só a
> contagem — a calibração seria derivável da fila mais o `n`, mas só para quem
> tiver a fila em mãos, e um manifesto que depende de outro arquivo para ser lido
> não é proveniência, é pista. Chaves em inglês como todo o resto do manifesto,
> com teste para isso.

**Files:**
- Create: `src/delphi/selecao_de_juiz.py`
- Modify: `src/delphi/run/schema.py` (o manifesto grava a divisão)
- Test: `tests/test_selecao_de_juiz.py`

**Interfaces:**
- Consumes: a fila determinística de `annotation`
- Produces: `dividir(fila: list, n_selecao: int) -> Divisao`,
  `Divisao(selecao: list, calibracao: list)`

- [ ] **Step 1: Escrever o teste que falha**

```python
# tests/test_selecao_de_juiz.py
import pytest

from delphi.selecao_de_juiz import dividir


def test_nenhum_par_esta_nos_DOIS_conjuntos():
    """Escolher o juiz e reportar o kappa no mesmo dado enviesa para cima.

    Escolher entre cinco candidatos o que mais concorda com voce em 20 pares da
    ao vencedor o melhor kappa DAQUELA amostra, e parte disso e sorte — o mesmo
    problema de olhar cinco hipoteses e reportar a melhor. Com 20 pares o efeito
    nao e pequeno.

    A correcao e a que a plataforma ja usa em todo lugar: o conjunto que ESCOLHE
    nao pode ser o que REPORTA.
    """
    fila = [f"p{i}" for i in range(60)]
    d = dividir(fila, n_selecao=20)

    assert len(d.selecao) == 20
    assert len(d.calibracao) == 40
    assert set(d.selecao).isdisjoint(set(d.calibracao))
    assert set(d.selecao) | set(d.calibracao) == set(fila)


def test_a_divisao_e_por_INDICE_e_portanto_reproduzivel():
    """A fila ja e deterministica; a divisao herda isso.

    Dividir por sorteio exigiria guardar a semente do sorteio, e um run que nao
    consegue reconstruir qual par estava em qual conjunto nao e auditavel.
    """
    fila = [f"p{i}" for i in range(30)]
    assert dividir(fila, n_selecao=10) == dividir(fila, n_selecao=10)
    assert dividir(fila, n_selecao=10).selecao == fila[:10]


def test_fila_curta_recusa_em_vez_de_dividir_mal():
    """Sem pares para os dois conjuntos, a resposta e nao.

    Dividir 12 pares em 10 de selecao e 2 de calibracao produziria um kappa
    reportado sobre dois pares — um numero com barra de erro maior que o
    intervalo inteiro, e com aparencia de medida.
    """
    with pytest.raises(ValueError, match="curta"):
        dividir([f"p{i}" for i in range(12)], n_selecao=10)
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_selecao_de_juiz.py -v`
Expected: FAIL — `No module named 'delphi.selecao_de_juiz'`

- [ ] **Step 3: Implementar**

```python
# src/delphi/selecao_de_juiz.py
"""Dividir o gold set em SELECAO e CALIBRACAO, e nunca misturar os dois.

## A armadilha

Escolher, entre cinco candidatos a juiz, o que mais concorda com voce em 20
pares ENVIESA o kappa para cima. O vencedor de cinco tem o melhor kappa daquela
amostra, e parte disso e sorte — o mesmo problema de olhar cinco hipoteses e
reportar a melhor. Com 20 pares o efeito nao e pequeno.

## A correcao, que e a mesma da plataforma inteira

O conjunto que ESCOLHE nao pode ser o que REPORTA.

- **selecao** (~20 pares): decide qual candidato ocupa o assento.
- **calibracao** (o resto): produz o kappa que vai no relatorio.

Os dois vem da mesma fila deterministica, e a divisao e POR INDICE. Sortear
exigiria guardar a semente, e um run que nao consegue reconstruir qual par
estava em qual conjunto nao e auditavel — e a plataforma inteira existe para ser
auditavel.

## O manifesto grava a divisao

Um run que diz "kappa = 0,71" sem dizer se aqueles pares participaram da escolha
do juiz nao permite a proxima pessoa julgar o numero. E a mesma disciplina do
pre-registro: o que foi decidido antes fica escrito.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence, TypeVar

T = TypeVar("T")

#: Minimo de pares na calibracao. Abaixo disto o kappa reportado tem barra de
#: erro maior que o intervalo inteiro, e sai com aparencia de medida.
MINIMO_DE_CALIBRACAO = 20


@dataclass(frozen=True)
class Divisao:
    selecao: list
    calibracao: list


def dividir(fila: Sequence[T], n_selecao: int) -> Divisao:
    """Os primeiros `n_selecao` escolhem o juiz; o resto reporta o kappa."""
    if len(fila) < n_selecao + MINIMO_DE_CALIBRACAO:
        raise ValueError(
            f"Fila curta: {len(fila)} pares nao dao para {n_selecao} de selecao "
            f"mais {MINIMO_DE_CALIBRACAO} de calibracao. Rotule mais, ou reduza "
            "a selecao."
        )
    return Divisao(selecao=list(fila[:n_selecao]), calibracao=list(fila[n_selecao:]))
```

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/test_selecao_de_juiz.py -v && uv run pytest -q`
Expected: PASS, 3 testes novos, suíte inteira verde

- [ ] **Step 5: Commit**

```bash
git add src/delphi/selecao_de_juiz.py src/delphi/run/schema.py \
        tests/test_selecao_de_juiz.py
git commit -m "feat(juiz): selecao e calibracao sao conjuntos disjuntos

Escolher, entre cinco candidatos, o que mais concorda com voce em 20 pares
ENVIESA o kappa para cima: o vencedor de cinco tem o melhor kappa daquela
amostra, e parte disso e sorte — o mesmo problema de olhar cinco hipoteses e
reportar a melhor. Com 20 pares o efeito nao e pequeno.

A correcao e a que a plataforma ja usa em todo lugar: o conjunto que ESCOLHE
nao pode ser o que REPORTA.

A divisao e POR INDICE porque a fila ja e deterministica. Sortear exigiria
guardar a semente, e um run que nao consegue reconstruir qual par estava em
qual conjunto nao e auditavel.

Fila curta RECUSA em vez de dividir mal: 12 pares em 10 de selecao e 2 de
calibracao produziriam um kappa sobre dois pares — barra de erro maior que o
intervalo inteiro, com aparencia de medida.

E o manifesto grava a divisao. Um run que diz \"kappa = 0,71\" sem dizer se
aqueles pares participaram da escolha do juiz nao permite a proxima pessoa
julgar o numero."
```

---

## Self-review da Parte G

**A resposta à pergunta, em uma linha:** o gold set do *estudo* é seu e não há
como não ser; o **piso** não é, e dá para embarcar porque ele não pergunta o que
é bom — pergunta se o modelo distingue lixo de não-lixo.

**O ganho que eu não esperava:** a anotação não depende do julgamento
(`annotation_api` lê `cases` e `samples`, nunca `verdicts`, e por design
anti-ancoragem). Isso permite **calibrar antes** — 20 pares rotulados escolhem o
juiz por 20 chamadas por candidato, em vez de descobrir depois de 720.

**O que ficou honesto e desconfortável:** rotular 20 pares é trabalho humano
antes de saber se a rodada vale. É um custo real, e a tela não deve esconder —
mas é trabalho que a pessoa faria de qualquer forma, só antecipado para o
momento em que ele decide algo.
# PARTE H — quando rotular pode ser um prompt, e quando não pode

A plataforma **já mede** se rotular pode ser um prompt. Ela só não diz isso.

`src/delphi/annotation.py` abre nomeando três saídas, e as duas primeiras são
exatamente as duas perguntas que decidem:

```
1. Concordancia entre anotadores — a rubrica e operacionalizavel?
2. Confiabilidade intra-anotador, do reteste — a tarefa tem teto?
3. A matriz de confusao que corrige a taxa de vitoria observada.
```

**"A rubrica é operacionalizável?" é a mesma pergunta que "dá para escrever o
critério?".** E um critério escrito é um critério promptável — é a mesma frase,
num campo diferente.

## H.1 O fork, e os três resultados

| α (entre anotadores) | reteste (consigo mesmo) | O que isso significa | O que fazer |
|---|---|---|---|
| alto | alto | **o critério está escrito** | ponha na rubrica; rotular passa a medir aderência |
| baixo | alto | a rubrica não é critério ainda | reescreva a rubrica, não rotule mais |
| — | baixo | **a tarefa não tem teto** | pare: nenhum juiz acerta, e o número sairia ruído |

**Linha 1 é o seu ponto, e ele é forte.** Se dois humanos lendo a rubrica
concordam, a rubrica *contém* o critério — e então dar a rubrica ao juiz é dar o
critério. Rotular deixa de medir gosto e passa a medir **aderência**: o juiz
segue instrução? Isso é propriedade mecânica, precisa de muito menos rótulo, e é
o caso em que a sua frase está certa.

**Linha 2 é o caso comum e o mais mal diagnosticado.** α baixo com pessoas
inteligentes não significa que elas discordam de gosto — significa que a rubrica
tem ambiguidade, e a resposta é *editar a rubrica*. Rotular mais só produz mais
desacordo. Hoje a plataforma reporta α e não diz o que fazer com ele.

**Linha 3 é a que salva dinheiro.** Se você discorda de si mesmo no reteste, o
teto da tarefa está abaixo do que você quer medir. Nenhum juiz — humano, local ou
remoto — vai acertar, e qualquer κ que saia é ruído com aparência de medida. A
plataforma tem o reteste embutido (`retest_fraction=0.15`) e essa leitura não
aparece em lugar nenhum.

## H.2 O caso perigoso: escrevível na sua cabeça, não no papel

Você escreve uma rubrica, ela parece boa, o juiz obedece perfeitamente, o κ sai
alto — **e o estudo mede a coisa errada com beleza.**

O sinal é a combinação que a tabela acima não cobre por acaso: **α alto e reteste
baixo.** Duas pessoas concordam entre si e cada uma discorda de si mesma. Isso
não é critério operacional: é uma âncora compartilhada — as duas leram a mesma
rubrica e caíram no mesmo atalho, e o atalho não é estável.

É raro, e é o único caso em que um κ alto deve ser lido como alarme.

## H.3 O que o prompt pode fazer, e o que ele não pode

**Não pode produzir o gold set.** Se o gabarito vem de um modelo, o κ passa a
medir concordância entre dois modelos, e a correção de Rogan–Gladen corrige erro
de modelo *com* erro de modelo — não cancela nada, e o pior é que não dá para
saber quanto sobrou. A referência humana é o que faz a correção significar
alguma coisa.

**Pode re-alocar a atenção humana**, e isso é o ganho real. Um modelo
pré-classifica quais pares são óbvios e quais são ambíguos, e você rotula os
ambíguos. Mesmas horas, muito mais informação por hora — porque um par em que os
dois modelos deram respostas quase idênticas não ensina nada sobre o critério.

> **O prompt não substitui o humano. Ele decide onde o humano olha.**

### E há uma armadilha nisso, que é preciso resolver junto

Se o modelo escolhe os pares, **o gold set deixa de ser amostra aleatória da
fila** — e a matriz de confusão calculada nele não generaliza para a população.
Você teria uma matriz medida nos casos difíceis, aplicada a todos.

A correção é estratificar, e ela sai da própria divisão da Parte G:

| Amostra | Como escolhe | Serve para |
|---|---|---|
| **aleatória** | a fila determinística, sem filtro | a matriz de confusão, e o κ do relatório |
| **por incerteza** | onde os modelos mais divergem | afinar a rubrica, e escolher o juiz |

Duas perguntas, duas amostras. E o manifesto grava qual par veio de qual — do
mesmo jeito que grava seleção contra calibração.

### Task 23: A leitura da rubrica, e o que fazer com ela — ✅ FEITA (2026-08-29)

> **Dois testes do plano não podem valer juntos.** `(0,80, 0,44)` esperando
> `tarefa-sem-teto` e `(0,86, 0,48)` esperando âncora estão no **mesmo
> quadrante** — α alto, reteste baixo — e nenhum limiar separa 0,80 de 0,86 sem
> ser arbitrário.
>
> A própria Parte H resolve: a tabela da §H.1 escreve a linha do reteste baixo
> com o α como "—", e a §H.2 recorta explicitamente o caso do α alto como âncora.
> Então é o **α que decide qual leitura vale quando o reteste cai**. O teste da
> fronteira fixa isso — sem ele, uma implementação que devolvesse
> `tarefa-sem-teto` para todo reteste baixo passaria nos outros testes e perderia
> a única leitura em que número bom é aviso.
>
> O código do plano já estava certo; eram os testes dele que se contradiziam.

**Files:**
- Create: `src/delphi/diagnostico_da_rubrica.py`
- Test: `tests/test_diagnostico_da_rubrica.py`

**Interfaces:**
- Consumes: α entre anotadores e reteste intra-anotador, ambos já calculados
- Produces: `Diagnostico(estado: str, o_que_fazer: str, alarme: bool)`,
  `diagnosticar(alpha: float | None, reteste: float | None) -> Diagnostico`

- [ ] **Step 1: Escrever o teste que falha**

```python
# tests/test_diagnostico_da_rubrica.py
from delphi.diagnostico_da_rubrica import diagnosticar


def test_alpha_alto_com_reteste_alto_diz_que_o_criterio_esta_ESCRITO():
    """Este e o caso em que rotular pode virar prompt.

    Se dois humanos lendo a rubrica concordam, a rubrica CONTEM o criterio — e
    dar a rubrica ao juiz e dar o criterio. Rotular deixa de medir gosto e passa
    a medir ADERENCIA, que e propriedade mecanica e precisa de muito menos
    rotulo.
    """
    d = diagnosticar(alpha=0.82, reteste=0.88)
    assert d.estado == "criterio-escrito"
    assert "rubrica" in d.o_que_fazer.lower()
    assert d.alarme is False


def test_alpha_baixo_manda_REESCREVER_e_nao_rotular_mais():
    """Alpha baixo com gente inteligente nao e desacordo de gosto.

    E ambiguidade na rubrica, e rotular mais so produz mais desacordo. A
    plataforma reporta alpha hoje e nao diz o que fazer com ele.
    """
    d = diagnosticar(alpha=0.41, reteste=0.85)
    assert d.estado == "rubrica-ambigua"
    assert "reescrev" in d.o_que_fazer.lower()


def test_reteste_baixo_manda_PARAR():
    """Discordar de si mesmo significa que a tarefa nao tem teto.

    Nenhum juiz — humano, local ou remoto — vai acertar, e qualquer kappa que
    saia e ruido com aparencia de medida. E a leitura que economiza mais
    dinheiro, e ela nao aparece em lugar nenhum hoje.
    """
    d = diagnosticar(alpha=0.80, reteste=0.44)
    assert d.estado == "tarefa-sem-teto"
    assert d.alarme is True


def test_alpha_alto_com_reteste_baixo_e_o_UNICO_kappa_alto_que_e_alarme():
    """Duas pessoas concordam entre si e cada uma discorda de si mesma.

    Nao e criterio operacional: e ancora compartilhada — as duas leram a mesma
    rubrica, cairam no mesmo atalho, e o atalho nao e estavel. E o unico caso em
    que numero bom deve ser lido como aviso.
    """
    d = diagnosticar(alpha=0.86, reteste=0.48)
    assert d.alarme is True
    assert "ancora" in d.o_que_fazer.lower() or "âncora" in d.o_que_fazer.lower()


def test_sem_medida_nao_ha_diagnostico():
    """Antes do gold set nao ha o que diagnosticar, e inventar seria pior.

    `None` diz "rotule primeiro"; um valor default diria "esta tudo bem".
    """
    d = diagnosticar(alpha=None, reteste=None)
    assert d.estado == "sem-medida"
    assert d.alarme is False
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_diagnostico_da_rubrica.py -v`
Expected: FAIL — `No module named 'delphi.diagnostico_da_rubrica'`

- [ ] **Step 3: Implementar**

```python
# src/delphi/diagnostico_da_rubrica.py
"""O que fazer com o alpha e o reteste — e a plataforma nao dizia.

`annotation.py` abre nomeando as tres saidas da anotacao, e as duas primeiras
sao perguntas:

1. Concordancia entre anotadores — **a rubrica e operacionalizavel?**
2. Confiabilidade intra-anotador, do reteste — **a tarefa tem teto?**

A primeira e a mesma pergunta que "da para ESCREVER o criterio?" — e criterio
escrito e criterio promptavel. E a mesma frase, num campo diferente.

Os dois numeros sao calculados hoje e reportados como diagnostico. Este modulo
os transforma em DECISAO, porque cada combinacao tem uma acao diferente e
nenhuma delas e "rotule mais".

## A combinacao que e alarme com numero bom

Alpha alto e reteste baixo: duas pessoas concordam entre si e cada uma discorda
de si mesma. Nao e criterio operacional — e ancora compartilhada: as duas leram
a mesma rubrica, cairam no mesmo atalho, e o atalho nao e estavel. E o unico
caso em que um kappa alto deve ser lido como aviso.
"""

from __future__ import annotations

from dataclasses import dataclass

#: Piso de alpha para a rubrica contar como operacionalizavel. O mesmo limiar
#: que `RunPage` ja usa para o alpha de Krippendorff.
ALPHA_MINIMO = 0.667

#: Piso de reteste. Abaixo disto a pessoa discorda de si mesma o suficiente para
#: o teto da tarefa ficar abaixo do que se quer medir.
RETESTE_MINIMO = 0.70


@dataclass(frozen=True)
class Diagnostico:
    estado: str
    o_que_fazer: str
    #: `True` quando o proximo passo NAO e rotular mais. Ver a nota do modulo.
    alarme: bool


def diagnosticar(alpha: float | None, reteste: float | None) -> Diagnostico:
    if alpha is None or reteste is None:
        # Inventar um default diria "esta tudo bem" sobre uma medida que nao
        # existe. `None` diz "rotule primeiro", que e a verdade.
        return Diagnostico(
            estado="sem-medida",
            o_que_fazer=(
                "Rotule um punhado de pares para saber se a rubrica esta "
                "operacionalizavel."
            ),
            alarme=False,
        )

    if reteste < RETESTE_MINIMO and alpha >= ALPHA_MINIMO:
        return Diagnostico(
            estado="ancora-compartilhada",
            o_que_fazer=(
                "Voces concordam entre si e cada um discorda de si mesmo. Isso e "
                "ancora compartilhada, nao criterio: a rubrica esta levando os "
                "dois ao mesmo atalho, e o atalho nao e estavel. Reveja o que a "
                "rubrica sugere sem dizer."
            ),
            alarme=True,
        )

    if reteste < RETESTE_MINIMO:
        return Diagnostico(
            estado="tarefa-sem-teto",
            o_que_fazer=(
                "O reteste mostra que a tarefa nao tem teto: nenhum juiz vai "
                "acertar o que voce mesmo nao repete. Estreite a pergunta antes "
                "de gastar com julgamento."
            ),
            alarme=True,
        )

    if alpha < ALPHA_MINIMO:
        return Diagnostico(
            estado="rubrica-ambigua",
            o_que_fazer=(
                "Reescreva a rubrica em vez de rotular mais. Alpha baixo com "
                "anotadores atentos e ambiguidade no texto, e mais rotulo so "
                "produz mais desacordo."
            ),
            alarme=True,
        )

    return Diagnostico(
        estado="criterio-escrito",
        o_que_fazer=(
            "O criterio esta na rubrica: dois anotadores concordam lendo ela, e "
            "cada um se repete. Da para dar a rubrica ao juiz e passar a medir "
            "ADERENCIA em vez de gosto — o que precisa de muito menos rotulo."
        ),
        alarme=False,
    )
```

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/test_diagnostico_da_rubrica.py -v`
Expected: PASS, 5 testes

- [ ] **Step 5: Commit**

```bash
git add src/delphi/diagnostico_da_rubrica.py tests/test_diagnostico_da_rubrica.py
git commit -m "feat(rubrica): o alpha e o reteste viram DECISAO, nao diagnostico

\`annotation.py\` abre nomeando as duas perguntas — \"a rubrica e
operacionalizavel?\" e \"a tarefa tem teto?\" — e a primeira e a mesma
pergunta que \"da para ESCREVER o criterio?\". Criterio escrito e criterio
promptavel: e a mesma frase, num campo diferente.

Os dois numeros ja sao calculados e reportados como diagnostico. Aqui eles
viram acao, porque cada combinacao pede uma coisa diferente e nenhuma delas
e \"rotule mais\":

- alpha alto + reteste alto: o criterio esta na rubrica. Da para dar a
  rubrica ao juiz e passar a medir ADERENCIA em vez de gosto.
- alpha baixo: REESCREVA a rubrica. Alpha baixo com anotadores atentos e
  ambiguidade no texto, e mais rotulo so produz mais desacordo.
- reteste baixo: PARE. Nenhum juiz acerta o que voce mesmo nao repete.

E a combinacao que e alarme com numero bom: alpha alto com reteste baixo.
Duas pessoas concordam entre si e cada uma discorda de si mesma — ancora
compartilhada, nao criterio: as duas leram a mesma rubrica, cairam no mesmo
atalho, e o atalho nao e estavel. E o unico caso em que kappa alto deve ser
lido como aviso.

Sem medida, \`None\` diz \"rotule primeiro\". Um default diria \"esta tudo
bem\" sobre algo que nao foi medido."
```

---

## Self-review da Parte H

**A resposta à observação:** sim, e a plataforma já sabe *quando*. Se α é alto, o
critério está escrito — e escrito é promptável. A partir daí rotular mede
aderência, não gosto, e precisa de muito menos rótulo. Se α é baixo, nenhum
prompt resolve, porque o critério ainda não existe fora da sua cabeça.

**O que o prompt nunca faz:** produzir o gabarito. Gabarito de modelo faz o κ
medir concordância entre modelos, e a correção passa a corrigir erro de modelo
com erro de modelo.

**O que ele faz bem:** decidir onde o humano olha. E isso exige estratificar —
amostra aleatória para a matriz de confusão, amostra por incerteza para afinar a
rubrica —, senão a matriz sai medida nos casos difíceis e aplicada a todos.

**O que ficou de fora:** a amostragem por incerteza em si. Ela precisa de um
sinal de divergência entre os candidatos, e o lugar natural é o próprio
`samples.jsonl` — mas escolher a métrica de divergência (distância de embedding?
desacordo do júri? comprimento?) é uma decisão de método que merece a mesma
disciplina do resto. Não é tarefa: é a próxima spec.
