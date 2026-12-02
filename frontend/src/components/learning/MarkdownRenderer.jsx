import React, { useState } from 'react';
import { Check, Copy, Code2 } from 'lucide-react';

const KEYWORD_REGEX =
  /\b(async|await|break|case|catch|class|const|continue|def|default|elif|else|export|extends|false|finally|for|from|function|if|import|in|interface|is|let|new|None|null|pass|raise|return|select|static|switch|throw|true|True|False|try|type|typeof|undefined|var|while|with|yield|SELECT|FROM|WHERE|JOIN|INSERT|UPDATE|DELETE|CREATE|TABLE)\b/g;

function highlightCodeLine(line, lineIdx) {
  const commentIdx = line.indexOf('//') !== -1 ? line.indexOf('//') : line.indexOf('#');
  const codePart = commentIdx >= 0 ? line.slice(0, commentIdx) : line;
  const commentPart = commentIdx >= 0 ? line.slice(commentIdx) : '';

  const tokens = [];
  let cursor = 0;
  const tokenRegex = /("[^"\\]*(?:\\.[^"\\]*)*"|'[^'\\]*(?:\\.[^'\\]*)*'|`[^`\\]*(?:\\.[^`\\]*)*`|\b\d+(?:\.\d+)?\b)/g;
  let match;

  while ((match = tokenRegex.exec(codePart)) !== null) {
    if (match.index > cursor) {
      tokens.push({ type: 'plain', text: codePart.slice(cursor, match.index) });
    }
    const val = match[0];
    tokens.push({
      type: val.startsWith('"') || val.startsWith("'") || val.startsWith('`') ? 'string' : 'number',
      text: val,
    });
    cursor = match.index + val.length;
  }
  if (cursor < codePart.length) {
    tokens.push({ type: 'plain', text: codePart.slice(cursor) });
  }

  return (
    <div key={lineIdx} className="leading-relaxed">
      {tokens.map((tok, i) => {
        if (tok.type === 'string') {
          return (
            <span key={i} className="text-emerald-300">
              {tok.text}
            </span>
          );
        }
        if (tok.type === 'number') {
          return (
            <span key={i} className="text-amber-300">
              {tok.text}
            </span>
          );
        }
        const parts = tok.text.split(KEYWORD_REGEX);
        return (
          <React.Fragment key={i}>
            {parts.map((part, j) =>
              j % 2 === 1 ? (
                <span key={j} className="font-semibold text-sky-300">
                  {part}
                </span>
              ) : (
                <React.Fragment key={j}>{part}</React.Fragment>
              )
            )}
          </React.Fragment>
        );
      })}
      {commentPart && <span className="italic text-slate-400">{commentPart}</span>}
    </div>
  );
}

function CodeBlock({ language, code }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };

  const lines = code.split('\n');

  return (
    <div className="my-3 overflow-hidden rounded-lg border border-slate-800 bg-slate-950 text-slate-100 shadow-sm">
      <div className="flex items-center justify-between border-b border-slate-800 bg-slate-900 px-3 py-1.5 text-xs text-slate-300">
        <span className="inline-flex items-center gap-1.5 font-mono uppercase tracking-wide text-slate-400">
          <Code2 className="h-3.5 w-3.5 text-teal-400" />
          {language || 'code'}
        </span>
        <button
          type="button"
          onClick={handleCopy}
          className="inline-flex items-center gap-1 rounded px-2 py-0.5 text-xs font-medium text-slate-300 hover:bg-slate-800 hover:text-white transition-colors"
          aria-label="Copy code block"
        >
          {copied ? (
            <>
              <Check className="h-3.5 w-3.5 text-emerald-400" />
              <span className="text-emerald-300">Copied</span>
            </>
          ) : (
            <>
              <Copy className="h-3.5 w-3.5" />
              <span>Copy code</span>
            </>
          )}
        </button>
      </div>
      <pre className="overflow-x-auto p-3 text-xs sm:text-[13px] font-mono">
        <code>{lines.map((line, idx) => highlightCodeLine(line, idx))}</code>
      </pre>
    </div>
  );
}

function renderInline(text) {
  const segments = text.split(/(`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*)/g);
  return segments.map((seg, idx) => {
    if (!seg) return null;
    if (seg.startsWith('`') && seg.endsWith('`') && seg.length > 2) {
      return (
        <code
          key={idx}
          className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[12px] text-teal-800 border border-slate-200"
        >
          {seg.slice(1, -1)}
        </code>
      );
    }
    if (seg.startsWith('**') && seg.endsWith('**') && seg.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-slate-900">
          {seg.slice(2, -2)}
        </strong>
      );
    }
    if (seg.startsWith('*') && seg.endsWith('*') && seg.length > 2) {
      return (
        <em key={idx} className="italic">
          {seg.slice(1, -1)}
        </em>
      );
    }
    return <React.Fragment key={idx}>{seg}</React.Fragment>;
  });
}

function renderTextBlocks(markdown, keyPrefix) {
  const lines = markdown.split('\n');
  const elements = [];
  let listItems = [];
  let listType = null;

  const flushList = (idx) => {
    if (listItems.length === 0) return;
    if (listType === 'ol') {
      elements.push(
        <ol key={`${keyPrefix}-ol-${idx}`} className="my-2 list-decimal space-y-1 pl-5 text-sm text-slate-700">
          {listItems.map((item, liIdx) => (
            <li key={liIdx}>{renderInline(item)}</li>
          ))}
        </ol>
      );
    } else {
      elements.push(
        <ul key={`${keyPrefix}-ul-${idx}`} className="my-2 list-disc space-y-1 pl-5 text-sm text-slate-700">
          {listItems.map((item, liIdx) => (
            <li key={liIdx}>{renderInline(item)}</li>
          ))}
        </ul>
      );
    }
    listItems = [];
    listType = null;
  };

  lines.forEach((rawLine, idx) => {
    const line = rawLine.trimEnd();
    const trimmed = line.trim();

    if (!trimmed) {
      flushList(idx);
      return;
    }

    const olMatch = trimmed.match(/^\d+\.\s+(.*)$/);
    const ulMatch = trimmed.match(/^[-*•]\s+(.*)$/);

    if (olMatch) {
      if (listType && listType !== 'ol') flushList(idx);
      listType = 'ol';
      listItems.push(olMatch[1]);
      return;
    }
    if (ulMatch) {
      if (listType && listType !== 'ul') flushList(idx);
      listType = 'ul';
      listItems.push(ulMatch[1]);
      return;
    }

    flushList(idx);

    if (trimmed.startsWith('### ')) {
      elements.push(
        <h4 key={`${keyPrefix}-h3-${idx}`} className="mt-3 mb-1 text-sm font-semibold text-slate-900">
          {renderInline(trimmed.slice(4))}
        </h4>
      );
    } else if (trimmed.startsWith('## ')) {
      elements.push(
        <h3 key={`${keyPrefix}-h2-${idx}`} className="mt-3.5 mb-1.5 text-base font-semibold text-slate-900">
          {renderInline(trimmed.slice(3))}
        </h3>
      );
    } else if (trimmed.startsWith('# ')) {
      elements.push(
        <h2 key={`${keyPrefix}-h1-${idx}`} className="mt-4 mb-2 text-lg font-bold text-slate-900">
          {renderInline(trimmed.slice(2))}
        </h2>
      );
    } else if (trimmed.startsWith('> ')) {
      elements.push(
        <blockquote
          key={`${keyPrefix}-bq-${idx}`}
          className="my-2 border-l-3 border-teal-500 bg-teal-50/50 pl-3 py-1 text-sm text-slate-700 italic"
        >
          {renderInline(trimmed.slice(2))}
        </blockquote>
      );
    } else {
      elements.push(
        <p key={`${keyPrefix}-p-${idx}`} className="my-1.5 text-sm leading-relaxed text-slate-700">
          {renderInline(trimmed)}
        </p>
      );
    }
  });

  flushList(lines.length);
  return elements;
}

export function MarkdownRenderer({ content }) {
  const raw = String(content || '');
  const parts = [];
  const fenceRegex = /```([a-zA-Z0-9_+-]*)\n([\s\S]*?)```/g;
  let lastIndex = 0;
  let match;

  while ((match = fenceRegex.exec(raw)) !== null) {
    if (match.index > lastIndex) {
      parts.push({ type: 'text', value: raw.slice(lastIndex, match.index) });
    }
    parts.push({ type: 'code', language: match[1] || 'text', value: match[2].replace(/\n$/, '') });
    lastIndex = fenceRegex.lastIndex;
  }

  if (lastIndex < raw.length) {
    parts.push({ type: 'text', value: raw.slice(lastIndex) });
  }

  return (
    <div className="space-y-1 break-words">
      {parts.map((part, idx) =>
        part.type === 'code' ? (
          <CodeBlock key={`code-${idx}`} language={part.language} code={part.value} />
        ) : (
          <React.Fragment key={`text-${idx}`}>{renderTextBlocks(part.value, `blk-${idx}`)}</React.Fragment>
        )
      )}
    </div>
  );
}
