# Escopo da PoC Morada

**Data de corte:** 2026-09-03 · **Apresentação:** 2026-09-04 · **Revisão 3**

O Delphi nasceu para medir modelos locais e transformar essa medição em uma
decisão operacional. A PoC da Morada compara as respostas do modelo sem e com
*data augmentation*; só atribui uma diferença ao treinamento quando identidade,
arquitetura, quantização, template e bateria estiverem controlados. Ela precisa
responder duas perguntas diferentes com a mesma bateria:

| Pergunta | Compara | Resultado esperado |
|---|---|---|
| Como diferem as respostas sem e com augmentation? | local `a` × local `b` | vitória corrigida, IC, exemplos e recorte por categoria; atribuição causal apenas se os controles permitirem |
| Quanto pode continuar no modelo local? | local × remoto | curva de escalonamento, qualidade e custo |

A apresentação operacional está em [`POC-AO-VIVO.md`](POC-AO-VIVO.md). Este
documento fixa o que a PoC prova, o que precisa estar configurado e o que não
pode ser inferido dos resultados.

---

## O que já está construído

- geração pareada com parâmetros e sementes controlados;
- julgamento com swap de posição e júri de famílias diferentes;
- anotação humana cega e adjudicação;
- correção do erro do juiz e bootstrap hierárquico;
- decisão legível e recorte por categoria;
- roteamento ao vivo nos modos **antes** e **depois**;
- curva de escalonamento com baselines local, remoto, aleatório e oráculo;
- exportação `preference`, `sft` e `kto`;
- armazenamento em filesystem ou Postgres assíncrono;
- Arena, Aptidão, Estudo, Rotulagem, histórico e catálogo de mídias.

O antigo **Bench** não existe mais. `/probe` é a sonda de **Aptidão**: verifica
se um modelo consegue cumprir o contrato de juiz. O único pipeline que sustenta
uma afirmação sobre modelos é `generate → judge → annotate → analyze`.

---

## Configuração que ainda precisa ser fechada

Em 2026-09-03 o código está saudável e o `doctor` confirmou o controle de
identidade. A geração está pronta após a decisão de contaminação; julgamento e
análise ainda dependem dos gates abaixo.

| Gate | Estado observado | Para ficar verde |
|---|---|---|
| Modelo base | Qwen3 4B oficial, sem ajuste Morada | confirmar digest distinto no Ollama |
| Controle de identidade | `morada-base` e `morada-aug` eram aliases dos mesmos bytes | não usar esse par como A/B de augmentation |
| Modelo aumentado | GGUF `qwen3-4B instruct_morada.Q4_K_M.gguf` | ligar ao assento `b` e confirmar digest distinto |
| Comparabilidade | ambos Qwen3/Q4_K_M; aliases usam o mesmo template efetivo, mas o metadata embutido dos GGUFs difere | manter o alerta visível e descrever a PoC como comparação de respostas |
| Júri curto | GPT Sol e Sonnet 5 via Microsoft Foundry | configurar os dois deployments na máquina da apresentação |
| Júri completo | Anthropic, OpenAI e Gemini declarados | configurar ao menos duas credenciais de famílias diferentes |
| Roteamento | `remote:` ausente no perfil Morada | declarar provider, modelo, preço, fonte e data |
| Pré-registro | só existe o exemplo | criar e versionar antes de olhar o resultado real |
| Contaminação | decisão não registrada | fornecer ids de treino ou assumir run exploratório explicitamente |

O comando que decide prontidão é:

```bash
uv run delphi doctor --profile profiles/morada
```

Não substitua o `doctor` por inspeção visual. Qwen3 × Phi pode rodar para
comparar respostas, mas deve ser descrito como comparação entre modelos, sem
atribuição causal. No estudo de augmentation, o `doctor` deve confirmar pesos
distintos e arquitetura, quantização e template iguais; caso contrário o run
mede mais de uma diferença ao mesmo tempo.

---

## Tamanho e custo do estudo completo

O perfil Morada tem 117 casos, 3 amostras, 2 modelos, 3 jurados e swap:

| Recurso | Conta | Total máximo |
|---|---:|---:|
| Gerações locais | `117 × 3 × 2` | **702** |
| Chamadas pagas de juiz | `117 × 3 × 3 × 2` | **2.106** |
| Casos no gold set | `117 × 0,25` | **29** |

O número é declarado antes de gastar porque as unidades não são somáveis: GPU é
tempo, APIs são dinheiro e rotulagem é trabalho humano.

`--quick` **não reduz automaticamente esses totais na implementação atual**. Ele
marca o run como rápido/não publicável, e a análise o recusa como evidência. Para
ensaiar, use os runs sintéticos de `scripts/demo_run.py` ou um perfil separado
com poucos casos e `n_samples: 1`.

Na apresentação de 15 minutos, `profiles/morada-poc` reduz a unidade por
decisão de produto:

- comparação com **1 caso × 1 amostra**: 2 gerações locais e, se o Judge estiver
  configurado, 2 chamadas pareadas nas ordens AB e BA;
- fila humana com **1 par**, independente de credencial de Judge;
- os 29 pares do gold set ficam para a execução real, fora da apresentação.

Esses números curtos demonstram o fluxo e não sustentam conclusão estatística.

---

## Protocolo do resultado real

1. Registre o plano em `preregistro.yaml` antes de ver qualquer resultado.
2. Confirme no `doctor` que os candidatos diferem apenas pelo tratamento de
   treino permitido pela hipótese.
3. Decida a política de contaminação; `--allow-uncontaminated` produz evidência
   exploratória, não publicável.
4. Gere a bateria completa.
5. Para uma avaliação individual, um Judge com swap habilitado é válido. Para
   afirmar concordância de painel, use pelo menos dois jurados de famílias
   diferentes.
6. Faça a rotulagem humana às cegas; seleção de juiz e calibração devem usar
   conjuntos disjuntos.
7. Analise somente depois de completar os gates metodológicos.
8. Leia a decisão e o intervalo antes de olhar o ranking bruto.
9. Exporte pares somente com sua proveniência e peso preservados.

```bash
uv run delphi generate --profile profiles/morada --training-ids <arquivo>
uv run delphi judge --run runs/<id> --profile profiles/morada
uv run delphi analyze --run runs/<id> --preregistration preregistro.yaml
uv run delphi export --run runs/<id> --as preference > pairs.jsonl
```

`--run` recebe o **caminho** do run, por exemplo
`runs/2026-09-04T09-00-00--morada`, não apenas o identificador.

---

## O que a PoC entrega

1. Uma estimativa de qual modelo local é melhor, com intervalo de confiança.
2. A taxa corrigida pelo erro medido do juiz, quando há gold set suficiente.
3. Os temas em que o tratamento ajudou ou prejudicou.
4. Uma curva de custo-benefício entre resposta local e remota, se `remote:`
   estiver configurado e as etapas `label`, `remote` e `route` forem executadas.
5. Dados de preferência exportáveis, com exclusões explicadas e pesos derivados
   da confiabilidade observada.

Os runs sintéticos usados na apresentação entregam apenas uma demonstração
visual desses estados. Eles não são evidência sobre a Morada.

---

## Limites e riscos declarados

- **Identidade dos modelos:** enquanto `a` e `b` tiverem o mesmo digest, há um
  controle de identidade. O esperado primário é empate e ausência de viés de
  lado, não uma vitória 50/50. Isso não é teste de augmentation.
- **Sem remoto no perfil:** não existe curva de roteamento Morada sem declarar o
  alvo, o preço e sua procedência.
- **Custo:** o estudo cheio faz centenas de gerações e milhares de chamadas; não
  deve ser iniciado ao vivo.
- **Contaminação:** uma bateria vista durante o treino mede memorização, não
  generalização.
- **Amostra humana:** sem calibração, a taxa corrigida não existe; o resultado
  permanece cru.
- **Inconclusão:** um IC que cruza o empate não autoriza declarar vencedor.
- **Calibração:** o protocolo de seleção disjunta existe, mas depende de gold
  sets adequados; números de concordância não são automaticamente confiáveis.
- **ECE:** diagrama de confiabilidade e *expected calibration error* ainda não
  existem.
- **Dados:** o perfil versionado é fictício. Dados reais de cliente não devem
  entrar numa demo nem no repositório.

---

## Critério de sucesso

A PoC tem sucesso se a audiência sair capaz de responder:

- por que uma taxa de vitória sem intervalo é insuficiente;
- por que o juiz também precisa ser medido;
- em quais categorias o treinamento mudou o comportamento;
- quanto de qualidade se troca por custo ao escalar;
- qual dado volta para a próxima iteração de treinamento.

Não é critério de sucesso executar todas as etapas diante da audiência. O estudo
completo é um processo experimental; a demonstração é a apresentação verificável
desse processo.
