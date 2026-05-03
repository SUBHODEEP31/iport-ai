"use client";

import { Play } from "lucide-react";
import type { JobInput, MigrationTarget } from "@/lib/types";
import { MigrationDirectionSelector } from "./MigrationDirectionSelector";

export function UploadPanel({
  input,
  busy,
  onChange,
  onSubmit
}: {
  input: JobInput;
  busy: boolean;
  onChange: (input: JobInput) => void;
  onSubmit: () => void;
}) {
  const set = <K extends keyof JobInput>(key: K, value: JobInput[K]) => onChange({ ...input, [key]: value });
  const sourceMode =
    input.source_type === "github_url"
      ? "github"
      : input.source_location === "..\\samples\\android_basic_app"
        ? "sample"
        : "local";

  function setSourceMode(value: "sample" | "local" | "github") {
    if (value === "sample") {
      onChange({
        ...input,
        source_type: "local_path",
        source_location: "..\\samples\\android_basic_app",
        screenshots: ["login.png", "dashboard.png"],
        target: "ios_swiftui",
        notes: input.notes || "Demo sample: Android basic app to iOS SwiftUI",
        force_refresh: false
      });
      return;
    }
    if (value === "github") {
      onChange({ ...input, source_type: "github_url", source_location: "", force_refresh: false });
      return;
    }
    onChange({ ...input, source_type: "local_path", source_location: "", force_refresh: false });
  }

  return (
    <section className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
      <div className="grid gap-4">
        <label className="grid gap-2 text-sm font-medium text-ink">
          Source type
          <select
            className="rounded-md border border-slate-300 px-3 py-2"
            value={sourceMode}
            onChange={(event) => setSourceMode(event.target.value as "sample" | "local" | "github")}
          >
            <option value="sample">Sample Android app</option>
            <option value="local">Local path</option>
            <option value="github">GitHub URL</option>
          </select>
        </label>

        <label className="grid gap-2 text-sm font-medium text-ink">
          {input.source_type === "github_url" ? "GitHub repository URL" : "Source location"}
          <input
            className="rounded-md border border-slate-300 px-3 py-2"
            placeholder={input.source_type === "github_url" ? "https://github.com/owner/repo" : "D:\\Iport Ai\\portpilot-ai\\samples\\android_basic_app"}
            value={input.source_location}
            onChange={(event) => set("source_location", event.target.value)}
            readOnly={sourceMode === "sample"}
          />
        </label>

        {input.source_type === "github_url" ? (
          <label className="flex items-center gap-2 text-sm font-medium text-ink">
            <input
              type="checkbox"
              checked={Boolean(input.force_refresh)}
              onChange={(event) => set("force_refresh", event.target.checked)}
              className="h-4 w-4"
            />
            Force refresh clone
          </label>
        ) : null}

        <label className="grid gap-2 text-sm font-medium text-ink">
          Screenshot paths
          <input
            className="rounded-md border border-slate-300 px-3 py-2"
            placeholder="login.png, dashboard.png"
            value={input.screenshots.join(", ")}
            onChange={(event) =>
              set(
                "screenshots",
                event.target.value
                  .split(",")
                  .map((item) => item.trim())
                  .filter(Boolean)
              )
            }
          />
        </label>

        <label className="grid gap-2 text-sm font-medium text-ink">
          Notes
          <textarea
            className="min-h-24 rounded-md border border-slate-300 px-3 py-2"
            value={input.notes ?? ""}
            onChange={(event) => set("notes", event.target.value)}
          />
        </label>

        <MigrationDirectionSelector value={input.target} onChange={(target: MigrationTarget) => set("target", target)} />

        <button
          type="button"
          onClick={onSubmit}
          disabled={busy || !input.source_location}
          className="inline-flex w-fit items-center gap-2 rounded-md bg-signal px-4 py-2 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:bg-slate-400"
          title="Start migration generation"
        >
          <Play size={16} />
          {busy ? "Running" : "Start analyze"}
        </button>
      </div>
    </section>
  );
}
