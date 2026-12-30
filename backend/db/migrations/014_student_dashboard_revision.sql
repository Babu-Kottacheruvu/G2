-- 014: Per-student revision schedule, review history, and in-app reminders.
BEGIN;

CREATE TABLE public.student_revision_tasks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    syllabus_version_id uuid NOT NULL
        REFERENCES public.official_syllabus_versions(id) ON DELETE CASCADE,
    topic_node_id uuid NOT NULL
        REFERENCES public.published_syllabus_nodes(id) ON DELETE CASCADE,
    schedule_entry_id uuid
        REFERENCES public.lesson_schedules(id) ON DELETE SET NULL,
    review_number integer NOT NULL CHECK (review_number BETWEEN 1 AND 5),
    interval_days integer NOT NULL CHECK (interval_days >= 1),
    due_at timestamptz NOT NULL,
    started_at timestamptz,
    priority text NOT NULL DEFAULT 'medium'
        CHECK (priority IN ('low', 'medium', 'high')),
    priority_score numeric(7, 2) NOT NULL DEFAULT 0,
    last_accuracy numeric(5, 2) CHECK (
        last_accuracy IS NULL OR (last_accuracy >= 0 AND last_accuracy <= 100)
    ),
    reason text NOT NULL DEFAULT 'scheduled review',
    status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'in_progress', 'completed', 'skipped')),
    completed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((status = 'completed' AND completed_at IS NOT NULL)
        OR (status <> 'completed' AND completed_at IS NULL))
);
CREATE UNIQUE INDEX ux_student_revision_pending_topic
    ON public.student_revision_tasks (profile_id, syllabus_version_id, topic_node_id)
    WHERE status IN ('pending', 'in_progress');
CREATE INDEX ix_student_revision_due
    ON public.student_revision_tasks (profile_id, status, due_at);
CREATE TRIGGER trg_student_revision_tasks_updated_at
    BEFORE UPDATE ON public.student_revision_tasks
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.student_revision_reviews (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    task_id uuid NOT NULL REFERENCES public.student_revision_tasks(id) ON DELETE RESTRICT,
    syllabus_version_id uuid NOT NULL
        REFERENCES public.official_syllabus_versions(id) ON DELETE CASCADE,
    topic_node_id uuid NOT NULL
        REFERENCES public.published_syllabus_nodes(id) ON DELETE CASCADE,
    assessment_attempt_id uuid
        REFERENCES public.assessment_attempts(id) ON DELETE SET NULL,
    review_number integer NOT NULL CHECK (review_number BETWEEN 1 AND 5),
    accuracy numeric(5, 2) CHECK (accuracy IS NULL OR (accuracy >= 0 AND accuracy <= 100)),
    duration_seconds integer NOT NULL DEFAULT 0
        CHECK (duration_seconds BETWEEN 0 AND 14400),
    reviewed_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (task_id)
);
CREATE INDEX ix_student_revision_review_topic
    ON public.student_revision_reviews (profile_id, topic_node_id, reviewed_at DESC);

CREATE TABLE public.student_revision_notifications (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    task_id uuid NOT NULL UNIQUE
        REFERENCES public.student_revision_tasks(id) ON DELETE CASCADE,
    title text NOT NULL,
    body text NOT NULL,
    scheduled_for timestamptz NOT NULL,
    read_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_student_revision_notification_due
    ON public.student_revision_notifications (profile_id, scheduled_for, read_at);

ALTER TABLE public.student_revision_tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_revision_reviews ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_revision_notifications ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.student_revision_tasks,
    public.student_revision_reviews, public.student_revision_notifications
    FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.student_revision_tasks,
    public.student_revision_reviews, public.student_revision_notifications TO service_role;

COMMIT;
