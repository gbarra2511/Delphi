import { json, asPost, asPut } from "../../shared/lib/http";

export type Tool = {
  name: string;
  description: string;
  parameters: Record<string, unknown>;
  mock_result: Record<string, unknown>;
  enabled: boolean;
};

export const toolsApi = {
  list: () => json<Tool[]>("/api/tools?include_inactive=true"),

  toggle: (name: string, enabled: boolean) =>
    json(`/api/tools/${encodeURIComponent(name)}/toggle`, asPost({ enabled })),

  upsert: (
    name: string,
    body: { description: string; parameters: unknown; mock_result: unknown }
  ) => json(`/api/tools/${encodeURIComponent(name)}`, asPut(body)),

  remove: (name: string) =>
    json(`/api/tools/${encodeURIComponent(name)}`, { method: "DELETE" }),
};
