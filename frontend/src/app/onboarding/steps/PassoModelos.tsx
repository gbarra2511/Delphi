import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import type { Panorama } from "../../home/panorama";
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
      toast.success("Modelos salvos.");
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
          Passo 3 de 5
        </p>
        <h1 className="flex flex-wrap items-center gap-3 text-2xl font-semibold tracking-tight text-primary sm:text-3xl">
          Os dois modelos
          {panorama.setup.ready && (
            <StatusBadge status="dado">configurados</StatusBadge>
          )}
        </h1>
        <p className="max-w-[62ch] text-base leading-relaxed text-secondary">
          Um em cada assento. Se você está estudando o efeito de um fine-tune, o
          assento A costuma ser o modelo base e o B o treinado — mas a
          plataforma não presume: ela compara o que você puser.
        </p>
        <p className="max-w-[62ch] text-sm leading-relaxed text-secondary">
          Cada um precisa de um arquivo{" "}
          <code className="mono text-primary">.gguf</code> no disco. É dele que
          sai a impressão digital — SHA-256, arquitetura, quantização, template
          — que torna o resultado reproduzível. Um modelo baixado do registry
          resolve para o arquivo real dentro do Ollama, então entra no estudo
          com a mesma proveniência de um colocado à mão.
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
          Salvar {prontos.length} modelo{prontos.length === 1 ? "" : "s"}
        </ActionButton>

        {prontos.length === 1 && (
          <span className="text-xs text-secondary">
            Com um modelo dá para conversar na Arena, mas não para comparar.
          </span>
        )}

        {panorama.setup.ready && (
          <span className="inline-flex items-center gap-1.5 text-xs text-secondary">
            <CheckCircleIcon size={13} className="flex-none" />
            gravado em{" "}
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
          Depois de trocar um modelo, reinicie o servidor — <kbd>Ctrl</kbd>
          <kbd>C</kbd> e <code className="mono">uv run delphi</code>. Ele lê os
          modelos no boot.
        </p>
      )}
    </div>
  );
}

export default PassoModelos;
