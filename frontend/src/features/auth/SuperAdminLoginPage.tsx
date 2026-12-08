import { LoginForm } from "./LoginForm";

export default function SuperAdminLoginPage() {
  return (
    <LoginForm
      role="superAdmin"
      title="Nuavantra Tech Operator"
      subtitle="Platform administration. Two-factor authentication is required."
    />
  );
}
