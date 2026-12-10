import { lazy, Suspense } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AuthProvider } from "@/hooks/useAuth";
import { RequireRole, FullScreenLoader } from "./guards";
import { ROUTES } from "@/lib/routes";

const LandingPage = lazy(() => import("@/features/landing/LandingPage"));
const SignupPage = lazy(() => import("@/features/auth/SignupPage"));
const AdminLoginPage = lazy(() => import("@/features/auth/AdminLoginPage"));
const EmployeeLoginPage = lazy(() => import("@/features/auth/EmployeeLoginPage"));
const SuperAdminLoginPage = lazy(() => import("@/features/auth/SuperAdminLoginPage"));
const VerifyEmailPage = lazy(() => import("@/features/auth/VerifyEmailPage"));
const ForgotPasswordPage = lazy(() => import("@/features/auth/ForgotPasswordPage"));
const JoinPage = lazy(() => import("@/features/auth/JoinPage"));
const AdminHome = lazy(() => import("@/features/admin/AdminHome"));
const ClientsPage = lazy(() => import("@/features/admin/ClientsPage"));
const ServicesPage = lazy(() => import("@/features/admin/ServicesPage"));
const EmployeeClientsPage = lazy(() => import("@/features/employee/EmployeeClientsPage"));
const AdminTasksPage = lazy(() => import("@/features/tasks/AdminTasksPage"));
const EmployeesPage = lazy(() => import("@/features/admin/EmployeesPage"));
const ApprovalsPage = lazy(() => import("@/features/admin/ApprovalsPage"));
const MetricsPage = lazy(() => import("@/features/admin/MetricsPage"));
const AdminReportsPage = lazy(() => import("@/features/admin/AdminReportsPage"));
const FinancePage = lazy(() => import("@/features/admin/FinancePage"));
const AuditLogPage = lazy(() => import("@/features/admin/AuditLogPage"));
const SettingsPage = lazy(() => import("@/features/admin/SettingsPage"));
const EmployeeReportsPage = lazy(() => import("@/features/employee/EmployeeReportsPage"));
const EmployeeMetricsPage = lazy(() => import("@/features/employee/EmployeeMetricsPage"));
const EmployeeTasksPage = lazy(() => import("@/features/tasks/EmployeeTasksPage"));
const EmployeeHome = lazy(() => import("@/features/employee/EmployeeHome"));
const SuperAdminHome = lazy(() => import("@/features/superadmin/SuperAdminHome"));
const AgenciesPage = lazy(() => import("@/features/superadmin/AgenciesPage"));
const AgencyDetailPage = lazy(() => import("@/features/superadmin/AgencyDetailPage"));
const UsersPage = lazy(() => import("@/features/superadmin/UsersPage"));
const AnnouncementsPage = lazy(() => import("@/features/superadmin/AnnouncementsPage"));
const PlatformAuditPage = lazy(() => import("@/features/superadmin/PlatformAuditPage"));
const PlatformSettingsPage = lazy(() => import("@/features/superadmin/PlatformSettingsPage"));
const PrivacyPage = lazy(() => import("@/features/legal/PrivacyPage"));
const TermsPage = lazy(() => import("@/features/legal/TermsPage"));
const NotFoundPage = lazy(() => import("@/features/NotFoundPage"));

export function AppRouter() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Suspense fallback={<FullScreenLoader />}>
          <Routes>
            <Route path={ROUTES.landing} element={<LandingPage />} />
            <Route path={ROUTES.signup} element={<SignupPage />} />
            <Route path={ROUTES.adminLogin} element={<AdminLoginPage />} />
            <Route path={ROUTES.employeeLogin} element={<EmployeeLoginPage />} />
            <Route path={ROUTES.superAdminLogin} element={<SuperAdminLoginPage />} />
            <Route path={ROUTES.verifyEmail} element={<VerifyEmailPage />} />
            <Route path={ROUTES.forgotPassword} element={<ForgotPasswordPage />} />
            <Route path="/join/:token" element={<JoinPage />} />
            <Route path={ROUTES.privacy} element={<PrivacyPage />} />
            <Route path={ROUTES.terms} element={<TermsPage />} />

            <Route
              path={ROUTES.admin}
              element={
                <RequireRole role="agencyAdmin">
                  <AdminHome />
                </RequireRole>
              }
            />
            <Route
              path={ROUTES.adminClients}
              element={
                <RequireRole role="agencyAdmin">
                  <ClientsPage />
                </RequireRole>
              }
            />
            <Route
              path={ROUTES.adminServices}
              element={
                <RequireRole role="agencyAdmin">
                  <ServicesPage />
                </RequireRole>
              }
            />
            <Route
              path={ROUTES.adminMetrics}
              element={
                <RequireRole role="agencyAdmin">
                  <MetricsPage />
                </RequireRole>
              }
            />
            <Route
              path={ROUTES.adminApprovals}
              element={
                <RequireRole role="agencyAdmin">
                  <ApprovalsPage />
                </RequireRole>
              }
            />
            <Route
              path={ROUTES.employee}
              element={
                <RequireRole role="employee">
                  <EmployeeHome />
                </RequireRole>
              }
            />
            <Route
              path={ROUTES.adminTasks}
              element={
                <RequireRole role="agencyAdmin">
                  <AdminTasksPage />
                </RequireRole>
              }
            />
            <Route
              path={ROUTES.adminEmployees}
              element={
                <RequireRole role="agencyAdmin">
                  <EmployeesPage />
                </RequireRole>
              }
            />
            <Route
              path={ROUTES.adminReports}
              element={
                <RequireRole role="agencyAdmin">
                  <AdminReportsPage />
                </RequireRole>
              }
            />
            <Route
              path={ROUTES.adminFinance}
              element={
                <RequireRole role="agencyAdmin">
                  <FinancePage />
                </RequireRole>
              }
            />
            <Route
              path={ROUTES.adminAudit}
              element={
                <RequireRole role="agencyAdmin">
                  <AuditLogPage />
                </RequireRole>
              }
            />
            <Route
              path={ROUTES.adminSettings}
              element={
                <RequireRole role="agencyAdmin">
                  <SettingsPage />
                </RequireRole>
              }
            />
            <Route
              path={ROUTES.employeeReports}
              element={
                <RequireRole role="employee">
                  <EmployeeReportsPage />
                </RequireRole>
              }
            />
            <Route
              path={ROUTES.employeeMetrics}
              element={
                <RequireRole role="employee">
                  <EmployeeMetricsPage />
                </RequireRole>
              }
            />
            <Route
              path={ROUTES.employeeTasks}
              element={
                <RequireRole role="employee">
                  <EmployeeTasksPage />
                </RequireRole>
              }
            />
            <Route
              path={ROUTES.employeeClients}
              element={
                <RequireRole role="employee">
                  <EmployeeClientsPage />
                </RequireRole>
              }
            />
            <Route
              path={ROUTES.superAdmin}
              element={
                <RequireRole role="superAdmin">
                  <SuperAdminHome />
                </RequireRole>
              }
            />
            <Route
              path={ROUTES.superAdminAgencies}
              element={
                <RequireRole role="superAdmin">
                  <AgenciesPage />
                </RequireRole>
              }
            />
            <Route
              path={ROUTES.superAdminAgency}
              element={
                <RequireRole role="superAdmin">
                  <AgencyDetailPage />
                </RequireRole>
              }
            />
            <Route
              path={ROUTES.superAdminUsers}
              element={
                <RequireRole role="superAdmin">
                  <UsersPage />
                </RequireRole>
              }
            />
            <Route
              path={ROUTES.superAdminAnnouncements}
              element={
                <RequireRole role="superAdmin">
                  <AnnouncementsPage />
                </RequireRole>
              }
            />
            <Route
              path={ROUTES.superAdminAudit}
              element={
                <RequireRole role="superAdmin">
                  <PlatformAuditPage />
                </RequireRole>
              }
            />
            <Route
              path={ROUTES.superAdminSettings}
              element={
                <RequireRole role="superAdmin">
                  <PlatformSettingsPage />
                </RequireRole>
              }
            />
            <Route path="*" element={<NotFoundPage />} />
          </Routes>
        </Suspense>
      </AuthProvider>
    </BrowserRouter>
  );
}
