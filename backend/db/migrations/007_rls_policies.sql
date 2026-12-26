-- 007: Supabase Row Level Security helpers, table enablement, and policies.
-- Assumes Supabase roles: anon, authenticated, service_role (BYPASSRLS).
-- SECURITY DEFINER helpers are owned by the migration role (postgres), which bypasses RLS
-- and therefore avoids recursive policy evaluation on public.profiles.
BEGIN;

CREATE OR REPLACE FUNCTION public.current_role_code()
RETURNS text
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp
AS $$
    SELECT r.code
      FROM public.profiles p
      JOIN public.roles r ON r.id = p.role_id
     WHERE p.id = auth.uid()
       AND p.is_active
       AND p.deleted_at IS NULL;
$$;

CREATE OR REPLACE FUNCTION public.has_role(p_code text)
RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp
AS $$ SELECT public.current_role_code() = p_code; $$;

CREATE OR REPLACE FUNCTION public.is_admin()
RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp
AS $$ SELECT public.current_role_code() = 'admin'; $$;

CREATE OR REPLACE FUNCTION public.can_approve_content()
RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp
AS $$
    SELECT COALESCE(
        (SELECT r.can_approve_content
           FROM public.profiles p JOIN public.roles r ON r.id = p.role_id
          WHERE p.id = auth.uid() AND p.is_active AND p.deleted_at IS NULL),
        false
    );
$$;

CREATE OR REPLACE FUNCTION public.can_publish_content()
RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp
AS $$
    SELECT COALESCE(
        (SELECT r.can_publish_content
           FROM public.profiles p JOIN public.roles r ON r.id = p.role_id
          WHERE p.id = auth.uid() AND p.is_active AND p.deleted_at IS NULL),
        false
    );
$$;

CREATE OR REPLACE FUNCTION public.can_manage_syllabus()
RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp
AS $$
    SELECT COALESCE(
        (SELECT r.can_manage_syllabus
           FROM public.profiles p JOIN public.roles r ON r.id = p.role_id
          WHERE p.id = auth.uid() AND p.is_active AND p.deleted_at IS NULL),
        false
    );
$$;

CREATE OR REPLACE FUNCTION public.teacher_is_assigned_to_subject(p_subject_id uuid)
RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp
AS $$
    SELECT EXISTS (
        SELECT 1
          FROM public.teacher_assignments ta
          JOIN public.teachers t ON t.id = ta.teacher_id
         WHERE ta.teacher_id = auth.uid()
           AND ta.subject_id = p_subject_id
           AND ta.is_active
           AND t.status = 'active'
    );
$$;

CREATE OR REPLACE FUNCTION public.can_edit_draft_quiz(p_quiz_id uuid)
RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp
AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.quizzes q
         WHERE q.id = p_quiz_id
           AND q.teacher_id = auth.uid()
           AND q.status IN ('draft', 'pending_review', 'rejected')
           AND q.approved_at IS NULL
           AND q.published_at IS NULL
           AND q.deleted_at IS NULL
           AND public.teacher_is_assigned_to_subject(q.subject_id)
    );
$$;

CREATE OR REPLACE FUNCTION public.can_read_quiz(p_quiz_id uuid)
RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp
AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.quizzes q
         WHERE q.id = p_quiz_id
           AND (
               (q.status = 'published' AND q.deleted_at IS NULL)
               OR q.teacher_id = auth.uid()
               OR public.is_admin()
               OR (public.teacher_is_assigned_to_subject(q.subject_id)
                   AND q.status IN ('approved', 'pending_review'))
           )
    );
$$;

CREATE OR REPLACE FUNCTION public.can_read_lesson(p_lesson_id uuid)
RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp
AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.lessons l
         WHERE l.id = p_lesson_id
           AND (
               (l.status = 'published' AND l.deleted_at IS NULL)
               OR l.teacher_id = auth.uid()
               OR public.is_admin()
               OR (public.teacher_is_assigned_to_subject(l.subject_id)
                   AND l.status IN ('approved', 'pending_review'))
           )
    );
$$;

CREATE OR REPLACE FUNCTION public.can_edit_draft_lesson(p_lesson_id uuid)
RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp
AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.lessons l
         WHERE l.id = p_lesson_id
           AND l.teacher_id = auth.uid()
           AND l.status IN ('draft', 'pending_review', 'rejected')
           AND l.approved_at IS NULL
           AND l.published_at IS NULL
           AND l.deleted_at IS NULL
           AND public.teacher_is_assigned_to_subject(l.subject_id)
    );
$$;

-- Enable RLS on every managed table.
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
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t);
    END LOOP;
END
$$;

-- ============================ roles / profiles ============================
CREATE POLICY roles_select_all ON public.roles
    FOR SELECT TO authenticated USING (true);

CREATE POLICY profiles_select_self_or_admin ON public.profiles
    FOR SELECT TO authenticated USING (id = auth.uid() OR public.is_admin());

CREATE POLICY profiles_insert_admin ON public.profiles
    FOR INSERT TO authenticated WITH CHECK (public.is_admin());

CREATE POLICY profiles_update_self ON public.profiles
    FOR UPDATE TO authenticated USING (id = auth.uid()) WITH CHECK (id = auth.uid());

CREATE POLICY profiles_update_admin ON public.profiles
    FOR UPDATE TO authenticated USING (public.is_admin()) WITH CHECK (public.is_admin());

-- ============================ notifications ============================
CREATE POLICY notifications_select_own ON public.notifications
    FOR SELECT TO authenticated USING (recipient_id = auth.uid() OR public.is_admin());

CREATE POLICY notifications_insert_admin ON public.notifications
    FOR INSERT TO authenticated WITH CHECK (public.is_admin());

CREATE POLICY notifications_update_own ON public.notifications
    FOR UPDATE TO authenticated USING (recipient_id = auth.uid())
    WITH CHECK (recipient_id = auth.uid());

CREATE POLICY nsv_select_own ON public.notification_syllabus_versions
    FOR SELECT TO authenticated USING (
        EXISTS (SELECT 1 FROM public.notifications n
                 WHERE n.id = notification_id AND (n.recipient_id = auth.uid() OR public.is_admin()))
    );

CREATE POLICY nsv_admin_all ON public.notification_syllabus_versions
    FOR ALL TO authenticated USING (public.is_admin()) WITH CHECK (public.is_admin());

-- ============================ syllabus ============================
CREATE POLICY sv_select ON public.syllabus_versions
    FOR SELECT TO authenticated USING (status IN ('approved', 'archived') OR public.is_admin());

CREATE POLICY sv_admin_all ON public.syllabus_versions
    FOR ALL TO authenticated USING (public.can_manage_syllabus()) WITH CHECK (public.can_manage_syllabus());

CREATE POLICY subjects_select ON public.subjects
    FOR SELECT TO authenticated USING (
        public.is_admin() OR EXISTS (
            SELECT 1 FROM public.syllabus_versions v
             WHERE v.id = syllabus_version_id AND v.status IN ('approved', 'archived')
        )
    );

CREATE POLICY subjects_admin_all ON public.subjects
    FOR ALL TO authenticated USING (public.can_manage_syllabus()) WITH CHECK (public.can_manage_syllabus());

CREATE POLICY units_select ON public.syllabus_units
    FOR SELECT TO authenticated USING (
        public.is_admin() OR EXISTS (
            SELECT 1 FROM public.syllabus_versions v
             WHERE v.id = syllabus_version_id AND v.status IN ('approved', 'archived')
        )
    );

CREATE POLICY units_admin_all ON public.syllabus_units
    FOR ALL TO authenticated USING (public.can_manage_syllabus()) WITH CHECK (public.can_manage_syllabus());

CREATE POLICY topics_select ON public.syllabus_topics
    FOR SELECT TO authenticated USING (
        public.is_admin() OR EXISTS (
            SELECT 1 FROM public.syllabus_versions v
             WHERE v.id = syllabus_version_id AND v.status = 'approved'
        )
    );

CREATE POLICY topics_admin_all ON public.syllabus_topics
    FOR ALL TO authenticated USING (public.can_manage_syllabus()) WITH CHECK (public.can_manage_syllabus());

-- ============================ teachers & assignments ============================
CREATE POLICY teachers_select ON public.teachers
    FOR SELECT TO authenticated USING (id = auth.uid() OR public.is_admin() OR status = 'active');

CREATE POLICY teachers_admin_all ON public.teachers
    FOR ALL TO authenticated USING (public.is_admin()) WITH CHECK (public.is_admin());

CREATE POLICY assignments_select ON public.teacher_assignments
    FOR SELECT TO authenticated USING (teacher_id = auth.uid() OR public.is_admin());

CREATE POLICY assignments_admin_all ON public.teacher_assignments
    FOR ALL TO authenticated USING (public.is_admin()) WITH CHECK (public.is_admin());

-- ============================ lessons ============================
CREATE POLICY lessons_select ON public.lessons
    FOR SELECT TO authenticated USING (public.can_read_lesson(id));

CREATE POLICY lessons_teacher_insert_draft ON public.lessons
    FOR INSERT TO authenticated WITH CHECK (
        teacher_id = auth.uid()
        AND public.teacher_is_assigned_to_subject(subject_id)
        AND status IN ('draft', 'pending_review')
        AND approved_at IS NULL
        AND published_at IS NULL
        AND deleted_at IS NULL
    );

CREATE POLICY lessons_teacher_update_draft ON public.lessons
    FOR UPDATE TO authenticated
    USING (public.can_edit_draft_lesson(id))
    WITH CHECK (
        teacher_id = auth.uid()
        AND public.teacher_is_assigned_to_subject(subject_id)
        AND status IN ('draft', 'pending_review', 'rejected')
        AND approved_at IS NULL
        AND published_at IS NULL
    );

CREATE POLICY lessons_admin_all ON public.lessons
    FOR ALL TO authenticated USING (public.is_admin()) WITH CHECK (public.is_admin());

CREATE POLICY lesson_sections_select ON public.lesson_sections
    FOR SELECT TO authenticated USING (public.can_read_lesson(lesson_id));

CREATE POLICY lesson_sections_teacher_insert ON public.lesson_sections
    FOR INSERT TO authenticated WITH CHECK (public.can_edit_draft_lesson(lesson_id));

CREATE POLICY lesson_sections_teacher_update ON public.lesson_sections
    FOR UPDATE TO authenticated USING (public.can_edit_draft_lesson(lesson_id))
    WITH CHECK (public.can_edit_draft_lesson(lesson_id));

CREATE POLICY lesson_sections_admin_all ON public.lesson_sections
    FOR ALL TO authenticated USING (public.is_admin()) WITH CHECK (public.is_admin());

CREATE POLICY lesson_references_select ON public.lesson_references
    FOR SELECT TO authenticated USING (public.can_read_lesson(lesson_id));

CREATE POLICY lesson_references_teacher_write ON public.lesson_references
    FOR ALL TO authenticated USING (public.can_edit_draft_lesson(lesson_id))
    WITH CHECK (public.can_edit_draft_lesson(lesson_id));

CREATE POLICY lesson_references_admin_all ON public.lesson_references
    FOR ALL TO authenticated USING (public.is_admin()) WITH CHECK (public.is_admin());

CREATE POLICY lesson_progress_own ON public.lesson_progress
    FOR ALL TO authenticated USING (profile_id = auth.uid()) WITH CHECK (profile_id = auth.uid());

CREATE POLICY lesson_progress_admin_select ON public.lesson_progress
    FOR SELECT TO authenticated USING (public.is_admin());

CREATE POLICY schedules_select ON public.lesson_schedules
    FOR SELECT TO authenticated USING (
        public.is_admin() OR EXISTS (
            SELECT 1 FROM public.lessons l
             WHERE l.id = lesson_id
               AND (l.status = 'published' OR l.teacher_id = auth.uid()
                    OR public.teacher_is_assigned_to_subject(l.subject_id))
        )
    );

CREATE POLICY schedules_teacher_write ON public.lesson_schedules
    FOR ALL TO authenticated
    USING (public.can_edit_draft_lesson(lesson_id))
    WITH CHECK (public.can_edit_draft_lesson(lesson_id));

CREATE POLICY schedules_admin_all ON public.lesson_schedules
    FOR ALL TO authenticated USING (public.is_admin()) WITH CHECK (public.is_admin());

-- ============================ quizzes & protected answer keys ============================
CREATE POLICY quizzes_select ON public.quizzes
    FOR SELECT TO authenticated USING (public.can_read_quiz(id));

CREATE POLICY quizzes_teacher_insert_draft ON public.quizzes
    FOR INSERT TO authenticated WITH CHECK (
        teacher_id = auth.uid()
        AND public.teacher_is_assigned_to_subject(subject_id)
        AND status IN ('draft', 'pending_review')
        AND approved_at IS NULL
        AND published_at IS NULL
        AND deleted_at IS NULL
    );

CREATE POLICY quizzes_teacher_update_draft ON public.quizzes
    FOR UPDATE TO authenticated
    USING (public.can_edit_draft_quiz(id))
    WITH CHECK (
        teacher_id = auth.uid()
        AND public.teacher_is_assigned_to_subject(subject_id)
        AND status IN ('draft', 'pending_review', 'rejected')
        AND approved_at IS NULL
        AND published_at IS NULL
    );

CREATE POLICY quizzes_admin_all ON public.quizzes
    FOR ALL TO authenticated USING (public.is_admin()) WITH CHECK (public.is_admin());

CREATE POLICY questions_select ON public.questions
    FOR SELECT TO authenticated USING (public.can_read_quiz(quiz_id));

CREATE POLICY questions_teacher_write ON public.questions
    FOR ALL TO authenticated USING (public.can_edit_draft_quiz(quiz_id))
    WITH CHECK (public.can_edit_draft_quiz(quiz_id));

CREATE POLICY questions_admin_all ON public.questions
    FOR ALL TO authenticated USING (public.is_admin()) WITH CHECK (public.is_admin());

CREATE POLICY options_select ON public.question_options
    FOR SELECT TO authenticated USING (
        EXISTS (SELECT 1 FROM public.questions q WHERE q.id = question_id AND public.can_read_quiz(q.quiz_id))
    );

CREATE POLICY options_teacher_write ON public.question_options
    FOR ALL TO authenticated USING (
        EXISTS (SELECT 1 FROM public.questions q WHERE q.id = question_id AND public.can_edit_draft_quiz(q.quiz_id))
    )
    WITH CHECK (
        EXISTS (SELECT 1 FROM public.questions q WHERE q.id = question_id AND public.can_edit_draft_quiz(q.quiz_id))
    );

CREATE POLICY options_admin_all ON public.question_options
    FOR ALL TO authenticated USING (public.is_admin()) WITH CHECK (public.is_admin());

CREATE POLICY explanations_select ON public.question_explanations
    FOR SELECT TO authenticated USING (
        EXISTS (SELECT 1 FROM public.questions q WHERE q.id = question_id AND public.can_read_quiz(q.quiz_id))
    );

CREATE POLICY explanations_teacher_write ON public.question_explanations
    FOR ALL TO authenticated USING (
        EXISTS (SELECT 1 FROM public.questions q WHERE q.id = question_id AND public.can_edit_draft_quiz(q.quiz_id))
    )
    WITH CHECK (
        EXISTS (SELECT 1 FROM public.questions q WHERE q.id = question_id AND public.can_edit_draft_quiz(q.quiz_id))
    );

CREATE POLICY explanations_admin_all ON public.question_explanations
    FOR ALL TO authenticated USING (public.is_admin()) WITH CHECK (public.is_admin());

-- ============================ attempts & answers ============================
CREATE POLICY attempts_select_own ON public.quiz_attempts
    FOR SELECT TO authenticated USING (profile_id = auth.uid() OR public.is_admin());

CREATE POLICY attempts_insert_own ON public.quiz_attempts
    FOR INSERT TO authenticated WITH CHECK (
        profile_id = auth.uid()
        AND status = 'in_progress'
        AND score = 0
        AND NOT grading_locked
        AND public.can_read_quiz(quiz_id)
    );

CREATE POLICY attempts_update_own ON public.quiz_attempts
    FOR UPDATE TO authenticated
    USING (profile_id = auth.uid() AND status = 'in_progress' AND NOT grading_locked)
    WITH CHECK (profile_id = auth.uid() AND status IN ('in_progress', 'submitted', 'abandoned') AND NOT grading_locked);

CREATE POLICY attempts_admin_all ON public.quiz_attempts
    FOR ALL TO authenticated USING (public.is_admin()) WITH CHECK (public.is_admin());

CREATE POLICY answers_select_own ON public.student_answers
    FOR SELECT TO authenticated USING (
        EXISTS (SELECT 1 FROM public.quiz_attempts a
                 WHERE a.id = quiz_attempt_id AND (a.profile_id = auth.uid() OR public.is_admin()))
    );

CREATE POLICY answers_insert_own ON public.student_answers
    FOR INSERT TO authenticated WITH CHECK (
        EXISTS (SELECT 1 FROM public.quiz_attempts a
                 WHERE a.id = quiz_attempt_id AND a.profile_id = auth.uid()
                   AND a.status = 'in_progress' AND NOT a.grading_locked)
    );

CREATE POLICY answers_update_own ON public.student_answers
    FOR UPDATE TO authenticated
    USING (
        EXISTS (SELECT 1 FROM public.quiz_attempts a
                 WHERE a.id = quiz_attempt_id AND a.profile_id = auth.uid()
                   AND a.status = 'in_progress' AND NOT a.grading_locked)
    )
    WITH CHECK (
        EXISTS (SELECT 1 FROM public.quiz_attempts a
                 WHERE a.id = quiz_attempt_id AND a.profile_id = auth.uid()
                   AND a.status = 'in_progress' AND NOT a.grading_locked)
    );

-- ============================ mock exams ============================
CREATE POLICY mock_exams_select ON public.mock_exams
    FOR SELECT TO authenticated USING (
        public.is_admin()
        OR (status = 'published' AND deleted_at IS NULL)
        OR (status = 'pending_review' AND public.can_approve_content())
    );

CREATE POLICY mock_exams_admin_all ON public.mock_exams
    FOR ALL TO authenticated USING (public.can_publish_content()) WITH CHECK (public.can_publish_content());

CREATE POLICY mock_sections_select ON public.mock_exam_sections
    FOR SELECT TO authenticated USING (
        EXISTS (SELECT 1 FROM public.mock_exams m WHERE m.id = mock_exam_id AND (
            public.is_admin() OR (m.status = 'published' AND m.deleted_at IS NULL)
            OR (m.status = 'pending_review' AND public.can_approve_content())
        ))
    );

CREATE POLICY mock_sections_admin_all ON public.mock_exam_sections
    FOR ALL TO authenticated USING (public.can_publish_content()) WITH CHECK (public.can_publish_content());

-- ============================ learner workspace ============================
CREATE POLICY revision_tasks_own ON public.revision_tasks
    FOR ALL TO authenticated USING (profile_id = auth.uid()) WITH CHECK (profile_id = auth.uid());

CREATE POLICY revision_tasks_admin_select ON public.revision_tasks
    FOR SELECT TO authenticated USING (public.is_admin());

CREATE POLICY bookmarks_own ON public.bookmarks
    FOR ALL TO authenticated USING (profile_id = auth.uid()) WITH CHECK (profile_id = auth.uid());

CREATE POLICY bookmarks_admin_select ON public.bookmarks
    FOR SELECT TO authenticated USING (public.is_admin());

-- ============================ editorial & audit ============================
CREATE POLICY current_affairs_select ON public.current_affairs
    FOR SELECT TO authenticated USING (
        public.is_admin()
        OR (status = 'published' AND deleted_at IS NULL)
        OR (status = 'pending_review' AND public.can_approve_content())
    );

CREATE POLICY current_affairs_admin_all ON public.current_affairs
    FOR ALL TO authenticated USING (public.can_publish_content()) WITH CHECK (public.can_publish_content());

CREATE POLICY content_reviews_select ON public.content_reviews
    FOR SELECT TO authenticated USING (public.can_approve_content() OR reviewer_id = auth.uid());

CREATE POLICY content_reviews_insert ON public.content_reviews
    FOR INSERT TO authenticated WITH CHECK (
        public.can_approve_content()
        OR (decision = 'pending' AND public.has_role('teacher'))
    );

CREATE POLICY content_reviews_update_approver ON public.content_reviews
    FOR UPDATE TO authenticated USING (public.can_approve_content()) WITH CHECK (public.can_approve_content());

CREATE POLICY content_reviews_delete_admin ON public.content_reviews
    FOR DELETE TO authenticated USING (public.is_admin());

-- Append-only audit log: authenticated admins can SELECT; writes are reserved for service_role.
CREATE POLICY audit_logs_admin_select ON public.audit_logs
    FOR SELECT TO authenticated USING (public.is_admin());

COMMIT;
