import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { BookOpen, MessageCircle, Plus, Send, Trash2 } from 'lucide-react';
import { ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { doubtAssistantService } from '../api/doubtAssistantService';

export function StudentDoubtAssistantPage() {
  useDocumentTitle('AI doubt assistant');
  const queryClient = useQueryClient();
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [question, setQuestion] = useState('');
  const [language, setLanguage] = useState<'en' | 'te'>('en');
  const conversationsQuery = useQuery({
    queryKey: ['doubt-assistant', 'conversations'],
    queryFn: doubtAssistantService.conversations,
  });
  const suggestionsQuery = useQuery({
    queryKey: ['doubt-assistant', 'suggestions'],
    queryFn: doubtAssistantService.suggestions,
  });
  const historyQuery = useQuery({
    queryKey: ['doubt-assistant', 'history', conversationId],
    queryFn: () => doubtAssistantService.history(conversationId ?? ''),
    enabled: Boolean(conversationId),
  });
  const askMutation = useMutation({
    mutationFn: (text: string) =>
      doubtAssistantService.ask({
        question: text,
        language,
        ...(conversationId ? { conversation_id: conversationId } : {}),
      }),
    onSuccess: (answer) => {
      setConversationId(answer.conversation_id);
      setQuestion('');
      void queryClient.invalidateQueries({ queryKey: ['doubt-assistant'] });
    },
  });
  const deleteMutation = useMutation({
    mutationFn: (id: string) => doubtAssistantService.deleteConversation(id),
    onSuccess: (_result, id) => {
      if (conversationId === id) setConversationId(null);
      void queryClient.invalidateQueries({ queryKey: ['doubt-assistant'] });
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    const trimmed = question.trim();
    if (trimmed.length >= 3 && !askMutation.isPending) askMutation.mutate(trimmed);
  }

  const messages = historyQuery.data?.messages ?? [];

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-violet-700">
            Grounded in approved lessons
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950">
            AI doubt assistant
          </h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600">
            Ask in English or Telugu. Answers include lesson/source references, and the assistant
            will say when approved material does not support an answer.
          </p>
        </div>
        <div className="flex gap-2">
          {(['en', 'te'] as const).map((code) => (
            <button
              key={code}
              type="button"
              onClick={() => { setLanguage(code); }}
              aria-pressed={language === code}
              className={`min-h-10 rounded-md border px-3 text-sm font-semibold ${
                language === code
                  ? 'border-violet-700 bg-violet-700 text-white'
                  : 'border-slate-300 bg-white text-slate-700'
              }`}
            >
              {code === 'en' ? 'English' : 'తెలుగు'}
            </button>
          ))}
        </div>
      </header>

      <div className="grid gap-5 lg:grid-cols-[260px_minmax(0,1fr)]">
        <aside className="space-y-4">
          <button
            type="button"
            onClick={() => { setConversationId(null); }}
            className="inline-flex min-h-10 w-full items-center justify-center gap-2 rounded-md bg-violet-700 px-3 text-sm font-semibold text-white"
          >
            <Plus className="h-4 w-4" aria-hidden="true" /> New conversation
          </button>
          <section className="rounded-xl border border-slate-200 bg-white p-3">
            <h2 className="flex items-center gap-2 px-2 py-2 text-sm font-semibold text-slate-900">
              <MessageCircle className="h-4 w-4 text-violet-700" aria-hidden="true" />
              Recent conversations
            </h2>
            {conversationsQuery.isPending ? (
              <p className="px-2 py-3 text-xs text-slate-500">Loading…</p>
            ) : conversationsQuery.isError ? (
              <p role="alert" className="px-2 py-3 text-xs text-red-700">
                {conversationsQuery.error.message}
              </p>
            ) : conversationsQuery.data.conversations.length === 0 ? (
              <p className="px-2 py-3 text-xs leading-5 text-slate-500">Your conversations appear here.</p>
            ) : (
              <ul className="space-y-1">
                {conversationsQuery.data.conversations.map((conversation) => (
                  <li key={conversation.id} className="flex items-center gap-1">
                    <button
                      type="button"
                      onClick={() => { setConversationId(conversation.id); }}
                      className={`min-h-9 min-w-0 flex-1 truncate rounded px-2 text-left text-xs ${
                        conversation.id === conversationId
                          ? 'bg-violet-50 font-semibold text-violet-900'
                          : 'text-slate-700 hover:bg-slate-50'
                      }`}
                    >
                      {conversation.title}
                    </button>
                    <button
                      type="button"
                      aria-label={`Delete ${conversation.title}`}
                      onClick={() => { deleteMutation.mutate(conversation.id); }}
                      className="rounded p-2 text-slate-500 hover:bg-red-50 hover:text-red-700"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
          {suggestionsQuery.data?.suggestions.length ? (
            <section className="rounded-xl border border-slate-200 bg-white p-3">
              <h2 className="flex items-center gap-2 px-2 py-2 text-sm font-semibold text-slate-900">
                <BookOpen className="h-4 w-4 text-emerald-700" aria-hidden="true" />
                Explore published topics
              </h2>
              <ul className="space-y-1">
                {suggestionsQuery.data.suggestions.map((suggestion) => (
                  <li key={suggestion.topic_id}>
                    <button
                      type="button"
                      onClick={() => { setQuestion(suggestion.question); }}
                      className="min-h-9 w-full rounded px-2 py-1 text-left text-xs leading-5 text-slate-700 hover:bg-slate-50"
                    >
                      <span className="block font-semibold">{suggestion.topic}</span>
                      <span className="text-slate-500">{suggestion.subject}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
        </aside>

        <section className="flex min-h-[65vh] flex-col overflow-hidden rounded-xl border border-slate-200 bg-white">
          <div className="flex-1 space-y-4 overflow-y-auto p-4 sm:p-6" aria-live="polite">
            {!conversationId ? (
              <div className="mx-auto max-w-xl py-10 text-center">
                <MessageCircle className="mx-auto h-10 w-10 text-violet-300" aria-hidden="true" />
                <h2 className="mt-4 text-lg font-semibold text-slate-900">What are you studying?</h2>
                <p className="mt-2 text-sm leading-6 text-slate-600">
                  Ask a question from the published syllabus. Retrieved references will be attached
                  to answers.
                </p>
              </div>
            ) : historyQuery.isPending ? (
              <LoadingState label="Loading conversation..." />
            ) : historyQuery.isError ? (
              <ErrorState
                title="Conversation could not be loaded"
                message={historyQuery.error.message}
                onRetry={() => void historyQuery.refetch()}
              />
            ) : messages.length === 0 ? (
              <p className="py-8 text-center text-sm text-slate-500">Ask your first question.</p>
            ) : (
              messages.map((message) => (
                <article
                  key={message.id}
                  className={`max-w-3xl rounded-xl p-4 ${
                    message.role === 'user'
                      ? 'ml-auto bg-violet-50 text-violet-950'
                      : 'mr-auto border border-slate-200 bg-white text-slate-800'
                  }`}
                >
                  <p className="whitespace-pre-wrap text-sm leading-7">{message.content}</p>
                  {message.subject_name || message.topic_name ? (
                    <p className="mt-3 text-xs font-medium text-violet-800">
                      {message.subject_name}
                      {message.subject_name && message.topic_name ? ' · ' : ''}
                      {message.topic_name}
                    </p>
                  ) : null}
                  {message.example ? (
                    <div className="mt-3 border-l-2 border-emerald-400 pl-3">
                      <p className="text-xs font-semibold uppercase tracking-wide text-emerald-800">
                        Example
                      </p>
                      <p className="mt-1 whitespace-pre-wrap text-sm leading-6">{message.example}</p>
                    </div>
                  ) : null}
                  {message.related_topics.length ? (
                    <p className="mt-2 text-xs text-slate-600">
                      Related topics: {message.related_topics.join(' · ')}
                    </p>
                  ) : null}
                  {message.sources.length ? (
                    <div className="mt-4 border-t border-slate-200 pt-3">
                      <p className="text-xs font-bold uppercase tracking-wide text-slate-600">
                        Retrieved references
                      </p>
                      <ul className="mt-2 space-y-2">
                        {message.sources.map((source) => (
                          <li
                            key={`${source.source_id}:${source.section}`}
                            className="text-xs leading-5 text-slate-600"
                          >
                            <span className="font-semibold text-slate-800">
                              {source.title} · {source.section}
                            </span>
                            {source.page_numbers.length ? (
                              <span> · page{source.page_numbers.length > 1 ? 's' : ''} {source.page_numbers.join(', ')}</span>
                            ) : null}
                            {source.url ? (
                              <a
                                className="ml-2 text-violet-800 underline"
                                href={source.url}
                                target="_blank"
                                rel="noreferrer"
                              >
                                Open source
                              </a>
                            ) : null}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : message.role === 'assistant' ? (
                    <p className="mt-3 text-xs text-amber-800">
                      No sufficiently relevant approved source was retrieved.
                    </p>
                  ) : null}
                </article>
              ))
            )}
            {askMutation.isPending ? (
              <div className="mr-auto rounded-lg bg-slate-50 px-4 py-3 text-sm text-slate-600">
                Searching approved lessons and preparing an answer…
              </div>
            ) : null}
            {askMutation.isError ? (
              <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-800">
                {askMutation.error.message}
              </p>
            ) : null}
          </div>
          <form onSubmit={submit} className="border-t border-slate-200 bg-slate-50 p-3 sm:p-4">
            <label htmlFor="doubt-question" className="sr-only">
              Ask a question
            </label>
            <div className="flex items-end gap-2">
              <textarea
                id="doubt-question"
                value={question}
                onChange={(event) => { setQuestion(event.target.value); }}
                maxLength={2000}
                rows={2}
                placeholder={language === 'te' ? 'మీ సందేహాన్ని అడగండి…' : 'Ask a syllabus question…'}
                className="min-h-12 flex-1 resize-y rounded-md border border-slate-300 bg-white p-3 text-sm leading-6"
              />
              <button
                type="submit"
                disabled={question.trim().length < 3 || askMutation.isPending}
                className="inline-flex min-h-11 items-center gap-2 rounded-md bg-violet-700 px-4 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Send className="h-4 w-4" aria-hidden="true" />
                <span className="hidden sm:inline">Ask</span>
              </button>
            </div>
            <p className="mt-2 text-xs text-slate-500">
              Only approved lessons and verified references are used for factual answers.
            </p>
          </form>
        </section>
      </div>
    </div>
  );
}
