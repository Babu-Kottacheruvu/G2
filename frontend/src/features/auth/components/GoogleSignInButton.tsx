import { useEffect, useRef, useState } from 'react';
import { env } from '@/lib/env';
import { authService } from '../api/authService';

interface GoogleCredentialResponse {
  credential?: string;
}

interface GoogleIdentityApi {
  accounts: {
    id: {
      initialize: (options: {
        client_id: string;
        nonce: string;
        callback: (response: GoogleCredentialResponse) => void;
      }) => void;
      renderButton: (
        element: HTMLElement,
        options: { theme: 'outline'; size: 'large'; width: number; text: 'continue_with' },
      ) => void;
    };
  };
}

declare global {
  interface Window {
    google?: GoogleIdentityApi;
  }
}

interface GoogleSignInButtonProps {
  onCredential: (credential: string, nonce: string) => Promise<void>;
  onError: (message: string) => void;
}

const SCRIPT_URL = 'https://accounts.google.com/gsi/client';

export function GoogleSignInButton({ onCredential, onError }: GoogleSignInButtonProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [scriptReady, setScriptReady] = useState(false);
  const [nonce, setNonce] = useState<string | null>(null);
  const clientId = env.VITE_GOOGLE_CLIENT_ID;

  useEffect(() => {
    if (!clientId) return undefined;
    let active = true;
    void authService
      .createGoogleChallenge()
      .then(({ nonce: value }) => {
        if (active) setNonce(value);
      })
      .catch(() => {
        if (active) onError('Google sign-in is temporarily unavailable. Please try again.');
      });
    return () => {
      active = false;
    };
  }, [clientId, onError]);

  useEffect(() => {
    if (!clientId) return undefined;
    const existing = document.querySelector<HTMLScriptElement>(`script[src="${SCRIPT_URL}"]`);
    const script = existing ?? document.createElement('script');
    const ready = () => {
      setScriptReady(Boolean(window.google?.accounts.id));
    };
    const failed = () => {
      onError('Google sign-in could not load. Check your connection and try again.');
    };
    if (window.google?.accounts.id) {
      ready();
    } else {
      script.addEventListener('load', ready);
      script.addEventListener('error', failed);
      if (!existing) {
        script.src = SCRIPT_URL;
        script.async = true;
        script.defer = true;
        document.head.appendChild(script);
      }
    }
    return () => {
      script.removeEventListener('load', ready);
      script.removeEventListener('error', failed);
    };
  }, [clientId, onError]);

  useEffect(() => {
    if (!clientId || !nonce || !scriptReady || !containerRef.current || !window.google) return;
    window.google.accounts.id.initialize({
      client_id: clientId,
      nonce,
      callback: (response) => {
        if (response.credential) {
          void onCredential(response.credential, nonce);
        } else onError('Google did not return an ID token. Please try again.');
      },
    });
    window.google.accounts.id.renderButton(containerRef.current, {
      theme: 'outline',
      size: 'large',
      width: Math.min(containerRef.current.clientWidth || 360, 400),
      text: 'continue_with',
    });
  }, [clientId, nonce, onCredential, onError, scriptReady]);

  if (!clientId) return null;
  return <div ref={containerRef} className="mt-4 flex min-h-11 justify-center" />;
}
