export type DomainSlug = string;
export type StreamSlug = DomainSlug;
export type ReaderTheme = "paper" | "light" | "dark";
export type FontFamily = "serif" | "sans";

export interface VersionManifest {
  buildVersion: string;
  generatedAt: string;
  verifiedBooks: number;
  totalBooks: number;
  files: Record<string, string>;
}

export interface CatalogBook {
  id: string;
  slug: string;
  stream: DomainSlug;
  streamName: string;
  subtheme: string;
  tags?: string[];
  tier: number;
  priorityRank: number;
  title: string;
  author: string;
  focus: string;
  bookClass: string;
  status: "verified" | "in_progress" | "paused_quota" | "paused" | "pending";
  sourceMode: "local_file" | string;
  sourceFile?: string;
  estimatedOrigChars: number;
  minTargetChars: number;
  contentChars: number;
  actualChars: number;
  pctOfOriginal?: number;
  targetChapters: number;
  chaptersDone: number;
  contentHash: string;
}

export interface CatalogPayload {
  totalBooks: number;
  verifiedBooks: number;
  sourceFolder?: string;
  books: CatalogBook[];
}

export interface TaxonomySubtopic {
  name: string;
  count: number;
  books: { id: string; title: string; author: string }[];
}

export interface TaxonomyDomain {
  slug: string;
  name: string;
  description: string;
  bookCount: number;
  subtopics: TaxonomySubtopic[];
}

export interface TaxonomyPayload {
  generatedAt: string;
  totalBooks: number;
  domains: TaxonomyDomain[];
  tagIndex: Record<string, string[]>;
}

export interface QuotaState {
  mode: "active" | "paused_quota" | "paused_manual" | string;
  reason: string;
  retryAfter?: string;
  updatedAt: string;
  chunksSinceResume?: number;
  history?: { event: string; reason: string; at: string }[];
}

export interface PipelinePayload {
  generatedAt: string;
  sourceFolder: string;
  quota: QuotaState;
  summary: {
    totalBooks: number;
    verified: number;
    inProgress: number;
    paused: number;
    pending: number;
    chaptersDone: number;
    chaptersTotal: number;
  };
  queue: {
    id: string;
    title: string;
    status: string;
    chaptersDone: number;
    targetChapters: number;
    pctOfOriginal: number;
    pausedReason?: string;
  }[];
}

export interface DiagramNode {
  id?: string;
  label?: string;
  title?: string;
  sublabel?: string;
  detail?: string;
  description?: string;
  color?: string;
}

export interface DiagramQuadrant {
  label?: string;
  title?: string;
  detail?: string;
  description?: string;
  color?: string;
}

export interface ComparisonSide {
  title: string;
  badge?: string;
  subtitle?: string;
  items?: string[];
  points?: string[];
}

export interface BookDiagram {
  type: "cycle" | "flow" | "matrix" | "comparison" | "timeline";
  title: string;
  caption?: string;
  nodes?: DiagramNode[];
  quadrants?: DiagramQuadrant[];
  comparison?: {
    sideA: ComparisonSide;
    sideB: ComparisonSide;
  };
}

export interface ChartDatum {
  label: string;
  value: number;
  color?: string;
  note?: string;
}

export interface BookChart {
  type: "bar" | "horizontal_bar" | "line" | "donut" | "stacked_bar";
  title: string;
  caption?: string;
  unit?: string;
  data: ChartDatum[];
}

export interface BookTable {
  title: string;
  caption?: string;
  headers: string[];
  rows: (string | number)[][];
}

export interface BookChapter {
  id: string;
  order: number;
  headline: string;
  sectionScope?: string;
  scope?: string;
  content: string;
  keyTerms?: { term: string; meaning: string }[];
  crossStreamParallels?: { stream: string; concept: string; relation: string }[];
  keyTakeaway?: string;
  diagram?: BookDiagram;
  charts?: BookChart[];
  tables?: BookTable[];
  exercises?: { title: string; fullText: string; steps?: string[] }[];
  origChars?: number;
  minTargetChars?: number;
  generatedContentChars?: number;
  pctOfOriginal?: number;
  origBasis?: string;
}

export interface MindMapNode {
  label: string;
  description?: string;
  children?: MindMapNode[];
}

export interface BookDetail {
  id: string;
  slug: string;
  stream: DomainSlug;
  streamName: string;
  subtheme: string;
  tags?: string[];
  tier: number;
  title: string;
  author: string;
  sourceMode: string;
  sourceFile?: string;
  sourceNote?: string;
  verifiedUrls?: string[];
  webVerificationSummary?: string;
  estimatedOrigChars: number;
  minTargetChars: number;
  contentChars: number;
  actualChars: number;
  pctOfOriginal: number;
  neutralAwarenessFraming?: string;
  crossStreamSynthesis?: Record<string, string>;
  onePageSummary: {
    elevatorPitch?: string;
    executiveSummary?: string;
    coreThesis?: string;
    keyPillars?: { title: string; description: string }[];
    frameworkName?: string;
    frameworkSummary?: string;
    frameworkSteps?: { step: number; name: string; summary: string }[];
    readingRoadmap?: { goalOrAudience: string; recommendedChapters: string; rationale: string }[];
    strengths?: (string | { title?: string; name?: string; description?: string; summary?: string })[];
    internalTensionsAndDebates?: (string | { title?: string; name?: string; description?: string; summary?: string })[];
    blindSpotsAndCounterarguments?: (string | { title?: string; name?: string; description?: string; summary?: string })[];
  };
  blinks: BookChapter[];
  ideaCards?: { id: string; type: string; title: string; content: string }[];
  textualAnalogies?: { title: string; explanation: string }[];
  mindMap?: MindMapNode;
  bookCharts?: BookChart[];
  bookTables?: BookTable[];
}

export interface ReaderSettings {
  theme: ReaderTheme;
  fontFamily: FontFamily;
  fontSize: number;
  lineHeight: number;
}
