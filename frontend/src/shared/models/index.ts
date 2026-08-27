/**
 * A PROCEDÊNCIA de um modelo — de onde os pesos vêm.
 *
 * ## Por que isto está em `shared/` e não é uma feature
 *
 * Porque escolher modelo não é uma tela: é um gesto que três telas fazem. Os
 * assentos da Arena, as duas pernas do Relay e os slots da configuração de
 * estudo precisam exatamente da mesma pergunta — "qual modelo, e de onde ele
 * vem?" — e todos precisam do mesmo download.
 *
 * Isto nasceu como `features/models`, e o teste de arquitetura reprovou na hora
 * em que a segunda tela quis usá-lo: `features/x` não importa de `features/y`,
 * porque violar resolve o problema imediato e cobra depois, quando apagar uma
 * tela quebra outra que ninguém lembrava que dependia dela. O que três features
 * usam sobe para `shared/`, e foi o que aconteceu aqui.
 *
 * O cliente das rotas de modelo (`/api/setup/ollama-models`, `/inspect`,
 * `/pull`) fica em `shared/lib/modelos.ts` pela mesma razão, um nível acima.
 */

export { SeletorDeModelo, BotaoDeProcedencia } from "./SeletorDeModelo";
export { ProcedenciaHub } from "./ProcedenciaHub";
export {
  hubApi,
  contagem,
  type EscolhaDeModelo,
  type Procedencia,
  type QuantizacaoDoHub,
  type RepositorioDoHub,
} from "./hub";
