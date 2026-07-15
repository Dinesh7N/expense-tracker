import { useEffect, useMemo, useState } from "react";

import { api } from "@/lib/api";
import { formatCurrency, titleCase } from "@/lib/format";
import type {
  Account,
  Category,
  SourceType,
  UploadPreview,
  UploadRecord,
} from "@/types";

const sources: Array<{ value: SourceType; label: string }> = [
  { value: "hdfc_cc", label: "HDFC Credit Card" },
  { value: "hdfc_bank", label: "HDFC Bank" },
  { value: "sbi_bank", label: "SBI Bank" },
  { value: "kotak_bank", label: "Kotak Bank" },
];

const sourceAccountFilters: Record<
  Exclude<SourceType, "hdfc_cc">,
  { bank: string; type: string }
> = {
  hdfc_bank: { bank: "HDFC", type: "savings" },
  sbi_bank: { bank: "SBI", type: "savings" },
  kotak_bank: { bank: "Kotak", type: "savings" },
};

export default function UploadPage() {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [uploads, setUploads] = useState<UploadRecord[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [sourceType, setSourceType] = useState<SourceType>("hdfc_cc");
  const [password, setPassword] = useState("");
  const [accountId, setAccountId] = useState("");
  const [preview, setPreview] = useState<UploadPreview | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    void Promise.all([
      api.listAccounts(),
      api.listCategories(),
      api.listUploads(),
    ]).then(([accountData, categoryData, uploadData]) => {
      setAccounts(accountData);
      setCategories(categoryData);
      setUploads(uploadData);
    });
  }, []);

  const flatTransactions = useMemo(() => {
    if (!preview) {
      return [];
    }
    return Object.entries(preview.sections).flatMap(
      ([sectionName, transactions]) =>
        transactions.map((transaction, index) => ({
          ...transaction,
          sectionName,
          key: `${sectionName}-${index}`,
        })),
    );
  }, [preview]);

  const filteredAccounts = useMemo(() => {
    if (sourceType === "hdfc_cc") {
      return [];
    }
    const filter = sourceAccountFilters[sourceType];
    return accounts.filter(
      (account) =>
        account.bank_name === filter.bank &&
        account.account_type === filter.type,
    );
  }, [accounts, sourceType]);

  const selectedAccountId = accountId ? Number(accountId) : undefined;
  const requiresAccount = sourceType !== "hdfc_cc";

  async function refreshUploads() {
    setUploads(await api.listUploads());
  }

  async function handlePreview() {
    if (!file) {
      setMessage("Choose a PDF statement first.");
      return;
    }
    if (requiresAccount && !selectedAccountId) {
      setMessage("Choose the destination account for this bank statement.");
      return;
    }
    setIsSubmitting(true);
    setMessage(null);
    try {
      const nextPreview = await api.previewUpload({
        file,
        sourceType,
        password,
        accountId: selectedAccountId,
      });
      setPreview(nextPreview);
      setMessage(
        nextPreview.duplicate
          ? "This file hash already exists in upload history."
          : null,
      );
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Preview failed");
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleConfirm() {
    if (!preview) {
      return;
    }
    setIsSubmitting(true);
    setMessage(null);
    try {
      await api.confirmUpload({
        filename: preview.filename,
        file_hash: preview.file_hash,
        source_type: preview.source_type,
        statement_month: preview.statement_month,
        account_id: requiresAccount ? selectedAccountId : undefined,
        transactions: flatTransactions.map(
          ({ sectionName: _sectionName, key: _key, ...transaction }) =>
            transaction,
        ),
      });
      setPreview(null);
      setFile(null);
      setPassword("");
      setAccountId("");
      setMessage("Upload saved.");
      await refreshUploads();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Confirm failed");
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleDelete(uploadId: number) {
    await api.deleteUpload(uploadId);
    await refreshUploads();
  }

  function updateCategory(key: string, categoryId: number | null) {
    setPreview((current) => {
      if (!current) {
        return current;
      }
      const sections = Object.fromEntries(
        Object.entries(current.sections).map(([sectionName, transactions]) => [
          sectionName,
          transactions.map((transaction, index) => {
            const transactionKey = `${sectionName}-${index}`;
            if (transactionKey !== key) {
              return transaction;
            }
            const category = categories.find((item) => item.id === categoryId);
            return {
              ...transaction,
              suggested_category_id: categoryId,
              suggested_category_name: category?.name ?? null,
            };
          }),
        ]),
      );
      return { ...current, sections };
    });
  }

  return (
    <div className="space-y-6">
      <section className="grid gap-4 rounded-3xl border border-white/10 bg-white/5 p-6 shadow-2xl shadow-black/20 lg:grid-cols-[1.4fr_0.8fr]">
        <div className="space-y-4">
          <div>
            <h2 className="text-xl font-semibold">Upload statements</h2>
            <p className="mt-2 text-sm text-zinc-400">
              Preview a PDF locally, tweak categories, then confirm it into the
              ledger.
            </p>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <label className="space-y-2 text-sm text-zinc-300">
              <span>Statement source</span>
              <select
                className="w-full rounded-2xl border border-white/10 bg-zinc-950 px-3 py-2"
                value={sourceType}
                onChange={(event) =>
                  setSourceType(event.target.value as SourceType)
                }
              >
                {sources.map((source) => (
                  <option key={source.value} value={source.value}>
                    {source.label}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-2 text-sm text-zinc-300">
              <span>Password</span>
              <input
                className="w-full rounded-2xl border border-white/10 bg-zinc-950 px-3 py-2"
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="Optional or source-specific"
              />
            </label>
          </div>

          {requiresAccount ? (
            <label className="space-y-2 text-sm text-zinc-300">
              <span>Account</span>
              <select
                className="w-full rounded-2xl border border-white/10 bg-zinc-950 px-3 py-2"
                value={accountId}
                onChange={(event) => setAccountId(event.target.value)}
              >
                <option value="">Select account</option>
                {filteredAccounts.map((account) => (
                  <option key={account.id} value={account.id}>
                    {account.holder_name} · {account.bank_name}
                    {account.label ? ` · ${account.label}` : ""}
                  </option>
                ))}
              </select>
            </label>
          ) : null}

          <label className="flex min-h-40 cursor-pointer items-center justify-center rounded-3xl border border-dashed border-emerald-400/30 bg-emerald-400/5 px-6 text-center text-sm text-zinc-300">
            <input
              className="hidden"
              type="file"
              accept="application/pdf"
              onChange={(event) => setFile(event.target.files?.[0] ?? null)}
            />
            <span>{file ? file.name : "Choose a PDF statement"}</span>
          </label>

          <div className="flex flex-wrap gap-3">
            <button
              className="rounded-full bg-emerald-400 px-5 py-2 text-sm font-medium text-zinc-950 disabled:opacity-50"
              disabled={isSubmitting || !file}
              onClick={() => void handlePreview()}
              type="button"
            >
              {isSubmitting ? "Parsing..." : "Preview upload"}
            </button>
            <button
              className="rounded-full border border-white/10 px-5 py-2 text-sm text-zinc-300 disabled:opacity-50"
              disabled={isSubmitting || !preview || preview.duplicate}
              onClick={() => void handleConfirm()}
              type="button"
            >
              Confirm upload
            </button>
          </div>

          {message ? <p className="text-sm text-amber-300">{message}</p> : null}
        </div>

        <aside className="rounded-3xl border border-white/10 bg-zinc-950/60 p-5">
          <h3 className="text-sm font-medium uppercase tracking-[0.3em] text-zinc-500">
            Upload history
          </h3>
          <div className="mt-4 space-y-3 text-sm">
            {uploads.map((upload) => (
              <div
                key={upload.id}
                className="rounded-2xl border border-white/10 p-4"
              >
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="font-medium">{upload.filename}</p>
                    <p className="mt-1 text-zinc-400">
                      {titleCase(upload.source_type)} ·{" "}
                      {upload.transaction_count ?? 0} transactions
                    </p>
                  </div>
                  <button
                    className="text-xs text-rose-300"
                    onClick={() => void handleDelete(upload.id)}
                    type="button"
                  >
                    Delete
                  </button>
                </div>
              </div>
            ))}
            {uploads.length === 0 ? (
              <p className="text-zinc-500">No uploads yet.</p>
            ) : null}
          </div>
        </aside>
      </section>

      {preview ? (
        <section className="rounded-3xl border border-white/10 bg-white/5 p-6 shadow-2xl shadow-black/20">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 pb-4">
            <div>
              <h3 className="text-lg font-semibold">Preview transactions</h3>
              <p className="mt-1 text-sm text-zinc-400">
                {preview.statement_month ?? "Unknown month"} ·{" "}
                {preview.total_transactions} transactions
              </p>
            </div>
            {preview.duplicate ? (
              <span className="rounded-full bg-amber-400/10 px-3 py-1 text-xs text-amber-300">
                Duplicate hash detected
              </span>
            ) : null}
          </div>

          <div className="mt-6 space-y-6">
            {Object.entries(preview.sections).map(
              ([sectionName, transactions]) => (
                <div key={sectionName}>
                  <h4 className="mb-3 text-sm font-medium uppercase tracking-[0.2em] text-zinc-500">
                    {titleCase(sectionName)}
                  </h4>
                  <div className="overflow-x-auto rounded-2xl border border-white/10">
                    <table className="min-w-full text-sm">
                      <thead className="bg-white/5 text-left text-zinc-400">
                        <tr>
                          <th className="px-4 py-3">Date</th>
                          <th className="px-4 py-3">Description</th>
                          <th className="px-4 py-3">Amount</th>
                          <th className="px-4 py-3">Holder</th>
                          <th className="px-4 py-3">Category</th>
                        </tr>
                      </thead>
                      <tbody>
                        {transactions.map((transaction, index) => {
                          const key = `${sectionName}-${index}`;
                          return (
                            <tr
                              key={key}
                              className="border-t border-white/10 align-top"
                            >
                              <td className="px-4 py-3 text-zinc-400">
                                {transaction.date}
                              </td>
                              <td className="px-4 py-3">
                                <div>{transaction.description}</div>
                                <div className="mt-1 text-xs text-zinc-500">
                                  {transaction.counterparty ??
                                    transaction.payment_method ??
                                    transaction.transaction_type}
                                </div>
                              </td>
                              <td className="px-4 py-3">
                                {formatCurrency(transaction.amount)}
                              </td>
                              <td className="px-4 py-3 text-zinc-400">
                                {transaction.card_holder}
                              </td>
                              <td className="px-4 py-3">
                                <select
                                  className="w-full rounded-xl border border-white/10 bg-zinc-950 px-3 py-2"
                                  value={
                                    transaction.suggested_category_id ?? ""
                                  }
                                  onChange={(event) =>
                                    updateCategory(
                                      key,
                                      event.target.value
                                        ? Number(event.target.value)
                                        : null,
                                    )
                                  }
                                >
                                  <option value="">Uncategorized</option>
                                  {categories.map((category) => (
                                    <option
                                      key={category.id}
                                      value={category.id}
                                    >
                                      {category.name}
                                    </option>
                                  ))}
                                </select>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>
              ),
            )}
          </div>
        </section>
      ) : null}
    </div>
  );
}
