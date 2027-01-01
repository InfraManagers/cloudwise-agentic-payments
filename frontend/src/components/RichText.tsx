import type { ReactNode } from 'react';

/** Negrito e código. O resto do texto aparece como foi escrito, nunca como HTML. */
const inline = (text: string): ReactNode[] =>
  text.split(/(\*\*[^*]+\*\*|`[^`]+`)/).map((part, index) => {
    if (/^\*\*[^*]+\*\*$/.test(part)) return <b key={index}>{part.slice(2, -2)}</b>;
    if (/^`[^`]+`$/.test(part)) return <code key={index}>{part.slice(1, -1)}</code>;
    return part;
  });

const cells = (line: string) =>
  line
    .trim()
    .replace(/^\||\|$/g, '')
    .split('|')
    .map((cell) => cell.trim());

const ITEM = /^\s*(?:[-*]|(\d+)\.)\s+(.*)$/;
const TABLE = /^\s*\|.*\|\s*$/;
const DIVIDER = /^\s*\|?[\s:|-]*-[\s:|-]*\|?\s*$/;
const HEADING = /^\s*#{1,6}\s+(.*)$/;

/** Mostra a formatação simples (Markdown) que a IA usa nas respostas. */
export function RichText({ text }: { text: string }) {
  const lines = text.split('\n');
  const blocks: ReactNode[] = [];
  let at = 0;
  const take = (test: (line: string) => boolean) => {
    const taken: string[] = [];
    for (let line = lines[at]; line !== undefined && test(line); line = lines[++at])
      taken.push(line);
    return taken;
  };

  while (at < lines.length) {
    const line = lines[at] ?? '';
    const key = at;
    const heading = HEADING.exec(line);
    const item = ITEM.exec(line);
    if (heading) {
      at++;
      blocks.push(<h3 key={key}>{inline((heading[1] ?? '').replaceAll('**', ''))}</h3>);
    } else if (TABLE.test(line)) {
      const [head = '', ...rows] = take((l) => TABLE.test(l));
      blocks.push(
        <div key={key} className="scroll">
          <table>
            <thead>
              <tr>
                {cells(head).map((cell, i) => (
                  <th key={i} scope="col">
                    {inline(cell)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows
                .filter((row) => !DIVIDER.test(row))
                .map((row, r) => (
                  <tr key={r}>
                    {cells(row).map((cell, i) => (
                      <td key={i}>{inline(cell)}</td>
                    ))}
                  </tr>
                ))}
            </tbody>
          </table>
        </div>,
      );
    } else if (line.trim() === '' || DIVIDER.test(line)) {
      at++;
    } else if (item) {
      const ordered = item[1] !== undefined;
      const items = take((l) => {
        const match = ITEM.exec(l);
        return match !== null && (match[1] !== undefined) === ordered;
      }).map((l, i) => <li key={i}>{inline(ITEM.exec(l)?.[2] ?? '')}</li>);
      blocks.push(
        ordered ? (
          <ol key={key} start={Number(item[1])}>
            {items}
          </ol>
        ) : (
          <ul key={key}>{items}</ul>
        ),
      );
    } else {
      const paragraph = take(
        (l) => l.trim() !== '' && ![HEADING, ITEM, TABLE, DIVIDER].some((t) => t.test(l)),
      );
      blocks.push(<p key={key}>{inline(paragraph.join('\n'))}</p>);
    }
  }
  return <div className="rich">{blocks}</div>;
}
