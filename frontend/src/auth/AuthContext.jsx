import { createContext, useContext, useEffect, useMemo, useState } from 'react';
import * as store from './authStore.js';

// Auth state shared app-wide. Pages call useAuth() for the user and the
// sign-in helpers; the API client reads the token through getToken().
const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => store.initAuth());

  useEffect(() => {
    const unsubscribe = store.subscribe(setUser);
    store.restoreSession(); // refresh the Cognito token on load
    return unsubscribe;
  }, []);

  const value = useMemo(
    () => ({
      user,
      isSignedIn: user !== null,
      isRealAuthAvailable: store.isRealAuthAvailable,
      signIn: store.signIn,
      signUp: store.signUp,
      confirmSignUp: store.confirmSignUp,
      resendCode: store.resendCode,
      signOut: store.signOut,
    }),
    [user]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used inside <AuthProvider>');
  return context;
}
