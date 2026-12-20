import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api, ApiError } from '../api/client.js';
import { isNetworkError, demoProfile, demoPlanSummary, DEMO_PROFILE_ID, DEMO_PLAN_ID } from '../demo/demoData.js';
import { Select } from '../components/Select.jsx';

// Generate, progress and error screens (Task 24, ADR-0007).
//
// The API starts an asynchronous job: POST /jobs returns a job id at once and
// a worker builds the plan. This page polls GET /jobs/{id} and shows the stage
// the pipeline reports (planning -> ingredients -> shopping list -> recipes),
// with a failure message and a retry button (FR-WEB-03, FR-WEB-10).

// Mirrors STAGE_START in orchestrator/pipeline.py: how far along the run is
// when each stage begins. 'starting' and 'editing' are set by the worker.
const STAGE_PERCENT = {
  starting: 3,
  planning: 5,
  ingredients: 35,
  shopping_list: 50,
  recipes: 55,
  editing: 75,
  done: 100,
};

const STAGE_LABEL = {
  starting: 'Starting',
  planning: "Planning the week's meals",
  ingredients: 'Working out the ingredients',
  shopping_list: 'Building the shopping list',
  recipes: 'Writing the recipes',
  editing: 'Checking and finalising your plan',
  done: 'Your plan is ready',
};

const POLL_MS = 3000;            // poll the status every three seconds
const MAX_WAIT_MS = 6 * 60 * 1000; // give up waiting after six minutes

export default function PlanView() {
  const navigate = useNavigate();

  const [profiles, setProfiles] = useState(null); // null = still loading
  const [profileId, setProfileId] = useState('');
  const [job, setJob] = useState(null);           // {job_id, status, stage, ...}
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [demo, setDemo] = useState(false);
  const pollRef = useRef(null);
  const deadlineRef = useRef(0);

  const stopPolling = useCallback(() => {
    if (pollRef.current) {
      clearTimeout(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  useEffect(() => stopPolling, [stopPolling]);

  // Load the family profiles; generation needs one. Without a deployed API,
  // demo data takes over so the whole flow can be tried out.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const data = await api.listProfiles();
        if (cancelled) return;
        setProfiles(data.profiles.map((p) => ({ ...p, profile_id: p.profile_id ?? p.id })));
        if (data.profiles.length > 0) {
          setProfileId(data.profiles[0].profile_id ?? data.profiles[0].id);
        }
      } catch (err) {
        if (cancelled) return;
        if (isNetworkError(err)) {
          const d = demoProfile();
          setProfiles([d]);
          setProfileId(DEMO_PROFILE_ID);
          setDemo(true);
          return;
        }
        setProfiles([]);
        if (err instanceof ApiError && err.status === 401) {
          setError('Please log in first.');
        } else {
          setError('Could not load your profiles. Check your connection and try again.');
        }
      }
    })();
    return () => { cancelled = true; };
  }, []);

  const poll = useCallback((jobId) => {
    pollRef.current = setTimeout(async () => {
      try {
        const latest = await api.getJob(jobId);
        setJob(latest);
        if (latest.status === 'done' && latest.plan_id) {
          navigate('/saved', { state: { newPlanId: latest.plan_id } });
          return;
        }
        if (latest.status === 'failed') return; // shown as an error; polling stops
        if (Date.now() > deadlineRef.current) {
          setJob((j) => (j && j.status === 'failed' ? j : { ...latest, status: 'failed', error: 'The plan is taking unusually long. Please try again.' }));
          return;
        }
        poll(jobId);
      } catch {
        // A single failed poll (network blip) is not fatal: keep trying.
        if (Date.now() > deadlineRef.current) {
          setJob((j) => ({ ...j, status: 'failed', error: 'Lost contact with the server while waiting. Please try again.' }));
          return;
        }
        poll(jobId);
      }
    }, POLL_MS);
  }, [navigate]);

  const start = useCallback(async () => {
    setError('');
    setBusy(true);
    stopPolling();
    try {
      if (demo) {
        // Demo mode: fake the asynchronous pipeline so the progress screen can
        // be seen. Each poll advances one stage; 'done' opens the demo plan.
        deadlineRef.current = Date.now() + MAX_WAIT_MS;
        setJob({ job_id: DEMO_PLAN_ID, status: 'running', stage: 'starting', plan_id: '', error: '' });
        setBusy(false);
        const stages = ['planning', 'ingredients', 'shopping_list', 'recipes', 'editing'];
        let i = 0;
        const tick = () => {
          pollRef.current = setTimeout(() => {
            if (i < stages.length) {
              setJob({ job_id: DEMO_PLAN_ID, status: 'running', stage: stages[i], plan_id: '', error: '' });
              i += 1;
              tick();
            } else {
              setJob({ job_id: DEMO_PLAN_ID, status: 'done', stage: 'done', plan_id: DEMO_PLAN_ID, error: '' });
            }
          }, 1600);
        };
        tick();
        return;
      }
      const { job_id } = await api.startJob({ type: 'generate', profile_id: profileId });
      deadlineRef.current = Date.now() + MAX_WAIT_MS;
      setJob({ job_id, status: 'waiting', stage: '', plan_id: '', error: '' });
      setBusy(false);
      poll(job_id);
    } catch (err) {
      setBusy(false);
      setError(err.message);
    }
  }, [demo, profileId, poll, stopPolling]);

  const retry = () => {
    setJob(null);
    start();
  };

  // ------------------------------------------------------------------ views

  if (profiles === null) {
    return <section className="hero center"><p className="lede">Loading…</p></section>;
  }

  if (profiles.length === 0) {
    return (
      <section className="hero">
        <h1>Create a meal plan</h1>
        <p className="lede">You need a family profile first. It takes a minute to fill in.</p>
        <Link className="button" to="/profile">Fill in your profile</Link>
      </section>
    );
  }

  const running = job && job.status !== 'failed' && job.status !== 'done';
  const percent = job ? (STAGE_PERCENT[job.stage] ?? (job.status === 'waiting' ? 2 : 0)) : 0;
  const chosen = profiles.find((p) => (p.profile_id ?? p.id) === profileId);
  const profileName = chosen?.profile?.name || chosen?.name || chosen?.profile?.members?.[0]?.label || chosen?.members?.[0]?.label || 'your family';

  return (
    <section>
      <div className="hero">
        <h1>Create a meal plan</h1>
        {demo && <p className="form-notice" role="status">Demo mode: the API is not deployed. Generating shows the real progress screen and ends with a sample plan.</p>}
        <p className="lede">
          We build a 7-day plan for {profileName}: meals, shopping list and recipes.
          It usually takes one or two minutes.
        </p>

        {error && <p className="form-error" role="alert">{error}</p>}

        {!running && !job && (
          <>
            <label className="field">
              Family profile
              <Select
                value={profileId}
                onChange={setProfileId}
                options={profiles.map((p) => {
                  const id = p.profile_id ?? p.id;
                  const label = p.profile?.name || p.name || (p.profile?.members?.[0]?.label ?? p.members?.[0]?.label ?? 'Family') + "'s profile";
                  return { value: id, label };
                })}
              />
            </label>
            <div className="actions">
              <button className="button" type="button" onClick={start} disabled={busy || !profileId}>
                {busy ? 'Starting…' : 'Create my meal plan'}
              </button>
              <Link className="button secondary" to="/profile">Edit profile</Link>
            </div>
          </>
        )}

        {running && (
          <div className="progress-box" role="status">
            <p className="progress-stage">
              {STAGE_LABEL[job.stage] ?? 'Working on your plan…'}
            </p>
            <div className="progress-bar" aria-hidden="true">
              <div className="progress-fill" style={{ width: `${Math.max(percent, 5)}%` }} />
            </div>
            <p className="progress-hint">This usually takes one or two minutes. You can keep this tab open.</p>
          </div>
        )}

        {job && job.status === 'failed' && (
          <div className="progress-box failed" role="alert">
            <p className="progress-stage">Sorry — your plan could not be created.</p>
            <p className="form-error">{job.error || 'Something went wrong on our side. Please try again.'}</p>
            <div className="actions">
              <button className="button" type="button" onClick={retry}>Try again</button>
              <Link className="button secondary" to="/profile">Check my profile</Link>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
