import { useEffect, useState } from "react";
import { Acoes } from "./components/Acoes";
import { AppPreview } from "./components/AppPreview";
import { Controles } from "./components/Controles";
import { Features } from "./components/Features";
import { Lockup } from "./components/Lockup";
import { Rodape } from "./components/Rodape";
import { PROVEDORES } from "./dados";
import { TEXTOS } from "./textos";
import { useIdioma } from "../../shared/i18n";
import { useTema } from "../../shared/lib/tema";
import { useBootstrapDome } from "./useBootstrapDome";

/**
 * A tela de entrada: o desenho inteiro na primeira dobra, a plataforma abaixo.
 *
 * ## Três correções, e a terceira é a que define a composição
 *
 * A primeira versão portou o desenho ao pé da letra e virou página de
 * marketing — seis retângulos empilhados, incluindo uma folha de marca que era
 * material de referência e não conteúdo.
 *
 * A segunda enfiou o que sobrou dentro de um retângulo com borda, e a caixa de
 * 72rem com `overflow: hidden` cortava as duas pontas do arco: o aro, a única
 * parte nítida do desenho, ficava fora da tela.
 *
 * A terceira é esta. Com o campo sangrando de borda a borda, o cartão da
 * plataforma passou a cobrir a METADE DE BAIXO do desenho — justamente onde
 * está a distribuição do bootstrap, que é o conteúdo do dia. A cúpula lia como
 * um sorriso no topo em vez de um espaço fechado.
 *
 * Então a página tem duas dobras, e a divisão não é arbitrária:
 *
 * - **A primeira é o desenho, completo, com nada por cima dele.** O campo
 *   ocupa a altura do viewport e termina na distribuição; a marca, a tese e os
 *   jurados flutuam na metade de cima, onde o campo é névoa.
 * - **A segunda é a plataforma**, e chega por rolagem. A borda de cima do
 *   cartão aparece dentro da primeira dobra — é ela que diz que há mais, sem
 *   precisar de uma seta piscando.
 *
 * A ordem também é o argumento: a medição com barra de erro é a última coisa a
 * existir na tela, porque é o que o produto entrega. Chegar por último faz dela
 * acréscimo, não moldura.
 *
 * ## Tema e idioma
 *
 * Nasce escura — e agora a aplicação inteira também, pelo script de
 * `index.html`. A cúpula é um campo de pontos claros, e no claro ela perde a
 * força que faz dela a assinatura; e uma plataforma que se olha por horas
 * seguidas em cima de números não devia começar branca.
 *
 * As duas escolhas persistem, e o tema é escrito no `<html>` para valer também
 * nas telas internas: preferência que se perde ao entrar não é preferência.
 *
 * O idioma **não** se propaga. A plataforma é em inglês por decisão anterior, e
 * a costura está anotada em `textos.ts`.
 */

/** Os três tempos da entrada, em ms. Ver a nota de ordem no módulo. */
const TEMPOS = [80, 520, 980];

export function EntradaPage() {
  /*
    O ESTADO VEM DE FORA, e é a mudança que fez o seletor PT funcionar.

    Esta tela tinha o próprio `useState` de idioma e a própria chave de
    `localStorage`, e o resto da aplicação não tinha nada: trocar para português
    na porta e entrar num aplicativo em inglês era o comportamento declarado.
    Agora o provider vive acima do roteador (`main.tsx`) e as duas árvores
    compartilham o mesmo valor.

    O tema idem: a escrita da classe no `<html>` estava aqui, e `useTema` a
    centraliza — Configuração passou a ter o mesmo controle, e três cópias da
    mesma regra divergiriam em silêncio.
  */
  const { idioma, alternar: alternarIdioma } = useIdioma();
  const { escuro, alternar: alternarTema } = useTema();
  const [estagio, setEstagio] = useState(0);

  /*
    O dicionário DESTA TELA continua sendo o dela.

    O de `shared/i18n` cobre a aplicação; a entrada tem tese, legenda da cúpula,
    cards e rodapé, que não aparecem em nenhuma outra tela. Misturá-los faria o
    dicionário compartilhado carregar copy de marketing que nenhuma tela interna
    usa — e um dicionário grande demais é onde chave morta se esconde.
  */
  const t = TEXTOS[idioma];
  const { canvas, dobra } = useBootstrapDome(escuro);

  useEffect(() => {
    // `prefers-reduced-motion` pula para o fim. Não é versão degradada: é a
    // mesma tela, sem a encenação.
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) {
      setEstagio(TEMPOS.length);
      return;
    }
    const relogios = TEMPOS.map((ms, i) =>
      window.setTimeout(() => setEstagio(i + 1), ms)
    );
    return () => relogios.forEach(window.clearTimeout);
  }, []);

  return (
    <div className="min-h-full overflow-y-auto scrollbar-thin bg-page text-primary">
      {/*
        A CAMADA DO CAMPO cobre a PÁGINA, não a dobra.

        Este `div` existe só para ser medido: um contêiner de rolagem tem
        `clientHeight` do que se vê, não do que se rola, então um canvas
        `inset-0` colado nele cobriria uma tela e pararia. Aqui dentro a altura
        é a do conteúdo, e o campo vai até a última linha da página — que é o
        pedido: a textura não podia terminar num corte horizontal com o cartão
        apoiado em preto liso.

        A GEOMETRIA, essa sim, é medida na dobra (o `ref` na seção abaixo). O
        desenho fica inteiro no que se vê de uma vez; o que atravessa é a
        textura, perdendo força na descida.
      */}
      <div className="relative">
        <canvas
          ref={canvas}
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 block h-full w-full transition-opacity duration-1000 ease-fluid"
          style={{ opacity: estagio >= 1 ? 1 : 0 }}
        />

        {/*
          PRIMEIRA DOBRA — o desenho, e nada em cima dele.

          A altura em `svh` e não `vh`: no Safari do iPhone `100vh` conta a barra
          de endereço como se ela não existisse, e a distribuição — que é o pé do
          desenho — cairia atrás dela. Um pouco menos que a tela cheia de
          propósito: o que sobra é onde a borda do cartão aparece, e é ela que
          conta que a página continua.
        */}
        <section
          ref={dobra}
          className="relative grid min-h-[88svh] content-start"
        >
          {/*
          O conteúdo, com largura de LEITURA. Diferente da do fundo de propósito:
          um preenche, o outro se lê.
        */}
          <div className="relative mx-auto grid w-full max-w-6xl gap-fluid-md px-fluid-md pt-fluid-sm">
            <Controles
              idioma={idioma}
              aoTrocarIdioma={alternarIdioma}
              escuro={escuro}
              aoTrocarTema={alternarTema}
            />

            <div
              className="grid justify-items-center gap-4 text-center transition-all duration-700 ease-fluid"
              style={{
                opacity: estagio >= 1 ? 1 : 0,
                transform: estagio >= 1 ? "none" : "translateY(0.75rem)",
              }}
            >
              <Lockup />
              <h1 className="balance max-w-[26ch] font-heading text-section font-semibold text-primary">
                {t.tese}
              </h1>
              {/*
              A legenda faz a cúpula ser argumento em vez de textura. Sem ela
              aquilo é um degradê de pontos; com ela é a medição que o produto
              entrega, mostrada antes de ser explicada.
            */}
              <p className="mono max-w-[46ch] text-[0.72rem] text-tertiary">
                {t.cupula}
              </p>
            </div>

            {/*
            OS JURADOS, e o Ollama com o ponto VAZIO — ele roda os candidatos, e
            por isso não pode julgar. A regra do §6.2 desenhada como um ponto que
            não foi preenchido, com `title` dizendo por quê.
          */}
            <div
              className="grid justify-items-center gap-3 transition-opacity duration-700 ease-fluid"
              style={{ opacity: estagio >= 2 ? 1 : 0 }}
            >
              <span className="text-center text-[0.78rem] text-secondary">
                {t.jurados}
              </span>
              <div className="flex flex-wrap items-center justify-center gap-x-fluid-sm gap-y-2">
                {PROVEDORES.map((p) => (
                  <span
                    key={p.name}
                    className="flex min-w-0 items-center gap-2"
                    /*
                      O TÍTULO É A REGRA, e não uma exceção por provedor.

                      Era `p.seat ? undefined : "${p.name} não pode julgar"` — um
                      aviso pendurado num provedor específico. A lei é sobre
                      família e vale para todos igualmente, então a frase é a
                      mesma em qualquer ponto.
                    */
                    title={t.regraDoAssento}
                  >
                    <span
                      className={`h-2 w-2 flex-none rounded-full border-[1.5px] border-[color:var(--text-secondary)] ${
                        p.seat
                          ? "bg-[color:var(--text-secondary)]"
                          : "bg-transparent"
                      }`}
                      aria-hidden="true"
                    />
                    <span className="whitespace-nowrap font-heading text-[0.84rem] font-semibold text-secondary">
                      {p.name}
                    </span>
                  </span>
                ))}
              </div>
            </div>

            {/*
              ENTRAR E O PASSO A PASSO, depois dos jurados.

              O Entrar estava no canto de cima, junto dos seletores de idioma e
              tema — o lugar de menor peso visual da tela, acima da marca e da
              tese. Aqui a ordem vira argumento: a marca, o que a plataforma
              sustenta, quem julga e por que o Ollama não pode julgar, e só então
              o convite. Quem clica já sabe o que vai encontrar.
            */}
            <div
              className="transition-opacity duration-700 ease-fluid"
              style={{ opacity: estagio >= 2 ? 1 : 0 }}
            >
              <Acoes t={t} />
            </div>
          </div>
        </section>

        {/*
          ABAIXO DA DOBRA — a plataforma de verdade, o que cada tela garante, e
          o fim.

          Uma coluna de leitura só para os três, com um passo de espaço entre
          eles. A animação de entrada para aqui: os cards e o rodapé nascem
          abaixo da dobra, e encenar a chegada de algo que ninguém está vendo
          gasta o risco de o cronômetro morrer e a metade de baixo da página
          ficar invisível.
        */}
        <div className="relative mx-auto grid w-full max-w-6xl gap-fluid-lg px-fluid-md pb-fluid-md">
          <div
            className="transition-all duration-700 ease-fluid"
            style={{
              opacity: estagio >= 3 ? 1 : 0,
              transform: estagio >= 3 ? "none" : "translateY(1.25rem)",
            }}
          >
            <AppPreview txt={t.mock} />
          </div>

          <Features t={t} />
          <Rodape t={t} />
        </div>
      </div>
    </div>
  );
}

export default EntradaPage;
