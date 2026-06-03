import { useCallback, useEffect, useState } from "react";
import { fetchAuthUser, googleLoginUrl, logout, type AuthUser } from "../auth";

export function GoogleAuth() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [configured, setConfigured] = useState(true);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    const data = await fetchAuthUser();
    setUser(data.user);
    setConfigured(data.configured);
    setLoading(false);
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const onLogout = async () => {
    await logout();
    setUser(null);
  };

  if (loading) {
    return <span className="auth-placeholder" />;
  }

  if (user) {
    return (
      <div className="auth-user">
        {user.picture ? (
          <img src={user.picture} alt="" className="auth-avatar" referrerPolicy="no-referrer" />
        ) : (
          <span className="auth-avatar-fallback">{(user.name || user.email || "?")[0]}</span>
        )}
        <span className="auth-name">{user.name || user.email}</span>
        <button type="button" className="auth-logout" onClick={onLogout}>
          退出
        </button>
      </div>
    );
  }

  if (!configured) {
    return (
      <span className="auth-hint" title="在 .env 配置 GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET">
        登录未配置
      </span>
    );
  }

  return (
    <a href={googleLoginUrl()} className="btn-login btn-google">
      <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden>
        <path
          fill="#FFC107"
          d="M43.611 20.083H42V20H24v8h11.303C33.654 32.657 29.183 36 24 36c-6.627 0-12-5.373-12-12s5.373-12 12-12c3.059 0 5.842 1.154 7.961 3.039l5.657-5.657C33.64 6.053 28.991 4 24 4 12.955 4 4 12.955 4 24s8.955 20 20 20 20-8.955 20-20c0-1.341-.138-2.651-.389-3.919z"
        />
        <path
          fill="#FF3D00"
          d="M6.306 14.691l6.571 4.819C14.655 16.108 18.961 12 24 12c3.059 0 5.842 1.154 7.961 3.039l5.657-5.657C33.64 6.053 28.991 4 24 4 16.318 4 9.656 8.337 6.306 14.691z"
        />
        <path
          fill="#4CAF50"
          d="M24 44c5.166 0 9.86-1.977 13.409-5.192l-6.19-5.238C29.211 35.091 26.715 36 24 36c-5.183 0-9.654-3.343-11.303-8.001l-6.571 4.819C9.656 39.663 16.318 44 24 44z"
        />
        <path
          fill="#1976D2"
          d="M43.611 20.083H42V20H24v8h11.303c1.149-3.657 1.149-7.919 0-11.303C33.654 16.108 29.183 12 24 12c-3.059 0-5.842 1.154-7.961 3.039l-5.657-5.657C33.64 6.053 28.991 4 24 4 12.955 4 4 12.955 4 24s8.955 20 20 20 20-8.955 20-20c0-1.341-.138-2.651-.389-3.919z"
        />
      </svg>
      Google 登录
    </a>
  );
}
