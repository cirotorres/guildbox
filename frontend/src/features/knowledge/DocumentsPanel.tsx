import {
  Archive,
  Eye,
  FileSpreadsheet,
  LoaderCircle,
  RefreshCw,
  Search,
  Upload,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";

import { ApiError } from "../../api/client";
import { documentsApi } from "../../api/documents";
import type {
  DocumentPreview,
  KnowledgeDocument,
} from "../../api/types";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { Alert } from "../../components/Feedback";
import { EmptyPanel, PageSkeleton, StatusBadge } from "../../components/PageElements";

const documentStatus = {
  uploaded: ["Enviado", "neutral"],
  queued: ["Na fila", "warning"],
  processing: ["Processando", "warning"],
  ready: ["Processado", "success"],
  failed: ["Falhou", "warning"],
  archived: ["Arquivado", "neutral"],
} as const;

const indexStatus = {
  pending: "Não indexado",
  queued: "Indexação na fila",
  indexing: "Indexando",
  ready: "Indexado",
  failed: "Falha na indexação",
} as const;

function formatBytes(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function DocumentsPanel({
  baseId,
  isOwner,
  baseActive,
}: {
  baseId: string;
  isOwner: boolean;
  baseActive: boolean;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([]);
  const [showArchived, setShowArchived] = useState(false);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [workingId, setWorkingId] = useState("");
  const [archiveTarget, setArchiveTarget] = useState<KnowledgeDocument | null>(null);
  const [preview, setPreview] = useState<DocumentPreview | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const load = useCallback(async (quiet = false) => {
    if (!quiet) setLoading(true);
    try {
      setDocuments(await documentsApi.list(baseId, true));
    } catch (caught) {
      if (!quiet)
        setError(
          caught instanceof ApiError ? caught.message : "Falha ao carregar documentos.",
        );
    } finally {
      if (!quiet) setLoading(false);
    }
  }, [baseId]);

  useEffect(() => {
    void load();
  }, [load]);

  const hasRunningJobs = documents.some(
    (document) =>
      document.status === "queued" ||
      document.status === "processing" ||
      document.index_status === "queued" ||
      document.index_status === "indexing",
  );

  useEffect(() => {
    if (!hasRunningJobs) return;
    const timer = window.setInterval(() => void load(true), 3000);
    return () => window.clearInterval(timer);
  }, [hasRunningJobs, load]);

  const visibleDocuments = useMemo(
    () =>
      documents.filter(
        (document) => showArchived || document.status !== "archived",
      ),
    [documents, showArchived],
  );

  async function upload(event: FormEvent) {
    event.preventDefault();
    const file = inputRef.current?.files?.[0];
    if (!file) {
      setError("Selecione um arquivo CSV ou XLSX.");
      return;
    }
    const extension = file.name.split(".").pop()?.toLowerCase();
    if (!["csv", "xlsx"].includes(extension ?? "")) {
      setError("Formato inválido. Selecione CSV ou XLSX.");
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setError("O arquivo excede o limite técnico de 10 MB.");
      return;
    }
    setUploading(true);
    setError("");
    setSuccess("");
    try {
      const document = await documentsApi.upload(baseId, file);
      setDocuments((current) => [document, ...current]);
      if (inputRef.current) inputRef.current.value = "";
      setSuccess("Arquivo armazenado. Inicie o processamento quando estiver pronto.");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha no upload.");
    } finally {
      setUploading(false);
    }
  }

  async function operate(
    document: KnowledgeDocument,
    action: "process" | "index",
  ) {
    setWorkingId(document.id);
    setError("");
    setSuccess("");
    try {
      const updated =
        action === "process"
          ? await documentsApi.reprocess(document.id)
          : await documentsApi.index(document.id);
      setDocuments((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      setSuccess(
        action === "process"
          ? "Processamento enfileirado. O status será atualizado automaticamente."
          : "Indexação enfileirada. O embedding pode consumir recursos do Ollama.",
      );
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Não foi possível iniciar a tarefa.",
      );
      void load(true);
    } finally {
      setWorkingId("");
    }
  }

  async function archive() {
    if (!archiveTarget) return;
    setWorkingId(archiveTarget.id);
    setError("");
    try {
      const updated = await documentsApi.archive(archiveTarget.id);
      setDocuments((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      setArchiveTarget(null);
      setSuccess("Documento arquivado e removido das buscas.");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao arquivar.");
    } finally {
      setWorkingId("");
    }
  }

  async function openPreview(document: KnowledgeDocument) {
    setLoadingPreview(true);
    setError("");
    try {
      setPreview(await documentsApi.preview(document.id));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao abrir preview.");
    } finally {
      setLoadingPreview(false);
    }
  }

  return (
    <div className="documents-panel">
      {error && <Alert>{error}</Alert>}
      {success && <Alert tone="success">{success}</Alert>}
      {isOwner && (
        <>
          <form className="document-upload" onSubmit={upload}>
            <span>
              <Upload />
            </span>
            <div>
              <strong>Enviar CSV ou XLSX</strong>
              <p>Até 10 MB, 50 mil linhas e 20 planilhas por XLSX.</p>
            </div>
            <input
              ref={inputRef}
              aria-label="Arquivo CSV ou XLSX"
              type="file"
              accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              disabled={uploading || !baseActive}
              required
            />
            <button
              className="button button--primary"
              disabled={uploading || !baseActive}
            >
              {uploading ? "Enviando…" : "Enviar arquivo"}
            </button>
          </form>
          <Alert tone="info">
            Processamento e indexação exigem o worker e o Redis ativos. A
            indexação também usa o provedor de embeddings configurado no backend.
          </Alert>
        </>
      )}
      {!baseActive && (
        <Alert tone="info">
          Restaure a Base antes de enviar, processar ou indexar documentos.
        </Alert>
      )}
      <div className="document-toolbar">
        <label className="archive-filter">
          <input
            type="checkbox"
            checked={showArchived}
            onChange={(event) => setShowArchived(event.target.checked)}
          />
          Mostrar arquivados
        </label>
        <button type="button" onClick={() => void load()}>
          <RefreshCw size={15} /> Atualizar
        </button>
      </div>
      {loading ? (
        <PageSkeleton rows={4} />
      ) : visibleDocuments.length === 0 ? (
        <EmptyPanel
          icon={<FileSpreadsheet />}
          title="Nenhum documento"
          description="Envie uma planilha para processar, revisar o preview e indexar seu conteúdo."
        />
      ) : (
        <div className="document-list">
          {visibleDocuments.map((document) => {
            const [statusLabel, tone] = documentStatus[document.status];
            const running =
              document.status === "queued" ||
              document.status === "processing" ||
              document.index_status === "queued" ||
              document.index_status === "indexing";
            return (
              <article className="document-card" key={document.id}>
                <span className="document-icon">
                  {running ? <LoaderCircle className="spin" /> : <FileSpreadsheet />}
                </span>
                <div className="document-main">
                  <strong>{document.original_filename}</strong>
                  <p>
                    {document.file_extension.toUpperCase()} · {formatBytes(document.size_bytes)}
                    {" · "}processamento #{document.processing_attempts}
                  </p>
                  {(document.error_message || document.index_error_message) && (
                    <small className="document-error">
                      {document.error_message || document.index_error_message}
                    </small>
                  )}
                </div>
                <div className="document-statuses">
                  <StatusBadge tone={tone}>{statusLabel}</StatusBadge>
                  <small>{indexStatus[document.index_status]}</small>
                </div>
                <div className="document-actions">
                  {document.status === "ready" && (
                    <button
                      title="Abrir preview"
                      type="button"
                      disabled={loadingPreview}
                      onClick={() => void openPreview(document)}
                    >
                      <Eye size={16} /> Preview
                    </button>
                  )}
                  {isOwner && document.status !== "archived" && (
                    <>
                      {!running && (
                        <button
                          type="button"
                          disabled={!baseActive || workingId === document.id}
                          onClick={() => void operate(document, "process")}
                        >
                          <RefreshCw size={15} />
                          {document.status === "uploaded" ? "Processar" : "Reprocessar"}
                        </button>
                      )}
                      {document.status === "ready" &&
                        !["queued", "indexing"].includes(document.index_status) && (
                          <button
                            type="button"
                            disabled={!baseActive || workingId === document.id}
                            onClick={() => void operate(document, "index")}
                          >
                            <Search size={15} />
                            {document.index_status === "ready" ? "Reindexar" : "Indexar"}
                          </button>
                        )}
                      <button
                        className="danger"
                        type="button"
                        onClick={() => setArchiveTarget(document)}
                      >
                        <Archive size={15} /> Arquivar
                      </button>
                    </>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      )}

      {preview && (
        <PreviewDialog preview={preview} onClose={() => setPreview(null)} />
      )}
      <ConfirmDialog
        open={Boolean(archiveTarget)}
        title="Arquivar documento?"
        description="O arquivo deixará de participar das buscas. O backend atual não possui uma ação de restauração."
        confirmLabel="Arquivar documento"
        busy={Boolean(archiveTarget && workingId === archiveTarget.id)}
        onCancel={() => !workingId && setArchiveTarget(null)}
        onConfirm={() => void archive()}
      />
    </div>
  );
}

function PreviewDialog({
  preview,
  onClose,
}: {
  preview: DocumentPreview;
  onClose: () => void;
}) {
  const columns = Array.from(
    new Set(preview.rows.flatMap((row) => Object.keys(row.data ?? {}))),
  );
  return (
    <div className="dialog-backdrop knowledge-dialog-backdrop">
      <div className="dialog preview-dialog" role="dialog" aria-modal="true">
        <button className="dialog__close" type="button" onClick={onClose}>
          <X size={18} />
        </button>
        <p className="eyebrow">Pré-visualização</p>
        <h2>Dados processados</h2>
        <div className="preview-summary">
          <span>{preview.row_count} linhas</span>
          <span>{preview.column_count} colunas</span>
          <span>{preview.sheet_count} planilha{preview.sheet_count === 1 ? "" : "s"}</span>
        </div>
        <div className="preview-table-wrap">
          <table>
            <thead>
              <tr>
                <th>Linha</th>
                {columns.map((column) => (
                  <th key={column}>{column}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {preview.rows.map((row, index) => (
                <tr key={`${row.sheet_name ?? "sheet"}-${row.row_number ?? index}`}>
                  <td>{row.row_number ?? index + 1}</td>
                  {columns.map((column) => (
                    <td key={column}>{String(row.data?.[column] ?? "")}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
