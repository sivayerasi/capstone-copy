import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext.jsx';

// Login page (Task 22, ADR-0009). A wrong password and a duplicate email get
// clear messages (AC-01). After signing in the user returns to where they
// wanted to go, or to the plan page.
export default function Login() {
  const { signIn, isRealAuthAvailable } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = location.state?.from ?? '/profile';
  const notice = location.state?.message;

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setError('');
    setBusy(true);
    try {
      const result = await signIn(email.trim(), password);
      if (result?.needsConfirmation) {
        navigate('/signup', { state: { confirmEmail: email.trim() } });
        return;
      }
      navigate(from, { replace: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="hero center">
      <h1>Log in</h1>
      {notice && <p className="form-notice">{notice}</p>}
      {!isRealAuthAvailable && (
        <p className="form-notice">
          Development mode: sign-in is a placeholder until the AWS stack is deployed.
        </p>
      )}
      <form onSubmit={handleSubmit} className="auth-form">
        <label>
          Email
          <input type="email" value={email} required autoComplete="email" autoFocus
                 onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label>
          Password
          <input type="password" value={password} required autoComplete="current-password"
                 onChange={(e) => setPassword(e.target.value)} />
        </label>
        {error && <p className="form-error" role="alert">{error}</p>}
        <button className="button" type="submit" disabled={busy}>
          {busy ? 'Logging in…' : 'Log in'}
        </button>
      </form>
      <p className="auth-alt">New here? <Link to="/signup">Sign up</Link></p>
    </section>
  );
}
