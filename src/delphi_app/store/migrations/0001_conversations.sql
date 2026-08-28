-- Dominio: conversas (Arena e Relay).
--
-- Por que aqui e nao dentro de `runs/`: conversa NAO e artefato de estudo. Nao
-- tem seed disciplinada, nem swap de posicao, nem juri. E a exploracao que
-- ANTECEDE o estudo, e por isso vive no banco enquanto a rodada continua sendo
-- um diretorio autossuficiente que se publica copiando.

CREATE TABLE conversation (
  id          TEXT PRIMARY KEY,
  -- `CHECK` de verdade, e nao comentario: com Postgres a restricao vive no
  -- schema. `kind` decide qual tela lista a conversa, e um valor novo criaria
  -- conversa que nenhuma tela mostra — invisivel, e indelevel pela interface.
  kind        TEXT NOT NULL CHECK (kind IN ('arena', 'relay')),
  -- `TIMESTAMPTZ`, nao texto: ordenacao e comparacao passam a ser do banco, e
  -- fuso deixa de ser convencao que cada chamador lembra ou esquece.
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  -- Nulo ate alguem nomear. A tela mostra a primeira pergunta como titulo
  -- provisorio, e nao inventa um titulo persistido que a pessoa nao escreveu.
  title       TEXT,
  -- Qual perfil de estudo estava carregado. E o unico fio entre a conversa e o
  -- estudo, e sem ele promover a caso de bateria nao sabe contra que rubrica.
  profile     TEXT,
  -- Arquivar e SOFT. Apagar de verdade e um verbo separado, porque uma conversa
  -- que originou um caso da bateria nao pode desaparecer por engano.
  archived_at TIMESTAMPTZ
);

-- Indice PARCIAL: a consulta da tela e sempre "nao arquivadas, mais recentes
-- primeiro". Um indice cheio carregaria as arquivadas, que a tela nunca pede.
CREATE INDEX idx_conversation_ativas
  ON conversation (kind, updated_at DESC)
  WHERE archived_at IS NULL;

CREATE TABLE turn (
  id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  conversation_id TEXT NOT NULL REFERENCES conversation(id) ON DELETE CASCADE,
  -- 1-based. Existe alem do `id` porque a ordem dentro da conversa e dado, e
  -- depender de uma sequencia global amarraria a ordem de uma conversa a
  -- quantos turnos as outras tiveram.
  ordinal         INTEGER NOT NULL CHECK (ordinal >= 1),
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  question        TEXT NOT NULL,
  -- `JSONB` e nao `TEXT`: da para consultar dentro. A nota de suficiencia mora
  -- aqui, e e ela que torna o limiar retroativo possivel — mover o corte vira
  -- `nota < limiar`, sem chamada e sem custo.
  route           JSONB,
  -- 'local' | 'remote'. Qual resposta foi ENTREGUE — a que entra no historico
  -- do turno seguinte.
  delivered_by    TEXT,
  seed            BIGINT,
  UNIQUE (conversation_id, ordinal)
);

CREATE INDEX idx_turn_conversa ON turn (conversation_id, ordinal);

CREATE TABLE answer (
  id       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  turn_id  BIGINT NOT NULL REFERENCES turn(id) ON DELETE CASCADE,
  -- 'local' | 'remote' na Relay; a chave do modelo ('a', 'b') na Arena.
  role     TEXT NOT NULL,
  -- O modelo RESOLVIDO, nao o declarado. Mesma razao do manifesto: gravar o
  -- declarado deixa a conversa dizendo "nao sei quem respondeu".
  model    TEXT,
  text     TEXT NOT NULL,
  timings  JSONB,
  error    TEXT,
  UNIQUE (turn_id, role)
);

-- Registro do que ACONTECEU numa conversa. Nao confundir com a definicao de uma
-- ferramenta, que e outra responsabilidade e esta fora de escopo: nao existe
-- `ToolStore`.
CREATE TABLE tool_call (
  id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  answer_id BIGINT NOT NULL REFERENCES answer(id) ON DELETE CASCADE,
  ordinal   INTEGER NOT NULL CHECK (ordinal >= 1),
  tool      TEXT NOT NULL,
  arguments JSONB NOT NULL,
  result    JSONB,
  UNIQUE (answer_id, ordinal)
);

CREATE INDEX idx_tool_call_tool ON tool_call (tool);
