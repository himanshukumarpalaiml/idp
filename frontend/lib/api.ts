import type {
  ChatMessage,
  ChatSession,
  DocumentItem,
  EvaluationReport,
  Role,
  UploadResult,
  User,
} from "./types";

const API = (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");
const TOKEN_KEY = "idp_token";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function responseErrorMessage(payload: unknown, response: Response): string {
  if (payload && typeof payload === "object" && "detail" in payload) {
    const detail = payload.detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      const messages = detail
        .map((issue) => {
          if (!issue || typeof issue !== "object") return null;
          const entry = issue as { loc?: unknown; msg?: unknown };
          if (typeof entry.msg !== "string") return null;
          const location = Array.isArray(entry.loc)
            ? entry.loc.filter((part): part is string | number => typeof part === "string" || typeof part === "number")
            : [];
          const field = location.filter((part) => part !== "body").join(".");
          return field ? `${field}: ${entry.msg}` : entry.msg;
        })
        .filter((message): message is string => message !== null);
      if (messages.length) return messages.join("; ");
    }
  }
  return `Request failed (${response.status}${response.statusText ? ` ${response.statusText}` : ""})`;
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string) {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY);
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API}${path}`, { ...options, headers });
  if (response.status === 204) return undefined as T;

  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(response.status, responseErrorMessage(payload, response));
  }
  return payload as T;
}

export function register(input: { name: string; email: string; password: string; role: Role }) {
  return request<User>("/api/v1/auth/register", { method: "POST", body: JSON.stringify(input) });
}

export async function login(email: string, password: string) {
  const result = await request<{ access_token: string; user: User }>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  setToken(result.access_token);
  return result.user;
}

export function currentUser() {
  return request<User>("/api/v1/auth/me");
}

export function listDocuments() {
  return request<DocumentItem[]>("/api/v1/documents");
}

export function uploadDocument(file: File) {
  const body = new FormData();
  body.append("file", file);
  return request<UploadResult>("/api/v1/documents/upload", { method: "POST", body });
}

export function deleteDocument(id: number) {
  return request<{ id: number; detail: string }>(`/api/v1/documents/${id}`, { method: "DELETE" });
}

export function retryDocument(id: number) {
  return request<UploadResult>(`/api/v1/documents/${id}/retry`, { method: "POST" });
}

export function retryVectorIndex(id: number) {
  return request<DocumentItem>(`/api/v1/documents/${id}/index/retry`, { method: "POST" });
}

export function listChatSessions(documentId: number) {
  return request<ChatSession[]>(`/api/v1/chat/sessions?document_id=${documentId}`);
}

export function createChatSession(documentId: number) {
  return request<ChatSession>("/api/v1/chat/sessions", {
    method: "POST",
    body: JSON.stringify({ document_id: documentId }),
  });
}

export function listChatMessages(sessionId: number) {
  return request<ChatMessage[]>(`/api/v1/chat/sessions/${sessionId}/messages`);
}

export function getBlueprintPilotReport() {
  return request<EvaluationReport>("/api/v1/evaluation/blueprint-pilot");
}

export function askChatQuestion(sessionId: number, question: string) {
  return request<ChatMessage>(`/api/v1/chat/sessions/${sessionId}/messages`, {
    method: "POST",
    body: JSON.stringify({ question }),
  });
}
