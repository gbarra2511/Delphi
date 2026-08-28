/**
 * Um comando de terminal, para ler e copiar.
 *
 * ## Por que ele mora aqui, e não numa feature
 *
 * Ele existia DUAS VEZES, idêntico: `features/setup/SetupPage` e
 * `features/runs/RunsPage`. Copiar-e-colar entre features é a forma mais barata
 * de resolver o problema imediato, e o custo aparece depois — as duas cópias
 * divergem, e a que divergir é a que ninguém compara.
 *
 * E o `app/` importava de uma delas em três telas de onboarding, o que fazia a
 * composição depender de qual feature tinha ganhado a corrida.
 *
 * O teste de dependência foi quem cobrou: `features/routing` quis o mesmo
 * componente e a importação de feature vizinha ficou vermelha. A regra é essa —
 * o que duas features usam sobe.
 *
 * ## `select-all` não é enfeite
 *
 * Um comando na tela existe para ser copiado. Sem ele, copiar exige arrastar o
 * cursor com precisão sobre texto monoespaçado pequeno, e a pessoa erra a
 * primeira ou a última letra — o que produz um erro de shell que não se parece
 * com "você copiou errado".
 */
export function Comando({ children }: { children: string }) {
  return (
    <code className="inline-block select-all rounded-md border border-default bg-sunken px-2.5 py-1.5 font-mono text-xs text-secondary">
      {children}
    </code>
  );
}

export default Comando;
