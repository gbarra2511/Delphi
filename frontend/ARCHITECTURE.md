# Arquitetura do frontend

Este documento existe para responder uma pergunta antes que ela seja feita:
**onde eu ponho isto?** Se a resposta não estiver aqui, o documento está
incompleto — não a sua intuição errada.

O par dele é [`DESIGN.md`](DESIGN.md), que responde *com que aparência*.

---

## 1. O paradigma: leitor de artefato

Delphi não é um painel de controle. É um **leitor de artefatos** com dois
cantos interativos.

A distinção não é filosófica, é operacional. Os três estágios do pipeline —
`generate`, `judge`, `analyze` — vivem na CLI, e vão continuar lá. O motivo
está na proveniência: um run precisa registrar o SHA do git, se a árvore estava
suja, a plataforma e a impressão digital dos GGUF. Um botão "Rodar" numa página
web produziria um run cuja origem ninguém consegue reconstruir seis meses
depois, que é exatamente o quando alguém pergunta.

Então o que a aplicação faz:

| O quê | Por que na web |
|---|---|
| **Ler runs** — manifesto, relatório, proveniência | é onde os números viram leitura |
| **Anotar** — o gold set humano, às cegas | não existe outra forma de um humano rotular |
| **Conversar** — a arena, dois modelos lado a lado | demonstração ao vivo e exploração |
| **Configurar** — ferramentas, parâmetros | edição de formulário é trabalho de tela |

E o que ela deliberadamente **não** faz: disparar geração, disparar
julgamento, escrever em `data/`. A API de runs é somente leitura, e isso está
testado em `tests/test_api_runs.py`.

### Consequência de projeto

Um leitor de artefato é **read-mostly, URL-endereçável e livre de estado
global**. Cada tela é uma função da URL mais o que ela buscou. Não há store,
não há cache global, não há sincronização entre abas — porque não há nada
mutando embaixo.

Quando isso deixar de ser verdade (uma tela que escreve e outra que lê o mesmo
recurso), a resposta é invalidar por chave no `useResource`, não introduzir
Redux.

---

## 2. Endereçamento: a URL é o produto

O objeto central da plataforma é o **run**, e a coisa que se faz com um run é
falar dele com outra pessoa. `?tab=eval` não endereça um run; `/runs/2026-08-24T14-03-11--piloto`
endereça.

```
/                          → redireciona para /runs
/runs                      lista de runs
/runs/:runId               relatório, saúde do juiz, calibração, proveniência
/annotate                  escolha de run e de anotador
/annotate/:runId           a fila cega
/arena                     conversa lado a lado
/tools                     catálogo de ferramentas e mocks
/settings                  parâmetros de geração
```

Regras:

- **Todo estado que sobrevive a um F5 mora na URL.** Run selecionado, aba de
  seção dentro do run, nome do anotador. Estado efêmero (texto sendo digitado,
  acordeão aberto) mora em `useState`.
- **Nenhuma rota tem estado de origem obrigatório.** Colar `/runs/x` numa aba
  nova funciona; não existe "você precisa passar pela lista primeiro".
- O roteador é `react-router-dom` v7 em modo `BrowserRouter`. O servidor
  FastAPI faz fallback de SPA para `index.html`.

---

## 3. Estrutura de diretórios

Organização **por domínio**, não por tipo de arquivo. Um diretório de
`components/` com 40 arquivos é um índice remissivo, não uma arquitetura: ele
não diz o que pertence a quê, e a primeira coisa que se perde é saber o que
pode ser apagado quando uma funcionalidade morre.

```
src/
  app/                    composição — só aqui se conhece a aplicação inteira
    AppShell.tsx          cabeçalho, navegação, <Outlet />
    routes.tsx            o mapa de rotas, e nada mais
    ThemeProvider.tsx     claro/escuro

  features/               um diretório por noção do domínio
    runs/
      RunsPage.tsx        rota /runs
      RunPage.tsx         rota /runs/:runId
      api.ts              chamadas e tipos DESTA feature
      components/         componentes que só fazem sentido aqui
        IntervalBar.tsx
        OrderTable.tsx
        StageRail.tsx
    annotate/
    arena/
    tools/
    settings/

  shared/
    ui/                   design system — cego ao domínio
    lib/                  useResource, formatadores, SSE

  styles/
    design-preset.js      tokens do Tailwind
    base.css              paleta em CSS vars e camada base
```

### As três regras de dependência

1. **`shared/` não importa de `features/`.** Nunca. Um componente do design
   system que conhece `RunListing` deixou de ser design system.
2. **`features/a` não importa de `features/b`.** Se duas features precisam da
   mesma coisa, ela sobe para `shared/`. Se elas precisam se falar, quem as
   compõe é `app/`.
3. **`app/` importa de todo mundo, e ninguém importa de `app/`.**

Isto é verificável com um grep, e um grep que falha é um erro de arquitetura,
não uma questão de gosto. **O grep roda**: `tests/test_frontend_architecture.py`
verifica as três regras, mais duas outras afirmações deste documento — que
nenhuma classe de layout viaja como prop, e que nenhuma tela engole erro em
silêncio. Uma regra de arquitetura que ninguém executa é um comentário.

A segunda regra é a mais violada na prática, porque violar resolve o problema
imediato: basta importar o tipo do vizinho. O custo aparece depois, quando
apagar uma feature quebra outra que ninguém lembrava que dependia dela.

Os detectores operam no arquivo inteiro e ignoram comentário e template
literal — não linha a linha. Um teste que procura `.catch(() => undefined)` numa
linha deixa de achar nada no dia em que o formatador quebrar a expressão em
três, e passa a aprovar tudo sem que ninguém perceba, porque teste que passa não
chama atenção. Há um meta-teste para isso.

### Formatação

`npm run format` (Prettier, `printWidth: 80`). `npm run format:check` no CI.
Formatação não é assunto de revisão de código.

### Onde ficam os tipos da API

Em `features/<x>/api.ts`, junto das funções que os produzem — **não** num
`src/types.ts` central. O tipo `RunReport` só existe porque a rota `/api/runs`
existe; separá-los faz com que uma mudança no backend toque dois arquivos que
não se referenciam, e o tipo desatualizado sobrevive porque compila.

---

## 4. A camada de dados

Não há biblioteca. Há um hook, `shared/lib/useResource.ts`, e ele devolve uma
**união discriminada**:

```ts
type Resource<T> =
  | { status: "loading" }
  | { status: "error"; error: Error; retry: () => void }
  | { status: "ready"; data: T; refresh: () => void };
```

O tipo é a razão de existir do hook. Com `{data, loading, error}` — três campos
independentes — nada impede a tela de renderizar `data` enquanto `error` está
preenchido, e o `data?.` acaba espalhado por toda parte. Com a união, **o
TypeScript recusa** ler `data` fora do ramo `ready`, e os três estados que o
design system exige (carregando, erro, vazio) deixam de depender de disciplina.

O padrão anterior — `api.tools().then(setTools).catch(() => undefined)` —
aparecia em três lugares e engolia o erro em silêncio: a tela ficava vazia sem
dizer por quê. Isso agora é impossível de escrever.

**Sem cache, de propósito.** São seis endpoints em localhost lendo arquivo de
disco. Um cache aqui resolveria um problema que não temos e criaria um que
teríamos: invalidação. Quando um endpoint ficar caro, ele ganha cache — um, com
nome, e um comentário dizendo por quê.

### Streaming

Chat e bateria são SSE, e não passam pelo `useResource`: eles não têm um
"resultado", têm uma sequência. Ficam em `shared/lib/sse.ts` com um callback
por evento, e a tela acumula. Ver `features/arena/useArena.ts`.

---

## 5. Composição de tela

Ordem fixa, e ela sai do design system:

```tsx
<PageContainer>          {/* px lateral, max-w, mx-auto, space-y-6 */}
  <PageHeader title subtitle actions backTo />
  {/* KPI, se houver */}
  {/* conteúdo */}
</PageContainer>
```

`PageContainer` existe para matar um antipadrão específico que este código
tinha: a constante `RAIL = "px-4 sm:px-6 lg:px-8"` passada como prop `rail`
para cinco componentes. Isso é uma primitiva de layout viajando como dado — o
sintoma exato de que o componente de layout não existia. Se um dia a régua
lateral mudar, ela muda em um arquivo.

**Todo conteúdo assíncrono escreve os três estados**: `Skeleton` com a forma da
caixa real, `EmptyState` com uma ação, `ErrorState` com o `retry` que o
`Resource` já carrega.

---

## 6. O servidor

O bundle compilado é servido pelo próprio FastAPI (`delphi_app/api.py`), montado em
`/static`, com fallback de SPA para `index.html`.

Em desenvolvimento, `npm run dev` sobe o Vite em `:5173` com proxy de `/api`
para `:8000` — ver `vite.config.ts`.

> **Havia um segundo frontend.** `web/` era a versão vanilla da v1, e
> `api.py` caía nela quando `frontend/dist/index.html` não existia. O fallback
> era uma armadilha: com o bundle desatualizado ou ausente, o servidor subia a
> aplicação **errada** sem avisar, e o sintoma era "minha mudança não
> apareceu". Preferimos falhar dizendo `rode npm run build`.

---

## 7. Acessibilidade e mobile

As regras completas estão no design system `gustavo-frontend`; o resumo
operável é curto:

- Alvo de toque mínimo 44px de altura em qualquer coisa clicável.
- Grid começa em `grid-cols-1` e sobe por breakpoint.
- `min-w-0` em toda coluna de conteúdo — sem isso um hash de 64 caracteres
  empurra o layout para fora da tela.
- Tabela sempre dentro de um wrapper com rolagem horizontal.
- Nenhuma informação só por cor. Ver a seção de estado epistêmico do
  `DESIGN.md`: cor **acompanha** um rótulo, nunca o substitui.
