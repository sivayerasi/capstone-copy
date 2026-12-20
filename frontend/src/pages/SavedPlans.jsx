import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { api, ApiError } from '../api/client.js';
import { isNetworkError, demoPlanSummary, DEMO_PLAN_ID } from '../demo/demoData.js';

// Saved plans list (Task 25/26). One line per plan, newest first, with the
// family name, size and estimated total. Opens a plan or deletes it.
export default function SavedPlans() {
  const navigate = useNavigate();
  const location = useLocation();
  const newPlanId = location.state?.newPlanId;

  const [plans, setPlans] = useState(null); // null = loading
  const [error, setError] = useState('');
  const [demo, setDemo] = useState(false);

  function load() {
    (async () => {
      try {
        const data = await api.listPlans();
        setPlans(data.plans);
        setDemo(false);
      } catch (err) {
        if (isNetworkError(err)) {
          setDemo(true);
          setPlans([demoPlanSummary()]);
          return;
        }
        setPlans([]);
        setError(
          err instanceof ApiError && err.status === 401
            ? 'Please log in to see your saved plans.'
            : 'Could not load your saved plans. Check your connection and try again.'
        );
      }
    })();
  }

  useEffect(load, []);

  async function remove(planId) {
    if (demo) {
      setPlans((list) => list.filter((p) => p.plan_id !== planId));
      return;
    }
    try {
      await api.deletePlan(planId);
      setPlans((list) => list.filter((p) => p.plan_id !== planId));
    } catch (err) {
      setError(err.message);
    }
  }

  function open(planId) {
    navigate(`/plans/${planId}`);
  }

  if (plans === null) {
    return <section className="hero center"><p className="lede">Loading your plans…</p></section>;
  }

  return (
    <section>
      <div className="hero saved-hero">
        <h1>Saved plans</h1>
        {newPlanId && (
          <p className="form-notice" role="status">Your new plan is ready — it is at the top of the list.</p>
        )}
        {demo && (
          <p className="form-notice" role="status">Demo mode: the API is not deployed, so this list shows a sample plan. Opening it works fully.</p>
        )}
        {error && <p className="form-error" role="alert">{error}</p>}

        {plans.length === 0 ? (
          <>
            <p className="lede">You have no saved plans yet.</p>
            <Link className="button" to="/plan">Create your first meal plan</Link>
          </>
        ) : (
          <ul className="plan-list">
            {plans.map((p) => (
              <li key={p.plan_id} className={p.plan_id === newPlanId ? 'new' : ''}>
                <button type="button" className="plan-line" onClick={() => open(p.plan_id)}>
                  <span className="plan-name">
                    {p.family_name || 'Family plan'}
                    {!p.complete && <span className="tag">incomplete</span>}
                    {p.plan_id === DEMO_PLAN_ID && <span className="tag">demo</span>}
                  </span>
                  <span className="plan-meta">
                    {p.meals} meals · est. Rs. {Number(p.total_inr).toLocaleString('en-IN')} ·{' '}
                    {new Date(p.created_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })}
                  </span>
                </button>
                <button type="button" className="link-button danger" onClick={() => remove(p.plan_id)}>
                  Delete
                </button>
              </li>
            ))}
          </ul>
        )}

        <p className="auth-alt"><Link to="/plan">Create another plan</Link></p>
      </div>
    </section>
  );
}
