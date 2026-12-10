import { useState } from "react";
import { Link } from "react-router-dom";
import { motion, useReducedMotion } from "framer-motion";
import {
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  Moon,
  Sun,
  Zap,
  Users,
  ClipboardCheck,
  BarChart3,
  Link2,
  Smartphone,
  ShieldCheck,
  Mail
} from "lucide-react";
import { Logo } from "@/components/brand/Logo";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { useTheme } from "@/hooks/useTheme";
import { ROUTES } from "@/lib/routes";
import { cn } from "@/lib/utils";

/* ---------------------------------------------------------------- helpers */

function Reveal({
  children,
  delay = 0,
  className
}: {
  children: React.ReactNode;
  delay?: number;
  className?: string;
}) {
  const reduce = useReducedMotion();
  if (reduce) return <div className={className}>{children}</div>;
  return (
    <motion.div
      className={className}
      initial={{ opacity: 0, y: 18 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-60px" }}
      transition={{ duration: 0.5, delay, ease: "easeOut" }}
    >
      {children}
    </motion.div>
  );
}

function Section({
  id,
  children,
  className
}: {
  id?: string;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section id={id} className={cn("mx-auto max-w-6xl px-4 py-16 sm:py-24", className)}>
      {children}
    </section>
  );
}

function SectionHeading({ eyebrow, title, sub }: { eyebrow: string; title: string; sub?: string }) {
  return (
    <div className="mx-auto mb-12 max-w-2xl text-center">
      <p className="mb-3 text-sm font-semibold uppercase tracking-wider text-brand-600 dark:text-brand-400">
        {eyebrow}
      </p>
      <h2 className="text-3xl font-extrabold tracking-tight text-slate-900 dark:text-white sm:text-4xl">
        {title}
      </h2>
      {sub && <p className="mt-4 text-base text-slate-600 dark:text-slate-400">{sub}</p>}
    </div>
  );
}

/* ------------------------------------------------------------------ hero */

/** Abstract dashboard illustration — shapes only, no fabricated metrics. */
function HeroIllustration() {
  const reduce = useReducedMotion();
  const bars = [46, 72, 58, 88, 64, 78];
  return (
    <div
      aria-hidden
      className="relative mx-auto w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-5 shadow-xl dark:border-slate-800 dark:bg-slate-900"
    >
      <div className="mb-4 flex items-center gap-2">
        <span className="h-3 w-3 rounded-full bg-red-400" />
        <span className="h-3 w-3 rounded-full bg-amber-400" />
        <span className="h-3 w-3 rounded-full bg-emerald-400" />
        <span className="ml-3 h-5 flex-1 rounded-md bg-slate-100 dark:bg-slate-800" />
      </div>
      <div className="grid grid-cols-3 gap-3">
        {[0, 1, 2].map((i) => (
          <div key={i} className="rounded-lg bg-slate-50 p-3 dark:bg-slate-800/60">
            <div className="mb-2 h-2.5 w-16 rounded bg-slate-200 dark:bg-slate-700" />
            <div className="h-4 w-10 rounded bg-brand-200 dark:bg-brand-900" />
          </div>
        ))}
      </div>
      <div className="mt-4 flex h-28 items-end gap-2 rounded-lg bg-slate-50 p-3 dark:bg-slate-800/60">
        {bars.map((h, i) => (
          <motion.div
            key={i}
            className={cn(
              "flex-1 rounded-t",
              i % 2 === 0 ? "bg-brand-400/80" : "bg-brand-600/70"
            )}
            style={{ height: `${h}%`, transformOrigin: "bottom" }}
            initial={reduce ? false : { scaleY: 0 }}
            animate={reduce ? undefined : { scaleY: 1 }}
            transition={{ duration: 0.5, delay: 0.2 + i * 0.08, ease: "easeOut" }}
          />
        ))}
      </div>
      <div className="mt-4 space-y-2">
        {[0, 1].map((i) => (
          <div key={i} className="flex items-center gap-3 rounded-lg border border-slate-100 p-2.5 dark:border-slate-800">
            <span className="h-7 w-7 rounded-full bg-brand-100 dark:bg-brand-950" />
            <span className="h-2.5 flex-1 rounded bg-slate-100 dark:bg-slate-800" />
            <span
              className={cn(
                "h-5 w-16 rounded-full",
                i === 0 ? "bg-amber-100 dark:bg-amber-950" : "bg-emerald-100 dark:bg-emerald-950"
              )}
            />
          </div>
        ))}
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- landing */

const PROBLEMS = [
  "Which employee is working on which client right now?",
  "Is the edit, graphic, website or ad task actually done?",
  "What's waiting on client approval — and for how long?",
  "How are ads, the website and SEO performing this month?",
  "Did anyone file a daily report today?"
];

const FEATURES = [
  {
    icon: ClipboardCheck,
    title: "Work tracking",
    body: "Clients, services, tasks, assignees, deadlines, revisions and client approval status — one board, zero chasing."
  },
  {
    icon: BarChart3,
    title: "Performance history",
    body: "Ads, website, SEO and social metrics stored inside Nuavantra Tech — entered manually or imported from CSV exports."
  },
  {
    icon: Link2,
    title: "Live Links",
    body: "One-click buttons straight into Meta Ads Manager, Google Ads, GA4, Search Console, PageSpeed, Drive, Canva and Figma."
  },
  {
    icon: Users,
    title: "Team visibility",
    body: "See who is doing what right now, daily reports, workload and productivity — for the whole agency at a glance."
  },
  {
    icon: Smartphone,
    title: "Built for phones",
    body: "A mobile-first experience (and installable app) so employees and owners can work from anywhere, no laptop needed."
  },
  {
    icon: CheckCircle2,
    title: "Client approvals",
    body: "Log what was sent, when, and what the client said — with reminders and turnaround stats."
  }
];

const STEPS = [
  { n: "1", t: "Create your agency account", d: "Sign up, verify your email and set up your workspace in minutes." },
  { n: "2", t: "Add clients, services and your team", d: "Invite employees, define your service catalog and assign work." },
  { n: "3", t: "Run the whole agency from one place", d: "Track tasks, approvals and performance — on desktop or phone." }
];

const SERVICES = [
  "Meta Ads",
  "Google Ads",
  "SEO",
  "Social Media Management",
  "Graphic Design",
  "Video Editing",
  "Website Development",
  "Content Writing",
  "Email / WhatsApp Marketing",
  "Branding",
  "Influencer Marketing",
  "Reels / Shorts",
  "Analytics & Reporting"
];

const FAQS = [
  {
    q: "What is Nuavantra Tech?",
    a: "Nuavantra Tech is an all-in-one operating platform for digital marketing agencies. Clients, tasks, approvals, team workload and campaign performance live in one place instead of seven tools."
  },
  {
    q: "Do you connect to Meta and Google ads APIs?",
    a: "Not in version 1. Performance data is entered manually or imported from CSV exports (Meta Ads Manager, Google Ads, GA4), and Live Links open the real dashboards in one click. Paid ad-platform APIs are on the roadmap."
  },
  {
    q: "Does it work on a phone?",
    a: "Yes. Nuavantra Tech is mobile-first with large touch targets and can be installed as an app (PWA) on iOS and Android."
  },
  {
    q: "How is my agency's data isolated?",
    a: "Every workspace is strictly isolated: your data lives under your own agency scope, every API request is authenticated and authorized against your verified identity, and direct database access from the browser is denied by security rules."
  },
  {
    q: "What does it cost?",
    a: "Pricing is being finalised. The platform currently runs on a free plan for early agencies — join early and you'll be looked after."
  },
  {
    q: "Can I invite my whole team?",
    a: "Yes — owners create single-use invite links for employees with job roles like Graphic Designer, Meta Ads Specialist, SEO Executive and more."
  }
];

export default function LandingPage() {
  const { theme, toggle } = useTheme();
  const [openFaq, setOpenFaq] = useState<number | null>(0);
  const [menuOpen, setMenuOpen] = useState(false);

  return (
    <div className="min-h-screen bg-white text-slate-900 dark:bg-surface-dark dark:text-slate-100">
      {/* header */}
      <header className="sticky top-0 z-40 border-b border-slate-200/70 bg-white/85 backdrop-blur dark:border-slate-800 dark:bg-surface-dark/85">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4">
          <Link to={ROUTES.landing} aria-label="Nuavantra Tech home">
            <Logo />
          </Link>
          <nav className="hidden items-center gap-6 text-sm font-medium text-slate-600 dark:text-slate-300 md:flex">
            <a href="#features" className="hover:text-brand-600 dark:hover:text-brand-400">Features</a>
            <a href="#how" className="hover:text-brand-600 dark:hover:text-brand-400">How it works</a>
            <a href="#security" className="hover:text-brand-600 dark:hover:text-brand-400">Security</a>
            <a href="#faq" className="hover:text-brand-600 dark:hover:text-brand-400">FAQ</a>
          </nav>
          <div className="flex items-center gap-2">
            <button
              onClick={toggle}
              aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
              className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
            >
              {theme === "dark" ? <Sun className="h-5 w-5" /> : <Moon className="h-5 w-5" />}
            </button>
            <Link to={ROUTES.adminLogin} className="hidden sm:block">
              <Button variant="ghost" size="sm">Admin Login</Button>
            </Link>
            <Link to={ROUTES.employeeLogin} className="hidden sm:block">
              <Button variant="secondary" size="sm">Employee Login</Button>
            </Link>
            <Link to={ROUTES.signup}>
              <Button size="sm">Create Agency Account</Button>
            </Link>
            <button
              className="rounded-lg p-2 md:hidden"
              aria-label="Toggle menu"
              aria-expanded={menuOpen}
              onClick={() => setMenuOpen((v) => !v)}
            >
              <span className="block h-0.5 w-5 bg-slate-700 dark:bg-slate-200" />
              <span className="mt-1.5 block h-0.5 w-5 bg-slate-700 dark:bg-slate-200" />
              <span className="mt-1.5 block h-0.5 w-5 bg-slate-700 dark:bg-slate-200" />
            </button>
          </div>
        </div>
        {menuOpen && (
          <div className="border-t border-slate-200 px-4 py-3 md:hidden dark:border-slate-800">
            <div className="flex flex-col gap-2 text-sm font-medium">
              <Link to={ROUTES.adminLogin} className="rounded-lg px-3 py-2.5 hover:bg-slate-50 dark:hover:bg-slate-800" onClick={() => setMenuOpen(false)}>Admin Login</Link>
              <Link to={ROUTES.employeeLogin} className="rounded-lg px-3 py-2.5 hover:bg-slate-50 dark:hover:bg-slate-800" onClick={() => setMenuOpen(false)}>Employee Login</Link>
              <a href="#features" className="rounded-lg px-3 py-2.5 hover:bg-slate-50 dark:hover:bg-slate-800" onClick={() => setMenuOpen(false)}>Features</a>
              <a href="#faq" className="rounded-lg px-3 py-2.5 hover:bg-slate-50 dark:hover:bg-slate-800" onClick={() => setMenuOpen(false)}>FAQ</a>
            </div>
          </div>
        )}
      </header>

      <main>
        {/* hero */}
        <div className="relative overflow-hidden">
          <div aria-hidden className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top,rgba(99,102,241,0.14),transparent_55%)]" />
          <Section className="relative">
            <div className="grid items-center gap-12 lg:grid-cols-2">
              <div>
                <Reveal>
                  <Badge variant="default" className="mb-5">
                    <Zap className="h-3.5 w-3.5" /> The agency operating system
                  </Badge>
                  <h1 className="text-4xl font-extrabold leading-tight tracking-tight text-slate-900 dark:text-white sm:text-5xl lg:text-6xl">
                    Run your entire marketing agency{" "}
                    <span className="text-brand-600 dark:text-brand-400">from one place</span>
                  </h1>
                  <p className="mt-5 max-w-xl text-lg text-slate-600 dark:text-slate-400">
                    Nuavantra Tech gives digital marketing agencies one platform for clients, tasks,
                    approvals, team workload and campaign performance — so you stop chasing
                    &ldquo;is it done?&rdquo; and &ldquo;did the client approve?&rdquo;
                  </p>
                  <div className="mt-8 flex flex-wrap gap-3">
                    <Link to={ROUTES.signup}>
                      <Button size="lg">
                        Create Agency Account <ArrowRight className="h-4 w-4" />
                      </Button>
                    </Link>
                    <Link to={ROUTES.adminLogin}>
                      <Button size="lg" variant="secondary">Admin Login</Button>
                    </Link>
                    <Link to={ROUTES.employeeLogin}>
                      <Button size="lg" variant="ghost">Employee Login</Button>
                    </Link>
                  </div>
                  <p className="mt-4 text-sm text-slate-500 dark:text-slate-400">
                    Email/password sign-in · email verification · invite links for your team
                  </p>
                </Reveal>
              </div>
              <Reveal delay={0.15}>
                <HeroIllustration />
              </Reveal>
            </div>
          </Section>
        </div>

        {/* problems */}
        <div className="bg-slate-50 dark:bg-slate-950/40">
          <Section>
            <SectionHeading
              eyebrow="The problem we solve"
              title="You're juggling seven tools and still can't see anything"
              sub="Meta Ads Manager, Google Ads, GA4, WhatsApp, Drive, Canva, spreadsheets — and no single source of truth."
            />
            <div className="mx-auto grid max-w-3xl gap-3">
              {PROBLEMS.map((p, i) => (
                <Reveal key={p} delay={i * 0.05}>
                  <div className="flex items-start gap-3 rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                    <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-red-100 text-xs font-bold text-red-600 dark:bg-red-950 dark:text-red-400">
                      {i + 1}
                    </span>
                    <p className="text-sm text-slate-700 dark:text-slate-300 sm:text-base">{p}</p>
                  </div>
                </Reveal>
              ))}
            </div>
          </Section>
        </div>

        {/* features */}
        <Section id="features">
          <SectionHeading
            eyebrow="Features"
            title="Everything your agency runs on, together"
          />
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map((f, i) => (
              <Reveal key={f.title} delay={(i % 3) * 0.08}>
                <div className="card h-full p-6 transition-shadow hover:shadow-md">
                  <div className="mb-4 inline-flex rounded-lg bg-brand-50 p-2.5 text-brand-600 dark:bg-brand-950 dark:text-brand-400">
                    <f.icon className="h-6 w-6" aria-hidden />
                  </div>
                  <h3 className="mb-2 font-semibold text-slate-900 dark:text-slate-100">{f.title}</h3>
                  <p className="text-sm leading-relaxed text-slate-600 dark:text-slate-400">{f.body}</p>
                </div>
              </Reveal>
            ))}
          </div>
        </Section>

        {/* how it works */}
        <div className="bg-slate-50 dark:bg-slate-950/40">
          <Section id="how">
            <SectionHeading eyebrow="How it works" title="Up and running in three steps" />
            <div className="grid gap-6 md:grid-cols-3">
              {STEPS.map((s, i) => (
                <Reveal key={s.n} delay={i * 0.1}>
                  <div className="relative card p-6">
                    <span className="mb-4 flex h-10 w-10 items-center justify-center rounded-full bg-brand-600 text-lg font-bold text-white">
                      {s.n}
                    </span>
                    <h3 className="mb-2 font-semibold text-slate-900 dark:text-slate-100">{s.t}</h3>
                    <p className="text-sm text-slate-600 dark:text-slate-400">{s.d}</p>
                  </div>
                </Reveal>
              ))}
            </div>
          </Section>
        </div>

        {/* services */}
        <Section>
          <SectionHeading
            eyebrow="Supported services"
            title="Fully customizable service catalog"
            sub="Start with the defaults below — rename, disable or add your own. Everything is data-driven."
          />
          <div className="flex flex-wrap justify-center gap-2.5">
            {SERVICES.map((s, i) => (
              <Reveal key={s} delay={(i % 6) * 0.04}>
                <span className="inline-block rounded-full border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300">
                  {s}
                </span>
              </Reveal>
            ))}
          </div>
        </Section>

        {/* mobile */}
        <div className="bg-brand-600 text-white">
          <Section>
            <div className="grid items-center gap-10 md:grid-cols-2">
              <Reveal>
                <div className="flex items-center gap-3">
                  <Smartphone className="h-7 w-7" aria-hidden />
                  <p className="text-sm font-semibold uppercase tracking-wider text-brand-200">
                    Mobile experience
                  </p>
                </div>
                <h2 className="mt-3 text-3xl font-extrabold tracking-tight sm:text-4xl">
                  Your team can work from a phone — no laptop required
                </h2>
                <p className="mt-4 max-w-xl text-brand-100">
                  &ldquo;My Day&rdquo; with due and overdue tasks, a one-tap &ldquo;Start working&rdquo;
                  button that shows the owner who is on what, Kanban and list views, deliverable links,
                  comments and notifications — all with large touch targets.
                </p>
                <ul className="mt-6 space-y-2.5 text-sm text-brand-100">
                  {[
                    "Installable as an app (PWA) on iOS and Android",
                    "Bottom tab bar and sheets instead of dialogs",
                    "Works offline with a friendly fallback screen"
                  ].map((item) => (
                    <li key={item} className="flex items-center gap-2.5">
                      <CheckCircle2 className="h-4.5 w-4.5 shrink-0 text-brand-200" aria-hidden />
                      {item}
                    </li>
                  ))}
                </ul>
              </Reveal>
              <Reveal delay={0.15}>
                <div aria-hidden className="mx-auto w-56 rounded-[2.2rem] border-4 border-brand-950 bg-brand-950 p-2 shadow-2xl">
                  <div className="rounded-[1.6rem] bg-white p-3 dark:bg-slate-950">
                    <div className="mb-3 h-5 w-20 rounded-full bg-slate-100 dark:bg-slate-800" />
                    {[0, 1, 2].map((i) => (
                      <div key={i} className="mb-2.5 rounded-lg border border-slate-100 p-2.5 dark:border-slate-800">
                        <div className="mb-1.5 h-2.5 w-3/4 rounded bg-slate-100 dark:bg-slate-800" />
                        <div className="h-2 w-1/2 rounded bg-slate-50 dark:bg-slate-900" />
                      </div>
                    ))}
                    <div className="mt-3 h-11 rounded-lg bg-brand-600" />
                  </div>
                </div>
              </Reveal>
            </div>
          </Section>
        </div>

        {/* security */}
        <Section id="security">
          <SectionHeading
            eyebrow="Security"
            title="Security is not a feature — it's the foundation"
            sub="Built on Firebase Authentication with verified tokens on every request, role-based access control, strict tenant isolation and deny-by-default database rules."
          />
          <div className="mx-auto grid max-w-4xl gap-5 sm:grid-cols-2">
            {[
              "Firebase Auth email/password with verification required",
              "Role-based permissions (owner, employee, super admin)",
              "Two-factor TOTP for privileged accounts",
              "Every request authenticated — no anonymous data access",
              "Strict workspace isolation per agency",
              "Encrypted secrets, audit logs and safe URL handling"
            ].map((item, i) => (
              <Reveal key={item} delay={(i % 2) * 0.08}>
                <div className="flex items-start gap-3 rounded-xl border border-slate-200 p-4 dark:border-slate-800">
                  <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600 dark:text-emerald-400" aria-hidden />
                  <p className="text-sm text-slate-700 dark:text-slate-300">{item}</p>
                </div>
              </Reveal>
            ))}
          </div>
          <p className="mt-6 text-center text-xs text-slate-500 dark:text-slate-500">
            See our <Link to={ROUTES.privacy} className="underline hover:text-brand-600">Privacy Policy</Link> and{" "}
            <Link to={ROUTES.terms} className="underline hover:text-brand-600">Terms of Service</Link>.
          </p>
        </Section>

        {/* pricing placeholder (honest) */}
        <div className="bg-slate-50 dark:bg-slate-950/40">
          <Section>
            <SectionHeading
              eyebrow="Pricing"
              title="Simple pricing, coming soon"
              sub="We're finalising plans for Nuavantra Tech. Early agencies get onboarded on a free plan while pricing is being shaped — create your account to reserve your spot."
            />
            <div className="text-center">
              <Link to={ROUTES.signup}>
                <Button size="lg">Create Agency Account</Button>
              </Link>
            </div>
          </Section>
        </div>

        {/* faq */}
        <Section id="faq">
          <SectionHeading eyebrow="FAQ" title="Questions, answered" />
          <div className="mx-auto max-w-3xl divide-y divide-slate-200 rounded-xl border border-slate-200 dark:divide-slate-800 dark:border-slate-800">
            {FAQS.map((f, i) => (
              <div key={f.q}>
                <button
                  className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left text-sm font-semibold text-slate-800 sm:text-base dark:text-slate-200"
                  aria-expanded={openFaq === i}
                  onClick={() => setOpenFaq(openFaq === i ? null : i)}
                >
                  {f.q}
                  <ChevronDown
                    className={cn(
                      "h-5 w-5 shrink-0 text-slate-400 transition-transform",
                      openFaq === i && "rotate-180"
                    )}
                    aria-hidden
                  />
                </button>
                {openFaq === i && (
                  <p className="px-5 pb-5 text-sm leading-relaxed text-slate-600 dark:text-slate-400">
                    {f.a}
                  </p>
                )}
              </div>
            ))}
          </div>
        </Section>

        {/* contact */}
        <div className="bg-slate-50 dark:bg-slate-950/40">
          <Section>
            <div className="card mx-auto max-w-2xl p-8 text-center">
              <Mail className="mx-auto mb-4 h-8 w-8 text-brand-600 dark:text-brand-400" aria-hidden />
              <h2 className="text-2xl font-bold text-slate-900 dark:text-white">Talk to us</h2>
              <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
                Questions about Nuavantra Tech, onboarding your agency, or feedback?
              </p>
              <a
                href="mailto:hello@nuavantra.tech"
                className="mt-5 inline-flex items-center gap-2 rounded-lg bg-brand-600 px-6 py-3 text-sm font-semibold text-white hover:bg-brand-700 focus-ring"
              >
                <Mail className="h-4 w-4" aria-hidden /> hello@nuavantra.tech
              </a>
            </div>
          </Section>
        </div>
      </main>

      {/* footer */}
      <footer className="border-t border-slate-200 dark:border-slate-800">
        <div className="mx-auto max-w-6xl px-4 py-12">
          <div className="flex flex-col items-start justify-between gap-8 sm:flex-row">
            <div>
              <Logo />
              <p className="mt-3 max-w-xs text-sm text-slate-500 dark:text-slate-400">
                The all-in-one platform for digital marketing agencies.
              </p>
            </div>
            <div className="grid grid-cols-2 gap-10 text-sm">
              <div className="space-y-2.5">
                <p className="font-semibold text-slate-900 dark:text-slate-100">Product</p>
                <a href="#features" className="block text-slate-500 hover:text-brand-600 dark:text-slate-400">Features</a>
                <a href="#how" className="block text-slate-500 hover:text-brand-600 dark:text-slate-400">How it works</a>
                <a href="#faq" className="block text-slate-500 hover:text-brand-600 dark:text-slate-400">FAQ</a>
              </div>
              <div className="space-y-2.5">
                <p className="font-semibold text-slate-900 dark:text-slate-100">Account</p>
                <Link to={ROUTES.signup} className="block text-slate-500 hover:text-brand-600 dark:text-slate-400">Create agency</Link>
                <Link to={ROUTES.adminLogin} className="block text-slate-500 hover:text-brand-600 dark:text-slate-400">Admin login</Link>
                <Link to={ROUTES.employeeLogin} className="block text-slate-500 hover:text-brand-600 dark:text-slate-400">Employee login</Link>
              </div>
              <div className="space-y-2.5">
                <p className="font-semibold text-slate-900 dark:text-slate-100">Legal</p>
                <Link to={ROUTES.privacy} className="block text-slate-500 hover:text-brand-600 dark:text-slate-400">Privacy</Link>
                <Link to={ROUTES.terms} className="block text-slate-500 hover:text-brand-600 dark:text-slate-400">Terms</Link>
              </div>
            </div>
          </div>
          <div className="mt-10 flex flex-col items-center justify-between gap-3 border-t border-slate-200 pt-6 text-xs text-slate-500 sm:flex-row dark:border-slate-800 dark:text-slate-400">
            <p>© {new Date().getFullYear()} Nuavantra Tech. All rights reserved.</p>
            <p>Made for agencies that deliver.</p>
          </div>
        </div>
      </footer>
    </div>
  );
}
