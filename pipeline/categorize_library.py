#!/usr/bin/env python3
"""Intelligent multi-domain categorization for locally ingested books.

Organizes downloaded books into a logical hierarchy:
  Domain -> Subtopic -> Book (with cross-domain tags)
Respects manual overrides in pipeline/taxonomy_overrides.json.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = ROOT / "pipeline" / "manifest.json"
OVERRIDES_PATH = ROOT / "pipeline" / "taxonomy_overrides.json"
TAXONOMY_OUT = ROOT / "content" / "taxonomy.json"

DOMAIN_RULES: list[dict] = [
    {
        "slug": "science-systems",
        "name": "Science & Systems",
        "description": "Physics, biology, complexity, scientific reasoning, and systems thinking.",
        "subtopics": {
            "Systems & Complexity": ["system", "feedback", "network", "complexity", "entropy", "chaos", "emergence"],
            "Physics & Cosmology": ["quantum", "relativity", "universe", "physics", "cosmos", "atom", "thermodynamics", "energy"],
            "Biology & Evolution": ["evolution", "gene", "dna", "cell", "biology", "species", "darwin", "ecology", "nature"],
            "Mathematics & Logic": ["probability", "bayes", "statistics", "math", "algebra", "logic", "algorithm", "proof"],
        },
    },
    {
        "slug": "psychology-behavior",
        "name": "Psychology & Behavior",
        "description": "Cognitive science, decision making, habits, emotion, and human motivation.",
        "subtopics": {
            "Habits & Productivity": ["habit", "focus", "attention", "deep work", "productivity", "routine", "discipline", "atomic"],
            "Decision Making & Biases": ["bias", "heuristic", "thinking", "decision", "rational", "judgment", "intuition", "noise"],
            "Neuroscience & Mind": ["brain", "neuron", "dopamine", "memory", "consciousness", "sleep", "neuroscience", "perception"],
            "Emotional & Social Intelligence": ["emotion", "empathy", "influence", "persuasion", "relationship", "attachment", "trauma"],
        },
    },
    {
        "slug": "philosophy-contemplative",
        "name": "Philosophy & Contemplative",
        "description": "Classical and modern philosophy, ethics, epistemology, and contemplative traditions.",
        "subtopics": {
            "Stoicism & Virtue Ethics": ["stoic", "marcus", "seneca", "epictetus", "virtue", "ethics", "morality", "justice"],
            "Eastern & Contemplative": ["yoga", "tantra", "shaivism", "buddhis", "buddha", "bhikkhu", "zen", "tao", "dharma", "dhamma", "sutta", "nikaya", "theravada", "mahayana", "vajrayana", "pali", "advaita", "vedanta", "sutra", "compassion", "altruism", "rinpoche", "tibetan", "nirvana", "nibbana", "samsara", "ajahn"],
            "Abhidhamma & Buddhist Psychology": ["abhidhamma", "abhidhammattha", "citta", "cetasika", "rupa", "khandha", "paramattha", "paccaya", "conditionality", "paticcasamuppada", "dependent origination", "mental factors", "cognitive process"],
            "Mental Cultivation & Practice": ["visuddhimagga", "path of purification", "satipatthana", "vipassana", "anapanasati", "mindfulness", "meditation", "samadhi", "jhana", "kasina", "concentration", "insight", "sila", "panna", "asava", "purification"],
            "Epistemology & Metaphysics": ["epistemology", "metaphysics", "ontology", "truth", "knowledge", "reality", "plato", "aristotle", "kant"],
            "Existentialism & Meaning": ["meaning", "existential", "absurd", "nietzsche", "viktor", "freedom", "purpose"],
        },
    },
    {
        "slug": "economics-business",
        "name": "Economics & Strategy",
        "description": "Markets, finance, investing, leadership, organizations, and strategic thinking.",
        "subtopics": {
            "Investing & Personal Finance": ["invest", "wealth", "money", "compound", "portfolio", "stock", "dividend", "finance", "capital"],
            "Strategy & Leadership": ["strategy", "leadership", "management", "startup", "founder", "execution", "organization", "negotiation"],
            "Economics & Markets": ["econom", "inflation", "market", "trade", "macro", "incentive", "price", "gdp", "supply"],
            "Marketing & Product": ["marketing", "brand", "customer", "growth", "product", "design", "positioning", "storytelling"],
        },
    },
    {
        "slug": "technology-engineering",
        "name": "Technology & Engineering",
        "description": "Software architecture, AI/ML, distributed systems, and computing craft.",
        "subtopics": {
            "Software Architecture": ["architecture", "clean code", "refactor", "pattern", "distributed", "microservice", "database", "compiler"],
            "AI & Machine Learning": ["machine learning", "neural network", "deep learning", "transformer", "llm", "artificial intelligence", "gradient"],
            "Security & Networking": ["security", "cryptography", "protocol", "tcp", "http", "encryption", "zero trust"],
            "Product & Engineering Craft": ["devops", "testing", "reliability", "sre", "performance", "linux", "kernel", "git"],
        },
    },
    {
        "slug": "history-society",
        "name": "History & Society",
        "description": "World history, geopolitics, sociology, biography, and cultural evolution.",
        "subtopics": {
            "World & Civilization History": ["history", "empire", "civilization", "century", "war", "revolution", "ancient", "medieval"],
            "Geopolitics & Governance": ["geopolit", "democracy", "constitution", "policy", "state", "nation", "power", "law"],
            "Sociology & Culture": ["society", "culture", "media", "religion", "language", "anthropology", "urban", "education"],
            "Biographies & Memoirs": ["biography", "memoir", "autobiography", "life of", "letters", "diary"],
        },
    },
    {
        "slug": "health-longevity",
        "name": "Health & Longevity",
        "description": "Nutrition, exercise physiology, sleep science, medicine, and mental health.",
        "subtopics": {
            "Exercise & Physiology": ["exercise", "muscle", "strength", "vo2", "cardio", "training", "longevity", "metabolism"],
            "Nutrition & Medicine": ["nutrition", "diet", "fasting", "medicine", "disease", "immune", "microbiome", "glucose"],
            "Sleep & Recovery": ["sleep", "circadian", "recovery", "breath", "stress", "cortisol", "nervous system"],
        },
    },
    {
        "slug": "literature-arts",
        "name": "Literature & Arts",
        "description": "Fiction, essays, aesthetics, music, writing craft, and creative practice.",
        "subtopics": {
            "Writing & Rhetoric": ["writing", "rhetoric", "grammar", "prose", "fiction", "story", "narrative", "essay"],
            "Creativity & Design": ["creativ", "art", "design", "music", "aesthetic", "visual", "typography", "craft"],
            "World Literature": ["novel", "poem", "poetry", "drama", "myth", "classic", "fable"],
        },
    },
]

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "your", "into", "about", "book", "chapter",
    "introduction", "part", "one", "two", "three", "how", "why", "what", "when", "where", "which",
    "more", "less", "over", "under", "between", "through", "after", "before", "their", "there",
    "have", "has", "will", "would", "could", "should", "they", "them", "been", "being", "were",
    "also", "very", "most", "some", "many", "such", "than", "then", "only", "just", "like", "make",
}


def _extract_top_tags(text: str, limit: int = 4) -> list[str]:
    words = re.findall(r"[a-zA-Z]{4,}", text.lower())
    freq: dict[str, int] = defaultdict(int)
    for w in words:
        if w not in STOPWORDS:
            freq[w] += 1
    ranked = sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))
    return [w for w, _ in ranked[:limit]]


def classify_text(title: str, author: str, folder_hint: str, sample_text: str) -> dict:
    """Score book metadata and opening text against DOMAIN_RULES."""
    weighted_blob = " ".join([title] * 5 + [author] * 2 + [folder_hint] * 4 + [sample_text[:12000]]).lower()

    best_domain = {"slug": "general-knowledge", "name": "General Knowledge"}
    best_subtopic = "Uncategorized"
    best_score = 0
    matched_tags: list[str] = []
    domain_scores: list[tuple[int, str, str]] = []

    for dom in DOMAIN_RULES:
        dom_score = 0
        dom_best_sub = next(iter(dom["subtopics"].keys()))
        dom_best_sub_score = 0
        for sub_name, keywords in dom["subtopics"].items():
            sub_score = 0
            for kw in keywords:
                count = len(re.findall(r"\b" + re.escape(kw), weighted_blob))
                if count:
                    sub_score += min(count, 12)
                    if kw not in matched_tags:
                        matched_tags.append(kw)
            dom_score += sub_score
            if sub_score > dom_best_sub_score:
                dom_best_sub_score = sub_score
                dom_best_sub = sub_name

        if dom_score > 0:
            domain_scores.append((dom_score, dom["slug"], dom["name"]))
        if dom_score > best_score:
            best_score = dom_score
            best_domain = {"slug": dom["slug"], "name": dom["name"]}
            best_subtopic = dom_best_sub

    # Fallback: use parent folder name as subtopic hint if keyword signal is weak
    if best_score == 0 and folder_hint:
        clean_hint = folder_hint.replace("_", " ").replace("-", " ").strip().title()
        if clean_hint:
            best_subtopic = clean_hint

    secondary_domains = [
        {"slug": s, "name": n, "score": sc}
        for sc, s, n in sorted(domain_scores, reverse=True)[1:3]
        if sc >= max(2, int(best_score * 0.45))
    ]

    tags = matched_tags[:4] if matched_tags else _extract_top_tags(sample_text, 4)
    return {
        "domain": best_domain["slug"],
        "domainName": best_domain["name"],
        "subtopic": best_subtopic,
        "confidence": min(1.0, round(best_score / 25.0, 2)) if best_score else 0.15,
        "tags": tags,
        "crossLinks": secondary_domains,
    }


def rebuild_taxonomy() -> dict:
    """Rebuild content/taxonomy.json and update manifest domain/subtopic metadata."""
    if not MANIFEST_PATH.exists():
        payload = {
            "generatedAt": datetime.now(timezone.utc).isoformat(),
            "totalBooks": 0,
            "domains": [],
            "tagIndex": {},
        }
        TAXONOMY_OUT.parent.mkdir(parents=True, exist_ok=True)
        TAXONOMY_OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return payload

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    overrides = json.loads(OVERRIDES_PATH.read_text(encoding="utf-8")) if OVERRIDES_PATH.exists() else {}

    domains_map: dict[str, dict] = {}
    tag_index: dict[str, list[str]] = defaultdict(list)

    for book in manifest.get("books", []):
        bid = book["id"]
        if bid in overrides:
            ov = overrides[bid]
            book["stream"] = ov.get("domain", book.get("stream", "general-knowledge"))
            book["stream_name"] = ov.get("domainName", book.get("stream_name", "General Knowledge"))
            book["subtheme"] = ov.get("subtopic", book.get("subtheme", "General"))
            if "tags" in ov:
                book["tags"] = ov["tags"]

        dom_slug = book.get("stream", "general-knowledge")
        dom_name = book.get("stream_name", "General Knowledge")
        sub_name = book.get("subtheme", "General")

        if dom_slug not in domains_map:
            rule_desc = next((d["description"] for d in DOMAIN_RULES if d["slug"] == dom_slug), "Categorized local books.")
            domains_map[dom_slug] = {
                "slug": dom_slug,
                "name": dom_name,
                "description": rule_desc,
                "bookCount": 0,
                "subtopics": defaultdict(list),
            }
        domains_map[dom_slug]["bookCount"] += 1
        domains_map[dom_slug]["subtopics"][sub_name].append(
            {"id": bid, "title": book["title"], "author": book.get("author", "Unknown")}
        )
        for t in book.get("tags", []):
            if bid not in tag_index[t]:
                tag_index[t].append(bid)

    domains_out = []
    for dom in sorted(domains_map.values(), key=lambda d: (-d["bookCount"], d["name"])):
        subs = [
            {"name": sname, "count": len(items), "books": items}
            for sname, items in sorted(dom["subtopics"].items(), key=lambda kv: (-len(kv[1]), kv[0]))
        ]
        domains_out.append(
            {
                "slug": dom["slug"],
                "name": dom["name"],
                "description": dom["description"],
                "bookCount": dom["bookCount"],
                "subtopics": subs,
            }
        )

    payload = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "totalBooks": len(manifest.get("books", [])),
        "domains": domains_out,
        "tagIndex": dict(sorted(tag_index.items(), key=lambda kv: (-len(kv[1]), kv[0]))),
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    TAXONOMY_OUT.parent.mkdir(parents=True, exist_ok=True)
    TAXONOMY_OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    tax = rebuild_taxonomy()
    print(f"Taxonomy rebuilt: {tax['totalBooks']} books across {len(tax['domains'])} domain(s).")
