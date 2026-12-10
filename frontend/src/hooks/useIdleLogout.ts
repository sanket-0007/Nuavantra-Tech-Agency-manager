/**
 * Idle auto-logout (brief §7): warning at 29 minutes, sign-out at 30 minutes.
 * Pure timer logic → unit tested with fake timers.
 */
import { useEffect, useRef, useState } from "react";

export const IDLE_WARNING_MS = 29 * 60 * 1000;
export const IDLE_LOGOUT_MS = 30 * 60 * 1000;

const ACTIVITY_EVENTS = ["pointerdown", "keydown", "wheel", "touchstart", "visibilitychange"] as const;

export function useIdleLogout(onLogout: () => void, enabled = true): { warning: boolean } {
  const [warning, setWarning] = useState(false);
  const warningFired = useRef(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const warnRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const logoutRef = useRef(onLogout);
  logoutRef.current = onLogout;

  useEffect(() => {
    if (!enabled) return;

    const clear = () => {
      if (timerRef.current) clearTimeout(timerRef.current);
      if (warnRef.current) clearTimeout(warnRef.current);
      timerRef.current = null;
      warnRef.current = null;
      warningFired.current = false;
      setWarning(false);
    };

    const arm = () => {
      clear();
      warnRef.current = setTimeout(() => {
        warningFired.current = true;
        setWarning(true);
      }, IDLE_WARNING_MS);
      timerRef.current = setTimeout(() => {
        logoutRef.current();
      }, IDLE_LOGOUT_MS);
    };

    const onActivity = () => {
      if (warningFired.current) return; // once warned, only logout may fire
      arm();
    };

    arm();
    for (const ev of ACTIVITY_EVENTS) {
      window.addEventListener(ev, onActivity, { passive: true });
    }
    return () => {
      clear();
      for (const ev of ACTIVITY_EVENTS) {
        window.removeEventListener(ev, onActivity);
      }
    };
  }, [enabled]);

  return { warning };
}
