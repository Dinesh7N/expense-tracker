export type SourceType = "hdfc_cc" | "hdfc_bank" | "sbi_bank" | "kotak_bank";

export interface CategoryRule {
  id: number;
  keyword: string;
  category_id: number;
}

export interface Category {
  id: number;
  name: string;
  icon: string | null;
  parent_id: number | null;
  exclude_from_analytics: boolean;
  rules: CategoryRule[];
  children: Category[];
}

export interface Account {
  id: number;
  holder_name: string;
  account_type: string;
  bank_name: string;
  account_identifier: string | null;
  label: string | null;
  created_at: string | null;
}

export interface ParsedTransaction {
  date: string;
  description: string;
  amount: number;
  card_holder: string;
  section: string;
  is_credit: boolean;
  transaction_type: string;
  payment_method: string | null;
  counterparty: string | null;
  reference_number: string | null;
  balance_after: number | null;
  suggested_category_id: number | null;
  suggested_category_name: string | null;
}

export interface UploadPreview {
  filename: string;
  file_hash: string;
  source_type: SourceType;
  statement_month: string | null;
  sections: Record<string, ParsedTransaction[]>;
  total_transactions: number;
  duplicate: boolean;
}

export interface UploadRecord {
  id: number;
  filename: string;
  file_hash: string;
  source_type: SourceType;
  account_id: number | null;
  statement_month: string | null;
  statement_from: string | null;
  statement_to: string | null;
  transaction_count: number | null;
  uploaded_at: string | null;
}

export interface Transaction {
  id: number;
  date: string;
  description: string;
  amount: number;
  is_credit: boolean;
  transaction_type: string;
  payment_method: string | null;
  account_id: number;
  account_holder: string | null;
  account_type: string | null;
  bank_name: string | null;
  category_id: number | null;
  category_name: string | null;
  section: string | null;
  counterparty: string | null;
  reference_number: string | null;
  balance_after: number | null;
  upload_id: number;
}

export interface TransferCandidate {
  debit_transaction: Transaction;
  credit_transaction: Transaction;
  matched_account_identifier: string;
}

export interface TransferLink {
  id: number;
  transaction_1: Transaction;
  transaction_2: Transaction;
  link_type: string;
  created_at: string | null;
}

export interface DashboardSummary {
  total_spend: number;
  avg_monthly_spend: number;
  top_category: string | null;
  transaction_count: number;
  month_count: number;
}

export interface SpendingByCategory {
  category_id: number | null;
  category_name: string;
  total: number;
  percentage: number;
}

export interface MonthlyTrendPoint {
  month: string;
  total: number;
  by_holder: Record<string, number>;
}

export interface TopMerchant {
  description: string;
  total: number;
  count: number;
}

export interface HolderComparison {
  holder_name: string;
  total: number;
  domestic: number;
}

export interface CardComparison {
  by_holder: HolderComparison[];
  international_total: number;
}
