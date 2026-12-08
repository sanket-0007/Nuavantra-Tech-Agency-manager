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
