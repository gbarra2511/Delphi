import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { RouterProvider } from "react-router-dom";
import { router } from "./app/routes";
import { IdiomaProvider } from "./shared/i18n";

/*
  `IdiomaProvider` fica ACIMA do `RouterProvider`.

  A tela de entrada mora fora do shell — é outra rota, sem barra lateral — e
  antes tinha o próprio estado de idioma e a própria chave de `localStorage`.
  Trocar para português na porta e entrar num aplicativo em inglês era o
  comportamento, não um bug: o escopo do seletor estava declarado como "esta
  tela". Um botão que diz PT e não muda a língua do que vem depois é um controle
  que mente, e ninguém lê o comentário antes de clicar.

  Aqui em cima, o mesmo estado vale para as duas árvores.

  O TEMA não precisa de provider: ele é uma classe no `<html>`, então a
  aplicação inteira já o vê. Quem tem controle na tela usa `useTema`.
*/
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <IdiomaProvider>
      <RouterProvider router={router} />
    </IdiomaProvider>
  </StrictMode>
);
