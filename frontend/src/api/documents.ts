import { apiRequest } from "./client";
import type { DocumentPreview, KnowledgeDocument } from "./types";

export const documentsApi = {
  list(baseId: string, includeArchived = true) {
    return apiRequest<KnowledgeDocument[]>(
      `/knowledge/bases/${baseId}/documents?include_archived=${includeArchived}`,
    );
  },

  get(documentId: string) {
    return apiRequest<KnowledgeDocument>(`/knowledge/documents/${documentId}`);
  },

  upload(baseId: string, file: File) {
    const body = new FormData();
    body.append("file", file);
    return apiRequest<KnowledgeDocument>(
      `/knowledge/bases/${baseId}/documents`,
      { method: "POST", body },
    );
  },

  archive(documentId: string) {
    return apiRequest<KnowledgeDocument>(
      `/knowledge/documents/${documentId}/archive`,
      { method: "PATCH" },
    );
  },

  reprocess(documentId: string) {
    return apiRequest<KnowledgeDocument>(
      `/knowledge/documents/${documentId}/reprocess`,
      { method: "POST" },
    );
  },

  index(documentId: string) {
    return apiRequest<KnowledgeDocument>(
      `/knowledge/documents/${documentId}/index`,
      { method: "POST" },
    );
  },

  preview(documentId: string) {
    return apiRequest<DocumentPreview>(
      `/knowledge/documents/${documentId}/preview`,
    );
  },
};
