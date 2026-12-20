import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext.jsx';

// Sign-up page (Task 22, ADR-0009). Step 1: email and password. Step 2: the
// code Cognito emailed, which confirms the address (FR-ACC-01). A user who
// tries to log in before confirming lands here at step 2 directly.
export default function Signup() {
  const { signUp, confirmSignUp, resendCode } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const confirmEmail = location.state?.confirmEmail;

  const [step, setStep] = useState(confirmEmail ? 'confirm' : 'form'); // form | confirm
  const [email, setEmail] = useState(confirmEmail ?? '');
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function handleSignUp(event) {
    event.preventDefault();
    setError('');
    setBusy(true);
    try {
      await signUp(email.trim(), password);
      setStep('confirm');
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleConfirm(event) {
    event.preventDefault();
    setError('');
    setBusy(true);
    try {
      await confirmSignUp(email.trim(), code.trim());
      navigate('/login', { state: { message: 'Email verified. Please log in.' } });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleResend() {
    setError('');
    try {
      await resendCode(email.trim());
      setError('A new code is on its way. Check your email.');
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <section className="hero center">
      {step === 'form' ? (
        <>
          <h1>Sign up</h1>
          <p className="lede">Create your account with an email and a password.</p>
          <form onSubmit={handleSignUp} className="auth-form">
            <label>
              Email
              <input type="email" value={email} required autoComplete="email"
                     onChange={(e) => setEmail(e.target.value)} />
            </label>
            <label>
              Password
              <input type="password" value={password} required autoComplete="new-password"
                     onChange={(e) => setPassword(e.target.value)} />
              <small>At least 10 characters, with an upper case letter, a lower case letter and a number.</small>
            </label>
            {error && <p className="form-error" role="alert">{error}</p>}
            <button className="button" type="submit" disabled={busy}>
              {busy ? 'Signing up…' : 'Sign up'}
            </button>
          </form>
          <p className="auth-alt">Already have an account? <Link to="/login">Log in</Link></p>
        </>
      ) : (
        <>
          <h1>Check your email</h1>
          <p className="lede">
            We sent a code to <strong>{email}</strong>. Type it here to verify your address.
          </p>
          <form onSubmit={handleConfirm} className="auth-form">
            <label>
              Confirmation code
              <input type="text" value={code} required inputMode="numeric" autoFocus
                     onChange={(e) => setCode(e.target.value)} />
            </label>
            {error && <p className="form-error" role="alert">{error}</p>}
            <button className="button" type="submit" disabled={busy}>
              {busy ? 'Verifying…' : 'Verify email'}
            </button>
            <button className="button secondary" type="button" onClick={handleResend}>
              Send the code again
            </button>
          </form>
        </>
      )}
    </section>
  );
}
