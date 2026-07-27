import { ShieldX } from "lucide-react";
import { Link } from "react-router-dom";

export function AccessDeniedPage() {
  return (
    <div className="workspace-page workspace-page--center">
      <span className="access-icon">
        <ShieldX />
      </span>
      <p className="eyebrow">Acesso restrito</p>
      <h1>Esta área é do proprietário</h1>
      <p>
        Operadores podem consultar canais e acompanhar as áreas liberadas, mas
        a gestão da equipe exige o papel de Proprietário.
      </p>
      <Link className="button button--primary" to="/app">
        Voltar para a Home
      </Link>
    </div>
  );
}
