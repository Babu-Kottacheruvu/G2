import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bookmark, CalendarDays, ExternalLink, Search } from 'lucide-react';
import { ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { currentAffairsService } from '../api/currentAffairsService';
import type { CurrentAffairEntry } from '../types';

const categories = [
  ['andhra_pradesh', 'Andhra Pradesh'],
  ['national', 'National affairs'],
  ['international', 'International'],
  ['economy', 'Economy'],
  ['science_technology', 'Science & technology'],
  ['environment', 'Environment'],
  ['government_schemes', 'Government schemes'],
  ['appointments', 'Appointments'],
  ['awards', 'Awards'],
  ['sports', 'Sports'],
] as const;

function categoryName(value: string) {
  return categories.find(([key]) => key === value)?.[1] ?? value;
}

export function StudentCurrentAffairsPage() {
  useDocumentTitle('Daily current affairs');
  const queryClient = useQueryClient();
  const [category, setCategory] = useState('');
  const [search, setSearch] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [showBookmarks, setShowBookmarks] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [language, setLanguage] = useState<'en' | 'te'>('en');
  const [answers, setAnswers] = useState<Record<string, 'A' | 'B' | 'C' | 'D'>>({});
  const [quizResult, setQuizResult] = useState<Awaited<
    ReturnType<typeof currentAffairsService.submitQuiz>
  > | null>(null);

  const listQuery = useQuery({
    queryKey: ['current-affairs', 'feed', category, search, startDate, endDate],
    enabled: !showBookmarks,
    queryFn: () =>
      currentAffairsService.list({
        ...(category ? { category } : {}),
        ...(search.trim() ? { q: search.trim() } : {}),
        ...(startDate ? { start_date: startDate } : {}),
        ...(endDate ? { end_date: endDate } : {}),
      }),
  });
  const bookmarksQuery = useQuery({
    queryKey: ['current-affairs', 'bookmarks'],
    queryFn: currentAffairsService.bookmarks,
    enabled: showBookmarks,
  });
  const articleQuery = useQuery({
    queryKey: ['current-affairs', 'article', selectedId],
    queryFn: () => currentAffairsService.get(selectedId ?? ''),
    enabled: Boolean(selectedId),
  });

  const bookmarkMutation = useMutation({
    mutationFn: ({ id, saved }: { id: string; saved: boolean }) =>
      currentAffairsService.saveBookmark(id, saved),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['current-affairs'] });
    },
  });
  const quizMutation = useMutation({
    mutationFn: () => currentAffairsService.submitQuiz(selectedId ?? '', answers),
    onSuccess: setQuizResult,
  });

  function selectArticle(entry: CurrentAffairEntry) {
    setSelectedId(entry.id);
    setAnswers({});
    setQuizResult(null);
  }

  const article = articleQuery.data;
  const allQuestionsAnswered = article
    ? article.questions.length > 0 && article.questions.every((question) => answers[question.id])
    : false;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-violet-700">
            Daily preparation
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950">
            Current affairs
          </h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600">
            Bilingual updates reviewed by the learning team, with source links and APPSC relevance.
          </p>
        </div>
        <div className="flex gap-2" aria-label="Article language">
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

      <section className="grid gap-3 rounded-xl border border-slate-200 bg-white p-4 md:grid-cols-2 xl:grid-cols-4">
        <label className="relative block">
          <span className="sr-only">Search current affairs</span>
          <Search className="absolute left-3 top-3 h-4 w-4 text-slate-400" aria-hidden="true" />
          <input
            value={search}
            onChange={(event) => { setSearch(event.target.value); }}
            placeholder="Search articles"
            className="min-h-10 w-full rounded-md border border-slate-300 pl-9 pr-3 text-sm"
          />
        </label>
        <label className="sr-only" htmlFor="ca-category">
          Filter by category
        </label>
        <select
          id="ca-category"
          value={category}
          onChange={(event) => { setCategory(event.target.value); }}
          className="min-h-10 rounded-md border border-slate-300 px-3 text-sm"
        >
          <option value="">All categories</option>
          {categories.map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
        <label className="flex items-center gap-2 text-xs font-medium text-slate-600">
          <CalendarDays className="h-4 w-4" aria-hidden="true" />
          <span className="sr-only">From date</span>
          <input
            type="date"
            value={startDate}
            onChange={(event) => { setStartDate(event.target.value); }}
            className="min-h-10 min-w-0 flex-1 rounded-md border border-slate-300 px-2 text-sm"
          />
        </label>
        <label className="flex items-center gap-2 text-xs font-medium text-slate-600">
          <span>To</span>
          <span className="sr-only">To date</span>
          <input
            type="date"
            value={endDate}
            onChange={(event) => { setEndDate(event.target.value); }}
            className="min-h-10 min-w-0 flex-1 rounded-md border border-slate-300 px-2 text-sm"
          />
        </label>
      </section>

      <div className="flex gap-2" role="tablist" aria-label="Current affairs view">
        {[
          { key: false, label: 'Latest articles' },
          { key: true, label: 'Saved articles' },
        ].map((tab) => (
          <button
            key={String(tab.key)}
            type="button"
            role="tab"
            aria-selected={showBookmarks === tab.key}
            onClick={() => { setShowBookmarks(tab.key); }}
            className={`min-h-9 rounded-md px-3 text-sm font-semibold ${
              showBookmarks === tab.key
                ? 'bg-slate-900 text-white'
                : 'border border-slate-300 bg-white text-slate-700'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(280px,0.8fr)_minmax(0,1.2fr)]">
        <section aria-label="Current affairs feed" className="space-y-3">
          {(showBookmarks ? bookmarksQuery.isPending : listQuery.isPending) ? (
            <LoadingState label={showBookmarks ? 'Loading saved articles...' : 'Loading verified articles...'} />
          ) : null}
          {(showBookmarks ? bookmarksQuery.isError : listQuery.isError) ? (
            <ErrorState
              title="Articles could not be loaded"
              message={
                showBookmarks
                  ? bookmarksQuery.error?.message ?? 'Saved articles could not be loaded.'
                  : listQuery.error?.message ?? 'Articles could not be loaded.'
              }
              onRetry={() =>
                void (showBookmarks ? bookmarksQuery.refetch() : listQuery.refetch())
              }
            />
          ) : null}
          {(showBookmarks ? bookmarksQuery.data?.items.length : listQuery.data?.items.length) === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-600">
              {showBookmarks
                ? 'You have not saved any current-affairs articles yet.'
                : 'No published articles match these filters.'}
            </div>
          ) : null}
          {(showBookmarks ? bookmarksQuery.data?.items : listQuery.data?.items)?.map((entry) => (
            <article
              key={entry.id}
              className={`rounded-xl border bg-white p-4 ${
                selectedId === entry.id ? 'border-violet-400 ring-1 ring-violet-200' : 'border-slate-200'
              }`}
            >
              <button
                type="button"
                onClick={() => { selectArticle(entry); }}
                className="block w-full text-left"
              >
                <span className="text-xs font-semibold uppercase tracking-wide text-violet-700">
                  {categoryName(entry.category)}
                </span>
                <h2 className="mt-1 font-semibold text-slate-950">
                  {language === 'te' ? entry.title_te ?? entry.title : entry.title}
                </h2>
                <p className="mt-2 line-clamp-3 text-sm leading-6 text-slate-600">
                  {language === 'te' ? entry.summary_te ?? entry.summary : entry.summary}
                </p>
                <span className="mt-3 block text-xs text-slate-500">{entry.published_on}</span>
              </button>
              <button
                type="button"
                aria-label={entry.is_bookmarked ? 'Remove bookmark' : 'Bookmark article'}
                aria-pressed={Boolean(entry.is_bookmarked)}
                onClick={() => { bookmarkMutation.mutate({ id: entry.id, saved: !entry.is_bookmarked }); }
                }
                className="mt-3 inline-flex min-h-9 items-center gap-2 rounded-md border border-slate-200 px-3 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                <Bookmark
                  className={`h-4 w-4 ${entry.is_bookmarked ? 'fill-amber-400 text-amber-600' : ''}`}
                  aria-hidden="true"
                />
                {entry.is_bookmarked ? 'Saved' : 'Save'}
              </button>
            </article>
          ))}
        </section>

        <section aria-label="Selected article" className="min-w-0">
          {!selectedId ? (
            <div className="flex min-h-64 items-center justify-center rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
              Select an article to read its explanation, sources, and practice questions.
            </div>
          ) : articleQuery.isPending ? (
            <LoadingState label="Loading article..." />
          ) : articleQuery.isError ? (
            <ErrorState
              title="Article could not be loaded"
              message={articleQuery.error.message}
              onRetry={() => void articleQuery.refetch()}
            />
          ) : article ? (
            <article className="space-y-5 rounded-xl border border-slate-200 bg-white p-5">
              <header className="border-b border-slate-100 pb-4">
                <span className="text-xs font-semibold uppercase tracking-wide text-violet-700">
                  {categoryName(article.category)} · {article.published_on}
                </span>
                <h2 className="mt-2 text-2xl font-semibold text-slate-950">
                  {language === 'te' ? article.title_te ?? article.title : article.title}
                </h2>
              </header>
              <p className="whitespace-pre-wrap text-sm leading-7 text-slate-700">
                {language === 'te' ? article.content_te ?? article.summary_te : article.content ?? article.summary}
              </p>
              <aside className="border-l-4 border-amber-400 bg-amber-50 p-4">
                <h3 className="text-xs font-bold uppercase tracking-wide text-amber-950">
                  APPSC relevance
                </h3>
                <p className="mt-1 text-sm leading-6 text-amber-950">{article.appsc_relevance}</p>
                {article.subject_title || article.topic_title ? (
                  <p className="mt-2 text-xs text-amber-900">
                    {article.subject_title}
                    {article.subject_title && article.topic_title ? ' · ' : ''}
                    {article.topic_title}
                  </p>
                ) : null}
              </aside>
              <section>
                <h3 className="font-semibold text-slate-900">Sources</h3>
                <ul className="mt-2 space-y-2">
                  {article.sources.map((source) => (
                    <li key={source.id ?? source.original_url} className="text-sm">
                      <a
                        href={source.original_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-2 font-medium text-violet-800 underline"
                      >
                        {source.publication_name} <ExternalLink className="h-3.5 w-3.5" />
                      </a>
                      <span className="ml-2 text-xs text-slate-500">
                        Published {source.source_published_on}
                      </span>
                    </li>
                  ))}
                </ul>
              </section>
              {article.questions.length ? (
                <section className="space-y-4 border-t border-slate-100 pt-4">
                  <h3 className="font-semibold text-slate-900">Practice questions</h3>
                  {article.questions.map((question, index) => (
                    <fieldset key={question.id} className="rounded-lg border border-slate-200 p-4">
                      <legend className="px-1 text-sm font-medium text-slate-900">
                        {index + 1}. {language === 'te' ? question.question_te : question.question}
                      </legend>
                      <div className="mt-2 grid gap-2">
                        {(['A', 'B', 'C', 'D'] as const).map((option) => (
                          <label key={option} className="flex min-h-9 items-start gap-2 text-sm">
                            <input
                              type="radio"
                              name={question.id}
                              checked={answers[question.id] === option}
                              disabled={Boolean(quizResult)}
                              onChange={() => { setAnswers((previous) => ({ ...previous, [question.id]: option })); }
                              }
                              className="mt-1"
                            />
                            <span>{option}. {question.options[option]}</span>
                          </label>
                        ))}
                      </div>
                      {quizResult?.results
                        .filter((result) => result.question_id === question.id)
                        .map((result) => (
                          <p key={result.question_id} className="mt-3 text-sm leading-6 text-slate-700">
                            {result.is_correct ? 'Correct.' : `Correct answer: ${result.correct_option_id}. `}
                            {language === 'te' ? result.explanation_te : result.explanation_en}
                          </p>
                        ))}
                    </fieldset>
                  ))}
                  {quizResult ? (
                    <p className="text-sm font-semibold text-emerald-800">
                      Score: {quizResult.score} of {quizResult.total}
                    </p>
                  ) : (
                    <>
                      {!allQuestionsAnswered ? (
                        <p className="text-sm text-slate-600">Answer every question to submit.</p>
                      ) : null}
                      <button
                        type="button"
                        disabled={quizMutation.isPending || !allQuestionsAnswered}
                        onClick={() => { quizMutation.mutate(); }}
                        className="min-h-10 rounded-md bg-violet-700 px-4 text-sm font-semibold text-white disabled:opacity-50"
                      >
                        {quizMutation.isPending ? 'Checking…' : 'Submit answers'}
                      </button>
                    </>
                  )}
                  {quizMutation.isError ? (
                    <p role="alert" className="text-sm text-red-700">{quizMutation.error.message}</p>
                  ) : null}
                </section>
              ) : null}
            </article>
          ) : null}
        </section>
      </div>
    </div>
  );
}
