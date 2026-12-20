import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext.jsx';

// Pages that need a signed-in user (profile, plan, saved plans) go through
// here. Unauthenticated visitors are sent to login, remembering where they
// wanted to go. Task 22 fills the login page in.
export default function ProtectedRoute({ children }) {
  const { isSignedIn } = useAuth();
  const location = useLocation();

  if (!isSignedIn) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }
  return children;
}
