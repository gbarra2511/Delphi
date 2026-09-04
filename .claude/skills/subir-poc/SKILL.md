---
name: subir-poc
description: Use quando a PoC Morada precisar subir nesta máquina — depois de reiniciar o computador, antes de uma demonstração, ou quando algo "não está funcionando" nela. Cobre o que morre no desligamento, o comando único de subida, e a tabela de sintoma → causa dos defeitos já diagnosticados: foto que não aparece, busca que devolve zero, nada escalando no roteamento, banner amarelo, modelo que promete e não faz. Diferente de `rodar-delphi`, que ensina alguém do zero; esta é a máquina já configurada.
---

# Subir a PoC Morada

## O comando

```bash
~/.delphi/subir-poc.sh
```

Sobe Postgres, Ollama e Delphi na ordem, é idempotente, e no fim confere perfil
ativo, juiz, remoto, catálogo e assentos. Se algo falhar ele diz qual e onde
está o log, em vez de subir pela metade.

Testado em cold start: os três derrubados, script rodado, tool calls voltaram.

## NADA sobe sozinho

Verificado nesta máquina — `brew services list` mostra `postgresql@14 none`, e
não há entrada de launchd para Postgres nem Ollama:

| | volta após reboot? | por quê |
|---|---|---|
| **Postgres** | **não** | criado à mão em `~/.delphi/pg-dev`, porta 5433, fora do brew services |
| **Ollama** | **não** | é o binário CLI, sem `Ollama.app` para iniciar no login |
| **Delphi** | **não** | processo de terminal |

**O Postgres é o crítico.** Sem ele o catálogo some e *toda* ferramenta devolve
`catalog_unavailable` — busca, detalhes e foto param juntas. O sintoma aparece
como o modelo dizendo que não encontrou imóveis, três passos depois da causa.

Não se perde no desligamento: modelos no Ollama, os imóveis no banco,
`~/.delphi/credentials.json`, `models.yaml`, `tools.json`, runs.

## Sintoma → causa

A maior parte do que parece bug não é. Consulte antes de depurar:

| Sintoma | Causa | O que fazer |
|---|---|---|
| foto aparece como "foto / Open file" | bundle antigo no cache do navegador | **⌘⇧R** |
| três caixas vazias com "?" no meio da fala | o modelo escreveu markdown de imagem; já suprimido no `RespostaFormatada` | confira se o build é o atual |
| "No media was returned" | pediu **alugar**, ou bairro sem foto | use `comprar`; ver *As regras da foto* |
| busca devolve **0 imóveis** | bairro que o extrator não reconheceu | tire o bairro da frase |
| nada escala no Routing | modo está em `antes` (padrão da tela) | troque para **`depois`** |
| modelo faz interrogatório de 4 turnos | falta cidade **ou** finalidade na frase | dê as duas juntas |
| banner amarelo no Routing | perfil errado | `DELPHI_PROFILE=morada` |
| rúbrica julgando errado | subiu sem o perfil; o padrão é `delphi` (atendimento genérico) | idem |
| modelo promete encaminhar e não chama a ferramenta | comportamento do fine-tune; a rubrica aceita como suficiente | feche na Arena, não no Routing |
| rótulos dos assentos viraram nome do Ollama | a tela de Settings regenera `models.yaml` ao salvar | restaure os rótulos; evite salvar lá |

## As regras da foto

Não são defeitos. Ignorá-las é o que faz a foto "não funcionar":

1. **Só imóvel de VENDA tem foto.** Os fotografados são todos de Belo Horizonte
   e de venda. Escreva `comprar`, nunca `alugar`.
2. **Se citar bairro, use um que tenha:** Centro, Floresta, Colégio Batista,
   Solimões, Luxemburgo, Belvedere. Savassi, Funcionários e Lourdes têm imóveis
   e **nenhuma** foto.
3. **Não dê orçamento baixo.** O mais barato com foto passa de R$ 170 mil.

O mais seguro é **não citar bairro**: a busca ordena pondo os fotografados na
frente (`prefer_with_media`).

Para conferir o estado atual do catálogo:

```sql
SELECT p.city, p.transaction_type, count(DISTINCT p.merge_key)
  FROM catalog_properties p
  JOIN property_media m ON m.property_id = p.merge_key
 WHERE p.snapshot_id = (SELECT max(id) FROM catalog_snapshots)
 GROUP BY 1, 2;
```

## Fluxos medidos

Estes foram executados contra o stack real e funcionam. Prefira-os a improvisar.

**Conversa completa** — cada turno chama uma ferramenta diferente:

```
oi! vocês têm imóvel em quais cidades?      → list_available_cities
quero comprar um apartamento em Belo Horizonte → search_properties
me manda as fotos do primeiro                → get_property_details + 4 mídias
qual a média de preço desses?                → o local erra; escala; o remoto calcula
quero agendar uma visita no primeiro         → handoff_to_broker (só na Arena)
```

**Não peça visita no Routing.** O local promete, pede nome e telefone, e não
chama a ferramenta — e o juiz aceita como `suficiente`. Não é ajustável por
limiar: o turno que deve ficar local e esse têm a mesma confiança. É a rubrica
não distinguir *prometeu e fez* de *prometeu e não fez*.

## Regerar o run da rotulagem

Run é artefato **imutável**. Trocar um assento não reescreve o que já foi
gerado — se o modelo mudou, o run antigo mede outro modelo.

```bash
uv run delphi generate --profile profiles/morada-demo --allow-uncontaminated
```

## O que não mexer antes de uma demonstração

- **Não ligue o raciocínio** (`think` em `runtime/ollama.py`). Um dos pesos
  suporta e o outro não — o que suporta acerta aritmética, o outro ignora a
  flag. Ligar dá a um assento uma capacidade que o outro não tem, e contamina a
  comparação.
- **Não mexa na rubrica de suficiência.** Corrige o fechamento do Routing e
  invalida comparação com julgamentos anteriores.
- **Não salve na tela de Models.** Ela regenera `models.yaml` e apaga os
  rótulos descritivos.

## Onde as coisas moram

| | |
|---|---|
| script de subida | `~/.delphi/subir-poc.sh` · checagem em `~/.delphi/checar-poc.py` |
| cópia versionada | `.claude/skills/subir-poc/` — os dois scripts moram aqui também, porque `~/.delphi/` não vai no git e um script de subida que só existe numa máquina não é um script de subida |
| roteiro da demonstração | `docs/superpowers/plans/2026-09-04-roteiro-da-demonstracao.md` |
| Postgres | `~/.delphi/pg-dev`, porta 5433 |
| credenciais | `~/.delphi/credentials.json` — fora do git, nunca commitar |
| **não versionados** | `tools.json`, `models.yaml` — backup em `~/.delphi/poc-backup/` |

Em outra máquina, o GGUF e os dois arquivos não versionados precisam ir junto.
