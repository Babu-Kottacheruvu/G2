import { useState } from 'react';
import { AlertTriangle, ChevronDown, ChevronRight, FileText } from 'lucide-react';
import { clsx } from 'clsx';
import type { SyllabusNodeType, SyllabusTreeNode } from '@/types';

const NODE_LABELS: Record<SyllabusNodeType, string> = {
  stage: 'Examination stage',
  paper: 'Paper',
  subject: 'Subject',
  unit: 'Unit',
  topic: 'Topic',
  subtopic: 'Subtopic',
};

interface SyllabusTreeProps {
  nodes: SyllabusTreeNode[];
  selectedNodeId?: string | null;
  onSelectNode?: (nodeId: string) => void;
  showOfficialWording?: boolean;
  emptyMessage?: string;
}

interface TreeItemProps {
  node: SyllabusTreeNode;
  depth: number;
  selectedNodeId: string | null;
  onSelectNode: ((nodeId: string) => void) | undefined;
  showOfficialWording: boolean;
}

function TreeItem({
  node,
  depth,
  selectedNodeId,
  onSelectNode,
  showOfficialWording,
}: TreeItemProps) {
  const [expanded, setExpanded] = useState(depth < 2);
  const hasChildren = node.children.length > 0;
  const isSelected = selectedNodeId === node.id;

  return (
    <li>
      <div
        className={clsx(
          'rounded-lg border px-3 py-2 transition-colors',
          isSelected ? 'border-brand-500 bg-brand-50/60' : 'border-slate-200 bg-white',
        )}
        style={{ marginLeft: `${String(depth * 16)}px` }}
      >
        <div className="flex flex-wrap items-start gap-2">
          {hasChildren ? (
            <button
              type="button"
              onClick={() => { setExpanded((value) => !value); }}
              aria-label={`${expanded ? 'Collapse' : 'Expand'} ${node.title}`}
              aria-expanded={expanded}
              className="rounded p-0.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
            >
              {expanded ? (
                <ChevronDown className="h-4 w-4" aria-hidden="true" />
              ) : (
                <ChevronRight className="h-4 w-4" aria-hidden="true" />
              )}
            </button>
          ) : (
            <span className="inline-block w-5" aria-hidden="true" />
          )}
          <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-slate-600">
            {NODE_LABELS[node.node_type]}
          </span>
          <button
            type="button"
            onClick={() => onSelectNode?.(node.id)}
            className="flex-1 text-left text-sm font-medium text-slate-900 hover:text-brand-700"
          >
            {node.title}
          </button>
          {node.is_ambiguous && (
            <span className="inline-flex items-center gap-1 rounded bg-amber-100 px-2 py-0.5 text-[11px] font-medium text-amber-800">
              <AlertTriangle className="h-3 w-3" aria-hidden="true" />
              Flagged
            </span>
          )}
          {node.source_pages.length > 0 && (
            <span className="inline-flex items-center gap-1 text-[11px] text-slate-500">
              <FileText className="h-3 w-3" aria-hidden="true" />
              pp. {node.source_pages.join(', ')}
            </span>
          )}
        </div>
        {showOfficialWording && (
          <p className="mt-1.5 pl-7 text-xs leading-relaxed text-slate-600">
            {node.official_wording}
          </p>
        )}
        {node.ambiguity_note && (
          <p className="mt-1 pl-7 text-xs text-amber-700">{node.ambiguity_note}</p>
        )}
        {node.node_type === 'paper' &&
          (node.marks !== null ||
            node.duration_minutes !== null ||
            node.negative_marking !== null) && (
            <p className="mt-1 pl-7 text-[11px] text-slate-500">
              {node.marks !== null && `Marks: ${String(node.marks)} · `}
              {node.duration_minutes !== null &&
                `Duration: ${String(node.duration_minutes)} min · `}
              {node.negative_marking ?? ''}
            </p>
          )}
      </div>
      {hasChildren && expanded && (
        <ul className="mt-1 space-y-1">
          {node.children.map((child) => (
            <TreeItem
              key={child.id}
              node={child}
              depth={depth + 1}
              selectedNodeId={selectedNodeId}
              onSelectNode={onSelectNode}
              showOfficialWording={showOfficialWording}
            />
          ))}
        </ul>
      )}
    </li>
  );
}

export function SyllabusTree({
  nodes,
  selectedNodeId = null,
  onSelectNode,
  showOfficialWording = true,
  emptyMessage = 'No syllabus nodes extracted yet.',
}: SyllabusTreeProps) {
  if (nodes.length === 0) {
    return <p className="py-6 text-center text-sm text-slate-500">{emptyMessage}</p>;
  }

  return (
    <ul className="space-y-1">
      {nodes.map((node) => (
        <TreeItem
          key={node.id}
          node={node}
          depth={0}
          selectedNodeId={selectedNodeId}
          onSelectNode={onSelectNode}
          showOfficialWording={showOfficialWording}
        />
      ))}
    </ul>
  );
}
