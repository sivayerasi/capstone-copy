import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, ApiError } from '../api/client.js';
import { isNetworkError, demoProfile, DEMO_PROFILE_ID } from '../demo/demoData.js';
import {
  ALLERGENS, DIETS, GENDERS, REGIONS,
  MAX_MEMBERS, MAX_AGE, MAX_BUDGET_INR, SAFE_TEXT,
} from '../profileOptions.js';

// Family profile page (Task 23, wizard layout). One profile per family:
// members with ages and allergies, one diet, one region and a weekly budget
// in INR (FR-PRO-01 to FR-PRO-07). No health-condition fields anywhere
// (FR-PRO-09). Validation messages say exactly what to fix (NFR-USE-03).
// The form is a three-step wizard so the page stays short:
//   1 Family & members  2 Diet & region  3 Budget & review.

const STEPS = ['Family & members', 'Diet & region', 'Budget & review'];

const emptyMember = () => ({ label: '', age: '', gender: 'female', allergies: [] });

const emptyProfile = () => ({
  name: '',
  members: [emptyMember(), emptyMember()],   // a family starts with two members
  diet: 'vegetarian',
  region: 'north_indian',
  weekly_budget_inr: '',
});

function labelForAllergies(values) {
  const found = ALLERGENS.filter((a) => values.includes(a.value)).map((a) => a.label);
  return found.length ? found.join(', ') : 'None';
}

export default function Profile() {
  const [profile, setProfile] = useState(emptyProfile());
  const [savedProfileId, setSavedProfileId] = useState(null);
  const [savedAt, setSavedAt] = useState(null);   // when the profile was last saved
  const [saving, setSaving] = useState(false);    // guards against double-click creates
  const [status, setStatus] = useState('loading'); // loading | edit | not-found
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [demo, setDemo] = useState(false);
  const [step, setStep] = useState(0);
  const [openMember, setOpenMember] = useState(0);   // accordion: which member card is expanded

  // Load the existing profile (there is at most one in v1). Without a deployed
  // API, demo data takes over so the page can be tried out end to end.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const data = await api.listProfiles();
        if (cancelled) return;
        if (data.profiles.length > 0) {
          const saved = data.profiles[0];
          setProfile({ ...emptyProfile(), ...(saved.profile ?? saved) });
          setSavedProfileId(saved.profile_id ?? saved.id ?? null);
          setSavedAt(saved.updated_at ?? saved.created_at ?? null);
        }
        setStatus('edit');
      } catch (err) {
        if (cancelled) return;
        if (isNetworkError(err)) {
          const d = demoProfile();
          setProfile({ ...emptyProfile(), ...d.profile });
          setSavedProfileId(DEMO_PROFILE_ID);
          setDemo(true);
          setStatus('edit');
          return;
        }
        setStatus('edit');
        setError(
          err instanceof ApiError && err.status === 401
            ? 'Please log in to see your saved profile.'
            : 'Could not load your saved profile. You can still edit and save below.'
        );
      }
    })();
    return () => { cancelled = true; };
  }, []);

  function update(field, value) {
    setProfile((p) => ({ ...p, [field]: value }));
  }

  function updateMember(index, field, value) {
    setProfile((p) => ({
      ...p,
      members: p.members.map((m, i) => (i === index ? { ...m, [field]: value } : m)),
    }));
  }

  function toggleAllergy(index, value) {
    setProfile((p) => ({
      ...p,
      members: p.members.map((m, i) => {
        if (i !== index) return m;
        const has = m.allergies.includes(value);
        return {
          ...m,
          allergies: has ? m.allergies.filter((a) => a !== value) : [...m.allergies, value],
        };
      }),
    }));
  }

  function addMember() {
    setProfile((p) => {
      if (p.members.length >= MAX_MEMBERS) return p;
      setOpenMember(p.members.length);   // open the new card for editing
      return { ...p, members: [...p.members, emptyMember()] };
    });
  }

  function removeMember(index) {
    setProfile((p) => {
      if (p.members.length <= 1) return p;
      setOpenMember((o) => (index < o ? o - 1 : Math.min(o, p.members.length - 2)));
      return { ...p, members: p.members.filter((_, i) => i !== index) };
    });
  }

  // Validation that mirrors the backend schema, one slice per wizard step,
  // with messages that say what to fix.
  function problemsForStep(s) {
    const problems = [];
    if (s === 0) {
      if (profile.name && !SAFE_TEXT.test(profile.name)) {
        problems.push('The profile name may use letters, numbers, spaces and . \' - only.');
      }
      if (profile.members.length < 1) problems.push('Add at least one family member.');
      profile.members.forEach((m, i) => {
        const who = m.label.trim() || `Member ${i + 1}`;
        if (!m.label.trim()) problems.push(`${who}: enter a name or label.`);
        else if (m.label.length > 40) problems.push(`${who}: the name is too long (40 characters at most).`);
        else if (!SAFE_TEXT.test(m.label)) problems.push(`${who}: the name may use letters, numbers, spaces and . \' - only.`);
        if (m.age === '' || Number.isNaN(Number(m.age))) problems.push(`${who}: enter an age.`);
        else {
          const age = Number(m.age);
          if (!Number.isInteger(age) || age < 0 || age > MAX_AGE) problems.push(`${who}: the age must be a whole number from 0 to ${MAX_AGE}.`);
        }
        if (!GENDERS.some((g) => g.value === m.gender)) problems.push(`${who}: pick a gender.`);
      });
    }
    if (s === 1) {
      if (!DIETS.some((d) => d.value === profile.diet)) problems.push('Pick one diet for the family.');
      if (!REGIONS.some((r) => r.value === profile.region)) problems.push('Pick one region.');
    }
    if (s === 2) {
      const budget = Number(profile.weekly_budget_inr);
      if (!profile.weekly_budget_inr || Number.isNaN(budget)) {
        problems.push('Enter a weekly budget in rupees.');
      } else if (budget <= 0 || budget > MAX_BUDGET_INR) {
        problems.push(`The weekly budget must be between Re. 1 and Rs. ${MAX_BUDGET_INR.toLocaleString('en-IN')}.`);
      }
    }
    return problems;
  }

  function goToNext() {
    const problems = problemsForStep(step);
    if (problems.length > 0) {
      setError(problems.join(' '));
      if (step === 0) {
        // Open the first member card that has a problem, so the message
        // always points at something the user can see.
        const idx = profile.members.findIndex((m) => {
          const labelOk = m.label.trim() && m.label.length <= 40 && SAFE_TEXT.test(m.label);
          const age = Number(m.age);
          const ageOk = m.age !== '' && Number.isInteger(age) && age >= 0 && age <= MAX_AGE;
          return !labelOk || !ageOk;
        });
        if (idx >= 0) setOpenMember(idx);
      }
      return;
    }
    setError('');
    setStep((s) => Math.min(s + 1, STEPS.length - 1));
  }

  function goToBack() {
    setError('');
    setStep((s) => Math.max(s - 1, 0));
  }

  function toPayload() {
    return {
      name: profile.name?.trim() || null,
      members: profile.members.map((m) => ({
        label: m.label.trim(),
        age: Number(m.age),
        gender: m.gender,
        allergies: [...new Set(m.allergies)],
      })),
      diet: profile.diet,
      region: profile.region,
      weekly_budget_inr: Number(profile.weekly_budget_inr),
    };
  }

  async function handleSave(event) {
    event.preventDefault();
    setError('');
    setMessage('');
    const problems = STEPS.flatMap((_, s) => problemsForStep(s));
    if (problems.length > 0) {
      setError(problems.join(' '));
      return;
    }
    if (saving) return;
    setSaving(true);
    try {
      if (demo) {
        // Demo mode: nothing is deployed, so just confirm the form works.
        setMessage('Saved locally (demo mode — the API is not deployed yet).');
        return;
      }
      const saved = savedProfileId
        ? await api.updateProfile(savedProfileId, toPayload())
        : await api.createProfile(toPayload());
      setProfile({ ...emptyProfile(), ...(saved.profile ?? saved) });
      setSavedProfileId(saved.profile_id ?? saved.id ?? savedProfileId);
      setSavedAt(saved.updated_at ?? saved.created_at ?? new Date().toISOString());
      setMessage('Profile saved. You are ready to create a meal plan.');
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 401
          ? 'Please log in before saving your profile.'
          : err.message
      );
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete() {
    if (!savedProfileId) return;
    setError('');
    setMessage('');
    try {
      if (demo) {
        setProfile(emptyProfile());
        setSavedProfileId(null);
        setSavedAt(null);
        setMessage('Profile deleted (demo mode).');
        return;
      }
      await api.deleteProfile(savedProfileId);
      setProfile(emptyProfile());
      setSavedProfileId(null);
      setSavedAt(null);
      setStep(0);
      setMessage('Profile deleted. Fill in the form to create a new one.');
    } catch (err) {
      setError(err.message);
    }
  }

  if (status === 'loading') {
    return (
      <section className="hero center"><p className="lede">Loading your profile…</p></section>
    );
  }

  const dietLabel = DIETS.find((d) => d.value === profile.diet)?.label ?? profile.diet;
  const regionLabel = REGIONS.find((r) => r.value === profile.region)?.label ?? profile.region;

  return (
    <section className="profile-page">
      <div className="hero">
        <h1>Family profile</h1>
        {savedProfileId && (
          <p className="form-notice" role="status">
            Saved profile{profile.name?.trim() ? `: ${profile.name.trim()}` : ''}
            {savedAt ? ` · last updated ${new Date(savedAt).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })}` : ''}
          </p>
        )}
        <p className="lede">
          Tell us about your family in three short steps. We use this to build your meal plan.
        </p>

        {demo && <p className="form-notice" role="status">Demo mode: the API is not deployed, so this page shows sample data and saving stays on this screen.</p>}
        {message && <p className="form-notice" role="status">{message}</p>}
        {error && <p className="form-error" role="alert">{error}</p>}

        <form onSubmit={handleSave} className="profile-form">
          <ol className="wizard-steps" aria-label="Profile steps">
            {STEPS.map((label, i) => (
              <li key={label} className={`wizard-step ${i === step ? 'on' : ''} ${i < step ? 'done' : ''}`}>
                <span className="wizard-num">{i + 1}</span> {label}
              </li>
            ))}
          </ol>

          {step === 0 && (
            <div className="wizard-pane">
              <label className="field">
                <span>Family name <span className="hint">(optional)</span></span>
                <input
                  type="text"
                  value={profile.name ?? ''}
                  onChange={(e) => update('name', e.target.value)}
                />
              </label>

              <h2>Members <span className="hint">({profile.members.length} of {MAX_MEMBERS} — click a bar to edit)</span></h2>
              {profile.members.map((member, i) => {
                const open = openMember === i;
                const allergyCount = member.allergies.length;
                const summary = [
                  member.label.trim() || 'Name not set',
                  member.age === '' ? 'age?' : `${member.age} yrs`,
                  allergyCount > 0 ? `${allergyCount} allergy${allergyCount > 1 ? 'ies' : ''}` : null,
                ].filter(Boolean).join(' · ');
                return (
                  <div className={`member-card accordion ${open ? 'open' : ''}`} key={i}>
                    <div className="member-bar">
                      <button type="button" className="member-toggle" aria-expanded={open}
                              onClick={() => setOpenMember(open ? -1 : i)}>
                        <span className="member-caret" aria-hidden="true">{open ? '▾' : '▸'}</span>
                        <strong>Member {i + 1}</strong>
                        <span className="member-summary">{summary}</span>
                      </button>
                      {profile.members.length > 1 && (
                        <button type="button" className="link-button danger"
                                onClick={() => removeMember(i)}>
                          Remove
                        </button>
                      )}
                    </div>
                    {open && (
                      <div className="member-body">
                        <div className="member-grid">
                          <label className="field">
                            Name or label
                            <input
                              type="text"
                              value={member.label}
                              onChange={(e) => updateMember(i, 'label', e.target.value)}
                            />
                          </label>
                          <label className="field">
                            Age
                            <input
                              type="number" min="0" max={MAX_AGE}
                              value={member.age}
                              onChange={(e) => updateMember(i, 'age', e.target.value)}
                            />
                          </label>
                          <label className="field">
                            Gender
                            <select value={member.gender}
                                    onChange={(e) => updateMember(i, 'gender', e.target.value)}>
                              {GENDERS.map((g) => <option key={g.value} value={g.value}>{g.label}</option>)}
                            </select>
                          </label>
                        </div>
                        <fieldset className="allergy-set">
                          <legend>Allergies</legend>
                          <div className="chips">
                            {ALLERGENS.map((a) => (
                              <label key={a.value}
                                     className={`chip ${member.allergies.includes(a.value) ? 'on' : ''}`}>
                                <input type="checkbox" checked={member.allergies.includes(a.value)}
                                       onChange={() => toggleAllergy(i, a.value)} />
                                {a.label}
                              </label>
                            ))}
                          </div>
                        </fieldset>
                      </div>
                    )}
                  </div>
                );
              })}
              {profile.members.length < MAX_MEMBERS && (
                <button type="button" className="button secondary" onClick={addMember}>
                  + Add another member
                </button>
              )}
            </div>
          )}

          {step === 1 && (
            <div className="wizard-pane">
              <h2>Diet <span className="hint">(one for the whole family)</span></h2>
              <div className="chips">
                {DIETS.map((d) => (
                  <label key={d.value} className={`chip ${profile.diet === d.value ? 'on' : ''}`}>
                    <input type="radio" name="diet" value={d.value} checked={profile.diet === d.value}
                           onChange={() => update('diet', d.value)} />
                    {d.label}
                  </label>
                ))}
              </div>

              <h2>Region <span className="hint">(one for the whole family)</span></h2>
              <div className="chips">
                {REGIONS.map((r) => (
                  <label key={r.value} className={`chip ${profile.region === r.value ? 'on' : ''}`}>
                    <input type="radio" name="region" value={r.value} checked={profile.region === r.value}
                           onChange={() => update('region', r.value)} />
                    {r.label}
                  </label>
                ))}
              </div>
            </div>
          )}

          {step === 2 && (
            <div className="wizard-pane">
              <label className="field">
                Weekly budget (rupees)
                <input
                  type="number" min="1" max={MAX_BUDGET_INR} step="any"
                  value={profile.weekly_budget_inr}
                  onChange={(e) => update('weekly_budget_inr', e.target.value)}
                />
              </label>

              <div className="wizard-review">
                <h2>Check it looks right</h2>
                <p><strong>Family:</strong> {profile.name?.trim() || 'Not set'}</p>
                <p><strong>Members:</strong> {profile.members.map((m) => `${m.label || 'Unnamed'} (${m.age})`).join(', ')}</p>
                <p><strong>Diet:</strong> {dietLabel} · <strong>Region:</strong> {regionLabel}</p>
                <p><strong>Allergies in the family:</strong> {
                  [...new Set(profile.members.flatMap((m) => m.allergies))].length > 0
                    ? labelForAllergies([...new Set(profile.members.flatMap((m) => m.allergies))])
                    : 'None'
                }</p>
              </div>
            </div>
          )}

          <div className="actions wizard-nav">
            {step > 0 && (
              <button className="button secondary" type="button" onClick={goToBack}>
                ← Back
              </button>
            )}
            {step < STEPS.length - 1 ? (
              <button className="button" type="button" onClick={goToNext}>
                Next →
              </button>
            ) : (
              <>
                <button className="button" type="submit" disabled={saving}>
                  {saving ? 'Saving…' : savedProfileId ? 'Save changes' : 'Save profile'}
                </button>
                {savedProfileId && (
                  <button className="button danger-outline" type="button" onClick={handleDelete}>
                    Delete profile
                  </button>
                )}
                <Link className="button secondary" to="/plan">Create a meal plan</Link>
              </>
            )}
          </div>
        </form>
      </div>
    </section>
  );
}
