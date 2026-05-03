"use client";

import { useState } from "react";
import { getDownloadUrl, getGeneratedFile } from "@/lib/api";
import type { FileTreeNode, GeneratedFilePreview } from "@/lib/types";

export function GeneratedRepoPreview({ jobId, tree }: { jobId?: string; tree?: FileTreeNode }) {
  const [preview, setPreview] = useState<GeneratedFilePreview>();
  const [error, setError] = useState<string | null>(null);

  if (!jobId || !tree) {
    return null;
  }
  const activeJobId = jobId;

  async function openFile(path: string) {
    setError(null);
    try {
      setPreview(await getGeneratedFile(activeJobId, path));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to preview file.");
    }
  }

  return (
    <section className="grid gap-5 lg:grid-cols-[minmax(280px,0.9fr)_minmax(0,1.4fr)]">
      <div className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-ink">Generated Repo File Tree</h2>
            <p className="mt-1 text-sm text-steel">Preview scaffolds, reports, and machine-readable artifacts.</p>
          </div>
          <a href={getDownloadUrl(activeJobId)} className="rounded-md bg-signal px-3 py-2 text-sm font-semibold text-white">
            Download ZIP
          </a>
        </div>
        <div className="mt-4 grid gap-2 text-sm">
          <Legend />
          <TreeNode node={tree} onOpen={openFile} />
        </div>
      </div>

      <div className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-lg font-semibold text-ink">File Preview</h2>
        {error ? <div className="mt-3 rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">{error}</div> : null}
        {preview ? (
          <div className="mt-4">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-sm">
              <span className="font-semibold text-ink">{preview.path}</span>
              <span className="text-steel">{preview.size_bytes} bytes</span>
            </div>
            <pre className="max-h-[520px] overflow-auto rounded-md bg-[#0f1720] p-4 text-xs leading-relaxed text-slate-100">
              <code>{preview.content}</code>
            </pre>
          </div>
        ) : (
          <p className="mt-4 text-sm text-steel">Select a safe text file from the generated tree to inspect it.</p>
        )}
      </div>
    </section>
  );
}

function TreeNode({ node, onOpen, depth = 0 }: { node: FileTreeNode; onOpen: (path: string) => void; depth?: number }) {
  if (node.path === "") {
    return (
      <div className="grid gap-1">
        {(node.children ?? []).map((child) => (
          <TreeNode key={child.path || child.name} node={child} onOpen={onOpen} depth={0} />
        ))}
      </div>
    );
  }
  const label = scaffoldLabel(node);
  return (
    <div style={{ marginLeft: depth * 14 }}>
      {node.type === "directory" ? (
        <div className="mt-2">
          <div className="font-semibold text-ink">{node.name} {label ? <span className="ml-2 rounded-md bg-mist px-2 py-1 text-xs text-steel">{label}</span> : null}</div>
          <div className="mt-1 grid gap-1">
            {(node.children ?? []).map((child) => (
              <TreeNode key={child.path || child.name} node={child} onOpen={onOpen} depth={depth + 1} />
            ))}
          </div>
        </div>
      ) : (
        <button type="button" onClick={() => onOpen(node.path)} className="block w-full truncate rounded-md px-2 py-1 text-left text-steel hover:bg-mist hover:text-ink">
          {node.name}
        </button>
      )}
    </div>
  );
}

function Legend() {
  return (
    <div className="grid gap-1 rounded-md bg-[#f8fbfc] p-3 text-steel">
      <div>SwiftUI app scaffold: `generated/swiftui_app`</div>
      <div>Kotlin app scaffold: `generated/kotlin_compose_app`</div>
      <div>KMP shared module: `generated/kmp_shared_module`</div>
      <div>Reports: markdown and JSON files at the output root</div>
    </div>
  );
}

function scaffoldLabel(node: FileTreeNode) {
  if (node.path === "generated/swiftui_app") return "SwiftUI app scaffold";
  if (node.path === "generated/kotlin_compose_app") return "Kotlin app scaffold";
  if (node.path === "generated/kmp_shared_module") return "KMP shared module";
  if (node.name === "generated") return "Generated scaffolds";
  return "";
}
