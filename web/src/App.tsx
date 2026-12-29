import { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  BookMarked,
  BookmarkCheck,
  CheckCircle2,
  ChevronDown,
  Compass,
  Heart,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import { LibraryView, type LibraryListFilter } from "./components/LibraryView";
import {
  fetchVersionManifest,
  idbListKeys,
  loadCachedJson,
  syncChangedCachedBooks,
} from "./lib/cache";
import {
  loadCompleted,
  loadCompletedAsync,
  loadCurrentlyReading,
  loadCurrentlyReadingAsync,
  loadFavorites,
  loadFavoritesAsync,
  saveCompleted,
  saveCurrentlyReading,
  saveFavorites,
} from "./lib/study";
import type {
  CatalogPayload,
  DomainSlug,
  PipelinePayload,
  ReaderSettings,
  ReaderTheme,
  TaxonomyPayload,
  VersionManifest,
} from "./types";

const BookReader = lazy(() =>
  import("./components/BookReader").then((m) => ({ default: m.BookReader }))
);
const PipelineView = lazy(() =>
  import("./components/PipelineView").then((m) => ({ default: m.PipelineView }))
);
const TaxonomyAtlasView = lazy(() =>
  import("./components/TaxonomyAtlasView").then((m) => ({ default: m.TaxonomyAtlasView }))
);

type RouteState =
  | { view: "library"; stream: DomainSlug | "all"; subtheme: string; listFilter: LibraryListFilter }
  | { view: "book"; bookId: string }
  | { view: "pipeline" }
  | { view: "atlas" };

const LAST_ROUTE_KEY = "ba_last_route";

function parseRouteString(rawHash: string): RouteState {
  const h = rawHash.replace(/^#\/?/, "");
  if (h.startsWith("book/")) {
    return { view: "book", bookId: h.slice(5).toUpperCase() };
  }
  if (h === "reading") {
    return { view: "library", stream: "all", subtheme: "", listFilter: "reading" };
  }
  if (h === "favorites") {
    return { view: "library", stream: "all", subtheme: "", listFilter: "favorites" };
  }
  if (h === "completed") {
    return { view: "library", stream: "all", subtheme: "", listFilter: "completed" };
  }
  if (h.startsWith("stream/")) {
    const rest = h.slice(7);
    if (rest.endsWith("/reading")) {
      return { view: "library", stream: (rest.slice(0, -8) || "all") as DomainSlug | "all", subtheme: "", listFilter: "reading" };
    }
    const [streamPart, subEncoded] = rest.split("/sub/");
    const stream = (streamPart || "all") as DomainSlug | "all";
    const subtheme = subEncoded ? decodeURIComponent(subEncoded) : "";
    return { view: "library", stream, subtheme, listFilter: "all" };
  }
  if (h === "pipeline") return { view: "pipeline" };
  if (h === "atlas") return { view: "atlas" };
  return { view: "library", stream: "all", subtheme: "", listFilter: "all" };
}

function getInitialRoute(): RouteState {
  if (window.location.hash && window.location.hash !== "#") {
    return parseRouteString(window.location.hash);
  }
  const saved = localStorage.getItem(LAST_ROUTE_KEY);
  if (saved) {
    window.location.hash = saved;
    return parseRouteString(saved);
  }
  return { view: "library", stream: "all", subtheme: "", listFilter: "all" };
}

function routeToHash(route: RouteState): string {
  if (route.view === "book") return `#/book/${route.bookId}`;
  if (route.view === "pipeline") return "#/pipeline";
  if (route.view === "atlas") return "#/atlas";
  if (route.listFilter !== "all" && route.stream === "all") {
    return `#/${route.listFilter}`;
  }
  if (route.listFilter === "reading" && route.stream !== "all") {
    return `#/stream/${route.stream}/reading`;
  }
  if (route.stream !== "all") {
    return route.subtheme
      ? `#/stream/${route.stream}/sub/${encodeURIComponent(route.subtheme)}`
      : `#/stream/${route.stream}`;
  }
  return "#/library";
}

const DEFAULT_SETTINGS: ReaderSettings = {
  theme: "paper",
  fontFamily: "serif",
  fontSize: 16,
  lineHeight: 1.72,
};

export function App() {
  const [route, setRoute] = useState<RouteState>(getInitialRoute);
  const [version, setVersion] = useState<VersionManifest | null>(null);
  const [catalog, setCatalog] = useState<CatalogPayload | null>(null);
  const [taxonomy, setTaxonomy] = useState<TaxonomyPayload | null>(null);
  const [pipeline, setPipeline] = useState<PipelinePayload | null>(null);
  const [cachedIds, setCachedIds] = useState<Set<string>>(new Set());
  const [readingIds, setReadingIds] = useState<string[]>(loadCurrentlyReading);
  const [favoriteIds, setFavoriteIds] = useState<string[]>(loadFavorites);
  const [completedIds, setCompletedIds] = useState<string[]>(loadCompleted);
  const [openMenu, setOpenMenu] = useState<DomainSlug | null>(null);
  const [menuPos, setMenuPos] = useState<{ left: number; top: number }>({ left: 12, top: 44 });
  const [searchQuery, setSearchQuery] = useState("");
  const [progressPct, setProgressPct] = useState(0);
  const [toast, setToast] = useState("");
  const navBarRef = useRef<HTMLDivElement>(null);

  const [settings, setSettings] = useState<ReaderSettings>(() => {
    try {
      const raw = localStorage.getItem("ba_reader_settings");
      return raw ? { ...DEFAULT_SETTINGS, ...JSON.parse(raw) } : DEFAULT_SETTINGS;
    } catch {
      return DEFAULT_SETTINGS;
    }
  });

  useEffect(() => {
    const root = document.documentElement;
    root.setAttribute("data-theme", settings.theme);
    root.style.fontSize = `${settings.fontSize}px`;
    root.style.setProperty(
      "--reader-font",
      settings.fontFamily === "serif"
        ? '"Charter", "Iowan Old Style", "Georgia", serif'
        : '-apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Roboto, sans-serif'
    );
    root.style.setProperty("--reader-lh", String(settings.lineHeight));
    localStorage.setItem("ba_reader_settings", JSON.stringify(settings));
  }, [settings]);

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(""), 3200);
  }, []);

  const refreshCachedIds = useCallback(async () => {
    const entries = await idbListKeys();
    setCachedIds(new Set(entries.filter((e) => e.key.startsWith("book:")).map((e) => e.key.slice(5))));
  }, []);

  const syncData = useCallback(
    async (manual = false) => {
      const remoteVer = await fetchVersionManifest();
      if (remoteVer) {
        setVersion((prev) => {
          if (prev && prev.buildVersion !== remoteVer.buildVersion) {
            showToast("Updated local summaries synced");
          } else if (manual) {
            showToast("Library is up to date");
          }
          return remoteVer;
        });
      }

      const catRes = await loadCachedJson<CatalogPayload>(
        "catalog",
        "catalog.json",
        remoteVer?.files["catalog.json"]
      );
      setCatalog(catRes.data);

      const taxRes = await loadCachedJson<TaxonomyPayload>(
        "taxonomy",
        "taxonomy.json",
        remoteVer?.files["taxonomy.json"]
      );
      setTaxonomy(taxRes.data);

      const pipeRes = await loadCachedJson<PipelinePayload>(
        "pipeline",
        "pipeline.json",
        remoteVer?.files["pipeline.json"]
      );
      setPipeline(pipeRes.data);

      if (remoteVer) {
        const updatedBooks = await syncChangedCachedBooks(remoteVer);
        if (updatedBooks.length > 0) {
          showToast(`Refreshed ${updatedBooks.length} updated book(s)`);
        }
      }
      await refreshCachedIds();
    },
    [refreshCachedIds, showToast]
  );

  useEffect(() => {
    loadCurrentlyReadingAsync().then(setReadingIds);
    loadFavoritesAsync().then(setFavoriteIds);
    loadCompletedAsync().then(setCompletedIds);
    syncData(false);
    let lastFocusCheck = Date.now();
    const onFocus = () => {
      if (Date.now() - lastFocusCheck > 60_000) {
        lastFocusCheck = Date.now();
        syncData(false);
      }
    };
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, [syncData]);

  useEffect(() => {
    const onHashChange = () => {
      const next = parseRouteString(window.location.hash);
      setRoute(next);
      localStorage.setItem(LAST_ROUTE_KEY, routeToHash(next));
    };
    const onDocClick = (e: MouseEvent) => {
      if (navBarRef.current && !navBarRef.current.contains(e.target as Node)) {
        setOpenMenu(null);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpenMenu(null);
    };
    window.addEventListener("hashchange", onHashChange);
    document.addEventListener("mousedown", onDocClick);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("hashchange", onHashChange);
      document.removeEventListener("mousedown", onDocClick);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  const navigate = (next: RouteState) => {
    const hash = routeToHash(next);
    setRoute(next);
    window.location.hash = hash;
    localStorage.setItem(LAST_ROUTE_KEY, hash);
    setOpenMenu(null);
    if (next.view !== "book") setProgressPct(0);
  };

  const handleBookCached = useCallback((bid: string) => {
    setCachedIds((prev) => new Set(prev).add(bid));
  }, []);

  const toggleReading = useCallback((bid: string) => {
    setReadingIds((prev) => {
      const next = prev.includes(bid) ? prev.filter((x) => x !== bid) : [bid, ...prev];
      void saveCurrentlyReading(next);
      return next;
    });
  }, []);

  const toggleFavorite = useCallback((bid: string) => {
    setFavoriteIds((prev) => {
      const next = prev.includes(bid) ? prev.filter((x) => x !== bid) : [bid, ...prev];
      void saveFavorites(next);
      return next;
    });
  }, []);

  const toggleCompleted = useCallback((bid: string) => {
    setCompletedIds((prev) => {
      const next = prev.includes(bid) ? prev.filter((x) => x !== bid) : [bid, ...prev];
      void saveCompleted(next);
      return next;
    });
  }, []);

  const books = catalog?.books || [];
  const validBookIds = useMemo(() => new Set(books.map((b) => b.id)), [books]);

  // Only count IDs that actually exist in BookAtlas catalog (never stale/foreign IDs)
  const validReadingIds = useMemo(
    () => (catalog ? readingIds.filter((id) => validBookIds.has(id)) : []),
    [catalog, readingIds, validBookIds]
  );
  const validFavoriteIds = useMemo(
    () => (catalog ? favoriteIds.filter((id) => validBookIds.has(id)) : []),
    [catalog, favoriteIds, validBookIds]
  );
  const validCompletedIds = useMemo(
    () => (catalog ? completedIds.filter((id) => validBookIds.has(id)) : []),
    [catalog, completedIds, validBookIds]
  );

  const domainMenuItems = useMemo(() => {
    const seen = new Map<string, string>();
    for (const d of taxonomy?.domains || []) {
      seen.set(d.slug, d.name);
    }
    for (const b of books) {
      if (!seen.has(b.stream)) seen.set(b.stream, b.streamName);
    }
    return Array.from(seen.entries());
  }, [taxonomy, books]);

  const subthemesByDomain = useMemo(() => {
    const map: Record<string, { name: string; count: number }[]> = {};
    const counts: Record<string, Map<string, number>> = {};
    for (const b of books) {
      if (!counts[b.stream]) counts[b.stream] = new Map();
      counts[b.stream].set(b.subtheme, (counts[b.stream].get(b.subtheme) || 0) + 1);
    }
    for (const [slug, m] of Object.entries(counts)) {
      map[slug] = Array.from(m.entries()).map(([name, count]) => ({ name, count }));
    }
    return map;
  }, [books]);

  const activeBook = route.view === "book" ? books.find((b) => b.id === route.bookId) : undefined;
  const quotaMode = pipeline?.quota?.mode;

  return (
    <div>
      {progressPct > 0 && <div className="top-progress" style={{ width: `${progressPct}%` }} />}

      <header className="top-chrome" ref={navBarRef}>
        <nav className="top-nav-bar" aria-label="Main Menu">
          <button
            className="brand-btn"
            onClick={() => navigate({ view: "library", stream: "all", subtheme: "", listFilter: "all" })}
          >
            <Sparkles size={16} color="var(--accent)" />
            <span>BookAtlas</span>
          </button>

          <button
            className={`menu-btn ${
              route.view === "library" && route.stream === "all" && route.listFilter === "all" ? "active" : ""
            }`}
            onClick={() => navigate({ view: "library", stream: "all", subtheme: "", listFilter: "all" })}
          >
            <BookMarked size={14} /> All Books
          </button>

          <button
            className={`menu-btn ${
              route.view === "library" && route.stream === "all" && route.listFilter === "reading" ? "active" : ""
            }`}
            onClick={() => navigate({ view: "library", stream: "all", subtheme: "", listFilter: "reading" })}
          >
            <BookmarkCheck size={14} /> Currently Reading ({validReadingIds.length})
          </button>

          <button
            className={`menu-btn ${
              route.view === "library" && route.stream === "all" && route.listFilter === "favorites" ? "active" : ""
            }`}
            onClick={() => navigate({ view: "library", stream: "all", subtheme: "", listFilter: "favorites" })}
          >
            <Heart size={14} /> Favorites ({validFavoriteIds.length})
          </button>

          <button
            className={`menu-btn ${
              route.view === "library" && route.stream === "all" && route.listFilter === "completed" ? "active" : ""
            }`}
            onClick={() => navigate({ view: "library", stream: "all", subtheme: "", listFilter: "completed" })}
          >
            <CheckCircle2 size={14} /> Completed ({validCompletedIds.length})
          </button>

          {domainMenuItems.slice(0, 6).map(([slug, label]) => {
            const isActive = route.view === "library" && route.stream === slug;
            return (
              <button
                key={slug}
                className={`menu-btn ${isActive ? "active" : ""}`}
                onClick={(e) => {
                  if (openMenu === slug) {
                    setOpenMenu(null);
                    return;
                  }
                  const btnRect = e.currentTarget.getBoundingClientRect();
                  const chromeRect = navBarRef.current?.getBoundingClientRect();
                  if (chromeRect) {
                    const relTop = btnRect.bottom - chromeRect.top + 4;
                    const relLeft = Math.min(
                      Math.max(btnRect.left - chromeRect.left, 8),
                      Math.max(8, chromeRect.width - 310)
                    );
                    setMenuPos({ left: relLeft, top: relTop });
                  }
                  setOpenMenu(slug);
                }}
                aria-expanded={openMenu === slug}
              >
                <span>{label}</span>
                <ChevronDown size={13} />
              </button>
            );
          })}

          <button
            className={`menu-btn ${route.view === "atlas" ? "active" : ""}`}
            onClick={() => navigate({ view: "atlas" })}
          >
            <Compass size={14} /> Taxonomy Atlas
          </button>

          <button
            className={`menu-btn ${route.view === "pipeline" ? "active" : ""}`}
            onClick={() => navigate({ view: "pipeline" })}
          >
            <Activity size={14} /> Pipeline
            {quotaMode && quotaMode !== "active" ? " (Paused)" : ""}
          </button>
        </nav>

        <div className="settings-strip" aria-label="Reader & Site Settings">
          <div className="seg-group" role="group" aria-label="Theme">
            {(
              [
                ["paper", "Paper"],
                ["light", "Light"],
                ["dark", "Dark"],
              ] as [ReaderTheme, string][]
            ).map(([t, label]) => (
              <button
                key={t}
                className={`seg-btn ${settings.theme === t ? "active" : ""}`}
                onClick={() => setSettings({ ...settings, theme: t })}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="seg-group" role="group" aria-label="Font Family">
            <button
              className={`seg-btn ${settings.fontFamily === "serif" ? "active" : ""}`}
              onClick={() => setSettings({ ...settings, fontFamily: "serif" })}
            >
              Serif
            </button>
            <button
              className={`seg-btn ${settings.fontFamily === "sans" ? "active" : ""}`}
              onClick={() => setSettings({ ...settings, fontFamily: "sans" })}
            >
              Sans
            </button>
          </div>

          <div className="seg-group" role="group" aria-label="Font Size">
            <button
              className="seg-btn"
              onClick={() =>
                setSettings({ ...settings, fontSize: Math.max(13, settings.fontSize - 1) })
              }
              title="Decrease site font size"
            >
              A-
            </button>
            <span className="mono" style={{ fontSize: "0.72rem", padding: "0 4px", color: "var(--muted)" }}>
              {settings.fontSize}px
            </span>
            <button
              className="seg-btn"
              onClick={() =>
                setSettings({ ...settings, fontSize: Math.min(22, settings.fontSize + 1) })
              }
              title="Increase site font size"
            >
              A+
            </button>
          </div>

          <button
            className="icon-btn"
            onClick={() => syncData(true)}
            title={`Refresh local catalog (${cachedIds.size} cached)`}
          >
            <RefreshCw size={13} />
            <span className="mono" style={{ fontSize: "0.72rem" }}>
              Sync
            </span>
          </button>
        </div>

        {openMenu && (
          <div className="submenu-panel" style={{ left: `${menuPos.left}px`, top: `${menuPos.top}px` }}>
            {(() => {
              const label = domainMenuItems.find(([s]) => s === openMenu)?.[1] || openMenu;
              const isStreamActive = route.view === "library" && route.stream === openMenu;
              const subs = subthemesByDomain[openMenu] || [];
              const streamCount = books.filter((b) => b.stream === openMenu).length;
              const streamReadingCount = books.filter(
                (b) => b.stream === openMenu && validReadingIds.includes(b.id)
              ).length;
              return (
                <>
                  <button
                    className={`submenu-item ${
                      isStreamActive && !route.subtheme && route.listFilter === "all" ? "active" : ""
                    }`}
                    onClick={() =>
                      navigate({ view: "library", stream: openMenu, subtheme: "", listFilter: "all" })
                    }
                  >
                    <span>All {label}</span>
                    <span className="mono" style={{ fontSize: "0.74rem", color: "var(--muted)" }}>
                      {streamCount}
                    </span>
                  </button>
                  <button
                    className={`submenu-item ${isStreamActive && route.listFilter === "reading" ? "active" : ""}`}
                    onClick={() =>
                      navigate({ view: "library", stream: openMenu, subtheme: "", listFilter: "reading" })
                    }
                  >
                    <span>Currently Reading</span>
                    <span className="mono" style={{ fontSize: "0.74rem", color: "var(--accent)" }}>
                      {streamReadingCount}
                    </span>
                  </button>
                  <div style={{ height: 1, background: "var(--border)", margin: "4px 0" }} />
                  {subs.map((sub) => (
                    <button
                      key={sub.name}
                      className={`submenu-item ${
                        isStreamActive && route.subtheme === sub.name ? "active" : ""
                      }`}
                      onClick={() =>
                        navigate({ view: "library", stream: openMenu, subtheme: sub.name, listFilter: "all" })
                      }
                    >
                      <span>{sub.name}</span>
                      <span className="mono" style={{ fontSize: "0.74rem", color: "var(--muted)" }}>
                        {sub.count}
                      </span>
                    </button>
                  ))}
                </>
              );
            })()}
          </div>
        )}
      </header>

      <div className="workspace">
        <main className="main-canvas">
          <Suspense fallback={<div className="card">Loading view...</div>}>
            {route.view === "library" && (
              <LibraryView
                books={books}
                activeStream={route.stream}
                activeSubtheme={route.subtheme}
                listFilter={route.listFilter}
                readingIds={validReadingIds}
                favoriteIds={validFavoriteIds}
                completedIds={validCompletedIds}
                searchQuery={searchQuery}
                cachedBookIds={cachedIds}
                onSearchChange={setSearchQuery}
                onOpenBook={(bookId) => navigate({ view: "book", bookId })}
                onToggleReading={toggleReading}
                onToggleFavorite={toggleFavorite}
                onToggleCompleted={toggleCompleted}
                onSetListFilter={(filter) =>
                  navigate({
                    view: "library",
                    stream: route.stream,
                    subtheme: "",
                    listFilter: filter,
                  })
                }
                onClearSubtheme={() =>
                  navigate({ view: "library", stream: route.stream, subtheme: "", listFilter: "all" })
                }
                onClearSearch={() => setSearchQuery("")}
              />
            )}

            {route.view === "book" && activeBook && (
              <BookReader
                catalogBook={activeBook}
                remoteHash={version?.files[`books/${activeBook.id}.json`]}
                inReadingList={validReadingIds.includes(activeBook.id)}
                inFavorites={validFavoriteIds.includes(activeBook.id)}
                inCompleted={validCompletedIds.includes(activeBook.id)}
                onToggleReading={() => toggleReading(activeBook.id)}
                onToggleFavorite={() => toggleFavorite(activeBook.id)}
                onToggleCompleted={() => toggleCompleted(activeBook.id)}
                onBack={() => navigate({ view: "library", stream: "all", subtheme: "", listFilter: "all" })}
                onBookCached={handleBookCached}
                onActiveChapterProgress={setProgressPct}
              />
            )}

            {route.view === "book" && !activeBook && catalog && (
              <div className="reader-measure">
                <div className="card">
                  <p>Book `{route.bookId}` not found or not yet synthesized.</p>
                  <button
                    className="icon-btn"
                    onClick={() => navigate({ view: "library", stream: "all", subtheme: "", listFilter: "all" })}
                  >
                    Return to All Books
                  </button>
                </div>
              </div>
            )}

            {route.view === "atlas" && (
              <TaxonomyAtlasView
                taxonomy={taxonomy}
                onSelectDomain={(slug, sub) =>
                  navigate({ view: "library", stream: slug, subtheme: sub || "", listFilter: "all" })
                }
                onOpenBook={(bookId) => navigate({ view: "book", bookId })}
              />
            )}
            {route.view === "pipeline" && <PipelineView pipeline={pipeline} />}
          </Suspense>
        </main>
      </div>

      {toast && <div className="toast-pill">{toast}</div>}
    </div>
  );
}

export default App;
