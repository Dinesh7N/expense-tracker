import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import { formatCurrency } from "@/lib/format";
import type { Transaction, TransferCandidate, TransferLink } from "@/types";

function TransactionSummary({
  label,
  transaction,
}: {
  label: string;
  transaction: Transaction;
}) {
  return (
    <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
      <p className="text-xs uppercase tracking-[0.2em] text-zinc-500">
        {label}
      </p>
      <p className="mt-2 font-medium text-zinc-100">
        {transaction.description}
      </p>
      <div className="mt-3 space-y-1 text-sm text-zinc-400">
        <p>{transaction.date}</p>
        <p>{formatCurrency(transaction.amount)}</p>
        <p>
          {transaction.account_holder ?? "Unknown"} ·{" "}
          {transaction.bank_name ?? "Bank"}
        </p>
        <p>{transaction.account_type ?? "-"}</p>
      </div>
    </div>
  );
}

export default function TransfersPage() {
  const [candidates, setCandidates] = useState<TransferCandidate[]>([]);
  const [links, setLinks] = useState<TransferLink[]>([]);
  const [loadingCandidates, setLoadingCandidates] = useState(false);

  const loadLinks = useCallback(async () => {
    setLinks(await api.listTransferLinks());
  }, []);

  useEffect(() => {
    void loadLinks();
  }, [loadLinks]);

  const detectTransfers = useCallback(async () => {
    setLoadingCandidates(true);
    try {
      const response = await api.detectTransfers();
      setCandidates(response.candidates);
    } finally {
      setLoadingCandidates(false);
    }
  }, []);

  const confirmCandidate = useCallback(async (candidate: TransferCandidate) => {
    const link = await api.createTransferLink({
      transaction_id_1: candidate.debit_transaction.id,
      transaction_id_2: candidate.credit_transaction.id,
    });
    setCandidates((current) =>
      current.filter(
        (item) =>
          item.debit_transaction.id !== candidate.debit_transaction.id ||
          item.credit_transaction.id !== candidate.credit_transaction.id,
      ),
    );
    setLinks((current) => [link, ...current]);
  }, []);

  const dismissCandidate = useCallback((candidate: TransferCandidate) => {
    setCandidates((current) =>
      current.filter(
        (item) =>
          item.debit_transaction.id !== candidate.debit_transaction.id ||
          item.credit_transaction.id !== candidate.credit_transaction.id,
      ),
    );
  }, []);

  const deleteLink = useCallback(async (linkId: number) => {
    await api.deleteTransferLink(linkId);
    setLinks((current) => current.filter((link) => link.id !== linkId));
  }, []);

  return (
    <div className="space-y-6">
      <section className="rounded-3xl border border-white/10 bg-white/5 p-6 shadow-2xl shadow-black/20">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h2 className="text-xl font-semibold">Detect Transfers</h2>
            <p className="mt-2 text-sm text-zinc-400">
              Scan transaction descriptions for your saved account identifiers,
              then confirm self-transfer matches.
            </p>
          </div>
          <button
            className="rounded-full bg-emerald-400 px-4 py-2 text-sm font-medium text-zinc-950"
            onClick={() => void detectTransfers()}
            type="button"
          >
            {loadingCandidates ? "Detecting..." : "Detect Transfers"}
          </button>
        </div>

        <div className="mt-6 space-y-4">
          {candidates.map((candidate) => (
            <article
              key={`${candidate.debit_transaction.id}-${candidate.credit_transaction.id}`}
              className="rounded-3xl border border-white/10 p-5"
            >
              <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
                <div className="grid flex-1 gap-4 md:grid-cols-2">
                  <TransactionSummary
                    label="Debit"
                    transaction={candidate.debit_transaction}
                  />
                  <TransactionSummary
                    label="Credit"
                    transaction={candidate.credit_transaction}
                  />
                </div>
                <div className="min-w-52 rounded-2xl border border-emerald-400/20 bg-emerald-400/5 p-4 text-sm text-zinc-300">
                  <p className="text-xs uppercase tracking-[0.2em] text-emerald-300/80">
                    Match reason
                  </p>
                  <p className="mt-2">
                    Identifier: {candidate.matched_account_identifier}
                  </p>
                  <div className="mt-4 flex gap-2">
                    <button
                      className="rounded-full bg-emerald-400 px-4 py-2 text-sm font-medium text-zinc-950"
                      onClick={() => void confirmCandidate(candidate)}
                      type="button"
                    >
                      Confirm
                    </button>
                    <button
                      className="rounded-full border border-white/10 px-4 py-2 text-sm text-zinc-300"
                      onClick={() => dismissCandidate(candidate)}
                      type="button"
                    >
                      Dismiss
                    </button>
                  </div>
                </div>
              </div>
            </article>
          ))}
          {candidates.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-white/10 px-4 py-6 text-sm text-zinc-500">
              No transfer candidates loaded.
            </div>
          ) : null}
        </div>
      </section>

      <section className="rounded-3xl border border-white/10 bg-white/5 p-6 shadow-2xl shadow-black/20">
        <h2 className="text-xl font-semibold">Linked Transfers</h2>
        <p className="mt-2 text-sm text-zinc-400">
          Confirmed links are excluded from spend analytics automatically.
        </p>

        <div className="mt-6 overflow-x-auto rounded-2xl border border-white/10">
          <table className="min-w-full text-sm">
            <thead className="bg-white/5 text-left text-zinc-400">
              <tr>
                <th className="px-4 py-3">Debit</th>
                <th className="px-4 py-3">Credit</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Created</th>
                <th className="px-4 py-3" />
              </tr>
            </thead>
            <tbody>
              {links.map((link) => (
                <tr
                  key={link.id}
                  className="border-t border-white/10 align-top"
                >
                  <td className="px-4 py-3">
                    <p>{link.transaction_1.description}</p>
                    <p className="mt-1 text-xs text-zinc-500">
                      {link.transaction_1.date} ·{" "}
                      {formatCurrency(link.transaction_1.amount)}
                    </p>
                  </td>
                  <td className="px-4 py-3">
                    <p>{link.transaction_2.description}</p>
                    <p className="mt-1 text-xs text-zinc-500">
                      {link.transaction_2.date} ·{" "}
                      {formatCurrency(link.transaction_2.amount)}
                    </p>
                  </td>
                  <td className="px-4 py-3 text-zinc-300">{link.link_type}</td>
                  <td className="px-4 py-3 text-zinc-500">
                    {new Date(link.created_at).toLocaleString()}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button
                      className="text-xs text-rose-300"
                      onClick={() => void deleteLink(link.id)}
                      type="button"
                    >
                      Unlink
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {links.length === 0 ? (
            <div className="px-4 py-6 text-sm text-zinc-500">
              No confirmed transfer links yet.
            </div>
          ) : null}
        </div>
      </section>
    </div>
  );
}
