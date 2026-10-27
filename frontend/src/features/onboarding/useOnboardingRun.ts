import { useCallback, useEffect, useMemo, useState } from "react";

import { ApiError } from "../../api/client";
import { knowledgeApi } from "../../api/knowledge";
import type {
  KnowledgeOnboardingPreview,
  KnowledgeOnboardingPublishResult,
  KnowledgeOnboardingRun,
  KnowledgeOnboardingTemplateDefinition,
} from "../../api/types";
import {
  type AnswerDrafts,
  answersToDrafts,
  buildAnswers,
  findMissingRequired,
  isOpenDraft,
} from "./answers";

function errorMessage(caught: unknown, fallback: string) {
  if (caught instanceof ApiError || caught instanceof Error) return caught.message;
  return fallback;
}

/** Onboarding da Empresa: rascunho único da Company, salvo a cada troca de passo. */
export function useOnboardingRun() {
  const [template, setTemplate] = useState<KnowledgeOnboardingTemplateDefinition | null>(null);
  const [run, setRun] = useState<KnowledgeOnboardingRun | null>(null);
  const [answers, setAnswers] = useState<AnswerDrafts>({});
  const [preview, setPreview] = useState<KnowledgeOnboardingPreview | null>(null);
  const [step, setStep] = useState(0);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const sections = useMemo(
    () => template?.sections.filter((section) => section.scope !== "agent") ?? [],
    [template],
  );
  const questions = useMemo(() => sections.flatMap((section) => section.questions), [sections]);
  // Com run publicado e sem rascunho, a página abre só para leitura.
  const readOnly = run !== null && !isOpenDraft(run);
  const missingRequired = useMemo(
    () => findMissingRequired(sections, answers),
    [answers, sections],
  );

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [templateResult, runs] = await Promise.all([
        knowledgeApi.getOnboardingTemplate(),
        knowledgeApi.listCompanyOnboardingRuns(),
      ]);
      const current =
        runs.find((item) => isOpenDraft(item)) ??
        runs.find((item) => item.status === "published") ??
        null;
      setTemplate(templateResult);
      setRun(current);
      setAnswers(answersToDrafts(current?.answers));
      setPreview(current?.generated_preview ?? null);
    } catch (caught) {
      setError(errorMessage(caught, "Falha ao carregar o onboarding."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  function setAnswer(code: string, value: string) {
    setAnswers((current) => ({ ...current, [code]: value }));
  }

  async function saveDraft(): Promise<KnowledgeOnboardingRun | null> {
    if (readOnly) return run;
    const payload = buildAnswers(questions, answers, run?.answers ?? {});
    if (Object.keys(payload).length === 0) return run;
    const saved =
      run && isOpenDraft(run)
        ? await knowledgeApi.updateCompanyOnboardingRun(run.id, payload)
        : await knowledgeApi.createCompanyOnboardingRun(payload);
    setRun(saved);
    setPreview(saved.generated_preview);
    return saved;
  }

  async function guarded<T>(action: () => Promise<T>, fallback: string): Promise<T | null> {
    setBusy(true);
    setError("");
    try {
      return await action();
    } catch (caught) {
      setError(errorMessage(caught, fallback));
      return null;
    } finally {
      setBusy(false);
    }
  }

  const lastStep = sections.length; // o passo final é a Revisão

  async function goToStep(index: number) {
    const target = Math.max(0, Math.min(index, lastStep));
    await guarded(async () => {
      const saved = await saveDraft();
      // A Revisão mostra sempre o preview do rascunho recém-salvo.
      if (target === lastStep && saved && isOpenDraft(saved)) {
        setPreview(await knowledgeApi.previewCompanyOnboardingRun(saved.id));
      }
      setStep(target);
    }, "Falha ao salvar o rascunho.");
  }

  async function generatePreview() {
    return guarded(async () => {
      const saved = await saveDraft();
      if (!saved) return null;
      const generated = await knowledgeApi.previewCompanyOnboardingRun(saved.id);
      setPreview(generated);
      return generated;
    }, "Falha ao gerar a revisão.");
  }

  async function publish(): Promise<KnowledgeOnboardingPublishResult | null> {
    return guarded(async () => {
      const saved = await saveDraft();
      if (!saved) throw new Error("Responda ao menos uma pergunta antes de publicar.");
      const result = await knowledgeApi.publishCompanyOnboardingRun(saved.id);
      setRun(result.run);
      setPreview(result.run.generated_preview);
      return result;
    }, "Falha ao publicar.");
  }

  async function createRevision() {
    if (!run) return null;
    return guarded(async () => {
      const revision = await knowledgeApi.createOnboardingRevision(run.id);
      setRun(revision);
      setAnswers(answersToDrafts(revision.answers));
      setPreview(revision.generated_preview);
      setStep(0);
      return revision;
    }, "Falha ao criar nova revisão.");
  }

  return {
    template,
    sections,
    run,
    answers,
    preview,
    step,
    lastStep,
    loading,
    busy,
    error,
    readOnly,
    missingRequired,
    setAnswer,
    goToStep,
    nextStep: () => goToStep(step + 1),
    previousStep: () => goToStep(step - 1),
    generatePreview,
    publish,
    createRevision,
  };
}
