"use client";

import type { MigrationTarget } from "@/lib/types";

const options: { value: MigrationTarget; label: string; description: string }[] = [
  { value: "ios_swiftui", label: "Android to SwiftUI", description: "Generate iOS native scaffold and optional KMP advice." },
  { value: "android_kotlin", label: "iOS to Compose", description: "Generate Android Kotlin/Compose scaffold." },
  { value: "flutter_to_ios", label: "Flutter to SwiftUI", description: "Native rewrite guided by Flutter structure." },
  { value: "flutter_to_android", label: "Flutter to Compose", description: "Native rewrite guided by Flutter widgets." },
  { value: "kmp_helper", label: "KMP helper", description: "Shared-module recommendation and scaffold." }
];

export function MigrationDirectionSelector({
  value,
  onChange
}: {
  value: MigrationTarget;
  onChange: (value: MigrationTarget) => void;
}) {
  return (
    <div className="grid gap-3 md:grid-cols-2">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          onClick={() => onChange(option.value)}
          className={`rounded-md border p-4 text-left transition ${
            value === option.value ? "border-signal bg-teal-50" : "border-slate-200 bg-white hover:border-slate-400"
          }`}
        >
          <span className="block text-sm font-semibold text-ink">{option.label}</span>
          <span className="mt-1 block text-sm text-steel">{option.description}</span>
        </button>
      ))}
    </div>
  );
}

