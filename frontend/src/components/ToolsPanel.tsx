import { useState } from "react";
import { api, type Tool } from "../api";

const BLANK = {
  name: "",
  description: "",
  parameters: '{"type":"object","properties":{}}',
  mock_result: '{"status":"ok"}',
};

export function ToolsPanel({ tools, reload }: { tools: Tool[]; reload: () => void }) {
  const [draft, setDraft] = useState(BLANK);
  const [status, setStatus] = useState<{ text: string; ok: boolean } | null>(null);

  async function add() {
    if (!draft.name.trim()) {
      setStatus({ text: "Informe um nome.", ok: false });
      return;
    }
    let parameters: unknown;
    let mock: unknown;
    try {
      parameters = JSON.parse(draft.parameters);
      mock = JSON.parse(draft.mock_result);
    } catch (err) {
      setStatus({ text: `JSON invalido: ${(err as Error).message}`, ok: false });
      return;
    }

    await api.upsertTool(draft.name.trim(), {
      description: draft.description,
      parameters,
      mock_result: mock,
    });
    setDraft(BLANK);
    setStatus({ text: "Ferramenta adicionada.", ok: true });
    reload();
  }

  return (
    <div className="sheet">
      <div className="sheet-inner">
        <div>
          <h2>Ferramentas</h2>
          <p className="lede">
            O conjunto ativo e sempre identico entre os modelos comparados. Os executores sao
            mockados e deterministicos — resultado variavel invalidaria a comparacao. O que se
            observa aqui e <em>qual</em> ferramenta cada modelo escolheu chamar, e com quais
            argumentos.
          </p>
        </div>

        {tools.map((tool) => (
          <div className="tool" key={tool.name}>
            <div className="tool-head">
              <h3>{tool.name}</h3>
              <p className="lede">{tool.description}</p>
              <label className="switch">
                <input
                  type="checkbox"
                  checked={tool.enabled}
                  onChange={async (e) => {
                    await api.toggleTool(tool.name, e.target.checked);
                    reload();
                  }}
                />
                ativa
              </label>
              <button
                className="btn"
                data-variant="danger"
                type="button"
                onClick={async () => {
                  await api.deleteTool(tool.name);
                  reload();
                }}
              >
                Excluir
              </button>
            </div>
            <div className="tool-grid">
              <label>
                parameters
                <textarea rows={4} readOnly value={JSON.stringify(tool.parameters, null, 2)} />
              </label>
              <label>
                mock_result
                <textarea rows={4} readOnly value={JSON.stringify(tool.mock_result, null, 2)} />
              </label>
            </div>
          </div>
        ))}

        <div className="tool">
          <div className="tool-head">
            <h3>Nova ferramenta</h3>
          </div>
          <div className="tool-grid">
            <label>
              nome
              <input
                type="text"
                placeholder="minhaFerramenta"
                value={draft.name}
                onChange={(e) => setDraft({ ...draft, name: e.target.value })}
              />
            </label>
            <label>
              descricao
              <input
                type="text"
                placeholder="O que ela faz"
                value={draft.description}
                onChange={(e) => setDraft({ ...draft, description: e.target.value })}
              />
            </label>
          </div>
          <label className="field">
            <span>parameters (JSON Schema)</span>
            <textarea
              rows={4}
              value={draft.parameters}
              onChange={(e) => setDraft({ ...draft, parameters: e.target.value })}
            />
          </label>
          <label className="field">
            <span>mock_result (JSON fixo devolvido ao modelo)</span>
            <textarea
              rows={3}
              value={draft.mock_result}
              onChange={(e) => setDraft({ ...draft, mock_result: e.target.value })}
            />
          </label>
          <div className="actions">
            <button className="btn" type="button" onClick={add}>
              Adicionar
            </button>
            {status && (
              <span className="status" data-ok={String(status.ok)}>
                {status.text}
              </span>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
