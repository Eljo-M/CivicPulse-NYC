const EMAIL_RE = /\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g;
const PHONE_RE = /(?<!\d)(?:\+?1[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]\d{3}[\s.-]\d{4}(?!\d)/g;
const APT_RE = /\b(?:apt\.?|apartment|unit|suite|ste\.?|rm\.?|room|fl\.?|floor)\s*#?\s*[A-Za-z0-9-]{1,6}\b/gi;
const TENANT_NAME_RE =
  /\b((?:[Tt]enant|[Rr]esident|[Cc]aller|[Cc]ontact|[Cc]omplainant))\s*[:,-]?\s+([A-Z][a-z]+(?:\s+[A-Z][a-z'-]+){1,2})\b/g;

const PRESERVED_KEYS = new Set(["bbl", "unique_key", "violation_id", "triage_id", "route_id"]);

/**
 * Redact tenant PII from export strings while preserving 10-digit NYC BBLs.
 */
export function redactExportText(input: string): string {
  return input
    .replace(EMAIL_RE, "[REDACTED_EMAIL]")
    .replace(PHONE_RE, "[REDACTED_PHONE]")
    .replace(APT_RE, "[REDACTED_UNIT]")
    .replace(TENANT_NAME_RE, "$1 [REDACTED_NAME]");
}

/**
 * Verify that an export payload contains no unredacted emails, formatted phones, or unit numbers.
 */
export function containsUnredactedPii(text: string): boolean {
  EMAIL_RE.lastIndex = 0;
  PHONE_RE.lastIndex = 0;
  APT_RE.lastIndex = 0;
  return EMAIL_RE.test(text) || PHONE_RE.test(text) || APT_RE.test(text);
}

/**
 * Escape CSV cell safely, mitigating spreadsheet formula injection (=, +, -, @).
 */
export function escapeCsvCell(value: unknown): string {
  const raw = value === null || value === undefined ? "" : String(value);
  const formulaSafe = /^[=+\-@]/.test(raw) ? `'${raw}` : raw;
  if (/[",\n\r]/.test(formulaSafe)) {
    return `"${formulaSafe.replace(/"/g, '""')}"`;
  }
  return formulaSafe;
}

/**
 * Serialize an array of flat records into a PII-redacted CSV string.
 */
export function buildPiiSafeCsv<T extends Record<string, unknown>>(rows: T[]): string {
  if (rows.length === 0) {
    return "";
  }
  const headers = Object.keys(rows[0]);
  const lines: string[] = [headers.map(escapeCsvCell).join(",")];

  for (const row of rows) {
    const cells = headers.map((key) => {
      const val = row[key];
      if (typeof val === "string" && !PRESERVED_KEYS.has(key.toLowerCase())) {
        return escapeCsvCell(redactExportText(val));
      }
      return escapeCsvCell(val);
    });
    lines.push(cells.join(","));
  }
  return lines.join("\n");
}
