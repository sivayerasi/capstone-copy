import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext.jsx';
import BackgroundVideo from './BackgroundVideo.jsx';

// Shared layout for every page (Task 21): header with navigation, page
// content, and the medical disclaimer in the footer of every page (FR-WEB-09).
// The background video plays only on the public pages (home, sign-up, login);
// once the user is signed in, the app pages get a calm plain background.
export default function Layout() {
  const { user, isSignedIn, signOut } = useAuth();
  const { pathname } = useLocation();
  const showVideo = pathname === '/' || pathname === '/login' || pathname === '/signup';
  const hideNav = showVideo;

  return (
    <div className={`app ${showVideo ? 'with-video' : 'no-video'}`}>
      {showVideo && <BackgroundVideo />}
      <header className="app-header">
        <NavLink to="/" className="app-title">
          <img className="app-logo" src="/logo.svg" alt="Project Nutrition" />
        </NavLink>
        {!hideNav && (
          <nav className="app-nav" aria-label="Main navigation">
            <NavLink to="/profile">Profile</NavLink>
            <NavLink to="/plan">Plan</NavLink>
            <NavLink to="/saved">Saved</NavLink>
            {isSignedIn ? (
              <button type="button" className="link-button" onClick={signOut}>
                Log out
              </button>
            ) : (
              <NavLink to="/login">Log in</NavLink>
            )}
          </nav>
        )}
      </header>

      <main className="container">
        <Outlet />
      </main>

      <footer className="app-footer">
        <p className="disclaimer">
          General meal suggestions only. This is not medical advice. If you have a health
          condition or allergies, ask a doctor or dietitian before making changes.
        </p>
      </footer>
    </div>
  );
}
