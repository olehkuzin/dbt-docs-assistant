import { Fragment, useState } from "react";
import type { ReactNode } from "react";
import { Lexer } from "marked";
import type { Token, Tokens } from "marked";
import { Icon } from "./Icon";

export function safeHref(value: string) {
  try {
    const url = new URL(value);
    return ["https:", "http:"].includes(url.protocol) ? url.href : undefined;
  } catch {
    return undefined;
  }
}
function CodeBlock({ code, language }: { code: string; language?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="code-block">
      <div>
        <span>{language || "Code"}</span>
        <button
          className="text-button"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(code);
              setCopied(true);
            } catch {
              setCopied(false);
            }
          }}
        >
          <Icon name={copied ? "check" : "copy"} size={14} />
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre>
        <code>{code}</code>
      </pre>
    </div>
  );
}
export function Markdown({
  text,
  onCitation,
}: {
  text: string;
  onCitation?: (number: number) => void;
}) {
  function plain(value: string): ReactNode {
    return value.split(/(\[c\d+\])/gi).map((part, i) => {
      const match = /^\[c(\d+)\]$/i.exec(part);
      return match && onCitation ? (
        <button
          key={i}
          className="inline-citation"
          aria-label={`Read citation ${match[1]}`}
          onClick={() => onCitation(Number(match[1]))}
        >
          {match[1]}
        </button>
      ) : (
        part
      );
    });
  }
  function render(tokens: Token[]): ReactNode {
    return tokens.map((token, i) => {
      const child =
        "tokens" in token && token.tokens
          ? render(token.tokens)
          : "text" in token
            ? plain(String(token.text))
            : null;
      switch (token.type) {
        case "space":
          return null;
        case "paragraph":
          return <p key={i}>{child}</p>;
        case "heading": {
          const t = token as Tokens.Heading;
          return t.depth <= 2 ? (
            <h3 key={i}>{child}</h3>
          ) : (
            <h4 key={i}>{child}</h4>
          );
        }
        case "strong":
          return <strong key={i}>{child}</strong>;
        case "em":
          return <em key={i}>{child}</em>;
        case "del":
          return <del key={i}>{child}</del>;
        case "codespan":
          return <code key={i}>{token.text}</code>;
        case "code":
          return <CodeBlock key={i} code={token.text} language={token.lang} />;
        case "br":
          return <br key={i} />;
        case "hr":
          return <hr key={i} />;
        case "blockquote":
          return <blockquote key={i}>{child}</blockquote>;
        case "list": {
          const t = token as Tokens.List;
          const list = t.items.map((item, j) => (
            <li key={j}>{render(item.tokens)}</li>
          ));
          return t.ordered ? (
            <ol key={i} start={t.start || 1}>
              {list}
            </ol>
          ) : (
            <ul key={i}>{list}</ul>
          );
        }
        case "link": {
          const t = token as Tokens.Link;
          const href = safeHref(t.href);
          return href ? (
            <a key={i} href={href} target="_blank" rel="noopener noreferrer">
              {child}
            </a>
          ) : (
            <Fragment key={i}>{child}</Fragment>
          );
        }
        case "table": {
          const t = token as Tokens.Table;
          return (
            <div className="table-scroll" key={i}>
              <table>
                <thead>
                  <tr>
                    {t.header.map((c, j) => (
                      <th key={j}>{render(c.tokens)}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {t.rows.map((r, j) => (
                    <tr key={j}>
                      {r.map((c, k) => (
                        <td key={k}>{render(c.tokens)}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        }
        // Raw HTML and images are displayed as text: model output cannot inject markup or tracking requests.
        case "html":
        case "image":
          return <Fragment key={i}>{plain(token.raw)}</Fragment>;
        default:
          return <Fragment key={i}>{child}</Fragment>;
      }
    });
  }
  return <div className="markdown">{render(Lexer.lex(text))}</div>;
}
