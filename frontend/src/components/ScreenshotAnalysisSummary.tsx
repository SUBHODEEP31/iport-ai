import type { ScreenshotUIMap } from "@/lib/types";

type ScreenshotMapPayload = {
  screenshots?: ScreenshotUIMap[];
};

export function ScreenshotAnalysisSummary({ payload }: { payload?: ScreenshotMapPayload }) {
  const screenshots = payload?.screenshots ?? [];

  return (
    <section className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-ink">Screenshot Analysis</h2>
          <p className="mt-1 text-sm text-steel">Visual analysis is lightweight in MVP; OCR can be enabled later.</p>
        </div>
        <div className="rounded-md bg-[#eef7f8] px-3 py-2 text-sm font-semibold text-ink">{screenshots.length} screenshots</div>
      </div>
      {screenshots.length ? (
        <div className="mt-4 grid gap-3">
          {screenshots.map((item) => (
            <div key={item.screenshot_path} className="grid gap-3 rounded-md border border-slate-100 bg-[#f8fbfc] p-3 sm:grid-cols-[1fr_auto]">
              <div>
                <div className="font-semibold text-ink">{item.screenshot_path}</div>
                <div className="mt-1 text-sm text-steel">
                  {dimensions(item)} · {item.orientation} · inferred {item.inferred_screen_type}
                </div>
                <div className="mt-2 flex flex-wrap gap-2">
                  {(item.inferred_components ?? item.components ?? []).map((component, index) => (
                    <span key={`${component.type}-${index}`} className="rounded-md bg-white px-2 py-1 text-xs font-medium text-steel ring-1 ring-slate-200">
                      {component.type}
                    </span>
                  ))}
                </div>
              </div>
              <div className="text-sm font-semibold text-ink">{Math.round(item.confidence * 100)}%</div>
            </div>
          ))}
        </div>
      ) : (
        <p className="mt-4 text-sm text-steel">No screenshot metadata is available for this job.</p>
      )}
    </section>
  );
}

function dimensions(item: ScreenshotUIMap) {
  if (item.width && item.height) {
    return `${item.width}x${item.height}`;
  }
  return "unknown dimensions";
}
