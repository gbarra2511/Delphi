import type { Panorama } from "../../home/panorama";
import { Comando } from "../../../features/setup/SetupPage";
import { CheckCircleIcon, StatusBadge } from "../../../shared/ui";

/**
 * Passo 4. Quem compara as respostas.
 *
 * É opcional no fluxo de propósito: dá para gerar sem juiz e julgar depois.
 * Travar aqui obrigaria a ter cartão de crédito antes de ver a ferramenta
 * funcionar, e a primeira coisa que alguém quer é ver funcionar.
 */

const PROVEDORES = [
  { nome: "Claude", env: "ANTHROPIC_API_KEY", familia: "anthropic" },
  { nome: "OpenAI", env: "OPENAI_API_KEY", familia: "openai" },
  { nome: "Gemini", env: "GEMINI_API_KEY", familia: "google" },
];

export function PassoJuiz({ panorama }: { panorama: Panorama }) {
  const { juiz } = panorama;

  return (
    <div className="space-y-6">
      <header className="space-y-3">
        <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
          Passo 4 de 5 · opcional agora
        </p>
        <h1 className="flex flex-wrap items-center gap-3 text-2xl font-semibold tracking-tight text-primary sm:text-3xl">
          O juiz
          {juiz.disponivel ? (
            <StatusBadge status="dado">{juiz.rotulo}</StatusBadge>
          ) : (
            <StatusBadge status="inconclusivo">não configurado</StatusBadge>
          )}
        </h1>
        <p className="max-w-[62ch] text-base leading-relaxed text-secondary">
          Quem compara as respostas dos dois modelos é um LLM na nuvem. É o
          único ponto da plataforma em que algo sai da sua máquina — e é por
          isso que ele nasce desligado e diz exatamente o que envia antes de
          enviar.
        </p>
      </header>

      <div className="space-y-3 rounded-lg border border-default bg-card p-5">
        <p className="text-sm font-semibold text-primary">
          Exporte a chave de um provedor
        </p>
        <ul className="space-y-2">
          {PROVEDORES.map((p) => (
            <li
              key={p.env}
              className="flex flex-wrap items-center gap-x-3 gap-y-1"
            >
              <span className="w-16 flex-none text-sm text-secondary">
                {p.nome}
              </span>
              <Comando>{`export ${p.env}=...`}</Comando>
            </li>
          ))}
        </ul>
        <p className="text-xs text-tertiary">
          No shell, antes de subir o servidor. A chave nunca é gravada em
          arquivo pela plataforma, e nunca atravessa esta interface.
        </p>
      </div>

      {/*
        A regra do júri não é detalhe de fornecedor, e explicá-la aqui é o que
        evita alguém configurar um provedor só e concluir depois que o painel
        de três jurados estava concordando por acaso.
      */}
      <div className="space-y-2 rounded-lg border-l-[3px] border-l-accent border-default bg-accent-soft p-4">
        <p className="text-sm font-semibold text-accent-on">
          Por que mais de um provedor
        </p>
        <p className="max-w-[62ch] text-sm leading-relaxed text-accent-on">
          Com um provedor só, "júri" é o mesmo modelo respondendo três vezes:
          erros perfeitamente correlacionados, e a concordância entre jurados
          sairia alta por construção em vez de por acordo genuíno. A literatura
          mede cerca de dois votos efetivamente independentes num painel de nove
          juízes parecidos.
        </p>
      </div>

      {juiz.disponivel && (
        <p className="flex items-start gap-2.5 rounded-lg border border-default bg-sunken p-4 text-sm text-secondary">
          <CheckCircleIcon
            size={15}
            className="mt-0.5 flex-none text-primary"
          />
          <span className="min-w-0 max-w-[62ch]">
            <strong className="font-semibold text-primary">
              {juiz.rotulo}
            </strong>{" "}
            está respondendo.
            {juiz.familias < 2 && (
              <>
                {" "}
                Só uma família disponível — dá para julgar, mas ainda não para
                formar júri.
              </>
            )}
          </span>
        </p>
      )}

      {!juiz.disponivel && juiz.razao && (
        <p className="whitespace-pre-line rounded-lg border border-default bg-sunken px-4 py-3 text-xs leading-relaxed text-secondary">
          {juiz.razao}
        </p>
      )}
    </div>
  );
}

export default PassoJuiz;
