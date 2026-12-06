import {
  HealthResponse,
  NotImplementedResponse,
  VerificationHistoryItem,
  ReportItem,
  ReportListResponse,
  TextVerificationResponse,
  ClaimEvidenceResponse,
  ClaimVerdictItem,
  RequestVerdictResult,
  UrlVerificationRequest,
  UrlVerificationResponse,
  ImageVerificationResponse,
  MediaVerificationResponse,
  HistoryItem,
  HistoryListResponse,
  HistoryFiltersResponse,
  HistoryDetailResponse,
  DuplicateCheckResponse,
  ReverifyResponse,
  VerificationEventItem,
  AnalyticsOverviewResponse,
  AnalyticsTimelineResponse,
  AnalyticsVerificationTypesResponse,
  AnalyticsVerdictDistributionResponse,
  AnalyticsSourceCoverageResponse,
} from "@/types/api";

const rawApiBase = (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000/api").replace(/\/+$/, "");
const API_BASE_URL = rawApiBase.endsWith("/api") ? rawApiBase : `${rawApiBase}/api`;

/**
 * Perform real health check against the FastAPI backend.
 * Measures response latency and parses service status.
 */
export async function checkBackendHealth(): Promise<{
  success: boolean;
  data: HealthResponse | null;
  latencyMs: number;
  error?: string;
}> {
  const startTime = performance.now();
  try {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 5000);

    // Try relative endpoint first (via Next.js rewrite), then direct URL if needed
    let response: Response;
    try {
      response = await fetch("/api/health", {
        signal: controller.signal,
        cache: "no-store",
      });
    } catch {
      response = await fetch(`${API_BASE_URL}/health`, {
        signal: controller.signal,
        cache: "no-store",
      });
    }
    clearTimeout(timeoutId);

    const latencyMs = Math.round(performance.now() - startTime);

    if (!response.ok) {
      return {
        success: false,
        data: null,
        latencyMs,
        error: `HTTP ${response.status}: ${response.statusText}`,
      };
    }

    const data: HealthResponse = await response.json();
    return {
      success: true,
      data,
      latencyMs,
    };
  } catch (err: any) {
    const latencyMs = Math.round(performance.now() - startTime);
    let errorMessage = "Unable to connect to backend service";
    if (err.name === "AbortError") {
      errorMessage = "Connection timed out (5s limit)";
    } else if (err.message) {
      errorMessage = err.message;
    }
    return {
      success: false,
      data: null,
      latencyMs,
      error: errorMessage,
    };
  }
}

export interface HistoryQueryParams {
  page?: number;
  pageSize?: number;
  query?: string;
  requestType?: string;
  status?: string;
  verdict?: string;
  fromDate?: string;
  toDate?: string;
  minConfidence?: number;
  maxConfidence?: number;
  isArchived?: boolean;
  sortBy?: string;
  sortOrder?: "asc" | "desc";
  sourceDomain?: string;
}

/**
 * Fetch real paginated, filtered, searchable verification history.
 */
export async function fetchVerificationHistory(
  params: HistoryQueryParams = {}
): Promise<HistoryListResponse> {
  const searchParams = new URLSearchParams();
  if (params.page) searchParams.set("page", params.page.toString());
  if (params.pageSize) searchParams.set("page_size", params.pageSize.toString());
  if (params.query) searchParams.set("query", params.query);
  if (params.requestType && params.requestType !== "all") searchParams.set("request_type", params.requestType);
  if (params.status && params.status !== "all") searchParams.set("status", params.status);
  if (params.verdict && params.verdict !== "all") searchParams.set("verdict", params.verdict);
  if (params.fromDate) searchParams.set("from_date", params.fromDate);
  if (params.toDate) searchParams.set("to_date", params.toDate);
  if (params.minConfidence !== undefined) searchParams.set("min_confidence", params.minConfidence.toString());
  if (params.maxConfidence !== undefined) searchParams.set("max_confidence", params.maxConfidence.toString());
  if (params.isArchived !== undefined) searchParams.set("is_archived", params.isArchived.toString());
  if (params.sortBy) searchParams.set("sort_by", params.sortBy);
  if (params.sortOrder) searchParams.set("sort_order", params.sortOrder);
  if (params.sourceDomain) searchParams.set("source_domain", params.sourceDomain);

  const qs = searchParams.toString();
  const url = `/api/history${qs ? `?${qs}` : ""}`;

  let res: Response;
  try {
    res = await fetch(url, { cache: "no-store" });
    if (!res.ok) {
      res = await fetch(`${API_BASE_URL}/history${qs ? `?${qs}` : ""}`, { cache: "no-store" });
    }
  } catch {
    res = await fetch(`${API_BASE_URL}/history${qs ? `?${qs}` : ""}`, { cache: "no-store" });
  }

  if (!res.ok) {
    throw new Error(`Failed to fetch history (HTTP ${res.status})`);
  }
  return await res.json();
}

/**
 * Legacy wrapper returning item array for backwards compatibility.
 */
export async function getVerificationHistory(): Promise<VerificationHistoryItem[]> {
  try {
    const listRes = await fetchVerificationHistory({ pageSize: 50 });
    return (listRes.items || []) as unknown as VerificationHistoryItem[];
  } catch {
    return [];
  }
}

/**
 * Fetch available history taxonomy filters from backend.
 */
export async function fetchHistoryFilters(): Promise<HistoryFiltersResponse> {
  let res: Response;
  try {
    res = await fetch("/api/history/filters", { cache: "no-store" });
    if (!res.ok) {
      res = await fetch(`${API_BASE_URL}/history/filters`, { cache: "no-store" });
    }
  } catch {
    res = await fetch(`${API_BASE_URL}/history/filters`, { cache: "no-store" });
  }
  if (!res.ok) {
    throw new Error(`Failed to fetch history filters (HTTP ${res.status})`);
  }
  return await res.json();
}

/**
 * Fetch full authentic stored verification dossier.
 */
export async function fetchHistoryDetail(requestId: number): Promise<HistoryDetailResponse> {
  let res: Response;
  try {
    res = await fetch(`/api/history/${requestId}`, { cache: "no-store" });
    if (!res.ok) {
      res = await fetch(`${API_BASE_URL}/history/${requestId}`, { cache: "no-store" });
    }
  } catch {
    res = await fetch(`${API_BASE_URL}/history/${requestId}`, { cache: "no-store" });
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Failed to fetch verification #${requestId}`);
  }
  return await res.json();
}

/**
 * Trigger authentic re-verification of an existing investigation.
 */
export async function reverifyInvestigation(requestId: number): Promise<ReverifyResponse> {
  let res: Response;
  try {
    res = await fetch(`/api/history/${requestId}/reverify`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
    });
    if (!res.ok) {
      res = await fetch(`${API_BASE_URL}/history/${requestId}/reverify`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
      });
    }
  } catch {
    res = await fetch(`${API_BASE_URL}/history/${requestId}/reverify`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
    });
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Failed to re-verify request #${requestId}`);
  }
  return await res.json();
}

/**
 * Archive or unarchive an investigation.
 */
export async function toggleArchiveInvestigation(
  requestId: number,
  archive: boolean
): Promise<{ status: string; request_id: number; is_archived: boolean; message: string }> {
  let res: Response;
  const body = JSON.stringify({ archive });
  try {
    res = await fetch(`/api/history/${requestId}/archive`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body,
    });
    if (!res.ok) {
      res = await fetch(`${API_BASE_URL}/history/${requestId}/archive`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body,
      });
    }
  } catch {
    res = await fetch(`${API_BASE_URL}/history/${requestId}/archive`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body,
    });
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Failed to update archive status for #${requestId}`);
  }
  return await res.json();
}

/**
 * Check for duplicate or previously verified claims or media fingerprints.
 */
export async function checkDuplicateInvestigation(params: {
  contentHash?: string;
  text?: string;
  url?: string;
  excludeRequestId?: number;
}): Promise<DuplicateCheckResponse> {
  const searchParams = new URLSearchParams();
  if (params.contentHash) searchParams.set("content_hash", params.contentHash);
  if (params.text) searchParams.set("text", params.text);
  if (params.url) searchParams.set("url", params.url);
  if (params.excludeRequestId) searchParams.set("exclude_request_id", params.excludeRequestId.toString());

  const qs = searchParams.toString();
  const url = `/api/history/check-duplicate${qs ? `?${qs}` : ""}`;

  let res: Response;
  try {
    res = await fetch(url, { cache: "no-store" });
    if (!res.ok) {
      res = await fetch(`${API_BASE_URL}/history/check-duplicate${qs ? `?${qs}` : ""}`, { cache: "no-store" });
    }
  } catch {
    res = await fetch(`${API_BASE_URL}/history/check-duplicate${qs ? `?${qs}` : ""}`, { cache: "no-store" });
  }
  if (!res.ok) {
    throw new Error(`Failed to check duplicate (HTTP ${res.status})`);
  }
  return await res.json();
}

/**
 * Fetch real reports list with pagination and filtering (Part 12).
 */
export async function fetchReports(params?: {
  request_id?: number;
  status?: string;
  page?: number;
  page_size?: number;
}): Promise<ReportListResponse> {
  const searchParams = new URLSearchParams();
  if (params?.request_id) searchParams.append("request_id", params.request_id.toString());
  if (params?.status) searchParams.append("status", params.status);
  if (params?.page) searchParams.append("page", params.page.toString());
  if (params?.page_size) searchParams.append("page_size", params.page_size.toString());

  const query = searchParams.toString();
  const url = `${API_BASE_URL}/reports${query ? `?${query}` : ""}`;
  try {
    const res = await fetch(url, { cache: "no-store" });
    if (!res.ok) {
      return {
        items: [],
        total_count: 0,
        page: 1,
        page_size: 20,
        total_pages: 1,
        has_next: false,
        has_previous: false,
      };
    }
    const data = await res.json();
    if (Array.isArray(data)) {
      return {
        items: data,
        total_count: data.length,
        page: 1,
        page_size: data.length || 20,
        total_pages: 1,
        has_next: false,
        has_previous: false,
      };
    }
    return data;
  } catch {
    return {
      items: [],
      total_count: 0,
      page: 1,
      page_size: 20,
      total_pages: 1,
      has_next: false,
      has_previous: false,
    };
  }
}

/**
 * Fetch real reports list from backend database (backward-compatibility helper).
 */
export async function getReports(): Promise<ReportItem[]> {
  try {
    const res = await fetchReports();
    return res.items;
  } catch {
    return [];
  }
}

/**
 * Generate a professional PDF verification dossier for a saved request (Part 12).
 */
export async function generateReport(requestId: number, title?: string): Promise<ReportItem> {
  const res = await fetch(`${API_BASE_URL}/reports`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ request_id: requestId, title }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => null);
    throw new Error(err?.detail || `Failed to generate report for request #${requestId}`);
  }
  return await res.json();
}

/**
 * Delete a report record and stored file (Part 12).
 */
export async function deleteReport(reportId: number): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE_URL}/reports/${reportId}`, {
      method: "DELETE",
    });
    return res.ok;
  } catch {
    return false;
  }
}

/**
 * Construct secure direct download URL for a generated report.
 */
export function getReportDownloadUrl(reportId: number): string {
  return `${API_BASE_URL}/reports/${reportId}/download`;
}


/**
 * Call real text claim verification endpoint (Parts 3-6 pipeline).
 */
export async function extractTextClaims(
  text: string,
  context?: string,
  performSearch: boolean = true,
  extractEvidence: boolean = true,
  finalizeVerdicts: boolean = true
): Promise<TextVerificationResponse> {
  const payload: {
    text: string;
    context?: string;
    perform_search: boolean;
    extract_evidence: boolean;
    finalize_verdicts: boolean;
  } = {
    text,
    perform_search: performSearch,
    extract_evidence: extractEvidence,
    finalize_verdicts: finalizeVerdicts,
  };
  if (context && context.trim()) {
    payload.context = context.trim();
  }

  let res: Response;
  try {
    res = await fetch("/api/verify/text", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    res = await fetch(`${API_BASE_URL}/verify/text`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  }

  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    let msg = errorData.detail || `Server returned status ${res.status}`;
    if (Array.isArray(msg)) {
      msg = msg.map((m: any) => m.msg || JSON.stringify(m)).join(", ");
    }
    throw new Error(msg);
  }

  return await res.json();
}

/**
 * Call real web source discovery endpoint for a claim (Part 4).
 */
export async function searchSourcesForClaim(
  claimId?: number,
  claimText?: string,
  maxQueries: number = 3,
  maxResults: number = 5
): Promise<any> {
  const payload: any = {
    max_queries: maxQueries,
    max_results_per_query: maxResults,
  };
  if (claimId) payload.claim_id = claimId;
  if (claimText) payload.claim_text = claimText;

  let res: Response;
  try {
    res = await fetch("/api/search/claim", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    res = await fetch(`${API_BASE_URL}/search/claim`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  }

  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    throw new Error(errorData.detail || `Search returned status ${res.status}`);
  }

  return await res.json();
}

/**
 * Call real evidence stance extraction and source comparison endpoint for a claim (Part 5).
 */
export async function analyzeClaimEvidence(
  claimId: number,
  forceRefresh: boolean = false
): Promise<ClaimEvidenceResponse> {
  const payload = {
    claim_id: claimId,
    force_refresh: forceRefresh,
  };

  let res: Response;
  try {
    res = await fetch("/api/verify/claims/evidence", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    res = await fetch(`${API_BASE_URL}/verify/claims/evidence`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  }

  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    throw new Error(errorData.detail || `Evidence analysis failed with status ${res.status}`);
  }

  return await res.json();
}

/**
 * Call bulk evidence analysis for all claims in a verification request (Part 5).
 */
export async function analyzeRequestEvidence(requestId: number): Promise<any> {
  let res: Response;
  try {
    res = await fetch(`/api/verify/requests/${requestId}/evidence`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
    });
  } catch {
    res = await fetch(`${API_BASE_URL}/verify/requests/${requestId}/evidence`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
    });
  }

  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    throw new Error(errorData.detail || `Bulk evidence analysis failed with status ${res.status}`);
  }

  return await res.json();
}

/**
 * Evaluate and persist verdict for a single claim (Part 6).
 */
export async function verifyClaim(claimId: number): Promise<ClaimVerdictItem> {
  let res: Response;
  try {
    res = await fetch(`/api/verify/claims/${claimId}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
    });
  } catch {
    res = await fetch(`${API_BASE_URL}/verify/claims/${claimId}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
    });
  }

  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    throw new Error(errorData.detail || `Claim verification failed with status ${res.status}`);
  }

  return await res.json();
}

/**
 * Retrieve saved verdict for a claim (Part 6).
 */
export async function getClaimVerdict(claimId: number): Promise<ClaimVerdictItem> {
  let res: Response;
  try {
    res = await fetch(`/api/verify/claims/${claimId}/verdict`, { cache: "no-store" });
  } catch {
    res = await fetch(`${API_BASE_URL}/verify/claims/${claimId}/verdict`, { cache: "no-store" });
  }

  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    throw new Error(errorData.detail || `Failed to fetch claim verdict with status ${res.status}`);
  }

  return await res.json();
}

/**
 * Finalize all claims and overall verdict dossier for a request (Part 6).
 */
export async function finalizeRequest(
  requestId: number,
  reevaluateClaims: boolean = false
): Promise<RequestVerdictResult> {
  const payload = { reevaluate_claims: reevaluateClaims };
  let res: Response;
  try {
    res = await fetch(`/api/verify/requests/${requestId}/finalize`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    res = await fetch(`${API_BASE_URL}/verify/requests/${requestId}/finalize`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  }

  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    throw new Error(errorData.detail || `Request finalization failed with status ${res.status}`);
  }

  return await res.json();
}

/**
 * Retrieve saved overall request verdict dossier (Part 6).
 */
export async function getRequestVerdict(requestId: number): Promise<RequestVerdictResult> {
  let res: Response;
  try {
    res = await fetch(`/api/verify/requests/${requestId}/verdict`, { cache: "no-store" });
  } catch {
    res = await fetch(`${API_BASE_URL}/verify/requests/${requestId}/verdict`, { cache: "no-store" });
  }

  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    throw new Error(errorData.detail || `Failed to fetch request verdict with status ${res.status}`);
  }

  return await res.json();
}

/**
 * Call real News URL & Article verification endpoint (Part 7).
 */
export async function verifyNewsUrl(
  url: string,
  performSearch: boolean = true,
  extractEvidence: boolean = true,
  finalizeVerdicts: boolean = true
): Promise<UrlVerificationResponse> {
  const payload: UrlVerificationRequest = {
    url,
    perform_search: performSearch,
    extract_evidence: extractEvidence,
    finalize_verdicts: finalizeVerdicts,
  };

  let res: Response;
  try {
    res = await fetch("/api/verify/url", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    res = await fetch(`${API_BASE_URL}/verify/url`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  }

  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    let msg = errorData.detail || `Server returned status ${res.status}`;
    if (Array.isArray(msg)) {
      msg = msg.map((m: any) => m.msg || JSON.stringify(m)).join(", ");
    }
    throw new Error(msg);
  }

  return await res.json();
}

/**
 * Call real Image, Screenshot & OCR verification endpoint (Part 8).
 */
export async function verifyImageFile(
  file: File,
  performSearch: boolean = true,
  extractEvidence: boolean = true,
  finalizeVerdicts: boolean = true,
  maxClaims: number = 5
): Promise<ImageVerificationResponse> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("perform_search", String(performSearch));
  formData.append("extract_evidence", String(extractEvidence));
  formData.append("finalize_verdicts", String(finalizeVerdicts));
  formData.append("max_claims", String(maxClaims));

  let res: Response;
  try {
    res = await fetch("/api/verify/image", {
      method: "POST",
      body: formData,
    });
  } catch {
    res = await fetch(`${API_BASE_URL}/verify/image`, {
      method: "POST",
      body: formData,
    });
  }

  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    let msg = errorData.detail || `Server returned status ${res.status}`;
    if (Array.isArray(msg)) {
      msg = msg.map((m: any) => m.msg || JSON.stringify(m)).join(", ");
    }
    throw new Error(msg);
  }

  return await res.json();
}

/**
 * Call real Audio / Video verification endpoint (Part 9).
 */
export async function verifyMediaFile(
  file: File,
  performSearch: boolean = true,
  extractEvidence: boolean = true,
  finalizeVerdicts: boolean = true,
  maxClaims: number = 5
): Promise<MediaVerificationResponse> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("perform_search", String(performSearch));
  formData.append("extract_evidence", String(extractEvidence));
  formData.append("finalize_verdicts", String(finalizeVerdicts));
  formData.append("max_claims", String(maxClaims));

  let res: Response;
  try {
    res = await fetch("/api/verify/media", {
      method: "POST",
      body: formData,
    });
  } catch {
    res = await fetch(`${API_BASE_URL}/verify/media`, {
      method: "POST",
      body: formData,
    });
  }

  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    let msg = errorData.detail || `Server returned status ${res.status}`;
    if (Array.isArray(msg)) {
      msg = msg.map((m: any) => m.msg || JSON.stringify(m)).join(", ");
    }
    throw new Error(msg);
  }

  return await res.json();
}

export interface AnalyticsQueryParams {
  timeRange?: string;
  dateRange?: string;
  fromDate?: string;
  toDate?: string;
  interval?: string;
}

/**
 * Fetch Macro Operational Analytics Overview (Part 13)
 */
export async function fetchAnalyticsOverview(
  params: AnalyticsQueryParams = {}
): Promise<AnalyticsOverviewResponse> {
  const sp = new URLSearchParams();
  const range = params.dateRange || params.timeRange || "30d";
  sp.set("date_range", range);
  if (params.fromDate) sp.set("from_date", params.fromDate);
  if (params.toDate) sp.set("to_date", params.toDate);

  const qs = sp.toString();
  let res: Response;
  try {
    res = await fetch(`/api/analytics/overview${qs ? `?${qs}` : ""}`, { cache: "no-store" });
    if (!res.ok) {
      res = await fetch(`${API_BASE_URL}/analytics/overview${qs ? `?${qs}` : ""}`, { cache: "no-store" });
    }
  } catch {
    res = await fetch(`${API_BASE_URL}/analytics/overview${qs ? `?${qs}` : ""}`, { cache: "no-store" });
  }

  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    throw new Error(errorData.detail || `Failed to fetch analytics overview: HTTP ${res.status}`);
  }
  return await res.json();
}

/**
 * Fetch Analytics Contiguous Daily/Weekly/Monthly Timeline (Part 13)
 */
export async function fetchAnalyticsTimeline(
  params: AnalyticsQueryParams = {}
): Promise<AnalyticsTimelineResponse> {
  const sp = new URLSearchParams();
  const range = params.dateRange || params.timeRange || "30d";
  sp.set("date_range", range);
  if (params.fromDate) sp.set("from_date", params.fromDate);
  if (params.toDate) sp.set("to_date", params.toDate);
  if (params.interval) sp.set("interval", params.interval);

  const qs = sp.toString();
  let res: Response;
  try {
    res = await fetch(`/api/analytics/timeline${qs ? `?${qs}` : ""}`, { cache: "no-store" });
    if (!res.ok) {
      res = await fetch(`${API_BASE_URL}/analytics/timeline${qs ? `?${qs}` : ""}`, { cache: "no-store" });
    }
  } catch {
    res = await fetch(`${API_BASE_URL}/analytics/timeline${qs ? `?${qs}` : ""}`, { cache: "no-store" });
  }

  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    throw new Error(errorData.detail || `Failed to fetch analytics timeline: HTTP ${res.status}`);
  }
  return await res.json();
}

/**
 * Fetch Verification Modality Breakdown (Part 13)
 */
export async function fetchAnalyticsVerificationTypes(
  params: AnalyticsQueryParams = {}
): Promise<AnalyticsVerificationTypesResponse> {
  const sp = new URLSearchParams();
  const range = params.dateRange || params.timeRange || "30d";
  sp.set("date_range", range);
  if (params.fromDate) sp.set("from_date", params.fromDate);
  if (params.toDate) sp.set("to_date", params.toDate);

  const qs = sp.toString();
  let res: Response;
  try {
    res = await fetch(`/api/analytics/verification-types${qs ? `?${qs}` : ""}`, { cache: "no-store" });
    if (!res.ok) {
      res = await fetch(`${API_BASE_URL}/analytics/verification-types${qs ? `?${qs}` : ""}`, { cache: "no-store" });
    }
  } catch {
    res = await fetch(`${API_BASE_URL}/analytics/verification-types${qs ? `?${qs}` : ""}`, { cache: "no-store" });
  }

  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    throw new Error(errorData.detail || `Failed to fetch verification types breakdown: HTTP ${res.status}`);
  }
  return await res.json();
}

/**
 * Fetch Categorical Verdict Distribution (Part 13)
 */
export async function fetchAnalyticsVerdictDistribution(
  params: AnalyticsQueryParams = {}
): Promise<AnalyticsVerdictDistributionResponse> {
  const sp = new URLSearchParams();
  const range = params.dateRange || params.timeRange || "30d";
  sp.set("date_range", range);
  if (params.fromDate) sp.set("from_date", params.fromDate);
  if (params.toDate) sp.set("to_date", params.toDate);

  const qs = sp.toString();
  let res: Response;
  try {
    res = await fetch(`/api/analytics/verdict-distribution${qs ? `?${qs}` : ""}`, { cache: "no-store" });
    if (!res.ok) {
      res = await fetch(`${API_BASE_URL}/analytics/verdict-distribution${qs ? `?${qs}` : ""}`, { cache: "no-store" });
    }
  } catch {
    res = await fetch(`${API_BASE_URL}/analytics/verdict-distribution${qs ? `?${qs}` : ""}`, { cache: "no-store" });
  }

  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    throw new Error(errorData.detail || `Failed to fetch verdict distribution: HTTP ${res.status}`);
  }
  return await res.json();
}

/**
 * Fetch External Source & Evidence Coverage (Part 13)
 */
export async function fetchAnalyticsSourceCoverage(
  params: AnalyticsQueryParams = {}
): Promise<AnalyticsSourceCoverageResponse> {
  const sp = new URLSearchParams();
  const range = params.dateRange || params.timeRange || "30d";
  sp.set("date_range", range);
  if (params.fromDate) sp.set("from_date", params.fromDate);
  if (params.toDate) sp.set("to_date", params.toDate);

  const qs = sp.toString();
  let res: Response;
  try {
    res = await fetch(`/api/analytics/source-coverage${qs ? `?${qs}` : ""}`, { cache: "no-store" });
    if (!res.ok) {
      res = await fetch(`${API_BASE_URL}/analytics/source-coverage${qs ? `?${qs}` : ""}`, { cache: "no-store" });
    }
  } catch {
    res = await fetch(`${API_BASE_URL}/analytics/source-coverage${qs ? `?${qs}` : ""}`, { cache: "no-store" });
  }

  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    throw new Error(errorData.detail || `Failed to fetch source coverage: HTTP ${res.status}`);
  }
  return await res.json();
}

/**
 * Get CSV download URL for Analytics investigations.
 */
export function getAnalyticsExportCsvUrl(params: Record<string, any> = {}): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "" && v !== "all") {
      sp.set(k, String(v));
    }
  }
  const qs = sp.toString();
  return `/api/analytics/export/csv${qs ? `?${qs}` : ""}`;
}

/**
 * Get CSV download URL for History investigations.
 */
export function getHistoryExportCsvUrl(params: Record<string, any> = {}): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "" && v !== "all") {
      sp.set(k, String(v));
    }
  }
  const qs = sp.toString();
  return `/api/history/export${qs ? `?${qs}` : ""}`;
}

