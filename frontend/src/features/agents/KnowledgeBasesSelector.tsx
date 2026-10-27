import { BookOpen } from "lucide-react";

import type { KnowledgeBase } from "../../api/types";
import { StatusBadge } from "../../components/PageElements";

export function KnowledgeBasesSelector({
  bases,
  selectedIds,
  disabled,
  onToggle,
  onCreatePrimary,
}: {
  bases: KnowledgeBase[];
  selectedIds: string[];
  disabled: boolean;
  onToggle: (baseId: string) => void;
  onCreatePrimary?: () => void;
}) {
  // A Base principal não pode ser desmarcada quando é a única Base.
  const lockedId = bases.length === 1 && bases[0].is_primary ? bases[0].id : null;
  return (
    <section className="form-section">
      <div className="form-section__heading">
        <span>
          <BookOpen size={18} />
        </span>
        <div>
          <h2>Bases de Conhecimento</h2>
          <p>Selecione as fontes que poderão fundamentar as respostas.</p>
        </div>
      </div>
      {bases.length === 0 ? (
        <div className="knowledge-empty">
          <BookOpen />
          <div>
            <strong>Nenhuma Base ativa</strong>
            <p>
              A Base principal guarda o Perfil da Empresa e o conhecimento publicado pelo
              onboarding.
            </p>
            {onCreatePrimary && (
              <button
                className="button button--primary button--fit"
                disabled={disabled}
                type="button"
                onClick={onCreatePrimary}
              >
                Criar Base principal
              </button>
            )}
          </div>
        </div>
      ) : (
        <div className="knowledge-selector">
          {bases.map((base) => (
            <label key={base.id}>
              <input
                type="checkbox"
                checked={selectedIds.includes(base.id)}
                disabled={disabled || base.id === lockedId}
                onChange={() => onToggle(base.id)}
              />
              <span>
                <strong>{base.name}</strong>
                <small>{base.description || "Sem descrição"}</small>
              </span>
              <StatusBadge tone="success">{base.is_primary ? "Principal" : "Ativa"}</StatusBadge>
            </label>
          ))}
        </div>
      )}
    </section>
  );
}
