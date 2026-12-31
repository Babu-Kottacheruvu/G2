-- 015: Admin/teacher portal data, auditable workflow transitions, and edit history.
BEGIN;

ALTER TABLE public.generated_lessons
    ADD COLUMN workflow_state text NOT NULL DEFAULT 'GENERATED'
        CHECK (workflow_state IN (
            'DRAFT', 'GENERATING', 'GENERATED', 'UNDER_REVIEW',
            'NEEDS_REVISION', 'APPROVED', 'PUBLISHED', 'ARCHIVED'
        ));
UPDATE public.generated_lessons
   SET workflow_state = CASE status
       WHEN 'pending_review' THEN 'UNDER_REVIEW'
       WHEN 'rejected' THEN 'NEEDS_REVISION'
       WHEN 'approved' THEN 'APPROVED'
       WHEN 'published' THEN 'PUBLISHED'
       WHEN 'archived' THEN 'ARCHIVED'
       ELSE 'GENERATED'
   END;

ALTER TABLE public.assessment_definitions
    ADD COLUMN workflow_state text NOT NULL DEFAULT 'DRAFT'
        CHECK (workflow_state IN (
            'DRAFT', 'GENERATING', 'GENERATED', 'UNDER_REVIEW',
            'NEEDS_REVISION', 'APPROVED', 'PUBLISHED', 'ARCHIVED'
        )),
    ADD COLUMN review_note text;
UPDATE public.assessment_definitions
   SET workflow_state = CASE status
       WHEN 'published' THEN 'PUBLISHED'
       WHEN 'archived' THEN 'ARCHIVED'
       ELSE 'DRAFT'
   END;

CREATE TABLE public.portal_settings (
    key text PRIMARY KEY,
    value jsonb NOT NULL,
    updated_by uuid REFERENCES public.profiles(id) ON DELETE SET NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE public.portal_settings ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.portal_settings FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.portal_settings TO service_role;

CREATE TABLE public.content_workflow_events (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    entity_type text NOT NULL CHECK (entity_type IN (
        'lesson', 'assessment', 'question', 'generation_job'
    )),
    entity_id uuid NOT NULL,
    from_state text NOT NULL,
    to_state text NOT NULL,
    actor_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    comments text,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_content_workflow_entity
    ON public.content_workflow_events (entity_type, entity_id, created_at DESC);
ALTER TABLE public.content_workflow_events ENABLE ROW LEVEL SECURITY;
CREATE POLICY content_workflow_events_admin_read
    ON public.content_workflow_events FOR SELECT TO authenticated
    USING (public.is_admin());
REVOKE ALL ON TABLE public.content_workflow_events FROM PUBLIC, anon, authenticated;
GRANT SELECT ON TABLE public.content_workflow_events TO authenticated;
GRANT ALL ON TABLE public.content_workflow_events TO service_role;

CREATE TABLE public.generated_lesson_revisions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    lesson_id uuid NOT NULL
        REFERENCES public.generated_lessons(id) ON DELETE CASCADE,
    revision_number integer NOT NULL CHECK (revision_number > 0),
    content jsonb NOT NULL,
    traceability jsonb NOT NULL,
    workflow_state text NOT NULL,
    review_note text,
    actor_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (lesson_id, revision_number)
);
CREATE INDEX ix_generated_lesson_revision_history
    ON public.generated_lesson_revisions (lesson_id, revision_number DESC);
ALTER TABLE public.generated_lesson_revisions ENABLE ROW LEVEL SECURITY;
CREATE POLICY generated_lesson_revisions_admin_read
    ON public.generated_lesson_revisions FOR SELECT TO authenticated
    USING (public.is_admin());
REVOKE ALL ON TABLE public.generated_lesson_revisions FROM PUBLIC, anon, authenticated;
GRANT SELECT ON TABLE public.generated_lesson_revisions TO authenticated;
GRANT ALL ON TABLE public.generated_lesson_revisions TO service_role;

COMMIT;
