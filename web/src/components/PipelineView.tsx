import { Activity, PauseCircle, PlayCircle, Terminal } from "lucide-react";
import type { PipelinePayload } from "../types";

export function PipelineView({ pipeline }: { pipeline: PipelinePayload | null }) {
  const quota = pipeline?.quota;
  const summary = pipeline?.summary;
  const queue = pipeline?.queue || [];
  const isPaused = quota?.mode && quota.mode !== "active";
  const pctChapters =
    summary && summary.chaptersTotal > 0
      ? Math.round((summary.chaptersDone / summary.chaptersTotal) * 100)
      : 0;

  return (
    <div className="wide-measure">
      <div className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10, marginBottom: 12 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Activity size={18} color="var(--accent)" />
              <h2 style={{ margin: 0, fontSize: "1.2rem" }}>Quota-Resumable Pipeline</h2>
            </div>
            <div style={{ fontSize: "0.86rem", color: "var(--muted)", marginTop: 2 }}>
              Generates ≥30% chapter summaries strictly from downloaded local files with atomic checkpointing.
            </div>
          </div>

          <span
            className="badge"
            style={{
              background: isPaused ? "var(--warn-bg)" : "var(--ok-bg)",
              color: isPaused ? "var(--warn)" : "var(--ok)",
              fontWeight: 700,
              padding: "6px 10px",
              display: "inline-flex",
              alignItems: "center",
              gap: 6,
            }}
          >
            {isPaused ? <PauseCircle size={14} /> : <PlayCircle size={14} />}
            {quota?.mode ? quota.mode.replace("_", " ").toUpperCase() : "IDLE"}
          </span>
        </div>

        {quota?.reason && (
          <div className="card-alt" style={{ marginBottom: 12, borderLeft: "4px solid var(--warn)" }}>
            <strong>Pause reason:</strong> {quota.reason}
            {quota.retryAfter ? ` · Retry after: ${quota.retryAfter}` : ""}
          </div>
        )}

        <div className="grid-2" style={{ marginBottom: 16 }}>
          <div className="card-alt">
            <div className="mono" style={{ fontSize: "0.72rem", color: "var(--muted)" }}>BOOKS STATUS</div>
            <div style={{ fontSize: "1.35rem", fontWeight: 700, marginTop: 4 }}>
              {summary?.verified ?? 0} / {summary?.totalBooks ?? 0} verified
            </div>
            <div className="mono" style={{ fontSize: "0.78rem", color: "var(--muted)", marginTop: 4 }}>
              {summary?.inProgress ?? 0} in progress · {summary?.paused ?? 0} paused · {summary?.pending ?? 0} pending
            </div>
          </div>

          <div className="card-alt">
            <div className="mono" style={{ fontSize: "0.72rem", color: "var(--muted)" }}>CHAPTER CHECKPOINTS</div>
            <div style={{ fontSize: "1.35rem", fontWeight: 700, marginTop: 4 }}>
              {summary?.chaptersDone ?? 0} / {summary?.chaptersTotal ?? 0} ({pctChapters}%)
            </div>
            <div
              style={{
                marginTop: 8,
                width: "100%",
                height: 8,
                borderRadius: 4,
                background: "var(--surface)",
                border: "1px solid var(--border)",
                overflow: "hidden",
              }}
            >
              <div style={{ width: `${pctChapters}%`, height: "100%", background: "var(--accent)" }} />
            </div>
          </div>
        </div>

        <div className="card-alt" style={{ marginBottom: 16 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 6, fontWeight: 700, fontSize: "0.94rem", marginBottom: 8 }}>
            <Terminal size={15} color="var(--accent)" />
            Local Pipeline Commands
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 8, fontSize: "0.82rem" }}>
            <div>
              <div style={{ color: "var(--muted)", marginBottom: 2 }}>1. Scan downloaded books folder on device:</div>
              <code className="mono" style={{ display: "block", background: "var(--surface)", padding: "8px 10px", borderRadius: 6, border: "1px solid var(--border)", overflowX: "auto" }}>
                python3 pipeline/ingest_local_books.py --folder /path/to/your/books
              </code>
            </div>
            <div>
              <div style={{ color: "var(--muted)", marginBottom: 2 }}>2. Pause cleanly when Antigravity quota runs low:</div>
              <code className="mono" style={{ display: "block", background: "var(--surface)", padding: "8px 10px", borderRadius: 6, border: "1px solid var(--border)", overflowX: "auto" }}>
                python3 pipeline/quota_control.py pause --quota --reason "Waiting for quota reset"
              </code>
            </div>
            <div>
              <div style={{ color: "var(--muted)", marginBottom: 2 }}>3. Resume from exact next missing chapter:</div>
              <code className="mono" style={{ display: "block", background: "var(--surface)", padding: "8px 10px", borderRadius: 6, border: "1px solid var(--border)", overflowX: "auto" }}>
                python3 pipeline/quota_control.py resume &amp;&amp; python3 pipeline/workflow_batch.py
              </code>
            </div>
          </div>
        </div>

        <div className="card-alt">
          <div style={{ fontWeight: 700, fontSize: "0.94rem", marginBottom: 8 }}>
            Active Queue ({queue.length})
          </div>
          {queue.length === 0 ? (
            <div style={{ fontSize: "0.86rem", color: "var(--muted)" }}>
              Queue is empty. Ingest a local books folder to populate chapters, or all ingested books are already verified.
            </div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Book</th>
                    <th>Status</th>
                    <th>Chapters</th>
                    <th>Depth vs Orig</th>
                  </tr>
                </thead>
                <tbody>
                  {queue.map((q) => (
                    <tr key={q.id}>
                      <td className="mono">{q.id}</td>
                      <td>
                        <strong>{q.title}</strong>
                        {q.pausedReason && (
                          <div style={{ fontSize: "0.76rem", color: "var(--warn)" }}>{q.pausedReason}</div>
                        )}
                      </td>
                      <td>
                        <span className="badge">{q.status}</span>
                      </td>
                      <td className="mono">
                        {q.chaptersDone}/{q.targetChapters}
                      </td>
                      <td className="mono">{q.pctOfOriginal}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
