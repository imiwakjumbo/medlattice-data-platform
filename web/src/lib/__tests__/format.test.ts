import { bytes, formatDateTime, integer, percent, reconcile, shortHash } from "../format";

describe("format helpers", () => {
  test("percent renders rates and leaves missing values blank", () => {
    expect(percent(0.305)).toBe("30.5 %");
    expect(percent(1)).toBe("100.0 %");
    expect(percent(null)).toBe("—");
    expect(percent(Number.NaN)).toBe("—");
  });

  test("integer uses grouped formatting", () => {
    expect(integer(10000)).toBe("10,000");
    expect(integer(0)).toBe("0");
    expect(integer(undefined)).toBe("—");
  });

  test("timestamps are shown in UTC", () => {
    expect(formatDateTime("2026-01-05T08:00:00Z")).toBe("2026-01-05 08:00:00 UTC");
    expect(formatDateTime("2026-01-05T10:30:00+02:00")).toBe("2026-01-05 08:30:00 UTC");
    expect(formatDateTime(null)).toBe("—");
  });

  test("hashes and sizes are abbreviated for display", () => {
    expect(shortHash("abcdef0123456789", 8)).toBe("abcdef01…");
    expect(shortHash("abc", 8)).toBe("abc");
    expect(bytes(2048)).toBe("2.0 KB");
    expect(bytes(3 * 1024 * 1024)).toBe("3.00 MB");
  });

  test("dispositions reconcile to the raw count", () => {
    expect(reconcile({ raw: 44, valid: 29, quarantined: 14, review_required: 1, accepted_after_review: 0, rejected_after_review: 0 })).toEqual({ balanced: true, sum: 44 });
    expect(reconcile({ raw: 44, valid: 31, quarantined: 14, review_required: 0, accepted_after_review: 0, rejected_after_review: 0 }).balanced).toBe(false);
  });
});
