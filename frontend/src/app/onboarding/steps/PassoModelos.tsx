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
    panorama.setup.configured.length > 0
      ? panorama.setup.configured.map((m) => ({
          key: m.key,
          label: m.label,
          ollama_name: m.ollama_name,
          gguf_path: m.gguf_path,
          origem: "instalado" as const,
        }))
      : [VAZIO("a", ""), VAZIO("b", "")]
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
      const r = await setupApi.save(
        prontos.map(({ key, label, ollama_name, gguf_path }) => ({
          key,
          label: label || key.toUpperCase(),
          ollama_name,
          gguf_path,
        }))
      );
      r.warnings.forEach((w) => toast.warning(w, { duration: 12000 }));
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
          Step 3 of 5
        </p>
        <h1 className="flex flex-wrap items-center gap-3 text-2xl font-semibold tracking-tight text-primary sm:text-3xl">
          The two models
          {panorama.setup.ready && (
            <StatusBadge status="dado">configured</StatusBadge>
          )}
        </h1>
        <p className="max-w-[62ch] text-base leading-relaxed text-secondary">
          One in each seat. If you are studying the effect of a fine-tune, seat
          A is usually the base model and B the trained one — but the platform
          assumes nothing: it compares whatever you put in.
        </p>
        <p className="max-w-[62ch] text-sm leading-relaxed text-secondary">
          Each one needs a <code className="mono text-primary">.gguf</code> file
          on disk. That is where the fingerprint comes from — SHA-256,
          architecture, quantization, template — and the fingerprint is what
          makes the result reproducible. A model pulled from the registry
          resolves to the real file inside Ollama, so it enters the study with
          the same provenance as one placed by hand.
        </p>
      </header>

      <div className="space-y-4">
        {slots.map((r, i) => (
          <Assento
            key={r.key}
            rascunho={r}
            instalados={instalados}
            sugestoes={sugestoes}
            podeRemover={slots.length > 1}
            onChange={(novo) =>
              setSlots((atual) => atual.map((x, j) => (j === i ? novo : x)))
            }
            onRemover={() =>
              setSlots((atual) => atual.filter((_, j) => j !== i))
            }
          />
        ))}
      </div>

      {panorama.setup.warnings.map((w) => (
        <p
          key={w}
          className="flex items-start gap-2 rounded-lg border border-degraded-border bg-degraded-bg px-3 py-2 text-sm text-degraded-fg"
        >
          <AlertTriangleIcon size={15} className="mt-0.5 flex-none" />
          <span className="min-w-0 max-w-[62ch]">{w}</span>
        </p>
      ))}

      <div className="flex flex-wrap items-center gap-3">
        <ActionButton
          onClick={() => void salvar()}
          disabled={prontos.length === 0 || salvando}
          loading={salvando}
        >
          Save {prontos.length} model{prontos.length === 1 ? "" : "s"}
        </ActionButton>

        {prontos.length === 1 && (
          <span className="text-xs text-secondary">
            One model is enough to chat in the Arena, but not to compare.
          </span>
        )}

        {panorama.setup.ready && (
          <span className="inline-flex items-center gap-1.5 text-xs text-secondary">
            <CheckCircleIcon size={13} className="flex-none" />
            written to{" "}
            <code className="mono">{panorama.setup.models_yaml}</code>
          </span>
        )}
      </div>

      {/*
        O servidor lê os modelos no boot. Dizer que já valeu seria mentira: a
        próxima geração rodaria com o modelo antigo.
      */}
      {panorama.setup.ready && (
        <p className="rounded-lg border border-default bg-sunken px-4 py-3 text-xs leading-relaxed text-secondary">
          After swapping a model, restart the server — <kbd>Ctrl</kbd>
          <kbd>C</kbd> and <code className="mono">uv run delphi</code>. It reads
          the models at boot.
        </p>
      )}
    </div>
  );
}

export default PassoModelos;
