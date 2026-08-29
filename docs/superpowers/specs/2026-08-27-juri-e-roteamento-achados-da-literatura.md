# Achados da literatura — júri e roteamento

**Status:** insumo para os planos de júri e de roteamento · **Data:** 2026-08-27

## Estado

| Achado | Estado |
|---|---|
| §3 Calibração da nota | **aberto** — é o que sustenta a curva de deferral inteira |
| §2 Roteador como baseline | **aberto** — decisão tomada, falta a instrumentação de custo total |
| §4 Correlação entre jurados | **feito.** `inter_juror_agreement`, com κ par a par, unanimidade e descarte por assento |
| §5 Veredito malformado | **feito**, e metade já estava: voto fora do vocabulário nunca virou nota. O que faltava era o descarte ficar visível por assento |
| §6 Controle contaminado | **aberto** — para o artigo, não para o MVP |

Sobre o §4, uma coisa que só apareceu ao implementar: `juror_agreement` não
servia. Ele é a fração que votou com a maioria em **um par**, e três jurados que
sempre concordam produzem `1.0` nele — o mesmo valor de três independentes que
concordaram naquele par. Por par as duas situações são indistinguíveis, e a
bateria não guardava os votos individuais. Foi preciso persistir `juror_votes`
antes de poder medir qualquer coisa.

E κ cala no pior caso: sem variação ele é indefinido, então um painel que vota
igual em tudo sai como "não calculável", que se lê como "sem dado" quando é o
sinal mais forte de correlação que existe. Por isso `unanimity` existe ao lado.

Não é spec. É o resultado de uma revisão da literatura contra as decisões já
tomadas no Delphi, separando o que confirma, o que contradiz e o que falta
medir. Cada achado traz a fonte, o que o Delphi faz hoje, e a mudança proposta.

---

## 1. O que a literatura confirma

**O júri local de modelos pequenos é a opção publicada como melhor, não a
barata.** Verga et al., *Replacing Judges with Juries* (arXiv:2404.18796),
mostram que um painel de modelos menores de **famílias disjuntas** supera um
único juiz grande em 6 datasets, com menos viés intra-modelo e ~7× mais barato.
O trio do §F.5 do plano de Arena/Relay — `llama3.1:8b`, `mistral:7b`,
`gemma2:9b` — é a receita do PoLL aplicada. O MVP de custo zero não é
concessão.

**Nunca julgar com a família do candidato.** É a regra cardinal da literatura de
2026, e o §F.5 já a aplica na *sugestão* recusando `qwen` porque o candidato
canônico é Qwen — não só na validação. Isso é mais estrito que a prática comum.

**A proveniência do Delphi está acima da recomendação.** O guia de 2026 pede
fixar `(judge_model_id, rubric_version, prompt_template_hash)`. O manifesto já
fixa `battery_sha256`, `profile_sha256`, `rubric_sha256`,
`chat_template_sha256`, `models[].sha256`, `git_sha`, plataforma e seed.

**Medir κ e recusar a tabela previne o modo de falha mais caro documentado.** O
caso ilustrativo recorrente: time julga GPT-4 com GPT-4, vê painel verde por
três meses, e ao anotar 50 saídas mede κ=0,31 — o juiz premiava a própria
família e perdoava alucinação fluente. O Delphi impede isso por arquitetura.

**A tese do projeto está publicada.** Belcak et al., *Small Language Models are
the Future of Agentic AI* (arXiv:2506.02153, NVIDIA): SLMs são suficientes e
mais econômicos para invocação agêntica, igualam modelos maiores em tool
calling, custam 10–30× menos, e sistemas **heterogêneos** são a escolha natural.
Vale citar no artigo.

---

## 2. O roteador pré-geração passa a ser o desenho principal

**Decisão:** o roteador é o desenho principal e o cascade vira comparação.

*Is Escalation Worth It? A Decision-Theoretic Characterization of LLM Cascades*
(arXiv:2605.06350, maio/2026) encontrou que um **roteador pré-geração leve
superou a melhor política de cascade em 4 de 5 datasets**. O motivo não é sinal
melhor: é não pagar a geração do modelo barato nas perguntas que iam escalar de
qualquer forma. A literatura também separa os dois com precisão — roteamento
exige classificador upfront e acrescenta latência antes da geração; cascade
exige **boa calibração de confiança** e aceita a latência de rodar dois modelos
em série.

Isso importa porque a segunda exigência é justamente onde o cascade do Delphi
está exposto (§3).

**O que muda no plano de roteamento:**

- O roteador entra como **baseline de primeira classe**, medido lado a lado com
  o cascade na mesma curva de deferral — não como variante futura.
- A curva reporta **custo total**, incluindo a geração local desperdiçada nas
  perguntas que o cascade escalou. É essa parcela que decide a comparação, e
  omiti-la faria o cascade parecer melhor do que é.
- Relatar latência das duas políticas, porque elas a pagam em momentos
  diferentes e a média esconde isso.

---

## 3. A nota de suficiência precisa ser calibrada, não só recortada

**É o achado mais sério, e vale para as duas políticas.**

A literatura é uniforme: confiança verbalizada é **sistematicamente
superconfiante**. Modelos reportam 88% de confiança média enquanto acertam 79%
(*Overconfidence is Key*, arXiv:2405.02917). A má calibração **concentra-se nas
tarefas difíceis** — raciocínio lógico, detecção de alucinação —, que é onde o
roteamento precisa acertar. RLHF piora: modelos alinhados são mais
superconfiantes que seus pré-treinados.

E o detalhe que atinge o trio sugerido: **`Llama-3.1-8B` é nomeado como outlier
de má calibração** no estudo, atribuído à baixa contagem de parâmetros.

Gravar `confidence` torna o limiar retroativo, e isso é bom. Mas permite
**recortar de novo uma nota mal calibrada** — mover o limiar não conserta o
sinal, só escolhe outro ponto de uma curva torta.

**O que muda:**

- Reportar a **calibração da nota** contra o gold set que já existe: ECE e
  diagrama de confiabilidade. Sem isso, a curva de deferral mede o limiar, não a
  qualidade do sinal que ele corta.
- Reportar calibração **por faixa de dificuldade**, porque a literatura diz que
  o erro se concentra no difícil, e a média esconde exatamente o regime que
  importa.
- Se a calibração for ruim, há saídas conhecidas antes de trocar de modelo:
  amostrar a confiança em várias gerações e agregar; pedir top-K alternativas
  antes de pontuar; normalizar contra distratores autogerados (DINCO). Um
  mapeamento aprendido em dados held-out é o caminho mais simples e usa o gold
  set que o projeto já produz.

---

## 4. Três jurados podem valer dois votos

*Nine Judges, Two Effective Votes: Correlated Errors Undermine LLM Evaluation
Panels* (arXiv:2605.29800): quando jurados erram de forma correlacionada, a
acurácia do painel fica **8 a 22 pontos abaixo** do que votação independente
daria. A conclusão prática é direta: meça a correlação de erro entre jurados em
vez de presumir que somar jurado soma sinal. RoPoLL acrescenta que o agregador
de média do PoLL é usado **sem justificativa**.

O Delphi mede κ(juiz, humano). Não mede κ(jurado_i, jurado_j).

**O que muda:**

- Reportar **concordância par a par entre jurados** ao lado do κ humano. Os
  dados já são coletados; é uma tabela a mais.
- A diversidade de famílias é o ingrediente ativo do PoLL. Hoje ela é
  *presumida* pela escolha de três famílias; com a matriz par a par ela passa a
  ser **verificada**. Três jurados que concordam entre si 95% das vezes são um
  jurado com conta tripla, e o relatório deve poder dizer isso.
- Justificar o agregador escolhido, ou ao menos registrar qual é e por quê.

---

## 5. Veredito malformado não pode virar zero

RoPoLL documenta o modo de falha: juiz que produz JSON malformado aciona
*fallback* do parser para **zeros**, e um voto que nunca existiu entra na média
como nota mínima.

O Delphi tem a sonda de schema no download (§F.3), que é a defesa certa na
**entrada**. Falta a defesa em **execução** — um modelo que passa na sonda pode
falhar no meio da bateria.

**O que muda:**

- Veredito malformado é registrado como **ausente**, nunca como nota.
- O manifesto conta quantos houve, por jurado. Um jurado que falha em 30% da
  bateria precisa aparecer no relatório em vez de sumir dentro de uma média.
- Se as ausências passarem de um limite, o relatório recusa a tabela pelo mesmo
  princípio com que já a recusa quando κ é baixo.

---

## 6. Contaminação: a posição é forte, falta medir a sensibilidade

A literatura diz que detectar contaminação **sem acesso ao corpus de treino** é
pouco confiável, e que métodos que não buscam nos dados de treino são
ineficazes. Com a lista de `conversation_id` de treino, o Delphi fica do lado
bom — é o risco já registrado como o que pode inviabilizar a perna acadêmica, e
esta é mais uma razão para ele ser prioridade.

O manifesto já traz `excluded_by_id` **e** `excluded_by_similarity` — exato e
semântico. A literatura avisa que só n-grama é insuficiente porque paráfrase e
tradução escapam. Os dois já estão lá.

**O que falta, e é barato:** validar o detector contra um controle
**deliberadamente contaminado** — um LoRA treinado sobre o test set — para medir
a sensibilidade. É prática recomendada e transforma "checamos contaminação" em
"medimos o quanto nossa checagem detecta", que é o que um revisor vai perguntar.

---

## 7. Ordem sugerida

1. **Calibração da nota** (§3) — sustenta a curva de deferral inteira, e hoje
   não é medida.
2. **Roteador como baseline** (§2) — decisão já tomada; falta a instrumentação
   de custo total que torna a comparação honesta.
3. **Correlação entre jurados** (§4) — barato, dados já coletados.
4. **Veredito malformado ausente** (§5) — defesa pequena, modo de falha
   documentado.
5. **Controle contaminado** (§6) — para o artigo, não para o MVP.

## Fontes

- Verga et al., *Replacing Judges with Juries* — arXiv:2404.18796
- *Nine Judges, Two Effective Votes* — arXiv:2605.29800
- *RoPoLL: Robust Panel of LLM Judges* — arXiv:2606.30931
- *Is Escalation Worth It?* — arXiv:2605.06350
- *Overconfidence is Key* — arXiv:2405.02917
- Belcak et al., *SLMs are the Future of Agentic AI* — arXiv:2506.02153
- *Self-Preference Bias in LLM-as-a-Judge* — arXiv:2410.21819
- *Justice or Prejudice?* — arXiv:2410.02736
- *Does Data Contamination Detection Work (Well) for LLMs?* — arXiv:2410.18966
