import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import type { CognitoUserSession } from 'amazon-cognito-identity-js';
import { getCurrentSession, signOut as cognitoSignOut } from '../services/CognitoAuth';
import { setToken } from '../services/tokenHolder';
import { onUnauthorized } from '../services/authEvents';

interface IAuthUser {
  email: string;
  isAdmin: boolean;
}

interface IAuthContext {
  user: IAuthUser | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  applySession: (session: CognitoUserSession) => void;
  logout: () => void;
}

const AuthContext = createContext<IAuthContext | undefined>(undefined);

function userFromSession(session: CognitoUserSession): IAuthUser {
  const payload = session.getIdToken().decodePayload();
  const groups: string[] = payload['cognito:groups'] || [];
  return {
    email: payload['email'] || '',
    isAdmin: groups.includes('Admins'),
  };
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<IAuthUser | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const applySession = (session: CognitoUserSession) => {
    setToken(session.getIdToken().getJwtToken());
    setUser(userFromSession(session));
  };

  const logout = () => {
    cognitoSignOut();
    setToken(null);
    setUser(null);
  };

  useEffect(() => {
    let settled = false;
    const finish = () => {
      if (settled) return;
      settled = true;
      setIsLoading(false);
    };

    // A session tied to a Cognito user that no longer exists (e.g. a
    // recreated test account) can leave the SDK retrying a token refresh
    // for several seconds, or fail in a way that never calls back -- either
    // way the app must not sit on a blank screen waiting. This timeout
    // guarantees isLoading resolves, and clears the stale tokens so the
    // next load doesn't hit the same bad session again.
    const timeout = setTimeout(() => {
      if (settled) return;
      logout();
      finish();
    }, 6000);

    getCurrentSession()
      .then((session) => {
        if (session?.isValid()) {
          applySession(session);
        } else {
          logout();
        }
      })
      .catch(() => logout())
      .finally(() => {
        clearTimeout(timeout);
        finish();
      });

    return () => clearTimeout(timeout);
  }, []);

  useEffect(() => onUnauthorized(logout), []);

  return (
    <AuthContext.Provider value={{ user, isAuthenticated: !!user, isLoading, applySession, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): IAuthContext {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within an AuthProvider');
  return ctx;
}
