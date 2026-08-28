# Migrations

Numeração **global à aplicação**, não por domínio: `NNNN_slug_em_snake_case.sql`.

## As regras, e a razão de cada uma

**Forward-only.** Correção é migration nova. Downgrade é restauração de backup
ou plano operacional, nunca SQL reverso automático — o reverso que "desfaz" um
`DROP COLUMN` não traz os dados de volta, só finge.

**Nunca editar uma aplicada.** O checksum SHA-256 dos bytes exatos entra no
registro, e alterar o arquivo depois faz o Delphi publicar `incompatible_schema`
e recusar a capability. Não é rigor decorativo: sem isso, as máquinas que já
migraram ficam com o schema velho, as novas com o novo, e as duas acham que
estão iguais. Whitespace conta — normalizar abriria a porta para "mudei só a
indentação".

**Uma transação por arquivo.** O runner abre a transação; o arquivo não escreve
`BEGIN`. Falha na `0003` não desfaz a `0002`, e retomar continua de onde parou.

**Sem `CREATE INDEX CONCURRENTLY`.** Ele não roda dentro de transação, e o
runner põe tudo dentro de uma. Se um dia for necessário, precisa de um caminho
próprio — não de uma exceção silenciosa aqui.

**Comentário inicial diz o domínio e a razão.** Quem lê daqui a um ano precisa
saber de quem era a tabela e o que ela resolvia.

## Conflito entre branches

Duas branches que criam `0003` colidem. Resolve-se **renumerando a que ainda não
foi publicada** — nunca editando a que já entrou em algum ambiente compartilhado.

## Ordem e índices

Índice de uma tabela entra na mesma migration que a cria. Deixar índice para
depois produz um período em que a consulta da tela faz varredura, e esse período
tende a durar até alguém reclamar.
