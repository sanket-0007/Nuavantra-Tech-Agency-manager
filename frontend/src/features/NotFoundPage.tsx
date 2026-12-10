import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { ROUTES } from "@/lib/routes";

export default function NotFoundPage() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 px-4 text-center">
      <p className="text-7xl font-extrabold text-brand-600 dark:text-brand-400">404</p>
      <h1 className="text-xl font-semibold text-slate-900 dark:text-slate-100">
        This page doesn't exist
      </h1>
      <p className="max-w-sm text-sm text-slate-500 dark:text-slate-400">
        The link may be outdated, or the page has moved.
      </p>
      <Link to={ROUTES.landing}>
        <Button>Back to homepage</Button>
      </Link>
    </div>
  );
}
