import type {
  Account,
  CardComparison,
  Category,
  DashboardSummary,
  MonthlyTrendPoint,
  SourceType,
  SpendingByCategory,
  TopMerchant,
  Transaction,
  TransferCandidate,
  TransferLink,
  UploadPreview,
  UploadRecord,
} from "@/types";

const API_BASE_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

type CategoryPayload = {
  name: string;
  icon?: string | null;
  parent_id?: number | null;
  exclude_from_analytics?: boolean;
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const isFormData = init?.body instanceof FormData;
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      ...(isFormData ? {} : { "Content-Type": "application/json" }),
      ...((init?.headers ?? {}) as HeadersInit),
    },
    ...init,
  });

  if (!response.ok) {
    throw new Error(`API request failed: ${response.status}`);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json() as Promise<T>;
}

function toQuery(params: Record<string, string | number | null | undefined>) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") {
      search.set(key, String(value));
    }
  }
  const query = search.toString();
  return query ? `?${query}` : "";
}

export const api = {
  getHealth: () => request<{ status: string }>("/api/health"),
  listCategories: () => request<Category[]>("/api/categories"),
  listAccounts: () => request<Account[]>("/api/accounts"),
  getHolders: () => request<string[]>("/api/accounts/holders"),
  createAccount: (payload: Omit<Account, "id" | "created_at">) =>
    request<Account>("/api/accounts", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateAccount: (
    accountId: number,
    payload: Omit<Account, "id" | "created_at">,
  ) =>
    request<Account>(`/api/accounts/${accountId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  deleteAccount: (accountId: number) =>
    request<void>(`/api/accounts/${accountId}`, { method: "DELETE" }),
  createCategory: (payload: CategoryPayload) =>
    request<Category>("/api/categories", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateCategory: (categoryId: number, payload: CategoryPayload) =>
    request<Category>(`/api/categories/${categoryId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  deleteCategory: (categoryId: number) =>
    request<void>(`/api/categories/${categoryId}`, { method: "DELETE" }),
  createRule: (payload: { keyword: string; category_id: number }) =>
    request("/api/categories/rules", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteRule: (ruleId: number) =>
    request<void>(`/api/categories/rules/${ruleId}`, { method: "DELETE" }),
  previewUpload: (payload: {
    file: File;
    sourceType: SourceType;
    password?: string;
    accountId?: number;
  }) => {
    const formData = new FormData();
    formData.append("file", payload.file);
    formData.append("source_type", payload.sourceType);
    if (payload.password) {
      formData.append("password", payload.password);
    }
    if (payload.accountId) {
      formData.append("account_id", String(payload.accountId));
    }
    return request<UploadPreview>("/api/uploads/preview", {
      method: "POST",
      body: formData,
    });
  },
  confirmUpload: (payload: {
    filename: string;
    file_hash: string;
    source_type: SourceType;
    statement_month: string | null;
    account_id?: number;
    transactions: UploadPreview["sections"][string];
  }) =>
    request<UploadRecord>("/api/uploads/confirm", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listUploads: () => request<UploadRecord[]>("/api/uploads"),
  deleteUpload: (uploadId: number) =>
    request<void>(`/api/uploads/${uploadId}`, { method: "DELETE" }),
  listTransactions: (
    filters: Record<string, string | number | null | undefined>,
  ) => request<Transaction[]>(`/api/transactions${toQuery(filters)}`),
  updateTransaction: (
    transactionId: number,
    payload: { category_id?: number | null; description?: string },
  ) =>
    request<Transaction>(`/api/transactions/${transactionId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteTransaction: (transactionId: number) =>
    request<void>(`/api/transactions/${transactionId}`, { method: "DELETE" }),
  bulkUpdateTransactions: (payload: {
    transaction_ids: number[];
    category_id: number | null;
  }) =>
    request<{ updated: number }>("/api/transactions/bulk", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  getSummary: (filters: Record<string, string | number | null | undefined>) =>
    request<DashboardSummary>(`/api/dashboard/summary${toQuery(filters)}`),
  getSpendingByCategory: (
    filters: Record<string, string | number | null | undefined>,
  ) =>
    request<SpendingByCategory[]>(
      `/api/dashboard/spending-by-category${toQuery(filters)}`,
    ),
  getMonthlyTrend: (
    filters: Record<string, string | number | null | undefined>,
  ) =>
    request<MonthlyTrendPoint[]>(
      `/api/dashboard/monthly-trend${toQuery(filters)}`,
    ),
  getTopMerchants: (
    filters: Record<string, string | number | null | undefined>,
  ) =>
    request<TopMerchant[]>(`/api/dashboard/top-merchants${toQuery(filters)}`),
  getCardComparison: (
    filters: Record<string, string | number | null | undefined>,
  ) =>
    request<CardComparison>(
      `/api/dashboard/card-comparison${toQuery(filters)}`,
    ),
  detectTransfers: (payload?: { date_from?: string; date_to?: string }) =>
    request<{ candidates: TransferCandidate[] }>("/api/transfers/detect", {
      method: "POST",
      body: JSON.stringify(payload ?? {}),
    }),
  createTransferLink: (payload: {
    transaction_id_1: number;
    transaction_id_2: number;
    link_type?: string;
  }) =>
    request<TransferLink>("/api/transfers/link", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listTransferLinks: () => request<TransferLink[]>("/api/transfers/links"),
  deleteTransferLink: (linkId: number) =>
    request<void>(`/api/transfers/links/${linkId}`, { method: "DELETE" }),
};
