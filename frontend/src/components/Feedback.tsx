import { AlertCircle, CheckCircle2, LoaderCircle } from "lucide-react";

export function Alert({
  children,
  tone = "error",
}: {
  children: React.ReactNode;
  tone?: "error" | "success" | "info" | "warning";
}) {
  return (
    <div className={`alert alert--${tone}`} role={tone === "error" ? "alert" : "status"}>
      {tone === "success" ? <CheckCircle2 size={18} /> : <AlertCircle size={18} />}
      <span>{children}</span>
    </div>
  );
}

export function PageLoader({ label }: { label: string }) {
  return (
    <main className="page-loader" aria-live="polite">
      <LoaderCircle className="spin" size={28} />
      <span>{label}…</span>
    </main>
  );
}

export function InlineLoader({ label = "Carregando" }: { label?: string }) {
  return (
    <div className="inline-loader" aria-live="polite">
      <LoaderCircle className="spin" size={20} />
      {label}…
    </div>
  );
}
