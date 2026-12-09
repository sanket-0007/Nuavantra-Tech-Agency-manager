/**
 * Auth state: Firebase sign-in/out + backend profile (RBAC claims, MFA gate).
 * The ID token lives in memory (Firebase handles its own session persistence);
 * we never store tokens in localStorage ourselves.
 */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode
} from "react";
import {
  createUserWithEmailAndPassword,
  onIdTokenChanged,
  sendEmailVerification,
  signInWithEmailAndPassword,
  signOut as fbSignOut,
  updateProfile,
  type User
} from "firebase/auth";
import { ApiError, api } from "@/lib/api";
import { getFirebaseAuth } from "@/lib/firebase";
import type { MeResponse, Role } from "@/lib/types";

interface Claims {
  role: Role | null;
  agencyId: string | null;
}

interface AuthContextValue {
  initializing: boolean;
  user: User | null;
  claims: Claims;
  emailVerified: boolean;
  me: MeResponse | null;
  meError: ApiError | null;
  loadingMe: boolean;
  signUp: (email: string, password: string, displayName: string) => Promise<User>;
  signIn: (email: string, password: string) => Promise<User>;
  resendVerification: () => Promise<void>;
  reloadUser: () => Promise<User | null>;
  loadMe: (opts?: { forceRefresh?: boolean }) => Promise<MeResponse | null>;
  completeRegistration: (input: {
    agencyName: string;
    displayName?: string;
    website?: string;
  }) => Promise<MeResponse>;
  acceptInvite: (token: string, displayName?: string) => Promise<MeResponse>;
  challengeMfa: (code: string) => Promise<void>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [initializing, setInitializing] = useState(true);
  const [user, setUser] = useState<User | null>(null);
  const [claims, setClaims] = useState<Claims>({ role: null, agencyId: null });
  const [me, setMe] = useState<MeResponse | null>(null);
  const [meError, setMeError] = useState<ApiError | null>(null);
  const [loadingMe, setLoadingMe] = useState(false);

  const applyIdToken = useCallback(async (u: User | null) => {
    if (!u) {
      setClaims({ role: null, agencyId: null });
      return;
    }
    const result = await u.getIdTokenResult();
    const c = result.claims;
    setClaims({
      role: (c.role as Role | undefined) ?? null,
      agencyId: (c.agencyId as string | undefined) ?? null
    });
  }, []);

  const loadMe = useCallback(async (opts?: { forceRefresh?: boolean }) => {
    setLoadingMe(true);
    try {
      const data = await api<MeResponse>("/auth/me", {
        forceRefresh: opts?.forceRefresh
      });
      setMe(data);
      setMeError(null);
      return data;
    } catch (e) {
      setMe(null);
      setMeError(e instanceof ApiError ? e : new ApiError("UNKNOWN_ERROR", "Something went wrong.", 0));
      return null;
    } finally {
      setLoadingMe(false);
    }
  }, []);

  useEffect(() => {
    const auth = getFirebaseAuth();
    const unsub = onIdTokenChanged(auth, async (u) => {
      setUser(u);
      await applyIdToken(u);
      if (u) {
        await loadMe();
      } else {
        setMe(null);
        setMeError(null);
      }
      setInitializing(false);
    });
    return () => unsub();
  }, [applyIdToken, loadMe]);

  const signUp = useCallback(async (email: string, password: string, displayName: string) => {
    const cred = await createUserWithEmailAndPassword(getFirebaseAuth(), email, password);
    await updateProfile(cred.user, { displayName });
    await sendEmailVerification(cred.user);
    await applyIdToken(cred.user);
    return cred.user;
  }, [applyIdToken]);

  const signIn = useCallback(async (email: string, password: string) => {
    const cred = await signInWithEmailAndPassword(getFirebaseAuth(), email, password);
    await applyIdToken(cred.user);
    return cred.user;
  }, [applyIdToken]);

  const reloadUser = useCallback(async () => {
    const u = getFirebaseAuth().currentUser;
    if (!u) return null;
    await u.reload();
    const refreshed = getFirebaseAuth().currentUser;
    await applyIdToken(refreshed);
    return refreshed;
  }, [applyIdToken]);

  const resendVerification = useCallback(async () => {
    const u = getFirebaseAuth().currentUser;
    if (!u) throw new ApiError("NO_USER", "Please sign in first.", 401);
    await sendEmailVerification(u);
  }, []);

  const completeRegistration = useCallback(
    async (input: { agencyName: string; displayName?: string; website?: string }) => {
      const data = await api<MeResponse>(
        "/auth/register-agency",
        {
          method: "POST",
          body: {
            agencyName: input.agencyName,
            displayName: input.displayName,
            website: input.website || undefined,
            tosAccepted: true
          },
          forceRefresh: true
        }
      );
      setMe(data);
      setMeError(null);
      // The backend just wrote custom claims — mint a FRESH token so both the
      // in-memory claims and the persisted token carry the new role (otherwise
      // a page reload lands back on "Complete your agency setup").
      await getFirebaseAuth().currentUser?.getIdToken(true);
      await applyIdToken(getFirebaseAuth().currentUser);
      return data;
    },
    [applyIdToken]
  );

  const acceptInvite = useCallback(
    async (token: string, displayName?: string) => {
      const data = await api<MeResponse>(
        "/auth/accept-invite",
        { method: "POST", body: { token, displayName: displayName || null }, forceRefresh: true }
      );
      setMe(data);
      setMeError(null);
      // Same as register-agency: claims were just written server-side.
      await getFirebaseAuth().currentUser?.getIdToken(true);
      await applyIdToken(getFirebaseAuth().currentUser);
      return data;
    },
    [applyIdToken]
  );

  const challengeMfa = useCallback(
    async (code: string) => {
      await api("/auth/mfa/challenge", { method: "POST", body: { code } });
      await loadMe({ forceRefresh: true });
    },
    [loadMe]
  );

  const signOut = useCallback(async () => {
    try {
      await api("/auth/logout-event", { method: "POST", body: { client: "web" } });
    } catch {
      // best effort — local sign-out must always proceed
    }
    await fbSignOut(getFirebaseAuth());
    setMe(null);
    setMeError(null);
    setClaims({ role: null, agencyId: null });
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      initializing,
      user,
      claims,
      emailVerified: !!user?.emailVerified,
      me,
      meError,
      loadingMe,
      signUp,
      signIn,
      resendVerification,
      reloadUser,
      loadMe,
      completeRegistration,
      acceptInvite,
      challengeMfa,
      signOut
    }),
    [
      initializing,
      user,
      claims,
      me,
      meError,
      loadingMe,
      signUp,
      signIn,
      resendVerification,
      reloadUser,
      loadMe,
      completeRegistration,
      acceptInvite,
      challengeMfa,
      signOut
    ]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
