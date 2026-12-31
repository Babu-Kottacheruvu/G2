import { apiClient } from '@/services';

const BASE = '/doubt';

export interface DoubtSource {
  source_type: 'lesson' | 'reference';
  source_id: string;
  title: string;
  section: string;
  page_numbers: number[];
  url: string | null;
  subject_name: string | null;
  topic_name: string | null;
}

export interface DoubtMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  language: 'en' | 'te';
  subject_name: string | null;
  topic_name: string | null;
  example: string | null;
  related_topics: string[];
  sources: DoubtSource[];
  created_at: string;
}

export interface DoubtConversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export const doubtAssistantService = {
  ask: (payload: {
    question: string;
    language: 'en' | 'te';
    conversation_id?: string;
  }) =>
    apiClient.post<{
      conversation_id: string;
      answer: string;
      answer_en: string;
      answer_te: string;
      example: string;
      subject: { id: string | null; name: string | null };
      topic: { id: string | null; name: string | null };
      related_topics: string[];
      sources: DoubtSource[];
      confidence: number;
      grounded: boolean;
    }>(`${BASE}/ask`, payload),
  conversations: () =>
    apiClient.get<{ conversations: DoubtConversation[] }>(`${BASE}/conversations`),
  history: (id: string) =>
    apiClient.get<{
      conversation: { id: string; title: string };
      messages: DoubtMessage[];
    }>(`${BASE}/conversations/${encodeURIComponent(id)}`),
  deleteConversation: (id: string) =>
    apiClient.delete(`${BASE}/conversations/${encodeURIComponent(id)}`),
  suggestions: () =>
    apiClient.get<{
      suggestions: { topic_id: string; topic: string; subject: string; question: string }[];
    }>(`${BASE}/suggestions`),
};
