-- 016: Approved-content RAG, student doubt history, and verified current affairs.
BEGIN;

CREATE EXTENSION IF NOT EXISTS vector;

ALTER TABLE public.current_affairs
    DROP CONSTRAINT IF EXISTS current_affairs_category_check,
    ADD COLUMN source_published_on date,
    ADD COLUMN appsc_relevance text NOT NULL DEFAULT '',
    ADD COLUMN subject_id uuid REFERENCES public.published_syllabus_nodes(id) ON DELETE SET NULL,
    ADD COLUMN topic_id uuid REFERENCES public.published_syllabus_nodes(id) ON DELETE SET NULL,
    ADD COLUMN workflow_state text NOT NULL DEFAULT 'DRAFT'
        CHECK (workflow_state IN (
            'DRAFT', 'AI_GENERATED', 'UNDER_REVIEW', 'VERIFIED', 'PUBLISHED', 'ARCHIVED'
        )),
    ADD COLUMN reviewed_by uuid REFERENCES public.profiles(id) ON DELETE SET NULL,
    ADD COLUMN verified_by uuid REFERENCES public.profiles(id) ON DELETE SET NULL,
    ADD COLUMN published_by uuid REFERENCES public.profiles(id) ON DELETE SET NULL,
    ADD COLUMN verified_at timestamptz;

ALTER TABLE public.current_affairs
    ADD CONSTRAINT ck_current_affairs_category CHECK (category IN (
        'andhra_pradesh', 'national', 'international', 'economy',
        'science_technology', 'environment', 'government_schemes',
        'appointments', 'awards', 'sports', 'state', 'science_tech', 'other'
    ));

UPDATE public.current_affairs
   SET workflow_state = CASE status
       WHEN 'published' THEN 'PUBLISHED'
       WHEN 'approved' THEN 'VERIFIED'
       WHEN 'pending_review' THEN 'UNDER_REVIEW'
       WHEN 'archived' THEN 'ARCHIVED'
       ELSE 'DRAFT'
   END;

CREATE INDEX ix_current_affairs_published_feed
    ON public.current_affairs (published_on DESC, category)
    WHERE workflow_state = 'PUBLISHED' AND deleted_at IS NULL;

CREATE TABLE public.current_affair_sources (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    current_affair_id uuid NOT NULL REFERENCES public.current_affairs(id) ON DELETE CASCADE,
    publication_name text NOT NULL,
    original_url text NOT NULL,
    source_published_on date NOT NULL,
    source_excerpt text,
    is_verified boolean NOT NULL DEFAULT false,
    verified_by uuid REFERENCES public.profiles(id) ON DELETE SET NULL,
    verified_at timestamptz,
    CONSTRAINT ck_current_affair_source_url CHECK (original_url ~ '^https?://')
);
CREATE INDEX ix_current_affair_sources_entry
    ON public.current_affair_sources (current_affair_id);
ALTER TABLE public.current_affair_sources ENABLE ROW LEVEL SECURITY;
CREATE POLICY current_affair_sources_published_read ON public.current_affair_sources
    FOR SELECT TO authenticated
    USING (EXISTS (
        SELECT 1 FROM public.current_affairs ca
         WHERE ca.id = current_affair_id AND ca.workflow_state = 'PUBLISHED'
           AND ca.deleted_at IS NULL
    ));
CREATE POLICY current_affair_sources_admin_all ON public.current_affair_sources
    FOR ALL TO authenticated USING (public.is_admin()) WITH CHECK (public.is_admin());
REVOKE ALL ON public.current_affair_sources FROM PUBLIC, anon, authenticated;
GRANT SELECT ON public.current_affair_sources TO authenticated;
GRANT ALL ON public.current_affair_sources TO service_role;

CREATE TABLE public.current_affair_mcqs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    current_affair_id uuid NOT NULL REFERENCES public.current_affairs(id) ON DELETE CASCADE,
    question text NOT NULL,
    question_te text,
    options jsonb NOT NULL,
    correct_option_id char(1) NOT NULL CHECK (correct_option_id IN ('A', 'B', 'C', 'D')),
    explanation_en text NOT NULL,
    explanation_te text NOT NULL,
    position integer NOT NULL DEFAULT 0,
    CONSTRAINT ck_current_affair_mcq_options CHECK (
        jsonb_typeof(options) = 'object'
        AND options ?& ARRAY['A', 'B', 'C', 'D']
    )
);
CREATE INDEX ix_current_affair_mcqs_entry ON public.current_affair_mcqs (current_affair_id, position);
ALTER TABLE public.current_affair_mcqs ENABLE ROW LEVEL SECURITY;
CREATE POLICY current_affair_mcqs_published_read ON public.current_affair_mcqs
    FOR SELECT TO authenticated
    USING (EXISTS (
        SELECT 1 FROM public.current_affairs ca
         WHERE ca.id = current_affair_id AND ca.workflow_state = 'PUBLISHED'
           AND ca.deleted_at IS NULL
    ));
CREATE POLICY current_affair_mcqs_admin_all ON public.current_affair_mcqs
    FOR ALL TO authenticated USING (public.is_admin()) WITH CHECK (public.is_admin());
REVOKE ALL ON public.current_affair_mcqs FROM PUBLIC, anon, authenticated;
GRANT SELECT ON public.current_affair_mcqs TO authenticated;
GRANT ALL ON public.current_affair_mcqs TO service_role;

CREATE TABLE public.current_affair_versions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    current_affair_id uuid NOT NULL REFERENCES public.current_affairs(id) ON DELETE CASCADE,
    version_number integer NOT NULL CHECK (version_number > 0),
    snapshot jsonb NOT NULL,
    workflow_state text NOT NULL,
    actor_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    action text NOT NULL,
    comments text,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (current_affair_id, version_number)
);
CREATE INDEX ix_current_affair_versions_history
    ON public.current_affair_versions (current_affair_id, version_number DESC);
ALTER TABLE public.current_affair_versions ENABLE ROW LEVEL SECURITY;
CREATE POLICY current_affair_versions_admin_read ON public.current_affair_versions
    FOR SELECT TO authenticated USING (public.is_admin());
REVOKE ALL ON public.current_affair_versions FROM PUBLIC, anon, authenticated;
GRANT SELECT ON public.current_affair_versions TO authenticated;
GRANT ALL ON public.current_affair_versions TO service_role;

CREATE TABLE public.knowledge_chunks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source_type text NOT NULL CHECK (source_type IN ('lesson', 'reference')),
    source_id uuid NOT NULL,
    lesson_id uuid REFERENCES public.generated_lessons(id) ON DELETE CASCADE,
    reference_id uuid REFERENCES public.approved_lesson_references(id) ON DELETE CASCADE,
    subject_id uuid REFERENCES public.published_syllabus_nodes(id) ON DELETE SET NULL,
    topic_id uuid REFERENCES public.published_syllabus_nodes(id) ON DELETE SET NULL,
    source_title text NOT NULL,
    section_key text NOT NULL,
    content text NOT NULL,
    page_numbers jsonb NOT NULL DEFAULT '[]'::jsonb,
    embedding_json jsonb NOT NULL,
    embedding_vector vector(384),
    content_hash char(64) NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_knowledge_chunk_source CHECK (
        (source_type = 'lesson' AND lesson_id = source_id AND reference_id IS NULL)
        OR (source_type = 'reference' AND reference_id = source_id AND lesson_id IS NULL)
    )
);
CREATE INDEX ix_knowledge_chunks_subject_topic ON public.knowledge_chunks (subject_id, topic_id);
CREATE INDEX ix_knowledge_chunks_vector
    ON public.knowledge_chunks USING hnsw (embedding_vector vector_cosine_ops)
    WHERE embedding_vector IS NOT NULL;
ALTER TABLE public.knowledge_chunks ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.knowledge_chunks FROM PUBLIC, anon, authenticated;
GRANT ALL ON public.knowledge_chunks TO service_role;

CREATE TABLE public.doubt_conversations (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    title varchar(180) NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    deleted_at timestamptz
);
CREATE INDEX ix_doubt_conversation_owner
    ON public.doubt_conversations (profile_id, updated_at DESC);
CREATE TRIGGER trg_doubt_conversations_updated_at
    BEFORE UPDATE ON public.doubt_conversations
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
ALTER TABLE public.doubt_conversations ENABLE ROW LEVEL SECURITY;
CREATE POLICY doubt_conversations_owner ON public.doubt_conversations
    FOR ALL TO authenticated USING (profile_id = auth.uid())
    WITH CHECK (profile_id = auth.uid());
REVOKE ALL ON public.doubt_conversations FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.doubt_conversations TO authenticated;
GRANT ALL ON public.doubt_conversations TO service_role;

CREATE TABLE public.doubt_messages (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id uuid NOT NULL REFERENCES public.doubt_conversations(id) ON DELETE CASCADE,
    role varchar(12) NOT NULL CHECK (role IN ('user', 'assistant')),
    content text NOT NULL,
    language char(2) NOT NULL CHECK (language IN ('en', 'te')),
    subject_id uuid REFERENCES public.published_syllabus_nodes(id) ON DELETE SET NULL,
    subject_name varchar(255),
    topic_id uuid REFERENCES public.published_syllabus_nodes(id) ON DELETE SET NULL,
    topic_name varchar(255),
    example text,
    related_topics jsonb NOT NULL DEFAULT '[]'::jsonb,
    sources jsonb NOT NULL DEFAULT '[]'::jsonb,
    confidence real,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_doubt_messages_conversation
    ON public.doubt_messages (conversation_id, created_at);
ALTER TABLE public.doubt_messages ENABLE ROW LEVEL SECURITY;
CREATE POLICY doubt_messages_owner ON public.doubt_messages
    FOR ALL TO authenticated USING (EXISTS (
        SELECT 1 FROM public.doubt_conversations dc
         WHERE dc.id = conversation_id AND dc.profile_id = auth.uid()
    )) WITH CHECK (EXISTS (
        SELECT 1 FROM public.doubt_conversations dc
         WHERE dc.id = conversation_id AND dc.profile_id = auth.uid()
    ));
REVOKE ALL ON public.doubt_messages FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.doubt_messages TO authenticated;
GRANT ALL ON public.doubt_messages TO service_role;

COMMIT;
