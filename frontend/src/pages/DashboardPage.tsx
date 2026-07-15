import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { api } from "@/lib/api";
import { formatCurrency } from "@/lib/format";
import type {
  Account,
  CardComparison,
  DashboardSummary,
  MonthlyTrendPoint,
  SpendingByCategory,
  TopMerchant,
} from "@/types";

const colors = [
  "#34d399",
  "#60a5fa",
  "#f59e0b",
  "#f472b6",
  "#a78bfa",
  "#fb7185",
];

export default function DashboardPage() {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [holders, setHolders] = useState<string[]>([]);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [spending, setSpending] = useState<SpendingByCategory[]>([]);
  const [trend, setTrend] = useState<MonthlyTrendPoint[]>([]);
  const [topMerchants, setTopMerchants] = useState<TopMerchant[]>([]);
  const [comparison, setComparison] = useState<CardComparison | null>(null);
  const [filters, setFilters] = useState({
    card: "all",
    account_type: "all",
    from: "",
    to: "",
  });

  useEffect(() => {
    void Promise.all([
      api.listAccounts(),
      api.getHolders(),
      api.getSummary(filters),
      api.getSpendingByCategory(filters),
      api.getMonthlyTrend({ ...filters, months: 12 }),
      api.getTopMerchants({ ...filters, limit: 8 }),
      api.getCardComparison({
        from: filters.from || undefined,
        to: filters.to || undefined,
      }),
    ]).then(
      ([
        accountData,
        holderData,
        summaryData,
        spendingData,
        trendData,
        merchantData,
        comparisonData,
      ]) => {
        setAccounts(accountData);
        setHolders(holderData);
        setSummary(summaryData);
        setSpending(spendingData);
        setTrend(trendData);
        setTopMerchants(merchantData);
        setComparison(comparisonData);
      },
    );
  }, [filters]);

  const chartData = useMemo(
    () => trend.map((point) => ({ month: point.month, ...point.by_holder })),
    [trend],
  );

  const trendHolders = useMemo(() => {
    const names = new Set(holders);
    for (const point of trend) {
      for (const name of Object.keys(point.by_holder)) {
        names.add(name);
      }
    }
    return [...names];
  }, [holders, trend]);

  return (
    <div className="space-y-6">
      {accounts.length === 0 ? (
        <div className="rounded-2xl border border-sky-400/20 bg-sky-400/10 px-4 py-3 text-sm text-sky-100">
          No accounts configured. Set up your accounts to get started on the{" "}
          <Link className="underline" to="/accounts">
            accounts page
          </Link>
          .
        </div>
      ) : null}

      <section className="rounded-3xl border border-white/10 bg-white/5 p-6 shadow-2xl shadow-black/20">
        <div className="flex flex-wrap gap-4">
          <label className="space-y-2 text-sm text-zinc-300">
            <span>Holder</span>
            <select
              className="rounded-2xl border border-white/10 bg-zinc-950 px-3 py-2"
              value={filters.card}
              onChange={(event) =>
                setFilters((current) => ({
                  ...current,
                  card: event.target.value,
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
            <span>From</span>
            <input
              className="rounded-2xl border border-white/10 bg-zinc-950 px-3 py-2"
              type="date"
              value={filters.from}
              onChange={(event) =>
                setFilters((current) => ({
                  ...current,
                  from: event.target.value,
                }))
              }
            />
          </label>
          <label className="space-y-2 text-sm text-zinc-300">
            <span>To</span>
            <input
              className="rounded-2xl border border-white/10 bg-zinc-950 px-3 py-2"
              type="date"
              value={filters.to}
              onChange={(event) =>
                setFilters((current) => ({
                  ...current,
                  to: event.target.value,
                }))
              }
            />
          </label>
        </div>
      </section>

      <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {[
          {
            label: "Total spend",
            value: summary ? formatCurrency(summary.total_spend) : "-",
          },
          {
            label: "Average monthly",
            value: summary ? formatCurrency(summary.avg_monthly_spend) : "-",
          },
          { label: "Top category", value: summary?.top_category ?? "-" },
          {
            label: "Transactions",
            value: String(summary?.transaction_count ?? 0),
          },
        ].map((item) => (
          <div
            key={item.label}
            className="rounded-3xl border border-white/10 bg-white/5 p-5 shadow-2xl shadow-black/20"
          >
            <p className="text-sm text-zinc-400">{item.label}</p>
            <p className="mt-3 text-2xl font-semibold">{item.value}</p>
          </div>
        ))}
      </section>

      {(spending.some((item) => item.category_name === "Uncategorized") ||
        summary?.top_category === null) && (
        <div className="rounded-2xl border border-amber-400/20 bg-amber-400/10 px-4 py-3 text-sm text-amber-200">
          Uncategorized transactions are present. Review them on the
          transactions page.
        </div>
      )}

      <section className="grid gap-6 xl:grid-cols-[1.1fr_0.9fr]">
        <div className="rounded-3xl border border-white/10 bg-white/5 p-6 shadow-2xl shadow-black/20">
          <h2 className="text-lg font-semibold">Spending by category</h2>
          <div className="mt-6 h-80">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={spending}
                  dataKey="total"
                  nameKey="category_name"
                  outerRadius={110}
                >
                  {spending.map((entry, index) => (
                    <Cell
                      key={entry.category_name}
                      fill={colors[index % colors.length]}
                    />
                  ))}
                </Pie>
                <Tooltip formatter={(value: number) => formatCurrency(value)} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-3xl border border-white/10 bg-white/5 p-6 shadow-2xl shadow-black/20">
          <h2 className="text-lg font-semibold">Top merchants</h2>
          <div className="mt-6 space-y-4">
            {topMerchants.map((merchant, index) => (
              <div key={merchant.description} className="space-y-2">
                <div className="flex items-center justify-between text-sm">
                  <span>
                    {index + 1}. {merchant.description}
                  </span>
                  <span className="text-zinc-400">
                    {formatCurrency(merchant.total)}
                  </span>
                </div>
                <div className="h-2 rounded-full bg-white/10">
                  <div
                    className="h-2 rounded-full bg-emerald-400"
                    style={{
                      width: `${(merchant.total / (topMerchants[0]?.total || 1)) * 100}%`,
                    }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="grid gap-6 xl:grid-cols-[1.2fr_0.8fr]">
        <div className="rounded-3xl border border-white/10 bg-white/5 p-6 shadow-2xl shadow-black/20">
          <h2 className="text-lg font-semibold">Monthly trend</h2>
          <div className="mt-6 h-80">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#27272a" />
                <XAxis dataKey="month" stroke="#a1a1aa" />
                <YAxis stroke="#a1a1aa" />
                <Tooltip formatter={(value: number) => formatCurrency(value)} />
                {trendHolders.map((holder, index) => (
                  <Bar
                    key={holder}
                    dataKey={holder}
                    stackId="a"
                    fill={colors[index % colors.length]}
                    radius={[8, 8, 0, 0]}
                  />
                ))}
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-3xl border border-white/10 bg-white/5 p-6 shadow-2xl shadow-black/20">
          <h2 className="text-lg font-semibold">Holder split</h2>
          <div className="mt-6 space-y-4 text-sm">
            {comparison?.by_holder.map((item) => (
              <div
                key={item.holder_name}
                className="rounded-2xl border border-white/10 p-4"
              >
                <p className="text-zinc-400">{item.holder_name}</p>
                <p className="mt-2 text-xl font-semibold">
                  {formatCurrency(item.total)}
                </p>
                <p className="mt-1 text-xs text-zinc-500">
                  Domestic {formatCurrency(item.domestic)}
                </p>
              </div>
            ))}
            <div className="rounded-2xl border border-white/10 p-4">
              <p className="text-zinc-400">International</p>
              <p className="mt-2 text-xl font-semibold">
                {formatCurrency(comparison?.international_total ?? 0)}
              </p>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
