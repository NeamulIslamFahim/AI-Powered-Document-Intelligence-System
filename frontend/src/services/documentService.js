import { api } from "./api";

export const documentService = {
  list: (params = {}) => {
    const query = new URLSearchParams(params);
    return api(`/documents?${query}`);
  },
  get: (id) => api(`/documents/${encodeURIComponent(id)}`),
  delete: (id) => api(`/documents/${encodeURIComponent(id)}`, { method: "DELETE" }),
  dashboard: () => api("/dashboard"),
  jobs: () => api("/jobs"),
};
