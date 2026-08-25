import { useCallback, useEffect, useState } from "react";

/**
 * Um recurso assíncrono como UNIÃO DISCRIMINADA.
 *
 * O tipo é a razão de o hook existir. Com `{data, loading, error}` — três
 * campos independentes — nada impede a tela de renderizar `data` enquanto
 * `error` está preenchido, e o `data?.` acaba espalhado por toda parte.
 * Aqui o TypeScript RECUSA ler `data` fora do ramo `ready`, e os três estados
 * que o design system exige deixam de depender de disciplina.
 *
 * O padrão que isto substitui era `api.x().then(setX).catch(() => undefined)`,
 * que aparecia em três telas e engolia o erro em silêncio: a tela ficava vazia
 * sem dizer por quê, e quem estava usando concluía que não havia dado.
 */
export type Resource<T> =
  | { status: "loading" }
  | { status: "error"; error: Error; retry: () => void }
  | { status: "ready"; data: T; refresh: () => void };

/**
 * Busca `fetcher` quando `deps` muda.
 *
 * Sem cache, de propósito: são poucos endpoints em localhost lendo arquivo de
 * disco. Cache aqui resolveria um problema que não temos e criaria um que
 * teríamos — invalidação. Quando um endpoint ficar caro, ele ganha cache: um,
 * com nome, e um comentário dizendo por quê.
 */
export function useResource<T>(
  fetcher: () => Promise<T>,
  deps: readonly unknown[]
): Resource<T> {
  const [state, setState] = useState<{ data?: T; error?: Error }>({});
  const [tick, setTick] = useState(0);

  // `fetcher` é quase sempre uma arrow inline, que muda de identidade a cada
  // render. Depender dela daria laço infinito; a lista de deps é o contrato,
  // como no `useEffect`.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(fetcher, deps);

  useEffect(() => {
    let vivo = true;
    setState({});

    run()
      .then((data) => {
        // Sem esta guarda, uma resposta lenta de um recurso já desmontado
        // sobrescreveria o estado do recurso seguinte — o bug clássico de
        // "abri o run B e apareceram os números do A".
        if (vivo) setState({ data });
      })
      .catch((erro: unknown) => {
        if (vivo)
          setState({
            error: erro instanceof Error ? erro : new Error(String(erro)),
          });
      });

    return () => {
      vivo = false;
    };
  }, [run, tick]);

  const recarregar = useCallback(() => setTick((t) => t + 1), []);

  if (state.error)
    return { status: "error", error: state.error, retry: recarregar };
  if (state.data !== undefined)
    return { status: "ready", data: state.data, refresh: recarregar };
  return { status: "loading" };
}
