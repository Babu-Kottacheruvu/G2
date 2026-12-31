-- 018: Replace Supabase Auth identity ownership with application-managed accounts.
BEGIN;

-- Existing profile records and their UUIDs remain unchanged; only the Supabase Auth FK
-- and signup trigger are removed. Supabase PostgreSQL/Storage may still be used.
ALTER TABLE public.profiles DROP CONSTRAINT IF EXISTS profiles_id_fkey;
DO $$
BEGIN
    IF to_regclass('auth.users') IS NOT NULL THEN
        DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
    END IF;
END
$$;
DROP FUNCTION IF EXISTS public.handle_new_user();

CREATE TABLE public.auth_accounts (
    identity_id text PRIMARY KEY,
    email text NOT NULL UNIQUE,
    password_hash text,
    email_verified boolean NOT NULL DEFAULT false,
    google_subject text UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_auth_accounts_email ON public.auth_accounts (lower(email));

CREATE TABLE public.auth_action_tokens (
    token_digest char(64) PRIMARY KEY,
    identity_id text NOT NULL,
    purpose text NOT NULL CHECK (purpose IN ('verify', 'reset')),
    expires_at timestamptz NOT NULL,
    consumed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_auth_action_tokens_identity
    ON public.auth_action_tokens (identity_id, purpose, created_at DESC);

CREATE TABLE public.auth_sessions (
    session_id varchar(36) PRIMARY KEY,
    identity_id text NOT NULL,
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_auth_sessions_identity
    ON public.auth_sessions (identity_id, expires_at DESC);

CREATE TABLE public.auth_login_challenges (
    nonce_digest char(64) PRIMARY KEY,
    expires_at timestamptz NOT NULL,
    consumed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_auth_login_challenges_expires
    ON public.auth_login_challenges (expires_at);

ALTER TABLE public.auth_accounts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.auth_action_tokens ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.auth_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.auth_login_challenges ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.auth_accounts, public.auth_action_tokens, public.auth_sessions,
    public.auth_login_challenges FROM anon, authenticated;
GRANT ALL ON public.auth_accounts, public.auth_action_tokens, public.auth_sessions,
    public.auth_login_challenges TO service_role;

COMMIT;
