import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";

import { PageLoader } from "../components/Feedback";
import { useAuth } from "./AuthContext";

export function RequireAuth({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  const location = useLocation();

  if (status === "loading") return <PageLoader label="Validando sua sessão" />;
  if (status === "anonymous") {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  return children;
}

export function PublicOnly({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  if (status === "loading") return <PageLoader label="Carregando" />;
  if (status === "authenticated") return <Navigate to="/app" replace />;
  return children;
}

export function RequireOwner({ children }: { children: ReactNode }) {
  const { status, user } = useAuth();
  if (status === "loading") return <PageLoader label="Validando permissão" />;
  if (status !== "authenticated") return <Navigate to="/login" replace />;
  if (user?.role !== "owner") return <Navigate to="/app/acesso-negado" replace />;
  return children;
}
