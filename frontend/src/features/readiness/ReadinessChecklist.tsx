import { AlertCircle, CheckCircle2, Circle } from "lucide-react";
import { Link } from "react-router-dom";

import type { Readiness, ReadinessStepStatus } from "../../api/types";

const statusIcon: Record<ReadinessStepStatus, React.ReactNode> = {
  done: <CheckCircle2 aria-label="Concluído" size={18} />,
  attention: <AlertCircle aria-label="Atenção" size={18} />,
  pending: <Circle aria-label="Pendente" size={18} />,
};

/** "Primeiros passos" da operação; compacto quando já está pronta. */
export function ReadinessChecklist({ readiness }: { readiness: Readiness }) {
  if (readiness.level === "ready") {
    return (
      <p className="readiness-compact">
        <CheckCircle2 size={16} /> Operação pronta · {readiness.score}%{" "}
        <Link to="/app/conhecimento">Rever</Link>
      </p>
    );
  }
  return (
    <section className="panel readiness-checklist" aria-labelledby="readiness-title">
      <header className="section-heading">
        <div>
          <h2 id="readiness-title">Primeiros passos</h2>
          <p>Siga a ordem abaixo para colocar o atendimento no ar.</p>
        </div>
        <strong>{readiness.score}%</strong>
      </header>
      <ol>
        {readiness.steps.map((step) => {
          const isNext = step.code === readiness.next_step_code;
          return (
            <li
              aria-current={isNext ? "step" : undefined}
              className={`readiness-step readiness-step--${step.status}${
                isNext ? " readiness-step--next" : ""
              }`}
              key={step.code}
            >
              <span>{statusIcon[step.status]}</span>
              <div>
                {isNext && <small>Próximo passo</small>}
                <strong>{step.title}</strong>
                <p>{step.detail}</p>
              </div>
              {step.href && step.status !== "done" && (
                <Link
                  className={`button ${isNext ? "button--primary" : "button--secondary"}`}
                  to={step.href}
                >
                  {step.title}
                </Link>
              )}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
