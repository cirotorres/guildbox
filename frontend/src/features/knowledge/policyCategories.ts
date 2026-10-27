import type { PolicyCategory } from "../../api/types";

export const policyCategoryLabels: Record<PolicyCategory, string> = {
  cancellation: "Cancelamento",
  rescheduling: "Reagendamento",
  exchange_return: "Trocas e devoluções",
  warranty: "Garantia",
  delay: "Atrasos",
  payment: "Pagamento",
  other: "Outra",
};
