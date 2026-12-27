-- 010: Fictional AI teacher personas and versioned, syllabus-backed schedules.
BEGIN;

CREATE TABLE public.ai_teacher_personas (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    subject_id uuid NOT NULL UNIQUE REFERENCES public.subjects(id) ON DELETE CASCADE,
    name text NOT NULL,
    teaching_specialization text NOT NULL,
    teaching_methodology text NOT NULL,
    communication_style text NOT NULL,
    language_capabilities text[] NOT NULL DEFAULT ARRAY['en', 'te']::text[]
        CHECK (
            cardinality(language_capabilities) = 2
            AND language_capabilities @> ARRAY['en', 'te']::text[]
        ),
    teaching_depth text NOT NULL DEFAULT 'comprehensive'
        CHECK (teaching_depth IN ('foundational', 'intermediate', 'comprehensive', 'exam-focused')),
    recommended_lesson_minutes integer NOT NULL DEFAULT 60
        CHECK (recommended_lesson_minutes BETWEEN 20 AND 240),
    exam_preparation_expertise text NOT NULL,
    is_active boolean NOT NULL DEFAULT true,
    created_by uuid NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TRIGGER trg_ai_teacher_personas_updated_at
    BEFORE UPDATE ON public.ai_teacher_personas
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

ALTER TABLE public.published_syllabus_nodes
    ADD CONSTRAINT uq_published_node_version_id UNIQUE (version_id, id);

CREATE TABLE public.syllabus_topic_dependencies (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    syllabus_version_id uuid NOT NULL
        REFERENCES public.official_syllabus_versions(id) ON DELETE CASCADE,
    topic_id uuid NOT NULL,
    depends_on_topic_id uuid NOT NULL,
    created_by uuid NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT fk_topic_dependency_topic
        FOREIGN KEY (syllabus_version_id, topic_id)
        REFERENCES public.published_syllabus_nodes(version_id, id) ON DELETE CASCADE,
    CONSTRAINT fk_topic_dependency_prerequisite
        FOREIGN KEY (syllabus_version_id, depends_on_topic_id)
        REFERENCES public.published_syllabus_nodes(version_id, id) ON DELETE CASCADE,
    CONSTRAINT ck_topic_dependency_not_self CHECK (topic_id <> depends_on_topic_id),
    CONSTRAINT uq_topic_dependency UNIQUE (syllabus_version_id, topic_id, depends_on_topic_id)
);
CREATE INDEX ix_topic_dependencies_topic
    ON public.syllabus_topic_dependencies (syllabus_version_id, topic_id);

CREATE TABLE public.syllabus_schedule_plans (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    syllabus_version_id uuid NOT NULL
        REFERENCES public.official_syllabus_versions(id) ON DELETE RESTRICT,
    exam_date date NOT NULL,
    learning_start_date date NOT NULL,
    learning_path text NOT NULL DEFAULT 'group2',
    cohort text NOT NULL DEFAULT 'default',
    subject_priorities jsonb NOT NULL DEFAULT '{}'::jsonb,
    topic_overrides jsonb NOT NULL DEFAULT '[]'::jsonb,
    conflicts jsonb NOT NULL DEFAULT '[]'::jsonb,
    status text NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'published', 'archived')),
    is_current boolean NOT NULL DEFAULT false,
    revision_of_id uuid REFERENCES public.syllabus_schedule_plans(id) ON DELETE SET NULL,
    created_by uuid NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    published_by uuid REFERENCES public.profiles(id) ON DELETE SET NULL,
    published_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_schedule_plan_dates CHECK (learning_start_date < exam_date)
);
CREATE UNIQUE INDEX ux_schedule_plan_current_path
    ON public.syllabus_schedule_plans (cohort, learning_path)
    WHERE is_current;
CREATE INDEX ix_schedule_plan_version
    ON public.syllabus_schedule_plans (syllabus_version_id, created_at DESC);

CREATE TRIGGER trg_syllabus_schedule_plans_updated_at
    BEFORE UPDATE ON public.syllabus_schedule_plans
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Draft entries are private and do not reserve a student-facing day until publication.
ALTER TABLE public.lesson_schedules
    DROP CONSTRAINT IF EXISTS lesson_schedules_status_check,
    DROP CONSTRAINT IF EXISTS ck_one_class_per_day_per_learning_path,
    ALTER COLUMN lesson_id DROP NOT NULL;
ALTER TABLE public.lesson_schedules
    ADD CONSTRAINT ck_lesson_schedules_status
        CHECK (status IN ('draft', 'scheduled', 'in_progress', 'completed', 'cancelled'));
ALTER TABLE public.lesson_schedules
    ADD COLUMN schedule_plan_id uuid
        REFERENCES public.syllabus_schedule_plans(id) ON DELETE CASCADE,
    ADD COLUMN syllabus_topic_id uuid
        REFERENCES public.published_syllabus_nodes(id) ON DELETE RESTRICT,
    ADD COLUMN subject_id uuid REFERENCES public.subjects(id) ON DELETE RESTRICT,
    ADD COLUMN activity_type text NOT NULL DEFAULT 'lesson'
        CHECK (activity_type IN ('lesson', 'topic', 'revision', 'mock_test')),
    ADD COLUMN title text,
    ADD COLUMN duration_minutes integer CHECK (duration_minutes IS NULL OR duration_minutes > 0),
    ADD COLUMN teacher_persona_id uuid
        REFERENCES public.ai_teacher_personas(id) ON DELETE SET NULL,
    ADD COLUMN preparation_due_date date,
    ADD CONSTRAINT ck_planned_schedule_has_title
        CHECK (schedule_plan_id IS NULL OR (lesson_id IS NULL AND title IS NOT NULL));
CREATE INDEX ix_schedules_plan ON public.lesson_schedules (schedule_plan_id, scheduled_date);
CREATE INDEX ix_schedules_syllabus_topic ON public.lesson_schedules (syllabus_topic_id);
CREATE INDEX ix_schedules_subject ON public.lesson_schedules (subject_id, scheduled_date);
CREATE INDEX ix_schedules_teacher_persona ON public.lesson_schedules (teacher_persona_id);

ALTER TABLE public.lesson_schedules
    ADD CONSTRAINT ck_one_class_per_day_per_learning_path
    EXCLUDE USING gist (learning_path WITH =, cohort WITH =, scheduled_date WITH =)
    WHERE (status NOT IN ('cancelled', 'draft'));

CREATE TABLE public.student_schedule_progress (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    schedule_entry_id uuid NOT NULL
        REFERENCES public.lesson_schedules(id) ON DELETE CASCADE,
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'completed')),
    completed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_student_schedule_progress UNIQUE (profile_id, schedule_entry_id)
);
CREATE INDEX ix_student_schedule_progress_profile
    ON public.student_schedule_progress (profile_id, updated_at DESC);

CREATE TRIGGER trg_student_schedule_progress_updated_at
    BEFORE UPDATE ON public.student_schedule_progress
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Replace legacy lesson-only visibility with published syllabus-backed schedule visibility.
DROP POLICY IF EXISTS schedules_select ON public.lesson_schedules;
DROP POLICY IF EXISTS schedules_teacher_write ON public.lesson_schedules;
DROP POLICY IF EXISTS schedules_admin_all ON public.lesson_schedules;
CREATE POLICY schedules_select ON public.lesson_schedules
    FOR SELECT TO authenticated USING (
        public.is_admin()
        OR (
            status <> 'draft'
            AND (
                (schedule_plan_id IS NOT NULL AND EXISTS (
                    SELECT 1 FROM public.syllabus_schedule_plans p
                    WHERE p.id = schedule_plan_id AND p.status = 'published' AND p.is_current
                ))
                OR (lesson_id IS NOT NULL AND EXISTS (
                    SELECT 1 FROM public.lessons l
                    WHERE l.id = lesson_id
                      AND (l.status = 'published' OR l.teacher_id = auth.uid()
                           OR public.teacher_is_assigned_to_subject(l.subject_id))
                ))
            )
        )
    );
CREATE POLICY schedules_teacher_write ON public.lesson_schedules
    FOR ALL TO authenticated
    USING (lesson_id IS NOT NULL AND public.can_edit_draft_lesson(lesson_id))
    WITH CHECK (lesson_id IS NOT NULL AND public.can_edit_draft_lesson(lesson_id));
CREATE POLICY schedules_admin_all ON public.lesson_schedules
    FOR ALL TO authenticated USING (public.is_admin()) WITH CHECK (public.is_admin());

ALTER TABLE public.ai_teacher_personas ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.syllabus_topic_dependencies ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.syllabus_schedule_plans ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_schedule_progress ENABLE ROW LEVEL SECURITY;

CREATE POLICY ai_teacher_personas_select ON public.ai_teacher_personas
    FOR SELECT TO authenticated USING (is_active OR public.is_admin());
CREATE POLICY ai_teacher_personas_admin_all ON public.ai_teacher_personas
    FOR ALL TO authenticated
    USING (public.can_manage_syllabus()) WITH CHECK (public.can_manage_syllabus());

CREATE POLICY topic_dependencies_select ON public.syllabus_topic_dependencies
    FOR SELECT TO authenticated USING (
        EXISTS (
            SELECT 1 FROM public.official_syllabus_versions v
            WHERE v.id = syllabus_version_id AND v.status = 'approved'
        )
    );
CREATE POLICY topic_dependencies_admin_all ON public.syllabus_topic_dependencies
    FOR ALL TO authenticated
    USING (public.can_manage_syllabus()) WITH CHECK (public.can_manage_syllabus());

CREATE POLICY schedule_plans_select ON public.syllabus_schedule_plans
    FOR SELECT TO authenticated USING (is_current OR public.is_admin());
CREATE POLICY schedule_plans_admin_all ON public.syllabus_schedule_plans
    FOR ALL TO authenticated
    USING (public.can_manage_syllabus()) WITH CHECK (public.can_manage_syllabus());

CREATE POLICY student_schedule_progress_own ON public.student_schedule_progress
    FOR ALL TO authenticated USING (profile_id = auth.uid()) WITH CHECK (profile_id = auth.uid());
CREATE POLICY student_schedule_progress_admin_select ON public.student_schedule_progress
    FOR SELECT TO authenticated USING (public.is_admin());

REVOKE ALL ON TABLE public.ai_teacher_personas, public.syllabus_topic_dependencies,
    public.syllabus_schedule_plans, public.student_schedule_progress
    FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.ai_teacher_personas, public.syllabus_topic_dependencies,
    public.syllabus_schedule_plans TO service_role;
GRANT ALL ON TABLE public.student_schedule_progress TO service_role;
GRANT SELECT ON TABLE public.ai_teacher_personas, public.syllabus_topic_dependencies,
    public.syllabus_schedule_plans, public.student_schedule_progress TO authenticated;
GRANT INSERT, UPDATE ON TABLE public.student_schedule_progress TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.lesson_schedules TO authenticated;

COMMIT;
