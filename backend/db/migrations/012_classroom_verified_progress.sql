-- 012: Section-level classroom progress and explicit completion confirmation.
BEGIN;

ALTER TABLE public.student_schedule_progress
    ADD COLUMN reviewed_section_keys jsonb NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN completed_section_keys jsonb NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN completion_confirmed boolean NOT NULL DEFAULT false,
    ADD COLUMN bookmarked boolean NOT NULL DEFAULT false,
    ADD COLUMN bookmarked_section_keys jsonb NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN important_section_keys jsonb NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN personal_notes jsonb NOT NULL DEFAULT '{}'::jsonb;

-- Existing calendar toggles did not verify lesson work; require students to complete the new flow.
UPDATE public.student_schedule_progress
SET status = 'pending', completed_at = NULL
WHERE status = 'completed';

ALTER TABLE public.student_schedule_progress
    ADD CONSTRAINT ck_student_schedule_completion_confirmation
    CHECK ((status = 'completed' AND completion_confirmed AND completed_at IS NOT NULL)
        OR (status = 'pending' AND NOT completion_confirmed));

COMMIT;
