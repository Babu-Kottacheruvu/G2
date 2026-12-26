-- DEMONSTRATION RECORDS ONLY. Never apply this file to a production database.
-- Run explicitly with: python -m db.run_migrations --demo-seed
-- All UUIDs below are fixed, documented demo identifiers (prefix 9a000000-*).
BEGIN;

-- Local validation only: Supabase Auth normally creates auth.users rows itself.
DO $$
DECLARE
    v_has_meta boolean;
BEGIN
    SELECT EXISTS (
        SELECT 1 FROM information_schema.columns
         WHERE table_schema = 'auth' AND table_name = 'users' AND column_name = 'raw_user_meta_data'
    ) INTO v_has_meta;

    IF v_has_meta THEN
        INSERT INTO auth.users (id, email, raw_user_meta_data) VALUES
            ('9a000000-0000-4000-8000-000000000001', 'admin@example.com',
             '{"full_name": "Demo Administrator"}'::jsonb),
            ('9a000000-0000-4000-8000-000000000002', 'teacher@example.com',
             '{"full_name": "Demo Teacher"}'::jsonb),
            ('9a000000-0000-4000-8000-000000000003', 'student@example.com',
             '{"full_name": "Demo Student"}'::jsonb);
    ELSE
        INSERT INTO auth.users (id, email) VALUES
            ('9a000000-0000-4000-8000-000000000001', 'admin@example.com'),
            ('9a000000-0000-4000-8000-000000000002', 'teacher@example.com'),
            ('9a000000-0000-4000-8000-000000000003', 'student@example.com');
    END IF;
END
$$;

INSERT INTO public.profiles (id, role_id, email, full_name, preferred_language) VALUES
    ('9a000000-0000-4000-8000-000000000001', '11111111-1111-4111-8111-111111111113',
     'admin@example.com', 'Demo Administrator', 'en'),
    ('9a000000-0000-4000-8000-000000000002', '11111111-1111-4111-8111-111111111112',
     'teacher@example.com', 'Demo Teacher', 'en'),
    ('9a000000-0000-4000-8000-000000000003', '11111111-1111-4111-8111-111111111111',
     'student@example.com', 'Demo Student', 'en')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.teachers (id, bio, qualification, years_experience, is_verified, status) VALUES
    ('9a000000-0000-4000-8000-000000000002',
     'APPSC Group 2 polity and governance faculty.', 'M.A. Political Science', 8, true, 'active')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.syllabus_versions (
    id, code, title, exam_year, effective_from, status, approved_by, approved_at,
    published_at, is_current, created_by
) VALUES (
    '9a000000-0000-4000-8000-000000000010', 'APPSC-G2-2026',
    'APPSC Group 2 Prelims & Mains Syllabus (2026)', 2026, '2026-01-01',
    'approved', '9a000000-0000-4000-8000-000000000001', now(), now(), true,
    '9a000000-0000-4000-8000-000000000001'
)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.subjects (id, syllabus_version_id, code, name, name_te, paper_code, display_order) VALUES
    ('9a000000-0000-4000-8000-000000000020', '9a000000-0000-4000-8000-000000000010',
     'POL', 'General Studies - Polity', 'సాధారణ అధ్యయనం - రాజకీయాలు', 'PAPER-I', 1),
    ('9a000000-0000-4000-8000-000000000021', '9a000000-0000-4000-8000-000000000010',
     'HIS', 'General Studies - History', 'సాధారణ అధ్యయనం - చరిత్ర', 'PAPER-I', 2)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.syllabus_units (
    id, subject_id, syllabus_version_id, unit_number, code, title, title_te, weightage_percent
) VALUES (
    '9a000000-0000-4000-8000-000000000030', '9a000000-0000-4000-8000-000000000020',
    '9a000000-0000-4000-8000-000000000010', 1, 'POL-U1',
    'Constitutional Framework', 'రాజ్యాంగ చట్రం', 35.00
)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.syllabus_topics (
    id, unit_id, subject_id, syllabus_version_id, topic_number, code, title, title_te,
    difficulty, estimated_hours, is_high_yield
) VALUES
    ('9a000000-0000-4000-8000-000000000040', '9a000000-0000-4000-8000-000000000030',
     '9a000000-0000-4000-8000-000000000020', '9a000000-0000-4000-8000-000000000010',
     1, 'POL-T1', 'Fundamental Rights', 'మౌలిక హక్కులు', 'medium', 6.00, true),
    ('9a000000-0000-4000-8000-000000000041', '9a000000-0000-4000-8000-000000000030',
     '9a000000-0000-4000-8000-000000000020', '9a000000-0000-4000-8000-000000000010',
     2, 'POL-T2', 'Directive Principles of State Policy',
     'రాష్ట్ర విధాన నిర్దేశక సూత్రాలు', 'easy', 4.00, false)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.teacher_assignments (
    id, teacher_id, subject_id, cohort, academic_year, assigned_by
) VALUES (
    '9a000000-0000-4000-8000-000000000050', '9a000000-0000-4000-8000-000000000002',
    '9a000000-0000-4000-8000-000000000020', '2026-cohort-a', 2026,
    '9a000000-0000-4000-8000-000000000001'
)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.lessons (
    id, syllabus_topic_id, subject_id, syllabus_version_id, teacher_id,
    title, title_te, language, duration_minutes, status,
    approved_by, approved_at, published_at, created_by
) VALUES (
    '9a000000-0000-4000-8000-000000000060', '9a000000-0000-4000-8000-000000000040',
    '9a000000-0000-4000-8000-000000000020', '9a000000-0000-4000-8000-000000000010',
    '9a000000-0000-4000-8000-000000000002',
    'Fundamental Rights: Articles 12-18', 'మౌలిక హక్కులు: ఆర్టికల్స్ 12-18',
    'both', 45, 'published', '9a000000-0000-4000-8000-000000000001', now(), now(),
    '9a000000-0000-4000-8000-000000000002'
)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.lesson_sections (
    id, lesson_id, language_code, section_number, title, title_te, content, content_te,
    section_type, sort_order
) VALUES
    ('9a000000-0000-4000-8000-000000000070', '9a000000-0000-4000-8000-000000000060',
     'en', 1, 'Overview', NULL, 'Equality before law (Article 14).', NULL, 'text', 1),
    ('9a000000-0000-4000-8000-000000000071', '9a000000-0000-4000-8000-000000000060',
     'te', 1, 'పరిచయం', NULL, 'ఆర్టికల్ 14: చట్టం ముందు సమానత్వం.', NULL, 'text', 1)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.lesson_references (id, lesson_id, title, source_type) VALUES
    ('9a000000-0000-4000-8000-000000000080', '9a000000-0000-4000-8000-000000000060',
     'Constitution of India (Bare Act)', 'book')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.lesson_schedules (
    id, lesson_id, cohort, learning_path, scheduled_date, start_time, end_time, teacher_id
) VALUES (
    '9a000000-0000-4000-8000-000000000090', '9a000000-0000-4000-8000-000000000060',
    '2026-cohort-a', 'gs-paper-1', '2026-12-28', '10:00', '10:45',
    '9a000000-0000-4000-8000-000000000002'
)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.quizzes (
    id, subject_id, topic_id, lesson_id, teacher_id, title, time_limit_minutes,
    passing_score, status, approved_by, approved_at, published_at, created_by
) VALUES (
    '9a000000-0000-4000-8000-000000000100', '9a000000-0000-4000-8000-000000000020',
    '9a000000-0000-4000-8000-000000000040', '9a000000-0000-4000-8000-000000000060',
    '9a000000-0000-4000-8000-000000000002', 'Fundamental Rights - Practice Quiz',
    20, 60.00, 'published', '9a000000-0000-4000-8000-000000000001', now(), now(),
    '9a000000-0000-4000-8000-000000000002'
)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.questions (
    id, quiz_id, question_number, prompt, prompt_te, question_type, marks, negative_marks
) VALUES (
    '9a000000-0000-4000-8000-000000000110', '9a000000-0000-4000-8000-000000000100',
    1, 'Which Article guarantees equality before law?',
    'చట్టం ముందు సమానత్వాన్ని ఏ ఆర్టికల్ హామీ ఇస్తుంది?',
    'single_choice', 1.00, 0.25
)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.question_options (
    id, question_id, option_number, label, option_text, is_correct, display_order
) VALUES
    ('9a000000-0000-4000-8000-000000000120', '9a000000-0000-4000-8000-000000000110',
     1, 'A', 'Article 14', true, 1),
    ('9a000000-0000-4000-8000-000000000121', '9a000000-0000-4000-8000-000000000110',
     2, 'B', 'Article 19', false, 2),
    ('9a000000-0000-4000-8000-000000000122', '9a000000-0000-4000-8000-000000000110',
     3, 'C', 'Article 21', false, 3),
    ('9a000000-0000-4000-8000-000000000123', '9a000000-0000-4000-8000-000000000110',
     4, 'D', 'Article 32', false, 4)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.question_explanations (id, question_id, answer_key, explanation_text) VALUES
    ('9a000000-0000-4000-8000-000000000130', '9a000000-0000-4000-8000-000000000110',
     'A', 'Article 14 guarantees equality before law and equal protection of laws.')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.notifications (
    id, recipient_id, title, body, category, severity
) VALUES (
    '9a000000-0000-4000-8000-000000000140', '9a000000-0000-4000-8000-000000000003',
    '2026 Syllabus Published', 'The approved 2026 APPSC Group 2 syllabus is now available.',
    'syllabus', 'info'
)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.notification_syllabus_versions (notification_id, syllabus_version_id) VALUES
    ('9a000000-0000-4000-8000-000000000140', '9a000000-0000-4000-8000-000000000010')
ON CONFLICT DO NOTHING;

INSERT INTO public.mock_exams (
    id, syllabus_version_id, title, exam_type, duration_minutes, total_marks,
    status, published_at, created_by
) VALUES (
    '9a000000-0000-4000-8000-000000000150', '9a000000-0000-4000-8000-000000000010',
    'APPSC Group 2 Prelims Demo Mock', 'prelims', 120, 100.00,
    'published', now(), '9a000000-0000-4000-8000-000000000001'
)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.mock_exam_sections (
    id, mock_exam_id, section_number, name, question_count, duration_minutes, marks_per_question
) VALUES (
    '9a000000-0000-4000-8000-000000000151', '9a000000-0000-4000-8000-000000000150',
    1, 'General Studies - Paper I', 100, 120, 1.00
)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.current_affairs (
    id, title, summary, category, relevant_exam, source_name, published_on,
    status, approved_by, approved_at, published_at, created_by
) VALUES (
    '9a000000-0000-4000-8000-000000000160',
    'Demo Current Affairs Entry',
    'Demonstration record showing the bilingual current affairs pipeline.',
    'andhra_pradesh', 'both', 'Example Gazette', '2026-12-01',
    'published', '9a000000-0000-4000-8000-000000000001', now(), now(),
    '9a000000-0000-4000-8000-000000000001'
)
ON CONFLICT (id) DO NOTHING;

COMMIT;
