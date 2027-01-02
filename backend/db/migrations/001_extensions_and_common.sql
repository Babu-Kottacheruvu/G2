-- 001: Extensions, Supabase auth compatibility shims, and shared trigger helpers.
-- Safe to apply on hosted Supabase (auth schema/uid already exist) and local PostgreSQL 18.
BEGIN;

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS btree_gist;

-- Local / self-hosted compatibility: Supabase already provides auth.users and auth.uid().
CREATE SCHEMA IF NOT EXISTS auth;

-- Avoid CREATE TABLE against Supabase's managed auth schema, where the application
-- database role intentionally lacks CREATE privileges.
DO $$
BEGIN
    IF to_regclass('auth.users') IS NULL THEN
        EXECUTE $table$
            CREATE TABLE auth.users (
                id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
                email text UNIQUE,
                created_at timestamptz NOT NULL DEFAULT now()
            )
        $table$;
    END IF;
END
$$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_proc p
        JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = 'auth' AND p.proname = 'uid'
    ) THEN
        EXECUTE $fn$
            CREATE FUNCTION auth.uid() RETURNS uuid
            LANGUAGE sql STABLE
            AS $body$
                SELECT COALESCE(
                    NULLIF(current_setting('request.jwt.claim.sub', true), ''),
                    NULLIF((NULLIF(current_setting('request.jwt.claims', true), '')::jsonb ->> 'sub'), '')
                )::uuid;
            $body$;
        $fn$;
    END IF;
END
$$;

-- Shared updated_at trigger; attached to every table in this schema.
CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;

COMMIT;
