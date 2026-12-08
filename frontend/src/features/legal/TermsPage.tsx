import { Link } from "react-router-dom";
import { Logo } from "@/components/brand/Logo";
import { ROUTES } from "@/lib/routes";

export default function TermsPage() {
  return (
    <div className="min-h-screen bg-white dark:bg-surface-dark">
      <header className="border-b border-slate-200 dark:border-slate-800">
        <div className="mx-auto flex h-16 max-w-3xl items-center justify-between px-4">
          <Link to={ROUTES.landing}>
            <Logo />
          </Link>
          <Link to={ROUTES.landing} className="text-sm text-slate-500 hover:text-brand-600">
            ← Home
          </Link>
        </div>
      </header>
      <main className="mx-auto max-w-3xl px-4 py-12">
        <h1 className="text-3xl font-bold text-slate-900 dark:text-white">Terms of Service</h1>
        <p className="mt-2 text-sm text-slate-500">Last updated: December 2026</p>
        <div className="mt-8 space-y-6 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
          <section>
            <h2 className="mb-2 text-lg font-semibold text-slate-900 dark:text-slate-100">
              1. The service
            </h2>
            <p>
              Nuavantra Tech provides a multi-tenant software platform for digital marketing
              agencies. You are responsible for the accuracy of the data your agency enters and for
              keeping your credentials secure.
            </p>
          </section>
          <section>
            <h2 className="mb-2 text-lg font-semibold text-slate-900 dark:text-slate-100">
              2. Accounts & workspaces
            </h2>
            <p>
              Agency owners are responsible for their team's activity inside their workspace.
              Employees must use their own accounts — sharing credentials is prohibited. Platform
              operators may suspend accounts or workspaces that violate these terms or threaten
              other users' security.
            </p>
          </section>
          <section>
            <h2 className="mb-2 text-lg font-semibold text-slate-900 dark:text-slate-100">
              3. Acceptable use
            </h2>
            <p>
              Do not attempt to access another agency's data, bypass access controls, probe the
              service, upload malicious content, or use the platform for unlawful purposes. Security
              testing of your own workspace is welcome; testing others' is not.
            </p>
          </section>
          <section>
            <h2 className="mb-2 text-lg font-semibold text-slate-900 dark:text-slate-100">
              4. Your data
            </h2>
            <p>
              Your agency retains ownership of the content you enter. You grant us the limited right
              to process it solely to operate the service. You can export or request deletion of
              your data at any time.
            </p>
          </section>
          <section>
            <h2 className="mb-2 text-lg font-semibold text-slate-900 dark:text-slate-100">
              5. Availability
            </h2>
            <p>
              The service is provided &ldquo;as is&rdquo;. During early access the platform may
              change frequently and may occasionally be unavailable while we ship improvements.
            </p>
          </section>
          <section>
            <h2 className="mb-2 text-lg font-semibold text-slate-900 dark:text-slate-100">
              6. Contact
            </h2>
            <p>
              Questions about these terms:{" "}
              <a href="mailto:hello@nuavantra.tech" className="text-brand-600 underline">
                hello@nuavantra.tech
              </a>
              .
            </p>
          </section>
        </div>
      </main>
    </div>
  );
}
