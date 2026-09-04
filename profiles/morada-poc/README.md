# Morada — PoC ao vivo

Perfil fictício e curto para a apresentação. Ele compara os modelos escolhidos
nos assentos A e B em oito situações representativas: preço, custos, endereço,
visita, limites de informação, negociação e transferência humana.

| Etapa | Total |
|---|---:|
| Geração local | 16 chamadas (8 perguntas × 2 modelos) |
| Judge automático | 16 chamadas opcionais (ordens AB e BA) |
| Anotação humana cega | 8 pares + 1 reteste cego |

O Judge é opcional para chegar à anotação humana. Sem credencial, use **Gerar
para anotação cega**; o Delphi gera as duas respostas e abre a comparação sem
revelar qual modelo está de cada lado. Você escolhe **Primeira**, **Empate** ou
**Segunda**.

Para gerar a rodada sem chamar o Judge:

```bash
uv run delphi generate \
  --profile profiles/morada-poc \
  --quick \
  --allow-uncontaminated
```

Cada execução cria uma rodada nova. Rodadas criadas antes desta bateria
continuam imutáveis e, portanto, ainda exibem o total histórico de 1 par.

O perfil declara um único Judge GPT via Microsoft Foundry. Isso é uma avaliação
individual válida, não um painel: não existe concordância entre jurados para
reportar. Para ensaiar com Sonnet, troque `backend` por `foundry-claude`, a
`key` por `sonnet-5` e mantenha `family: anthropic`.

Antes da apresentação, confira sem fazer chamadas pagas:

```bash
uv run delphi doctor --profile profiles/morada-poc
```
