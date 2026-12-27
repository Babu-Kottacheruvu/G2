import { useMemo, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, Plus, Sparkles, UsersRound, X } from 'lucide-react';
import { EmptyState, ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { notificationService } from '@/services';
import { schedulingService } from '../api/schedulingService';
import type { TeacherPersona, TeacherPersonaPayload, TeachingDepth } from '../types';
import { getSubjects } from '../utils';

const depthLabels: Record<TeachingDepth, string> = {
  foundational: 'Foundational',
  intermediate: 'Intermediate',
  comprehensive: 'Comprehensive',
  'exam-focused': 'Exam-focused',
};

const blankForm = {
  subject_id: '',
  name: '',
  teaching_specialization: '',
  teaching_methodology: '',
  communication_style: '',
  teaching_depth: 'comprehensive' as TeachingDepth,
  recommended_lesson_minutes: 60,
  exam_preparation_expertise: '',
};

export function AdminTeachersPage() {
  useDocumentTitle('AI teacher personas');
  const queryClient = useQueryClient();
  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState(blankForm);
  const [notice, setNotice] = useState('');
  const syllabusQuery = useQuery({
    queryKey: ['syllabus', 'active'],
    queryFn: notificationService.getActiveSyllabus,
  });
  const teachersQuery = useQuery({
    queryKey: ['admin', 'teachers'],
    queryFn: schedulingService.listTeachers,
  });
  const teachers = teachersQuery.data ?? [];
  const subjects = useMemo(
    () => getSubjects(syllabusQuery.data?.hierarchy ?? []),
    [syllabusQuery.data?.hierarchy],
  );
  const subjectNames = useMemo(
    () => new Map(subjects.map((subject) => [subject.id, subject.title])),
    [subjects],
  );

  const saveMutation = useMutation({
    mutationFn: async () => {
      const payload: TeacherPersonaPayload = {
        name: form.name.trim(),
        teaching_specialization: form.teaching_specialization.trim(),
        teaching_methodology: form.teaching_methodology.trim(),
        communication_style: form.communication_style.trim(),
        language_capabilities: ['en', 'te'],
        teaching_depth: form.teaching_depth,
        recommended_lesson_minutes: form.recommended_lesson_minutes,
        exam_preparation_expertise: form.exam_preparation_expertise.trim(),
      };
      if (editingId) {
        const existing = teachers.find((teacher) => teacher.id === editingId);
        if (!existing) throw new Error('This AI teacher is no longer available.');
        return schedulingService.updateTeacher(editingId, {
          ...payload,
          subject_id: existing.subject_id,
          is_active: existing.is_active,
        });
      }
      return schedulingService.createTeacher({ ...payload, subject_id: form.subject_id });
    },
    onSuccess: async (teacher) => {
      await queryClient.invalidateQueries({ queryKey: ['admin', 'teachers'] });
      setNotice(`${teacher.name} ${editingId ? 'updated' : 'created'} successfully.`);
      closeForm();
    },
  });

  const statusMutation = useMutation({
    mutationFn: (teacher: TeacherPersona) =>
      schedulingService.updateTeacher(teacher.id, {
        subject_id: teacher.subject_id,
        name: teacher.name,
        teaching_specialization: teacher.teaching_specialization,
        teaching_methodology: teacher.teaching_methodology,
        communication_style: teacher.communication_style,
        language_capabilities: ['en', 'te'],
        teaching_depth: teacher.teaching_depth,
        recommended_lesson_minutes: teacher.recommended_lesson_minutes,
        exam_preparation_expertise: teacher.exam_preparation_expertise,
        is_active: !teacher.is_active,
      }),
    onSuccess: async (teacher) => {
      await queryClient.invalidateQueries({ queryKey: ['admin', 'teachers'] });
      setNotice(`${teacher.name} is now ${teacher.is_active ? 'active' : 'inactive'}.`);
    },
  });

  function closeForm() {
    setFormOpen(false);
    setEditingId(null);
    setForm(blankForm);
    saveMutation.reset();
  }

  function openCreate() {
    setNotice('');
    setForm(blankForm);
    setEditingId(null);
    setFormOpen(true);
  }

  function openEdit(teacher: TeacherPersona) {
    setNotice('');
    setEditingId(teacher.id);
    setForm({
      subject_id: teacher.subject_id,
      name: teacher.name,
      teaching_specialization: teacher.teaching_specialization,
      teaching_methodology: teacher.teaching_methodology,
      communication_style: teacher.communication_style,
      teaching_depth: teacher.teaching_depth,
      recommended_lesson_minutes: teacher.recommended_lesson_minutes,
      exam_preparation_expertise: teacher.exam_preparation_expertise,
    });
    setFormOpen(true);
  }

  function submitForm(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setNotice('');
    saveMutation.mutate();
  }

  const creationSubjectTaken = teachers.some((teacher) => teacher.subject_id === form.subject_id);

  return (
    <div className="space-y-7">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-brand-700">
            Faculty studio
          </p>
          <h1 className="mt-1 text-3xl font-semibold leading-tight tracking-tight text-slate-900 sm:text-4xl">
            AI teacher personas
          </h1>
          <p className="mt-2 max-w-2xl text-base leading-6 text-slate-600">
            Create subject-mapped teaching styles for the learning plan. Every profile is a
            fictional AI persona, never a real teacher.
          </p>
        </div>
        <button
          type="button"
          onClick={openCreate}
          disabled={!syllabusQuery.data?.version || subjects.length === 0}
          className="inline-flex items-center gap-2 rounded-lg bg-brand-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-brand-800 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          Create AI teacher
        </button>
      </header>

      <section className="grid gap-3 sm:grid-cols-3" aria-label="Persona overview">
        <div className="border-l-2 border-brand-600 bg-white px-4 py-3">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Personas</p>
          <p className="mt-1 text-2xl font-semibold tabular-nums text-slate-900">
            {teachers.length}
          </p>
        </div>
        <div className="border-l-2 border-emerald-600 bg-white px-4 py-3">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">In rotation</p>
          <p className="mt-1 text-2xl font-semibold tabular-nums text-slate-900">
            {teachers.filter((teacher) => teacher.is_active).length}
          </p>
        </div>
        <div className="border-l-2 border-slate-300 bg-white px-4 py-3">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
            Subjects mapped
          </p>
          <p className="mt-1 text-2xl font-semibold tabular-nums text-slate-900">
            {new Set(teachers.map((teacher) => teacher.subject_id)).size}
          </p>
        </div>
      </section>

      {notice && (
        <p role="status" className="flex items-center gap-2 text-sm font-medium text-emerald-800">
          <Check className="h-4 w-4" aria-hidden="true" />
          {notice}
        </p>
      )}

      {syllabusQuery.isPending ? (
        <LoadingState label="Loading the published subject map…" />
      ) : syllabusQuery.isError ? (
        <ErrorState
          title="Could not load published subjects"
          message={syllabusQuery.error.message}
          onRetry={() => void syllabusQuery.refetch()}
        />
      ) : !syllabusQuery.data.version ? (
        <EmptyState
          title="Publish an official syllabus first"
          description="Teacher personas are mapped only to verified subjects in the active APPSC syllabus."
        />
      ) : teachersQuery.isPending ? (
        <LoadingState label="Loading AI teacher personas…" />
      ) : teachersQuery.isError ? (
        <ErrorState
          title="Could not load AI teachers"
          message={teachersQuery.error.message}
          onRetry={() => void teachersQuery.refetch()}
        />
      ) : teachers.length === 0 ? (
        <EmptyState
          title="No AI teachers yet"
          description="Start with one subject-specific persona. Profiles are fictional teaching configurations, not human credentials."
          action={
            <button
              type="button"
              onClick={openCreate}
              className="rounded-lg bg-brand-700 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-800"
            >
              Create first persona
            </button>
          }
        />
      ) : (
        <section
          aria-label="AI teacher directory"
          className="overflow-hidden border-y border-slate-200"
        >
          <div className="hidden grid-cols-[minmax(180px,1.4fr)_minmax(150px,1fr)_minmax(180px,1.2fr)_auto] gap-5 bg-slate-100/70 px-4 py-2.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500 md:grid">
            <span>Persona / subject</span>
            <span>Teaching profile</span>
            <span>Exam preparation</span>
            <span className="sr-only">Actions</span>
          </div>
          <ul className="divide-y divide-slate-200 bg-white">
            {teachers.map((teacher, index) => (
              <li
                key={teacher.id}
                className="grid gap-4 px-4 py-4 transition-colors hover:bg-slate-50/70 md:grid-cols-[minmax(180px,1.4fr)_minmax(150px,1fr)_minmax(180px,1.2fr)_auto] md:items-center md:gap-5"
                style={{ animationDelay: `${String(index * 35)}ms` }}
              >
                <div className="flex min-w-0 items-start gap-3">
                  <div className="mt-0.5 grid h-10 w-10 shrink-0 place-items-center border border-brand-100 bg-brand-50 text-brand-700">
                    <Sparkles className="h-4 w-4" aria-hidden="true" />
                  </div>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="truncate text-sm font-semibold text-slate-900">
                        {teacher.name}
                      </h2>
                      <span className="rounded bg-brand-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-brand-700">
                        AI persona
                      </span>
                    </div>
                    <p className="mt-1 truncate text-xs font-medium text-slate-600">
                      {subjectNames.get(teacher.subject_id) ??
                        'Subject no longer in current syllabus'}
                    </p>
                    <p className="mt-1 truncate text-xs text-slate-500">
                      {teacher.teaching_specialization}
                    </p>
                  </div>
                </div>
                <div>
                  <p className="text-xs font-semibold text-slate-700">
                    {depthLabels[teacher.teaching_depth]}
                    <span className="font-normal text-slate-500">
                      {' '}
                      · {teacher.recommended_lesson_minutes} min
                    </span>
                  </p>
                  <p className="mt-1 line-clamp-2 text-xs leading-5 text-slate-500">
                    {teacher.communication_style}
                  </p>
                  <p className="mt-1 line-clamp-2 text-xs leading-5 text-slate-500">
                    {teacher.teaching_methodology}
                  </p>
                  <p className="mt-1 text-xs font-medium text-slate-500">English + తెలుగు</p>
                </div>
                <p className="line-clamp-3 text-xs leading-5 text-slate-600">
                  {teacher.exam_preparation_expertise}
                </p>
                <div className="flex items-center gap-2 md:justify-end">
                  <span
                    className={`inline-flex items-center gap-1.5 text-xs font-medium ${
                      teacher.is_active ? 'text-emerald-800' : 'text-slate-500'
                    }`}
                  >
                    <span
                      className={`h-1.5 w-1.5 rounded-full ${
                        teacher.is_active ? 'bg-emerald-600' : 'bg-slate-400'
                      }`}
                    />
                    {teacher.is_active ? 'Active' : 'Paused'}
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      openEdit(teacher);
                    }}
                    className="rounded-md border border-slate-200 px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:border-brand-300 hover:text-brand-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand-600"
                  >
                    Edit
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      statusMutation.mutate(teacher);
                    }}
                    disabled={statusMutation.isPending}
                    aria-label={`${teacher.is_active ? 'Pause' : 'Activate'} ${teacher.name}`}
                    className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900 disabled:opacity-50"
                  >
                    {teacher.is_active ? 'Pause' : 'Activate'}
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      {(teachersQuery.isError || statusMutation.isError) && (
        <p role="alert" className="text-sm text-red-700">
          {statusMutation.error?.message ?? teachersQuery.error?.message}
        </p>
      )}

      {formOpen && (
        <div className="fixed inset-0 z-40 flex items-start justify-center overflow-y-auto bg-slate-950/40 p-3 pt-8 sm:p-8">
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="persona-form-title"
            className="my-auto w-full max-w-2xl border border-slate-200 bg-white shadow-2xl"
          >
            <div className="flex items-start justify-between border-b border-slate-200 px-5 py-4 sm:px-7">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-brand-700">
                  Fictional AI profile
                </p>
                <h2 id="persona-form-title" className="mt-1 text-lg font-bold text-slate-900">
                  {editingId ? 'Edit teaching persona' : 'Create teaching persona'}
                </h2>
              </div>
              <button
                type="button"
                onClick={closeForm}
                aria-label="Close form"
                className="rounded-md p-1 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>
            <form onSubmit={submitForm} className="space-y-5 px-5 py-5 sm:px-7">
              {!editingId && (
                <label className="block text-sm font-medium text-slate-700">
                  Official syllabus subject
                  <select
                    required
                    value={form.subject_id}
                    onChange={(event) => {
                      setForm({ ...form, subject_id: event.target.value });
                    }}
                    className="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
                  >
                    <option value="">Choose a subject</option>
                    {subjects.map((subject) => {
                      const assigned = teachers.some(
                        (teacher) => teacher.subject_id === subject.id,
                      );
                      return (
                        <option key={subject.id} value={subject.id} disabled={assigned}>
                          {subject.title}
                          {assigned ? ' · persona already assigned' : ''}
                        </option>
                      );
                    })}
                  </select>
                </label>
              )}
              <div className="grid gap-4 sm:grid-cols-2">
                <TextField
                  label="Persona name"
                  value={form.name}
                  onChange={(value) => {
                    setForm({ ...form, name: value });
                  }}
                  required
                  minLength={2}
                  maxLength={120}
                  placeholder="e.g. Fictional History AI Guide"
                />
                <TextField
                  label="Teaching specialization"
                  value={form.teaching_specialization}
                  onChange={(value) => {
                    setForm({ ...form, teaching_specialization: value });
                  }}
                  required
                  minLength={2}
                  maxLength={255}
                  placeholder="e.g. Andhra Pradesh history"
                />
              </div>
              <label className="block text-sm font-medium text-slate-700">
                Teaching method
                <textarea
                  required
                  minLength={10}
                  maxLength={4000}
                  rows={3}
                  value={form.teaching_methodology}
                  onChange={(event) => {
                    setForm({ ...form, teaching_methodology: event.target.value });
                  }}
                  placeholder="Describe how this persona teaches the verified syllabus."
                  className="mt-1.5 block w-full resize-y rounded-md border border-slate-300 px-3 py-2.5 text-sm text-slate-900 focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
                />
              </label>
              <div className="grid gap-4 sm:grid-cols-[1fr_1fr_140px]">
                <TextField
                  label="Communication style"
                  value={form.communication_style}
                  onChange={(value) => {
                    setForm({ ...form, communication_style: value });
                  }}
                  required
                  minLength={2}
                  maxLength={255}
                  placeholder="Clear and encouraging"
                />
                <label className="block text-sm font-medium text-slate-700">
                  Teaching depth
                  <select
                    value={form.teaching_depth}
                    onChange={(event) => {
                      setForm({ ...form, teaching_depth: event.target.value as TeachingDepth });
                    }}
                    className="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3 py-2.5 text-sm focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
                  >
                    {Object.entries(depthLabels).map(([value, label]) => (
                      <option value={value} key={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="block text-sm font-medium text-slate-700">
                  Lesson length
                  <input
                    type="number"
                    required
                    min={20}
                    max={240}
                    step={5}
                    value={form.recommended_lesson_minutes}
                    onChange={(event) => {
                      setForm({ ...form, recommended_lesson_minutes: Number(event.target.value) });
                    }}
                    className="mt-1.5 block w-full rounded-md border border-slate-300 px-3 py-2.5 text-sm focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
                  />
                </label>
              </div>
              <label className="block text-sm font-medium text-slate-700">
                Exam-preparation focus
                <textarea
                  required
                  minLength={2}
                  maxLength={2000}
                  rows={2}
                  value={form.exam_preparation_expertise}
                  onChange={(event) => {
                    setForm({ ...form, exam_preparation_expertise: event.target.value });
                  }}
                  placeholder="How this persona supports APPSC Group 2 preparation."
                  className="mt-1.5 block w-full resize-y rounded-md border border-slate-300 px-3 py-2.5 text-sm focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
                />
              </label>
              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
                <p className="inline-flex items-center gap-2 text-xs text-slate-500">
                  <UsersRound className="h-4 w-4" aria-hidden="true" />
                  English + Telugu are required for every persona.
                </p>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={closeForm}
                    className="rounded-md px-3 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={
                      saveMutation.isPending ||
                      (!editingId && (!form.subject_id || creationSubjectTaken))
                    }
                    className="rounded-md bg-brand-700 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-800 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {saveMutation.isPending
                      ? 'Saving…'
                      : editingId
                        ? 'Save changes'
                        : 'Create persona'}
                  </button>
                </div>
              </div>
              {saveMutation.isError && (
                <p role="alert" className="text-sm text-red-700">
                  {saveMutation.error.message}
                </p>
              )}
            </form>
          </section>
        </div>
      )}
    </div>
  );
}

interface TextFieldProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
  required: boolean;
  minLength: number;
  maxLength: number;
  placeholder: string;
}

function TextField({
  label,
  value,
  onChange,
  required,
  minLength,
  maxLength,
  placeholder,
}: TextFieldProps) {
  return (
    <label className="block text-sm font-medium text-slate-700">
      {label}
      <input
        type="text"
        required={required}
        minLength={minLength}
        maxLength={maxLength}
        value={value}
        onChange={(event) => {
          onChange(event.target.value);
        }}
        placeholder={placeholder}
        className="mt-1.5 block w-full rounded-md border border-slate-300 px-3 py-2.5 text-sm text-slate-900 focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
      />
    </label>
  );
}
