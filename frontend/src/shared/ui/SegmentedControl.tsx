import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { Liquid } from "liquid-gooey";

/**
 * Grupo segmentado: um valor entre poucos, todos visíveis.
 *
 * Não foi inventado aqui — existia como o helper `segmentClasses` inline no
 * `ArenaPage.tsx`, e a tela de Modelos tinha uma terceira variação do mesmo
 * desenho. Promovido a componente para que a próxima tela não derive uma
 * quarta.
 *
 * O segmento ativo é **preto sólido**, não azul: num fundo branco é o maior
 * contraste disponível, e o azul está reservado para chrome de navegação e
 * foco. Seleção dentro do conteúdo é dado, e dado é acromático.
 *
 * ## O preto é uma gota
 *
 * O fundo do segmento ativo não mora mais no botão: é uma silhueta líquida que
 * corre até o segmento escolhido, com a superfície atrasando atrás dela e
 * deixando rastro (`liquid-gooey`, efeito `move`). Os botões ficam
 * transparentes por cima, e o texto nunca passa pelo filtro — só a silhueta,
 * que mora num SVG embaixo.
 *
 * Sem balanço: `wobble` zero. O `motion.css` diz que nada ultrapassa, e isso
 * vale para a gota; o que sobra é o rastro, e é ele que lê como líquido.
 *
 * A marca é medida do botão ativo, não calculada por índice: os rótulos têm
 * larguras diferentes e mudam de tamanho quando o idioma troca.
 */
type Marca = { x: number; y: number; largura: number; altura: number };

function mesmaMarca(a: Marca | null, b: Marca): boolean {
  return (
    a !== null &&
    a.x === b.x &&
    a.y === b.y &&
    a.largura === b.largura &&
    a.altura === b.altura
  );
}

export function SegmentedControl({
  options,
  value,
  onChange,
  ariaLabel,
  className = "",
}: {
  options: {
    value: string;
    label: ReactNode;
    hint?: string;
    disabled?: boolean;
  }[];
  value: string;
  onChange?: (value: string) => void;
  ariaLabel?: string;
  className?: string;
}) {
  const grupo = useRef<HTMLDivElement>(null);
  const botoes = useRef(new Map<string, HTMLButtonElement>());
  const [marca, setMarca] = useState<Marca | null>(null);
  const valores = options.map((o) => o.value).join("|");

  useLayoutEffect(() => {
    const medir = () => {
      const botao = botoes.current.get(value);
      if (!botao) {
        setMarca(null);
        return;
      }
      const agora = {
        x: botao.offsetLeft,
        y: botao.offsetTop,
        largura: botao.offsetWidth,
        altura: botao.offsetHeight,
      };
      setMarca((antes) => (mesmaMarca(antes, agora) ? antes : agora));
    };
    medir();
    // O grupo muda de largura quando um rótulo muda — troca de idioma, contagem
    // que cresce —, e a gota tem de acompanhar sem esperar um clique.
    const observador = new ResizeObserver(medir);
    if (grupo.current) observador.observe(grupo.current);
    return () => observador.disconnect();
  }, [value, valores]);

  return (
    <Liquid
      ref={grupo}
      role="group"
      aria-label={ariaLabel}
      fill="var(--action-primary-bg)"
      blur={4}
      contrast={20}
      className={`inline-flex gap-0.5 rounded-lg bg-sunken p-1 ${className}`.trim()}
    >
      {marca && (
        <Liquid.Item
          effect="move"
          move={{ springiness: 0.55, wobble: 0, stretch: 0.3, trail: 0.5 }}
        >
          <span
            aria-hidden="true"
            className="pointer-events-none absolute rounded-md"
            style={{
              left: marca.x,
              top: marca.y,
              width: marca.largura,
              height: marca.altura,
              transition:
                "left var(--duration-slow) var(--ease-fluid), width var(--duration-slow) var(--ease-fluid)",
            }}
          />
        </Liquid.Item>
      )}
      {options.map((o) => {
        const ativo = o.value === value;
        return (
          <button
            key={o.value}
            ref={(no) => {
              if (no) botoes.current.set(o.value, no);
              else botoes.current.delete(o.value);
            }}
            type="button"
            aria-pressed={ativo}
            disabled={o.disabled}
            title={o.hint}
            onClick={() => onChange?.(o.value)}
            className={[
              "inline-flex min-h-[32px] touch-manipulation touch-target items-center gap-2 whitespace-nowrap rounded-md px-3 py-1.5 text-xs font-medium",
              /*
                A COR DO RÓTULO ESPERA A GOTA CHEGAR.

                O rótulo escolhido vira `text-action-fg` — claro sobre o preto
                da gota —, mas a gota leva um tempo para atravessar. Sem atraso,
                por um instante o texto claro fica sobre o fundo claro do grupo,
                e o rótulo que a pessoa acabou de clicar some. O atraso vale
                para os dois lados: o rótulo que perde a gota também espera ela
                sair antes de escurecer.
              */
              "transition-colors delay-150 duration-200 disabled:cursor-not-allowed disabled:opacity-40",
              ativo
                ? "text-action-fg"
                : "text-secondary hover:bg-pressed/60 hover:text-primary",
            ].join(" ")}
          >
            {o.label}
          </button>
        );
      })}
    </Liquid>
  );
}

export default SegmentedControl;
