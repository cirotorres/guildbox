import {
  Bot,
  BookOpen,
  CalendarDays,
  ChevronDown,
  ClipboardCheck,
  Home,
  LogOut,
  ListChecks,
  Menu,
  MessageCircle,
  RadioTower,
  Settings,
  Users,
  X,
} from "lucide-react";
import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { Brand } from "../components/Brand";

const navigationItems = [
  { label: "Canais", icon: RadioTower, to: "/app/canais" },
  { label: "Funcionários Virtuais", icon: Bot, to: "/app/funcionarios" },
  { label: "Aprovações", icon: ClipboardCheck, to: "/app/aprovacoes" },
  { label: "Conhecimento", icon: BookOpen, to: "/app/conhecimento" },
  { label: "Conversas", icon: MessageCircle, to: "/app/conversas" },
  { label: "Agendamentos", icon: CalendarDays, to: "/app/agendamentos" },
  { label: "Operação", icon: ListChecks, to: "/app/operacao/outbox" },
  { label: "Equipe", icon: Users, to: "/app/equipe", ownerOnly: true },
  { label: "Configurações", icon: Settings, to: "/app/configuracoes" },
];

function initials(name: string): string {
  return name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0])
    .join("")
    .toUpperCase();
}

export function AppShell() {
  const { user, logout } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);

  return (
    <div className="app-shell">
      <button
        className="mobile-menu-button"
        type="button"
        aria-label={menuOpen ? "Fechar menu" : "Abrir menu"}
        aria-expanded={menuOpen}
        onClick={() => setMenuOpen((open) => !open)}
      >
        {menuOpen ? <X /> : <Menu />}
      </button>
      {menuOpen && (
        <button
          type="button"
          className="sidebar-backdrop"
          aria-label="Fechar menu"
          onClick={() => setMenuOpen(false)}
        />
      )}
      <aside className={`sidebar${menuOpen ? " sidebar--open" : ""}`}>
        <div className="sidebar__brand">
          <Brand />
        </div>
        <nav aria-label="Navegação principal">
          <NavLink end to="/app" onClick={() => setMenuOpen(false)}>
            <Home size={20} />
            Home
          </NavLink>
          {navigationItems.map(({ label, icon: Icon, to, ownerOnly }) => {
            if (ownerOnly && user?.role !== "owner") return null;
            return to ? (
              <NavLink to={to} key={label} onClick={() => setMenuOpen(false)}>
                <Icon size={20} />
                {label}
              </NavLink>
            ) : (
              <span
                className="nav-disabled"
                title="Disponível na próxima etapa"
                key={label}
              >
                <Icon size={20} />
                <span>{label}</span>
                <small>em breve</small>
              </span>
            );
          })}
        </nav>
        <div className="sidebar__user">
          <span className="avatar">{user ? initials(user.name) : "GB"}</span>
          <span>
            <strong>{user?.name}</strong>
            <small>{user?.role === "owner" ? "Proprietário" : "Operador"}</small>
          </span>
          <ChevronDown size={16} />
        </div>
        <button className="logout-button" type="button" onClick={logout}>
          <LogOut size={18} />
          Sair
        </button>
      </aside>
      <main className="app-content">
        <Outlet />
      </main>
    </div>
  );
}
