import { createContext, useContext } from 'react';

export interface AuthContextValue {
  isConfigured: boolean;
  isReady: boolean;
  authError: string | null;
}

export const AuthContext = createContext<AuthContextValue>({
  isConfigured: false,
  isReady: false,
  authError: null,
});

export function useAuthContext(): AuthContextValue {
  return useContext(AuthContext);
}
