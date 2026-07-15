import { useCallback, useEffect, useMemo, useState } from "react";

import { api } from "@/lib/api";
import type { Category } from "@/types";

export default function CategoriesPage() {
  const [categories, setCategories] = useState<Category[]>([]);
  const [newCategoryName, setNewCategoryName] = useState("");
  const [newRuleKeyword, setNewRuleKeyword] = useState("");
  const [ruleCategoryId, setRuleCategoryId] = useState<string>("");

  const loadCategories = useCallback(async () => {
    setCategories(await api.listCategories());
  }, []);

  useEffect(() => {
    void loadCategories();
  }, [loadCategories]);

  const rules = useMemo(
    () =>
      categories.flatMap((category) =>
        category.rules.map((rule) => ({
          ...rule,
          category_name: category.name,
        })),
      ),
    [categories],
  );

  async function handleCreateCategory() {
    if (!newCategoryName.trim()) {
      return;
    }
    await api.createCategory({ name: newCategoryName.trim() });
    setNewCategoryName("");
    await loadCategories();
  }

  async function handleDeleteCategory(categoryId: number) {
    await api.deleteCategory(categoryId);
    await loadCategories();
  }

  async function handleToggleAnalyticsExclusion(category: Category) {
    await api.updateCategory(category.id, {
      name: category.name,
      icon: category.icon,
      parent_id: category.parent_id,
      exclude_from_analytics: !category.exclude_from_analytics,
    });
    await loadCategories();
  }

  async function handleCreateRule() {
    if (!newRuleKeyword.trim() || !ruleCategoryId) {
      return;
    }
    await api.createRule({
      keyword: newRuleKeyword.trim(),
      category_id: Number(ruleCategoryId),
    });
    setNewRuleKeyword("");
    await loadCategories();
  }

  async function handleDeleteRule(ruleId: number) {
    await api.deleteRule(ruleId);
    await loadCategories();
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[0.9fr_1.1fr]">
      <section className="rounded-3xl border border-white/10 bg-white/5 p-6 shadow-2xl shadow-black/20">
        <div className="flex items-center justify-between gap-4">
          <div>
            <h2 className="text-xl font-semibold">Categories</h2>
            <p className="mt-2 text-sm text-zinc-400">
              Manage reusable spending buckets.
            </p>
          </div>
        </div>
        <div className="mt-4 flex gap-2">
          <input
            className="flex-1 rounded-2xl border border-white/10 bg-zinc-950 px-3 py-2"
            placeholder="Add category"
            value={newCategoryName}
            onChange={(event) => setNewCategoryName(event.target.value)}
          />
          <button
            className="rounded-full bg-emerald-400 px-4 py-2 text-sm font-medium text-zinc-950"
            onClick={() => void handleCreateCategory()}
            type="button"
          >
            Add
          </button>
        </div>
        <div className="mt-6 space-y-3">
          {categories.map((category) => (
            <div
              key={category.id}
              className="flex items-center justify-between rounded-2xl border border-white/10 p-4"
            >
              <div>
                <p className="font-medium">{category.name}</p>
                <p className="mt-1 text-xs text-zinc-500">
                  {category.rules.length} rule(s)
                </p>
              </div>
              <div className="flex items-center gap-3">
                <button
                  className={
                    category.exclude_from_analytics
                      ? "rounded-full border border-amber-300/40 bg-amber-300/10 px-3 py-1 text-xs font-medium text-amber-200"
                      : "rounded-full border border-white/10 px-3 py-1 text-xs font-medium text-zinc-400"
                  }
                  onClick={() => void handleToggleAnalyticsExclusion(category)}
                  type="button"
                >
                  {category.exclude_from_analytics
                    ? "Excluded from analytics"
                    : "Included in analytics"}
                </button>
                <button
                  className="text-xs text-rose-300"
                  onClick={() => void handleDeleteCategory(category.id)}
                  type="button"
                >
                  Delete
                </button>
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="rounded-3xl border border-white/10 bg-white/5 p-6 shadow-2xl shadow-black/20">
        <div>
          <h2 className="text-xl font-semibold">Keyword rules</h2>
          <p className="mt-2 text-sm text-zinc-400">
            Teach the categorizer how to classify merchants.
          </p>
        </div>

        <div className="mt-4 grid gap-2 sm:grid-cols-[1fr_220px_auto]">
          <input
            className="rounded-2xl border border-white/10 bg-zinc-950 px-3 py-2"
            placeholder="merchant keyword"
            value={newRuleKeyword}
            onChange={(event) => setNewRuleKeyword(event.target.value)}
          />
          <select
            className="rounded-2xl border border-white/10 bg-zinc-950 px-3 py-2"
            value={ruleCategoryId}
            onChange={(event) => setRuleCategoryId(event.target.value)}
          >
            <option value="">Select category</option>
            {categories.map((category) => (
              <option key={category.id} value={category.id}>
                {category.name}
              </option>
            ))}
          </select>
          <button
            className="rounded-full bg-emerald-400 px-4 py-2 text-sm font-medium text-zinc-950"
            onClick={() => void handleCreateRule()}
            type="button"
          >
            Add rule
          </button>
        </div>

        <div className="mt-6 space-y-3">
          {rules.map((rule) => (
            <div
              key={rule.id}
              className="flex items-center justify-between rounded-2xl border border-white/10 p-4"
            >
              <div>
                <p className="font-medium">{rule.keyword}</p>
                <p className="mt-1 text-xs text-zinc-500">
                  {rule.category_name}
                </p>
              </div>
              <button
                className="text-xs text-rose-300"
                onClick={() => void handleDeleteRule(rule.id)}
                type="button"
              >
                Delete
              </button>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
