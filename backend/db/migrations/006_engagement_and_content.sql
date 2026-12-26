-- 006: Revision scheduler, bookmarks, current affairs, approvals and audit trail.
BEGIN;

CREATE TABLE public.revision_tasks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    syllabus_topic_id uuid NOT NULL REFERENCES public.syllabus_topics(id) ON DELETE CASCADE,
    lesson_id uuid REFERENCES public.lessons(id) ON DELETE SET NULL,
    quiz_id uuid REFERENCES public.quizzes(id) ON DELETE SET NULL,
    task_type text NOT NULL DEFAULT 'revise'
        CHECK (task_type IN ('read', 'practice', 'revise', 'mock', 'flashcard')),
    priority text NOT NULL DEFAULT 'medium' CHECK (priority IN ('low', 'medium', 'high')),
    due_at timestamptz NOT NULL,
    interval_days integer NOT NULL DEFAULT 1 CHECK (interval_days >= 0),
    ease_factor numeric(4, 2) NOT NULL DEFAULT 2.5 CHECK (ease_factor >= 1.3),
    repetitions integer NOT NULL DEFAULT 0 CHECK (repetitions >= 0),
    status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'in_progress', 'completed', 'skipped')),
    completed_at timestamptz,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX ix_revision_tasks_due ON public.revision_tasks (profile_id, status, due_at);
CREATE INDEX ix_revision_tasks_topic ON public.revision_tasks (syllabus_topic_id);

CREATE TRIGGER trg_revision_tasks_updated_at
    BEFORE UPDATE ON public.revision_tasks
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.bookmarks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    entity_type text NOT NULL
        CHECK (entity_type IN ('lesson', 'question', 'topic', 'current_affair', 'notification')),
    entity_id uuid NOT NULL,
    note text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (profile_id, entity_type, entity_id)
);

CREATE INDEX ix_bookmarks_entity ON public.bookmarks (entity_type, entity_id);

CREATE TRIGGER trg_bookmarks_updated_at
    BEFORE UPDATE ON public.bookmarks
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.current_affairs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    title text NOT NULL,
    title_te text,
    summary text NOT NULL,
    summary_te text,
    content text,
    content_te text,
    category text NOT NULL DEFAULT 'other'
        CHECK (category IN ('national', 'international', 'andhra_pradesh', 'state', 'economy',
                           'science_tech', 'sports', 'appointments', 'awards', 'other')),
    relevant_exam text NOT NULL DEFAULT 'both' CHECK (relevant_exam IN ('prelims', 'mains', 'both')),
    language text NOT NULL DEFAULT 'both' CHECK (language IN ('en', 'te', 'both')),
    source_name text,
    source_url text,
    published_on date NOT NULL,
    tags text[] NOT NULL DEFAULT '{}',
    status text NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'pending_review', 'approved', 'published', 'archived')),
    approved_by uuid REFERENCES public.profiles(id),
    approved_at timestamptz,
    published_at timestamptz,
    created_by uuid REFERENCES public.profiles(id),
    deleted_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX ix_current_affairs_feed ON public.current_affairs (published_on DESC, category)
    WHERE status = 'published' AND deleted_at IS NULL;
CREATE INDEX ix_current_affairs_tags ON public.current_affairs USING gin (tags);

CREATE TRIGGER trg_current_affairs_updated_at
    BEFORE UPDATE ON public.current_affairs
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.content_reviews (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    entity_type text NOT NULL
        CHECK (entity_type IN ('syllabus_version', 'lesson', 'quiz', 'question', 'current_affair', 'mock_exam')),
    entity_id uuid NOT NULL,
    reviewer_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    decision text NOT NULL DEFAULT 'pending'
        CHECK (decision IN ('pending', 'approved', 'rejected', 'changes_requested')),
    comments text,
    reviewed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (entity_type, entity_id, reviewer_id),
    CHECK (decision = 'pending' OR reviewed_at IS NOT NULL)
);

CREATE INDEX ix_content_reviews_entity ON public.content_reviews (entity_type, entity_id, decision);
CREATE INDEX ix_content_reviews_reviewer ON public.content_reviews (reviewer_id, created_at DESC);

CREATE TRIGGER trg_content_reviews_updated_at
    BEFORE UPDATE ON public.content_reviews
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.audit_logs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id uuid REFERENCES public.profiles(id) ON DELETE SET NULL,
    action text NOT NULL,
    entity_type text,
    entity_id uuid,
    old_values jsonb,
    new_values jsonb,
    ip_address inet,
    user_agent text,
    request_id uuid,
    occurred_at timestamptz NOT NULL DEFAULT now(),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX ix_audit_logs_occurred ON public.audit_logs (occurred_at DESC);
CREATE INDEX ix_audit_logs_actor ON public.audit_logs (actor_id, occurred_at DESC);
CREATE INDEX ix_audit_logs_entity ON public.audit_logs (entity_type, entity_id);

CREATE TRIGGER trg_audit_logs_updated_at
    BEFORE UPDATE ON public.audit_logs
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

COMMIT;
