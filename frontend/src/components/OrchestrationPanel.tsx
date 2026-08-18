import { useEffect, useState } from "react";
import { api, type Config } from "../api";

const NUMERIC = [
  { key: "temperature", step: 0.05, min: 0, max: 2 },
  { key: "top_p", step: 0.05, min: 0.01, max: 1 },
  { key: "top_k", step: 1, min: 0 },
  { key: "num_ctx", step: 1024, min: 512 },
] as const;

/** KV cache do Qwen3-4B: 36 camadas x 2 x (8 x 128) x 2 bytes = 144 KiB/token. */
const KV_BYTES_PER_TOKEN = 147456;

export function OrchestrationPanel({
  config,
  onApplied,
}: {
  config: Config;
  onApplied: (next: Config) => void;
}) {
  const [draft, setDraft] = useState<Config>(config);
  const [status, setStatus] = useState<{ text: string; ok: boolean } | null>(null);

  useEffect(() => setDraft(config), [config]);

  const kvGiB = ((draft.num_ctx * KV_BYTES_PER_TOKEN) / 1024 ** 3).toFixed(2);

  async function apply() {
    try {
      const next = await api.updateConfig(draft);
      onApplied(next);
      setStatus({ text: "Aplicado aos dois modelos.", ok: true });
      setTimeout(() => setStatus(null), 3000);
    } catch (err) {
      setStatus({ text: (err as Error).message, ok: false });
    }
  }

  return (
    <div className="sheet">
      <div className="sheet-inner">
        <div>
          <h2>Orquestracao</h2>
          <p className="lede">
            Estes parametros sao aplicados <strong>aos dois modelos</strong>. E o que garante que
            qualquer diferenca entre as colunas venha do treino, e nao da configuracao.
          </p>
        </div>

        <label className="field">
          <span>system prompt</span>
          <textarea
            rows={4}
            value={draft.system_prompt}
            onChange={(e) => setDraft({ ...draft, system_prompt: e.target.value })}
          />
        </label>

        <div className="field-row">
          {NUMERIC.map(({ key, ...attrs }) => (
            <label className="field" key={key}>
              <span>{key}</span>
              <input
                type="number"
                {...attrs}
                value={draft[key]}
                onChange={(e) => setDraft({ ...draft, [key]: Number(e.target.value) })}
              />
            </label>
          ))}
        </div>

        <p className="lede">
          Com num_ctx = {draft.num_ctx}, o KV cache ocupa cerca de <strong>{kvGiB} GiB</strong> por
          modelo. No modo Ambos, dobre esse valor e some ~5 GiB de pesos.
        </p>

        <div className="actions">
          <button className="btn" type="button" onClick={apply}>
            Aplicar aos dois
          </button>
          <button className="btn" data-variant="quiet" type="button" onClick={() => setDraft(config)}>
            Descartar
          </button>
          {status && (
            <span className="status" data-ok={String(status.ok)}>
              {status.text}
            </span>
          )}
        </div>
      </div>
    </div>
  );
}
