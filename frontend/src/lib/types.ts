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

// ---- Phase 2: clients & services ------------------------------------------

export type ClientStatus = "prospect" | "active" | "on_hold" | "churned";

export interface BrandKit {
  logoUrl?: string | null;
  colors?: string[];
  fonts?: string[];
  guidelines?: string;
}

export interface Client {
  id: string;
  name: string;
  status: ClientStatus;
  ownerId?: string | null;
  brandKit: BrandKit;
  notes: string;
  createdAt?: string | null;
  updatedAt?: string | null;
  isDeleted?: boolean;
}

export interface ServiceItem {
  id: string;
  name: string;
  description: string;
  defaultRatePerHour?: number | null;
  status: "active" | "inactive";
  createdAt?: string | null;
  updatedAt?: string | null;
}

// ---- Phase 2: tasks & kanban ------------------------------------------------

export type TaskPriority = "low" | "medium" | "high" | "urgent";

export interface ChecklistItemT {
  id: string;
  text: string;
  done: boolean;
}

export interface TaskCommentT {
  id: string;
  authorUid: string;
  authorName: string;
  body: string;
  createdAt?: string | null;
  editedAt?: string | null;
}

export interface Task {
  id: string;
  title: string;
  description: string;
  statusKey: string;
  position: number;
  clientId?: string | null;
  serviceId?: string | null;
  assigneeUid?: string | null;
  priority: TaskPriority;
  dueDate?: string | null;
  labels: string[];
  checklist: ChecklistItemT[];
  checklistDone: number;
  checklistTotal: number;
  version: number;
  versions: { at: string; by: string; changes: Record<string, string> }[];
  createdBy: string;
  createdAt?: string | null;
  updatedAt?: string | null;
  completedAt?: string | null;
  recurrence?: string | null;
  parentTaskId?: string | null;
  isDeleted?: boolean;
}

export interface BoardStatus {
  key: string;
  label: string;
  color: string;
  position: number;
  system?: boolean;
}

export interface KanbanBoardData {
  board: { statuses: BoardStatus[]; updatedAt?: string | null };
  columns: Record<string, Task[]>;
  total: number;
}

export type ApprovalChannel = "email" | "whatsapp" | "slack" | "meeting" | "other";
export type ApprovalResponse =
  | "pending"
  | "approved"
  | "changes_requested"
  | "no_response";

export interface Approval {
  id: string;
  taskId: string | null;
  clientId: string;
  title: string;
  channel: ApprovalChannel;
  response: ApprovalResponse;
  feedback: string;
  sentAt: string | null;
  respondedAt: string | null;
  createdBy: string;
  createdAt: string | null;
  daysWaiting: number;
  turnaroundDays: number | null;
}

export interface ApprovalStats {
  total: number;
  byResponse: Record<string, number>;
  avgTurnaroundDays: number | null;
  maxTurnaroundDays: number | null;
  pendingCount: number;
  longestPendingDays: number;
  pendingOver3Days: number;
}
