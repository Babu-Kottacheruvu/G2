export type MarkdownBlock =
  | { type: 'heading'; level: number; text: string }
  | { type: 'paragraph'; text: string }
  | { type: 'list'; ordered: boolean; start: number; items: string[] }
  | { type: 'table'; headers: string[]; rows: string[][] };

function splitTableRow(line: string): string[] {
  const cells: string[] = [];
  let cell = '';
  let escaped = false;
  const value = line.trim().replace(/^\|/, '').replace(/\|$/, '');
  for (const character of value) {
    if (character === '|' && !escaped) {
      cells.push(cell.trim().replace(/\\\|/g, '|'));
      cell = '';
      continue;
    }
    cell += character;
    escaped = character === '\\' && !escaped;
    if (character !== '\\') escaped = false;
  }
  cells.push(cell.trim().replace(/\\\|/g, '|'));
  return cells;
}

function isTableDivider(line: string): boolean {
  const cells = splitTableRow(line);
  return cells.length > 1 && cells.every((cell) => /^:?-{3,}:?$/.test(cell));
}

function listItemPattern(line: string): RegExpExecArray | null {
  return /^\s*(?:(\d+)[.)]|[-*+])\s+(.+)$/.exec(line);
}

function isBlockStart(lines: string[], index: number): boolean {
  const line = lines[index] ?? '';
  return (
    /^#{1,6}\s+/.test(line) ||
    listItemPattern(line) !== null ||
    (line.includes('|') && index + 1 < lines.length && isTableDivider(lines[index + 1] ?? ''))
  );
}

export function parseLessonMarkdown(content: string): MarkdownBlock[] {
  const lines = content.replace(/\r\n?/g, '\n').split('\n');
  const blocks: MarkdownBlock[] = [];
  let index = 0;

  while (index < lines.length) {
    const line = lines[index] ?? '';
    if (!line.trim()) {
      index += 1;
      continue;
    }

    const heading = /^(#{1,6})\s+(.+?)\s*#*\s*$/.exec(line);
    if (heading) {
      blocks.push({ type: 'heading', level: heading[1]?.length ?? 1, text: heading[2] ?? '' });
      index += 1;
      continue;
    }

    if (line.includes('|') && isTableDivider(lines[index + 1] ?? '')) {
      const headers = splitTableRow(line);
      index += 2;
      const rows: string[][] = [];
      while (index < lines.length && (lines[index] ?? '').includes('|')) {
        const row = splitTableRow(lines[index] ?? '');
        rows.push(headers.map((_, cellIndex) => row[cellIndex] ?? ''));
        index += 1;
      }
      blocks.push({ type: 'table', headers, rows });
      continue;
    }

    const listItem = listItemPattern(line);
    if (listItem) {
      const start = Number(listItem[1] ?? 1);
      const ordered = listItem[1] !== undefined;
      const items: string[] = [];
      while (index < lines.length) {
        const item = listItemPattern(lines[index] ?? '');
        if (!item || (item[1] !== undefined) !== ordered) break;
        items.push(item[2] ?? '');
        index += 1;
      }
      blocks.push({ type: 'list', ordered, start, items });
      continue;
    }

    const paragraph: string[] = [];
    while (index < lines.length && (lines[index] ?? '').trim() && !isBlockStart(lines, index)) {
      paragraph.push((lines[index] ?? '').trim());
      index += 1;
    }
    if (paragraph.length === 0) {
      paragraph.push(line.trim());
      index += 1;
    }
    blocks.push({ type: 'paragraph', text: paragraph.join(' ') });
  }

  return blocks;
}
