"use client";

import React, { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { BookOpen, Copy, Download, ExternalLink, FileText, Search, ZoomIn } from "lucide-react";
import { API_BASE, apiFetch } from "@/lib/api";
import { useApp } from "@/components/providers";
import { Badge, Button, Card, CardContent, CardHeader, Input } from "@/components/ui/primitives";

type MdBlock =
  | { type: "h1" | "h2" | "h3"; text: string }
  | { type: "p"; text: string }
  | { type: "quote"; lines: string[] }
  | { type: "code"; lang: string; content: string }
  | { type: "image"; alt: string; filename: string }
  | { type: "table"; headers: string[]; rows: string[][] }
  | { type: "ul" | "ol"; items: string[] }
  | { type: "hr" };

function parseMarkdown(md: string): MdBlock[] {
  const lines = md.split("\n");
  const blocks: MdBlock[] = [];
  let i = 0;

  while (i < lines.length) {
    const raw = lines[i];
    const s = raw.trim();

    if (!s) {
      i++;
      continue;
    }

    if (s.startsWith("```")) {
      const lang = s.slice(3).trim();
      const buf: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith("```")) {
        buf.push(lines[i]);
        i++;
      }
      blocks.push({ type: "code", lang, content: buf.join("\n") });
      i++;
      continue;
    }

    const imgMatch = s.match(/^!\[([^\]]*)\]\(([^)]+)\)$/);
    if (imgMatch) {
      const parts = imgMatch[2].split("/");
      blocks.push({ type: "image", alt: imgMatch[1], filename: parts[parts.length - 1] });
      i++;
      continue;
    }

    if (s.startsWith("|") && i + 1 < lines.length && /^\|[\s:\-|]+\|$/.test(lines[i + 1].trim())) {
      const headers = s.replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
      const rows: string[][] = [];
      i += 2;
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        rows.push(lines[i].trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim()));
        i++;
      }
      blocks.push({ type: "table", headers, rows });
      continue;
    }

    if (s === "---" || s === "***") {
      blocks.push({ type: "hr" });
      i++;
      continue;
    }

    if (s.startsWith("### ")) {
      blocks.push({ type: "h3", text: s.slice(4) });
      i++;
      continue;
    }
    if (s.startsWith("## ")) {
      blocks.push({ type: "h2", text: s.slice(3) });
      i++;
      continue;
    }
    if (s.startsWith("# ")) {
      blocks.push({ type: "h1", text: s.slice(2) });
      i++;
      continue;
    }

    if (s.startsWith(">")) {
      const q: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith(">")) {
        q.push(lines[i].trim().replace(/^>\s?/, ""));
        i++;
      }
      blocks.push({ type: "quote", lines: q });
      continue;
    }

    if (/^[\-\*]\s+/.test(s)) {
      const items: string[] = [];
      while (i < lines.length && /^[\-\*]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^[\-\*]\s+/, ""));
        i++;
      }
      blocks.push({ type: "ul", items });
      continue;
    }

    if (/^\d+\.\s+/.test(s)) {
      const items: string[] = [];
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^\d+\.\s+/, ""));
        i++;
      }
      blocks.push({ type: "ol", items });
      continue;
    }

    blocks.push({ type: "p", text: s });
    i++;
  }
  return blocks;
}

function renderInline(text: string): React.ReactNode {
  const cleaned = text.replace(/<br\s*\/?>/gi, " · ").replace(/\[([^\]]+)\]\(([^)]+)\)/g, "$1");
  const parts = cleaned.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={idx} className="font-semibold text-slate-900">{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code key={idx} className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-800">
          {part.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

export default function LiveUserManualPage() {
  const { user, notify } = useApp();
  const [activeSlug, setActiveSlug] = useState<string>("complete");
  const [filterText, setFilterText] = useState("");
  const [lightboxImg, setLightboxImg] = useState<{ src: string; alt: string } | null>(null);

  // Auto-select manual matching logged-in user's primary role on initial load
  useEffect(() => {
    if (!user?.roles?.length) return;
    if (user.roles.includes("operator")) setActiveSlug("operator");
    else if (user.roles.includes("reviewer")) setActiveSlug("reviewer");
    else if (user.roles.includes("developer")) setActiveSlug("developer");
    else if (user.roles.includes("administrator")) setActiveSlug("administrator");
  }, [user]);

  const listQ = useQuery({
    queryKey: ["manuals-catalog"],
    queryFn: () => apiFetch<any[]>("/manuals"),
  });

  const contentQ = useQuery({
    queryKey: ["manual-content", activeSlug],
    queryFn: () => apiFetch<any>(`/manuals/${activeSlug}`),
    enabled: !!activeSlug,
  });

  const blocks = useMemo(() => {
    const all = parseMarkdown(contentQ.data?.markdown || "");
    if (!filterText.trim()) return all;
    const q = filterText.toLowerCase();
    return all.filter((b) => {
      if (b.type === "h1" || b.type === "h2" || b.type === "h3" || b.type === "p") return b.text.toLowerCase().includes(q);
      if (b.type === "quote") return b.lines.some((l) => l.toLowerCase().includes(q));
      if (b.type === "code") return b.content.toLowerCase().includes(q);
      if (b.type === "image") return b.alt.toLowerCase().includes(q);
      if (b.type === "ul" || b.type === "ol") return b.items.some((it) => it.toLowerCase().includes(q));
      if (b.type === "table") return b.headers.some((h) => h.toLowerCase().includes(q)) || b.rows.some((r) => r.some((c) => c.toLowerCase().includes(q)));
      return false;
    });
  }, [contentQ.data?.markdown, filterText]);

  const pdfDownloadUrl = `${API_BASE}/manuals/${activeSlug}/pdf`;
  const pdfInlineUrl = `${API_BASE}/manuals/${activeSlug}/pdf?inline=true`;
  const completePdfUrl = `${API_BASE}/manuals/complete/pdf`;

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold flex items-center gap-2">
            <BookOpen className="h-5 w-5 text-primary" />
            User Manual Live &amp; PDF (Berbasis Role)
          </h1>
          <p className="text-xs text-muted-foreground">
            Panduan interaktif lengkap dengan 20 screenshot asli aplikasi dan contoh memasukkan data — tersedia langsung di browser maupun sebagai berkas PDF siap cetak.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <a href={pdfInlineUrl} target="_blank" rel="noreferrer">
            <Button size="sm" variant="outline">
              <ExternalLink className="h-3.5 w-3.5" /> Preview PDF
            </Button>
          </a>
          <a href={pdfDownloadUrl} download>
            <Button size="sm" variant="secondary">
              <Download className="h-3.5 w-3.5" /> Unduh PDF Role Ini
            </Button>
          </a>
          <a href={completePdfUrl} download>
            <Button size="sm">
              <FileText className="h-3.5 w-3.5" /> Unduh PDF Lengkap (Semua Role)
            </Button>
          </a>
        </div>
      </div>

      {/* Role Selector Tabs + Quick Search */}
      <Card>
        <CardContent className="p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-1.5">
            {(listQ.data || []).map((m) => (
              <Button
                key={m.slug}
                size="sm"
                variant={activeSlug === m.slug ? "primary" : "outline"}
                onClick={() => setActiveSlug(m.slug)}
              >
                {m.title}
                {m.pdf_size_kb > 0 && (
                  <span className="ml-1 text-[10px] opacity-75">({m.pdf_size_kb} KB)</span>
                )}
              </Button>
            ))}
          </div>
          <div className="relative w-full sm:w-64">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              value={filterText}
              onChange={(e) => setFilterText(e.target.value)}
              placeholder="Cari langkah / kata kunci..."
              className="pl-8 h-9"
            />
          </div>
        </CardContent>
      </Card>

      {/* Live Manual Content */}
      <Card>
        <CardHeader
          title={contentQ.data?.title || "Memuat User Manual..."}
          description={contentQ.data?.description}
          action={
            contentQ.data?.has_pdf && (
              <Badge variant="success">PDF Tersedia · {contentQ.data.pdf_filename}</Badge>
            )
          }
        />
        <CardContent className="p-6 max-w-4xl space-y-3 text-sm leading-relaxed text-slate-700">
          {blocks.map((b, idx) => {
            if (b.type === "h1") {
              return (
                <h1 key={idx} className="text-2xl font-bold text-slate-900 border-b pb-2 pt-2">
                  {renderInline(b.text)}
                </h1>
              );
            }
            if (b.type === "h2") {
              return (
                <h2 key={idx} className="text-lg font-bold text-slate-900 border-l-4 border-primary pl-3 pt-4">
                  {renderInline(b.text)}
                </h2>
              );
            }
            if (b.type === "h3") {
              return (
                <h3 key={idx} className="text-base font-semibold text-blue-800 pt-3">
                  {renderInline(b.text)}
                </h3>
              );
            }
            if (b.type === "p") {
              return <p key={idx}>{renderInline(b.text)}</p>;
            }
            if (b.type === "hr") {
              return <hr key={idx} className="my-4 border-slate-200" />;
            }
            if (b.type === "quote") {
              return (
                <blockquote key={idx} className="rounded-r-lg border-l-4 border-primary bg-blue-50/70 px-4 py-3 text-xs text-blue-950 space-y-1">
                  {b.lines.map((l, j) => (
                    <div key={j}>{renderInline(l)}</div>
                  ))}
                </blockquote>
              );
            }
            if (b.type === "ul") {
              return (
                <ul key={idx} className="list-disc pl-6 space-y-1.5">
                  {b.items.map((it, j) => (
                    <li key={j}>{renderInline(it)}</li>
                  ))}
                </ul>
              );
            }
            if (b.type === "ol") {
              return (
                <ol key={idx} className="list-decimal pl-6 space-y-1.5">
                  {b.items.map((it, j) => (
                    <li key={j}>{renderInline(it)}</li>
                  ))}
                </ol>
              );
            }
            if (b.type === "table") {
              return (
                <div key={idx} className="overflow-x-auto my-3">
                  <table className="w-full border-collapse text-xs">
                    <thead>
                      <tr className="bg-slate-100">
                        {b.headers.map((h, j) => (
                          <th key={j} className="border px-3 py-2 text-left font-semibold text-slate-900">
                            {renderInline(h)}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {b.rows.map((r, ri) => (
                        <tr key={ri} className="odd:bg-white even:bg-slate-50/60">
                          {r.map((cell, ci) => (
                            <td key={ci} className="border px-3 py-2 align-top">
                              {renderInline(cell)}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              );
            }
            if (b.type === "code") {
              return (
                <div key={idx} className="relative my-3">
                  <button
                    onClick={() => {
                      navigator.clipboard.writeText(b.content);
                      notify("Kode disalin ke clipboard.", "success");
                    }}
                    className="absolute right-2 top-2 inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-1 text-[10px] text-slate-200 hover:bg-slate-700"
                  >
                    <Copy className="h-3 w-3" /> Salin
                  </button>
                  <pre className="rounded-lg bg-slate-950 p-4 font-mono text-xs text-slate-100 overflow-x-auto">
                    {b.content}
                  </pre>
                </div>
              );
            }
            if (b.type === "image") {
              const src = `${API_BASE}/manuals/screenshots/${encodeURIComponent(b.filename)}`;
              return (
                <figure key={idx} className="my-4 rounded-xl border bg-slate-50 p-3">
                  <div
                    className="group relative cursor-zoom-in overflow-hidden rounded-lg border bg-white"
                    onClick={() => setLightboxImg({ src, alt: b.alt })}
                  >
                    <img src={src} alt={b.alt} className="w-full h-auto block" />
                    <div className="absolute bottom-2 right-2 flex items-center gap-1 rounded-md bg-slate-900/75 px-2.5 py-1 text-[11px] text-white opacity-90 group-hover:opacity-100">
                      <ZoomIn className="h-3.5 w-3.5" /> Klik untuk perbesar
                    </div>
                  </div>
                  <figcaption className="mt-2 text-center text-xs italic text-muted-foreground">
                    {b.alt}
                  </figcaption>
                </figure>
              );
            }
            return null;
          })}
        </CardContent>
      </Card>

      {/* Lightbox Zoom Modal */}
      {lightboxImg && (
        <div
          className="fixed inset-0 z-50 flex flex-col items-center justify-center bg-slate-950/85 p-6 backdrop-blur-xs"
          onClick={() => setLightboxImg(null)}
        >
          <div className="max-w-6xl w-full space-y-2" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between text-white text-xs">
              <span className="font-medium">{lightboxImg.alt}</span>
              <button
                onClick={() => setLightboxImg(null)}
                className="rounded bg-white/15 px-3 py-1 hover:bg-white/25"
              >
                Tutup (ESC)
              </button>
            </div>
            <img
              src={lightboxImg.src}
              alt={lightboxImg.alt}
              className="max-h-[82vh] w-full object-contain rounded-lg border border-slate-700 bg-white shadow-2xl"
            />
          </div>
        </div>
      )}
    </div>
  );
}
