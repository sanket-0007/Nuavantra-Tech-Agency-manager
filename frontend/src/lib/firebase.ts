/**
 * Firebase web SDK bootstrap — LOGIN ONLY.
 * The browser never reads/writes Firestore directly; all data flows through
 * the FastAPI backend with a Bearer ID token.
 */
import { initializeApp, type FirebaseApp } from "firebase/app";
import { getAuth, connectAuthEmulator, type Auth } from "firebase/auth";
import { connectFirestoreEmulator, getFirestore, type Firestore } from "firebase/firestore";
import {
  initializeAppCheck,
  getToken,
  ReCaptchaV3Provider,
  type AppCheck
} from "firebase/app-check";

const config = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY as string,
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN as string,
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID as string,
  storageBucket: import.meta.env.VITE_FIREBASE_STORAGE_BUCKET as string,
  messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID as string,
  appId: import.meta.env.VITE_FIREBASE_APP_ID as string
};

let app: FirebaseApp | null = null;
let auth: Auth | null = null;
let db: Firestore | null = null;

export function getFirebaseApp(): FirebaseApp {
  if (!app) {
    if (!config.apiKey) {
      throw new Error(
        "Missing Firebase configuration. Copy frontend/.env.example to .env.local and fill in the values."
      );
    }
    app = initializeApp(config);
  }
  return app;
}

export function getFirebaseAuth(): Auth {
  if (!auth) {
    auth = getAuth(getFirebaseApp());
    if (import.meta.env.VITE_USE_FIREBASE_EMULATORS === "true") {
      connectAuthEmulator(auth, "http://localhost:9099", { disableWarnings: true });
    }
  }
  return auth;
}

/**
 * Firestore client — used ONLY for the two read-only realtime listener paths
 * (presence board, own notifications). The browser never writes Firestore.
 */
export function getFirebaseFirestore(): Firestore {
  if (!db) {
    db = getFirestore(getFirebaseApp());
    if (import.meta.env.VITE_USE_FIREBASE_EMULATORS === "true") {
      connectFirestoreEmulator(db, "localhost", 8080);
    }
  }
  return db;
}

let appCheck: AppCheck | null = null;
let appCheckTried = false;

/**
 * Firebase App Check (reCAPTCHA v3) — proves requests come from the real
 * app. Initialized lazily when VITE_RECAPTCHA_V3_SITE_KEY is configured;
 * returns null otherwise (dev/emulator). The token rides on every API call
 * as X-Firebase-AppCheck (see api.ts) and is verified backend-side.
 */
export function getAppCheck(): AppCheck | null {
  if (appCheckTried) return appCheck;
  appCheckTried = true;
  const siteKey = import.meta.env.VITE_RECAPTCHA_V3_SITE_KEY as string | undefined;
  if (!siteKey) return null;
  try {
    appCheck = initializeAppCheck(getFirebaseApp(), {
      provider: new ReCaptchaV3Provider(siteKey),
      isTokenAutoRefreshEnabled: true
    });
  } catch {
    appCheck = null;
  }
  return appCheck;
}

/** Current App Check token, or null when App Check is not configured. */
export async function getAppCheckToken(): Promise<string | null> {
  const ac = getAppCheck();
  if (!ac) return null;
  try {
    const result = await getToken(ac);
    return result.token || null;
  } catch {
    return null;
  }
}

/** True when the Firebase web config is present (realtime available). */
export function hasFirebaseConfig(): boolean {
  return Boolean(config.apiKey);
}

export const API_BASE_URL: string = (
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1"
).replace(/\/$/, "");
