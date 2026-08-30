# Limpeza e reorganização da PoC

**Estado:** proposta · **Data:** 2026-08-30 · **Revisão 2**

---

## 0. A régua deste plano

> **De pouco importa mil técnicas se o usuário não entende o que é, não sabe
> usar, e não tem utilidade para ele.**

Toda decisão abaixo passa por três perguntas, nesta ordem:

1. **A pessoa entende o que isso é?**
2. **Ela sabe o que fazer com isso?**
3. **Isso serve para alguma coisa que ela quer?**

Rigor estatístico, reprodutibilidade e publicação **não são a régua**. Eles são
como o Delphi entrega utilidade — não o motivo de ele existir. Onde os dois
brigarem, ganha o propósito, e o rigor vira detalhe escondido atrás de "ver
detalhes".

### A tese

> O Delphi é uma **plataforma de oráculo de LLM**: testa modelos gerais, locais
> ou remotos, para **avaliar, comparar, testar e aprimorar**.

LLM-as-a-judge é o **pontapé**, não o produto.

---

## 1. O diagnóstico, na régua

Passei as oito telas de hoje pelas três perguntas:

| Tela | Entende o que é? | Sabe usar? | Serve para quê? |
|---|---|---|---|
| **Runs** | não — "corridas"? | não sabe criar uma | sim, mas **depois** de fazer algo |
| **Label** | não — rótulo de quê? | não | **muito**, e é invisível |
| **Routing** | não | não | sim |
| **Arena** | sim (metáfora boa) | sim | sim |
| **Relay** | não | não | sim |
| **Bench** | não | não | duvidosa |
| **Conversations** | sim | sim | **quebrada** (órfã) |
| **Assets** | não | não | **nenhuma hoje** |

**Cinco de oito falham na primeira pergunta.** E a causa é uma só:

> A barra está organizada pelo que o **sistema tem** — uma tela por subsistema —
> e não pelo que a **pessoa quer fazer**.

Oito itens em dois grupos cujos nomes ("Estudo", "Explorar") também não dizem o
que a pessoa vai fazer ali. O anti-padrão tem nome na literatura de UX:
**overloaded nav**. E a regra que ele quebra é `nav-hierarchy` — primário e
secundário têm de estar claramente separados.

---

## 2. A navegação nova

Uma pessoa que chega a uma plataforma de oráculo de LLM quer três coisas, nesta
ordem:

1. *"Meus modelos funcionam?"*
2. *"Como eles se saem?"*
3. *"Qual é melhor, e o que eu faço com isso?"*

Três perguntas. Não oito substantivos.

```
┌─────────────────────────────────────────────────────┐
│  MODELOS      o que eu tenho, e serve para quê      │
│  CONVERSAR    experimentar — lado a lado ou roteado │
│  AVALIAR      rodar a bateria e ver o resultado     │
│  ROTULAR      dar minha opinião (é o que calibra)   │
├─────────────────────────────────────────────────────┤
│  Ajustes      chaves · ferramentas · dados · banco  │
└─────────────────────────────────────────────────────┘
```

**Oito viram quatro.** Cada um é um verbo, e cada um responde uma pergunta que a
pessoa realmente tem.

### Para onde vai cada tela de hoje

| Hoje | Vai para | Por quê |
|---|---|---|
| Arena | **Conversar** › lado a lado | Já funciona e o nome é bom |
| Relay | **Conversar** › com roteador | É conversar, com outra política |
| Routing | **Conversar** › dentro do modo roteador | É a mesma decisão, medida |
| Runs | **Avaliar** | O resultado mora onde se produz o resultado |
| Label | **Rotular** | Sobe: é o dado mais valioso e estava escondido |
| Bench | **Modelos** › aptidão | "este modelo serve para quê" é sobre o modelo |
| Conversations | **Conversar** › histórico | É o histórico do que se faz ali |
| Assets | **Conversar** › dentro da conversa | Imagem aparece **na conversa**, não numa galeria |

**Nada é apagado.** Tudo continua alcançável por URL — `deep-linking` é regra, e
o app já faz isso bem. O que muda é o que ocupa a barra.

### Por que Rotular sobe e Runs desce

Você disse que Runs como primeira aba é maluco, e o motivo é a régua: **Runs é
resultado, e resultado não é ponto de partida.** Quem chega vê uma lista vazia,
ou pior, cheia de demos que não são dele.

Rotular sobe pelo motivo oposto: é a coisa **mais valiosa** que a plataforma
pede da pessoa, e hoje está no meio de um grupo chamado "Estudo" sem explicar
que é o rótulo humano que faz o resto valer.

---

## 3. Conversar: Arena e Relay juntos

Você disse: *a Arena pode continuar ali desde que assets e tool calls cheguem
com tranquilidade, a conexão deve ser fácil.* E: *gosto do esqueleto do Relay; se
der para colocar o deferral lá, tudo bem, mas não polua as informações.*

### 3.1 Um lugar, dois modos

```
CONVERSAR
  ┌──────────────┬──────────────┐
  │ Lado a lado  │ Com roteador │      ← Arena          ← Relay
  └──────────────┴──────────────┘
```

Mesma caixa de mensagem, mesma exibição de resposta, mesmo histórico. Muda **quem
responde**: dois modelos em paralelo, ou um com o roteador decidindo.

### 3.2 Tool call e imagem chegam na conversa

Hoje: o contrato de ferramenta é `execute(...) -> dict | str` — **não há como uma
ferramenta devolver imagem**. Os dois backends já *leem* `RespostaGravada.assets`;
nada escreve.

Depois:

```
modelo pede a ferramenta  ──►  ferramenta devolve texto + fotos
                                        │
                                        ▼
                        as fotos aparecem NA BOLHA da resposta
                                        │
                                        ▼
                    guardadas por conteúdo (sha256), ligadas ao turno
```

**A galeria de Assets deixa de ser tela de primeiro nível.** Ela vira uma aba
dentro de Conversar — "as imagens que apareceram" — e passa a ter utilidade:
clicar numa foto mostra em quais conversas ela apareceu.

### 3.3 O escalonamento entra sem poluir

Isto é `progressive-disclosure`: revelar complexidade em camadas, não de uma vez.

**Sempre visível, uma linha, embaixo da conversa:**

```
  9 de 12 mensagens o local resolveu · 3 foram para o Claude
```

Uma frase. Sem gráfico, sem eixo, sem a palavra "deferral".

**Um controle, quando a pessoa quiser mexer:**

```
  Quando escalar     ├────────●──────────┤     mais barato ↔ melhor
```

Mover o controle **re-etiqueta a conversa que já está na tela** — as mensagens
mudam de lado ao vivo, sem gastar nada. É o efeito mais convincente da
plataforma inteira e hoje está enterrado noutra aba.

**A curva, só se pedir** — um link "ver a conta". Aí sim aparece qualidade ×
orçamento, o que já existe como `deferral_curve`.

> **A palavra "deferral" some da interface.** Ela é jargão. O termo continua no
> código, porque é o nome na literatura; na tela é **escalonamento**, e a
> pergunta é *"quanto isso economiza, e quanto custa em qualidade?"*.

---

## 4. Modelos: onde o Bench faz sentido

**Diagnóstico.** O Bench não é uma tela ruim — é um **pipeline paralelo**:
`src/delphi_app/eval/` roda a bateria sem swap, sem júri, sem bootstrap e **sem
gravar artefato**. Duas implementações de "rodar a bateria"; quando a bateria
mudar, a que ninguém roda quebra em silêncio.

E na régua ele falha nas três perguntas: ninguém sabe o que "Bench" é, nem quando
usar, nem o que fazer com o resultado.

**Proposta.** Vira **"este modelo serve para quê?"**, dentro de Modelos:

```
  qwen3-4b-morada                                     ✓ instalado
    ✓ responde                       ✓ faz tool call
    ✓ pode ser candidato             ✗ não serve de jurado
                                       (não produz o formato de veredito)
```

Isso é útil de imediato: responde *antes* de você montar um estudo com um jurado
que não vai funcionar. É a sonda que o plano antigo chamava de Task 18 e **nunca
foi construída**.

O "rodar rápido para ver" vira `--quick` no pipeline de verdade. **Some uma
implementação inteira.**

---

## 5. O relatório: simplificar

Você disse: *é extremamente confuso e não indica nada de ação ou decisão.*

**Diagnóstico.** Contei: o `report.json` tem **mais de trinta chaves, e todas são
medição**. `observed`, `bootstrap`, `confusion_matrix`, `positional_bias`,
`verbosity`, `alpha`, `judge_kappa`, `order_table`, `n_ab`, `n_ba`…

A tela mostra quase tudo isso de uma vez. Não é que falte informação — **é que
não há hierarquia**, e sem hierarquia o olho não sabe onde pousar.

### A correção é tirar, não acrescentar

Minha proposta anterior tinha quatro blocos novos. Estava errada: acrescentar
estrutura a uma tela confusa deixa a tela mais confusa. **Duas coisas visíveis, e
o resto recolhido.**

```
┌──────────────────────────────────────────────────────────┐
│                                                          │
│   B é melhor.                                            │
│   Vence em 3 de cada 4 conversas.                        │
│                                                          │
│   ────────────────────────────────────────────────       │
│                                                          │
│   Onde ganha            Onde perde                       │
│   agendamento  +18      recusa      −6                   │
│   objeções     +11      preço       −2                   │
│                                                          │
│   ────────────────────────────────────────────────       │
│   ▸ Como isso foi medido                                 │
└──────────────────────────────────────────────────────────┘
```

**Bloco 1 — a resposta.** Uma frase. Um de três estados:

| Estado | Frase |
|---|---|
| decisivo | "B é melhor. Vence em 3 de cada 4 conversas." |
| inconclusivo | "Não dá para dizer ainda. Faltam ~40 casos." |
| não confiável | "Este resultado não vale: o juiz está viesado." |

Sem porcentagem com três casas, sem colchete de intervalo no topo. O intervalo
está **dentro** da frase — "3 de cada 4" já carrega a incerteza de forma que a
pessoa entende.

**Bloco 2 — onde ganha e onde perde.** É o único bloco que serve ao *aprimorar*:
77,7% agregado não conta que o modelo melhorou em agendamento e piorou em recusa.
**Não existe hoje**, e é o que diz o que consertar.

**Recolhido — "como isso foi medido".** Tudo o que hoje está na tela: intervalo,
correção, viés de posição, κ, matriz, auditoria de swap. Continua completo,
continua exportável, e **não abre a tela**.

> Nada é removido do `report.json`. O que muda é a **hierarquia visual** —
> auditoria é para quem foi conferir, não para quem foi decidir.

---

## 6. Conversations não pode ficar órfão

**Diagnóstico.** A Arena grava em `sessions/*.json` (sistema antigo,
`api.py:379`), o Relay não persiste, e a tela lê o store novo. Nada liga os dois.

A spec de armazenamento define o MVP como *"uma conversa de Arena ou Relay
sobrevive a um F5"* e descreve o backend novo como *"`sessions.py` reescrito, 37
linhas com um único call site"*. O destino foi construído inteiro; **o call site
nunca foi trocado.**

**Proposta.** Trocar o call site, aposentar `sessions.py`, e o histórico passa a
viver dentro de **Conversar**.

Ganha propósito novo: uma conversa boa vira caso de bateria com um clique — é
assim que o estudo deixa de depender de bateria escrita à mão.

---

## 7. Rotular: o dado que sai da plataforma

`Annotation` já tem a forma exata de um par de preferência: mensagem, duas
respostas, vencedor, notas, confiança. Verificado: **não existe exportação** —
nada em `run/store.py`.

E há uma coisa aqui que quase ninguém tem: o Delphi produz preferência **humana**
*e* **sintética**, e sabe o quanto a segunda erra em relação à primeira.

**Proposta.** Um botão em Rotular: **"Exportar para treino"**. Sai um arquivo de
pares de preferência, com peso por origem. É a metade *aprimorar* da tese, e o
material já está no disco.

---

## 8. As fases

Ordenadas por **utilidade entregue por hora gasta**.

### Fase 1 — Tirar o que confunde (2–3 dias)

Só reorganização. Nenhuma feature nova.

1. Barra de 8 → 4 itens (§2).
2. Relatório: uma frase no topo, o resto recolhido (§5, sem o bloco de
   categorias ainda).
3. "Deferral" some da interface; a linha de uma frase entra no Relay.

**Critério:** alguém que nunca viu a plataforma sabe dizer o que cada item da
barra faz, sem abrir.

### Fase 2 — Ligar o que está solto (2–3 dias)

1. Arena e Relay gravam no store de conversas; `sessions.py` sai.
2. Tool call passa a devolver mídia; as imagens aparecem na bolha.
3. Assets vira aba dentro de Conversar.

**Critério:** uma conversa com foto sobrevive a um F5, e a foto tem procedência.

### Fase 3 — Juntar o que é a mesma coisa (3–4 dias)

1. Conversar com dois modos.
2. O limiar de escalonamento re-etiqueta a conversa ao vivo; a curva atrás de
   "ver a conta".
3. Bench vira aptidão dentro de Modelos; `delphi_app/eval/` é removido.

### Fase 4 — O que torna a plataforma útil de verdade (3–5 dias)

1. **Onde ganha / onde perde** no relatório (§5, bloco 2).
2. **Exportar para treino** (§7).

### Fase 5 — Documentos (1 dia, no fim)

`docs/ARQUITETURA.md` não existe. Fica por último: escrever antes seria
documentar o que vai mudar.

| Arquivo | Papel |
|---|---|
| `README.md` | O que é e como começar — reescrever a abertura |
| `docs/ONTOLOGIA.md` | Termos e entidades — a primeira leitura |
| `docs/ARQUITETURA.md` | O fluxo do backend — **criar** |
| `frontend/ARCHITECTURE.md` | Estrutura do frontend — atualizar |
| `docs/decisoes/` | Requisitos numerados — mover de `superpowers/specs/` |

---

## 9. O que este plano NÃO faz

- **Não apaga tela nenhuma.** Assets, Routing e Bench continuam alcançáveis; saem
  da barra.
- **Não corta o Postgres.** A fase 4 lhe dá a primeira justificativa de domínio
  (rótulo acumulado entre runs).
- **Não implementa o classificador de roteamento.** Cabe no `Protocol` que já
  existe, e merece decisão própria.
- **Não mexe em ECE / calibração.** Continua aberto.
- **Não renomeia `deferral` no código** — só na interface.

---

## 10. Aberto

1. **O nome do primeiro item.** "Modelos" é claro mas passivo. "Começar"? A tela
   já é o destino de quem chega sem modelo configurado.
2. **Onde a exportação mora** — em Rotular (onde o dado nasce) ou junto do
   relatório (onde a decisão nasce)?
3. **Idioma dos rótulos da barra.** Hoje são em inglês nos dois dicionários
   ("Runs", "Label"). "Rotular" e "Avaliar" traduzem; "Arena" e "Relay" não
   traduziam. Vale decidir de uma vez.
