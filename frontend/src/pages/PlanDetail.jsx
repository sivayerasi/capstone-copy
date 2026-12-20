import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, ApiError } from "../api/client.js";
import { isNetworkError, demoPlan, DEMO_PLAN_ID } from "../demo/demoData.js";
import { RecipeCard } from "../components/RecipeCard.jsx";

// Plan, recipe, shopping list views (Task 25) and edit controls (Task 27).
//
// One page, three tabs: the 7-day plan grid, the shopping list grouped by
// category, and the recipes. Edit controls (FR-EDT-01..04): swap one meal,
// regenerate a day, lock/unlock meals, regenerate unlocked or all. Locked
// meals never change on regenerate; a flash highlights what changed.

const SLOTS = [
  { value: "breakfast", label: "Breakfast" },
  { value: "lunch", label: "Lunch" },
  { value: "snack", label: "Snack" },
  { value: "dinner", label: "Dinner" },
];

const SLOT_LABEL = Object.fromEntries(SLOTS.map((s) => [s.value, s.label]));

const CATEGORIES = [
  { value: "vegetables", label: "Vegetables" },
  { value: "grains_pulses", label: "Grains & pulses" },
  { value: "dairy", label: "Dairy" },
  { value: "spices", label: "Spices" },
  { value: "oils", label: "Oils" },
  { value: "others", label: "Other items" },
];

const POLL_MS = 3000;
const MAX_WAIT_MS = 6 * 60 * 1000;
const FLASH_MS = 4000;

function formatQty(quantity, unit) {
  const n = Number(quantity);
  const rounded = n >= 10 ? Math.round(n) : Math.round(n * 10) / 10;
  const unitLabel =
    {
      kg: "kg",
      gram: "g",
      litre: "L",
      ml: "ml",
      piece: "pc",
      bunch: "bunch",
      dozen: "dozen",
    }[unit] ?? unit;
  return `${rounded} ${unitLabel}`;
}

function findRecipe(recipes, mealName) {
  const want = mealName.toLowerCase();
  return (
    recipes.find((r) => r.dish_name.toLowerCase() === want) ??
    recipes.find(
      (r) =>
        mealName.toLowerCase().includes(r.dish_name.toLowerCase()) ||
        r.dish_name.toLowerCase().includes(want),
    )
  );
}

// ---- demo-mode edit simulation (no backend) --------------------------------

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function pickOther(meals, meal) {
  const pool = meals.filter(
    (m) => m.slot === meal.slot && m.name !== meal.name,
  );
  if (pool.length === 0) return null;
  const other = pool[Math.floor(Math.random() * pool.length)];
  return {
    name: other.name,
    est_cost_inr: other.est_cost_inr,
    serving_note: other.serving_note,
  };
}

// Applies the same effect the real pipeline would, straight onto the demo plan.
function applyDemoEdit(plan, kind, day, slot) {
  const meals = plan.meals.map((m) => ({ ...m }));
  const targets = meals.filter((m) => {
    if (m.locked) return false;
    if (kind === "swap") return m.day === day && m.slot === slot;
    if (kind === "regen_day") return m.day === day;
    if (kind === "regen_unlocked") return true;
    return true; // regenerate_all
  });
  for (const target of targets) {
    const replacement = pickOther(meals, target);
    if (replacement) Object.assign(target, replacement);
  }
  return meals;
}

// ---- downloads (Task 28) ----------------------------------------------------

function csvEscape(cell) {
  const s = String(cell ?? "");
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

function downloadCsv(filename, rows) {
  const csv = rows.map((row) => row.map(csvEscape).join(",")).join("\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

// ---------------------------------------------------------------------------

export default function PlanDetail() {
  const { planId } = useParams();
  const [tab, setTab] = useState("plan");
  const [saved, setSaved] = useState(null);
  const [error, setError] = useState("");
  const [openDish, setOpenDish] = useState(null);

  // Edit state (Task 27)
  const [lockedKeys, setLockedKeys] = useState(() => new Set());
  const [busy, setBusy] = useState(""); // e.g. 'swap:3:lunch', 'day:3', 'unlocked', 'all'
  const [status, setStatus] = useState("");
  const [editError, setEditError] = useState("");
  const [flash, setFlash] = useState(() => new Set());
  const flashTimer = useRef(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const data = await api.getPlan(planId);
        if (!cancelled) setSaved(data);
      } catch (err) {
        if (cancelled) return;
        if (isNetworkError(err) || planId === DEMO_PLAN_ID) {
          setSaved(demoPlan());
          return;
        }
        setError(
          err instanceof ApiError && err.status === 401
            ? "Please log in to open this plan."
            : err.message,
        );
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [planId]);

  // Sync the locked set from the plan once it is loaded (and after refetches).
  useEffect(() => {
    if (!saved) return;
    setLockedKeys(
      new Set(
        (saved.plan?.meals ?? [])
          .filter((m) => m.locked)
          .map((m) => `${m.day}:${m.slot}`),
      ),
    );
  }, [saved]);

  useEffect(
    () => () => {
      if (flashTimer.current) clearTimeout(flashTimer.current);
    },
    [],
  );

  const isDemo = saved?.plan_id === DEMO_PLAN_ID;

  const byDay = useMemo(() => {
    const map = new Map();
    for (const meal of saved?.plan?.meals ?? []) {
      if (!map.has(meal.day)) map.set(meal.day, {});
      map.get(meal.day)[meal.slot] = meal;
    }
    return map;
  }, [saved]);

  const groupedItems = useMemo(() => {
    const groups = new Map();
    for (const item of saved?.shopping_list?.items ?? []) {
      if (!groups.has(item.category)) groups.set(item.category, []);
      groups.get(item.category).push(item);
    }
    return groups;
  }, [saved]);

  const lockedCount = lockedKeys.size;

  function flashKeys(keys) {
    setFlash(new Set(keys));
    if (flashTimer.current) clearTimeout(flashTimer.current);
    flashTimer.current = setTimeout(() => setFlash(new Set()), FLASH_MS);
  }

  // ---- lock / unlock (answers at once, no job) ------------------------------

  async function toggleLock(day, slot) {
    const key = `${day}:${slot}`;
    const next = new Set(lockedKeys);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    setLockedKeys(next);
    if (isDemo) return;
    try {
      const locked = [...next].map((k) => {
        const [d, s] = k.split(":");
        return { day: Number(d), slot: s };
      });
      const updated = await api.setLocks(planId, { locked });
      setSaved(updated);
    } catch (err) {
      setLockedKeys(lockedKeys); // roll back the optimistic flip
      setEditError(err.message);
    }
  }

  // ---- edit jobs (swap, regenerate) -----------------------------------------

  async function pollEditJob(jobBody) {
    const { job_id } = await api.startJob(jobBody);
    const deadline = Date.now() + MAX_WAIT_MS;
    while (Date.now() < deadline) {
      await sleep(POLL_MS);
      const state = await api.getJob(job_id);
      if (state.status === "done") return;
      if (state.status === "failed") {
        throw new ApiError(
          500,
          "edit_failed",
          state.error || "The change could not be made. Please try again.",
        );
      }
    }
    throw new ApiError(
      504,
      "timeout",
      "This is taking longer than expected. Please try again.",
    );
  }

  async function runEdit(kind, { day, slot, label, affected }) {
    if (busy) return;
    setEditError("");
    setBusy(
      kind === "swap"
        ? `swap:${day}:${slot}`
        : kind === "regen_day"
          ? `day:${day}`
          : kind,
    );
    setStatus(`Working: ${label}…`);
    try {
      if (isDemo) {
        await sleep(1600);
        setSaved((current) => ({
          ...current,
          plan: {
            ...current.plan,
            meals: applyDemoEdit(current.plan, kind, day, slot),
          },
        }));
      } else {
        const body =
          kind === "swap"
            ? { type: "swap", plan_id: planId, day, slot }
            : kind === "regen_day"
              ? { type: "regenerate_day", plan_id: planId, day }
              : kind === "regen_unlocked"
                ? { type: "regenerate_unlocked", plan_id: planId }
                : { type: "regenerate_all", plan_id: planId };
        await pollEditJob(body);
        const fresh = await api.getPlan(planId);
        setSaved(fresh);
      }
      flashKeys(affected);
    } catch (err) {
      setEditError(
        err instanceof ApiError
          ? err.message
          : "Something went wrong. Please try again.",
      );
    } finally {
      setBusy("");
      setStatus("");
    }
  }

  const swapMeal = (day, slot) =>
    runEdit("swap", {
      day,
      slot,
      label: `swapping ${SLOT_LABEL[slot].toLowerCase()} on day ${day}`,
      affected: [`${day}:${slot}`],
    });

  const regenDay = (day) =>
    runEdit("regen_day", {
      day,
      label: `regenerating day ${day}`,
      affected: SLOTS.map((s) => `${day}:${s.value}`),
    });

  const regenUnlocked = () =>
    runEdit("regen_unlocked", {
      label: "regenerating every unlocked meal",
      affected: (saved?.plan?.meals ?? [])
        .filter((m) => !lockedKeys.has(`${m.day}:${m.slot}`))
        .map((m) => `${m.day}:${m.slot}`),
    });

  const regenAll = () =>
    runEdit("regen_all", {
      label: "regenerating the whole plan",
      affected: (saved?.plan?.meals ?? []).map((m) => `${m.day}:${m.slot}`),
    });

  if (error) {
    return (
      <section className="hero">
        <h1>Saved plan</h1>
        <p className="form-error" role="alert">
          {error}
        </p>
        <Link className="button secondary" to="/saved">
          Back to saved plans
        </Link>
      </section>
    );
  }

  if (!saved) {
    return (
      <section className="hero center">
        <p className="lede">Opening your plan…</p>
      </section>
    );
  }

  const { plan, shopping_list: shopping, recipes, profile } = saved;
  const familyName =
    profile?.name || profile?.members?.[0]?.label || "Family plan";
  const total = Number(shopping?.total_inr ?? 0);
  const fileBase =
    familyName
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "") || "plan";

  function downloadPlanCsv() {
    downloadCsv(`${fileBase}-plan.csv`, [
      ["Day", "Slot", "Meal", "Estimated cost (INR)", "Locked", "Serving note"],
      ...(plan?.meals ?? []).map((m) => [
        m.day,
        SLOT_LABEL[m.slot] ?? m.slot,
        m.name,
        Number(m.est_cost_inr),
        m.locked ? "yes" : "no",
        m.serving_note ?? "",
      ]),
    ]);
  }

  function downloadShoppingCsv() {
    downloadCsv(`${fileBase}-shopping-list.csv`, [
      ["Category", "Item", "Quantity", "Unit", "Price (INR)"],
      ...(shopping?.items ?? []).map((i) => [
        i.category,
        i.name,
        Number(i.quantity),
        i.unit,
        Number(i.price_inr),
      ]),
      [],
      ["", "", "", "Estimated total", total],
    ]);
  }

  return (
    <section>
      <div className="hero">
        <div className="plan-head">
          <div>
            <h1>{familyName}</h1>
            <p className="lede">
              7-day plan · created{" "}
              {new Date(saved.created_at).toLocaleDateString("en-IN", {
                day: "numeric",
                month: "long",
              })}
            </p>
          </div>
          <div className="plan-total">
            <span className="plan-total-amount">
              Rs. {total.toLocaleString("en-IN")}
            </span>
            <span className="plan-total-label">estimated for the week</span>
          </div>
        </div>

        <div className="edit-bar" aria-label="Edit plan">
          <span className="edit-bar-title">Edit plan</span>
          <button
            type="button"
            className="button secondary small"
            disabled={!!busy || lockedCount === 0}
            title={
              lockedCount === 0
                ? "Lock a meal first — nothing is protected from edits"
                : "Replace every unlocked meal"
            }
            onClick={regenUnlocked}
          >
            Regenerate unlocked ({plan.meals.length - lockedCount})
          </button>
          <button
            type="button"
            className="button secondary small"
            disabled={!!busy}
            onClick={regenAll}
          >
            Regenerate all
          </button>
          {lockedCount > 0 && (
            <span className="hint">
              {lockedCount} locked · locked meals are never changed
            </span>
          )}
          {status && (
            <span className="hint" role="status">
              {status}
            </span>
          )}
          {editError && (
            <span className="form-error" role="alert">
              {editError}
            </span>
          )}
        </div>

        {shopping?.budget_warning && (
          <p className="form-error" role="alert">
            This list is over the weekly budget in your profile. Swap or
            regenerate some meals to bring it down.
          </p>
        )}

        {plan?.notices?.length > 0 && (
          <div className="notices">
            {plan.notices.map((n, i) => (
              <p className="notice" key={i}>
                {n}
              </p>
            ))}
          </div>
        )}

        <div className="print-actions">
          <button
            type="button"
            className="button secondary small"
            onClick={() => window.print()}
          >
            Print / Save as PDF
          </button>
          <button
            type="button"
            className="button secondary small"
            onClick={downloadPlanCsv}
          >
            Download plan (CSV)
          </button>
          <button
            type="button"
            className="button secondary small"
            onClick={downloadShoppingCsv}
          >
            Download shopping list (CSV)
          </button>
        </div>

        <div className="tabs" role="tablist">
          <button
            role="tab"
            aria-selected={tab === "plan"}
            className={tab === "plan" ? "tab on" : "tab"}
            onClick={() => setTab("plan")}
          >
            Plan
          </button>
          <button
            role="tab"
            aria-selected={tab === "shopping"}
            className={tab === "shopping" ? "tab on" : "tab"}
            onClick={() => setTab("shopping")}
          >
            Shopping list
          </button>
          <button
            role="tab"
            aria-selected={tab === "recipes"}
            className={tab === "recipes" ? "tab on" : "tab"}
            onClick={() => setTab("recipes")}
          >
            Recipes
          </button>
        </div>

      {/* ---------------- 7-day plan ---------------- */}
      <div className={tab === "plan" ? "screen" : "screen off"}>
        <div className="plan-week">
          {[1, 2, 3, 4, 5, 6, 7].map((day) => (
            <div className="day-card" key={day}>
              <div className="day-head">
                <h2>Day {day}</h2>
                <button
                  type="button"
                  className="link-button tiny"
                  disabled={!!busy}
                  onClick={() => regenDay(day)}
                >
                  Regenerate day
                </button>
              </div>
              {SLOTS.map((slot) => {
                const meal = byDay.get(day)?.[slot.value];
                if (!meal)
                  return (
                    <p className="meal empty" key={slot.value}>
                      {slot.label}: —
                    </p>
                  );
                const key = `${day}:${slot.value}`;
                const locked = lockedKeys.has(key);
                const recipe = findRecipe(recipes, meal.name);
                return (
                  <div
                    className={flash.has(key) ? "meal flash" : "meal"}
                    key={slot.value}
                  >
                    <div className="meal-top">
                      <span className="meal-slot">{slot.label}</span>
                      <span className="meal-actions">
                        {meal.locked && (
                          <span
                            className="tag"
                            title="Locked: edits will keep this meal"
                          >
                            locked
                          </span>
                        )}
                        <button
                          type="button"
                          className="link-button tiny"
                          disabled={!!busy}
                          title="Replace this meal with another dish"
                          onClick={() => swapMeal(day, slot.value)}
                        >
                          Swap
                        </button>
                        <button
                          type="button"
                          className="link-button tiny"
                          disabled={!!busy}
                          title={
                            locked
                              ? "Allow edits to change this meal"
                              : "Protect this meal from edits"
                          }
                          onClick={() => toggleLock(day, slot.value)}
                        >
                          {locked ? "Unlock" : "Lock"}
                        </button>
                      </span>
                    </div>
                    <p className="meal-name">{meal.name}</p>
                    <p className="meal-cost">
                      est. Rs.{" "}
                      {Number(meal.est_cost_inr).toLocaleString("en-IN")}
                    </p>
                    {meal.serving_note && (
                      <p className="meal-note">{meal.serving_note}</p>
                    )}
                    {recipe && (
                      <button
                        type="button"
                        className="link-button"
                        onClick={() => {
                          setTab("recipes");
                          setOpenDish(recipe.dish_name);
                        }}
                      >
                        Recipe
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          ))}
        </div>
      </div>

      {/* ---------------- shopping list ---------------- */}
      <div className={tab === "shopping" ? "screen" : "screen off"}>
        <div className="shopping">
          {CATEGORIES.map((cat) => {
            const items = groupedItems.get(cat.value) ?? [];
            if (items.length === 0) return null;
            return (
              <div className="shop-card" key={cat.value}>
                <h2>{cat.label}</h2>
                <table className="shop-table">
                  <tbody>
                    {items.map((item) => (
                      <tr key={item.name}>
                        <td>{item.name}</td>
                        <td className="num">
                          {formatQty(item.quantity, item.unit)}
                        </td>
                        <td className="num">
                          Rs. {Number(item.price_inr).toLocaleString("en-IN")}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          })}
          {shopping?.items?.length === 0 && (
            <p className="lede">The shopping list is empty.</p>
          )}
          <div className="shop-total">
            <p className="plan-total-amount">
              Rs. {total.toLocaleString("en-IN")}
            </p>
            <p className="plan-total-label">
              {shopping?.estimate_label ??
                "Estimated cost. Actual prices vary by shop, city and season."}
            </p>
          </div>
        </div>
      </div>

      {/* ---------------- recipes ---------------- */}
      <div className={tab === "recipes" ? "screen" : "screen off"}>
        <div className="recipes">
          {recipes.length === 0 && (
            <p className="lede">No recipes were saved with this plan.</p>
          )}
          {recipes.map((recipe) => (
            <RecipeCard
              key={recipe.dish_name}
              recipe={recipe}
              open={openDish === recipe.dish_name}
              onToggle={() =>
                setOpenDish(
                  openDish === recipe.dish_name ? null : recipe.dish_name,
                )
              }
            />
          ))}
        </div>
      </div>

      <p className="auth-alt">
        <Link to="/saved">Back to saved plans</Link>
      </p>
      </div>
    </section>
  );
}
