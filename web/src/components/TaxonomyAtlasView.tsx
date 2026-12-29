import { Compass, FolderTree, Tag } from "lucide-react";
import type { TaxonomyPayload } from "../types";
import { ChartRenderer } from "./ChartRenderer";

interface Props {
  taxonomy: TaxonomyPayload | null;
  onSelectDomain: (slug: string, subtopic?: string) => void;
  onOpenBook: (bookId: string) => void;
}

export function TaxonomyAtlasView({ taxonomy, onSelectDomain, onOpenBook }: Props) {
  const domains = taxonomy?.domains || [];
  const tags = Object.entries(taxonomy?.tagIndex || {}).slice(0, 24);

  return (
    <div className="wide-measure">
      <div className="card">
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
          <Compass size={18} color="var(--accent)" />
          <h2 style={{ margin: 0, fontSize: "1.2rem" }}>Knowledge Taxonomy Atlas</h2>
        </div>
        <p style={{ margin: "0 0 14px", color: "var(--muted)", fontSize: "0.9rem" }}>
          Automatically organized hierarchy built from your downloaded local books (Domain → Subtopic → Book).
        </p>

        {domains.length === 0 ? (
          <div className="card-alt" style={{ padding: 20, color: "var(--muted)", fontSize: "0.9rem" }}>
            No books have been ingested yet. Run{" "}
            <code className="mono">python3 pipeline/ingest_local_books.py --folder /path/to/books</code> to scan
            your device folder and automatically build this taxonomy.
          </div>
        ) : (
          <>
            <ChartRenderer
              chart={{
                type: "horizontal_bar",
                title: "Books per Domain",
                unit: "books",
                data: domains.map((d) => ({
                  label: d.name,
                  value: d.bookCount,
                  note: `${d.subtopics.length} subtopic(s)`,
                })),
              }}
            />

            <div className="grid-2" style={{ marginTop: 18 }}>
              {domains.map((dom) => (
                <div key={dom.slug} className="card-alt" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 8 }}>
                    <div>
                      <div style={{ display: "flex", alignItems: "center", gap: 6, fontWeight: 700, fontSize: "1rem" }}>
                        <FolderTree size={15} color="var(--accent)" />
                        {dom.name}
                      </div>
                      <div style={{ fontSize: "0.82rem", color: "var(--muted)", marginTop: 2 }}>
                        {dom.description}
                      </div>
                    </div>
                    <button
                      className="icon-btn active"
                      onClick={() => onSelectDomain(dom.slug)}
                    >
                      {dom.bookCount}
                    </button>
                  </div>

                  <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                    {dom.subtopics.map((sub) => (
                      <div
                        key={sub.name}
                        style={{
                          background: "var(--surface)",
                          border: "1px solid var(--border)",
                          borderRadius: 8,
                          padding: "8px 10px",
                        }}
                      >
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 4 }}>
                          <button
                            onClick={() => onSelectDomain(dom.slug, sub.name)}
                            style={{
                              background: "none",
                              border: "none",
                              padding: 0,
                              color: "var(--text)",
                              fontWeight: 600,
                              fontSize: "0.86rem",
                              cursor: "pointer",
                            }}
                          >
                            {sub.name}
                          </button>
                          <span className="mono" style={{ fontSize: "0.74rem", color: "var(--muted)" }}>
                            {sub.count}
                          </span>
                        </div>
                        <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                          {sub.books.map((bk) => (
                            <button
                              key={bk.id}
                              className="badge"
                              style={{ cursor: "pointer", border: "1px solid var(--border)" }}
                              onClick={() => onOpenBook(bk.id)}
                              title={`${bk.title} by ${bk.author}`}
                            >
                              {bk.id}: {bk.title.length > 26 ? `${bk.title.slice(0, 25)}…` : bk.title}
                            </button>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>

            {tags.length > 0 && (
              <div className="card-alt" style={{ marginTop: 18 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 6, fontWeight: 700, fontSize: "0.94rem", marginBottom: 8 }}>
                  <Tag size={15} color="var(--accent)" />
                  Cross-Topic Concept Tags
                </div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                  {tags.map(([tag, ids]) => (
                    <span key={tag} className="badge">
                      #{tag} <span className="mono" style={{ opacity: 0.7 }}>({ids.length})</span>
                    </span>
                  ))}
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
