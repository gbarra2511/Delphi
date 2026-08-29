-- Dominio: ativos endereçados por conteudo, e o catalogo de midias.
--
-- Os BYTES nao estao aqui, e essa e a decisao central. O requisito e
-- reprodutibilidade: a rodada N tem de poder provar que mostrou a mesma imagem
-- que a rodada M. `BYTEA` daria N copias da foto repetida, `SELECT *` puxando
-- megabytes por engano, `pg_dump` de gigabytes, e sair do Postgres viraria
-- migracao de dados. Com digest, sair do disco para S3 e trocar uma classe.

CREATE TABLE asset (
  -- A identidade. O mesmo arquivo tem o mesmo nome, sempre, em qualquer maquina.
  sha256      CHAR(64) PRIMARY KEY,
  -- `CHECK` e nao comentario: decidido pelo CONTEUDO na aplicacao, e o schema
  -- impede que outro caminho de escrita insira um formato cuja dimensao ninguem
  -- sabe ler.
  media_type  TEXT NOT NULL CHECK (media_type IN ('image/jpeg', 'image/png')),
  bytes       BIGINT  NOT NULL CHECK (bytes > 0),
  -- `NOT NULL` de proposito: dimensao nula faria a tela desenhar buraco onde
  -- deveria haver dado, e a recusa acontece na entrada justamente para que esta
  -- coluna nunca precise ser nulavel.
  width       INTEGER NOT NULL CHECK (width > 0),
  height      INTEGER NOT NULL CHECK (height > 0),
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  -- De onde veio, quando se sabe. Rastro, nao chave.
  source      TEXT
);

-- A consulta da tela e "mais recentes primeiro", paginada por cursor.
CREATE INDEX idx_asset_recentes ON asset (created_at DESC, sha256 DESC);

-- O catalogo: qual imovel tem quais midias, e em que ordem.
--
-- O formato de fio que os mocks produzem a partir daqui —
-- `- T: {tipo}, O: {ordem}, C: {categoria};` — permanece byte a byte identico.
-- Os modelos foram fine-tunados lendo esse formato; trocar a FONTE dos dados e
-- permitido, trocar o formato mediria a capacidade deles de ler formato novo.
CREATE TABLE property_media (
  property_id TEXT    NOT NULL,
  ordem       INTEGER NOT NULL CHECK (ordem >= 1),
  tipo        TEXT    NOT NULL,
  categoria   TEXT    NOT NULL,
  -- DIGEST, e nao foreign key. Ver a nota do `answer_asset` abaixo.
  asset_sha   CHAR(64) NOT NULL,
  PRIMARY KEY (property_id, ordem)
);

-- A trilha de auditoria: o que uma resposta MOSTROU.
--
-- Sem isto, imagem em ferramenta e decoracao. A pergunta que a plataforma tem de
-- responder e "o modelo escolheu a ordem 3, e a ordem 3 era qual arquivo?". Se a
-- resposta guardar so a ordem, trocar a foto de um imovel REESCREVE
-- retroativamente o que toda conversa passada mostrou — e uma rodada que afirmou
-- "o modelo apresentou a fachada" passa a ser inverificavel.
CREATE TABLE answer_asset (
  -- A UNICA foreign key deste arquivo, e ela cascateia porque resposta e link
  -- tem o mesmo ciclo de vida: apagar a conversa apaga o que ela mostrou.
  answer_id BIGINT   NOT NULL REFERENCES answer(id) ON DELETE CASCADE,
  -- DIGEST e nao FK, deliberadamente. O digest identifica os bytes para sempre,
  -- onde eles estiverem; uma trilha de auditoria que quebrasse quando alguem
  -- poda a tabela `asset` nao e trilha de auditoria. E a mesma razao pela qual o
  -- manifesto guarda `battery_sha256` como string e nao como referencia.
  asset_sha CHAR(64) NOT NULL,
  PRIMARY KEY (answer_id, asset_sha)
);

-- "Quais respostas mostraram esta imagem" e a consulta que justifica a tabela.
CREATE INDEX idx_answer_asset_por_ativo ON answer_asset (asset_sha);
