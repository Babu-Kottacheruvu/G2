-- 005: Quizzes, protected answer keys, attempts/answers, and mock examinations.
BEGIN;

CREATE TABLE public.quizzes (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    subject_id uuid NOT NULL REFERENCES public.subjects(id) ON DELETE RESTRICT,
    topic_id uuid REFERENCES public.syllabus_topics(id) ON DELETE SET NULL,
    lesson_id uuid REFERENCES public.lessons(id) ON DELETE SET NULL,
    teacher_id uuid REFERENCES public.teachers(id) ON DELETE SET NULL,
    title text NOT NULL,
    title_te text,
    description text,
    instructions text,
    language text NOT NULL DEFAULT 'both' CHECK (language IN ('en', 'te', 'both')),
    quiz_type text NOT NULL DEFAULT 'practice'
        CHECK (quiz_type IN ('practice', 'chapter_test', 'revision', 'mock_section')),
    difficulty text NOT NULL DEFAULT 'medium' CHECK (difficulty IN ('easy', 'medium', 'hard')),
    time_limit_minutes integer CHECK (time_limit_minutes > 0),
    passing_score numeric(5, 2) CHECK (passing_score BETWEEN 0 AND 100),
    max_attempts integer NOT NULL DEFAULT 3 CHECK (max_attempts > 0),
    status text NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'pending_review', 'approved', 'published', 'archived')),
    approved_by uuid REFERENCES public.profiles(id),
    approved_at timestamptz,
    published_at timestamptz,
    created_by uuid REFERENCES public.profiles(id),
    deleted_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (status <> 'published' OR published_at IS NOT NULL)
);

CREATE INDEX ix_quizzes_published ON public.quizzes (subject_id, status)
    WHERE status = 'published' AND deleted_at IS NULL;
CREATE INDEX ix_quizzes_topic ON public.quizzes (topic_id) WHERE deleted_at IS NULL;
CREATE INDEX ix_quizzes_teacher ON public.quizzes (teacher_id, updated_at DESC);

CREATE TRIGGER trg_quizzes_updated_at
    BEFORE UPDATE ON public.quizzes
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.questions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    quiz_id uuid NOT NULL REFERENCES public.quizzes(id) ON DELETE CASCADE,
    question_number integer NOT NULL CHECK (question_number > 0),
    prompt text NOT NULL,
    prompt_te text,
    question_type text NOT NULL DEFAULT 'single_choice'
        CHECK (question_type IN ('single_choice', 'multiple_choice', 'true_false', 'match_the_pair', 'assertion_reason')),
    difficulty text NOT NULL DEFAULT 'medium' CHECK (difficulty IN ('easy', 'medium', 'hard')),
    marks numeric(5, 2) NOT NULL DEFAULT 1 CHECK (marks > 0),
    negative_marks numeric(5, 2) NOT NULL DEFAULT 0 CHECK (negative_marks >= 0),
    language_code text NOT NULL DEFAULT 'en' CHECK (language_code IN ('en', 'te')),
    is_active boolean NOT NULL DEFAULT true,
    deleted_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (quiz_id, question_number)
);

CREATE INDEX ix_questions_quiz ON public.questions (quiz_id, question_number)
    WHERE is_active AND deleted_at IS NULL;

CREATE TRIGGER trg_questions_updated_at
    BEFORE UPDATE ON public.questions
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- SECURITY: is_correct is never SELECTable by anon/authenticated (see 008_grants_and_security.sql).
CREATE TABLE public.question_options (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    question_id uuid NOT NULL REFERENCES public.questions(id) ON DELETE CASCADE,
    option_number integer NOT NULL CHECK (option_number > 0),
    label text NOT NULL,
    option_text text NOT NULL,
    option_text_te text,
    is_correct boolean NOT NULL DEFAULT false,
    display_order integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (question_id, option_number)
);

CREATE INDEX ix_question_options_question ON public.question_options (question_id, display_order);

CREATE TRIGGER trg_question_options_updated_at
    BEFORE UPDATE ON public.question_options
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- SECURITY: answer_key is never SELECTable by anon/authenticated (see 008_grants_and_security.sql).
CREATE TABLE public.question_explanations (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    question_id uuid NOT NULL UNIQUE REFERENCES public.questions(id) ON DELETE CASCADE,
    answer_key text NOT NULL,
    explanation_text text,
    explanation_text_te text,
    reference_url text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TRIGGER trg_question_explanations_updated_at
    BEFORE UPDATE ON public.question_explanations
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- SECURITY: score/percentage/is_passed/grading_locked are not UPDATEable by authenticated users.
CREATE TABLE public.quiz_attempts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    quiz_id uuid NOT NULL REFERENCES public.quizzes(id) ON DELETE CASCADE,
    profile_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    attempt_number integer NOT NULL CHECK (attempt_number > 0),
    started_at timestamptz NOT NULL DEFAULT now(),
    submitted_at timestamptz,
    time_spent_seconds integer NOT NULL DEFAULT 0 CHECK (time_spent_seconds >= 0),
    score numeric(6, 2) NOT NULL DEFAULT 0 CHECK (score >= 0),
    max_score numeric(6, 2) NOT NULL DEFAULT 0 CHECK (max_score >= 0),
    percentage numeric(5, 2) CHECK (percentage BETWEEN 0 AND 100),
    is_passed boolean,
    status text NOT NULL DEFAULT 'in_progress'
        CHECK (status IN ('in_progress', 'submitted', 'graded', 'abandoned')),
    grading_locked boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (quiz_id, profile_id, attempt_number),
    CHECK (submitted_at IS NULL OR submitted_at >= started_at)
);

CREATE INDEX ix_attempts_profile ON public.quiz_attempts (profile_id, started_at DESC);
CREATE INDEX ix_attempts_quiz ON public.quiz_attempts (quiz_id, status);

CREATE TRIGGER trg_quiz_attempts_updated_at
    BEFORE UPDATE ON public.quiz_attempts
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- SECURITY: is_correct and marks_awarded are not INSERTable/UPDATEable by authenticated users.
CREATE TABLE public.student_answers (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    quiz_attempt_id uuid NOT NULL REFERENCES public.quiz_attempts(id) ON DELETE CASCADE,
    question_id uuid NOT NULL REFERENCES public.questions(id) ON DELETE CASCADE,
    selected_option_ids uuid[] NOT NULL DEFAULT '{}'::uuid[],
    is_correct boolean,
    marks_awarded numeric(6, 2) CHECK (marks_awarded IS NULL OR marks_awarded >= 0),
    answered_at timestamptz NOT NULL DEFAULT now(),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (quiz_attempt_id, question_id)
);

CREATE INDEX ix_student_answers_attempt ON public.student_answers (quiz_attempt_id);

CREATE TRIGGER trg_student_answers_updated_at
    BEFORE UPDATE ON public.student_answers
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.mock_exams (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    syllabus_version_id uuid NOT NULL REFERENCES public.syllabus_versions(id) ON DELETE RESTRICT,
    subject_id uuid REFERENCES public.subjects(id) ON DELETE SET NULL,
    title text NOT NULL,
    title_te text,
    description text,
    exam_type text NOT NULL DEFAULT 'prelims'
        CHECK (exam_type IN ('prelims', 'mains', 'sectional', 'full_length')),
    language text NOT NULL DEFAULT 'both' CHECK (language IN ('en', 'te', 'both')),
    duration_minutes integer NOT NULL CHECK (duration_minutes > 0),
    total_marks numeric(7, 2) NOT NULL CHECK (total_marks > 0),
    negative_marking_ratio numeric(4, 2) NOT NULL DEFAULT 0 CHECK (negative_marking_ratio BETWEEN 0 AND 1),
    scheduled_from timestamptz,
    scheduled_to timestamptz,
    status text NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'pending_review', 'published', 'archived')),
    published_at timestamptz,
    created_by uuid REFERENCES public.profiles(id),
    deleted_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (scheduled_to IS NULL OR scheduled_from IS NULL OR scheduled_to >= scheduled_from)
);

CREATE INDEX ix_mock_exams_published ON public.mock_exams (syllabus_version_id, scheduled_from DESC)
    WHERE status = 'published' AND deleted_at IS NULL;

CREATE TRIGGER trg_mock_exams_updated_at
    BEFORE UPDATE ON public.mock_exams
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.mock_exam_sections (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    mock_exam_id uuid NOT NULL REFERENCES public.mock_exams(id) ON DELETE CASCADE,
    section_number integer NOT NULL CHECK (section_number > 0),
    name text NOT NULL,
    name_te text,
    question_count integer NOT NULL CHECK (question_count > 0),
    duration_minutes integer NOT NULL CHECK (duration_minutes > 0),
    marks_per_question numeric(5, 2) NOT NULL CHECK (marks_per_question > 0),
    negative_marks numeric(5, 2) NOT NULL DEFAULT 0 CHECK (negative_marks >= 0),
    instructions text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (mock_exam_id, section_number)
);

CREATE TRIGGER trg_mock_exam_sections_updated_at
    BEFORE UPDATE ON public.mock_exam_sections
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

COMMIT;
