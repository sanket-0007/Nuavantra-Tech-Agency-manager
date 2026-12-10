/**
 * Realtime listeners for the two Firestore paths the rules allow (brief §6):
 *  1) presence  — agencyAdmin watches the live team board (read-only)
 *  2) notifications — each user watches their own inbox (read-only)
 * All WRITES stay on the FastAPI backend. Every listener falls back to REST
 * polling when Firebase config/auth is unavailable (unit tests, partial setups)
 * or when the listener errors (e.g. rules denial, network).
 */
import { useEffect, useRef, useState } from "react";
import {
  collection,
  onSnapshot,
  orderBy,
  query,
  where,
  type Unsubscribe
} from "firebase/firestore";
import { getFirebaseFirestore, hasFirebaseConfig, getFirebaseAuth } from "@/lib/firebase";
import { api } from "@/lib/api";

export interface PresenceRow {
  uid: string;
  status: "working" | "paused" | "offline";
  displayName?: string | null;
  taskId?: string | null;
  updatedAt?: string | null;
}

export interface NotificationRow {
  id: string;
  recipientId: string;
  type: string;
  title: string;
  body: string;
  link?: string | null;
  read: boolean;
  createdAt?: string | null;
}

const STALE_MS = 150_000;

/** Derive effective status: stale heartbeats read as offline. */
export function effectiveStatus(
  row: PresenceRow,
  now = Date.now()
): "working" | "paused" | "offline" {
  if (row.status === "offline") return "offline";
  const ts = row.updatedAt ? Date.parse(row.updatedAt) : NaN;
  if (Number.isNaN(ts) || now - ts > STALE_MS) return "offline";
  return row.status;
}

function tryRealtime(subscribe: () => Unsubscribe): Unsubscribe | null {
  if (!hasFirebaseConfig()) return null;
  try {
    const auth = getFirebaseAuth();
    if (!auth.currentUser) return null;
    return subscribe();
  } catch {
    return null;
  }
}

/**
 * Owner's live team board — subscribes to `agencies/{agencyId}/presence`
 * (rules: same-agency agencyAdmin read). Falls back to REST polling.
 */
export function usePresenceBoard(agencyId: string | null | undefined, enabled: boolean) {
  const [rows, setRows] = useState<PresenceRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [source, setSource] = useState<"realtime" | "poll" | "off">("off");

  useEffect(() => {
    if (!enabled || !agencyId) {
      setSource("off");
      return;
    }
    let cancelled = false;
    let unsub: Unsubscribe | null = null;
    let pollTimer: ReturnType<typeof setInterval> | null = null;

    const loadRest = async () => {
      try {
        const data = await api<{ items: PresenceRow[] }>("/presence");
        if (!cancelled) {
          setRows(data.items);
          setSource((s) => (s === "realtime" ? s : "poll"));
          setError(null);
        }
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : "Could not load presence.");
      }
    };

    const startPolling = () => {
      void loadRest();
      pollTimer = setInterval(() => void loadRest(), 15_000);
    };

    unsub = tryRealtime(() => {
      const db = getFirebaseFirestore();
      const col = collection(db, "agencies", agencyId, "presence");
      const stop = onSnapshot(
        col,
        (snap) => {
          if (cancelled) return;
          const next: PresenceRow[] = snap.docs.map((d) => {
            const data = d.data() as Partial<PresenceRow>;
            return { ...(data as PresenceRow), uid: (data.uid as string) || d.id };
          });
          setRows(next);
          setSource("realtime");
          setError(null);
        },
        () => {
          // rules denial / offline → REST fallback (and keep trying)
          stop();
          if (!cancelled && !pollTimer) startPolling();
        }
      );
      return stop;
    });

    if (!unsub) startPolling();

    return () => {
      cancelled = true;
      unsub?.();
      if (pollTimer) clearInterval(pollTimer);
    };
  }, [agencyId, enabled]);

  return { rows, error, source };
}

/**
 * Own notification inbox — subscribes to
 * `agencies/{agencyId}/notifications` filtered to recipientId == own uid
 * (rules: recipient-only read). Falls back to REST polling.
 */
export function useNotifications(agencyId: string | null | undefined) {
  const [items, setItems] = useState<NotificationRow[]>([]);
  const [unread, setUnread] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const unsubRef = useRef<Unsubscribe | null>(null);

  const loadRest = async () => {
    try {
      const data = await api<{ items: NotificationRow[]; unread: number }>(
        "/notifications?limit=30"
      );
      setItems(data.items);
      setUnread(data.unread);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load notifications.");
    }
  };

  useEffect(() => {
    if (!agencyId) return;
    let cancelled = false;
    let pollTimer: ReturnType<typeof setInterval> | null = null;

    const startPolling = () => {
      void loadRest();
      pollTimer = setInterval(() => void loadRest(), 30_000);
    };

    const unsub = tryRealtime(() => {
      const db = getFirebaseFirestore();
      const uid = getFirebaseAuth().currentUser?.uid;
      if (!uid) throw new Error("no-uid");
      const col = collection(db, "agencies", agencyId, "notifications");
      const q = query(
        col,
        where("recipientId", "==", uid),
        orderBy("createdAt", "desc")
      );
      const stop = onSnapshot(
        q,
        (snap) => {
          if (cancelled) return;
          const next: NotificationRow[] = snap.docs.map((d) => ({
            id: d.id,
            ...(d.data() as Omit<NotificationRow, "id">)
          }));
          setItems(next.slice(0, 30));
          setUnread(next.filter((n) => !n.read).length);
          setError(null);
        },
        () => {
          stop();
          if (!cancelled && !pollTimer) startPolling();
        }
      );
      return stop;
    });

    if (!unsub) startPolling();
    unsubRef.current = unsub;

    return () => {
      cancelled = true;
      unsub?.();
      unsubRef.current = null;
      if (pollTimer) clearInterval(pollTimer);
    };
     
  }, [agencyId]);

  const markRead = async (id: string) => {
    await api(`/notifications/${id}/read`, { method: "POST" });
    await loadRest();
  };
  const markAllRead = async () => {
    await api("/notifications/read-all", { method: "POST" });
    await loadRest();
  };

  return { items, unread, error, markRead, markAllRead, refresh: loadRest };
}

/** Employee: set own presence (start / pause / stop) — backend writes only. */
export function useSetPresence() {
  const set = async (status: "working" | "paused" | "offline", taskId?: string) => {
    return api<{ status: string }>("/presence", {
      method: "POST",
      body: { status, taskId: taskId ?? null }
    });
  };
  return { set };
}
