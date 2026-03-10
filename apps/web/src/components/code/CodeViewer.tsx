"use client";
/**
 * CodeViewer — server-side Shiki syntax highlighted code block.
 * Supports 50+ languages and a dark VS Code Dark theme.
 */
import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui";

interface CodeViewerProps {
  code: string;
  language?: string;
  filename?: string;
  showLineNumbers?: boolean;
  highlightLines?: number[];
  className?: string;
  maxHeight?: string;
}

export function CodeViewer({
  code,
  language = "text",
  filename,
  showLineNumbers = true,
  highlightLines = [],
  className,
  maxHeight = "600px",
}: CodeViewerProps) {
  const [html, setHtml] = useState<string>("");
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const { codeToHtml } = await import("shiki");
        const highlighted = await codeToHtml(code, {
          lang: language,
          theme: "github-dark",
        });
        if (!cancelled) setHtml(highlighted);
      } catch {
        // Fallback: plain pre block
        if (!cancelled) setHtml(`<pre><code>${escapeHtml(code)}</code></pre>`);
      }
    })();
    return () => { cancelled = true; };
  }, [code, language]);

  const copy = async () => {
    await navigator.clipboard.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div className={cn("relative rounded-md border bg-[#0d1117] overflow-hidden", className)}>
      {filename && (
        <div className="flex items-center justify-between px-4 py-2 border-b border-white/10 bg-[#161b22]">
          <span className="text-xs text-muted-foreground font-mono">{filename}</span>
          <Button
            variant="ghost"
            size="sm"
            onClick={copy}
            className="h-7 text-xs text-muted-foreground hover:text-foreground"
          >
            {copied ? "Copied!" : "Copy"}
          </Button>
        </div>
      )}
      {!filename && (
        <Button
          variant="ghost"
          size="sm"
          onClick={copy}
          className="absolute top-2 right-2 z-10 h-7 text-xs text-muted-foreground hover:text-foreground"
        >
          {copied ? "✓" : "Copy"}
        </Button>
      )}
      <div
        className="overflow-auto text-sm"
        style={{ maxHeight }}
        dangerouslySetInnerHTML={{ __html: html }}
      />
    </div>
  );
}

function escapeHtml(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}
