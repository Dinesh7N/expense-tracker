import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  useReactTable,
} from "@tanstack/react-table";
import {
  useCallback,
  useDeferredValue,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { api } from "@/lib/api";
import { formatCurrency, titleCase } from "@/lib/format";
import type { Category, Transaction } from "@/types";

const columnHelper = createColumnHelper<Transaction>();

export default function TransactionsPage() {
  const [categories, setCategories] = useState<Category[]>([]);
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [holders, setHolders] = useState<string[]>([]);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [bulkCategoryId, setBulkCategoryId] = useState<string>("");
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search);
  const [filters, setFilters] = useState({
    holder: "all",
    account_type: "all",
    payment_method: "",
    transaction_type: "",
  });
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editingDescription, setEditingDescription] = useState("");
  const editingInputRef = useRef<HTMLInputElement | null>(null);
  const saveInFlightRef = useRef(false);

  const loadData = useCallback(async () => {
    const [categoryData, transactionData] = await Promise.all([
      api.listCategories(),
      api.listTransactions({
        ...filters,
        search: deferredSearch || undefined,
        limit: 500,
      }),
    ]);
    setCategories(categoryData);
    setTransactions(transactionData);
  }, [deferredSearch, filters]);

  useEffect(() => {
    void api.getHolders().then(setHolders);
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  useEffect(() => {
    if (editingId !== null) {
      editingInputRef.current?.focus();
    }
  }, [editingId]);

  const updateCategory = useCallback(
    async (transactionId: number, categoryId: number | null) => {
      const updated = await api.updateTransaction(transactionId, {
        category_id: categoryId,
      });
      setTransactions((current) =>
        current.map((transaction) =>
          transaction.id === transactionId ? updated : transaction,
        ),
      );
    },
    [],
  );

  const startEditing = useCallback((transaction: Transaction) => {
    setEditingId(transaction.id);
    setEditingDescription(transaction.description);
  }, []);

  const stopEditing = useCallback(() => {
    setEditingId(null);
    setEditingDescription("");
  }, []);

  const saveDescription = useCallback(
    async (transaction: Transaction) => {
      if (saveInFlightRef.current) {
        return;
      }

      const nextDescription = editingDescription.trim();
      if (!nextDescription) {
        setEditingDescription(transaction.description);
        return;
      }
      if (nextDescription === transaction.description) {
        stopEditing();
        return;
      }

      saveInFlightRef.current = true;
      try {
        const updated = await api.updateTransaction(transaction.id, {
          description: nextDescription,
        });
        setTransactions((current) =>
          current.map((item) => (item.id === transaction.id ? updated : item)),
        );
        stopEditing();
      } finally {
        saveInFlightRef.current = false;
      }
    },
    [editingDescription, stopEditing],
  );

  const deleteTransaction = useCallback(async (transactionId: number) => {
    if (!window.confirm("Hide this transaction from analysis?")) {
      return;
    }

    await api.deleteTransaction(transactionId);
    setTransactions((current) =>
      current.filter((item) => item.id !== transactionId),
    );
    setSelectedIds((current) => current.filter((id) => id !== transactionId));
    setEditingId((current) => (current === transactionId ? null : current));
  }, []);

  async function applyBulkUpdate() {
    if (selectedIds.length === 0) {
      return;
    }
    await api.bulkUpdateTransactions({
      transaction_ids: selectedIds,
      category_id: bulkCategoryId ? Number(bulkCategoryId) : null,
    });
    setSelectedIds([]);
    await loadData();
  }

  const columns = useMemo(
    () => [
      columnHelper.display({
        id: "select",
        header: () => "",
        cell: ({ row }) => {
          const id = row.original.id;
          return (
            <input
              checked={selectedIds.includes(id)}
              onChange={(event) => {
                setSelectedIds((current) =>
                  event.target.checked
                    ? [...current, id]
                    : current.filter((item) => item !== id),
                );
              }}
              type="checkbox"
            />
          );
        },
      }),
      columnHelper.accessor("date", { header: "Date" }),
      columnHelper.display({
        id: "description",
        header: "Description",
        cell: ({ row }) => {
          const transaction = row.original;
          const isEditing = editingId === transaction.id;

          if (isEditing) {
            return (
              <input
                ref={editingInputRef}
                className="w-full rounded-xl border border-emerald-400/30 bg-zinc-950 px-3 py-2"
                value={editingDescription}
                onBlur={() => void saveDescription(transaction)}
                onChange={(event) => setEditingDescription(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    event.preventDefault();
                    void saveDescription(transaction);
                  }
                  if (event.key === "Escape") {
                    event.preventDefault();
                    stopEditing();
                  }
                }}
              />
            );
          }

          return (
            <button
              className="flex max-w-md items-center gap-2 text-left"
              onDoubleClick={() => startEditing(transaction)}
              type="button"
            >
              <span>{transaction.description}</span>
              {transaction.transaction_type === "transfer" ? (
                <span className="rounded-full border border-sky-400/30 bg-sky-400/10 px-2 py-0.5 text-[11px] uppercase tracking-wide text-sky-200">
                  Transfer
                </span>
              ) : null}
            </button>
          );
        },
      }),
      columnHelper.accessor("amount", {
        header: "Amount",
        cell: (info) => formatCurrency(info.getValue()),
      }),
      columnHelper.accessor("account_holder", { header: "Holder" }),
      columnHelper.accessor("account_type", {
        header: "Account",
        cell: (info) => titleCase(info.getValue() ?? ""),
      }),
      columnHelper.display({
        id: "category",
        header: "Category",
        cell: ({ row }) => (
          <select
            className="rounded-xl border border-white/10 bg-zinc-950 px-3 py-2"
            value={row.original.category_id ?? ""}
            onChange={(event) =>
              void updateCategory(
                row.original.id,
                event.target.value ? Number(event.target.value) : null,
              )
            }
          >
            <option value="">Uncategorized</option>
            {categories.map((category) => (
              <option key={category.id} value={category.id}>
                {category.name}
              </option>
            ))}
          </select>
        ),
      }),
      columnHelper.accessor("payment_method", {
        header: "Method",
        cell: (info) => info.getValue() ?? "-",
      }),
      columnHelper.display({
        id: "actions",
        header: "Actions",
        cell: ({ row }) => (
          <button
            className="text-xs text-rose-300"
            onClick={() => void deleteTransaction(row.original.id)}
            type="button"
          >
            Delete
          </button>
        ),
      }),
    ],
    [
      categories,
      deleteTransaction,
      editingDescription,
      editingId,
      saveDescription,
      selectedIds,
      startEditing,
      stopEditing,
      updateCategory,
    ],
  );

  const table = useReactTable({
    data: transactions,
    columns,
    getCoreRowModel: getCoreRowModel(),
  });

  return (
    <div className="space-y-6">
      <section className="rounded-3xl border border-white/10 bg-white/5 p-6 shadow-2xl shadow-black/20">
        <div className="flex flex-wrap items-end gap-4">
          <label className="space-y-2 text-sm text-zinc-300">
            <span>Search</span>
            <input
              className="rounded-2xl border border-white/10 bg-zinc-950 px-3 py-2"
              onChange={(event) => setSearch(event.target.value)}
              value={search}
            />
          </label>
          <label className="space-y-2 text-sm text-zinc-300">
            <span>Holder</span>
            <select
              className="rounded-2xl border border-white/10 bg-zinc-950 px-3 py-2"
              value={filters.holder}
              onChange={(event) =>
                setFilters((current) => ({
                  ...current,
                  holder: event.target.value,
                }))
              }
            >
              <option value="all">All</option>
              {holders.map((holder) => (
                <option key={holder} value={holder}>
                  {holder}
                </option>
              ))}
            </select>
          </label>
          <label className="space-y-2 text-sm text-zinc-300">
            <span>Account type</span>
            <select
              className="rounded-2xl border border-white/10 bg-zinc-950 px-3 py-2"
              value={filters.account_type}
              onChange={(event) =>
                setFilters((current) => ({
                  ...current,
                  account_type: event.target.value,
                }))
              }
            >
              <option value="all">All</option>
              <option value="credit_card">Credit card</option>
              <option value="savings">Savings</option>
            </select>
          </label>
          <label className="space-y-2 text-sm text-zinc-300">
            <span>Payment method</span>
            <select
              className="rounded-2xl border border-white/10 bg-zinc-950 px-3 py-2"
              value={filters.payment_method}
              onChange={(event) =>
                setFilters((current) => ({
                  ...current,
                  payment_method: event.target.value,
                }))
              }
            >
              <option value="">Any</option>
              <option value="upi">UPI</option>
              <option value="neft">NEFT</option>
              <option value="ach">ACH</option>
            </select>
          </label>
          <label className="space-y-2 text-sm text-zinc-300">
            <span>Bulk category</span>
            <div className="flex gap-2">
              <select
                className="rounded-2xl border border-white/10 bg-zinc-950 px-3 py-2"
                value={bulkCategoryId}
                onChange={(event) => setBulkCategoryId(event.target.value)}
              >
                <option value="">Uncategorized</option>
                {categories.map((category) => (
                  <option key={category.id} value={category.id}>
                    {category.name}
                  </option>
                ))}
              </select>
              <button
                className="rounded-full bg-emerald-400 px-4 py-2 text-sm font-medium text-zinc-950"
                onClick={() => void applyBulkUpdate()}
                type="button"
              >
                Apply
              </button>
            </div>
          </label>
        </div>
      </section>

      <section className="overflow-x-auto rounded-3xl border border-white/10 bg-white/5 shadow-2xl shadow-black/20">
        <table className="min-w-full text-sm">
          <thead className="bg-white/5 text-left text-zinc-400">
            {table.getHeaderGroups().map((headerGroup) => (
              <tr key={headerGroup.id}>
                {headerGroup.headers.map((header) => (
                  <th key={header.id} className="px-4 py-3">
                    {header.isPlaceholder
                      ? null
                      : flexRender(
                          header.column.columnDef.header,
                          header.getContext(),
                        )}
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody>
            {table.getRowModel().rows.map((row) => (
              <tr key={row.id} className="border-t border-white/10 align-top">
                {row.getVisibleCells().map((cell) => (
                  <td key={cell.id} className="px-4 py-3">
                    {flexRender(cell.column.columnDef.cell, cell.getContext())}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
