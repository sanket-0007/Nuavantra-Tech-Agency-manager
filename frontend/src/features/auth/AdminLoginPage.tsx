import { LoginForm } from "./LoginForm";

export default function AdminLoginPage() {
  return (
    <LoginForm
      role="agencyAdmin"
      title="Admin Login"
      subtitle="Agency owners and admins — manage clients, tasks, approvals and your team."
    />
  );
}
