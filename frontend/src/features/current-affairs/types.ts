export type CurrentAffairsCategory =
  | 'andhra_pradesh'
  | 'national'
  | 'international'
  | 'economy'
  | 'science_technology'
  | 'environment'
  | 'government_schemes'
  | 'appointments'
  | 'awards'
  | 'sports';

export interface CurrentAffairSource {
  id?: string;
  publication_name: string;
  original_url: string;
  source_published_on: string;
  is_verified?: boolean;
  source_excerpt?: string;
}

export interface CurrentAffairQuestion {
  id: string;
  question: string;
  question_te: string;
  options: Record<'A' | 'B' | 'C' | 'D', string>;
  correct_option_id?: 'A' | 'B' | 'C' | 'D';
  explanation_en?: string;
  explanation_te?: string;
}

export interface CurrentAffairEntry {
  id: string;
  title: string;
  title_te: string | null;
  summary: string;
  summary_te: string | null;
  content: string | null;
  content_te: string | null;
  published_on: string;
  category: CurrentAffairsCategory;
  appsc_relevance: string;
  subject_id: string | null;
  topic_id: string | null;
  subject_title?: string | null;
  topic_title?: string | null;
  source_published_on: string | null;
  sources: CurrentAffairSource[];
  workflow_state: string;
  is_bookmarked?: boolean;
  questions: CurrentAffairQuestion[];
  created_by?: string | null;
  reviewed_by?: string | null;
  verified_by?: string | null;
  published_by?: string | null;
}

export interface CurrentAffairFilters {
  category?: string;
  start_date?: string;
  end_date?: string;
  q?: string;
  page?: number;
  page_size?: number;
}
