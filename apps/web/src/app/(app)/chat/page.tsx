"use client";
/**
 * AI Chat page — real-time streaming chat over any analyzed codebase.
 * Uses Server-Sent Events (SSE) with the Groq LLM backend.
 */
import { useState, useRef, useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Send,
  Bot,
  User,
  Zap,
  FileCode,
  Loader2,
} from "lucide-react";
import { Button, Input, Spinner, Badge, Card } from "@/components/ui";
import { CodeViewer } from "@/components/code/CodeViewer";
import { qaApi } from "@/lib/api";
import { useRepoStore } from "@/store";
import { getAccessToken } from "@/lib/api";
import { cn } from "@/lib/utils";

interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: Array<{ file_path?: string; name?: string }>;
  streaming?: boolean;
}

interface Session {
  id: string;
  title: string;
  created_at: string;
}

export default function ChatPage() {
  const { repoId, repoName } = useRepoStore();
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [useGraph, setUseGraph] = useState(true);
  const bottomRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  const { data: sessions = [] } = useQuery<Session[]>({
    queryKey: ["chat-sessions", repoId],
    queryFn: () =>
      repoId ? qaApi.getSessions(repoId).then((r) => r.data) : Promise.resolve([]),
    enabled: !!repoId,
  });

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const sendMessage = async () => {
    if (!input.trim() || !repoId || streaming) return;

    const userMsg: Message = {
      id: Date.now().toString(),
      role: "user",
      content: input.trim(),
    };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setStreaming(true);

    const assistantId = (Date.now() + 1).toString();
    const assistantMsg: Message = {
      id: assistantId,
      role: "assistant",
      content: "",
      streaming: true,
    };
    setMessages((prev) => [...prev, assistantMsg]);

    const ctrl = new AbortController();
    abortRef.current = ctrl;

    try {
      const token = getAccessToken();
      const resp = await fetch(qaApi.streamUrl(repoId), {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          question: userMsg.content,
          session_id: sessionId,
          use_graph: useGraph,
          top_k: 10,
        }),
        signal: ctrl.signal,
      });

      if (!resp.body) throw new Error("No response body");
      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() ?? "";

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          try {
            const evt = JSON.parse(line.slice(6));
            if (evt.type === "meta") {
              if (!sessionId) setSessionId(evt.session_id);
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId ? { ...m, sources: evt.sources } : m
                )
              );
            } else if (evt.type === "chunk") {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId
                    ? { ...m, content: m.content + evt.content }
                    : m
                )
              );
            } else if (evt.type === "done") {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId ? { ...m, streaming: false } : m
                )
              );
            }
          } catch {}
        }
      }
    } catch (err: unknown) {
      if ((err as Error).name !== "AbortError") {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? {
                  ...m,
                  content: "Sorry, something went wrong. Please try again.",
                  streaming: false,
                }
              : m
          )
        );
      }
    } finally {
      setStreaming(false);
      abortRef.current = null;
    }
  };

  const SUGGESTIONS = [
    "Explain the overall architecture of this codebase",
    "What are the most complex functions?",
    "Find all API endpoint handlers",
    "How does authentication work?",
    "What external dependencies are used?",
  ];

  if (!repoId) {
    return (
      <div className="flex items-center justify-center h-full p-6">
        <Card className="p-8 text-center max-w-md">
          <Bot className="h-12 w-12 mx-auto mb-4 text-muted-foreground" />
          <h2 className="text-lg font-semibold mb-2">No repository selected</h2>
          <p className="text-muted-foreground text-sm">
            Go to Dashboard and open a repository to start chatting.
          </p>
        </Card>
      </div>
    );
  }

  return (
    <div className="flex h-full">
      {/* Sessions sidebar */}
      <div className="w-64 border-r flex flex-col bg-card flex-shrink-0">
        <div className="p-4 border-b">
          <h2 className="text-sm font-semibold">Chat History</h2>
        </div>
        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          <button
            className={cn(
              "w-full text-left px-3 py-2 rounded-md text-sm transition-colors",
              !sessionId
                ? "bg-primary/10 text-primary"
                : "text-muted-foreground hover:bg-accent"
            )}
            onClick={() => { setSessionId(null); setMessages([]); }}
          >
            + New Chat
          </button>
          {sessions.map((s) => (
            <button
              key={s.id}
              className={cn(
                "w-full text-left px-3 py-2 rounded-md text-sm transition-colors truncate",
                sessionId === s.id
                  ? "bg-primary/10 text-primary"
                  : "text-muted-foreground hover:bg-accent"
              )}
              onClick={() => setSessionId(s.id)}
            >
              {s.title || "Untitled"}
            </button>
          ))}
        </div>
      </div>

      {/* Chat area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Header */}
        <div className="px-6 py-3 border-b flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Bot className="h-4 w-4 text-primary" />
            <span className="text-sm font-medium">{repoName}</span>
          </div>
          <label className="flex items-center gap-2 text-xs text-muted-foreground cursor-pointer">
            <input
              type="checkbox"
              checked={useGraph}
              onChange={(e) => setUseGraph(e.target.checked)}
              className="rounded"
            />
            Graph-aware RAG
          </label>
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {messages.length === 0 && (
            <div className="max-w-xl mx-auto space-y-6 pt-8">
              <div className="text-center">
                <Bot className="h-10 w-10 mx-auto mb-3 text-primary" />
                <h2 className="text-lg font-semibold">Ask anything about your code</h2>
                <p className="text-sm text-muted-foreground mt-1">
                  Powered by Groq LLaMA 3.3 + graph-aware RAG
                </p>
              </div>
              <div className="grid gap-2">
                {SUGGESTIONS.map((s) => (
                  <button
                    key={s}
                    className="text-left text-sm px-4 py-2 rounded-md border hover:bg-accent transition-colors"
                    onClick={() => { setInput(s); }}
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((msg) => (
            <div
              key={msg.id}
              className={cn(
                "flex gap-3",
                msg.role === "user" ? "flex-row-reverse" : "flex-row"
              )}
            >
              <div
                className={cn(
                  "h-7 w-7 rounded-full flex items-center justify-center flex-shrink-0 mt-1",
                  msg.role === "user"
                    ? "bg-primary text-primary-foreground"
                    : "bg-muted"
                )}
              >
                {msg.role === "user" ? (
                  <User className="h-3.5 w-3.5" />
                ) : (
                  <Bot className="h-3.5 w-3.5" />
                )}
              </div>
              <div
                className={cn(
                  "max-w-[75%] space-y-2",
                  msg.role === "user" && "items-end"
                )}
              >
                <div
                  className={cn(
                    "rounded-lg px-4 py-3 text-sm",
                    msg.role === "user"
                      ? "bg-primary text-primary-foreground"
                      : "bg-muted"
                  )}
                >
                  <MessageContent content={msg.content} />
                  {msg.streaming && <span className="typing-cursor" />}
                </div>
                {msg.sources && msg.sources.length > 0 && (
                  <div className="flex flex-wrap gap-1">
                    {msg.sources.map((s, i) => (
                      <Badge key={i} variant="outline" className="text-xs gap-1">
                        <FileCode className="h-3 w-3" />
                        {s.name || s.file_path?.split("/").pop() || "source"}
                      </Badge>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))}
          <div ref={bottomRef} />
        </div>

        {/* Input */}
        <div className="p-4 border-t bg-card">
          <div className="flex gap-2">
            <Input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  sendMessage();
                }
              }}
              placeholder="Ask about the codebase…"
              className="flex-1"
              disabled={streaming}
            />
            <Button
              onClick={streaming ? () => abortRef.current?.abort() : sendMessage}
              disabled={!input.trim() && !streaming}
              variant={streaming ? "destructive" : "default"}
              size="icon"
            >
              {streaming ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Send className="h-4 w-4" />
              )}
            </Button>
          </div>
          <p className="text-xs text-muted-foreground mt-2 text-center">
            <Zap className="h-3 w-3 inline mr-1" />
            Powered by Groq LLaMA 3.3-70b · Graph-expanded RAG · SSE Streaming
          </p>
        </div>
      </div>
    </div>
  );
}

// Simple markdown-lite renderer for code blocks in chat
function MessageContent({ content }: { content: string }) {
  const parts = content.split(/(```[\s\S]*?```)/g);
  return (
    <>
      {parts.map((part, i) => {
        if (part.startsWith("```")) {
          const lines = part.slice(3).split("\n");
          const lang = lines[0].trim();
          const code = lines.slice(1, -1).join("\n");
          return (
            <CodeViewer
              key={i}
              code={code}
              language={lang || "text"}
              className="mt-2 mb-2"
              maxHeight="300px"
            />
          );
        }
        return (
          <span key={i} className="whitespace-pre-wrap">
            {part}
          </span>
        );
      })}
    </>
  );
}
