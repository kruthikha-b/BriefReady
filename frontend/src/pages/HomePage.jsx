import { useState } from "react";
import mockResponseFixture from "../../../docs/mock-response.json";
import AppHeader from "../components/AppHeader.jsx";
import AnalysisWorkspace from "../components/AnalysisWorkspace.jsx";
import RequestSubmission from "../components/RequestSubmission.jsx";
import { analyzeRequest } from "../services/api.js";
import {
  buildPdfFilename,
  buildWrittenScopeConfirmationDraft,
  exportBriefToPdf,
  isManuallyEdited,
} from "../utils/index.js";

const MAX_REQUEST_CHARS = 20000;
const USE_MOCK_DATA = import.meta.env.VITE_USE_MOCK_DATA === "true";

function cloneFixture(fixture) {
  return JSON.parse(JSON.stringify(fixture));
}

function nextEditId(editHistory) {
  const num = (editHistory?.length || 0) + 1;
  return `EDIT-${String(num).padStart(3, "0")}`;
}

/**
 * BriefReady main page (Owner: Durga).
 *
 * Manages view transitions and lightweight local editing state via callback
 * props so Sulakshana's useBriefState / useAnalysis / jsPDF helpers can be
 * connected without modifying the UI components.
 */
export default function HomePage() {
  const [view, setView] = useState("submission"); // submission | workspace
  const [requestText, setRequestText] = useState("");
  const [clientLabel, setClientLabel] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [validationError, setValidationError] = useState("");
  const [apiError, setApiError] = useState("");

  const [analysis, setAnalysis] = useState(null);
  const [dataSource, setDataSource] = useState(null); // "mock" | "live"
  const [customTextWarning, setCustomTextWarning] = useState(false);
  const [activeTab, setActiveTab] = useState("requirements");
  const [activeSelection, setActiveSelection] = useState(null);

  const sampleText = mockResponseFixture.original_request_text;
  const sampleMatchesCurrent = requestText.trim() === sampleText.trim();

  function loadMockWorkspace(warnCustomText) {
    const cloned = cloneFixture(mockResponseFixture);
    cloned.confirmed_deliverables = (cloned.confirmed_deliverables || []).map(
      (item) => ({ ...item, checked: false })
    );
    setAnalysis(cloned);
    setDataSource("mock");
    setCustomTextWarning(Boolean(warnCustomText));
    setActiveTab("requirements");
    setActiveSelection(null);
    setApiError("");
    setValidationError("");
    setView("workspace");
  }

  function handleLoadSample() {
    setRequestText(sampleText);
    if (!clientLabel.trim()) {
      setClientLabel("Handmade Ceramics Storefront");
    }
    setValidationError("");
    setApiError("");
  }

  function handleClear() {
    setRequestText("");
    setClientLabel("");
    setValidationError("");
    setApiError("");
  }

  async function handleAnalyze() {
    setValidationError("");
    setApiError("");

    const trimmed = requestText.trim();
    if (!trimmed) {
      setValidationError(
        "Please paste a client project request before starting analysis."
      );
      return;
    }

    const codePointLen = Array.from(requestText).length;
    if (codePointLen > MAX_REQUEST_CHARS) {
      setValidationError(
        `Request exceeds the ${MAX_REQUEST_CHARS.toLocaleString()}-character limit (${codePointLen.toLocaleString()} characters entered).`
      );
      return;
    }

    if (USE_MOCK_DATA) {
      setIsLoading(true);
      await new Promise((resolve) => setTimeout(resolve, 250));
      setIsLoading(false);
      loadMockWorkspace(!sampleMatchesCurrent);
      return;
    }

    // Live API path via Sulakshana's service. Never silently fall back to mock data.
    setIsLoading(true);
    try {
      const response = await analyzeRequest(requestText, clientLabel || undefined);
      const normalized = {
        ...response,
        confirmed_deliverables: (response.confirmed_deliverables || []).map(
          (item) => ({ ...item, checked: false })
        ),
      };
      setAnalysis(normalized);
      setDataSource("live");
      setCustomTextWarning(false);
      setActiveTab("requirements");
      setActiveSelection(null);
      setView("workspace");
    } catch (error) {
      setApiError(
        error?.message ||
          "The backend analysis endpoint returned an unexpected error."
      );
    } finally {
      setIsLoading(false);
    }
  }

  function handleUpdateQuestion(questionId, updates) {
    const now = new Date().toISOString();
    setAnalysis((prev) => {
      if (!prev) return prev;
      const target = prev.prioritised_questions.find((q) => q.id === questionId);
      if (!target) return prev;

      const updatedQuestions = prev.prioritised_questions.map((q) =>
        q.id === questionId
          ? {
              ...q,
              ...updates,
              edit_provenance: {
                source: "manual_edit",
                edited_at: now,
                edited_by: "reviewer",
                previous_value: target.question,
                note: "Edited clarification question in review workspace.",
              },
            }
          : q
      );

      const newHistory = [...prev.provenance.edit_history];
      if (updates.question && updates.question !== target.question) {
        newHistory.push({
          edit_id: nextEditId(newHistory),
          target_path: `prioritised_questions.${questionId}.question`,
          previous_value: target.question,
          new_value: updates.question,
          edited_by: "reviewer",
          edited_at: now,
          reason: "Edited clarification question in review workspace.",
        });
      }

      return {
        ...prev,
        prioritised_questions: updatedQuestions,
        provenance: {
          ...prev.provenance,
          manual_edits_present: true,
          last_edited_at: now,
          edit_history: newHistory,
        },
      };
    });
  }

  function handleUpdateBriefSection(sectionKey, { value, status, note }) {
    const now = new Date().toISOString();
    setAnalysis((prev) => {
      if (!prev) return prev;
      const existing = prev.structured_brief[sectionKey];
      if (!existing) return prev;

      const prevValue = existing.value;
      const safeValue = status === "To be confirmed" ? "To be confirmed" : value;
      const newHistory = [...prev.provenance.edit_history];

      if (safeValue !== prevValue || status !== existing.status) {
        newHistory.push({
          edit_id: nextEditId(newHistory),
          target_path: `structured_brief.${sectionKey}.value`,
          previous_value: prevValue,
          new_value: safeValue,
          edited_by: "reviewer",
          edited_at: now,
          reason: note || `Status updated to "${status}".`,
        });
      }

      const nextAnalysis = {
        ...prev,
        structured_brief: {
          ...prev.structured_brief,
          [sectionKey]: {
            ...existing,
            value: safeValue,
            status,
            edit_provenance: {
              source: "manual_edit",
              edited_at: now,
              edited_by: "reviewer",
              previous_value: prevValue,
              note: note || null,
            },
          },
        },
        provenance: {
          ...prev.provenance,
          manual_edits_present: true,
          last_edited_at: now,
          edit_history: newHistory,
        },
      };

      // Keep unedited draft scope confirmation in sync with the latest edited brief.
      const currentSignOff = nextAnalysis.structured_brief.written_scope_confirmation;
      if (
        sectionKey !== "written_scope_confirmation" &&
        currentSignOff &&
        currentSignOff.status !== "To be confirmed" &&
        !isManuallyEdited(currentSignOff)
      ) {
        nextAnalysis.structured_brief = {
          ...nextAnalysis.structured_brief,
          written_scope_confirmation: {
            ...currentSignOff,
            value: buildWrittenScopeConfirmationDraft(nextAnalysis),
          },
        };
      }

      return nextAnalysis;
    });
  }

  function handleToggleDeliverable(deliverableId) {
    setAnalysis((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        confirmed_deliverables: prev.confirmed_deliverables.map((item) =>
          item.id === deliverableId
            ? { ...item, checked: !item.checked }
            : item
        ),
      };
    });
  }

  function handleUpdateDeliverable(deliverableId, updates) {
    const now = new Date().toISOString();
    setAnalysis((prev) => {
      if (!prev) return prev;
      const target = prev.confirmed_deliverables.find((d) => d.id === deliverableId);
      if (!target) return prev;
      const updated = prev.confirmed_deliverables.map((item) =>
        item.id === deliverableId
          ? {
              ...item,
              title: updates.title ?? item.title,
              description: updates.description ?? item.description,
              edit_provenance: {
                source: "manual_edit",
                edited_at: now,
                edited_by: "reviewer",
                previous_value: target.title,
                note: "Edited deliverable item in checklist.",
              },
            }
          : item
      );
      const newHistory = [...prev.provenance.edit_history];
      newHistory.push({
        edit_id: nextEditId(newHistory),
        target_path: `confirmed_deliverables.${deliverableId}`,
        previous_value: target.title,
        new_value: updates.title ?? target.title,
        edited_by: "reviewer",
        edited_at: now,
        reason: "Edited deliverable item.",
      });
      return {
        ...prev,
        confirmed_deliverables: updated,
        provenance: {
          ...prev.provenance,
          manual_edits_present: true,
          last_edited_at: now,
          edit_history: newHistory,
        },
      };
    });
  }

  function handleExportPdf(mode = "client") {
    if (!analysis) {
      throw new Error("No analysis is loaded to export.");
    }
    const safeMode = mode === "detailed" ? "detailed" : "client";
    const trimmedLabel = clientLabel.trim();
    const filename = buildPdfFilename(
      trimmedLabel && !analysis.metadata?.client_label
        ? {
            ...analysis,
            metadata: {
              ...(analysis.metadata || {}),
              client_label: trimmedLabel,
            },
          }
        : analysis,
      "briefready-brief",
      safeMode
    );
    return exportBriefToPdf(analysis, {
      filename,
      mode: safeMode,
      clientLabel: trimmedLabel,
    });
  }

  function handleNewRequest() {
    setView("submission");
    setActiveSelection(null);
  }

  return (
    <div className="min-h-screen bg-[#F7F8FB] text-[#101830]">
      <AppHeader
        view={view}
        dataSource={dataSource}
        isMockMode={USE_MOCK_DATA}
        onNewRequest={handleNewRequest}
      />

      {view === "submission" || !analysis ? (
        <RequestSubmission
          requestText={requestText}
          clientLabel={clientLabel}
          onRequestTextChange={(val) => {
            setRequestText(val);
            if (validationError) setValidationError("");
          }}
          onClientLabelChange={setClientLabel}
          onLoadSample={handleLoadSample}
          onClear={handleClear}
          onAnalyze={handleAnalyze}
          onInspectDemoFixture={() => loadMockWorkspace(requestText.trim() !== "" && !sampleMatchesCurrent)}
          isMockMode={USE_MOCK_DATA}
          isLoading={isLoading}
          validationError={validationError}
          apiError={apiError}
          sampleMatchesCurrent={sampleMatchesCurrent}
        />
      ) : (
        <AnalysisWorkspace
          analysis={analysis}
          dataSource={dataSource}
          customTextWarning={customTextWarning}
          clientLabel={clientLabel.trim()}
          activeTab={activeTab}
          onTabChange={setActiveTab}
          activeSelection={activeSelection}
          onSelectEvidence={setActiveSelection}
          onClearSelection={() => setActiveSelection(null)}
          onUpdateQuestion={handleUpdateQuestion}
          onUpdateBriefSection={handleUpdateBriefSection}
          onToggleDeliverable={handleToggleDeliverable}
          onUpdateDeliverable={handleUpdateDeliverable}
          onCopy={undefined}
          onExportPdf={handleExportPdf}
        />
      )}
    </div>
  );
}
