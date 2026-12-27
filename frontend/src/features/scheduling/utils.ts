import type { SyllabusTreeNode } from '@/types';

export interface SubjectOption {
  id: string;
  title: string;
}

export interface TopicOption {
  id: string;
  title: string;
  subjectTitle: string;
}

export function getSubjects(nodes: SyllabusTreeNode[]): SubjectOption[] {
  const subjects: SubjectOption[] = [];
  const visit = (node: SyllabusTreeNode) => {
    if (node.node_type === 'subject') subjects.push({ id: node.id, title: node.title });
    node.children.forEach(visit);
  };
  nodes.forEach(visit);
  return subjects;
}

export function getTopics(nodes: SyllabusTreeNode[]): TopicOption[] {
  const topics: TopicOption[] = [];
  const visit = (node: SyllabusTreeNode, subjectTitle = '') => {
    const currentSubject = node.node_type === 'subject' ? node.title : subjectTitle;
    if (node.node_type === 'topic' || node.node_type === 'subtopic') {
      topics.push({ id: node.id, title: node.title, subjectTitle: currentSubject });
    }
    node.children.forEach((child) => {
      visit(child, currentSubject);
    });
  };
  nodes.forEach((node) => {
    visit(node);
  });
  return topics;
}

export function localDateString(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${String(year)}-${month}-${day}`;
}

export function addDays(date: Date, days: number): Date {
  const next = new Date(date);
  next.setDate(next.getDate() + days);
  return next;
}
