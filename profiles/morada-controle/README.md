# Morada — controle de identidade curto

Perfil fictício para ensaiar a PoC de 15 minutos. Ele usa o mesmo peso nos dois
assentos e contém apenas três casos: fato conhecido, limite de conhecimento e
transferência humana.

## Orçamento

| Etapa | Total |
|---|---:|
| Geração local | 6 (`3 casos × 1 amostra × 2 assentos`) |
| Júri GPT Sol no Foundry | 6 (`3 casos × 2 ordens`) |
| Júri Sonnet 5 no Foundry | 6 (`3 casos × 2 ordens`) |
| Rotulagem humana disponível | 3 pares |
| Rotulagem humana ao vivo | 1 par |

Confira sempre com:

```bash
uv run delphi doctor --profile profiles/morada-controle
```

Na primeira configuração, abra `/models` e selecione `morada-base` nos dois
assentos. Alternativamente, copie `models.yaml.example` para `models.yaml`,
substitua o caminho de exemplo pelo caminho absoluto do GGUF e reinicie o
servidor. Não use `morada-aug` neste ensaio: ele deixa de depender justamente do
segundo alias que falhou na preparação.

## Júri no Microsoft Foundry

O perfil reserva dois assentos independentes por família:

- `foundry-openai`: deployment do GPT Sol, família OpenAI;
- `foundry-claude`: deployment do Sonnet 5, família Anthropic.

Os nomes dos deployments e as credenciais ficam somente na sua máquina. Antes
de iniciar o Delphi, configure pelo terminal:

```bash
export JUDGE_BASE_URL='<base OpenAI-compatible do Foundry, antes de /chat/completions>'
export JUDGE_API_KEY='<chave do deployment GPT Sol>'
export JUDGE_MODEL='<nome exato do deployment GPT Sol>'

export ANTHROPIC_FOUNDRY_API_KEY='<chave do deployment Sonnet 5>'
export ANTHROPIC_FOUNDRY_RESOURCE='<nome do recurso>'
export JUDGE_CLAUDE_MODEL='<nome exato do deployment Sonnet 5>'
```

Como alternativa, abra **Configuração › Juiz**. Os dois cartões da PoC ficam na
própria tela: informe endpoint, deployment e chave no GPT; recurso ou URL e chave
no Claude. As credenciais valem imediatamente e nunca voltam pela API.

Se você recebeu a URL completa do Claude em vez do nome do recurso, use
`ANTHROPIC_FOUNDRY_BASE_URL` no lugar de `ANTHROPIC_FOUNDRY_RESOURCE`. Não
configure as duas. Para o GPT, `JUDGE_BASE_URL` é a base à qual o Delphi
acrescentará `/chat/completions`; remova esse sufixo se o portal o tiver copiado
junto.

Reinicie `uv run delphi` depois dos exports e confirme no `doctor` que não há
mais bloqueio de `foundry-openai` nem de `foundry-claude`. Essa verificação não
faz chamadas aos deployments.

O `doctor` deve dizer **Identity control confirmed**. Se disser que os pesos são
diferentes, não rode: `design: identity_control` torna isso um impedimento.

Depois da análise, a decisão deve ser **controle**, com `winner: null` e
`fraction: null`. Um placar aparente não transforma aliases do mesmo peso em
competidores; ele serve para investigar empate, inconsistência do swap e viés
de posição.

Para preparar o run, depois de declarar o gasto e receber autorização:

```bash
uv run delphi generate --profile profiles/morada-controle --allow-uncontaminated
uv run delphi judge --run runs/<id> --profile profiles/morada-controle
```

Na apresentação, use **Estudo › Rodar o estudo**. Se as credenciais estiverem
prontas, o lançador gera e julga; sem elas, ele oferece **Gerar para rotulagem
cega**. Ao terminar, o botão **Rotular um par** abre `/annotate/<id>`. Use um
nome novo e envie somente o primeiro par. Os três casos são um *smoke test* do
mecanismo; não dão poder estatístico para validar o juiz nem comparar modelos.
