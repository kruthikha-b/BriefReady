import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { describe, it } from "node:test";
import { fileURLToPath } from "node:url";

import {
  ApiError,
  MAX_REQUEST_CHARS,
  analyzeRequest,
  fetchHealth,
} from "../src/services/api.js";
import {
  briefStateReducer,
  createInitialBriefState,
} from "../src/hooks/useBriefState.js";
import {
  UNRESOLVED_TEXT,
  buildBriefPdfDocument,
  buildPdfFilename,
  buildTextSegments,
  copyTextToClipboard,
  exportBriefToPdf,
  formatBriefSectionText,
  formatCompleteBriefText,
  formatQuestionText,
  formatScopeConfirmationText,
  verifyQuoteOffset,
} from "../src/utils/index.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const MOCK_PATH = path.resolve(__dirname, "../../docs/mock-response.json");

function loadMock() {
  return JSON.parse(fs.readFileSync(MOCK_PATH, "utf-8"));
}

class FakeJsPDF {
  constructor() {
    this.pages = 1;
    this.lines = [];
    this.savedAs = null;
    this.internal = {
      pageSize: {
        getWidth: () => 595,
        getHeight: () => 842,
      },
    };
  }
  setFont() {}
  setFontSize() {}
  setTextColor() {}
  setDrawColor() {}
  line() {}
  addPage() {
    this.pages += 1;
  }
  splitTextToSize(text) {
    return String(text || "").split("\n");
  }
  text(line) {
    this.lines.push(String(line));
  }
  save(filename) {
    this.savedAs = filename;
  }
}

describe("briefStateReducer & manual edit provenance", () => {
  it("tracks manual brief edits while preserving original_request_text", () => {
    const mock = loadMock();
    const originalText = mock.original_request_text;
    let state = createInitialBriefState(mock);

    state = briefStateReducer(state, {
      type: "UPDATE_BRIEF_SECTION",
      sectionKey: "budget",
      value: "$10,000 USD hard cap confirmed via call",
      status: "Confirmed",
      editedBy: "sulakshana",
      editedAt: "2026-12-30T10:00:00Z",
      note: "Updated after client call",
    });

    assert.equal(state.analysis.original_request_text, originalText);
    assert.equal(state.analysis.structured_brief.budget.value, "$10,000 USD hard cap confirmed via call");
    assert.equal(state.analysis.structured_brief.budget.edit_provenance.source, "manual_edit");
    assert.equal(state.analysis.provenance.manual_edits_present, true);
    assert.ok(
      state.analysis.provenance.edit_history.some(
        (e) => e.target_path === "structured_brief.budget.value"
      )
    );
  });

  it("enforces 'To be confirmed' value for unresolved brief sections", () => {
    const mock = loadMock();
    let state = createInitialBriefState(mock);
    state = briefStateReducer(state, {
      type: "UPDATE_BRIEF_SECTION",
      sectionKey: "timeline",
      value: "3 weeks tentative",
      status: "To be confirmed",
      editedBy: "sulakshana",
    });
    assert.equal(state.analysis.structured_brief.timeline.status, "To be confirmed");
    assert.equal(state.analysis.structured_brief.timeline.value, UNRESOLVED_TEXT);
  });

  it("preserves original evidence quotes and prevents semantic_verified inflation on requirement edits", () => {
    const mock = loadMock();
    const originalEvidence = JSON.stringify(mock.requirements[0].evidence);
    let state = createInitialBriefState(mock);

    state = briefStateReducer(state, {
      type: "UPDATE_REQUIREMENT",
      id: "REQ-001",
      patch: { description: "Edited storefront description" },
      editedBy: "sulakshana",
    });

    const req = state.analysis.requirements.find((r) => r.id === "REQ-001");
    assert.equal(JSON.stringify(req.evidence), originalEvidence);
    assert.equal(req.edit_provenance.source, "manual_edit");
    assert.equal(req.verification.semantic_verified, false);
  });

  it("removes invalid deliverables and creates pending decision when Confirmed requirement is downgraded", () => {
    const mock = loadMock();
    let state = createInitialBriefState(mock);
    state = briefStateReducer(state, {
      type: "UPDATE_REQUIREMENT",
      id: "REQ-002",
      patch: { status: "Unclear" },
      editedBy: "sulakshana",
    });

    assert.equal(
      state.analysis.confirmed_deliverables.some((d) => d.requirement_ids.includes("REQ-002")),
      false
    );
    assert.equal(
      state.analysis.pending_decisions.some((p) => p.requirement_ids.includes("REQ-002")),
      true
    );
  });

  it("rejects adding deliverables linked to Missing/Unclear/unknown requirements", () => {
    const mock = loadMock();
    let state = createInitialBriefState(mock);

    const badMissing = briefStateReducer(state, {
      type: "ADD_DELIVERABLE",
      title: "Invented Feature",
      description: "Should fail",
      requirement_ids: ["REQ-009"], // Missing
    });
    assert.ok(badMissing.error);
    assert.equal(
      badMissing.analysis.confirmed_deliverables.length,
      state.analysis.confirmed_deliverables.length
    );

    const badUnknown = briefStateReducer(state, {
      type: "ADD_DELIVERABLE",
      title: "Ghost Feature",
      description: "Should fail",
      requirement_ids: ["REQ-999"],
    });
    assert.ok(badUnknown.error);

    const good = briefStateReducer(state, {
      type: "ADD_DELIVERABLE",
      title: "Category Filter Module",
      description: "Product category filtering on storefront.",
      requirement_ids: ["REQ-001"],
    });
    assert.equal(good.error, null);
    assert.equal(
      good.analysis.confirmed_deliverables.length,
      state.analysis.confirmed_deliverables.length + 1
    );
  });

  it("never silently overwrites a manually edited written_scope_confirmation", () => {
    const mock = loadMock();
    let state = createInitialBriefState(mock);
    state = briefStateReducer(state, {
      type: "UPDATE_SCOPE_CONFIRMATION",
      value: "Custom client email draft written by lead.",
      status: "Partial",
      editedBy: "sulakshana",
    });
    state = briefStateReducer(state, {
      type: "UPDATE_BRIEF_SECTION",
      sectionKey: "revision_limits",
      value: "2 revision rounds included.",
      status: "Confirmed",
      editedBy: "sulakshana",
    });
    assert.equal(
      state.analysis.structured_brief.written_scope_confirmation.value,
      "Custom client email draft written by lead."
    );
  });
});

describe("copying & formatting latest edited content", () => {
  it("reflects latest edits and manual provenance labels in formatted text", () => {
    const mock = loadMock();
    let state = createInitialBriefState(mock);
    state = briefStateReducer(state, {
      type: "UPDATE_BRIEF_SECTION",
      sectionKey: "revision_limits",
      value: "Two design revision rounds included.",
      status: "Confirmed",
      editedBy: "sulakshana",
    });
    state = briefStateReducer(state, {
      type: "UPDATE_QUESTION",
      id: "Q-001",
      patch: { question: "Updated launch date question?" },
      editedBy: "sulakshana",
    });

    const sectionText = formatBriefSectionText(
      "revision_limits",
      state.analysis.structured_brief.revision_limits
    );
    assert.match(sectionText, /Two design revision rounds included\./);
    assert.match(sectionText, /\[Manually edited\]/);

    const qText = formatQuestionText(state.analysis.prioritised_questions[0]);
    assert.match(qText, /Updated launch date question\?/);
    assert.match(qText, /\[Manually edited\]/);

    const confirmationText = formatScopeConfirmationText(state.analysis);
    assert.match(confirmationText, /Two design revision rounds included\./);

    const complete = formatCompleteBriefText(state.analysis);
    assert.match(complete, /Two design revision rounds included\./);
    assert.match(complete, /Updated launch date question\?/);
    assert.match(complete, /MANUAL EDIT PROVENANCE/);
  });

  it("copyTextToClipboard reports unavailable context gracefully", async () => {
    const res = await copyTextToClipboard("hello");
    assert.equal(typeof res.ok, "boolean");
    assert.equal(res.text, "hello");
  });
});

describe("PDF export (jsPDF)", () => {
  it("writes latest edits, provenance tags, and unresolved fields into PDF document", () => {
    const mock = loadMock();
    let state = createInitialBriefState(mock);
    state = briefStateReducer(state, {
      type: "UPDATE_BRIEF_SECTION",
      sectionKey: "budget",
      value: "$9,500 USD cap",
      status: "Confirmed",
      editedBy: "sulakshana",
    });

    const doc = buildBriefPdfDocument(state.analysis, { jsPDFClass: FakeJsPDF });
    const content = doc.lines.join("\n");
    assert.match(content, /BriefReady/);
    assert.match(content, /\$9,500 USD cap/);
    assert.match(content, /\[Manually edited\]/);
    assert.match(content, /To be confirmed/);
    assert.match(content, /Confirmed Deliverables Checklist/);
    assert.match(content, /Pending Decisions/);
    assert.match(content, /Prioritised Clarification Questions/);

    const result = exportBriefToPdf(state.analysis, { jsPDFClass: FakeJsPDF });
    assert.equal(result.ok, true);
    assert.match(result.filename, /\.pdf$/);
    assert.match(buildPdfFilename({ metadata: { client_label: "Ceramics Shop!" } }), /^ceramics-shop-/);
  });
});

describe("evidence utilities", () => {
  it("verifies exact quote offsets and builds non-overlapping segments", () => {
    const text = "Build an online store with Stripe checkout.";
    const ok = verifyQuoteOffset(text, { quote: "Stripe checkout", start_char: 27, end_char: 42 });
    assert.equal(ok.valid, true);
    assert.equal(ok.exactMatch, true);

    const bad = verifyQuoteOffset(text, { quote: "wrong", start_char: 0, end_char: 5 });
    assert.equal(bad.valid, true);
    assert.equal(bad.exactMatch, false);

    const segs = buildTextSegments(text, [{ start_char: 27, end_char: 42, id: "REQ-1" }]);
    assert.equal(segs.map((s) => s.text).join(""), text);
    assert.equal(segs.filter((s) => s.type === "highlight").length, 1);
  });
});

describe("frontend API client error handling", () => {
  it("rejects blank and over-length requests before calling network", async () => {
    await assert.rejects(
      () => analyzeRequest("   "),
      (err) => err instanceof ApiError && err.status === 422
    );
    await assert.rejects(
      () => analyzeRequest("a".repeat(MAX_REQUEST_CHARS + 1)),
      (err) => err instanceof ApiError && err.status === 413
    );
  });

  it("sends request_text and client_label to POST /api/analyze", async () => {
    const mock = loadMock();
    let capturedUrl = null;
    let capturedBody = null;
    const fakeFetch = async (url, init) => {
      capturedUrl = url;
      capturedBody = JSON.parse(init.body);
      return {
        ok: true,
        status: 200,
        json: async () => mock,
      };
    };

    const res = await analyzeRequest("Build a website", "Acme Co", {
      baseUrl: "https://example.onrender.com/",
      fetchImpl: fakeFetch,
    });
    assert.equal(capturedUrl, "https://example.onrender.com/api/analyze");
    assert.deepEqual(capturedBody, {
      request_text: "Build a website",
      client_label: "Acme Co",
    });
    assert.equal(res.original_request_text, mock.original_request_text);
  });

  it("maps 413, 501, 503, malformed responses, and network errors cleanly", async () => {
    for (const status of [413, 501, 503]) {
      const fakeFetch = async () => ({
        ok: false,
        status,
        json: async () => ({ detail: `Server ${status} error` }),
      });
      await assert.rejects(
        () => analyzeRequest("hello world", undefined, { fetchImpl: fakeFetch }),
        (err) => err instanceof ApiError && err.status === status && err.message.includes(String(status))
      );
    }

    // Malformed shape
    await assert.rejects(
      () =>
        analyzeRequest("hello", undefined, {
          fetchImpl: async () => ({ ok: true, status: 200, json: async () => ({ foo: "bar" }) }),
        }),
      (err) => err instanceof ApiError && err.code === "INVALID_RESPONSE"
    );

    // Network error
    await assert.rejects(
      () =>
        analyzeRequest("hello", undefined, {
          fetchImpl: async () => {
            throw new TypeError("Failed to fetch");
          },
        }),
      (err) => err instanceof ApiError && err.isNetworkError === true
    );

    // Health check error
    await assert.rejects(
      () =>
        fetchHealth({
          fetchImpl: async () => ({
            ok: false,
            status: 503,
            json: async () => ({ detail: "Down" }),
          }),
        }),
      (err) => err instanceof ApiError && err.status === 503
    );
  });

  it("returns deep-cloned mock fixture when useMock=true", async () => {
    const mock = loadMock();
    const res = await analyzeRequest("any text", undefined, {
      useMock: true,
      mockFixture: mock,
    });
    assert.equal(res.original_request_text, mock.original_request_text);
    res.requirements[0].description = "mutated";
    assert.notEqual(mock.requirements[0].description, "mutated");
  });
});
