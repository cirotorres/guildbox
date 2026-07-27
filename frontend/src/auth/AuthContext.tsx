import {
  createContext,
  type ReactNode,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import { authApi } from "../api/auth";
import type { User } from "../api/types";
import { clearAccessToken, getAccessToken, saveAccessToken } from "./session";

type AuthStatus = "loading" | "authenticated" | "anonymous";

interface AuthContextValue {
  status: AuthStatus;
  user: User | null;
  login: (email: string, password: string) => Promise<void>;
  signup: (data: {
    company_name: string;
    owner_name: string;
    email: string;
    password: string;
  }) => Promise<void>;
  acceptInvitation: (data: {
    token: string;
    name: string;
    password: string;
  }) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    const becomeAnonymous = () => {
      clearAccessToken();
      setUser(null);
      setStatus("anonymous");
    };

    window.addEventListener("guildbox:unauthorized", becomeAnonymous);
    if (!getAccessToken()) {
      becomeAnonymous();
    } else {
      authApi
        .me()
        .then((currentUser) => {
          setUser(currentUser);
          setStatus("authenticated");
        })
        .catch(becomeAnonymous);
    }

    return () =>
      window.removeEventListener("guildbox:unauthorized", becomeAnonymous);
  }, []);

  async function completeAuthentication(token: string, knownUser?: User) {
    saveAccessToken(token);
    try {
      const currentUser = knownUser ?? (await authApi.me());
      setUser(currentUser);
      setStatus("authenticated");
    } catch (error) {
      clearAccessToken();
      throw error;
    }
  }

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      user,
      async login(email, password) {
        const result = await authApi.login(email, password);
        await completeAuthentication(result.access_token);
      },
      async signup(data) {
        const result = await authApi.signup(data);
        await completeAuthentication(result.access_token, result.user);
      },
      async acceptInvitation(data) {
        const result = await authApi.acceptInvitation(data);
        await completeAuthentication(result.access_token, result.user);
      },
      logout() {
        clearAccessToken();
        setUser(null);
        setStatus("anonymous");
      },
    }),
    [status, user],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

// O hook e o provider compartilham este contexto por desenho.
// eslint-disable-next-line react-refresh/only-export-components
export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth deve ser usado dentro de AuthProvider.");
  return context;
}
