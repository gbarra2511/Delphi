import { useEffect, useState } from "react";

const CONSULTA = "(prefers-reduced-motion: reduce)";

/**
 * A pessoa pediu menos movimento.
 *
 * O `base.css` já zera `animation` e `transition` para quem pede, e isso cobre
 * tudo que é CSS. Não cobre o que anima por `requestAnimationFrame` ou WebGL —
 * o feixe de borda que gira e o metal —, e esses precisam perguntar.
 */
export function useMovimentoReduzido(): boolean {
  const [reduzido, setReduzido] = useState(
    () =>
      typeof window !== "undefined" &&
      Boolean(window.matchMedia?.(CONSULTA).matches)
  );

  useEffect(() => {
    const consulta = window.matchMedia?.(CONSULTA);
    if (!consulta) return;
    const ler = () => setReduzido(consulta.matches);
    ler();
    consulta.addEventListener("change", ler);
    return () => consulta.removeEventListener("change", ler);
  }, []);

  return reduzido;
}
