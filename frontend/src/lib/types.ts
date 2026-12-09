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
  maxEmployees: number | null;
  maxClients: number | null;
}

export interface PlatformSettings {
  id: string;
  manualAgencyApproval: boolean;
  signupsEnabled: boolean;
  maintenanceBannerEnabled: boolean;
  maintenanceBannerMessage: string;
  usageWarningThresholdPct: number;
  defaultServices: string[];
  defaultTemplates: string[];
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

export interface PlatformDashboard {
  agencies: { active: number; pending: number; suspended: number; deleted: number; total: number };
  signupsPerWeek: { weekOf: string; count: number }[];
  users: { total: number; disabled: number };
  clientsTotal: number;
  tasksTotal: number;
  usage: UsageSnapshot | null;
  freePlanLimits: { readsPerDay?: number; writesPerDay?: number };
  usageWarnings: { level: "warning" | "critical"; code: string; message: string }[];
  generatedAt: string | null;
}

export interface PlatformUser {
  uid: string;
  email: string;
  displayName: string | null;
  role: string | null;
  agencyId: string | null;
  agencyName: string | null;
  disabled: boolean;
  createdAt: string | null;
}

export interface Announcement {
  id: string;
  title: string;
  body: string;
  enabled: boolean;
  createdAt: string | null;
  createdBy: string | null;
  updatedAt: string | null;
}

export interface PlatformAgencyLimits {
  plan?: string;
  maxEmployees?: number;
  maxClients?: number;
}

// ---- Phase 2: clients & services ------------------------------------------

export type ClientStatus = "prospect" | "active" | "on_hold" | "churned";

export interface BrandKit {
  logoUrl?: string | null;
  colors?: string[];
  fonts?: string[];
  guidelines?: string;
}

export interface LiveLink {
  id: string;
  label: string;
  url: string;
  kind: string;
  addedBy?: string | null;
  addedAt?: string | null;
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
  liveLinks?: LiveLink[];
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

export interface MetricCounters {
  impressions: number;
  clicks: number;
  spend: number;
  conversions: number;
  leads: number;
  revenue: number;
  sessions: number;
}

export interface MetricRatios {
  ctr: number | null;
  cpc: number | null;
  cpm: number | null;
  cpl: number | null;
  roas: number | null;
}

export interface MetricRow {
  id: string;
  clientId: string;
  platform: string;
  category: string;
  date: string;
  counters: MetricCounters;
  ratios: MetricRatios;
  source: string;
  importBatchId: string | null;
  createdBy: string;
  createdAt: string | null;
}

export interface MetricTrendPoint extends Partial<MetricCounters> {
  period: string;
  ctr?: number | null;
  cpc?: number | null;
  cpm?: number | null;
  cpl?: number | null;
  roas?: number | null;
}

export interface MetricAggregate {
  trend: MetricTrendPoint[];
  byPlatform: ({ platform: string } & MetricTrendPoint)[];
  monthOverMonth: {
    month: string;
    totals: MetricTrendPoint;
    momChangePct?: Record<string, number | null>;
  }[];
  rowsScanned: number;
}

export interface CsvPreviewResult {
  dryRun: boolean;
  valid: boolean;
  headers: string[];
  mapping: Record<string, string>;
  rowCount: number;
  errorCount: number;
  errors: string[];
  warnings: string[];
  sample: Record<string, string | number>[];
  maxRows: number;
  maxBytes: number;
}

export interface CsvImportResult {
  dryRun: boolean;
  batchId?: string;
  imported?: number;
  skippedDuplicates?: number;
  warnings?: string[];
  headers?: string[];
  mapping?: Record<string, string>;
  rowCount?: number;
}

export interface DailyReport {
  id: string;
  authorUid: string;
  date: string;
  content: string;
  clientId: string | null;
  reviewComment: string;
  reviewedBy: string | null;
  reviewedAt: string | null;
  status: "awaiting_review" | "reviewed";
  createdAt: string | null;
  updatedAt: string | null;
}

export interface TimeEntry {
  id: string;
  uid: string;
  date: string;
  hours: number;
  note: string;
  clientId: string | null;
  taskId: string | null;
  createdAt: string | null;
  updatedAt: string | null;
}

/* ---------------------------------------------------- admin overview (§17.4) */

export interface OverviewCards {
  totalClients: number;
  activeClients: number;
  totalTasks: number;
  tasksInProgress: number;
  completedThisWeek: number;
  spendThisMonth: number;
  hoursThisMonth: number;
  overdueTasks: number;
  awaitingApproval: number;
  employeesWorkingNow: number;
}

export interface OverviewTaskBrief {
  id: string;
  title: string;
  clientId: string | null;
  assigneeUid: string | null;
  statusKey: string;
  dueDate: string | null;
  priority: string;
}

/** One append-only entry from the agency activity trail. */
export interface ActivityLogEntry {
  id: string;
  agencyId: string;
  action: string;
  actorUid?: string;
  actorEmail?: string;
  entityType?: string;
  entityId?: string;
  createdAt: string;
  /** Free-form detail written by the backend (diffs, ids, amounts …). */
  [key: string]: unknown;
}

export interface AdminOverview {
  cards: OverviewCards;
  charts: {
    tasksByStatus: { key: string; label: string; count: number }[];
    workload: { uid: string; name: string; activeTasks: number }[];
    clientProgress: { clientId: string; name: string; completed: number; total: number }[];
    monthly: {
      month: string | null;
      impressions: number;
      clicks: number;
      leads: number;
      spend: number;
    }[];
    approvals: { byResponse: Record<string, number>; avgTurnaroundDays: number | null };
  };
  alerts: {
    overdueTasks: OverviewTaskBrief[];
    staleApprovals: {
      id: string;
      title: string;
      clientId: string | null;
      daysWaiting: number;
      channel: string;
    }[];
    idleEmployees: { uid: string; name: string; state: string; updatedAt: string | null }[];
    inactiveClients: { clientId: string; name: string }[];
    missingReports: { uid: string; name: string }[];
  };
  teamBoard: {
    uid: string;
    name: string;
    state: string;
    taskId: string | null;
    taskTitle: string | null;
    clientName: string | null;
    statusKey: string | null;
    updatedAt: string | null;
    fresh: boolean;
  }[];
  generatedAt: string;
  statsUpdatedAt: string | null;
}
