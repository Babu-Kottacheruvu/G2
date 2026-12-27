import { describe, expect, it } from 'vitest';
import type { SyllabusNodeType, SyllabusTreeNode } from '@/types';
import { getSubjects, getTopics, localDateString } from './utils';

function treeNode(
  id: string,
  nodeType: SyllabusNodeType,
  title: string,
  children: SyllabusTreeNode[] = [],
): SyllabusTreeNode {
  return {
    id,
    parent_id: null,
    node_type: nodeType,
    code: '',
    title,
    official_wording: '',
    source_pages: [],
    source_excerpt: '',
    display_order: 0,
    marks: null,
    duration_minutes: null,
    negative_marking: null,
    metadata: null,
    is_ambiguous: false,
    ambiguity_note: null,
    children,
  };
}

describe('scheduling syllabus helpers', () => {
  it('maps subjects and nested topics only from the published hierarchy', () => {
    const hierarchy = [
      treeNode('stage', 'stage', 'Group 2', [
        treeNode('subject-1', 'subject', 'Indian History', [
          treeNode('unit-1', 'unit', 'Early India', [
            treeNode('topic-1', 'topic', 'Indus Valley', [
              treeNode('subtopic-1', 'subtopic', 'Urban planning'),
            ]),
          ]),
        ]),
      ]),
    ];

    expect(getSubjects(hierarchy)).toEqual([{ id: 'subject-1', title: 'Indian History' }]);
    expect(getTopics(hierarchy)).toEqual([
      { id: 'topic-1', title: 'Indus Valley', subjectTitle: 'Indian History' },
      { id: 'subtopic-1', title: 'Urban planning', subjectTitle: 'Indian History' },
    ]);
  });

  it('formats local date values without converting them to a UTC day', () => {
    expect(localDateString(new Date(2026, 0, 2, 23, 30))).toBe('2026-01-02');
  });
});
