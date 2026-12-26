-- 002: Core identity (Supabase Auth -> profiles), roles, notifications.
BEGIN;

CREATE TABLE public.roles (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    code text NOT NULL UNIQUE CHECK (code IN ('student', 'teacher', 'admin')),
    name text NOT NULL,
    description text,
    can_approve_content boolean NOT NULL DEFAULT false,
    can_publish_content boolean NOT NULL DEFAULT false,
    can_manage_users boolean NOT NULL DEFAULT false,
    can_manage_syllabus boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TRIGGER trg_roles_updated_at
    BEFORE UPDATE ON public.roles
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Reference data (not demo data): required for role resolution.
INSERT INTO public.roles (
    id, code, name, description,
    can_approve_content, can_publish_content, can_manage_users, can_manage_syllabus
) VALUES
    ('11111111-1111-4111-8111-111111111111', 'student', 'Student',
     'Learner with access to published content and own progress', false, false, false, false),
    ('11111111-1111-4111-8111-111111111112', 'teacher', 'Teacher',
     'Assigned faculty who can author drafts within authorized subjects', false, false, false, false),
    ('11111111-1111-4111-8111-111111111113', 'admin', 'Administrator',
     'Full syllabus, approval, publishing, assignment and user management', true, true, true, true)
ON CONFLICT (code) DO NOTHING;

CREATE TABLE public.profiles (
    id uuid PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    role_id uuid NOT NULL REFERENCES public.roles(id),
    email text NOT NULL UNIQUE,
    full_name text,
    phone text,
    preferred_language text NOT NULL DEFAULT 'en' CHECK (preferred_language IN ('en', 'te')),
    avatar_url text,
    is_active boolean NOT NULL DEFAULT true,
    deleted_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX ix_profiles_role_id ON public.profiles (role_id);
CREATE INDEX ix_profiles_active ON public.profiles (is_active, created_at DESC) WHERE deleted_at IS NULL;
CREATE INDEX ix_profiles_email_lower ON public.profiles (lower(email));

CREATE TRIGGER trg_profiles_updated_at
    BEFORE UPDATE ON public.profiles
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Supabase Auth hook: create a profile automatically when a new auth.users row is inserted.
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_student_role_id uuid;
BEGIN
    SELECT id INTO v_student_role_id FROM public.roles WHERE code = 'student';
    INSERT INTO public.profiles (id, role_id, email, full_name)
    VALUES (
        NEW.id,
        v_student_role_id,
        COALESCE(NEW.email, ''),
        NULLIF(NEW.raw_user_meta_data ->> 'full_name', '')
    )
    ON CONFLICT (id) DO NOTHING;
    RETURN NEW;
END;
$$;

-- The trigger only attaches when auth.users has the Supabase raw_user_meta_data column.
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'auth' AND table_name = 'users' AND column_name = 'raw_user_meta_data'
    ) AND NOT EXISTS (
        SELECT 1 FROM pg_trigger WHERE tgname = 'on_auth_user_created'
    ) THEN
        EXECUTE 'CREATE TRIGGER on_auth_user_created AFTER INSERT ON auth.users '
                'FOR EACH ROW EXECUTE FUNCTION public.handle_new_user()';
    END IF;
END
$$;

CREATE TABLE public.notifications (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    recipient_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    title text NOT NULL,
    body text NOT NULL,
    category text NOT NULL DEFAULT 'system'
        CHECK (category IN ('system', 'syllabus', 'class', 'quiz', 'exam', 'revision', 'current_affairs', 'approval')),
    severity text NOT NULL DEFAULT 'info' CHECK (severity IN ('info', 'success', 'warning', 'critical')),
    is_read boolean NOT NULL DEFAULT false,
    read_at timestamptz,
    scheduled_for timestamptz,
    expires_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (expires_at IS NULL OR expires_at > created_at)
);

CREATE INDEX ix_notifications_recipient ON public.notifications (recipient_id, created_at DESC);
CREATE INDEX ix_notifications_unread ON public.notifications (recipient_id) WHERE NOT is_read;

CREATE TRIGGER trg_notifications_updated_at
    BEFORE UPDATE ON public.notifications
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

COMMIT;
