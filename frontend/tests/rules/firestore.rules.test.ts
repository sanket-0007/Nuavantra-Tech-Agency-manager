/**
 * Firestore SECURITY RULES tests — deny-by-default proof.
 *
 * Runs ONLY against the Firestore emulator:
 *   npm run test:rules
 * (requires Java + firebase-tools; GitHub Actions runs this on every PR.)
 *
 * Rules under test (brief §6):
 *   1) agencies/{aid}/presence/{uid}  — read: same agency + role agencyAdmin
 *   2) agencies/{aid}/notifications/* — read: same agency + recipientId == auth.uid
 *   Everything else: denied for anonymous, employee, agencyAdmin and superAdmin.
 */
import {
  assertFails,
  assertSucceeds,
  initializeTestEnvironment,
  type RulesTestEnvironment
} from "@firebase/rules-unit-testing";
import { readFileSync } from "node:fs";
import { doc, getDoc, setDoc, updateDoc, deleteDoc } from "firebase/firestore";
import { afterAll, beforeAll, beforeEach, describe, it } from "vitest";

let env: RulesTestEnvironment;

const AGENCY_A = "agencyA";
const AGENCY_B = "agencyB";

beforeAll(async () => {
  env = await initializeTestEnvironment({
    projectId: "nuavantra-test",
    firestore: {
      rules: readFileSync("../firebase/firestore.rules", "utf8")
    }
  });
});

afterAll(async () => {
  await env.cleanup();
});

beforeEach(async () => {
  await env.clearFirestore();
  // Seed documents directly (admin SDK bypasses rules)
  await env.withSecurityRulesDisabled(async (ctx) => {
    const db = ctx.firestore();
    await setDoc(doc(db, `agencies/${AGENCY_A}/presence/user1`), {
      uid: "user1",
      state: "working",
      taskId: "task1"
    });
    await setDoc(doc(db, `agencies/${AGENCY_B}/presence/user2`), {
      uid: "user2",
      state: "working",
      taskId: "task2"
    });
    await setDoc(doc(db, `agencies/${AGENCY_A}/notifications/n1`), {
      recipientId: "user1",
      type: "task.assigned",
      read: false
    });
    await setDoc(doc(db, `agencies/${AGENCY_A}/notifications/n2`), {
      recipientId: "someone-else",
      type: "task.assigned",
      read: false
    });
    await setDoc(doc(db, `agencies/${AGENCY_A}/clients/c1`), {
      businessName: "Secret Client Co",
      isDeleted: false
    });
    await setDoc(doc(db, `agencies/${AGENCY_A}/settings/general`), { retentionDays: 30 });
    await setDoc(doc(db, "platformSettings/global"), { signupsEnabled: true });
  });
});

const anonymous = () => env.unauthenticatedContext().firestore();
const ownerA = () =>
  env.authenticatedContext("ownerA", { role: "agencyAdmin", agencyId: AGENCY_A }).firestore();
const employeeA = () =>
  env.authenticatedContext("user1", { role: "employee", agencyId: AGENCY_A }).firestore();
const ownerB = () =>
  env.authenticatedContext("ownerB", { role: "agencyAdmin", agencyId: AGENCY_B }).firestore();
const superAdmin = () =>
  env.authenticatedContext("root", { role: "superAdmin", agencyId: null }).firestore();

describe("deny by default", () => {
  it("anonymous cannot read anything", async () => {
    await assertFails(getDoc(doc(anonymous(), `agencies/${AGENCY_A}/clients/c1`)));
    await assertFails(getDoc(doc(anonymous(), `agencies/${AGENCY_A}/presence/user1`)));
    await assertFails(getDoc(doc(anonymous(), `agencies/${AGENCY_A}/notifications/n1`)));
    await assertFails(getDoc(doc(anonymous(), "platformSettings/global")));
  });

  it("anonymous cannot write anything", async () => {
    await assertFails(
      setDoc(doc(anonymous(), `agencies/${AGENCY_A}/clients/c2`), { businessName: "x" })
    );
    await assertFails(
      setDoc(doc(anonymous(), `agencies/${AGENCY_A}/presence/user1`), { state: "hacked" })
    );
    await assertFails(setDoc(doc(anonymous(), "platformSettings/global"), { signupsEnabled: false }));
  });

  it("agencyAdmin cannot read private client content directly (backend only)", async () => {
    await assertFails(getDoc(doc(ownerA(), `agencies/${AGENCY_A}/clients/c1`)));
    await assertFails(getDoc(doc(ownerA(), `agencies/${AGENCY_A}/settings/general`)));
  });

  it("superAdmin cannot read an agency's private content either", async () => {
    await assertFails(getDoc(doc(superAdmin(), `agencies/${AGENCY_A}/clients/c1`)));
    await assertFails(getDoc(doc(superAdmin(), `agencies/${AGENCY_A}/presence/user1`)));
    await assertFails(getDoc(doc(superAdmin(), "platformSettings/global")));
  });

  it("no role can write anywhere", async () => {
    await assertFails(
      setDoc(doc(ownerA(), `agencies/${AGENCY_A}/presence/ownerA`), { state: "fake" })
    );
    await assertFails(
      updateDoc(doc(employeeA(), `agencies/${AGENCY_A}/notifications/n1`), { read: true })
    );
    await assertFails(deleteDoc(doc(ownerA(), `agencies/${AGENCY_A}/clients/c1`)));
  });
});

describe("presence realtime read (allowed path #1)", () => {
  it("agencyAdmin can read presence in OWN agency", async () => {
    await assertSucceeds(getDoc(doc(ownerA(), `agencies/${AGENCY_A}/presence/user1`)));
  });

  it("agencyAdmin CANNOT read presence of ANOTHER agency", async () => {
    await assertFails(getDoc(doc(ownerA(), `agencies/${AGENCY_B}/presence/user2`)));
    await assertFails(getDoc(doc(ownerB(), `agencies/${AGENCY_A}/presence/user1`)));
  });

  it("employee cannot read the live team board", async () => {
    await assertFails(getDoc(doc(employeeA(), `agencies/${AGENCY_A}/presence/user1`)));
  });
});

describe("notifications realtime read (allowed path #2)", () => {
  it("recipient can read their own notification", async () => {
    await assertSucceeds(getDoc(doc(employeeA(), `agencies/${AGENCY_A}/notifications/n1`)));
  });

  it("recipient cannot read someone else's notification", async () => {
    await assertFails(getDoc(doc(employeeA(), `agencies/${AGENCY_A}/notifications/n2`)));
  });

  it("claims with wrong agencyId cannot read notifications", async () => {
    const intruder = env
      .authenticatedContext("user1", { role: "employee", agencyId: AGENCY_B })
      .firestore();
    await assertFails(getDoc(doc(intruder, `agencies/${AGENCY_A}/notifications/n1`)));
  });

  it("notifications cannot be written by any client", async () => {
    await assertFails(
      setDoc(doc(employeeA(), `agencies/${AGENCY_A}/notifications/fake`), {
        recipientId: "user1",
        type: "forged"
      })
    );
  });
});

// ---- Phase 3: approvals collection ------------------------------------------
// Approvals are backend-only (Admin SDK), like clients/settings: NO browser
// client — not even the owner — reads or writes them directly.

describe("approvals: deny-by-default, backend-only", () => {
  const APPROVAL = {
    title: "Homepage v2",
    clientId: "c1",
    taskId: null,
    channel: "email",
    response: "pending",
    feedback: "",
    sentAt: "2026-12-01T00:00:00+00:00",
    createdAt: "2026-12-01T00:00:00+00:00",
    updatedAt: "2026-12-01T00:00:00+00:00",
    schemaVersion: 1
  };
  const approvalPath = `agencies/${AGENCY_A}/approvals/ap1`;

  it("anonymous cannot read or write approvals", async () => {
    await assertFails(getDoc(doc(anonymous(), approvalPath)));
    await assertFails(anonymous().doc(approvalPath).set(APPROVAL));
  });

  it("employee cannot read or write approvals", async () => {
    await assertFails(getDoc(doc(employeeA(), approvalPath)));
    await assertFails(employeeA().doc(approvalPath).set(APPROVAL));
    await assertFails(employeeA().doc(approvalPath).update({ response: "approved" }));
    await assertFails(employeeA().doc(approvalPath).delete());
  });

  it("agency owner cannot touch approvals from the browser either (backend only)", async () => {
    await assertFails(getDoc(doc(ownerA(), approvalPath)));
    await assertFails(ownerA().doc(approvalPath).set(APPROVAL));
    await assertFails(ownerA().doc(approvalPath).update({ response: "approved" }));
    await assertFails(ownerA().doc(approvalPath).delete());
  });

  it("owner of another agency cannot touch approvals", async () => {
    await assertFails(getDoc(doc(ownerB(), approvalPath)));
    await assertFails(ownerB().doc(approvalPath).set(APPROVAL));
  });

  it("superAdmin cannot read approvals directly either", async () => {
    await assertFails(getDoc(doc(superAdmin(), approvalPath)));
  });
});

// ---- Phase 3: metrics collection --------------------------------------------
// Metrics are backend-only (Admin SDK) like approvals — no browser access.

describe("metrics: deny-by-default, backend-only", () => {
  const METRIC = {
    clientId: "c1",
    platform: "meta_ads",
    category: "ad",
    date: "2026-12-01",
    counters: { impressions: 100, clicks: 5, spend: 2.5 },
    rowHash: "abc123",
    source: "csv",
    createdBy: "root",
    createdAt: "2026-12-01T00:00:00+00:00",
    schemaVersion: 1
  };
  const metricPath = `agencies/${AGENCY_A}/metrics/m1`;

  it("anonymous cannot read or write metrics", async () => {
    await assertFails(getDoc(doc(anonymous(), metricPath)));
    await assertFails(anonymous().doc(metricPath).set(METRIC));
  });

  it("employee cannot touch metrics directly (backend API only)", async () => {
    await assertFails(getDoc(doc(employeeA(), metricPath)));
    await assertFails(employeeA().doc(metricPath).set(METRIC));
    await assertFails(employeeA().doc(metricPath).update({ counters: { clicks: 999 } }));
    await assertFails(employeeA().doc(metricPath).delete());
  });

  it("agency owner cannot touch metrics from the browser either", async () => {
    await assertFails(getDoc(doc(ownerA(), metricPath)));
    await assertFails(ownerA().doc(metricPath).set(METRIC));
    await assertFails(ownerA().doc(metricPath).delete());
  });

  it("other-agency owner and superAdmin cannot read metrics", async () => {
    await assertFails(getDoc(doc(ownerB(), metricPath)));
    await assertFails(getDoc(doc(superAdmin(), metricPath)));
  });
});

// ---- Phase 3: daily reports + time entries ----------------------------------
// Both are backend-only (Admin SDK): even the author's browser never reads or
// writes them directly — everything flows through the FastAPI author checks.

describe("dailyReports: deny-by-default, backend-only", () => {
  const REPORT = {
    authorUid: "user1",
    date: "2026-12-08",
    content: "Shipped the landing page",
    clientId: null,
    reviewComment: "",
    reviewedBy: null,
    reviewedAt: null,
    createdAt: "2026-12-08T18:00:00+00:00",
    updatedAt: "2026-12-08T18:00:00+00:00",
    schemaVersion: 1
  };
  const path = `agencies/${AGENCY_A}/dailyReports/r1`;

  it("author employee cannot touch their own report directly", async () => {
    await assertFails(getDoc(doc(employeeA(), path)));
    await assertFails(employeeA().doc(path).set(REPORT));
    await assertFails(employeeA().doc(path).update({ content: "edited" }));
    await assertFails(employeeA().doc(path).delete());
  });

  it("owner, other agency and anonymous are all denied", async () => {
    await assertFails(getDoc(doc(ownerA(), path)));
    await assertFails(ownerA().doc(path).set(REPORT));
    await assertFails(getDoc(doc(ownerB(), path)));
    await assertFails(getDoc(doc(anonymous(), path)));
    await assertFails(anonymous().doc(path).set(REPORT));
  });
});

describe("timeEntries: deny-by-default, backend-only", () => {
  const ENTRY = {
    uid: "user1",
    date: "2026-12-08",
    hours: 2.5,
    note: "Kanban polish",
    clientId: null,
    taskId: null,
    createdAt: "2026-12-08T18:00:00+00:00",
    updatedAt: "2026-12-08T18:00:00+00:00",
    schemaVersion: 1
  };
  const path = `agencies/${AGENCY_A}/timeEntries/t1`;

  it("employee cannot log or read time directly", async () => {
    await assertFails(getDoc(doc(employeeA(), path)));
    await assertFails(employeeA().doc(path).set(ENTRY));
    await assertFails(employeeA().doc(path).update({ hours: 99 }));
    await assertFails(employeeA().doc(path).delete());
  });

  it("owner, other agency and anonymous are all denied", async () => {
    await assertFails(getDoc(doc(ownerA(), path)));
    await assertFails(ownerA().doc(path).set(ENTRY));
    await assertFails(getDoc(doc(ownerB(), path)));
    await assertFails(getDoc(doc(anonymous(), path)));
  });
});

describe("stats/current: deny-by-default, backend-only aggregates", () => {
  const path = `agencies/${AGENCY_A}/stats/current`;
  const STATS = {
    totalClients: 3,
    totalTasks: 7,
    tasksByStatus: { todo: 4, in_progress: 2, done: 1 },
    updatedAt: "2026-12-08T18:00:00+00:00",
    schemaVersion: 1
  };

  it("seeds an aggregate doc (admin SDK bypasses rules)", async () => {
    await env.withSecurityRulesDisabled(async (ctx) => {
      await setDoc(doc(ctx.firestore(), path), STATS);
    });
    await env.withSecurityRulesDisabled(async (ctx) => {
      const snap = await ctx.firestore().doc(path).get();
      expect(snap.exists).toBe(true);
    });
  });

  it("employee cannot read or write the stats doc", async () => {
    await env.withSecurityRulesDisabled(async (ctx) => {
      await setDoc(doc(ctx.firestore(), path), STATS);
    });
    await assertFails(getDoc(doc(employeeA(), path)));
    await assertFails(employeeA().doc(path).set({ totalTasks: 999 }));
    await assertFails(employeeA().doc(path).update({ totalTasks: 999 }));
    await assertFails(employeeA().doc(path).delete());
  });

  it("agency owner cannot touch stats from the browser either (backend API only)", async () => {
    await env.withSecurityRulesDisabled(async (ctx) => {
      await setDoc(doc(ctx.firestore(), path), STATS);
    });
    await assertFails(getDoc(doc(ownerA(), path)));
    await assertFails(ownerA().doc(path).set({ totalTasks: 0 }));
    await assertFails(ownerA().doc(path).delete());
  });

  it("other-agency owner and superAdmin are denied too", async () => {
    await env.withSecurityRulesDisabled(async (ctx) => {
      await setDoc(doc(ctx.firestore(), path), STATS);
    });
    await assertFails(getDoc(doc(ownerB(), path)));
    await assertFails(getDoc(doc(superAdmin(), path)));
    await assertFails(getDoc(doc(anonymous(), path)));
  });

  it("a different agency cannot overwrite A's stats", async () => {
    await env.withSecurityRulesDisabled(async (ctx) => {
      await setDoc(doc(ctx.firestore(), path), STATS);
    });
    await assertFails(ownerB().doc(path).set({ totalTasks: 0 }));
  });
});

describe("invoices: deny-by-default, backend-only finance data", () => {
  const path = `agencies/${AGENCY_A}/invoices/inv1`;
  const INVOICE = {
    clientId: "c1",
    amount: 1500,
    issueDate: "2026-12-01",
    dueDate: "2026-12-31",
    status: "sent",
    notes: "",
    schemaVersion: 1
  };

  async function seed() {
    await env.withSecurityRulesDisabled(async (ctx) => {
      await setDoc(doc(ctx.firestore(), path), INVOICE);
    });
  }

  it("employee cannot read or write invoices", async () => {
    await seed();
    await assertFails(getDoc(doc(employeeA(), path)));
    await assertFails(employeeA().doc(path).set(INVOICE));
    await assertFails(employeeA().doc(path).update({ amount: 1 }));
    await assertFails(employeeA().doc(path).delete());
  });

  it("agency owner cannot touch invoices from the browser (finance API only)", async () => {
    await seed();
    await assertFails(getDoc(doc(ownerA(), path)));
    await assertFails(ownerA().doc(path).set(INVOICE));
    await assertFails(ownerA().doc(path).delete());
  });

  it("other agency, superAdmin and anonymous are denied", async () => {
    await seed();
    await assertFails(getDoc(doc(ownerB(), path)));
    await assertFails(getDoc(doc(superAdmin(), path)));
    await assertFails(getDoc(doc(anonymous(), path)));
  });

  it("a different agency cannot create invoices under agency A", async () => {
    await assertFails(ownerB().doc(path).set(INVOICE));
    await assertFails(anonymous().doc(path).set(INVOICE));
  });
});

describe("monthlyReports: deny-by-default, backend-only plan docs", () => {
  const path = `agencies/${AGENCY_A}/monthlyReports/c1_2026-12`;
  const PLAN = { clientId: "c1", month: "2026-12", plan: "Launch retargeting.", schemaVersion: 1 };

  async function seed() {
    await env.withSecurityRulesDisabled(async (ctx) => {
      await setDoc(doc(ctx.firestore(), path), PLAN);
    });
  }

  it("employee, owner, other agency, superAdmin and anonymous are all denied", async () => {
    await seed();
    await assertFails(getDoc(doc(employeeA(), path)));
    await assertFails(getDoc(doc(ownerA(), path)));
    await assertFails(getDoc(doc(ownerB(), path)));
    await assertFails(getDoc(doc(superAdmin(), path)));
    await assertFails(getDoc(doc(anonymous(), path)));
  });

  it("no client can write or delete a plan doc", async () => {
    await seed();
    await assertFails(ownerA().doc(path).set({ plan: "hacked" }));
    await assertFails(ownerA().doc(path).update({ plan: "hacked" }));
    await assertFails(ownerA().doc(path).delete());
    await assertFails(anonymous().doc(path).set(PLAN));
  });
});

describe("activityLogs: deny-by-default (backend-written audit trail only)", () => {
  const path = `agencies/${AGENCY_A}/activityLogs/log1`;
  const ENTRY = { action: "task.created", actorUid: "u1", entityType: "task", entityId: "t1" };

  async function seed() {
    await env.withSecurityRulesDisabled(async (ctx) => {
      await setDoc(doc(ctx.firestore(), path), ENTRY);
    });
  }

  it("nobody can read the trail from a browser", async () => {
    await seed();
    await assertFails(getDoc(doc(ownerA(), path)));
    await assertFails(getDoc(doc(employeeA(), path)));
    await assertFails(getDoc(doc(superAdmin(), path)));
    await assertFails(getDoc(doc(anonymous(), path)));
  });

  it("nobody can write, update or delete a log entry", async () => {
    await seed();
    await assertFails(ownerA().doc(path).set({ ...ENTRY, action: "forged" }));
    await assertFails(employeeA().doc(path).update({ action: "forged" }));
    await assertFails(ownerA().doc(path).delete());
    await assertFails(anonymous().doc(path).set(ENTRY));
  });
});
