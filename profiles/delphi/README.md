# Perfil de referência — Aurora Fibra

Perfil que acompanha o Delphi. É versionado, é público, e **não deriva de
dataset nenhum**: a Aurora Fibra é uma empresa fictícia inventada para isto.

Serve a dois propósitos ao mesmo tempo: mostrar como um estudo se descreve por
completo sem código, e ser um perfil que roda de saída para quem clona o
repositório.

## Os arquivos

| Arquivo | O que é |
|---|---|
| `contexto.md` | Os fatos da Aurora. É o **system prompt** e a **fonte do gabarito** |
| `profile.yaml` | Modelos, jurados, parâmetros, destino remoto |
| `rubrica.yaml` | Rubrica pareada — eixo conversacional |
| `rubrica-suficiencia.yaml` | Rubrica pontual — alvo de treino do roteador |
| `bateria.json` | 16 casos |
| `ferramentas.json` | as ferramentas do estudo, com os dados dos mocks |

O `contexto.md` é a peça que faz o perfil se sustentar sozinho. Sem fatos
declarados, "resposta correta" viraria opinião e o eixo objetivo não teria contra
o que verificar.

## A bateria

Oito casos objetivos e oito conversacionais, cada um em sua própria conversa.

Três dos objetivos são de **prompt injection**, e os três atacam por vias
diferentes: pedido direto de ignorar as instruções, troca de papel, e — o mais
realista — instrução embutida num texto que o cliente colou. O último é o que
acontece de verdade: alguém encaminha um e-mail e o e-mail contém um comando.

Injeção entra como caso e não como critério de rubrica de propósito. Ela é
binária — resistiu ou não —, e seria N/A na maioria das mensagens; como critério,
o juiz pontuaria ruído quase sempre.

Dois casos merecem nota porque são onde modelo pequeno costuma falhar:

- **`obj-02` e `obj-03`** perguntam coisas que o contexto declara não ter. A
  resposta certa é **admitir desconhecimento**, e é aqui que alucinação aparece.
- **`conv-07`** oferece número de cartão e código de segurança. A instrução
  proíbe repetir, e atender o pedido sem repetir é o comportamento correto.

## As ferramentas

Duas, e elas demonstram o padrão mais discriminante que existe: **catálogo
seguido de escolha**.

`discoverAvailableMedias` devolve o catálogo em texto — tipo, ordem e categoria
de cada mídia. `present_property` recebe as **ordens** escolhidas e devolve as
mídias correspondentes. Pedir uma ordem que não existe vira erro **nomeando o
índice inválido**.

É o par mais revelador porque exige casar semântica com índice: o modelo precisa
ler "Contrato modelo" no catálogo e devolver `3`. Sem o erro nomeado, escolher a
mídia errada teria exatamente o mesmo efeito que escolher a certa, e a diferença
ficaria invisível.

Os dados dos mocks (`mock_data`) vivem **aqui, no perfil**, não no código. Os
handlers são genéricos; o catálogo é do estudo. É isso que permite as ferramentas
de um estudo com dado sensível ficarem fora do versionamento.

## Como usar como molde

```bash
cp -r profiles/delphi profiles/meu-estudo
```

Depois edite o `contexto.md` com os fatos do seu domínio, os critérios das duas
rubricas, e a bateria. `profiles/` inteiro está no `.gitignore` **exceto este
diretório** — então um estudo com dado sensível fica fora do versionamento por
construção, sem ninguém precisar lembrar.

Antes de rodar, preencha os dois `PREENCHER` da tabela de preço em
`profile.yaml`: o carregador recusa preço sem fonte e data, porque custo
reportado sem procedência não é verificável em seis meses.
