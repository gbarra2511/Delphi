import { useEffect, useState } from "react";
import { AppPreview } from "./components/AppPreview";
import { Controles } from "./components/Controles";
import { PROVEDORES } from "./dados";
import { TEXTOS, type Idioma } from "./textos";
import { useBootstrapDome } from "./useBootstrapDome";

/**
 * A tela de entrada: um retângulo, e o que acontece dentro dele.
 *
 * ## O que ela deixou de ser
 *
 * A primeira versão portou o desenho do Claude Design ao pé da letra e virou
 * uma página de marketing: hero com manchete e dois botões, seção de método,
 * seção de etapas, folha de marca, rodapé de três colunas. Seis retângulos
 * empilhados para dizer o que **um** diz — e a folha de marca era material de
 * referência para eu extrair o logo, não conteúdo de produto.
 *
 * O que sobrou é o retângulo com o efeito dentro: a cúpula do bootstrap ao
 * fundo, os jurados, e a plataforma de verdade emergindo da borda de baixo. A
 * tese cabe numa linha. Quem quer ler mais entra.
 *
 * ## A cúpula é o argumento, não o fundo
 *
 * O canvas desenha a distribuição das 2000 reamostragens em meia-tinta — quatro
 * modas, uma por modelo do campo. A legenda existe porque sem ela aquilo é
 * textura: com ela, é a medição que o produto entrega, mostrada antes de ser
 * explicada.
 *
 * ## Tema e idioma
 *
 * Nasce escura, ao contrário do resto da aplicação: a cúpula é um campo de
 * pontos claros, e no claro ela perde a força que faz dela a assinatura. As duas
 * escolhas persistem, e o tema é escrito no `<html>` para valer também nas telas
 * internas — preferência que se perde ao entrar não é preferência.
 *
 * O idioma **não** se propaga: a plataforma é em inglês por decisão anterior, e
 * o dicionário aqui é local. A costura é real e está anotada em `textos.ts`.
 */

const CHAVE_DO_TEMA = "delphi:tema";
const CHAVE_DO_IDIOMA = "delphi:idioma";

/**
 * Os três tempos da entrada, em ms.
 *
 * A ordem é o argumento: a cúpula acende, os jurados aparecem, a plataforma
 * sobe. O intervalo — que é o que o produto entrega — é a última coisa a existir
 * na tela, e chegar por último faz dele acréscimo em vez de moldura.
 */
const TEMPOS = [80, 520, 980];

function lerGuardado<T extends string>(chave: string, padrao: T): T {
  try {
    return (window.localStorage.getItem(chave) as T | null) ?? padrao;
  } catch {
    return padrao;
  }
}

export function EntradaPage() {
  const [escuro, setEscuro] = useState(
    () => lerGuardado(CHAVE_DO_TEMA, "escuro") === "escuro"
  );
  const [idioma, setIdioma] = useState<Idioma>(() =>
    lerGuardado<Idioma>(CHAVE_DO_IDIOMA, "en")
  );
  const [estagio, setEstagio] = useState(0);

  const t = TEXTOS[idioma];
  const canvas = useBootstrapDome(escuro);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", escuro);
    try {
      window.localStorage.setItem(CHAVE_DO_TEMA, escuro ? "escuro" : "claro");
    } catch {
      /* modo privado: não persiste, e a tela funciona igual */
    }
  }, [escuro]);

  useEffect(() => {
    // `lang` no documento, não só no estado: é o que faz leitor de tela trocar
    // de voz e o navegador oferecer a tradução certa.
    document.documentElement.lang = idioma === "pt" ? "pt-BR" : "en";
    try {
      window.localStorage.setItem(CHAVE_DO_IDIOMA, idioma);
    } catch {
      /* idem */
    }
  }, [idioma]);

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
    <div className="min-h-full overflow-y-auto scrollbar-thin bg-page px-fluid-sm pb-fluid-md pt-fluid-sm text-primary">
      <div className="mx-auto grid w-full max-w-6xl gap-fluid-sm">
        <Controles
          idioma={idioma}
          aoTrocarIdioma={() => setIdioma((v) => (v === "en" ? "pt" : "en"))}
          escuro={escuro}
          aoTrocarTema={() => setEscuro((v) => !v)}
        />

        {/* O RETÂNGULO. Um só, e tudo acontece dentro. */}
        <section className="relative overflow-hidden rounded-lg border border-default">
          {/*
            `aria-hidden`: a cúpula é a distribuição desenhada, e quem lê por
            áudio recebe o mesmo número no `IntervalBar` abaixo, com rótulo.
            Descrever a textura seria ruído.
          */}
          <canvas
            ref={canvas}
            aria-hidden="true"
            className="absolute inset-0 block h-full w-full transition-opacity duration-1000 ease-fluid"
            style={{ opacity: estagio >= 1 ? 1 : 0 }}
          />

          <div className="relative grid gap-fluid-md px-fluid-md pt-fluid-lg">
            {/*
              A tese e a legenda da cúpula, no topo. Duas linhas, e a segunda
              transforma o campo de pontos de textura em medição.
            */}
            <div
              className="grid justify-items-center gap-3 text-center transition-all duration-700 ease-fluid"
              style={{
                opacity: estagio >= 1 ? 1 : 0,
                transform: estagio >= 1 ? "none" : "translateY(0.75rem)",
              }}
            >
              <h1 className="balance max-w-[26ch] font-heading text-section font-semibold text-primary">
                {t.tese}
              </h1>
              <p className="mono max-w-[46ch] text-[0.72rem] text-tertiary">
                {t.cupula}
              </p>
            </div>

            {/*
              OS JURADOS, e o Ollama com o ponto VAZIO — ele roda os candidatos,
              e por isso não pode julgar. A regra do §6.2 desenhada como um ponto
              que não foi preenchido, com `title` dizendo por quê.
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
                    title={p.seat ? undefined : `${p.name} ${t.semAssento}`}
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
              A plataforma DE VERDADE — o mesmo `IntervalBar` do relatório, com
              os mesmos números. Sai pela borda de baixo como uma janela que
              continua abaixo da dobra: o convite a entrar, feito por recorte em
              vez de por seta.
            */}
            <div
              className="pt-fluid-sm transition-all duration-700 ease-fluid"
              style={{
                opacity: estagio >= 3 ? 1 : 0,
                transform: estagio >= 3 ? "none" : "translateY(1.25rem)",
              }}
            >
              <AppPreview />
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}

export default EntradaPage;
