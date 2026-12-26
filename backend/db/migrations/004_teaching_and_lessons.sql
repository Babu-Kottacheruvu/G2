-- 004: Teachers, assignments, bilingual lessons, sections, references, progress and schedules.
BEGIN;

CREATE TABLE public.teachers (
    id uuid PRIMARY KEY REFERENCES public.profiles(id) ON DELETE CASCADE,
    bio text,
    bio_te text,
    qualification text,
    specialties text[] NOT NULL DEFAULT '{}',
    years_experience integer NOT NULL DEFAULT 0 CHECK (years_experience >= 0),
    hourly_rate numeric(10, 2) CHECK (hourly_rate >= 0),
    availability jsonb NOT NULL DEFAULT '{}'::jsonb,
    is_verified boolean NOT NULL DEFAULT false,
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'on_leave', 'inactive')),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX ix_teachers_status ON public.teachers (status, is_verified);
CREATE INDEX ix_teachers_specialties ON public.teachers USING gin (specialties);

CREATE TRIGGER trg_teachers_updated_at
    BEFORE UPDATE ON public.teachers
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.teacher_assignments (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    teacher_id uuid NOT NULL REFERENCES public.teachers(id) ON DELETE CASCADE,
    subject_id uuid NOT NULL REFERENCES public.subjects(id) ON DELETE CASCADE,
    cohort text NOT NULL DEFAULT 'default',
    role text NOT NULL DEFAULT 'primary' CHECK (role IN ('primary', 'secondary', 'reviewer')),
    academic_year integer NOT NULL CHECK (academic_year BETWEEN 2000 AND 2100),
    starts_on date,
    ends_on date,
    is_active boolean NOT NULL DEFAULT true,
    assigned_by uuid REFERENCES public.profiles(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (teacher_id, subject_id, cohort, academic_year),
    CHECK (ends_on IS NULL OR starts_on IS NULL OR ends_on >= starts_on)
);

CREATE INDEX ix_assignments_subject ON public.teacher_assignments (subject_id, is_active);
CREATE INDEX ix_assignments_teacher ON public.teacher_assignments (teacher_id, is_active);

CREATE TRIGGER trg_assignments_updated_at
    BEFORE UPDATE ON public.teacher_assignments
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.lessons (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    syllabus_topic_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    syllabus_version_id uuid NOT NULL,
    teacher_id uuid REFERENCES public.teachers(id) ON DELETE SET NULL,
    title text NOT NULL,
    title_te text,
    summary text,
    summary_te text,
    language text NOT NULL DEFAULT 'both' CHECK (language IN ('en', 'te', 'both')),
    difficulty text NOT NULL DEFAULT 'medium' CHECK (difficulty IN ('easy', 'medium', 'hard')),
    duration_minutes integer NOT NULL DEFAULT 30 CHECK (duration_minutes > 0),
    status text NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'pending_review', 'approved', 'published', 'rejected', 'archived')),
    approved_by uuid REFERENCES public.profiles(id),
    approved_at timestamptz,
    published_at timestamptz,
    created_by uuid REFERENCES public.profiles(id),
    deleted_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT fk_lessons_topic_subject
        FOREIGN KEY (subject_id, syllabus_topic_id)
        REFERENCES public.syllabus_topics (subject_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_lessons_subject_version
        FOREIGN KEY (syllabus_version_id, subject_id)
        REFERENCES public.subjects (syllabus_version_id, id)
        ON DELETE RESTRICT
);

-- Every lesson maps to at least one syllabus topic via NOT NULL syllabus_topic_id + composite FKs.
CREATE INDEX ix_lessons_published ON public.lessons (subject_id, syllabus_topic_id)
    WHERE status = 'published' AND deleted_at IS NULL;
CREATE INDEX ix_lessons_teacher ON public.lessons (teacher_id, updated_at DESC);
CREATE INDEX ix_lessons_status ON public.lessons (status, created_at DESC);
CREATE INDEX ix_lessons_topic ON public.lessons (syllabus_topic_id) WHERE deleted_at IS NULL;

CREATE TRIGGER trg_lessons_updated_at
    BEFORE UPDATE ON public.lessons
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.lesson_sections (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    lesson_id uuid NOT NULL REFERENCES public.lessons(id) ON DELETE CASCADE,
    language_code text NOT NULL CHECK (language_code IN ('en', 'te')),
    section_number integer NOT NULL CHECK (section_number > 0),
    title text NOT NULL,
    title_te text,
    content text,
    content_te text,
    section_type text NOT NULL DEFAULT 'text'
        CHECK (section_type IN ('text', 'video', 'audio', 'pdf', 'interactive', 'example')),
    media_url text,
    duration_minutes integer CHECK (duration_minutes > 0),
    sort_order integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (lesson_id, language_code, section_number)
);

CREATE INDEX ix_lesson_sections_lesson ON public.lesson_sections (lesson_id, language_code, sort_order);

CREATE TRIGGER trg_lesson_sections_updated_at
    BEFORE UPDATE ON public.lesson_sections
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.lesson_references (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    lesson_id uuid NOT NULL REFERENCES public.lessons(id) ON DELETE CASCADE,
    title text NOT NULL,
    authors text,
    source_type text NOT NULL DEFAULT 'book'
        CHECK (source_type IN ('book', 'notification_pdf', 'government_doc', 'website', 'video', 'other')),
    url text,
    isbn text,
    pages text,
    language_code text CHECK (language_code IN ('en', 'te')),
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX ix_lesson_references_lesson ON public.lesson_references (lesson_id);

CREATE TRIGGER trg_lesson_references_updated_at
    BEFORE UPDATE ON public.lesson_references
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.lesson_progress (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    lesson_id uuid NOT NULL REFERENCES public.lessons(id) ON DELETE CASCADE,
    section_id uuid REFERENCES public.lesson_sections(id) ON DELETE SET NULL,
    status text NOT NULL DEFAULT 'not_started'
        CHECK (status IN ('not_started', 'in_progress', 'completed')),
    percent_complete numeric(5, 2) NOT NULL DEFAULT 0 CHECK (percent_complete BETWEEN 0 AND 100),
    last_position_seconds integer NOT NULL DEFAULT 0 CHECK (last_position_seconds >= 0),
    started_at timestamptz,
    completed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- NULL section_id represents whole-lesson progress; COALESCE keeps the unique key strict.
CREATE UNIQUE INDEX ux_lesson_progress_key
    ON public.lesson_progress (profile_id, lesson_id, COALESCE(section_id, '00000000-0000-0000-0000-000000000000'::uuid));
CREATE INDEX ix_lesson_progress_profile ON public.lesson_progress (profile_id, status, updated_at DESC);

CREATE TRIGGER trg_lesson_progress_updated_at
    BEFORE UPDATE ON public.lesson_progress
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.lesson_schedules (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    lesson_id uuid NOT NULL REFERENCES public.lessons(id) ON DELETE CASCADE,
    cohort text NOT NULL,
    learning_path text NOT NULL,
    scheduled_date date NOT NULL,
    start_time time,
    end_time time,
    session_number integer NOT NULL DEFAULT 1 CHECK (session_number > 0),
    status text NOT NULL DEFAULT 'scheduled'
        CHECK (status IN ('scheduled', 'in_progress', 'completed', 'cancelled')),
    teacher_id uuid REFERENCES public.teachers(id) ON DELETE SET NULL,
    meeting_url text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (lesson_id, cohort, learning_path, scheduled_date, session_number),
    CHECK (end_time IS NULL OR start_time IS NULL OR end_time > start_time),
    -- One class per day within a learning path for a cohort; different cohorts may each have a session.
    CONSTRAINT ck_one_class_per_day_per_learning_path
        EXCLUDE USING gist (learning_path WITH =, cohort WITH =, scheduled_date WITH =)
        WHERE (status <> 'cancelled')
);

CREATE INDEX ix_schedules_date ON public.lesson_schedules (scheduled_date, start_time);
CREATE INDEX ix_schedules_teacher ON public.lesson_schedules (teacher_id, scheduled_date);

CREATE TRIGGER trg_schedules_updated_at
    BEFORE UPDATE ON public.lesson_schedules
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

COMMIT;
