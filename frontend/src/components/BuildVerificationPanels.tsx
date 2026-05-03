import type { BuildVerificationResponse, ToolchainStatus } from "@/lib/types";

export function SystemCapabilityPanel({ toolchain }: { toolchain?: ToolchainStatus }) {
  if (!toolchain) return null;
  return (
    <section className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="text-lg font-semibold text-ink">System Capability</h2>
      <div className="mt-4 grid gap-3 sm:grid-cols-4">
        <Capability label="OS" value={`${toolchain.os_name} ${toolchain.architecture}`} />
        <Capability label="Xcode" value={toolchain.xcodebuild_available ? "available" : "missing"} />
        <Capability label="iOS build" value={toolchain.ios_build_possible ? "possible" : "skipped"} />
        <Capability label="Android/KMP" value={toolchain.android_build_possible || toolchain.kmp_build_possible ? "possible" : "structural only"} />
      </div>
      {toolchain.is_windows ? (
        <p className="mt-4 rounded-md bg-amber-50 p-3 text-sm text-amber-800">
          iOS real build skipped. Generated SwiftUI structure was verified. Run PortPilot backend on macOS with Xcode to perform real iOS build verification.
        </p>
      ) : null}
      {toolchain.warnings.length ? <p className="mt-3 text-sm text-steel">{toolchain.warnings.join(" ")}</p> : null}
    </section>
  );
}

export function BuildVerificationPanel({ response }: { response?: BuildVerificationResponse }) {
  if (!response) return null;
  const report = response.build_report;
  return (
    <section className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="text-lg font-semibold text-ink">Build Verification</h2>
      <div className="mt-4 grid gap-3 sm:grid-cols-4">
        <Capability label="Overall" value={report.overall_status} />
        <Capability label="SwiftUI" value={report.swiftui_status} />
        <Capability label="Kotlin" value={report.kotlin_status} />
        <Capability label="KMP" value={report.kmp_status} />
      </div>
      <div className="mt-4 grid gap-2 text-sm text-steel">
        <div>Build commands: {report.build_commands_enabled ? "enabled" : "disabled"}</div>
        <div>{report.human_message}</div>
      </div>
      <div className="mt-4 grid gap-2">
        {report.checks.slice(0, 8).map((check) => (
          <div key={`${check.target}-${check.name}`} className="rounded-md bg-[#f8fbfc] p-3 text-sm">
            <span className="font-semibold text-ink">{check.target}/{check.name}</span>
            <span className="ml-2 text-steel">{check.status}</span>
            <div className="mt-1 text-steel">{check.message}</div>
          </div>
        ))}
      </div>
    </section>
  );
}

export function SelfRepairPanel({ response }: { response?: BuildVerificationResponse }) {
  if (!response) return null;
  const repair = response.repair_report;
  return (
    <section className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="text-lg font-semibold text-ink">Self-Repair</h2>
      <div className="mt-4 grid gap-3 sm:grid-cols-3">
        <Capability label="Enabled" value={repair?.enabled ? "yes" : "no"} />
        <Capability label="Attempts" value={String(repair?.attempts.length ?? response.build_report.repair_attempts_used)} />
        <Capability label="Status" value={repair?.final_status ?? "skipped"} />
      </div>
      <div className="mt-4 grid gap-2 text-sm text-steel">
        {(repair?.attempts ?? []).map((attempt) => (
          <div key={attempt.attempt_number}>
            Attempt {attempt.attempt_number}: {attempt.status}. Files modified: {attempt.files_modified.length ? attempt.files_modified.join(", ") : "none"}.
            {"errors_fixed" in attempt && Array.isArray(attempt.errors_fixed) ? ` Fixed: ${attempt.errors_fixed.length ? attempt.errors_fixed.join(", ") : "none"}.` : ""}
          </div>
        ))}
        {(repair?.human_intervention_required ?? []).map((item) => (
          <div key={item}>{item}</div>
        ))}
      </div>
    </section>
  );
}

function Capability({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md bg-mist p-3">
      <div className="text-xs uppercase tracking-wide text-steel">{label}</div>
      <div className="mt-1 text-lg font-semibold text-ink">{value}</div>
    </div>
  );
}
