import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import type { Panorama } from "../../home/panorama";
import { useT } from "../../../shared/i18n";
import {
  Assento,
  VAZIO,
  type Rascunho,
} from "../../../features/setup/SetupPage";
import {
  setupApi,
  type ModeloLocal,
  type Sugestao,
} from "../../../features/setup/api";
import {
  ActionButton,
  AlertTriangleIcon,
  CheckCircleIcon,
  StatusBadge,
} from "../../../shared/ui";

/**
 * Passo 3. Os dois assentos.
 *
 * Reusa o `Assento` da tela de Modelos em vez de desenhar outro. Duas telas de
 * escolha de modelo divergiriam no primeiro ajuste, e a divergência apareceria
 * como "o onboarding aceita um arquivo que a configuração recusa".
 */
export function PassoModelos({
  panorama,
  recarregar,
}: {
  panorama: Panorama;
  recarregar: () => void;
}) {
  const t = useT();
  const [instalados, setInstalados] = useState<ModeloLocal[]>([]);
  const [sugestoes, setSugestoes] = useState<Sugestao[]>([]);
  const [slots, setSlots] = useState<Rascunho[]>(() =>
    ["a", "b"].map((key) => {
      const m = panorama.setup.configured.find((item) => item.key === key);
      return m
        ? {
            key: m.key,
            label: m.label,
            ollama_name: m.ollama_name,
            gguf_path: m.gguf_path,
            origem: "instalado" as const,
          }
        : VAZIO(key, "");
    })
  );
  const [salvando, setSalvando] = useState(false);

  const carregar = useCallback(() => {
    setupApi
      .ollamaModels()
      .then(setInstalados)
      .catch((e) => toast.error((e as Error).message));
    setupApi
      .suggestions()
      .then(setSugestoes)
      .catch((e) => toast.error((e as Error).message));
  }, []);

  useEffect(carregar, [carregar]);

  const prontos = slots.filter((r) => r.gguf_path && r.ollama_name);

  async function salvar() {
    setSalvando(true);
    try {
      await setupApi.save(
        prontos.map(({ key, label, ollama_name, gguf_path }) => ({
          key,
          label: label || key.toUpperCase(),
          ollama_name,
          gguf_path,
        }))
      );
      toast.success(t.onboarding.modelosSalvos);
      recarregar();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setSalvando(false);
    }
  }

  return (
    <div className="space-y-6">
      <header className="space-y-3">
        <p className="text-2xs font-semibold uppercase tracking-wider text-tertiary">
          {t.onboarding.passoDe(3, 5)}
        </p>
        <h1 className="flex flex-wrap items-center gap-3 text-2xl font-semibold tracking-tight text-primary sm:text-3xl">
          {t.onboarding.modelosTitulo}
          {panorama.setup.ready && (
            <StatusBadge status="dado">{t.onboarding.configurado}</StatusBadge>
          )}
        </h1>
        <p className="max-w-[62ch] text-base leading-relaxed text-secondary">
          {t.onboarding.modelosDescricao}
        </p>
        <p className="max-w-[62ch] text-sm leading-relaxed text-secondary">
          {t.onboarding.modelosProveniencia}
        </p>
      </header>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {slots.map((r, i) => (
          <Assento
            key={r.key}
            rascunho={r}
            instalados={instalados}
            sugestoes={sugestoes}
            aoAtualizarInstalados={carregar}
            onChange={(novo) =>
              setSlots((atual) => atual.map((x, j) => (j === i ? novo : x)))
            }
          />
        ))}
      </div>

      {panorama.setup.warnings.length > 0 && (
        <div className="rounded-lg border border-degraded-border bg-degraded-bg px-3 py-2 text-sm text-degraded-fg">
          <p className="flex items-start gap-2">
            <AlertTriangleIcon size={15} className="mt-0.5 flex-none" />
            <span className="min-w-0 max-w-[62ch]">
              {t.modelos.avisoComparacaoDescritiva}
            </span>
          </p>
          <details className="ml-6 mt-2">
            <summary className="cursor-pointer text-xs font-medium">
              {t.modelos.detalhesTecnicos}
            </summary>
            <ul className="mt-2 list-disc space-y-1 pl-4 font-mono text-2xs">
              {panorama.setup.warnings.map((w) => (
                <li key={w}>{w}</li>
              ))}
            </ul>
          </details>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <ActionButton
          onClick={() => void salvar()}
          disabled={prontos.length === 0 || salvando}
          loading={salvando}
        >
          {t.modelos.salvarModelos(prontos.length)}
        </ActionButton>

        {prontos.length === 1 && (
          <span className="text-xs text-secondary">
            {t.modelos.umBastaParaConversar}
          </span>
        )}

        {panorama.setup.ready && (
          <span className="flex min-w-0 max-w-full items-center gap-1.5 text-xs text-secondary">
            <CheckCircleIcon size={13} className="flex-none" />
            <span className="flex-none">{t.onboarding.escritoEm}</span>
            <code
              className="mono min-w-0 truncate"
              title={panorama.setup.models_yaml}
            >
              {panorama.setup.models_yaml}
            </code>
          </span>
        )}
      </div>

      {panorama.setup.ready && (
        <p className="flex items-start gap-2 rounded-lg border border-default bg-sunken px-4 py-3 text-xs leading-relaxed text-secondary">
          <CheckCircleIcon size={14} className="mt-0.5 flex-none" />
          <span>{t.modelos.aplicadosAgoraDescricao}</span>
        </p>
      )}
    </div>
  );
}

export default PassoModelos;
