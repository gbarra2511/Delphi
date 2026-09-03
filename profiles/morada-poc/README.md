# Morada — PoC ao vivo

Perfil fictício e deliberadamente curto para uma apresentação de 15 minutos.
Ele compara os modelos escolhidos nos assentos A e B usando um único caso.

| Etapa | Total |
|---|---:|
| Geração local | 2 chamadas |
| Judge automático | 2 chamadas (ordens AB e BA) |
| Anotação humana cega | 1 par |

O Judge é opcional para chegar à anotação humana. Sem credencial, use **Gerar
para anotação cega**; o Delphi gera as duas respostas e abre a comparação sem
revelar qual modelo está de cada lado. Você escolhe **Primeira**, **Empate** ou
**Segunda**.

O perfil declara um único Judge GPT via Microsoft Foundry. Isso é uma avaliação
individual válida, não um painel: não existe concordância entre jurados para
reportar. Para ensaiar com Sonnet, troque `backend` por `foundry-claude`, a
`key` por `sonnet-5` e mantenha `family: anthropic`.

Antes da apresentação, confira sem fazer chamadas pagas:

```bash
uv run delphi doctor --profile profiles/morada-poc
```
