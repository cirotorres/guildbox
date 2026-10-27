import { Navigate, Route, Routes } from "react-router-dom";

import { PublicOnly, RequireAuth, RequireOwner } from "./auth/RouteGuards";
import { AppShell } from "./layout/AppShell";
import { AuthLayout } from "./layout/AuthLayout";
import { AccessDeniedPage } from "./pages/AccessDeniedPage";
import { AgentDetailPage } from "./pages/AgentDetailPage";
import { AgentPlaygroundPage } from "./pages/AgentPlaygroundPage";
import { AgentsPage } from "./pages/AgentsPage";
import { ApprovalsPage } from "./pages/ApprovalsPage";
import { AppointmentsPage } from "./pages/AppointmentsPage";
import { ChannelDetailPage } from "./pages/ChannelDetailPage";
import { ChannelsPage } from "./pages/ChannelsPage";
import { ConversationDetailPage } from "./pages/ConversationDetailPage";
import { ConversationsPage } from "./pages/ConversationsPage";
import { DashboardPage } from "./pages/DashboardPage";
import { ForgotPasswordPage } from "./pages/ForgotPasswordPage";
import { InvitationPage } from "./pages/InvitationPage";
import { KnowledgeBasePage } from "./pages/KnowledgeBasePage";
import { KnowledgeBasesPage } from "./pages/KnowledgeBasesPage";
import { LoginPage } from "./pages/LoginPage";
import { NewChannelPage } from "./pages/NewChannelPage";
import { NewAgentPage } from "./pages/NewAgentPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { OnboardingCompanyPage } from "./pages/OnboardingCompanyPage";
import { OutboxPage } from "./pages/OutboxPage";
import { ResetPasswordPage } from "./pages/ResetPasswordPage";
import { SettingsPage } from "./pages/SettingsPage";
import { SignupPage } from "./pages/SignupPage";
import { TeamPage } from "./pages/TeamPage";

export function App() {
  return (
    <Routes>
      <Route
        element={
          <PublicOnly>
            <AuthLayout />
          </PublicOnly>
        }
      >
        <Route path="/login" element={<LoginPage />} />
        <Route path="/cadastro" element={<SignupPage />} />
        <Route path="/recuperar-senha" element={<ForgotPasswordPage />} />
        <Route path="/redefinir-senha" element={<ResetPasswordPage />} />
        <Route path="/convite" element={<InvitationPage />} />
      </Route>
      <Route
        path="/app"
        element={
          <RequireAuth>
            <AppShell />
          </RequireAuth>
        }
      >
        <Route index element={<DashboardPage />} />
        <Route path="canais" element={<ChannelsPage />} />
        <Route
          path="canais/novo"
          element={
            <RequireOwner>
              <NewChannelPage />
            </RequireOwner>
          }
        />
        <Route path="canais/:channelId" element={<ChannelDetailPage />} />
        <Route path="funcionarios" element={<AgentsPage />} />
        <Route
          path="funcionarios/novo"
          element={
            <RequireOwner>
              <NewAgentPage />
            </RequireOwner>
          }
        />
        <Route path="funcionarios/:agentId" element={<AgentDetailPage />} />
        <Route
          path="funcionarios/:agentId/playground"
          element={<AgentPlaygroundPage />}
        />
        <Route path="aprovacoes" element={<ApprovalsPage />} />
        <Route path="conhecimento" element={<KnowledgeBasesPage />} />
        <Route path="conhecimento/onboarding" element={<OnboardingCompanyPage />} />
        <Route path="conhecimento/:baseId" element={<KnowledgeBasePage />} />
        <Route path="conversas" element={<ConversationsPage />} />
        <Route path="agendamentos" element={<AppointmentsPage />} />
        <Route
          path="conversas/:conversationId"
          element={<ConversationDetailPage />}
        />
        <Route path="operacao/outbox" element={<OutboxPage />} />
        <Route
          path="equipe"
          element={
            <RequireOwner>
              <TeamPage />
            </RequireOwner>
          }
        />
        <Route path="configuracoes" element={<SettingsPage />} />
        <Route path="acesso-negado" element={<AccessDeniedPage />} />
      </Route>
      <Route path="/" element={<Navigate to="/app" replace />} />
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
