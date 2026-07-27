import { Link } from "react-router-dom";

export function NotFoundPage() {
  return (
    <main className="not-found">
      <p className="eyebrow">Erro 404</p>
      <h1>Página não encontrada</h1>
      <p>O endereço pode ter mudado ou ainda não faz parte desta etapa.</p>
      <Link className="button button--primary" to="/app">
        Voltar para a Home
      </Link>
    </main>
  );
}
