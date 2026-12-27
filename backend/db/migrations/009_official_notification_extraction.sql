-- 009: Official APPSC notification uploads, PDF extraction, human-reviewed syllabus
-- drafts, versioned publications, and canonical syllabus mirror columns/tables.
BEGIN;

CREATE TABLE public.official_notifications (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    notification_number text,
    notification_date date,
    examination_name text,
    exam_year integer,
    issuing_authority text NOT NULL DEFAULT 'APPSC',
    title text NOT NULL,
    original_filename text NOT NULL,
    storage_bucket text NOT NULL,
    storage_path text NOT NULL,
    file_size_bytes integer NOT NULL CHECK (file_size_bytes > 0),
    file_sha256 char(64) NOT NULL,
    page_count integer NOT NULL DEFAULT 0 CHECK (page_count >= 0),
    status text NOT NULL DEFAULT 'uploaded'
        CHECK (status IN ('uploaded', 'extracting', 'extracted', 'needs_review', 'approved', 'rejected')),
    revision_of_id uuid REFERENCES public.official_notifications(id) ON DELETE SET NULL,
    rejection_reason text,
    uploaded_by uuid NOT NULL REFERENCES public.profiles(id),
    reviewed_by uuid REFERENCES public.profiles(id),
    reviewed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX ix_official_notifications_status ON public.official_notifications (status, created_at DESC);
CREATE INDEX ix_official_notifications_number ON public.official_notifications (notification_number);
CREATE TRIGGER trg_official_notifications_updated_at
    BEFORE UPDATE ON public.official_notifications
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.official_notification_pages (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    notification_id uuid NOT NULL REFERENCES public.official_notifications(id) ON DELETE CASCADE,
    page_number integer NOT NULL CHECK (page_number > 0),
    raw_text text NOT NULL DEFAULT '',
    normalized_text text NOT NULL DEFAULT '',
    manual_transcription text,
    extraction_method text NOT NULL CHECK (extraction_method IN ('text', 'ocr', 'hybrid', 'unreadable')),
    is_readable boolean NOT NULL DEFAULT true,
    char_count integer NOT NULL DEFAULT 0 CHECK (char_count >= 0),
    warnings jsonb NOT NULL DEFAULT '[]'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (notification_id, page_number)
);

CREATE INDEX ix_official_pages_notification ON public.official_notification_pages (notification_id, page_number);
CREATE TRIGGER trg_official_pages_updated_at
    BEFORE UPDATE ON public.official_notification_pages
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.extraction_runs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    notification_id uuid NOT NULL REFERENCES public.official_notifications(id) ON DELETE CASCADE,
    status text NOT NULL CHECK (status IN ('running', 'completed', 'failed')),
    stage text NOT NULL,
    progress_percent integer NOT NULL DEFAULT 0 CHECK (progress_percent BETWEEN 0 AND 100),
    classifier_model text,
    pages_processed integer NOT NULL DEFAULT 0,
    error_message text,
    summary jsonb,
    started_at timestamptz NOT NULL DEFAULT now(),
    completed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX ix_extraction_runs_notification ON public.extraction_runs (notification_id, started_at DESC);
CREATE TRIGGER trg_extraction_runs_updated_at
    BEFORE UPDATE ON public.extraction_runs
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Editable, stable-ID hierarchy for a single notification extraction:
-- notification -> stage -> paper -> subject -> unit -> topic -> subtopic
CREATE TABLE public.syllabus_nodes (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    notification_id uuid NOT NULL REFERENCES public.official_notifications(id) ON DELETE CASCADE,
    parent_id uuid REFERENCES public.syllabus_nodes(id) ON DELETE CASCADE,
    node_type text NOT NULL CHECK (node_type IN ('stage', 'paper', 'subject', 'unit', 'topic', 'subtopic')),
    code text NOT NULL,
    title text NOT NULL,
    official_wording text NOT NULL,
    source_pages jsonb NOT NULL DEFAULT '[]'::jsonb,
    source_excerpt text NOT NULL DEFAULT '',
    display_order integer NOT NULL DEFAULT 0,
    marks numeric(8, 2),
    duration_minutes integer,
    negative_marking text,
    metadata jsonb,
    is_ambiguous boolean NOT NULL DEFAULT false,
    ambiguity_note text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (notification_id, node_type, code),
    CHECK (parent_id IS NOT NULL OR node_type = 'stage')
);

CREATE INDEX ix_syllabus_nodes_notification ON public.syllabus_nodes (notification_id, node_type, display_order);
CREATE INDEX ix_syllabus_nodes_parent ON public.syllabus_nodes (parent_id);
CREATE TRIGGER trg_syllabus_nodes_updated_at
    BEFORE UPDATE ON public.syllabus_nodes
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.extraction_warnings (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    notification_id uuid NOT NULL REFERENCES public.official_notifications(id) ON DELETE CASCADE,
    severity text NOT NULL CHECK (severity IN ('info', 'warning', 'critical')),
    code text NOT NULL,
    message text NOT NULL,
    page_numbers jsonb NOT NULL DEFAULT '[]'::jsonb,
    node_id uuid,
    is_resolved boolean NOT NULL DEFAULT false,
    resolved_by uuid REFERENCES public.profiles(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX ix_extraction_warnings_notification ON public.extraction_warnings (notification_id, is_resolved);
CREATE TRIGGER trg_extraction_warnings_updated_at
    BEFORE UPDATE ON public.extraction_warnings
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.official_syllabus_versions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    version_code text NOT NULL UNIQUE,
    notification_id uuid NOT NULL REFERENCES public.official_notifications(id) ON DELETE RESTRICT,
    title text NOT NULL,
    notification_number text,
    notification_date date,
    examination_name text,
    exam_year integer,
    negative_marking_rules jsonb NOT NULL DEFAULT '[]'::jsonb,
    status text NOT NULL DEFAULT 'approved' CHECK (status IN ('approved', 'archived')),
    is_current boolean NOT NULL DEFAULT false,
    approved_by uuid NOT NULL REFERENCES public.profiles(id),
    approved_at timestamptz NOT NULL DEFAULT now(),
    published_at timestamptz NOT NULL DEFAULT now(),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX ux_official_syllabus_versions_current
    ON public.official_syllabus_versions (is_current) WHERE is_current;
CREATE INDEX ix_official_syllabus_versions_number
    ON public.official_syllabus_versions (notification_number, published_at DESC);
CREATE TRIGGER trg_official_syllabus_versions_updated_at
    BEFORE UPDATE ON public.official_syllabus_versions
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.published_syllabus_nodes (
    id uuid PRIMARY KEY,
    version_id uuid NOT NULL REFERENCES public.official_syllabus_versions(id) ON DELETE CASCADE,
    parent_id uuid REFERENCES public.published_syllabus_nodes(id) ON DELETE CASCADE,
    node_type text NOT NULL CHECK (node_type IN ('stage', 'paper', 'subject', 'unit', 'topic', 'subtopic')),
    code text NOT NULL,
    title text NOT NULL,
    official_wording text NOT NULL,
    source_pages jsonb NOT NULL DEFAULT '[]'::jsonb,
    source_excerpt text NOT NULL DEFAULT '',
    display_order integer NOT NULL DEFAULT 0,
    marks numeric(8, 2),
    duration_minutes integer,
    negative_marking text,
    metadata jsonb,
    is_ambiguous boolean NOT NULL DEFAULT false,
    ambiguity_note text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (version_id, node_type, code),
    CHECK (parent_id IS NOT NULL OR node_type = 'stage')
);

CREATE INDEX ix_published_nodes_version ON public.published_syllabus_nodes (version_id, node_type, display_order);
CREATE INDEX ix_published_nodes_parent ON public.published_syllabus_nodes (parent_id);
CREATE TRIGGER trg_published_nodes_updated_at
    BEFORE UPDATE ON public.published_syllabus_nodes
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Canonical syllabus mirror extensions (stages, papers, subtopics + source provenance).
CREATE TABLE public.syllabus_stages (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    syllabus_version_id uuid NOT NULL REFERENCES public.syllabus_versions(id) ON DELETE CASCADE,
    code text NOT NULL,
    name text NOT NULL,
    source_pages jsonb NOT NULL DEFAULT '[]'::jsonb,
    display_order integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (syllabus_version_id, code),
    UNIQUE (syllabus_version_id, id)
);

CREATE TABLE public.syllabus_papers (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    stage_id uuid NOT NULL REFERENCES public.syllabus_stages(id) ON DELETE CASCADE,
    syllabus_version_id uuid NOT NULL REFERENCES public.syllabus_versions(id) ON DELETE CASCADE,
    code text NOT NULL,
    name text NOT NULL,
    marks numeric(8, 2),
    duration_minutes integer,
    negative_marking text,
    source_pages jsonb NOT NULL DEFAULT '[]'::jsonb,
    display_order integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (stage_id, code),
    UNIQUE (syllabus_version_id, id),
    CONSTRAINT fk_papers_stage_version
        FOREIGN KEY (syllabus_version_id, stage_id)
        REFERENCES public.syllabus_stages (syllabus_version_id, id)
        ON DELETE CASCADE
);

-- Required by the composite FK from syllabus_subtopics to syllabus_topics.
ALTER TABLE public.syllabus_topics
    ADD CONSTRAINT uq_topics_version_id UNIQUE (syllabus_version_id, id);

CREATE TABLE public.syllabus_subtopics (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    topic_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    syllabus_version_id uuid NOT NULL,
    subtopic_number integer NOT NULL CHECK (subtopic_number > 0),
    code text NOT NULL,
    title text NOT NULL,
    official_wording text NOT NULL,
    source_pages jsonb NOT NULL DEFAULT '[]'::jsonb,
    source_excerpt text NOT NULL DEFAULT '',
    is_ambiguous boolean NOT NULL DEFAULT false,
    ambiguity_note text,
    deleted_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (topic_id, subtopic_number),
    UNIQUE (topic_id, code),
    CONSTRAINT fk_subtopics_topic_version
        FOREIGN KEY (syllabus_version_id, topic_id)
        REFERENCES public.syllabus_topics (syllabus_version_id, id)
        ON DELETE CASCADE,
    CONSTRAINT fk_subtopics_topic_subject
        FOREIGN KEY (subject_id, topic_id)
        REFERENCES public.syllabus_topics (subject_id, id)
        ON DELETE CASCADE
);

ALTER TABLE public.syllabus_versions
    ADD COLUMN official_notification_id uuid REFERENCES public.official_notifications(id),
    ADD COLUMN notification_number text,
    ADD COLUMN notification_date date,
    ADD COLUMN examination_name text,
    ADD COLUMN negative_marking_rules jsonb NOT NULL DEFAULT '[]'::jsonb;

ALTER TABLE public.subjects
    ADD COLUMN stage_id uuid REFERENCES public.syllabus_stages(id),
    ADD COLUMN paper_id uuid REFERENCES public.syllabus_papers(id),
    ADD COLUMN source_pages jsonb NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN official_wording text;

ALTER TABLE public.syllabus_units
    ADD COLUMN source_pages jsonb NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN official_wording text;

ALTER TABLE public.syllabus_topics
    ADD COLUMN source_pages jsonb NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN official_wording text,
    ADD COLUMN is_ambiguous boolean NOT NULL DEFAULT false,
    ADD COLUMN ambiguity_note text;

CREATE TRIGGER trg_syllabus_stages_updated_at
    BEFORE UPDATE ON public.syllabus_stages
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_syllabus_papers_updated_at
    BEFORE UPDATE ON public.syllabus_papers
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_syllabus_subtopics_updated_at
    BEFORE UPDATE ON public.syllabus_subtopics
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ============================ RLS & privileges ============================
ALTER TABLE public.official_notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.official_notification_pages ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.extraction_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.syllabus_nodes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.extraction_warnings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.official_syllabus_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.published_syllabus_nodes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.syllabus_stages ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.syllabus_papers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.syllabus_subtopics ENABLE ROW LEVEL SECURITY;

DO $$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY[
        'official_notifications', 'official_notification_pages', 'extraction_runs',
        'syllabus_nodes', 'extraction_warnings', 'official_syllabus_versions',
        'published_syllabus_nodes', 'syllabus_stages', 'syllabus_papers', 'syllabus_subtopics'
    ] LOOP
        EXECUTE format('REVOKE ALL ON TABLE public.%I FROM PUBLIC, anon, authenticated', t);
        EXECUTE format('GRANT ALL ON TABLE public.%I TO service_role', t);
    END LOOP;
END
$$;

-- Only syllabus administrators may access extraction drafts and private document metadata.
CREATE POLICY official_notifications_admin_all ON public.official_notifications
    FOR ALL TO authenticated USING (public.can_manage_syllabus()) WITH CHECK (public.can_manage_syllabus());
CREATE POLICY official_pages_admin_all ON public.official_notification_pages
    FOR ALL TO authenticated USING (public.can_manage_syllabus()) WITH CHECK (public.can_manage_syllabus());
CREATE POLICY extraction_runs_admin_all ON public.extraction_runs
    FOR ALL TO authenticated USING (public.can_manage_syllabus()) WITH CHECK (public.can_manage_syllabus());
CREATE POLICY syllabus_nodes_admin_all ON public.syllabus_nodes
    FOR ALL TO authenticated USING (public.can_manage_syllabus()) WITH CHECK (public.can_manage_syllabus());
CREATE POLICY extraction_warnings_admin_all ON public.extraction_warnings
    FOR ALL TO authenticated USING (public.can_manage_syllabus()) WITH CHECK (public.can_manage_syllabus());

-- Published syllabus versions and nodes are readable by authenticated users once approved.
CREATE POLICY official_versions_select ON public.official_syllabus_versions
    FOR SELECT TO authenticated USING (status = 'approved');
CREATE POLICY official_versions_admin_all ON public.official_syllabus_versions
    FOR ALL TO authenticated USING (public.can_manage_syllabus()) WITH CHECK (public.can_manage_syllabus());
CREATE POLICY published_nodes_select ON public.published_syllabus_nodes
    FOR SELECT TO authenticated USING (
        EXISTS (SELECT 1 FROM public.official_syllabus_versions v
                 WHERE v.id = version_id AND v.status = 'approved')
    );
CREATE POLICY published_nodes_admin_all ON public.published_syllabus_nodes
    FOR ALL TO authenticated USING (public.can_manage_syllabus()) WITH CHECK (public.can_manage_syllabus());

-- Canonical mirror: same read/write boundaries as existing syllabus tables.
CREATE POLICY stages_select ON public.syllabus_stages
    FOR SELECT TO authenticated USING (
        public.is_admin() OR EXISTS (
            SELECT 1 FROM public.syllabus_versions v
             WHERE v.id = syllabus_version_id AND v.status IN ('approved', 'archived')
        )
    );
CREATE POLICY stages_admin_all ON public.syllabus_stages
    FOR ALL TO authenticated USING (public.can_manage_syllabus()) WITH CHECK (public.can_manage_syllabus());
CREATE POLICY papers_select ON public.syllabus_papers
    FOR SELECT TO authenticated USING (
        public.is_admin() OR EXISTS (
            SELECT 1 FROM public.syllabus_versions v
             WHERE v.id = syllabus_version_id AND v.status IN ('approved', 'archived')
        )
    );
CREATE POLICY papers_admin_all ON public.syllabus_papers
    FOR ALL TO authenticated USING (public.can_manage_syllabus()) WITH CHECK (public.can_manage_syllabus());
CREATE POLICY subtopics_select ON public.syllabus_subtopics
    FOR SELECT TO authenticated USING (
        public.is_admin() OR EXISTS (
            SELECT 1 FROM public.syllabus_versions v
             WHERE v.id = syllabus_version_id AND v.status = 'approved'
        )
    );
CREATE POLICY subtopics_admin_all ON public.syllabus_subtopics
    FOR ALL TO authenticated USING (public.can_manage_syllabus()) WITH CHECK (public.can_manage_syllabus());

-- Draft & publication tables grant administrator access, gated by RLS policies above.
GRANT ALL ON TABLE public.official_notifications, public.official_notification_pages,
    public.extraction_runs, public.syllabus_nodes, public.extraction_warnings,
    public.official_syllabus_versions, public.published_syllabus_nodes TO authenticated;

-- Canonical mirror tables: authenticated users read published versions; writes go through service_role.
GRANT SELECT ON public.syllabus_stages, public.syllabus_papers,
    public.syllabus_subtopics TO authenticated;

COMMIT;
