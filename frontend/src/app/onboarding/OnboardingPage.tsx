import React, { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { carregarPanorama, type Panorama } from "../home/panorama";
import { PASSOS, concluido, primeiroPendente, type PassoId } from "./passos";
import { PassoTese } from "./steps/PassoTese";
import { PassoOllama } from "./steps/PassoOllama";
import { PassoModelos } from "./steps/PassoModelos";
import { PassoJuiz } from "./steps/PassoJuiz";
import { PassoRodada } from "./steps/PassoRodada";
import { useResource } from "../../shared/lib/useResource";
import { useT } from "../../shared/i18n";
import {
  ActionButton,
  BackIcon,
  CheckIcon,
  ChevronRightIcon,
  DelphiMark,
  ErrorState,
  Skeleton,
} from "../../shared/ui";

/**
 * O onboarding.
 *
 * Ele é uma TELA INTEIRA, e não um item na barra lateral. A diferença não é de
 * tamanho: um painel diz "aqui está o seu estado, escolha algo"; um processo
 * diz "siga comigo até estar rodando". Quem abre a plataforma pela primeira vez
 * não tem como escolher, porque ainda não sabe o que as opções significam.
 *
 * Por isso não há navegação aqui. A barra lateral oferece sete destinos, e
 * oferecer sete destinos a quem não sabe o que nenhum deles faz é devolver a
 * pergunta em forma de menu.
 *
 * O fluxo lê o estado real a cada passo, então é retomável: fechar no meio e
 * voltar abre no primeiro passo pendente. E é honesto — se o Ollama cair, o
 * passo dele volta a ficar pendente, coisa que um "concluído" guardado em
 * `localStorage` não faria.
 */

type ConteudoDePasso = (props: {
  panorama: Panorama;
  recarregar: () => void;
}) => React.ReactNode;

const CONTEUDO: Record<PassoId, ConteudoDePasso> = {
  tese: PassoTese,
  ollama: PassoOllama,
  modelos: PassoModelos,
  juiz: PassoJuiz,
  rodada: PassoRodada,
};

function Trilho({
  atual,
  panorama,
  onIr,
}: {
  atual: number;
  panorama: Panorama;
  onIr: (i: number) => void;
}) {
  const t = useT();
  return (
    <>
      <ol className="grid grid-cols-5 gap-2 lg:block lg:space-y-1">
        {PASSOS.map((p, i) => {
          const feito = p.feito(panorama);
          const ativo = i === atual;
          return (
            <li key={p.id}>
              <button
                type="button"
                aria-current={ativo ? "step" : undefined}
                onClick={() => onIr(i)}
                className={`flex h-full w-full flex-col items-center justify-center gap-1 rounded-lg px-1 py-2 text-center transition-colors duration-200 lg:h-auto lg:flex-row lg:items-start lg:justify-start lg:gap-3 lg:px-3 lg:py-2.5 lg:text-left ${
                  ativo ? "bg-pressed" : "hover:bg-raised"
                }`}
              >
                <span
                  className={`grid h-6 w-6 flex-none place-items-center rounded-full text-2xs font-bold tabular-nums transition-colors duration-200 lg:mt-px ${
                    feito
                      ? "bg-action text-action-fg"
                      : ativo
                        ? "border-2 border-accent text-accent"
                        : "border border-strong text-tertiary"
                  }`}
                  aria-hidden="true"
                >
                  {feito ? <CheckIcon size={13} strokeWidth={3} /> : i + 1}
                </span>
                <span className="sr-only lg:not-sr-only lg:min-w-0">
                  <span
                    className={`block text-sm font-medium leading-tight ${
                      ativo ? "text-primary" : "text-secondary"
                    }`}
                  >
                    {t.onboarding.passos[p.id].titulo}
                  </span>
                  <span className="mt-0.5 block text-2xs leading-snug text-tertiary">
                    {t.onboarding.passos[p.id].resumo}
                  </span>
                </span>
              </button>
            </li>
          );
        })}
      </ol>
      <p className="mt-2 text-center text-xs font-medium text-secondary lg:hidden">
        {t.onboarding.passos[PASSOS[atual].id].titulo}
      </p>
    </>
  );
}

export function OnboardingPage() {
  const t = useT();
  const navegar = useNavigate();
  const recurso = useResource(() => carregarPanorama(), []);
  const [atual, setAtual] = useState<number | null>(null);

  // Abre no primeiro passo pendente, uma vez só. Depois disso quem manda é a
  // navegação — reposicionar a cada recarga faria o passo pular embaixo da
  // pessoa no instante em que ela resolve algo.
  useEffect(() => {
    if (recurso.status === "ready" && atual === null) {
      setAtual(primeiroPendente(recurso.data));
    }
  }, [recurso, atual]);

  const recarregar = useCallback(() => {
    if (recurso.status === "ready") recurso.refresh();
    else if (recurso.status === "error") recurso.retry();
  }, [recurso]);

  if (recurso.status === "loading" || atual === null) {
    return (
      <div className="mx-auto w-full max-w-5xl px-6 py-16">
        <Skeleton className="h-8 w-64 rounded-lg" />
        <div className="mt-8 grid gap-8 lg:grid-cols-[16rem_minmax(0,1fr)]">
          <Skeleton className="h-64 rounded-lg" />
          <Skeleton className="h-96 rounded-lg" />
        </div>
      </div>
    );
  }

  if (recurso.status === "error") {
    return (
      <div className="mx-auto w-full max-w-2xl px-6 py-16">
        <ErrorState
          error={recurso.error}
          retry={recurso.retry}
          title={t.onboarding.naoLeuEstado}
        />
      </div>
    );
  }

  const panorama = recurso.data;
  const passo = PASSOS[atual];
  const Conteudo = CONTEUDO[passo.id];
  const ultimo = atual === PASSOS.length - 1;
  const podeAvancar = passo.feito(panorama) || passo.opcional;

  function avancar() {
    if (ultimo) {
      navegar("/runs");
      return;
    }
    setAtual((i) => (i ?? 0) + 1);
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto scrollbar-thin">
      {/* Cabeçalho mínimo: a marca, e a saída. Nenhum destino. */}
      <header className="flex flex-none items-center justify-between gap-4 px-6 py-4 sm:px-10">
        <span className="flex items-center gap-2.5">
          {/* A marca, não a inicial — ver a nota em `AppShell`. */}
          <span className="grid h-7 w-7 flex-none place-items-center rounded-md bg-action text-action-fg">
            <DelphiMark size={16} />
          </span>
          <span className="min-w-0">
            <span className="block font-heading text-sm font-semibold tracking-tight text-primary">
              Delphi
            </span>
            <span className="block text-2xs text-tertiary">
              {t.onboarding.primeirosPassos}
            </span>
          </span>
        </span>

        {/*
          A saída existe e é discreta. Prender alguém num fluxo é pior que
          deixar sair cedo demais — quem sai e trava volta pelo aviso da barra
          lateral, que aponta de novo para cá.
        */}
        <button
          type="button"
          onClick={() => navegar("/runs")}
          className="text-xs font-medium text-tertiary transition-colors duration-200 hover:text-primary"
        >
          {t.onboarding.pular}
        </button>
      </header>

      <div className="mx-auto w-full max-w-5xl flex-1 px-6 pb-16 sm:px-10">
        <div className="grid gap-8 lg:grid-cols-[15rem_minmax(0,1fr)] lg:items-start">
          <aside className="lg:sticky lg:top-6">
            <p className="mb-3 px-3 text-2xs font-semibold uppercase tracking-wider text-tertiary">
              {t.onboarding.resolvidos(
                PASSOS.filter((p) => p.feito(panorama)).length,
                PASSOS.length
              )}
            </p>
            <Trilho atual={atual} panorama={panorama} onIr={setAtual} />
          </aside>

          <main className="min-w-0">
            {/*
              `key` remonta o conteúdo a cada passo. Sem isso, um campo com
              texto digitado no passo 3 reapareceria preenchido no passo 4.
            */}
            <div key={passo.id} className="anim-slide-up">
              <Conteudo panorama={panorama} recarregar={recarregar} />
            </div>

            <div className="mt-8 flex flex-wrap items-center gap-3 border-t border-default pt-6">
              {atual > 0 && (
                <ActionButton
                  variant="ghost"
                  icon={<BackIcon size={15} />}
                  onClick={() => setAtual((i) => (i ?? 1) - 1)}
                >
                  {t.onboarding.voltar}
                </ActionButton>
              )}

              <div className="ml-auto flex items-center gap-3">
                {!podeAvancar && (
                  <span className="text-xs text-secondary">
                    {t.onboarding.resolvaParaSeguir}
                  </span>
                )}
                <ActionButton
                  variant={ultimo ? "accent" : "primary"}
                  iconAfter={<ChevronRightIcon size={15} />}
                  disabled={!podeAvancar}
                  onClick={avancar}
                >
                  {ultimo
                    ? t.onboarding.entrarNaPlataforma
                    : t.onboarding.continuar}
                </ActionButton>
              </div>
            </div>

            {ultimo && concluido(panorama) && (
              <p className="mt-4 text-xs text-secondary">
                {t.onboarding.voltarDepois}
              </p>
            )}
          </main>
        </div>
      </div>
    </div>
  );
}

/** Usado pelos passos para avisar que algo mudou no servidor. */
export function avisarMudanca(mensagem: string) {
  toast.success(mensagem);
}

export default OnboardingPage;
