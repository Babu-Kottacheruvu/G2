-- 013: Reviewed, versioned question bank and server-owned assessment attempts.
BEGIN;

CREATE TABLE public.assessment_definitions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    syllabus_version_id uuid NOT NULL
        REFERENCES public.official_syllabus_versions(id) ON DELETE RESTRICT,
    kind text NOT NULL CHECK (kind IN (
        'topic', 'unit', 'subject', 'cumulative', 'screening', 'mains_paper_i', 'mains_paper_ii'
    )),
    title text NOT NULL,
    title_te text NOT NULL,
    stage_node_id uuid REFERENCES public.published_syllabus_nodes(id) ON DELETE RESTRICT,
    paper_node_id uuid REFERENCES public.published_syllabus_nodes(id) ON DELETE RESTRICT,
    subject_node_id uuid REFERENCES public.published_syllabus_nodes(id) ON DELETE RESTRICT,
    unit_node_id uuid REFERENCES public.published_syllabus_nodes(id) ON DELETE RESTRICT,
    topic_node_id uuid REFERENCES public.published_syllabus_nodes(id) ON DELETE RESTRICT,
    question_count integer NOT NULL CHECK (question_count >= 0),
    question_bands jsonb NOT NULL DEFAULT '[]'::jsonb,
    duration_minutes integer NOT NULL CHECK (duration_minutes > 0),
    marks_per_question numeric(7, 3) NOT NULL CHECK (marks_per_question > 0),
    negative_marking_numerator integer NOT NULL CHECK (negative_marking_numerator >= 0),
    negative_marking_denominator integer NOT NULL CHECK (negative_marking_denominator > 0),
    difficulty_distribution jsonb NOT NULL DEFAULT '{"easy":30,"medium":50,"hard":20}'::jsonb,
    question_types jsonb NOT NULL DEFAULT '["single_choice"]'::jsonb,
    max_attempts integer NOT NULL DEFAULT 0 CHECK (max_attempts >= 0),
    status text NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'published', 'archived')),
    created_by uuid NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    published_by uuid REFERENCES public.profiles(id) ON DELETE SET NULL,
    published_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (negative_marking_numerator <= negative_marking_denominator),
    CHECK (status <> 'published' OR published_at IS NOT NULL),
    CHECK ((kind = 'cumulative' AND question_count = 0 AND jsonb_array_length(question_bands) > 0)
        OR (kind <> 'cumulative' AND question_count > 0))
);
CREATE INDEX ix_assessment_definitions_published
    ON public.assessment_definitions (syllabus_version_id, kind, status, updated_at DESC);
CREATE TRIGGER trg_assessment_definitions_updated_at
    BEFORE UPDATE ON public.assessment_definitions
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.assessment_question_versions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    stable_id uuid NOT NULL,
    version_number integer NOT NULL CHECK (version_number > 0),
    prior_version_id uuid REFERENCES public.assessment_question_versions(id) ON DELETE SET NULL,
    syllabus_version_id uuid NOT NULL
        REFERENCES public.official_syllabus_versions(id) ON DELETE RESTRICT,
    stage_node_id uuid REFERENCES public.published_syllabus_nodes(id) ON DELETE RESTRICT,
    paper_node_id uuid REFERENCES public.published_syllabus_nodes(id) ON DELETE RESTRICT,
    subject_node_id uuid NOT NULL REFERENCES public.published_syllabus_nodes(id) ON DELETE RESTRICT,
    unit_node_id uuid NOT NULL REFERENCES public.published_syllabus_nodes(id) ON DELETE RESTRICT,
    topic_node_id uuid NOT NULL REFERENCES public.published_syllabus_nodes(id) ON DELETE RESTRICT,
    question_type text NOT NULL CHECK (question_type IN (
        'single_choice', 'match_the_following', 'statement_based',
        'assertion_reason', 'chronology', 'data_calculation'
    )),
    difficulty text NOT NULL CHECK (difficulty IN ('easy', 'medium', 'hard')),
    content jsonb NOT NULL,
    answer_key jsonb NOT NULL,
    explanations jsonb NOT NULL,
    source jsonb NOT NULL,
    is_ai_generated boolean NOT NULL DEFAULT false,
    verification_status text NOT NULL DEFAULT 'draft'
        CHECK (verification_status IN ('draft', 'pending_review', 'verified', 'rejected')),
    reviewer_note text,
    created_by uuid NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    reviewed_by uuid REFERENCES public.profiles(id) ON DELETE SET NULL,
    reviewed_at timestamptz,
    is_current boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (stable_id, version_number),
    CHECK ((verification_status = 'verified' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)
        OR verification_status <> 'verified')
);
CREATE UNIQUE INDEX ux_assessment_question_current
    ON public.assessment_question_versions (stable_id) WHERE is_current;
CREATE INDEX ix_assessment_question_pool
    ON public.assessment_question_versions
       (syllabus_version_id, topic_node_id, verification_status)
    WHERE is_current;

CREATE TABLE public.assessment_attempts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    assessment_id uuid NOT NULL
        REFERENCES public.assessment_definitions(id) ON DELETE RESTRICT,
    profile_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    idempotency_key text NOT NULL,
    submission_key text,
    attempt_number integer NOT NULL CHECK (attempt_number > 0),
    syllabus_version_id uuid NOT NULL
        REFERENCES public.official_syllabus_versions(id) ON DELETE RESTRICT,
    definition_snapshot jsonb NOT NULL,
    started_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    submitted_at timestamptz,
    time_spent_seconds integer NOT NULL DEFAULT 0 CHECK (time_spent_seconds >= 0),
    status text NOT NULL DEFAULT 'in_progress'
        CHECK (status IN ('in_progress', 'submitted', 'expired')),
    score numeric(10, 4),
    maximum_score numeric(10, 4) NOT NULL CHECK (maximum_score > 0),
    correct_count integer,
    incorrect_count integer,
    unanswered_count integer,
    negative_marks numeric(10, 4),
    result_snapshot jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (profile_id, idempotency_key),
    UNIQUE (profile_id, submission_key),
    CHECK (expires_at > started_at),
    CHECK (submitted_at IS NULL OR submitted_at >= started_at)
);
CREATE INDEX ix_assessment_attempt_history
    ON public.assessment_attempts (profile_id, created_at DESC);
CREATE INDEX ix_assessment_attempt_definition
    ON public.assessment_attempts (assessment_id, profile_id, attempt_number);

CREATE TABLE public.assessment_attempt_items (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    attempt_id uuid NOT NULL
        REFERENCES public.assessment_attempts(id) ON DELETE CASCADE,
    question_version_id uuid NOT NULL
        REFERENCES public.assessment_question_versions(id) ON DELETE RESTRICT,
    stable_question_id uuid NOT NULL,
    position integer NOT NULL CHECK (position > 0),
    question_snapshot jsonb NOT NULL,
    selected_option_id text CHECK (
        selected_option_id IS NULL OR selected_option_id IN ('A', 'B', 'C', 'D')
    ),
    is_marked_for_review boolean NOT NULL DEFAULT false,
    answered_at timestamptz,
    UNIQUE (attempt_id, position),
    UNIQUE (attempt_id, stable_question_id)
);
CREATE INDEX ix_assessment_attempt_items_attempt
    ON public.assessment_attempt_items (attempt_id, position);

ALTER TABLE public.assessment_definitions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.assessment_question_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.assessment_attempts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.assessment_attempt_items ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.assessment_definitions,
    public.assessment_question_versions, public.assessment_attempts,
    public.assessment_attempt_items FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.assessment_definitions,
    public.assessment_question_versions, public.assessment_attempts,
    public.assessment_attempt_items TO service_role;

COMMIT;
