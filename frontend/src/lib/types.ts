/** Shared API response types (Phase 1 surface). */

export type Role = "superAdmin" | "agencyAdmin" | "employee" | "client";

export interface EmployeeSummary {
  uid: string;
  email: string;
  displayName: string | null;
  role: Role;
  jobTitle: string | null;
  status: "active" | "disabled";
  permissions: Record<string, boolean>;
  lastLoginAt: string | null;
  createdAt: string | null;
}

export interface AgencySummary {
  id: string;
  name: string;
  status: "pending" | "active" | "suspended" | "deleted";
  plan: string;
  website: string | null;
  logoUrl: string | null;
  createdAt: string | null;
  limits: { maxEmployees: number; maxClients: number };
}

export interface MeResponse {
  user: EmployeeSummary;
  agency: AgencySummary | null;
  permissions: string[];
  mfaEnabled: boolean;
  mfaRequired: boolean;
}

export interface InviteCreated {
  id: string;
  email: string;
  jobTitle: string | null;
  expiresAt: string | null;
  token: string;
  joinPath: string;
}

export interface InviteSummary {
  id: string;
  email: string;
  displayName: string | null;
  jobTitle: string | null;
  status: "pending" | "used" | "revoked" | "expired";
  createdAt: string | null;
  expiresAt: string | null;
  usedAt: string | null;
}

export interface Paged<T> {
  items: T[];
  nextCursor: string | null;
}

export interface PlatformAgency {
  id: string;
  name: string;
  status: "pending" | "active" | "suspended" | "deleted";
  plan: string;
  ownerId: string;
  ownerEmail: string | null;
  employeeCount: number;
  clientCount: number;
  createdAt: string | null;
  lastActivityAt: string | null;
  internalNotes: string | null;
  suspensionReason: string | null;
}

export interface PlatformSettings {
  id: string;
  manualAgencyApproval: boolean;
  signupsEnabled: boolean;
  maintenanceBannerEnabled: boolean;
  maintenanceBannerMessage: string;
  usageWarningThresholdPct: number;
  defaultServices: string[];
}

export interface UsageSnapshot {
  date: string;
  estimatedReads: number;
  estimatedWrites: number;
  apiRequests: number;
  activeAgencies: number;
  storageBytesEstimate: number;
  hasData: boolean;
}
