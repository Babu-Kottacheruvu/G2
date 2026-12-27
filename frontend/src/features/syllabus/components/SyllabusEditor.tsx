import { useState } from 'react';
import { AlertTriangle, FileText, Plus, Save, Trash2 } from 'lucide-react';
import { clsx } from 'clsx';
import type {
  EditableSyllabusNode,
  OfficialNotification,
  SyllabusNode,
  SyllabusNodeType,
  SyllabusTreeNode,
} from '@/types';

const CHILD_TYPE: Partial<Record<SyllabusNodeType, SyllabusNodeType>> = {
  stage: 'paper',
  paper: 'subject',
  subject: 'unit',
  unit: 'topic',
  topic: 'subtopic',
};

const DEPTH: Record<SyllabusNodeType, number> = {
  stage: 0,
  paper: 1,
  subject: 2,
  unit: 3,
  topic: 4,
  subtopic: 5,
};

interface DraftMetadata {
  notification_number: string;
  notification_date: string;
  examination_name: string;
  exam_year: string;
}

function orderedFromTree(
  tree: SyllabusTreeNode[],
  byId: Map<string, SyllabusNode>,
): SyllabusTreeNode[] {
  const result: SyllabusTreeNode[] = [];
  const visit = (node: SyllabusTreeNode) => {
    result.push(node);
    node.children.forEach(visit);
  };
  tree.forEach(visit);
  // Include any orphan nodes (should not happen, but never silently drop an admin edit).
  const seen = new Set(result.map((n) => n.id));
  byId.forEach((node) => {
    if (!seen.has(node.id)) {
      result.push({ ...node, children: [] });
    }
  });
  return result;
}

function toEditable(node: SyllabusNode): EditableSyllabusNode {
  return {
    id: node.id,
    parent_id: node.parent_id,
    node_type: node.node_type,
    code: node.code,
    title: node.title,
    official_wording: node.official_wording,
    source_pages: [...node.source_pages],
    source_excerpt: node.source_excerpt,
    display_order: node.display_order,
    marks: node.marks,
    duration_minutes: node.duration_minutes,
    negative_marking: node.negative_marking,
    metadata: node.metadata,
    is_ambiguous: node.is_ambiguous,
    ambiguity_note: node.ambiguity_note,
  };
}

function parsePages(value: string): number[] | null {
  const parts = value
    .split(',')
    .map((part) => part.trim())
    .filter(Boolean);
  if (parts.length === 0) return [];
  const pages: number[] = [];
  for (const part of parts) {
    if (!/^\d+$/.test(part)) return null;
    const page = Number(part);
    if (!Number.isSafeInteger(page) || page < 1) return null;
    pages.push(page);
  }
  return [...new Set(pages)].sort((a, b) => a - b);
}

function makeId(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) {
    return crypto.randomUUID();
  }
  const suffix = Math.random().toString(36).slice(2);
  return `draft-${String(Date.now())}-${suffix}`;
}

interface SyllabusEditorProps {
  nodes: SyllabusNode[];
  hierarchy: SyllabusTreeNode[];
  notification: OfficialNotification;
  pageCount: number;
  saving: boolean;
  saveError: string | null;
  selectedNodeId: string | null;
  onSelectNode: (nodeId: string) => void;
  onSelectPage: (pageNumber: number) => void;
  onSave: (payload: {
    nodes: EditableSyllabusNode[];
    metadata: DraftMetadata;
  }) => Promise<void>;
}

export function SyllabusEditor({
  nodes,
  hierarchy,
  notification,
  pageCount,
  saving,
  saveError,
  selectedNodeId,
  onSelectNode,
  onSelectPage,
  onSave,
}: SyllabusEditorProps) {
  const byId = new Map(nodes.map((node) => [node.id, node]));
  const [draft, setDraft] = useState<EditableSyllabusNode[]>(() =>
    orderedFromTree(hierarchy, byId).map(toEditable),
  );
  const [pageText, setPageText] = useState<Record<string, string>>(() =>
    Object.fromEntries(nodes.map((node) => [node.id, node.source_pages.join(', ')])),
  );
  const [metadata, setMetadata] = useState<DraftMetadata>({
    notification_number: notification.notification_number ?? '',
    notification_date: notification.notification_date ?? '',
    examination_name: notification.examination_name ?? '',
    exam_year: notification.exam_year === null ? '' : String(notification.exam_year),
  });
  const [localError, setLocalError] = useState<string | null>(null);

  const updateNode = (rowKey: string, patch: Partial<EditableSyllabusNode>) => {
    setDraft((current) =>
      current.map((node) =>
        (node.id ?? node.code) === rowKey ? { ...node, ...patch } : node,
      ),
    );
  };

  const addChild = (parent: EditableSyllabusNode) => {
    const childType = CHILD_TYPE[parent.node_type];
    if (!childType) return;
    const id = makeId();
    const siblings = draft.filter(
      (node) => node.parent_id === parent.id && node.node_type === childType,
    );
    const ordinal = siblings.length + 1;
    const code = `${parent.code}/${childType}-${String(ordinal)}`;
    const title = `New ${childType} ${String(ordinal)} (verify against PDF)`;
    const newChild: EditableSyllabusNode = {
      id,
      parent_id: parent.id,
      node_type: childType,
      code,
      title,
      official_wording: title,
      source_pages: parent.source_pages.slice(0, 1),
      source_excerpt: '',
      display_order: siblings.length,
      marks: null,
      duration_minutes: null,
      negative_marking: null,
      metadata: null,
      is_ambiguous: true,
      ambiguity_note: 'Manually added — verify official wording and source page',
    };
    const parentIndex = draft.findIndex((node) => node.id === parent.id);
    setDraft((current) => [
      ...current.slice(0, parentIndex + 1),
      newChild,
      ...current.slice(parentIndex + 1),
    ]);
    setPageText((current) => ({ ...current, [id]: newChild.source_pages.join(', ') }));
    onSelectNode(id);
  };

  const removeNode = (nodeId: string | null) => {
    const toRemove = new Set<string>([nodeId ?? '']);
    let changed = true;
    while (changed) {
      changed = false;
      for (const node of draft) {
        const currentId = node.id ?? '';
        if (node.parent_id && toRemove.has(node.parent_id) && !toRemove.has(currentId)) {
          toRemove.add(currentId);
          changed = true;
        }
      }
    }
    setDraft((current) => current.filter((node) => !toRemove.has(node.id ?? '')));
  };

  const handleSave = async () => {
    setLocalError(null);
    for (const node of draft) {
      if (!node.title.trim() || !node.official_wording.trim()) {
        setLocalError(`Node ${node.code} needs a title and official wording.`);
        return;
      }
    }
    try {
      const prepared = draft.map((node) => {
        const parsed = parsePages(pageText[node.id ?? node.code] ?? '');
        if (parsed === null) {
          throw new Error(`Node ${node.code} has invalid source page numbers.`);
        }
        const outOfRange = parsed.find((page) => page > pageCount);
        if (outOfRange !== undefined) {
          throw new Error(
            `Node ${node.code} cites page ${String(outOfRange)}, but the PDF has ${String(pageCount)} pages.`,
          );
        }
        return { ...node, source_pages: parsed };
      });
      await onSave({ nodes: prepared, metadata });
    } catch (error) {
      setLocalError(error instanceof Error ? error.message : 'Unable to save draft.');
    }
  };

  const error = localError ?? saveError;

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">Editable syllabus hierarchy</h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Every node keeps a stable identifier; title and official wording must match the PDF.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void handleSave()}
          disabled={saving || notification.status === 'approved'}
          className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-3.5 py-2 text-xs font-semibold text-white shadow-sm hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Save className="h-3.5 w-3.5" aria-hidden="true" />
          {saving ? 'Saving…' : 'Save draft'}
        </button>
      </div>

      {error && (
        <p role="alert" className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-800">
          {error}
        </p>
      )}

      <div className="mt-4 grid gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="text-xs font-medium text-slate-700">
          Notification number
          <input
            type="text"
            value={metadata.notification_number}
            onChange={(event) => { setMetadata((current) => ({ ...current, notification_number: event.target.value })); }
            }
            className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs font-normal text-slate-900"
          />
        </label>
        <label className="text-xs font-medium text-slate-700">
          Notification date
          <input
            type="date"
            value={metadata.notification_date}
            onChange={(event) => { setMetadata((current) => ({ ...current, notification_date: event.target.value })); }
            }
            className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs font-normal text-slate-900"
          />
        </label>
        <label className="text-xs font-medium text-slate-700">
          Examination name
          <input
            type="text"
            value={metadata.examination_name}
            onChange={(event) => { setMetadata((current) => ({ ...current, examination_name: event.target.value })); }
            }
            className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs font-normal text-slate-900"
          />
        </label>
        <label className="text-xs font-medium text-slate-700">
          Exam year
          <input
            type="number"
            min={1900}
            max={2100}
            value={metadata.exam_year}
            onChange={(event) => { setMetadata((current) => ({ ...current, exam_year: event.target.value })); }
            }
            className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs font-normal text-slate-900"
          />
        </label>
      </div>

      {draft.length === 0 ? (
        <p className="py-6 text-center text-sm text-slate-500">
          Run extraction or add a stage node to start building the hierarchy.
        </p>
      ) : (
        <div className="mt-4 space-y-2">
          {draft.map((node) => {
            const rowKey = node.id ?? node.code;
            const depth = DEPTH[node.node_type];
            const isSelected = selectedNodeId === node.id;
            const firstPage = node.source_pages[0];
            return (
              <div
                key={rowKey}
                onClick={() => { onSelectNode(node.id ?? ''); }}
                className={clsx(
                  'rounded-lg border p-3 transition-colors',
                  isSelected ? 'border-brand-400 bg-brand-50/40' : 'border-slate-200 bg-white',
                )}
                style={{ marginLeft: `${String(depth * 12)}px` }}
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] uppercase text-slate-600">
                    {node.node_type}
                  </span>
                  <span className="font-mono text-[10px] text-slate-400">{node.code}</span>
                  <div className="ml-auto flex items-center gap-1.5">
                    {firstPage !== undefined && (
                      <button
                        type="button"
                        onClick={(event) => {
                          event.stopPropagation();
                          onSelectPage(firstPage);
                        }}
                        className="inline-flex items-center gap-1 rounded px-2 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-100"
                      >
                        <FileText className="h-3 w-3" aria-hidden="true" />
                        Source
                      </button>
                    )}
                    {CHILD_TYPE[node.node_type] && (
                      <button
                        type="button"
                        onClick={(event) => {
                          event.stopPropagation();
                          addChild(node);
                        }}
                        className="inline-flex items-center gap-1 rounded px-2 py-1 text-[11px] font-medium text-brand-700 hover:bg-brand-50"
                      >
                        <Plus className="h-3 w-3" aria-hidden="true" />
                        Add {CHILD_TYPE[node.node_type]}
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={(event) => {
                        event.stopPropagation();
                        if (node.id) removeNode(node.id);
                      }}
                      disabled={!node.id}
                      aria-label={`Remove ${node.code}`}
                      className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600 disabled:opacity-40"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  </div>
                </div>

                <div className="mt-2 grid gap-2 sm:grid-cols-2">
                  <label className="text-[11px] font-medium text-slate-600">
                    Title
                    <input
                      type="text"
                      value={node.title}
                      onChange={(event) => { updateNode(rowKey, { title: event.target.value }); }
                      }
                      className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-xs text-slate-900"
                    />
                  </label>
                  <label className="text-[11px] font-medium text-slate-600">
                    Source pages (comma separated)
                    <input
                      type="text"
                      value={pageText[rowKey] ?? ''}
                      onChange={(event) => { setPageText((current) => ({
                          ...current,
                          [rowKey]: event.target.value,
                        })); }
                      }
                      className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 font-mono text-xs text-slate-900"
                    />
                  </label>
                </div>

                <label className="mt-2 block text-[11px] font-medium text-slate-600">
                  Official wording (verbatim from notification)
                  <textarea
                    rows={2}
                    value={node.official_wording}
                    onChange={(event) => { updateNode(rowKey, { official_wording: event.target.value }); }
                    }
                    className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-xs text-slate-900"
                  />
                </label>

                <label className="mt-2 block text-[11px] font-medium text-slate-600">
                  Source excerpt (verbatim from cited page)
                  <textarea
                    rows={2}
                    value={node.source_excerpt}
                    onChange={(event) => { updateNode(rowKey, { source_excerpt: event.target.value }); }
                    }
                    className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-xs text-slate-900"
                  />
                </label>

                {node.node_type === 'paper' && (
                  <div className="mt-2 grid gap-2 sm:grid-cols-3">
                    <label className="text-[11px] font-medium text-slate-600">
                      Marks
                      <input
                        type="number"
                        min={0}
                        step="0.5"
                        value={node.marks ?? ''}
                        onChange={(event) => { updateNode(rowKey, {
                            marks: event.target.value === '' ? null : Number(event.target.value),
                          }); }
                        }
                        className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-xs text-slate-900"
                      />
                    </label>
                    <label className="text-[11px] font-medium text-slate-600">
                      Duration (minutes)
                      <input
                        type="number"
                        min={0}
                        value={node.duration_minutes ?? ''}
                        onChange={(event) => { updateNode(rowKey, {
                            duration_minutes:
                              event.target.value === '' ? null : Number(event.target.value),
                          }); }
                        }
                        className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-xs text-slate-900"
                      />
                    </label>
                    <label className="text-[11px] font-medium text-slate-600">
                      Negative marking
                      <input
                        type="text"
                        value={node.negative_marking ?? ''}
                        onChange={(event) => { updateNode(rowKey, {
                            negative_marking: event.target.value || null,
                          }); }
                        }
                        className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-xs text-slate-900"
                      />
                    </label>
                  </div>
                )}

                <div className="mt-2 flex flex-wrap items-center gap-3">
                  <label className="inline-flex cursor-pointer items-center gap-1.5 text-[11px] font-medium text-amber-800">
                    <input
                      type="checkbox"
                      checked={node.is_ambiguous}
                      onChange={(event) => { updateNode(rowKey, { is_ambiguous: event.target.checked }); }
                      }
                      className="h-3.5 w-3.5 rounded border-amber-400"
                    />
                    <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                    Flag as ambiguous
                  </label>
                  {node.is_ambiguous && (
                    <input
                      type="text"
                      aria-label={`Ambiguity note for ${node.code}`}
                      placeholder="Explain the ambiguity"
                      value={node.ambiguity_note ?? ''}
                      onChange={(event) => { updateNode(rowKey, { ambiguity_note: event.target.value || null }); }
                      }
                      className="min-w-[220px] flex-1 rounded-md border border-amber-300 px-2 py-1 text-[11px] text-slate-900"
                    />
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
