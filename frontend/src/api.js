// Calls to the Azure Functions API. Every request carries the Entra access token.
import { getToken } from "./auth.js";

const base = window.APP_CONFIG.apiBase.replace(/\/$/, "");

export class ApiError extends Error {
  constructor(status, body) {
    super(body?.error || `Request failed (${status})`);
    this.status = status;
    this.fields = body?.fields || {};
  }
}

async function request(method, path, { json, file } = {}) {
  const headers = { Authorization: `Bearer ${await getToken()}` };
  let body;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(json);
  } else if (file) {
    headers["Content-Type"] = "application/pdf";
    headers["X-File-Name"] = encodeURIComponent(file.name);
    body = file;
  }
  const res = await fetch(`${base}${path}`, { method, headers, body });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, data);
  return data;
}

export const listApplications = () => request("GET", "/applications");
export const getApplication = (id) => request("GET", `/applications/${id}`);
export const createApplication = (data) => request("POST", "/applications", { json: data });
export const updateApplication = (id, data) => request("PUT", `/applications/${id}`, { json: data });
export const deleteApplication = (id) => request("DELETE", `/applications/${id}`);
export const uploadCv = (id, file) => request("POST", `/applications/${id}/cv`, { file });
export const getCvLink = (id) => request("GET", `/applications/${id}/cv/link`);
