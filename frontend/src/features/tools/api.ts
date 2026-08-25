import { json, asJson } from "../../shared/lib/http";

export type Tool = {
  name: string;
  description: string;
  parameters: Record<string, unknown>;
  mock_result: Record<string, unknown>;
  enabled: boolean;
};

export const toolsApi = {
  list: () => json<Tool[]>("/api/tools"),

  toggle: (name: string, enabled: boolean) =>
    json(`/api/tools/${encodeURIComponent(name)}/toggle`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled }),
    }),

  upsert: (
    name: string,
    body: { description: string; parameters: unknown; mock_result: unknown }
  ) => json(`/api/tools/${encodeURIComponent(name)}`, asJson(body)),

  remove: (name: string) =>
    json(`/api/tools/${encodeURIComponent(name)}`, { method: "DELETE" }),
};
