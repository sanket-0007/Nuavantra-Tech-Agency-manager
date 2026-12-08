/**
 * Firebase web SDK bootstrap — LOGIN ONLY.
 * The browser never reads/writes Firestore directly; all data flows through
 * the FastAPI backend with a Bearer ID token.
 */
import { initializeApp, type FirebaseApp } from "firebase/app";
import { getAuth, connectAuthEmulator, type Auth } from "firebase/auth";
import { connectFirestoreEmulator, getFirestore, type Firestore } from "firebase/firestore";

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

/** True when the Firebase web config is present (realtime available). */
export function hasFirebaseConfig(): boolean {
  return Boolean(config.apiKey);
}

export const API_BASE_URL: string = (
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1"
).replace(/\/$/, "");
