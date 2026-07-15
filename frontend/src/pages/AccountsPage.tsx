import { useCallback, useEffect, useMemo, useState } from "react";

import { api } from "@/lib/api";
import type { Account } from "@/types";

const emptyForm = {
  holder_name: "",
  account_type: "credit_card",
  bank_name: "",
  account_identifier: "",
  label: "",
};

export default function AccountsPage() {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form, setForm] = useState(emptyForm);

  const loadAccounts = useCallback(async () => {
    setAccounts(await api.listAccounts());
  }, []);

  useEffect(() => {
    void loadAccounts();
  }, [loadAccounts]);

  const isEditing = editingId !== null;
  const title = useMemo(
    () => (isEditing ? "Edit account" : "Add account"),
    [isEditing],
  );

  function resetForm() {
    setEditingId(null);
    setForm(emptyForm);
  }

  async function handleSubmit() {
    if (!form.holder_name.trim() || !form.bank_name.trim()) {
      return;
    }

    const payload = {
      holder_name: form.holder_name.trim(),
      account_type: form.account_type,
      bank_name: form.bank_name.trim(),
      account_identifier: form.account_identifier.trim() || null,
      label: form.label.trim() || null,
    };

    if (editingId === null) {
      await api.createAccount(payload);
    } else {
      await api.updateAccount(editingId, payload);
    }

    resetForm();
    await loadAccounts();
  }

  async function handleDelete(accountId: number) {
    await api.deleteAccount(accountId);
    if (editingId === accountId) {
      resetForm();
    }
    await loadAccounts();
  }

  function handleEdit(account: Account) {
    setEditingId(account.id);
    setForm({
      holder_name: account.holder_name,
      account_type: account.account_type,
      bank_name: account.bank_name,
      account_identifier: account.account_identifier ?? "",
      label: account.label ?? "",
    });
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[0.95fr_1.05fr]">
      <section className="rounded-3xl border border-white/10 bg-white/5 p-6 shadow-2xl shadow-black/20">
        <h2 className="text-xl font-semibold">{title}</h2>
        <p className="mt-2 text-sm text-zinc-400">
          Configure the holder and account metadata the upload flow uses.
        </p>

        <div className="mt-6 grid gap-4">
          <input
            className="rounded-2xl border border-white/10 bg-zinc-950 px-3 py-2"
            placeholder="Holder name"
            value={form.holder_name}
            onChange={(event) =>
              setForm((current) => ({
                ...current,
                holder_name: event.target.value,
              }))
            }
          />
          <select
            className="rounded-2xl border border-white/10 bg-zinc-950 px-3 py-2"
            value={form.account_type}
            onChange={(event) =>
              setForm((current) => ({
                ...current,
                account_type: event.target.value,
              }))
            }
          >
            <option value="credit_card">Credit card</option>
            <option value="savings">Savings</option>
          </select>
          <input
            className="rounded-2xl border border-white/10 bg-zinc-950 px-3 py-2"
            placeholder="Bank name"
            value={form.bank_name}
            onChange={(event) =>
              setForm((current) => ({
                ...current,
                bank_name: event.target.value,
              }))
            }
          />
          <input
            className="rounded-2xl border border-white/10 bg-zinc-950 px-3 py-2"
            placeholder="Account identifier (optional)"
            value={form.account_identifier}
            onChange={(event) =>
              setForm((current) => ({
                ...current,
                account_identifier: event.target.value,
              }))
            }
          />
          <input
            className="rounded-2xl border border-white/10 bg-zinc-950 px-3 py-2"
            placeholder="Label (optional)"
            value={form.label}
            onChange={(event) =>
              setForm((current) => ({ ...current, label: event.target.value }))
            }
          />
          <div className="flex gap-3">
            <button
              className="rounded-full bg-emerald-400 px-4 py-2 text-sm font-medium text-zinc-950"
              onClick={() => void handleSubmit()}
              type="button"
            >
              {isEditing ? "Save changes" : "Add account"}
            </button>
            {isEditing ? (
              <button
                className="rounded-full border border-white/10 px-4 py-2 text-sm text-zinc-300"
                onClick={resetForm}
                type="button"
              >
                Cancel
              </button>
            ) : null}
          </div>
        </div>
      </section>

      <section className="rounded-3xl border border-white/10 bg-white/5 p-6 shadow-2xl shadow-black/20">
        <h2 className="text-xl font-semibold">Accounts</h2>
        <p className="mt-2 text-sm text-zinc-400">
          Add at least one account before uploading bank statements.
        </p>

        <div className="mt-6 overflow-x-auto rounded-2xl border border-white/10">
          <table className="min-w-full text-sm">
            <thead className="bg-white/5 text-left text-zinc-400">
              <tr>
                <th className="px-4 py-3">Holder</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Bank</th>
                <th className="px-4 py-3">Identifier</th>
                <th className="px-4 py-3">Label</th>
                <th className="px-4 py-3" />
              </tr>
            </thead>
            <tbody>
              {accounts.map((account) => (
                <tr
                  key={account.id}
                  className="border-t border-white/10 align-top"
                >
                  <td className="px-4 py-3">{account.holder_name}</td>
                  <td className="px-4 py-3">{account.account_type}</td>
                  <td className="px-4 py-3">{account.bank_name}</td>
                  <td className="px-4 py-3 text-zinc-400">
                    {account.account_identifier ?? "-"}
                  </td>
                  <td className="px-4 py-3 text-zinc-400">
                    {account.label ?? "-"}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex justify-end gap-3">
                      <button
                        className="text-xs text-emerald-300"
                        onClick={() => handleEdit(account)}
                        type="button"
                      >
                        Edit
                      </button>
                      <button
                        className="text-xs text-rose-300"
                        onClick={() => void handleDelete(account.id)}
                        type="button"
                      >
                        Delete
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {accounts.length === 0 ? (
            <div className="px-4 py-6 text-sm text-zinc-500">
              No accounts configured yet.
            </div>
          ) : null}
        </div>
      </section>
    </div>
  );
}
