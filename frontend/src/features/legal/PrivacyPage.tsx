import { Link } from "react-router-dom";
import { Logo } from "@/components/brand/Logo";
import { ROUTES } from "@/lib/routes";

export default function PrivacyPage() {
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
      <main className="mx-auto max-w-3xl px-4 py-12 prose-sm">
        <h1 className="text-3xl font-bold text-slate-900 dark:text-white">Privacy Policy</h1>
        <p className="mt-2 text-sm text-slate-500">Last updated: December 2026</p>
        <div className="mt-8 space-y-6 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
          <section>
            <h2 className="mb-2 text-lg font-semibold text-slate-900 dark:text-slate-100">
              Who we are
            </h2>
            <p>
              Nuavantra Tech (&ldquo;we&rdquo;) operates a multi-tenant platform that helps digital
              marketing agencies manage clients, tasks, approvals and campaign performance. This
              policy explains what we collect and why.
            </p>
          </section>
          <section>
            <h2 className="mb-2 text-lg font-semibold text-slate-900 dark:text-slate-100">
              What we collect
            </h2>
            <ul className="list-disc space-y-1.5 pl-5">
              <li>
                <strong>Account data:</strong> name, email address, agency name, job role — provided
                when you sign up or are invited.
              </li>
              <li>
                <strong>Workspace data:</strong> the clients, tasks, approvals, metrics and reports
                your agency enters into the platform. This belongs to your agency.
              </li>
              <li>
                <strong>Usage metadata:</strong> request timestamps, request IDs and audit events
                (logins, role changes, exports) needed for security.
              </li>
              <li>
                <strong>Authentication:</strong> passwords are handled by Firebase Authentication and
                are never stored by us in readable form.
              </li>
            </ul>
          </section>
          <section>
            <h2 className="mb-2 text-lg font-semibold text-slate-900 dark:text-slate-100">
              How we use it
            </h2>
            <p>
              To provide the service, isolate each agency's data, prevent unauthorized access, send
              transactional notifications (invites, approvals, deadlines), and improve the product.
              We do not sell your data or your clients' data.
            </p>
          </section>
          <section>
            <h2 className="mb-2 text-lg font-semibold text-slate-900 dark:text-slate-100">
              Platform operators
            </h2>
            <p>
              Nuavantra Tech administrators can see account metadata and aggregate counts (e.g., how
              many clients or tasks exist) to operate the platform. By default they do not read the
              private content of an agency's clients. Administrative access is restricted,
              role-gated and audited.
            </p>
          </section>
          <section>
            <h2 className="mb-2 text-lg font-semibold text-slate-900 dark:text-slate-100">
              Data retention & deletion
            </h2>
            <p>
              Records are soft-deleted and can be restored by your agency admin. You can request
              export or deletion of your agency's data at any time by contacting
              hello@nuavantra.tech.
            </p>
          </section>
          <section>
            <h2 className="mb-2 text-lg font-semibold text-slate-900 dark:text-slate-100">
              Security
            </h2>
            <p>
              HTTPS in transit, encrypted secrets at rest, role-based access control, email
              verification, optional two-factor authentication, audit logging and deny-by-default
              database rules. See SECURITY.md in our repository for the full threat model.
            </p>
          </section>
          <section>
            <h2 className="mb-2 text-lg font-semibold text-slate-900 dark:text-slate-100">
              Contact
            </h2>
            <p>
              Questions? Email <a href="mailto:hello@nuavantra.tech" className="text-brand-600 underline">hello@nuavantra.tech</a>.
            </p>
          </section>
        </div>
      </main>
    </div>
  );
}
