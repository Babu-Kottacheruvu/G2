import type { ReactNode } from 'react';
import { parseLessonMarkdown } from './markdownUtils';

export function MarkdownContent({ content }: { content: string }) {
  const blocks = parseLessonMarkdown(content);
  return (
    <div className="space-y-4 leading-7 text-slate-700">
      {blocks.map((block, index): ReactNode => {
        if (block.type === 'heading') {
          const Heading = `h${String(block.level)}` as 'h1' | 'h2' | 'h3' | 'h4' | 'h5' | 'h6';
          return (
            <Heading key={`heading-${String(index)}`} className="font-bold text-slate-950">
              {block.text}
            </Heading>
          );
        }
        if (block.type === 'paragraph') {
          return <p key={`paragraph-${String(index)}`}>{block.text}</p>;
        }
        if (block.type === 'list') {
          const List = block.ordered ? 'ol' : 'ul';
          return (
            <List
              key={`list-${String(index)}`}
              start={block.ordered ? block.start : undefined}
              className={block.ordered ? 'list-decimal space-y-1 pl-6' : 'list-disc space-y-1 pl-6'}
            >
              {block.items.map((item, itemIndex) => (
                <li key={`item-${String(itemIndex)}`}>{item}</li>
              ))}
            </List>
          );
        }
        return (
          <div key={`table-${String(index)}`} className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead className="bg-slate-50">
                <tr>
                  {block.headers.map((header, headerIndex) => (
                    <th
                      key={`header-${String(headerIndex)}`}
                      scope="col"
                      className="border border-slate-200 px-3 py-2 font-semibold text-slate-800"
                    >
                      {header}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {block.rows.map((row, rowIndex) => (
                  <tr key={`row-${String(rowIndex)}`}>
                    {row.map((cell, cellIndex) => (
                      <td
                        key={`cell-${String(cellIndex)}`}
                        className="border border-slate-200 px-3 py-2 align-top"
                      >
                        {cell}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
      })}
    </div>
  );
}
