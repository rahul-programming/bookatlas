import { useMemo, useState } from "react";
import {
  Bookmark,
  BookmarkCheck,
  BookmarkPlus,
  BookOpen,
  CheckCircle2,
  Grid3X3,
  Heart,
  List,
  Search,
  X,
} from "lucide-react";
import type { CatalogBook, DomainSlug } from "../types";

export type LibraryListFilter = "all" | "reading" | "favorites" | "completed";

export interface BookMarker {
  chIndex: number;
  tab: string;
  scrollY: number;
  updatedAt: number;
}

export function getBookMarker(bookId: string): BookMarker | null {
  try {
    const raw = localStorage.getItem(`ba_book_marker_${bookId}`);
    if (raw) return JSON.parse(raw) as BookMarker;
    return null;
  } catch {
    return null;
  }
}

interface Props {
  books: CatalogBook[];
  activeStream: DomainSlug | "all";
  activeSubtheme: string;
  listFilter: LibraryListFilter;
  readingIds: string[];
  favoriteIds: string[];
  completedIds: string[];
  searchQuery: string;
  cachedBookIds: Set<string>;
  onSearchChange: (value: string) => void;
  onOpenBook: (bookId: string) => void;
  onToggleReading: (bookId: string) => void;
  onToggleFavorite: (bookId: string) => void;
  onToggleCompleted: (bookId: string) => void;
  onSetListFilter: (filter: LibraryListFilter) => void;
  onClearSubtheme: () => void;
  onClearSearch: () => void;
}

export function LibraryView({
  books,
  activeStream,
  activeSubtheme,
  listFilter,
  readingIds,
  favoriteIds,
  completedIds,
  searchQuery,
  cachedBookIds: _cachedBookIds,
  onSearchChange,
  onOpenBook,
  onToggleReading,
  onToggleFavorite,
  onToggleCompleted,
  onSetListFilter,
  onClearSubtheme,
  onClearSearch,
}: Props) {
  const [tierFilter, setTierFilter] = useState<number>(0);
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [viewMode, setViewMode] = useState<"grid" | "list">("grid");

  const readingSet = useMemo(() => new Set(readingIds), [readingIds]);
  const favoriteSet = useMemo(() => new Set(favoriteIds), [favoriteIds]);
  const completedSet = useMemo(() => new Set(completedIds), [completedIds]);

  const filtered = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return books
      .filter((b) => {
        if (activeStream !== "all" && b.stream !== activeStream) return false;
        if (activeSubtheme && b.subtheme !== activeSubtheme) return false;
        if (listFilter === "reading" && !readingSet.has(b.id)) return false;
        if (listFilter === "favorites" && !favoriteSet.has(b.id)) return false;
        if (listFilter === "completed" && !completedSet.has(b.id)) return false;
        if (tierFilter && b.tier !== tierFilter) return false;
        if (statusFilter !== "all" && b.status !== statusFilter) return false;
        if (q) {
          const hay = `${b.id} ${b.title} ${b.author} ${b.streamName} ${b.subtheme} ${b.focus}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      })
      .sort((a, b) => {
        if (a.status === "verified" && b.status !== "verified") return -1;
        if (b.status === "verified" && a.status !== "verified") return 1;
        return a.priorityRank - b.priorityRank;
      });
  }, [
    books,
    activeStream,
    activeSubtheme,
    listFilter,
    readingSet,
    favoriteSet,
    completedSet,
    tierFilter,
    statusFilter,
    searchQuery,
  ]);

  const readyCount = useMemo(() => books.filter((b) => b.status === "verified").length, [books]);

  const emptyMessage =
    listFilter === "reading"
      ? "No books in Currently Reading yet. Click '+ Reading' on any book card to add it."
      : listFilter === "favorites"
      ? "No favorite books yet. Click 'Favorite' on any book card to save it here."
      : listFilter === "completed"
      ? "No completed books yet. Click 'Complete' on any book card once you finish reading."
      : "No matching books found.";

  return (
    <div className="wide-measure">
      <div className="card">
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", marginBottom: 10 }}>
          <div className="inline-search-wrap">
            <Search
              size={15}
              style={{
                position: "absolute",
                left: 10,
                top: "50%",
                transform: "translateY(-50%)",
                color: "var(--muted)",
                pointerEvents: "none",
              }}
            />
            <input
              className="inline-search-input"
              value={searchQuery}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder="Search books by title, author, ID..."
              aria-label="Search books"
            />
            {searchQuery && (
              <button
                className="inline-search-clear"
                onClick={onClearSearch}
                aria-label="Clear search"
                title="Clear search"
              >
                <X size={13} />
              </button>
            )}
          </div>

          <select
            value={tierFilter}
            onChange={(e) => setTierFilter(Number(e.target.value))}
            aria-label="Filter by tier"
            className="icon-btn"
          >
            <option value={0}>All Tiers</option>
            <option value={1}>Tier 1 (Core)</option>
            <option value={2}>Tier 2 (Deep)</option>
            <option value={3}>Tier 3 (Breadth)</option>
          </select>

          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            aria-label="Filter by status"
            className="icon-btn"
          >
            <option value="all">All Statuses</option>
            <option value="verified">Ready to Read ({readyCount})</option>
            <option value="in_progress">In Progress</option>
            <option value="paused_quota">Paused (Quota)</option>
            <option value="pending">Queued</option>
          </select>

          <button
            className={`icon-btn ${listFilter === "reading" ? "active" : ""}`}
            onClick={() => onSetListFilter(listFilter === "reading" ? "all" : "reading")}
            title="Filter by Currently Reading"
          >
            <BookmarkCheck size={14} /> Reading
          </button>

          <button
            className={`icon-btn ${listFilter === "favorites" ? "active" : ""}`}
            onClick={() => onSetListFilter(listFilter === "favorites" ? "all" : "favorites")}
            title="Filter by Favorites"
          >
            <Heart size={14} /> Favorites
          </button>

          <button
            className={`icon-btn ${listFilter === "completed" ? "active" : ""}`}
            onClick={() => onSetListFilter(listFilter === "completed" ? "all" : "completed")}
            title="Filter by Completed"
          >
            <CheckCircle2 size={14} /> Completed
          </button>

          <div style={{ display: "flex", gap: 4 }}>
            <button
              className={`icon-btn ${viewMode === "grid" ? "active" : ""}`}
              onClick={() => setViewMode("grid")}
              title="Grid View"
            >
              <Grid3X3 size={15} />
            </button>
            <button
              className={`icon-btn ${viewMode === "list" ? "active" : ""}`}
              onClick={() => setViewMode("list")}
              title="List View"
            >
              <List size={15} />
            </button>
          </div>
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", marginBottom: 12 }}>
          <span className="mono" style={{ fontSize: "0.78rem", color: "var(--muted)" }}>
            {filtered.length} of {books.length} books ({readyCount} ready)
          </span>
          {activeSubtheme && (
            <button className="icon-btn active" onClick={onClearSubtheme} title="Clear sub-category">
              {activeSubtheme} <X size={13} />
            </button>
          )}
        </div>

        {filtered.length === 0 ? (
          <div className="card-alt" style={{ textAlign: "center", padding: "24px 16px", color: "var(--muted)" }}>
            {emptyMessage}
          </div>
        ) : viewMode === "grid" ? (
          <div className="grid-2">
            {filtered.map((b) => {
              const isReady = b.status === "verified";
              const isReading = readingSet.has(b.id);
              const isFav = favoriteSet.has(b.id);
              const isDone = completedSet.has(b.id);
              const marker = getBookMarker(b.id);
              return (
                <div
                  key={b.id}
                  className={`card-alt ${isReady ? "book-card-clickable" : ""}`}
                  onClick={() => isReady && onOpenBook(b.id)}
                  role={isReady ? "button" : undefined}
                  tabIndex={isReady ? 0 : undefined}
                  onKeyDown={(e) => {
                    if (isReady && (e.key === "Enter" || e.key === " ")) {
                      e.preventDefault();
                      onOpenBook(b.id);
                    }
                  }}
                  style={{
                    display: "flex",
                    flexDirection: "column",
                    justifyContent: "space-between",
                    gap: 8,
                    opacity: isReady ? 1 : 0.78,
                    cursor: isReady ? "pointer" : "default",
                  }}
                >
                  <div>
                    <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 6 }}>
                      <span className={`badge stream-${b.stream}`}>{b.streamName}</span>
                      {marker && (
                        <span className="badge badge-ok">
                          <Bookmark size={12} /> Ch.{marker.chIndex + 1}/{b.targetChapters}
                        </span>
                      )}
                      {isDone && (
                        <span className="badge badge-ok">
                          <CheckCircle2 size={12} /> Completed
                        </span>
                      )}
                      {!isReady && <span className="badge">Queued</span>}
                    </div>
                    <div style={{ fontWeight: 700, fontSize: "1rem", marginBottom: 2 }}>{b.title}</div>
                    <div style={{ fontSize: "0.82rem", color: "var(--muted)", marginBottom: 6 }}>
                      {b.author} · <em>{b.subtheme}</em>
                    </div>
                    <div style={{ fontSize: "0.84rem", color: "var(--text)" }}>{b.focus}</div>
                  </div>

                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      flexWrap: "wrap",
                      gap: 6,
                      borderTop: "1px solid var(--border)",
                      paddingTop: 8,
                      marginTop: 2,
                    }}
                  >
                    <div style={{ display: "flex", flexWrap: "wrap", gap: 5 }}>
                      <button
                        className={`icon-btn ${isReading ? "active" : ""}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          onToggleReading(b.id);
                        }}
                        title={isReading ? "Remove from Currently Reading" : "Add to Currently Reading"}
                      >
                        {isReading ? <BookmarkCheck size={14} /> : <BookmarkPlus size={14} />}
                        {isReading ? "Reading" : "+ Reading"}
                      </button>

                      <button
                        className={`icon-btn ${isFav ? "active" : ""}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          onToggleFavorite(b.id);
                        }}
                        title={isFav ? "Remove from Favorites" : "Add to Favorites"}
                      >
                        <Heart size={14} fill={isFav ? "currentColor" : "none"} />
                        {isFav ? "Favorited" : "Favorite"}
                      </button>

                      <button
                        className={`icon-btn ${isDone ? "active" : ""}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          onToggleCompleted(b.id);
                        }}
                        title={isDone ? "Mark as Not Completed" : "Mark as Completed"}
                      >
                        <CheckCircle2 size={14} />
                        {isDone ? "Done" : "Complete"}
                      </button>
                    </div>

                    {isReady ? (
                      <button
                        className="icon-btn active"
                        onClick={(e) => {
                          e.stopPropagation();
                          onOpenBook(b.id);
                        }}
                      >
                        <BookOpen size={14} /> {marker ? `Resume Ch.${marker.chIndex + 1}` : "Read"}
                      </button>
                    ) : (
                      <span className="mono" style={{ fontSize: "0.75rem", color: "var(--muted)" }}>
                        Queued
                      </span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Title &amp; Author</th>
                  <th>Sub-Category</th>
                  <th>Progress / Marker</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((b) => {
                  const isReady = b.status === "verified";
                  const marker = getBookMarker(b.id);
                  return (
                    <tr
                      key={b.id}
                      className={isReady ? "book-row-clickable" : ""}
                      onClick={() => isReady && onOpenBook(b.id)}
                      style={{ cursor: isReady ? "pointer" : "default" }}
                    >
                      <td className="mono">
                        <strong>{b.id}</strong>
                        <div style={{ fontSize: "0.72rem", color: "var(--muted)" }}>T{b.tier}</div>
                      </td>
                      <td>
                        <strong>{b.title}</strong>
                        <div style={{ fontSize: "0.78rem", color: "var(--muted)" }}>{b.author}</div>
                      </td>
                      <td style={{ fontSize: "0.82rem" }}>{b.subtheme}</td>
                      <td className="mono" style={{ fontSize: "0.76rem" }}>
                        {isReady ? `${b.contentChars.toLocaleString()} ch` : `Queued (${b.targetChapters} ch)`}
                        {marker && <div>Marker: Ch.{marker.chIndex + 1}</div>}
                      </td>
                      <td>
                        {isReady ? (
                          <button className="icon-btn active" onClick={() => onOpenBook(b.id)}>
                            {marker ? `Ch.${marker.chIndex + 1}` : "Open"}
                          </button>
                        ) : (
                          <span className="mono" style={{ fontSize: "0.75rem", color: "var(--muted)" }}>
                            Queued
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
