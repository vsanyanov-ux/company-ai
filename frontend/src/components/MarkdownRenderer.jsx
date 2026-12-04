import React from 'react';

/**
 * Проверяет, является ли URL безопасным для ссылки.
 */
function isSafeUrl(url) {
  return /^(https?:\/\/|mailto:)/i.test(url.trim());
}

/**
 * Разбирает inline-разметку Markdown (код, ссылки, жирный, курсив, зачёркивание)
 * в массив React-элементов без использования dangerouslySetInnerHTML.
 */
function renderInline(text, keyPrefix = 'in') {
  if (!text) return null;

  // Убираем обратный слеш перед экранированными спецсимволами
  const unescape = (str) => str.replace(/\\([\\`*_{}[\]()#+\-.!~|])/g, '$1');

  const tokens = [];
  // Порядок важен: сначала код, потом ссылки, потом *** / ** / __ / ~~ / * / _
  const pattern =
    /(`[^`\n]+`)|(\[([^\]\n]+)\]\(([^)\s]+)\))|(\*\*\*([^*\n]+?)\*\*\*)|(___([^_\n]+?)___)|(\*\*([^*\n]+?)\*\*)|(__([^_\n]+?)__)|(~~([^~\n]+?)~~)|(\*([^*\n]+?)\*)|((?:^|(?<=[\s(«"']))_([^_\n]+?)_(?=$|[\s.,:;!?»"')]))/g;

  let lastIndex = 0;
  let match;
  let idx = 0;

  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIndex) {
      tokens.push(unescape(text.slice(lastIndex, match.index)));
    }

    const key = `${keyPrefix}-${idx++}`;

    if (match[1]) {
      // `inline code`
      tokens.push(
        <code key={key} className="md-inline-code">
          {match[1].slice(1, -1)}
        </code>
      );
    } else if (match[2]) {
      // [label](url)
      const label = match[3];
      const url = match[4];
      if (isSafeUrl(url)) {
        tokens.push(
          <a key={key} href={url} target="_blank" rel="noopener noreferrer">
            {renderInline(label, key)}
          </a>
        );
      } else {
        tokens.push(unescape(match[0]));
      }
    } else if (match[5] || match[7]) {
      // ***bold italic*** или ___bold italic___
      const inner = match[6] ?? match[8];
      tokens.push(
        <strong key={key}>
          <em>{renderInline(inner, key)}</em>
        </strong>
      );
    } else if (match[9] || match[11]) {
      // **bold** или __bold__
      const inner = match[10] ?? match[12];
      tokens.push(<strong key={key}>{renderInline(inner, key)}</strong>);
    } else if (match[13]) {
      // ~~strike~~
      tokens.push(<del key={key}>{renderInline(match[14], key)}</del>);
    } else if (match[15] || match[17]) {
      // *italic* или _italic_
      const inner = match[16] ?? match[18];
      tokens.push(<em key={key}>{renderInline(inner, key)}</em>);
    }

    lastIndex = pattern.lastIndex;
  }

  if (lastIndex < text.length) {
    tokens.push(unescape(text.slice(lastIndex)));
  }

  return tokens.length === 1 ? tokens[0] : tokens;
}

/**
 * Разбирает строку таблицы Markdown в массив ячеек.
 */
function parseTableRow(line) {
  let trimmed = line.trim();
  if (trimmed.startsWith('|')) trimmed = trimmed.slice(1);
  if (trimmed.endsWith('|')) trimmed = trimmed.slice(0, -1);
  return trimmed.split('|').map((cell) => cell.trim());
}

/**
 * Проверяет, является ли строка разделителем заголовка таблицы (| --- | :---: |).
 */
function isTableSeparator(line) {
  const trimmed = line.trim();
  if (!trimmed.includes('|') || !trimmed.includes('-')) return false;
  const cells = parseTableRow(trimmed);
  return cells.length > 0 && cells.every((c) => /^:?-{3,}:?$/.test(c));
}

function getColumnAlignments(separatorLine) {
  return parseTableRow(separatorLine).map((cell) => {
    const left = cell.startsWith(':');
    const right = cell.endsWith(':');
    if (left && right) return 'center';
    if (right) return 'right';
    return 'left';
  });
}

function isHorizontalRule(line) {
  return /^\s*(?:[-*_]\s*){3,}$/.test(line);
}

function parseHeading(line) {
  const m = line.match(/^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$/);
  if (!m) return null;
  return { level: m[1].length, text: m[2] };
}

function parseListItem(line) {
  const ul = line.match(/^(\s*)[*+-]\s+(.*)$/);
  if (ul) {
    return { ordered: false, indent: ul[1].length, text: ul[2] };
  }
  const ol = line.match(/^(\s*)\d+[.)]\s+(.*)$/);
  if (ol) {
    return { ordered: true, indent: ol[1].length, text: ol[2] };
  }
  return null;
}

/**
 * Строит дерево вложенного списка из плоского массива пунктов.
 */
function renderListBlock(items, keyPrefix) {
  if (items.length === 0) return null;
  const baseIndent = items[0].indent;
  const isOrdered = items[0].ordered;
  const ListTag = isOrdered ? 'ol' : 'ul';

  const elements = [];
  let i = 0;

  while (i < items.length) {
    const current = items[i];
    const nested = [];
    let j = i + 1;
    while (j < items.length && items[j].indent > baseIndent) {
      nested.push(items[j]);
      j++;
    }

    const itemKey = `${keyPrefix}-li-${i}`;
    elements.push(
      <li key={itemKey}>
        <span>{renderInline(current.text, itemKey)}</span>
        {nested.length > 0 && renderListBlock(nested, `${itemKey}-sub`)}
      </li>
    );

    i = j;
  }

  return <ListTag key={keyPrefix}>{elements}</ListTag>;
}

/**
 * Безопасный и лёгкий рендерер Markdown-ответов ассистента.
 */
export default function MarkdownRenderer({ content }) {
  if (!content) return null;

  const lines = content.replace(/\r\n/g, '\n').split('\n');
  const blocks = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    // Пустые строки пропускаем
    if (!line.trim()) {
      i++;
      continue;
    }

    // 1. Блок кода ```...```
    const fenceMatch = line.match(/^\s*```(\S*)\s*$/);
    if (fenceMatch) {
      const lang = fenceMatch[1];
      const codeLines = [];
      i++;
      while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) {
        codeLines.push(lines[i]);
        i++;
      }
      if (i < lines.length) i++; // пропускаем закрывающий ```
      blocks.push(
        <div key={`code-${i}`} className="md-code-block">
          {lang && <div className="md-code-lang">{lang}</div>}
          <pre>
            <code>{codeLines.join('\n')}</code>
          </pre>
        </div>
      );
      continue;
    }

    // 2. Горизонтальный разделитель --- / *** / ___
    if (isHorizontalRule(line)) {
      blocks.push(<hr key={`hr-${i}`} />);
      i++;
      continue;
    }

    // 3. Заголовок #..######
    const heading = parseHeading(line);
    if (heading) {
      const Tag = `h${heading.level}`;
      blocks.push(
        <Tag key={`h-${i}`}>{renderInline(heading.text, `h-${i}`)}</Tag>
      );
      i++;
      continue;
    }

    // 4. Таблица (header + separator + rows)
    if (
      line.includes('|') &&
      i + 1 < lines.length &&
      isTableSeparator(lines[i + 1])
    ) {
      const headers = parseTableRow(line);
      const alignments = getColumnAlignments(lines[i + 1]);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].includes('|') && lines[i].trim() !== '') {
        rows.push(parseTableRow(lines[i]));
        i++;
      }
      blocks.push(
        <div key={`tbl-${i}`} className="md-table-wrap">
          <table>
            <thead>
              <tr>
                {headers.map((h, ci) => (
                  <th key={ci} style={{ textAlign: alignments[ci] || 'left' }}>
                    {renderInline(h, `th-${i}-${ci}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, ri) => (
                <tr key={ri}>
                  {headers.map((_, ci) => (
                    <td key={ci} style={{ textAlign: alignments[ci] || 'left' }}>
                      {renderInline(row[ci] ?? '', `td-${i}-${ri}-${ci}`)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      continue;
    }

    // 5. Цитата > ...
    if (/^\s*>\s?/.test(line)) {
      const quoteLines = [];
      while (i < lines.length && /^\s*>\s?/.test(lines[i])) {
        quoteLines.push(lines[i].replace(/^\s*>\s?/, ''));
        i++;
      }
      blocks.push(
        <blockquote key={`bq-${i}`}>
          {quoteLines.map((ql, qi) => (
            <p key={qi}>{renderInline(ql, `bq-${i}-${qi}`)}</p>
          ))}
        </blockquote>
      );
      continue;
    }

    // 6. Списки (*, -, +, 1.)
    const firstList = parseListItem(line);
    if (firstList) {
      const listItems = [firstList];
      i++;
      while (i < lines.length) {
        const nextLine = lines[i];
        if (!nextLine.trim()) {
          // Если после пустой строки сразу идёт продолжение того же списка — продолжаем
          if (i + 1 < lines.length && parseListItem(lines[i + 1])) {
            i++;
            continue;
          }
          break;
        }
        const parsed = parseListItem(nextLine);
        if (parsed) {
          listItems.push(parsed);
          i++;
        } else if (/^\s{2,}\S/.test(nextLine)) {
          // Продолжение текста предыдущего пункта списка на новой строке
          listItems[listItems.length - 1].text += ' ' + nextLine.trim();
          i++;
        } else {
          break;
        }
      }
      blocks.push(renderListBlock(listItems, `list-${i}`));
      continue;
    }

    // 7. Обычный абзац (объединяем соседние строки до пустой строки или блочного элемента)
    const paraLines = [line.trim()];
    i++;
    while (
      i < lines.length &&
      lines[i].trim() !== '' &&
      !isHorizontalRule(lines[i]) &&
      !parseHeading(lines[i]) &&
      !parseListItem(lines[i]) &&
      !/^\s*```/.test(lines[i]) &&
      !/^\s*>\s?/.test(lines[i]) &&
      !(lines[i].includes('|') && i + 1 < lines.length && isTableSeparator(lines[i + 1]))
    ) {
      paraLines.push(lines[i].trim());
      i++;
    }

    blocks.push(
      <p key={`p-${i}`}>
        {paraLines.map((pl, pi) => (
          <React.Fragment key={pi}>
            {pi > 0 && <br />}
            {renderInline(pl, `p-${i}-${pi}`)}
          </React.Fragment>
        ))}
      </p>
    );
  }

  return <div className="markdown-body">{blocks}</div>;
}
