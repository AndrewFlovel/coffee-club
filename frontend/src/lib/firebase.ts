import { type FirebaseApp, getApps, initializeApp } from "firebase/app";
import {
  type ActionCodeSettings,
  type Auth,
  GoogleAuthProvider,
  type User,
  createUserWithEmailAndPassword,
  getAuth,
  onAuthStateChanged,
  sendEmailVerification,
  signInWithEmailAndPassword,
  signInWithPopup,
  signOut,
  updateProfile,
} from "firebase/auth";

import type { Language } from "../api/types";

export interface AuthUserSummary {
  uid: string;
  email: string | null;
  displayName: string | null;
  photoURL: string | null;
  emailVerified: boolean;
}

function isPlaceholder(value: string | undefined): boolean {
  if (!value) return true;
  const trimmed = value.trim();
  if (!trimmed) return true;
  return (
    trimmed.startsWith("your-") ||
    trimmed.includes("[project-ref]") ||
    trimmed === "replace-me"
  );
}

export function getFirebaseConfig() {
  const apiKey = import.meta.env.VITE_FIREBASE_API_KEY?.trim() ?? "";
  const authDomain = import.meta.env.VITE_FIREBASE_AUTH_DOMAIN?.trim() ?? "";
  const projectId = import.meta.env.VITE_FIREBASE_PROJECT_ID?.trim() ?? "";
  const appId = import.meta.env.VITE_FIREBASE_APP_ID?.trim() ?? "";

  const configured =
    !isPlaceholder(apiKey) &&
    !isPlaceholder(authDomain) &&
    !isPlaceholder(projectId) &&
    !isPlaceholder(appId);

  return {
    configured,
    options: {
      apiKey,
      authDomain,
      projectId,
      appId,
    },
  };
}

export function isFirebaseConfigured(): boolean {
  return getFirebaseConfig().configured;
}

let cachedAuth: Auth | null = null;

export function getFirebaseAuth(): Auth | null {
  const { configured, options } = getFirebaseConfig();
  if (!configured) return null;
  if (cachedAuth) return cachedAuth;

  const existingApps = getApps();
  const app: FirebaseApp = existingApps.length > 0 ? existingApps[0] : initializeApp(options);
  cachedAuth = getAuth(app);
  return cachedAuth;
}

function toSummary(user: User): AuthUserSummary {
  return {
    uid: user.uid,
    email: user.email,
    displayName: user.displayName,
    photoURL: user.photoURL,
    emailVerified: Boolean(user.emailVerified),
  };
}

function buildVerificationActionSettings(): ActionCodeSettings | undefined {
  if (typeof window === "undefined" || !window.location?.origin) {
    return undefined;
  }
  return {
    url: `${window.location.origin}/login?verified=1`,
  };
}

export function subscribeToAuthState(
  listener: (user: AuthUserSummary | null) => void,
): () => void {
  const auth = getFirebaseAuth();
  if (!auth) {
    listener(null);
    return () => undefined;
  }
  return onAuthStateChanged(auth, (user) => {
    listener(user ? toSummary(user) : null);
  });
}

export async function getCurrentIdToken(forceRefresh = false): Promise<string | null> {
  const auth = getFirebaseAuth();
  const user = auth?.currentUser;
  if (!user) return null;
  return user.getIdToken(forceRefresh);
}

export async function signInWithGoogle(): Promise<void> {
  const auth = getFirebaseAuth();
  if (!auth) throw new Error("Firebase not configured");
  const provider = new GoogleAuthProvider();
  provider.setCustomParameters({ prompt: "select_account" });
  await signInWithPopup(auth, provider);
}

export async function signInWithEmail(email: string, password: string): Promise<void> {
  const auth = getFirebaseAuth();
  if (!auth) throw new Error("Firebase not configured");
  await signInWithEmailAndPassword(auth, email.trim(), password);
}

export async function signUpWithEmail(
  email: string,
  password: string,
  displayName?: string,
  lang: Language = "es",
): Promise<void> {
  const auth = getFirebaseAuth();
  if (!auth) throw new Error("Firebase not configured");
  const cred = await createUserWithEmailAndPassword(auth, email.trim(), password);
  const cleanedName = displayName?.trim();
  if (cleanedName) {
    await updateProfile(cred.user, { displayName: cleanedName });
    await cred.user.getIdToken(true);
  }
  auth.languageCode = lang;
  await sendEmailVerification(cred.user, buildVerificationActionSettings());
}

export async function resendVerificationEmail(lang: Language = "es"): Promise<void> {
  const auth = getFirebaseAuth();
  const user = auth?.currentUser;
  if (!auth || !user) throw new Error("No authenticated user");
  auth.languageCode = lang;
  await sendEmailVerification(user, buildVerificationActionSettings());
}

export async function reloadCurrentUser(): Promise<AuthUserSummary | null> {
  const auth = getFirebaseAuth();
  const user = auth?.currentUser;
  if (!user) return null;
  await user.reload();
  await user.getIdToken(true);
  return toSummary(user);
}

export async function signOutUser(): Promise<void> {
  const auth = getFirebaseAuth();
  if (!auth) return;
  await signOut(auth);
}

export function mapFirebaseAuthErrorKey(err: unknown): string {
  const code =
    typeof err === "object" && err !== null && "code" in err
      ? String((err as { code?: unknown }).code ?? "")
      : "";

  switch (code) {
    case "auth/invalid-credential":
    case "auth/wrong-password":
    case "auth/user-not-found":
    case "auth/invalid-email":
      return "auth.errors.invalidCredential";
    case "auth/email-already-in-use":
      return "auth.errors.emailInUse";
    case "auth/weak-password":
      return "auth.errors.weakPassword";
    case "auth/popup-closed-by-user":
    case "auth/cancelled-popup-request":
      return "auth.errors.popupClosed";
    case "auth/too-many-requests":
      return "auth.errors.tooManyRequests";
    case "auth/network-request-failed":
      return "auth.errors.networkError";
    default:
      return "auth.errors.generic";
  }
}
