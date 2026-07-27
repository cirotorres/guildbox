import { Outlet } from "react-router-dom";

import { Brand } from "../components/Brand";

export function AuthLayout() {
  return (
    <main className="auth-layout">
      <section className="auth-presentation">
        <Brand />
        <div>
          <p className="eyebrow">Atendimento inteligente</p>
          <h1>Seus funcionários virtuais, em um só lugar.</h1>
          <p>
            Configure conhecimento, acompanhe conversas e assuma o atendimento
            quando sua equipe precisar.
          </p>
        </div>
        <p className="auth-presentation__foot">GuildBox · MVP em validação</p>
      </section>
      <section className="auth-content">
        <div className="auth-mobile-brand">
          <Brand />
        </div>
        <Outlet />
      </section>
    </main>
  );
}
