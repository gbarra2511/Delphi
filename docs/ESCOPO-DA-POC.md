# Escopo fechado da PoC

**Data:** 2026-08-30 · **Revisão 2**

---

## Duas correções à revisão anterior

**1. O modelo com data augmentation existe.** Eu concluí que não, a partir de
`models.yaml` apontar `a` e `b` para o mesmo GGUF e de o Ollama mostrar o mesmo
digest nos dois nomes. Isso é evidência de que ele **não está ligado**, não de
que não existe. É configuração, não bloqueio.

**2. "Fora do escopo" não quer dizer "cortar", e eu escrevi mal.** A lista
anterior misturava três estados completamente diferentes sob um rótulo só, e o
resultado parecia uma proposta de apagar software que funciona. Não era. Não é.

| Estado | O que é | Nesta PoC |
|---|---|---|
| **Pronto** | Postgres · Bench · Arena · ferramentas · Assets · store de conversas | **Fica. Nada a fazer** |
| **Pronto menos uma ligação** | Conversations (falta o escritor) · Assets vindo de tool call (falta o produtor) | Pequeno. Você decide se entra |
| **Não existe** | ECE (verificado hoje) · `docs/ARQUITETURA.md` | Fica para depois |

**Nada é removido.** A única pergunta de escopo é: *o que precisa de trabalho
antes da PoC rodar?* — e a resposta é pouca coisa, porque a maior parte está
construída.

---

## As duas perguntas, e elas são diferentes

Eu tinha tratado a segunda como substituta da primeira. São perguntas distintas,
e o perfil suporta as duas **na mesma bateria**:

| | Pergunta | Compara | Como |
|---|---|---|---|
| **Qualidade** | O data augmentation melhorou o modelo? | `a` × `b` — os dois locais | júri pareado |
| **Custo-benefício** | Quanto do atendimento pode ficar no modelo local? | local × remoto | roteamento |

A primeira é a pergunta original da PoC. A segunda é economia — outra coisa, e
igualmente útil para a Morada.

**Uma geração, dois resultados.** É assim que o perfil foi desenhado:
`model_keys: [a, b]` são os comparados; `remote:` é o alvo do roteamento.

---

## O que falta, e quase nada é código

| Falta | Onde | Custo |
|---|---|---|
| Registrar o modelo aumentado no Ollama | `ollama create morada-aug -f ...` | minutos |
| Apontar `b` para ele | `models.yaml` | 1 linha |
| `remote:` no perfil | `profiles/morada/profile.yaml` — não configurado | 15 min |
| 2 credenciais de jurado | Settings › Keys | você |

Júri de **um** é recusado por construção (`profile.py:309`): o veredito sairia
`inconsistente` em todo par. Duas é o mínimo real, não três.

Confira com `uv run delphi doctor --profile profiles/morada` — ele lista tudo
isso de uma vez, e hoje já acusa o digest repetido.

---

## Passo 0 — o controle nulo, antes de gastar

Enquanto `a` e `b` apontam para o mesmo peso, a configuração de hoje é um
**controle nulo** de graça:

```
uv run delphi generate --profile profiles/morada --allow-uncontaminated --quick
```

Dois modelos idênticos **devem** dar ~50% com o intervalo cruzando o nulo. Se
derem 70%, o instrumento está viesado e você soube disso pelo preço de um
ensaio. Só depois disso troque o `b` pelo modelo aumentado.

É o teste de credibilidade mais barato que existe, e valida o caminho inteiro.

---

## O trabalho de código: três coisas, ~3,5 dias

Nesta ordem.

### 1. O relatório legível — 2 dias

Sem isto o resultado da PoC é um `report.json` com trinta chaves.

Duas coisas visíveis, o resto recolhido:

```
B é melhor. Vence em 3 de cada 4 conversas.

Onde ganha              Onde perde
agendamento  +18        recusa   −6
objeções     +11        preço    −2

▸ Como isso foi medido
```

Nada sai do arquivo. Muda a **hierarquia visual**.

### 2. A navegação de seis itens — 1 dia

```
Models · Arena · Routing · Study · Label · Settings
```

Só renomear e reagrupar. `Relay → Routing` (absorvendo a curva),
`Runs → Study`. **Bench, Conversations e Assets continuam existindo e
alcançáveis** — saem da barra, não do produto.

### 3. Exportar para treino — meio dia

```
delphi export --run <caminho> --as preference
```

`{prompt, chosen, rejected, weight}`, um JSON por linha — o padrão do TRL. É o
que transforma a PoC de "um número" em "um número **e** o material para
melhorar".

O volume vem do **roteamento**, não do Label: cada escalada deixa a resposta
local, a remota e o julgamento — destilação on-policy, de graça.

---

## As duas ligações pequenas — sua decisão

Não são cortes; são gaps de meia-porta em coisas já construídas. Nenhuma
bloqueia a PoC, porque ela roda pelo CLI.

| Gap | Custo | Serve à PoC? |
|---|---|---|
| **Conversations ganha escritor** — Arena/Routing gravam no store novo em vez de `sessions.py` | ~1 dia | Não diretamente. Mas encerra o órfão mais visível |
| **Assets vindo de tool call** — ferramenta passa a devolver mídia | ~1 dia | A Morada **não declara ferramenta nenhuma** hoje. Serve ao perfil de referência |

Se você quiser fechar os dois, são +2 dias e a plataforma para de ter buraco.

---

## O que a PoC entrega

1. **O data augmentation melhorou?** — um número com barra de erro, corrigido
   pelo erro do juiz, sobre 117 casos.
2. **Onde melhorou e onde piorou** — por categoria, que é o que diz o que
   ajustar.
3. **Quanto pode ficar local** — a conta do roteamento.
4. **Um arquivo de treino** — os pares que o roteamento produziu.

Os quatro saem da **mesma geração**.

---

## Riscos, ditos antes

- **Custo.** 117 casos × 3 amostras × 2 modelos = 702 gerações e ~2.100 chamadas
  de juiz. `--quick` primeiro; o `doctor` mostra a conta antes.
- **`--allow-uncontaminated`.** A bateria foi escrita à mão sobre imóvel
  fictício, então o risco é baixo — mas o run sai marcado como exploratório, e
  isso é honesto. Para run publicável, é preciso o arquivo de ids de treino.
- **`a` e `b` precisam diferir só pelo treino** (regra R9). O `generate` já
  checa arquitetura, quantização e chat template, e recusa se divergirem.
