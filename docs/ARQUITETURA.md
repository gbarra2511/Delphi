# Arquitetura do Delphi

Este documento descreve o **fluxo**: quem chama quem, o que escreve o quê, e onde
cada decisão mora. Ele é o par de `docs/ONTOLOGIA.md`, que descreve as
**entidades** — se você está procurando *o que uma coisa é*, comece por lá.

**Regra:** isto descreve o que o código faz hoje, verificado lendo o código. Onde
divergir, **o código está certo** e este documento precisa de correção.

---

## 1. O ponto de entrada, e a bifurcação

```
$ delphi <algo>
        │
        ▼
 __main__.py:main()
        │
        ├── sys.argv[1] ∈ PIPELINE ──►  cli.py           (o pipeline)
        │
        └── qualquer outra coisa  ──►  serve()          (o servidor)
```

`PIPELINE` é uma tupla explícita: `generate`, `judge`, `analyze`, `label`,
`remote`, `route`, `db`, `catalog`, `doctor`, `export`.

> ⚠️ **Subcomando fora da tupla cai no servidor, em silêncio.** `delphi exprot`
> sobe uvicorn sem dizer que o comando não existe. É débito conhecido, e está
> registrado na ontologia.

`serve()` lê o ambiente e injeta; `create_app()` **não lê ambiente nem abre
conexão**. A separação é o que permite os testes construírem a aplicação sem
Postgres — e é o que faz configuração ruim virar *estado publicado* em vez de
impedir a subida.

---

## 2. As três camadas, e por que a fronteira é testada

```
┌─────────────────────────────────────────────────────────────┐
│  frontend/src/          apresentação e IDIOMA               │
│      │ HTTP + SSE                                           │
├──────▼──────────────────────────────────────────────────────┤
│  src/delphi_app/        runtime · HTTP · credenciais · store │
│      │                                                       │
├──────▼──────────────────────────────────────────────────────┤
│  src/delphi/            o MÉTODO: estatística, protocolos,   │
│                         artefato de run                      │
└─────────────────────────────────────────────────────────────┘
```

**`src/delphi/` não importa `delphi_app`, `psycopg` nem FastAPI.** Enforçado por
`tests/test_delphi_boundary.py`.

A fronteira não é estética: ela é o que torna o núcleo reusável fora deste
servidor. Um perfil **declara** dado (as ferramentas viajam como dicionários
crus, não como `ToolDefinition`); quem materializa é a aplicação.

---

## 3. O servidor: um router por assunto

`create_app()` monta doze routers. Cada um possui um assunto e nenhum invade o
vizinho:

| Router | Prefixo | Possui |
|---|---|---|
| `api.py` (raiz) | `/api` | chat da Arena, relay, health, models, tools |
| `runs_api` | `/api/runs` | leitura do artefato de run |
| `setup_api` | `/api/setup` | o passo zero: Ollama e modelos |
| `profiles_api` | `/api/profiles` | os perfis no disco |
| `aptidao_api` | `/api/aptitude` | a sonda, e quem julga aqui |
| `credenciais_api` | `/api/credentials` | credencial **entra e não volta** |
| `hub_api` | `/api/hub` | busca no Hugging Face |
| `jury_api` | `/api/jury` | o júri ao vivo, um par |
| `study_api` | `/api/study` | o **lançador** do pipeline |
| `annotation_api` | `/api/annotate` | a fila cega e o rótulo |
| `conversations` | `/api/conversations` | o store de conversas |
| `assets` + `store` | `/api/assets`, `/api/store` | mídias e o operador |

### Por que `study_api` é um LANÇADOR e não um segundo pipeline

Ele monta o `argv` e repassa a saída. **O CLI continua sendo a única
implementação.** Reimplementar `generate` dentro do servidor daria dois
produtores para o mesmo artefato, com dois tratamentos de erro — e o que
divergisse seria justamente o que ninguém roda.

O `argv` é sempre uma **lista**, nunca string de shell, e o perfil vem por
**nome resolvido contra o disco** — nada dele é interpolado em caminho. É a
superfície mais perigosa da plataforma: qualquer página aberta no navegador
consegue fazer um POST para localhost.

---

## 4. O pipeline: quem escreve dentro de um run

Um run é um **diretório imutável**. Esta tabela é o contrato de escrita, e cada
linha tem exatamente um autor:

| Arquivo | Escrito por | Quando |
|---|---|---|
| `manifest.json` | `cli.py` | na criação, e ao terminar |
| `data/cases.jsonl` | `cli.py` → `freeze_cases` | **uma vez**; re-congelar é recusado |
| `data/samples.jsonl` | `stages/generate.py`, `stages/remote.py` | por amostra |
| `data/verdicts.jsonl` | `stages/judge.py` | por unidade julgada |
| `data/annotations.jsonl` | `annotation_api.py` | por rótulo humano |
| `data/decisions.jsonl` | `cli.py` (`route`) | por política |
| `report.json` | `stages/analyze.py` | no `analyze` |

```
delphi generate ──► cases.jsonl (congela) ──► samples.jsonl
                                                    │
delphi judge    ──────────────────────────────► verdicts.jsonl
                                                    │
tela /annotate  ──────────────────────────────► annotations.jsonl
                                                    │
delphi analyze  ◄───────────────────────────────────┘
                     └──► report.json
delphi export   ◄──── verdicts + annotations ──► stdout (pares de treino)
```

**A bateria congela na criação.** Um run cuja bateria pode mudar depois não
sustenta afirmação nenhuma, e `freeze_cases` levanta na segunda chamada.

> ⚠️ **`verdicts.jsonl` guarda DOIS vocabulários.** O `judge` grava veredito
> pareado (`winner ∈ {a, b, empate}`); o `label` grava suficiência pontual
> (`{suficiente, insuficiente, ambiguo}`) — mesma chave `(case_id,
> sample_index)`. Quem lê para falar de preferência **filtra por
> `PAIR_PROTOCOLS`**. Não filtrar colapsava o κ do juiz, e o relatório culpava o
> juiz por uma mistura de vocabulário.

---

## 5. Onde a estatística acontece

`src/delphi/analysis/`, e nada disso conhece HTTP.

```
verdicts + cases + annotations
      │
      ├─► preregistration   o plano, fixado ANTES do resultado
      ├─► agreement         κ juiz×humano, e entre jurados
      ├─► correction         corrige pelo erro medido do juiz
      ├─► bootstrap          o intervalo, reamostrando CONVERSAS
      ├─► bias               viés de posição, da auditoria de swap
      ├─► por_categoria      ONDE ganha e onde perde
      ├─► deferral           a curva de escalonamento
      └─► decisao            A RESPOSTA, em uma frase

                    tudo isso desagua em  report.json
```

Duas propriedades que governam o resto:

**O bootstrap reamostra CONVERSAS, não mensagens.** Mensagens da mesma conversa
não são independentes, e tratá-las como se fossem produz banda estreita demais —
um intervalo que mente para menos. A unidade vem de `Case.cluster_id`.

**`decisao` não recalcula nada.** Ela lê o intervalo que o bootstrap produziu e a
saúde que os diagnósticos produziram. Uma segunda conta divergiria da primeira
algum dia, e a divergência apareceria como a tela afirmando o contrário do
relatório.

---

## 6. Streaming: quatro rotas, e o motivo de cada uma

SSE existe onde a espera é longa **e** o progresso informa. Onde não é, a rota é
síncrona de propósito.

| Rota | Por que transmite |
|---|---|
| `POST /api/chat` | tokens da Arena, dois modelos em paralelo |
| `POST /api/relay` | o turno do roteador: em `antes`, juiz decide e só o destino gera; em `depois`, local gera, juiz mede e remoto talvez gera |
| `POST /api/jury` | N jurados, os vereditos chegando um a um |
| `POST /api/study/run` | horas de pipeline; sem progresso a tela fica muda |
| `GET /api/setup/pull` | gigabytes de download |

**`POST /api/aptitude/probe` é síncrona**, e a decisão está escrita lá: três
gerações com teto de tokens se contam em segundos, e um segundo cliente de
streaming no frontend custaria mais do que informa.

### A gravação acontece no FIM do stream

`/api/chat` e `/api/relay` gravam a conversa depois do último quadro. Gravar no
meio produziria turno pela metade — e o contrato do store proíbe: *"tudo ou
nada; um turno pela metade desenha na tela um modelo que ignorou a mensagem"*.

**Falha ao gravar não derruba o stream.** Ela vira um log e um quadro
`{"type": "storage"}`. Deixar o erro escapar cortaria a conversa e a pessoa
perderia a resposta que já estava lendo — trocar um problema pequeno por um
grande.

---

## 7. O armazenamento: dois backends, um contrato

```
            StoreRuntime            ← escolhe por CONFIGURAÇÃO, nunca por saúde
                 │
      ┌──────────┴──────────┐
      ▼                     ▼
 Postgres              Filesystem
 (migrations)          (conversations/, assets/)
      └──────────┬──────────┘
                 ▼
        ArmazemDeBytes        ← os bytes em disco nos DOIS
```

**O backend é escolhido por configuração.** Escolher por saúde produziria metade
do histórico em cada lugar, e ninguém sabendo qual metade.

A anti-divergência é uma **suíte de contrato parametrizada**: a mesma
propriedade, afirmada nos dois backends. É o que impede as duas implementações de
se separarem em silêncio.

**Ativo é endereçado por conteúdo** — o nome do arquivo é o SHA-256. Os bytes
ficam em disco nos dois backends; o banco guarda só o metadado. É isso que
permite provar que duas rodadas mostraram a mesma imagem.

### Migrations

Forward-only, numeradas, com checksum SHA-256 e **advisory lock de sessão** numa
conexão dedicada. Correção é migration **nova** — editar uma aplicada é recusada
pelo checksum.

> O lock de sessão precisa ser liberado na mesma conexão que o adquiriu.
> PgBouncer em modo **transação** devolve outra conexão e o lock fica preso até a
> conexão morrer. Aponte direto para o Postgres, ou use pool em modo sessão.

---

## 8. Ferramentas e mídia: o circuito

```
modelo pede tool          ToolRegistry.execute(name, args) -> dict | str
      │                              │
      │                              ├── discoverAvailableMedias → TEXTO
      │                              │     "- T: foto, O: 1, C: Fachada;"
      │                              └── present_property → medias[].sha256
      ▼                                          │
 RespostaGravada.assets  ◄───────────────────────┘
      │
      ├──► a bolha desenha as miniaturas
      └──► answer_asset (Postgres): a trilha de auditoria
```

Ferramentas com `side_effect: write` atravessam uma fronteira adicional:

```
dois modelos propõem ──► ToolExecutionRouter (política do turno)
                              │
              dry_run ◄───────┼───────► não-gravador (dry-run)
                              │
                              └───────► gravador
                                          ├─ confirm   → proposta opaca
                                          └─ automatic → PgLeadRepository
```

O mesmo schema vai para as duas colunas e todas as chamadas chegam ao SSE. A
política decide efeito, não visibilidade. `turn_id + operation` é único no
banco, portanto retry ou segunda chamada não escolhe um novo vencedor por
latência. O id do lead é contexto opaco do servidor, nunca campo da tool.

**O formato de fio é byte a byte imutável.** Os modelos foram fine-tunados lendo
`- T: {tipo}, O: {ordem}, C: {categoria};` — trocar a **fonte** dos dados é
permitido, trocar o **formato** mediria a capacidade deles de ler formato novo.
Catalogar escreve **um campo só**, `asset_sha`, e há teste fixando a linha.

**A auditoria guarda digest, não ordem.** Se a resposta guardasse a ordem, trocar
a foto de um imóvel reescreveria a história.

O catálogo visual de imagens entra por **Configuração → Ferramentas → Ativos de
imagem**. Upload e catalogação ficam em `/assets`; a visão por imóvel e a linha
literal enviada ao modelo ficam no fim de `/config/tools`. Essa hierarquia é
intencional: ativos são dados consumidos por `discoverAvailableMedias` e
`present_property`, não uma propriedade do histórico de conversas.

Alterações no registro feitas pela interface são persistidas em `tools.json`.
Uma geração usa `ferramentas.json` do perfil quando ele existe; caso contrário,
usa esse mesmo `tools.json`. Assim, Arena e estudo não divergem silenciosamente
sobre quais schemas foram oferecidos aos modelos.

> `execute` devolve `dict | str`, e o `str` é real. Código que faz `"error" in
> payload` sobre o resultado levanta `TypeError` — foi o que derrubou a Arena
> inteira quando alguém finalmente pediu o catálogo.

---

## 9. O frontend: leitor de artefato

`frontend/ARCHITECTURE.md` tem o detalhe. O que importa aqui é a fronteira:

- **A UI nunca fala com o Ollama.** Tudo passa pela API.
- **Toda tela é uma URL.** `/runs/<id>` cola num chat.
- **Texto de usuário passa pelo dicionário.** A API manda `code` + `data`, nunca
  a frase pronta — prosa vinda do servidor não traduz, e o defeito entra pela
  rede, que é por onde nenhum teste de string olhava.
- **`features/a` não importa de `features/b`.** O que dois precisam sobe para
  `shared/`.

---

## 10. As decisões que explicam o resto

Cinco escolhas que, entendidas, tornam o resto previsível:

**1. O servidor sobe com o ambiente incompleto.** A tela que ensina a configurar
só existe dentro dele; recusar subir exigiria o problema resolvido para poder
ajudar a resolvê-lo.

**2. Banco é opcional, e disco é modo suportado.** Não é degradação.

**3. `None` nunca é palpite.** Dimensão ilegível, família desconhecida, confiança
ausente e peso sem gold set devolvem `None`, e quem chama recusa. Um default
gravado vira indistinguível de medida.

**4. Fato e juízo são separados.** `prontidao.avaliar` e `analysis.decisao` são
**puros**: recebem fatos já coletados e devolvem veredito. Quem toca rede não
decide nada. É o que torna a lógica que importa testável sem Ollama, sem chave e
sem banco.

**5. Custo é declarado antes de gastar.** `generate` custa GPU, `judge` custa
dinheiro, `analyze` não custa nada — e o `doctor` imprime a conta antes. Um botão
"rodar" genérico pediria autorização para três coisas de naturezas diferentes.

---

## 11. O que este documento não cobre

| Assunto | Onde |
|---|---|
| O que cada entidade **é** | `docs/ONTOLOGIA.md` |
| Estrutura do frontend | `frontend/ARCHITECTURE.md` |
| Como **subir** para alguém | `.claude/skills/rodar-delphi/SKILL.md` |
| Regras para **construir** | `AGENTS.md` |
| Requisitos numerados | `docs/superpowers/specs/` |
| Escopo da PoC | `docs/ESCOPO-DA-POC.md` |
| Operação da apresentação | `docs/POC-AO-VIVO.md` |
