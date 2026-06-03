export interface AuthUser {
  sub: string;
  email?: string;
  name?: string;
  picture?: string;
}

export async function fetchAuthUser(): Promise<{
  user: AuthUser | null;
  configured: boolean;
}> {
  try {
    const res = await fetch("/api/auth/me", { credentials: "include" });
    if (!res.ok) return { user: null, configured: false };
    return await res.json();
  } catch {
    return { user: null, configured: false };
  }
}

export function googleLoginUrl(): string {
  return "/api/auth/google/login";
}

export async function logout(): Promise<void> {
  await fetch("/api/auth/logout", { method: "POST", credentials: "include" });
}
