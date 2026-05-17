import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/** Browser: same-origin `/api/*` so Next.js rewrites proxy to the Flask app (avoids localhost vs 127.0.0.1 cross-origin issues). */
export const API_URL =
  typeof window !== "undefined"
    ? (process.env.NEXT_PUBLIC_API_URL ?? "")
    : (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:4444");
/** Match the page hostname (127.0.0.1 vs localhost) so Socket.IO and CORS line up with the dev server URL you use. */
export const WS_URL =
  typeof window !== "undefined"
    ? (process.env.NEXT_PUBLIC_WS_URL ||
        `${window.location.protocol}//${window.location.hostname}:4444`)
    : (process.env.NEXT_PUBLIC_WS_URL || "http://127.0.0.1:4444");

export async function apiFetch<T = unknown>(
  path: string,
  options?: RequestInit
): Promise<{ status: string; message: string; data: T }> {
  try {
    const authHeaders: Record<string, string> = { "Content-Type": "application/json" };
    if (typeof window !== "undefined") {
      const token = localStorage.getItem("TelCortex_token");
      if (token) authHeaders["Authorization"] = `Bearer ${token}`;

      // Append operator_id to every request when a specific operator is selected
      const operatorId = localStorage.getItem("TelCortex_operator");
      if (operatorId && operatorId !== "default") {
        const sep = path.includes("?") ? "&" : "?";
        path = `${path}${sep}operator_id=${encodeURIComponent(operatorId)}`;
      }
    }

    const res = await fetch(`${API_URL}${path}`, {
      headers: { ...authHeaders, ...options?.headers },
      ...options,
    });

    if (res.status === 401 && typeof window !== "undefined") {
      const isLoginPage = window.location.pathname === "/login";
      if (!isLoginPage) {
        localStorage.removeItem("TelCortex_token");
        localStorage.removeItem("TelCortex_user");
        window.location.href = "/login";
        throw new Error("Session expired — please login again");
      }
    }

    if (!res.ok) {
      const err = await res.json().catch(() => ({ message: "Request failed" }));
      if (res.status >= 500) {
        throw new Error("Server error — please try again");
      }
      throw new Error(err.message || `HTTP ${res.status}`);
    }
    return res.json();
  } catch (err) {
    if (err instanceof TypeError && err.message === "Failed to fetch") {
      throw new Error("Cannot connect to backend — is the server running?");
    }
    throw err;
  }
}

export function formatDuration(seconds: number): string {
  if (seconds < 60) return `${seconds}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  return `${h}h ${m}m`;
}

export function formatRiskScore(score: number): { label: string; color: string } {
  if (score >= 75) return { label: "Critical", color: "text-red-400" };
  if (score >= 50) return { label: "High", color: "text-orange-400" };
  if (score >= 25) return { label: "Medium", color: "text-yellow-400" };
  return { label: "Low", color: "text-green-400" };
}

export function severityColor(severity: string): string {
  switch (severity) {
    case "critical": return "text-red-400 bg-red-500/10 border-red-500/30";
    case "high": return "text-orange-400 bg-orange-500/10 border-orange-500/30";
    case "medium": return "text-yellow-400 bg-yellow-500/10 border-yellow-500/30";
    case "low": return "text-green-400 bg-green-500/10 border-green-500/30";
    default: return "text-muted-foreground bg-muted";
  }
}
