import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const LIB_DIR = path.resolve(__dirname, "../src/lib");

/**
 * Lightweight zero-dependency loader that strips TypeScript type syntax from
 * pure utility modules under src/lib/*.ts so Node's native test runner executes
 * the real source files without requiring a build step.
 */
function loadTsUtility(filename) {
  const srcPath = path.join(LIB_DIR, filename);
  const raw = fs.readFileSync(srcPath, "utf8");
  const exportedNames = [];

  const stripped = raw
    .replace(/^import\s+type\s+[\s\S]*?;\s*$/gm, "")
    .replace(/:\s*Record<[^=]+>/g, "")
    .replace(/new Set<[^>]+>/g, "new Set")
    .replace(/<T extends Record<string, unknown>>/g, "")
    .replace(/(\w+)\s*:\s*(?:Borough|Role|Permission|string|number|unknown|boolean|T\[\]|DistrictHotspot\["severity_tier"\]|CorridorReliability\["reliability_grade"\])(?=\s*[,)=])/g, "$1")
    .replace(/\)\s*:\s*(?:string|boolean|number|void)\s*\{/g, ") {")
    .replace(/:\s*string\[\]\s*=/g, " =")
    .replace(/export\s+function\s+(\w+)/g, (_, name) => {
      exportedNames.push(name);
      return `function ${name}`;
    });

  const exportBindings = exportedNames.map((n) => `exports.${n} = ${n};`).join("\n");
  const exports = {};
  const context = vm.createContext({ exports, Set, Number, Object, String });
  vm.runInContext(`${stripped}\n${exportBindings}`, context, { filename: srcPath });
  return exports;
}

const formatters = loadTsUtility("formatters.ts");
const rbac = loadTsUtility("rbac.ts");
const piiExport = loadTsUtility("piiSafeExport.ts");

test("formatters: formatBoroughName and formatBbl handle NYC conventions", () => {
  assert.equal(formatters.formatBoroughName("STATEN ISLAND"), "Staten Island");
  assert.equal(formatters.formatBoroughName("BROOKLYN"), "Brooklyn");
  assert.equal(formatters.formatBbl("5005120045"), "5-00512-0045");
  assert.equal(formatters.formatBbl("invalid"), "invalid");
});

test("formatters: formatPercent and formatHeadwayGap compute accurate strings", () => {
  assert.equal(formatters.formatPercent(0.342, 1), "34.2%");
  assert.equal(formatters.formatPercent(Number.NaN), "0.0%");
  assert.equal(formatters.formatHeadwayGap(14.5, 10.0), "14.5m (+4.5m vs sched)");
  assert.equal(formatters.formatHeadwayGap(8.5, 10.0), "8.5m (-1.5m vs sched)");
  assert.equal(formatters.severityBadgeClass("CRITICAL"), "badge-critical");
  assert.equal(formatters.gradeBadgeClass("F"), "badge-critical");
  assert.equal(formatters.gradeBadgeClass("A"), "badge-low");
});

test("rbac: enforces strict Public Viewer, Nonprofit Caseworker, and Org Admin boundaries", () => {
  assert.equal(rbac.hasPermission("public_viewer", "read:public_analytics"), true);
  assert.equal(rbac.canViewTriageQueue("public_viewer"), false);
  assert.equal(rbac.canExportSanitizedReport("public_viewer"), false);
  assert.equal(rbac.canManageIngestion("public_viewer"), false);

  assert.equal(rbac.canViewTriageQueue("nonprofit_caseworker"), true);
  assert.equal(rbac.canExportSanitizedReport("nonprofit_caseworker"), true);
  assert.equal(rbac.canManageIngestion("nonprofit_caseworker"), false);

  assert.equal(rbac.canViewTriageQueue("org_admin"), true);
  assert.equal(rbac.canExportSanitizedReport("org_admin"), true);
  assert.equal(rbac.canManageIngestion("org_admin"), true);
});

test("piiSafeExport: strips tenant PII while preserving 10-digit BBLs and preventing CSV formula injection", () => {
  const sample =
    "Tenant Maria Morales in Apt 4B called from (718) 555-0142 (mmorales@example.org) about BBL 5005120045.";
  const cleaned = piiExport.redactExportText(sample);

  assert.ok(!cleaned.includes("Maria Morales"));
  assert.ok(!cleaned.includes("Apt 4B"));
  assert.ok(!cleaned.includes("718"));
  assert.ok(!cleaned.includes("mmorales@example.org"));
  assert.ok(cleaned.includes("5005120045"), "10-digit BBL must be preserved");
  assert.equal(piiExport.containsUnredactedPii(cleaned), false);
  assert.equal(piiExport.containsUnredactedPii(sample), true);

  const csv = piiExport.buildPiiSafeCsv([
    {
      bbl: "5005120045",
      summary: "=CMD|' /C calc'!A0 Resident David Chen Unit 2A 917-555-0198",
    },
  ]);
  assert.ok(csv.includes("5005120045"));
  assert.ok(csv.includes("'=CMD"), "CSV formula injection must be neutralized");
  assert.ok(!csv.includes("David Chen"));
  assert.ok(!csv.includes("Unit 2A"));
  assert.ok(!csv.includes("917-555-0198"));
});
