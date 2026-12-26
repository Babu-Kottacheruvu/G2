-- 003: Versioned syllabus hierarchy, plus notification <-> syllabus_version many-to-many.
BEGIN;

CREATE TABLE public.syllabus_versions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    code text NOT NULL UNIQUE,
    title text NOT NULL,
    exam_year integer,
    effective_from date,
    effective_to date,
    status text NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'pending_approval', 'approved', 'archived')),
    approved_by uuid REFERENCES public.profiles(id),
    approved_at timestamptz,
    published_at timestamptz,
    is_current boolean NOT NULL DEFAULT false,
    notes text,
    created_by uuid REFERENCES public.profiles(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (effective_to IS NULL OR effective_from IS NULL OR effective_to >= effective_from),
    CHECK (status <> 'approved' OR (approved_at IS NOT NULL AND approved_by IS NOT NULL))
);

CREATE UNIQUE INDEX ux_syllabus_versions_current
    ON public.syllabus_versions (is_current) WHERE is_current;
CREATE INDEX ix_syllabus_versions_status_effective
    ON public.syllabus_versions (status, effective_from DESC NULLS LAST);

CREATE TRIGGER trg_syllabus_versions_updated_at
    BEFORE UPDATE ON public.syllabus_versions
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- One notification can announce multiple syllabus versions; each version can be in many notifications.
CREATE TABLE public.notification_syllabus_versions (
    notification_id uuid NOT NULL REFERENCES public.notifications(id) ON DELETE CASCADE,
    syllabus_version_id uuid NOT NULL REFERENCES public.syllabus_versions(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (notification_id, syllabus_version_id)
);

CREATE INDEX ix_nsv_version ON public.notification_syllabus_versions (syllabus_version_id);

CREATE TRIGGER trg_nsv_updated_at
    BEFORE UPDATE ON public.notification_syllabus_versions
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.subjects (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    syllabus_version_id uuid NOT NULL REFERENCES public.syllabus_versions(id) ON DELETE RESTRICT,
    code text NOT NULL,
    name text NOT NULL,
    name_te text,
    description text,
    paper_code text,
    subject_group text NOT NULL DEFAULT 'both'
        CHECK (subject_group IN ('prelims', 'mains', 'both')),
    display_order integer NOT NULL DEFAULT 0,
    is_active boolean NOT NULL DEFAULT true,
    deleted_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (syllabus_version_id, code),
    UNIQUE (syllabus_version_id, id)
);

CREATE INDEX ix_subjects_version ON public.subjects (syllabus_version_id, display_order)
    WHERE deleted_at IS NULL;
CREATE INDEX ix_subjects_code ON public.subjects (code);

CREATE TRIGGER trg_subjects_updated_at
    BEFORE UPDATE ON public.subjects
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.syllabus_units (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    subject_id uuid NOT NULL REFERENCES public.subjects(id) ON DELETE CASCADE,
    syllabus_version_id uuid NOT NULL REFERENCES public.syllabus_versions(id) ON DELETE RESTRICT,
    unit_number integer NOT NULL CHECK (unit_number > 0),
    code text NOT NULL,
    title text NOT NULL,
    title_te text,
    description text,
    weightage_percent numeric(5, 2) CHECK (weightage_percent BETWEEN 0 AND 100),
    display_order integer NOT NULL DEFAULT 0,
    deleted_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (subject_id, unit_number),
    UNIQUE (subject_id, code),
    UNIQUE (subject_id, id),
    UNIQUE (syllabus_version_id, id),
    CONSTRAINT fk_units_subject_version
        FOREIGN KEY (syllabus_version_id, subject_id)
        REFERENCES public.subjects (syllabus_version_id, id)
        ON DELETE CASCADE
);

CREATE INDEX ix_units_subject ON public.syllabus_units (subject_id, display_order)
    WHERE deleted_at IS NULL;

CREATE TRIGGER trg_units_updated_at
    BEFORE UPDATE ON public.syllabus_units
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.syllabus_topics (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    unit_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    syllabus_version_id uuid NOT NULL,
    topic_number integer NOT NULL CHECK (topic_number > 0),
    code text NOT NULL,
    title text NOT NULL,
    title_te text,
    description text,
    difficulty text NOT NULL DEFAULT 'medium'
        CHECK (difficulty IN ('easy', 'medium', 'hard')),
    weightage_percent numeric(5, 2) CHECK (weightage_percent BETWEEN 0 AND 100),
    estimated_hours numeric(5, 2) CHECK (estimated_hours >= 0),
    is_high_yield boolean NOT NULL DEFAULT false,
    deleted_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (unit_id, topic_number),
    UNIQUE (unit_id, code),
    UNIQUE (subject_id, id),
    CONSTRAINT fk_topics_unit_version
        FOREIGN KEY (syllabus_version_id, unit_id)
        REFERENCES public.syllabus_units (syllabus_version_id, id)
        ON DELETE CASCADE,
    CONSTRAINT fk_topics_unit_subject
        FOREIGN KEY (subject_id, unit_id)
        REFERENCES public.syllabus_units (subject_id, id)
        ON DELETE CASCADE
);

CREATE INDEX ix_topics_unit ON public.syllabus_topics (unit_id, topic_number)
    WHERE deleted_at IS NULL;
CREATE INDEX ix_topics_subject ON public.syllabus_topics (subject_id)
    WHERE deleted_at IS NULL;
CREATE INDEX ix_topics_version ON public.syllabus_topics (syllabus_version_id)
    WHERE deleted_at IS NULL;

CREATE TRIGGER trg_topics_updated_at
    BEFORE UPDATE ON public.syllabus_topics
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Business rule: every topic must belong to an approved syllabus version.
CREATE OR REPLACE FUNCTION public.require_approved_syllabus_version()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_status text;
BEGIN
    SELECT status INTO v_status FROM public.syllabus_versions WHERE id = NEW.syllabus_version_id;
    IF v_status IS DISTINCT FROM 'approved' THEN
        RAISE EXCEPTION 'Syllabus version % is not approved; topics require an approved version',
            NEW.syllabus_version_id USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_topics_require_approved_version
    BEFORE INSERT OR UPDATE OF syllabus_version_id ON public.syllabus_topics
    FOR EACH ROW EXECUTE FUNCTION public.require_approved_syllabus_version();

COMMIT;
