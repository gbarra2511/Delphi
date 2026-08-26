import { Link } from "react-router-dom";
import { ActionButton, DelphiMark } from "../../../shared/ui";
import { SECOES } from "../dados";

/**
 * A barra da tela inicial — e ela NÃO é a navegação da plataforma.
 *
 * Os links são âncoras desta página, não rotas. A distinção importa: uma barra
 * que mistura "rolar até o método" com "entrar em Rodadas" faz a pessoa clicar
 * esperando trocar de tela e ver a página deslizar.
 *
 * `localhost:8000` fica aqui de propósito. É a primeira coisa que diz o que
 * esta plataforma é: ela roda na sua máquina, e o endereço prova.
 */
export function LandingNav({
  escuro,
  aoAlternarTema,
}: {
  escuro: boolean;
  aoAlternarTema: () => void;
}) {
  return (
    <nav className="mt-fluid-sm flex flex-wrap items-center justify-between gap-4 rounded-lg border border-default px-fluid-sm py-3">
      <div className="flex min-w-0 flex-wrap items-center gap-x-8 gap-y-3">
        <Link to="/" className="flex items-center gap-2.5 text-primary">
          <DelphiMark size={24} />
          <span className="font-heading text-[0.97rem] font-semibold tracking-tight">
            Delphi
          </span>
        </Link>

        <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
          {SECOES.map((s, i) => (
            <a
              key={s.href}
              href={s.href}
              className={`border-b pb-0.5 text-[0.84rem] transition-colors duration-200 ${
                // O primeiro é o destino padrão da página, e leva o filete
                // violeta — o acento de chrome, o único lugar onde ele entra.
                i === 0
                  ? "border-accent text-primary"
                  : "border-transparent text-secondary hover:text-primary"
              }`}
            >
              {s.label}
            </a>
          ))}
        </div>
      </div>

      <div className="flex items-center gap-3">
        <span className="mono hidden text-xs text-secondary sm:inline">
          localhost:8000
        </span>
        <ActionButton variant="ghost" size="sm" onClick={aoAlternarTema}>
          {escuro ? "claro" : "escuro"}
        </ActionButton>
        <Link to="/runs">
          <ActionButton size="sm">Entrar</ActionButton>
        </Link>
      </div>
    </nav>
  );
}

export default LandingNav;
