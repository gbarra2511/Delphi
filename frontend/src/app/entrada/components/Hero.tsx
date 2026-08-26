import { Link } from "react-router-dom";
import {
  ActionButton,
  ChevronRightIcon,
  DelphiMark,
  TerminalIcon,
} from "../../../shared/ui";
import { PROVEDORES } from "../dados";
import { useBootstrapDome } from "../useBootstrapDome";

/**
 * O hero. A cúpula ao fundo É o bootstrap — ver `useBootstrapDome`.
 *
 * A sequência de entrada tem quatro tempos, e a ordem é o argumento: a cópia
 * chega, a cúpula acende, os jurados aparecem, e o aplicativo sobe. O intervalo
 * é a última coisa a existir na tela porque ele é o que o produto entrega —
 * chegar por último faz dele acréscimo, não moldura.
 */
export function Hero({
  estagio,
  escuro,
  children,
}: {
  /** 0 a 4. Ver a sequência em `EntradaPage`. */
  estagio: number;
  escuro: boolean;
  /** A miniatura do aplicativo, montada fora para o hero não conhecê-la. */
  children: React.ReactNode;
}) {
  const canvas = useBootstrapDome(escuro);

  return (
    <section
      id="resultado"
      className="relative overflow-hidden rounded-lg border border-default"
    >
      {/*
        `aria-hidden`: a cúpula é a distribuição desenhada, e quem lê por áudio
        recebe o mesmo número no `IntervalBar` abaixo, com rótulo. Descrever a
        textura seria ruído.
      */}
      <canvas
        ref={canvas}
        aria-hidden="true"
        className="absolute inset-0 block h-full w-full transition-opacity duration-1000 ease-fluid"
        style={{ opacity: estagio >= 2 ? 1 : 0 }}
      />

      <div
        className="relative grid justify-items-center gap-6 px-fluid-md pt-fluid-xl text-center transition-all duration-700 ease-fluid"
        style={{
          opacity: estagio >= 1 ? 1 : 0,
          transform: estagio >= 1 ? "none" : "translateY(1rem)",
        }}
      >
        {/*
          A MARCA À ESQUERDA DA PALAVRA, e fora do fluxo.

          Posicionada em `right: 100%` para que o wordmark fique centrado na
          seção com a marca pendurada ao lado. Centrar o conjunto deixaria a
          palavra deslocada, e é a palavra que o olho usa para achar o centro.
        */}
        <div className="relative inline-flex items-center justify-center">
          <DelphiMark
            size="clamp(4.5rem, 8.4vw, 6.75rem)"
            className="absolute right-full mr-fluid-sm text-primary"
          />
          <span className="font-heading text-wordmark font-semibold text-primary">
            Delphi
          </span>
        </div>

        {/*
          O título em gradiente de TEXTO PRIMÁRIO para TERCIÁRIO — dois degraus
          do mesmo cinza, não duas cores. A lei vale aqui também: matiz carrega
          estado epistêmico, e um título não afirma nada sobre validade.
        */}
        <h1
          className="balance max-w-[19ch] bg-clip-text font-heading text-hero font-semibold text-transparent"
          style={{
            backgroundImage:
              "linear-gradient(172deg, var(--text-primary) 34%, var(--text-tertiary) 128%)",
          }}
        >
          Compare modelos e saiba quanto acreditar
        </h1>

        <p className="max-w-[50ch] text-[1.03rem] leading-relaxed text-secondary">
          Um júri de famílias distintas vota em cada par, nas duas ordens. Você
          rotula uma amostra às cegas, e o Delphi corrige o ranking pelo{" "}
          <a
            href="#metodo"
            className="text-link underline decoration-1 underline-offset-4"
          >
            erro do juiz que acabou de medir
          </a>
          .
        </p>

        <div className="flex flex-wrap items-center justify-center gap-3 pt-1">
          <Link to="/runs">
            <ActionButton size="lg" iconAfter={<ChevronRightIcon size={16} />}>
              Entrar
            </ActionButton>
          </Link>
          <a href="#metodo">
            <ActionButton
              variant="secondary"
              size="lg"
              icon={<TerminalIcon size={16} />}
            >
              Ver o método
            </ActionButton>
          </a>
        </div>
      </div>

      {/*
        OS JURADOS, e o Ollama com o ponto VAZIO.

        Ele roda os candidatos, e por isso não pode julgar: um jurado da mesma
        família teria erro correlacionado com quem avalia. A regra do §6.2
        desenhada como um ponto que não foi preenchido.
      */}
      <div
        className="relative grid justify-items-center gap-4 px-fluid-md pt-[clamp(9.375rem,20vw,17.5rem)] transition-opacity duration-700 ease-fluid"
        style={{ opacity: estagio >= 3 ? 1 : 0 }}
      >
        <span className="text-[0.81rem] text-secondary">
          Jurados de quatro famílias distintas, candidatos locais
        </span>
        <div className="flex flex-wrap items-center justify-center gap-x-fluid-md gap-y-3">
          {PROVEDORES.map((p) => (
            <div key={p.name} className="flex min-w-0 items-center gap-2">
              <span
                className={`h-2.5 w-2.5 flex-none rounded-full border-[1.5px] border-[color:var(--text-secondary)] ${
                  p.seat ? "bg-[color:var(--text-secondary)]" : "bg-transparent"
                }`}
                aria-hidden="true"
              />
              <span className="whitespace-nowrap font-heading text-[0.94rem] font-semibold text-secondary">
                {p.name}
              </span>
            </div>
          ))}
        </div>
      </div>

      <div
        className="relative px-fluid-md pt-fluid-lg transition-all duration-700 ease-fluid"
        style={{
          opacity: estagio >= 4 ? 1 : 0,
          transform: estagio >= 4 ? "none" : "translateY(1.5rem)",
        }}
      >
        {children}
      </div>
    </section>
  );
}

export default Hero;
