/* Morada Arena — cliente.
 * Le o stream SSE incrementalmente e despacha por tipo de evento.
 */

const $ = (sel) => document.querySelector(sel);

/* `dataset` e `style` sao accessors sem setter — Object.assign sobre eles
 * lanca TypeError. Trata-se cada um pelo caminho proprio. */
const el = (tag, props = {}, ...kids) => {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "dataset") Object.assign(node.dataset, value);
    else if (key === "style") Object.assign(node.style, value);
    else node[key] = value;
  }
  for (const k of kids) node.append(k);
  return node;
};

const state = {
  models: [],
  config: null,
  targets: ["a", "b"],
  history: { a: [], b: [] },
  streaming: false,
  sessionId: `s${Date.now()}`,
  bodies: {},
};

const DEFAULTS = { temperature: 0.7, top_p: 0.8, top_k: 20, num_ctx: 8192 };

/* ─── Banners ────────────────────────────────────────────────── */

function showBanner(message, kind = "error") {
  const box = $("#banners");
  const existing = [...box.children].find((c) => c.textContent === message);
  if (existing) return;
  box.append(el("p", { className: "banner", textContent: message, dataset: { kind } }));
}

function clearBanners(kind) {
  for (const child of [...$("#banners").children]) {
    if (!kind || child.dataset.kind === kind) child.remove();
  }
}

/* ─── Colunas ────────────────────────────────────────────────── */

function activeModels() {
  return state.targets
    .map((key) => state.models.find((m) => m.key === key))
    .filter(Boolean);
}

function renderColumns() {
  const columns = $("#columns");
  columns.replaceChildren();
  const models = activeModels();
  columns.style.setProperty("--columns", String(Math.max(models.length, 1)));

  for (const model of models) {
    const thread = el("div", { className: "thread", id: `thread-${model.key}` });
    thread.append(
      el("p", { className: "empty", textContent: "Sem mensagens ainda." })
    );

    columns.append(
      el(
        "div",
        { className: "column", dataset: { model: model.key } },
        el(
          "div",
          { className: "column-head" },
          model.label,
          el("code", { textContent: model.ollama_name })
        ),
        thread
      )
    );
  }
  replayHistory();
}

function threadFor(key) {
  return document.getElementById(`thread-${key}`);
}

function appendTurn(key, role, text) {
  const thread = threadFor(key);
  if (!thread) return null;
  thread.querySelector(".empty")?.remove();

  const body = el("p", { className: "turn-body", textContent: text });
  const turn = el(
    "div",
    { className: "turn", dataset: { role } },
    el("span", { className: "turn-role", textContent: role === "user" ? "voce" : "modelo" }),
    body
  );
  thread.append(turn);
  thread.scrollTop = thread.scrollHeight;
  return { turn, body };
}

function replayHistory() {
  for (const model of activeModels()) {
    for (const msg of state.history[model.key] ?? []) {
      appendTurn(model.key, msg.role, msg.content);
    }
  }
}

/* ─── Eventos do stream ──────────────────────────────────────── */

function handleEvent(ev) {
  const thread = threadFor(ev.model);
  if (!thread) return;

  switch (ev.type) {
    case "token": {
      const slot = state.bodies[ev.model];
      if (!slot) return;
      slot.text += ev.text;
      slot.body.textContent = slot.text;
      slot.body.append(el("span", { className: "cursor" }));
      thread.scrollTop = thread.scrollHeight;
      break;
    }

    case "tool_call": {
      const box = el(
        "div",
        { className: "trace" },
        el("div", { className: "trace-head", textContent: `→ chamou ${ev.tool}` }),
        el("pre", { textContent: JSON.stringify(ev.arguments, null, 2) })
      );
      thread.append(box);
      thread.scrollTop = thread.scrollHeight;
      break;
    }

    case "tool_result": {
      const isError = Boolean(ev.result && ev.result.error);
      const box = el(
        "div",
        { className: "trace", dataset: { error: String(isError) } },
        el("div", {
          className: "trace-head",
          textContent: isError ? `✕ ${ev.tool} — ${ev.result.error}` : `← ${ev.tool} respondeu`,
        }),
        el("pre", { textContent: JSON.stringify(ev.result, null, 2) })
      );
      thread.append(box);
      thread.scrollTop = thread.scrollHeight;
      break;
    }

    case "done": {
      const slot = state.bodies[ev.model];
      if (slot) {
        slot.body.querySelector(".cursor")?.remove();
        slot.turn.append(renderMetrics(ev.timings));
        state.history[ev.model].push({ role: "assistant", content: slot.text });
      }
      break;
    }

    case "error": {
      thread.append(el("p", { className: "turn-error", textContent: ev.message }));
      thread.scrollTop = thread.scrollHeight;
      break;
    }
  }
}

function renderMetrics(t) {
  const box = el("div", { className: "metrics" });
  const add = (label, value) =>
    box.append(el("span", {}, `${label} `, el("b", { textContent: value })));

  add("tok/s", String(t.tokens_per_second));
  add("1º token", `${Math.round(t.ttft_ms)} ms`);
  add("tokens", String(t.tokens_generated));
  add("total", `${(t.total_ms / 1000).toFixed(1)} s`);
  return box;
}

/* ─── Envio ──────────────────────────────────────────────────── */

async function send(message, history) {
  if (state.streaming || !message.trim()) return;

  const models = activeModels();
  if (models.length === 0) {
    showBanner("Nenhum modelo selecionado.");
    return;
  }

  state.streaming = true;
  $("#btn-send").disabled = true;
  clearBanners("error");

  // Uma seed so, enviada aos dois: torna a comparacao reproduzivel.
  const seed = Math.floor(Math.random() * 2 ** 31);

  state.bodies = {};
  for (const model of models) {
    if (history) {
      state.history[model.key] = history.map((m) => ({ ...m }));
      const thread = threadFor(model.key);
      thread.replaceChildren();
      replayHistoryFor(model.key);
    }
    appendTurn(model.key, "user", message);
    state.history[model.key].push({ role: "user", content: message });

    const slot = appendTurn(model.key, "assistant", "");
    state.bodies[model.key] = { ...slot, text: "" };
  }

  try {
    const resp = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message,
        targets: state.targets,
        history: (history ?? state.history[models[0].key].slice(0, -1)).map((m) => ({
          role: m.role,
          content: m.content,
        })),
        seed,
        session_id: state.sessionId,
      }),
    });

    if (!resp.ok) {
      const detail = await resp.json().catch(() => ({ detail: resp.statusText }));
      showBanner(detail.detail ?? "Falha na requisicao.");
      return;
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const frames = buffer.split("\n\n");
      buffer = frames.pop() ?? "";

      for (const frame of frames) {
        if (!frame.startsWith("data: ")) continue;
        try {
          handleEvent(JSON.parse(frame.slice(6)));
        } catch {
          /* frame corrompido: ignora, nao derruba a sessao */
        }
      }
    }
  } catch (err) {
    showBanner(`Conexao interrompida: ${err.message}`);
  } finally {
    for (const slot of Object.values(state.bodies)) {
      slot.body.querySelector(".cursor")?.remove();
    }
    state.streaming = false;
    $("#btn-send").disabled = false;
    $("#input").focus();
  }
}

function replayHistoryFor(key) {
  for (const msg of state.history[key]) appendTurn(key, msg.role, msg.content);
}

/* ─── Config ─────────────────────────────────────────────────── */

function renderConfig() {
  const c = state.config;
  const readout = $("#config-readout");
  readout.replaceChildren();

  const pairs = [
    ["temp", c.temperature],
    ["top_p", c.top_p],
    ["top_k", c.top_k],
    ["ctx", c.num_ctx],
  ];
  for (const [label, value] of pairs) {
    readout.append(el("span", {}, `${label} `, el("b", { textContent: String(value) })));
  }

  const drifted = Object.entries(DEFAULTS).filter(([k, v]) => c[k] !== v);
  if (drifted.length > 0) {
    readout.append(
      el("span", {
        className: "parity-flag",
        textContent: `alterado: ${drifted.map(([k]) => k).join(", ")}`,
        title: "Parametros fora do padrao — aplicados igualmente aos dois modelos",
      })
    );
  }

  $("#orq-system").value = c.system_prompt;
  for (const key of ["temperature", "top_p", "top_k", "num_ctx"]) {
    $(`#orq-${key}`).value = c[key];
  }

  const kvGiB = ((c.num_ctx * 147456) / 1024 ** 3).toFixed(2);
  $("#ctx-note").textContent =
    `Com num_ctx = ${c.num_ctx}, o KV cache ocupa cerca de ${kvGiB} GiB por modelo ` +
    `(144 KiB por token). No modo Ambos, dobre esse valor e some ~5 GiB de pesos.`;
}

/* ─── Tools ──────────────────────────────────────────────────── */

async function loadTools() {
  const tools = await (await fetch("/api/tools")).json();
  const list = $("#tool-list");
  list.replaceChildren();

  for (const tool of tools) {
    const toggle = el("input", { type: "checkbox", checked: tool.enabled });
    toggle.addEventListener("change", async () => {
      await fetch(`/api/tools/${encodeURIComponent(tool.name)}/toggle`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ enabled: toggle.checked }),
      });
    });

    const remove = el("button", {
      className: "btn",
      type: "button",
      textContent: "Excluir",
    });
    remove.dataset.variant = "danger";
    remove.addEventListener("click", async () => {
      await fetch(`/api/tools/${encodeURIComponent(tool.name)}`, { method: "DELETE" });
      loadTools();
    });

    list.append(
      el(
        "div",
        { className: "tool" },
        el(
          "div",
          { className: "tool-head" },
          el("h3", { textContent: tool.name }),
          el("p", { textContent: tool.description }),
          el("label", { className: "switch" }, toggle, "ativa"),
          remove
        ),
        el(
          "div",
          { className: "tool-grid" },
          el(
            "label",
            {},
            "parameters",
            el("textarea", {
              rows: 4,
              readOnly: true,
              value: JSON.stringify(tool.parameters, null, 2),
            })
          ),
          el(
            "label",
            {},
            "mock_result",
            el("textarea", {
              rows: 4,
              readOnly: true,
              value: JSON.stringify(tool.mock_result, null, 2),
            })
          )
        )
      )
    );
  }
}

/* ─── Cenarios ───────────────────────────────────────────────── */

async function loadScenarios() {
  const scenarios = await (await fetch("/api/scenarios")).json();
  const box = $("#scenarios");
  box.replaceChildren();

  for (const s of scenarios) {
    const btn = el("button", { type: "button", textContent: s.title, title: s.message });
    btn.addEventListener("click", () => {
      $("#input").value = s.message;
      send(s.message, s.history);
    });
    box.append(btn);
  }
}

/* ─── Saude / aceleracao ─────────────────────────────────────── */

async function checkAcceleration() {
  try {
    const health = await (await fetch("/api/health")).json();
    if (health.warning) showBanner(health.warning, "warning");
  } catch {
    /* silencioso: o bootstrap ja reporta o Ollama offline */
  }
}

/* ─── Abas e controles ───────────────────────────────────────── */

function wireTabs() {
  for (const btn of document.querySelectorAll("#tabs button")) {
    btn.addEventListener("click", () => {
      for (const other of document.querySelectorAll("#tabs button")) {
        other.setAttribute("aria-selected", String(other === btn));
      }
      for (const panel of document.querySelectorAll(".panel")) {
        panel.dataset.active = String(panel.id === `panel-${btn.dataset.tab}`);
      }
      if (btn.dataset.tab === "tools") loadTools();
    });
  }
}

function wireTargets() {
  for (const btn of document.querySelectorAll("#target-toggle button")) {
    btn.addEventListener("click", () => {
      const target = btn.dataset.target;
      state.targets = target === "both" ? ["a", "b"] : [target];
      for (const other of document.querySelectorAll("#target-toggle button")) {
        other.setAttribute("aria-pressed", String(other === btn));
      }
      renderColumns();
    });
  }
}

function wireComposer() {
  $("#composer").addEventListener("submit", (e) => {
    e.preventDefault();
    const value = $("#input").value;
    $("#input").value = "";
    send(value, null);
  });

  $("#input").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      $("#composer").requestSubmit();
    }
  });

  $("#btn-clear").addEventListener("click", () => {
    state.history = { a: [], b: [] };
    state.sessionId = `s${Date.now()}`;
    clearBanners("error");
    renderColumns();
  });
}

function wireOrq() {
  $("#btn-apply-orq").addEventListener("click", async () => {
    const payload = {
      system_prompt: $("#orq-system").value,
      temperature: Number($("#orq-temperature").value),
      top_p: Number($("#orq-top_p").value),
      top_k: Number($("#orq-top_k").value),
      num_ctx: Number($("#orq-num_ctx").value),
    };

    const resp = await fetch("/api/config", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    const status = $("#orq-status");
    if (!resp.ok) {
      status.textContent = "Valor invalido — nada foi alterado.";
      status.style.color = "var(--color-danger)";
      return;
    }
    state.config = await resp.json();
    renderConfig();
    status.textContent = "Aplicado aos dois modelos.";
    status.style.color = "var(--color-ok)";
    setTimeout(() => (status.textContent = ""), 3000);
  });

  $("#btn-reset-orq").addEventListener("click", async () => {
    state.config = await (await fetch("/api/config")).json();
    renderConfig();
  });
}

function wireToolCreation() {
  $("#btn-add-tool").addEventListener("click", async () => {
    const status = $("#tool-status");
    const name = $("#new-tool-name").value.trim();
    if (!name) {
      status.textContent = "Informe um nome.";
      status.style.color = "var(--color-danger)";
      return;
    }

    let parameters;
    let mock;
    try {
      parameters = JSON.parse($("#new-tool-params").value);
      mock = JSON.parse($("#new-tool-mock").value);
    } catch (err) {
      status.textContent = `JSON invalido: ${err.message}`;
      status.style.color = "var(--color-danger)";
      return;
    }

    await fetch(`/api/tools/${encodeURIComponent(name)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        description: $("#new-tool-desc").value,
        parameters,
        mock_result: mock,
      }),
    });

    $("#new-tool-name").value = "";
    $("#new-tool-desc").value = "";
    status.textContent = "Ferramenta adicionada.";
    status.style.color = "var(--color-ok)";
    loadTools();
  });
}

/* ─── Boot ───────────────────────────────────────────────────── */

async function boot() {
  wireTabs();
  wireTargets();
  wireComposer();
  wireOrq();
  wireToolCreation();

  try {
    state.models = await (await fetch("/api/models")).json();
    state.config = await (await fetch("/api/config")).json();
  } catch (err) {
    showBanner(`Nao consegui falar com o servidor: ${err.message}`);
    return;
  }

  for (const model of state.models) state.history[model.key] ??= [];
  state.targets = state.models.length > 1 ? ["a", "b"] : state.models.map((m) => m.key);

  $("#brand-sub").textContent = state.models.map((m) => m.label).join(" · ");

  renderConfig();
  renderColumns();
  await Promise.all([loadScenarios(), loadTools(), checkAcceleration()]);
}

boot();
