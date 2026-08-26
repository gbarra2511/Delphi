import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import {
  aplicarIdioma,
  lerIdioma,
  CHAVE_DO_IDIOMA,
  type Idioma,
} from "./idioma";
import { DICIONARIOS, type Dicionario } from "./dicionario";

/**
 * O idioma, disponível em toda tela.
 *
 * Contexto e não prop: o idioma é preferência do ambiente, como o tema, e
 * atravessar vinte componentes com uma prop `idioma` só para chegar num rótulo
 * é o custo que o contexto existe para pagar.
 *
 * ## O provider vive FORA do `RouterProvider`
 *
 * Assim a tela de entrada e as telas de dentro do shell compartilham o mesmo
 * estado. Antes a entrada tinha o próprio `useState` e a própria chave de
 * `localStorage`, e o resto da aplicação não tinha nada — trocar para português
 * na porta e entrar num aplicativo em inglês era o comportamento, não um bug.
 */

type Valor = {
  idioma: Idioma;
  /** O dicionário do idioma atual. Chamado `t` por convenção universal. */
  t: Dicionario;
  definir: (i: Idioma) => void;
  alternar: () => void;
};

const Contexto = createContext<Valor | null>(null);

export function IdiomaProvider({ children }: { children: ReactNode }) {
  const [idioma, setIdioma] = useState<Idioma>(lerIdioma);

  useEffect(() => aplicarIdioma(idioma), [idioma]);

  /*
    Escuta outras abas, igual ao tema. Duas abas abertas discordando da língua
    é pior que discordarem do tema: a segunda parece um bug de tradução parcial.
  */
  useEffect(() => {
    function aoMudar(e: StorageEvent) {
      if (e.key === CHAVE_DO_IDIOMA) setIdioma(lerIdioma());
    }
    window.addEventListener("storage", aoMudar);
    return () => window.removeEventListener("storage", aoMudar);
  }, []);

  const definir = useCallback((i: Idioma) => setIdioma(i), []);
  const alternar = useCallback(
    () => setIdioma((v) => (v === "en" ? "pt" : "en")),
    []
  );

  const valor = useMemo<Valor>(
    () => ({ idioma, t: DICIONARIOS[idioma], definir, alternar }),
    [idioma, definir, alternar]
  );

  return <Contexto.Provider value={valor}>{children}</Contexto.Provider>;
}

/**
 * O idioma e o dicionário.
 *
 * LEVANTA fora do provider, de propósito. O alternativo — devolver inglês em
 * silêncio — faria uma tela montada fora da árvore parecer traduzida e ficar em
 * inglês para sempre, e ninguém procura um bug que só existe num idioma.
 */
export function useIdioma(): Valor {
  const valor = useContext(Contexto);
  if (!valor)
    throw new Error(
      "useIdioma fora de `IdiomaProvider`. O provider vive em `main.tsx`, " +
        "acima do `RouterProvider`, para valer também na tela de entrada."
    );
  return valor;
}

/** Atalho para quem só quer os textos. */
export function useT(): Dicionario {
  return useIdioma().t;
}
