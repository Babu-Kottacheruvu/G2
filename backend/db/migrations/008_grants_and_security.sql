-- 008: Least-privilege role grants and column-level protection of answer keys / grading data.
-- Supabase service_role (BYPASSRLS) receives full privileges for trusted Flask server operations.
BEGIN;

GRANT USAGE ON SCHEMA public TO anon, authenticated, service_role;
GRANT USAGE ON SCHEMA auth TO anon, authenticated, service_role;

DO $$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY[
        'roles', 'profiles', 'notifications', 'notification_syllabus_versions',
        'syllabus_versions', 'subjects', 'syllabus_units', 'syllabus_topics',
        'teachers', 'teacher_assignments', 'lessons', 'lesson_sections',
        'lesson_references', 'lesson_progress', 'lesson_schedules',
        'quizzes', 'questions', 'question_options', 'question_explanations',
        'quiz_attempts', 'student_answers', 'mock_exams', 'mock_exam_sections',
        'revision_tasks', 'bookmarks', 'current_affairs', 'content_reviews', 'audit_logs'
    ] LOOP
        EXECUTE format('REVOKE ALL ON TABLE public.%I FROM PUBLIC, anon, authenticated', t);
        EXECUTE format('GRANT ALL ON TABLE public.%I TO service_role', t);
    END LOOP;
END
$$;

-- Safe student-facing views (security_invoker enforces column grants and RLS of the caller).
CREATE OR REPLACE VIEW public.student_question_options WITH (security_invoker = true) AS
SELECT id, question_id, option_number, label, option_text, option_text_te,
       display_order, created_at, updated_at
  FROM public.question_options;

CREATE OR REPLACE VIEW public.student_question_explanations WITH (security_invoker = true) AS
SELECT id, question_id, explanation_text, explanation_text_te, reference_url,
       created_at, updated_at
  FROM public.question_explanations;

GRANT SELECT ON public.student_question_options TO authenticated;
GRANT SELECT ON public.student_question_explanations TO authenticated;

GRANT EXECUTE ON FUNCTION auth.uid() TO anon, authenticated, service_role;

GRANT EXECUTE ON FUNCTION
    public.current_role_code(), public.has_role(text), public.is_admin(),
    public.can_approve_content(), public.can_publish_content(),
    public.can_manage_syllabus(), public.teacher_is_assigned_to_subject(uuid),
    public.can_edit_draft_quiz(uuid), public.can_read_quiz(uuid),
    public.can_read_lesson(uuid), public.can_edit_draft_lesson(uuid),
    public.set_updated_at(), public.require_approved_syllabus_version(),
    public.handle_new_user()
TO authenticated, service_role;

-- ============================ authenticated grants ============================
GRANT SELECT ON public.roles TO authenticated;

GRANT SELECT ON public.profiles TO authenticated;
GRANT INSERT (id, role_id, email, full_name, phone, preferred_language, avatar_url, is_active)
    ON public.profiles TO authenticated;
GRANT UPDATE (full_name, phone, preferred_language, avatar_url) ON public.profiles TO authenticated;

GRANT SELECT ON public.notifications TO authenticated;
GRANT INSERT (recipient_id, title, body, category, severity, scheduled_for, expires_at)
    ON public.notifications TO authenticated;
GRANT UPDATE (is_read, read_at) ON public.notifications TO authenticated;

GRANT SELECT, INSERT, UPDATE, DELETE ON public.notification_syllabus_versions TO authenticated;

GRANT SELECT, INSERT, UPDATE, DELETE ON
    public.syllabus_versions, public.subjects, public.syllabus_units, public.syllabus_topics
TO authenticated;

-- Teacher directory never exposes hourly_rate or availability to client roles.
GRANT SELECT (id, bio, bio_te, qualification, specialties, years_experience,
              is_verified, status, created_at, updated_at)
    ON public.teachers TO authenticated;

GRANT SELECT ON public.teacher_assignments TO authenticated;

GRANT SELECT, INSERT, UPDATE, DELETE ON
    public.lessons, public.lesson_sections, public.lesson_references,
    public.lesson_progress, public.lesson_schedules,
    public.quizzes, public.questions, public.content_reviews
TO authenticated;

-- is_correct is intentionally absent from SELECT grants (teachers still need INSERT/UPDATE for authoring).
GRANT SELECT (id, question_id, option_number, label, option_text, option_text_te,
              display_order, created_at, updated_at)
    ON public.question_options TO authenticated;
GRANT INSERT (id, question_id, option_number, label, option_text, option_text_te,
              is_correct, display_order)
    ON public.question_options TO authenticated;
GRANT UPDATE (option_text, option_text_te, is_correct, display_order)
    ON public.question_options TO authenticated;
GRANT DELETE ON public.question_options TO authenticated;

-- answer_key is intentionally absent from SELECT grants.
GRANT SELECT (id, question_id, explanation_text, explanation_text_te, reference_url,
              created_at, updated_at)
    ON public.question_explanations TO authenticated;
GRANT INSERT (id, question_id, answer_key, explanation_text, explanation_text_te, reference_url)
    ON public.question_explanations TO authenticated;
GRANT UPDATE (answer_key, explanation_text, explanation_text_te, reference_url)
    ON public.question_explanations TO authenticated;
GRANT DELETE ON public.question_explanations TO authenticated;

-- Grading columns are not INSERTable/UPDATEable by authenticated users.
GRANT SELECT ON public.quiz_attempts TO authenticated;
GRANT INSERT (quiz_id, profile_id, attempt_number, started_at, submitted_at,
              time_spent_seconds, status)
    ON public.quiz_attempts TO authenticated;
GRANT UPDATE (status, submitted_at, time_spent_seconds) ON public.quiz_attempts TO authenticated;

GRANT SELECT ON public.student_answers TO authenticated;
GRANT INSERT (quiz_attempt_id, question_id, selected_option_ids, answered_at)
    ON public.student_answers TO authenticated;
GRANT UPDATE (selected_option_ids, answered_at) ON public.student_answers TO authenticated;

GRANT SELECT ON public.mock_exams, public.mock_exam_sections, public.current_affairs TO authenticated;

GRANT SELECT, INSERT, UPDATE, DELETE ON public.revision_tasks, public.bookmarks TO authenticated;

-- Append-only audit trail: no INSERT/UPDATE/DELETE for client roles.
GRANT SELECT ON public.audit_logs TO authenticated;

COMMIT;
