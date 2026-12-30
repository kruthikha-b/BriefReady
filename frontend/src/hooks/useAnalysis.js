/**
 * React hook for submitting client requests to POST /api/analyze (Owner: Sulakshana).
 * Never silently falls back to mock data when live API mode fails.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { analyzeRequest, USE_MOCK_DATA } from "../services/api.js";

export function useAnalysis({ useMock = USE_MOCK_DATA, mockFixture = null } = {}) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [dataSource, setDataSource] = useState(null); // "live" | "mock" | null
  const abortRef = useRef(null);

  useEffect(() => {
    return () => {
      if (abortRef.current) abortRef.current.abort();
    };
  }, []);

  const runAnalysis = useCallback(
    async (requestText, clientLabel) => {
      if (abortRef.current) {
        abortRef.current.abort();
      }
      const controller = new AbortController();
      abortRef.current = controller;

      setLoading(true);
      setError(null);

      try {
        const result = await analyzeRequest(requestText, clientLabel, {
          useMock,
          mockFixture,
          signal: controller.signal,
        });
        setData(result);
        setDataSource(useMock && mockFixture ? "mock" : "live");
        return result;
      } catch (err) {
        if (err?.code === "TIMEOUT" && controller.signal.aborted) {
          setError(err.message);
        } else {
          setError(err?.message || "Analysis request failed.");
        }
        throw err;
      } finally {
        if (abortRef.current === controller) {
          setLoading(false);
        }
      }
    },
    [useMock, mockFixture]
  );

  const clearAnalysis = useCallback(() => {
    if (abortRef.current) abortRef.current.abort();
    setData(null);
    setError(null);
    setDataSource(null);
    setLoading(false);
  }, []);

  return {
    data,
    loading,
    error,
    dataSource,
    runAnalysis,
    clearAnalysis,
  };
}
