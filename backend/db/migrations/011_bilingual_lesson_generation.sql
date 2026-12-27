-- 011: Groq lesson generation, durable job tracking, review, and publication.
BEGIN;

ALTER TABLE public.roles
    ADD COLUMN can_review_ai_lessons boolean NOT NULL DEFAULT false;
UPDATE public.roles SET can_review_ai_lessons = true WHERE code IN ('teacher', 'admin');

CREATE TABLE public.approved_lesson_references (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    title text NOT NULL,
    source_type text NOT NULL
        CHECK (source_type IN ('book', 'government_doc', 'website', 'other')),
    authors text,
    url text,
    content text NOT NULL,
    pages jsonb NOT NULL DEFAULT '{}'::jsonb,
    language_code text CHECK (language_code IS NULL OR language_code IN ('en', 'te')),
    is_approved boolean NOT NULL DEFAULT false,
    created_by uuid NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    approved_by uuid REFERENCES public.profiles(id) ON DELETE SET NULL,
    approved_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_approved_reference_review
        CHECK ((is_approved AND approved_by IS NOT NULL AND approved_at IS NOT NULL)
            OR (NOT is_approved))
);
CREATE INDEX ix_lesson_reference_approved
    ON public.approved_lesson_references (is_approved, updated_at DESC);
CREATE TRIGGER trg_approved_lesson_references_updated_at
    BEFORE UPDATE ON public.approved_lesson_references
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.lesson_generation_jobs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    syllabus_version_id uuid NOT NULL
        REFERENCES public.official_syllabus_versions(id) ON DELETE RESTRICT,
    topic_id uuid NOT NULL
        REFERENCES public.published_syllabus_nodes(id) ON DELETE RESTRICT,
    teacher_persona_id uuid
        REFERENCES public.ai_teacher_personas(id) ON DELETE SET NULL,
    request_payload jsonb NOT NULL,
    status text NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'running', 'completed', 'failed')),
    generated_lesson_id uuid,
    error_code text,
    error_message text,
    model_name text,
    prompt_tokens integer NOT NULL DEFAULT 0 CHECK (prompt_tokens >= 0),
    completion_tokens integer NOT NULL DEFAULT 0 CHECK (completion_tokens >= 0),
    estimated_cost_usd double precision CHECK (
        estimated_cost_usd IS NULL OR estimated_cost_usd >= 0
    ),
    attempt_count integer NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
    cached boolean NOT NULL DEFAULT false,
    created_by uuid NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    started_at timestamptz,
    completed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_lesson_generation_job_status
    ON public.lesson_generation_jobs (status, created_at);
CREATE INDEX ix_lesson_generation_job_owner
    ON public.lesson_generation_jobs (created_by, created_at DESC);
CREATE TRIGGER trg_lesson_generation_jobs_updated_at
    BEFORE UPDATE ON public.lesson_generation_jobs
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.generated_lessons (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    syllabus_version_id uuid NOT NULL
        REFERENCES public.official_syllabus_versions(id) ON DELETE RESTRICT,
    topic_id uuid NOT NULL
        REFERENCES public.published_syllabus_nodes(id) ON DELETE RESTRICT,
    subject_id uuid NOT NULL
        REFERENCES public.published_syllabus_nodes(id) ON DELETE RESTRICT,
    teacher_persona_id uuid
        REFERENCES public.ai_teacher_personas(id) ON DELETE SET NULL,
    generation_job_id uuid
        REFERENCES public.lesson_generation_jobs(id) ON DELETE SET NULL,
    version_number integer NOT NULL CHECK (version_number > 0),
    content jsonb NOT NULL,
    traceability jsonb NOT NULL DEFAULT '{}'::jsonb,
    source_catalog jsonb NOT NULL DEFAULT '[]'::jsonb,
    status text NOT NULL DEFAULT 'pending_review'
        CHECK (status IN ('pending_review', 'approved', 'published', 'rejected', 'archived')),
    is_current boolean NOT NULL DEFAULT false,
    generation_fingerprint char(64) NOT NULL,
    prompt_version text NOT NULL,
    model_name text NOT NULL,
    prompt_tokens integer NOT NULL DEFAULT 0 CHECK (prompt_tokens >= 0),
    completion_tokens integer NOT NULL DEFAULT 0 CHECK (completion_tokens >= 0),
    estimated_cost_usd double precision CHECK (
        estimated_cost_usd IS NULL OR estimated_cost_usd >= 0
    ),
    review_note text,
    created_by uuid NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    approved_by uuid REFERENCES public.profiles(id) ON DELETE SET NULL,
    approved_at timestamptz,
    published_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_generated_lesson_version
        UNIQUE (syllabus_version_id, topic_id, version_number),
    CONSTRAINT ck_generated_lesson_approval
        CHECK (status NOT IN ('approved', 'published', 'archived')
            OR (approved_by IS NOT NULL AND approved_at IS NOT NULL)),
    CONSTRAINT ck_generated_lesson_publication
        CHECK (status <> 'published' OR published_at IS NOT NULL)
);
ALTER TABLE public.lesson_generation_jobs
    ADD CONSTRAINT fk_lesson_generation_job_result
    FOREIGN KEY (generated_lesson_id) REFERENCES public.generated_lessons(id) ON DELETE SET NULL;
CREATE UNIQUE INDEX ux_generated_lesson_current
    ON public.generated_lessons (syllabus_version_id, topic_id)
    WHERE is_current;
CREATE INDEX ix_generated_lesson_review
    ON public.generated_lessons (status, updated_at DESC);
CREATE INDEX ix_generated_lesson_fingerprint
    ON public.generated_lessons (generation_fingerprint);
CREATE TRIGGER trg_generated_lessons_updated_at
    BEFORE UPDATE ON public.generated_lessons
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

ALTER TABLE public.approved_lesson_references ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.lesson_generation_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.generated_lessons ENABLE ROW LEVEL SECURITY;

CREATE POLICY approved_lesson_references_admin
    ON public.approved_lesson_references FOR ALL TO authenticated
    USING (public.can_manage_syllabus())
    WITH CHECK (public.can_manage_syllabus());
CREATE POLICY lesson_generation_jobs_admin
    ON public.lesson_generation_jobs FOR ALL TO authenticated
    USING (public.can_manage_syllabus())
    WITH CHECK (public.can_manage_syllabus());
CREATE POLICY generated_lessons_admin
    ON public.generated_lessons FOR ALL TO authenticated
    USING (public.can_manage_syllabus())
    WITH CHECK (public.can_manage_syllabus());
CREATE POLICY generated_lessons_student_read
    ON public.generated_lessons FOR SELECT TO authenticated
    USING (status = 'published' AND is_current);

REVOKE ALL ON TABLE public.approved_lesson_references,
    public.lesson_generation_jobs, public.generated_lessons
    FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.approved_lesson_references,
    public.lesson_generation_jobs, public.generated_lessons TO service_role;

COMMIT;
