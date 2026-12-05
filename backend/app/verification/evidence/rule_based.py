import re
from datetime import datetime, timezone
from typing import Optional, List, Tuple, Dict, Any

from app.verification.evidence.base import EvidenceAnalyzer
from app.verification.evidence.models import (
    EvidenceType,
    EvidenceRelevance,
    ExtractedEvidenceItem
)
from app.verification.preprocessing import segment_sentences

NEGATION_PATTERNS = [
    r"\bnot\b",
    r"\bno\b",
    r"\bnever\b",
    r"\bdenied\b",
    r"\bdenies\b",
    r"\brejected\b",
    r"\brejects\b",
    r"\brefused\b",
    r"\bfailed to\b",
    r"\buntrue\b",
    r"\bfalse\b",
    r"\bhalted\b",
    r"\bdismissed\b",
    r"\bcontrary to\b",
    r"\brefuted\b",
    r"\bdisputed\b",
    r"\bdebunked\b",
    r"\bdebunks\b",
    r"\bhoax\b",
    r"\bfake\b",
    r"\bfake news\b",
    r"\bfact[- ]check\b",
    r"\bno truth\b",
    r"\bfalsely claimed\b",
    r"\bviral claim is false\b",
    r"\bunfounded\b",
    r"\bmisleading\b",
    r"\bmisinformation\b",
    r"\bdisinformation\b",
    r"\bdoctored\b",
    r"\bmanipulated\b",
    r"\bbogus\b",
    r"\brumou?r\b",
    r"\bclarifies that no\b",
    r"\bdenial\b",
    r"\bincorrect\b",
]

WEAK_CONTEXT_PREDICATES = [
    r"\bconsidered\b",
    r"\bconsidering\b",
    r"\bdiscussed\b",
    r"\bdiscussing\b",
    r"\bproposed\b",
    r"\breviewing\b",
    r"\bunder review\b",
    r"\bplanning\b",
    r"\bweighing\b",
    r"\bmulls\b",
    r"\bmulling\b",
    r"\bmay\b",
    r"\bmight\b",
    r"\bcould\b",
]

STABILITY_PATTERNS = [
    r"\bunchanged\b",
    r"\bmaintained\b",
    r"\bheld steady\b",
    r"\bretained\b",
    r"\bkept steady\b",
    r"\bstatus quo\b",
    r"\bpaused\b",
]

CHANGE_INCREASE_PATTERNS = [
    r"\bincreased\b",
    r"\braised\b",
    r"\bhiked\b",
    r"\bhike\b",
    r"\bsurged\b",
    r"\bgrew\b",
    r"\bclimbed\b",
]

CHANGE_DECREASE_PATTERNS = [
    r"\bdecreased\b",
    r"\blowered\b",
    r"\bcut\b",
    r"\breduced\b",
    r"\bfell\b",
    r"\bdropped\b",
    r"\bslashed\b",
]

MONTH_NAMES = [
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
    "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec"
]


def extract_numbers_and_units(text: str) -> List[Dict[str, Any]]:
    """Extracts numbers, currencies, percentages, and scale multipliers from text."""
    results = []
    # Match currency values like $5 billion, ₹500 crore, Rs 300 cr
    currency_pattern = re.compile(
        r"([\$€£₹]|rs\.?|inr|usd)?\s*([0-9]+(?:[\.,][0-9]+)?)\s*(%|percent|crore|cr|billion|million|lakh|bn|m|k|trillion)?",
        re.IGNORECASE
    )
    for match in currency_pattern.finditer(text):
        currency, val_str, unit = match.groups()
        if not val_str:
            continue
        try:
            val_clean = val_str.replace(",", "")
            numeric_val = float(val_clean)
        except ValueError:
            continue
        unit_str = (unit or "").lower().strip()
        curr_str = (currency or "").lower().strip()
        raw_token = match.group(0).strip()
        # Avoid standalone single digits unless with currency or unit
        if not curr_str and not unit_str and numeric_val < 10 and len(val_clean) == 1:
            continue
        # Filter standalone 4-digit calendar years so they are handled cleanly by temporal analysis
        if not curr_str and not unit_str and 1900 <= numeric_val <= 2099:
            continue
        results.append({

            "raw": raw_token,
            "value": numeric_val,
            "currency": curr_str,
            "unit": unit_str
        })
    return results


def extract_dates_and_years(text: str) -> List[Dict[str, Any]]:
    """Extracts years, months, and calendar dates from text."""
    dates = []
    # 4-digit years between 1900 and 2099
    year_pattern = re.compile(r"\b(19\d{2}|20\d{2})\b")
    for y_m in year_pattern.finditer(text):
        dates.append({"type": "year", "value": y_m.group(1), "raw": y_m.group(1)})

    # Month + Year like June 2026, March 2025
    month_year_pattern = re.compile(
        r"\b(" + "|".join(MONTH_NAMES) + r")\s+(19\d{2}|20\d{2})\b",
        re.IGNORECASE
    )
    for my_m in month_year_pattern.finditer(text):
        dates.append({
            "type": "month_year",
            "month": my_m.group(1).lower(),
            "year": my_m.group(2),
            "raw": my_m.group(0)
        })

    # Exact day + month like 10 June, June 15
    day_month_pattern = re.compile(
        r"\b(?:([0-3]?[0-9])\s+(" + "|".join(MONTH_NAMES) + r")|(" + "|".join(MONTH_NAMES) + r")\s+([0-3]?[0-9]))\b",
        re.IGNORECASE
    )
    for dm_m in day_month_pattern.finditer(text):
        raw = dm_m.group(0)
        dates.append({"type": "date", "raw": raw.lower()})

    return dates


class RuleBasedEvidenceAnalyzer(EvidenceAnalyzer):
    """
    Deterministic evidence extraction and stance comparison engine.
    Strictly forbids hallucination or synthetic quotes: evidence_text must be
    a verbatim excerpt from the source snippet or text.
    """

    def analyze_evidence(
        self,
        claim_id: int,
        claim_text: str,
        source_id: Optional[int],
        source_title: Optional[str],
        source_snippet: Optional[str],
        source_url: str,
        source_domain: Optional[str] = None,
        source_publisher: Optional[str] = None,
        publish_date: Optional[str] = None,
        claim_entities: Optional[List[str]] = None,
        claim_numbers: Optional[List[str]] = None,
        claim_dates: Optional[List[str]] = None,
    ) -> ExtractedEvidenceItem:
        claim_clean = claim_text.strip()
        title_clean = (source_title or "").strip()
        snippet_clean = (source_snippet or "").strip()
        if title_clean and snippet_clean:
            if snippet_clean.lower().startswith(title_clean.lower()[:40]):
                combined_source_text = snippet_clean
            else:
                combined_source_text = f"{title_clean}. {snippet_clean}"
        else:
            combined_source_text = title_clean or snippet_clean

        combined_source_text = combined_source_text.strip()

        # If source text is empty or meaningless
        if not combined_source_text or len(combined_source_text) < 15:
            return ExtractedEvidenceItem(
                claim_id=claim_id,
                source_id=source_id,
                evidence_text=combined_source_text or "No snippet or content available from source.",
                snippet=combined_source_text or "No snippet available",
                evidence_type=EvidenceType.INSUFFICIENT,
                direction=EvidenceType.INSUFFICIENT.value,
                relevance=EvidenceRelevance.LOW,
                relevance_score=0.1,
                confidence_in_extraction=0.9,
                stance_confidence=0.2,
                source_location="metadata",
                extraction_method="rule_based",
                extracted_at=datetime.now(timezone.utc),
                url=source_url,
                article_title=source_title,
                publisher=source_publisher,
                domain=source_domain,
                publish_date=publish_date,
                explanation="Source provides insufficient textual content to evaluate the claim."
            )

        # 1. Select the most relevant sentence/passage from source text
        sentences = segment_sentences(combined_source_text)
        best_passage, passage_score = self._select_best_passage(
            claim_clean, sentences, claim_entities or []
        )

        if not best_passage:
            best_passage = combined_source_text[:300]
            passage_score = 0.2

        # 2. Extract structured elements from claim and chosen passage
        claim_nums = extract_numbers_and_units(claim_clean)
        source_nums = extract_numbers_and_units(best_passage)

        claim_temporal = extract_dates_and_years(claim_clean)
        source_temporal = extract_dates_and_years(best_passage)

        # 3. Check entity overlap across combined source text (title + snippet)
        entity_match, matched_entities = self._evaluate_entities(
            claim_clean, combined_source_text, claim_entities or []
        )

        # 4. Check for Negation & Stance
        stance, confidence, relevance_tier, explanation = self._determine_stance(
            claim_text=claim_clean,
            source_passage=best_passage,
            full_source_text=combined_source_text,
            entity_match=entity_match,
            matched_entities=matched_entities,
            claim_nums=claim_nums,
            source_nums=source_nums,
            claim_temporal=claim_temporal,
            source_temporal=source_temporal,
            passage_score=passage_score,
            publish_date=publish_date,
        )

        norm_rel_score = 0.9 if relevance_tier == EvidenceRelevance.HIGH else (0.6 if relevance_tier == EvidenceRelevance.MEDIUM else 0.25)

        return ExtractedEvidenceItem(
            claim_id=claim_id,
            source_id=source_id,
            evidence_text=best_passage,
            snippet=best_passage,
            evidence_type=stance,
            direction=stance.value,
            relevance=relevance_tier,
            relevance_score=norm_rel_score,
            confidence_in_extraction=confidence,
            stance_confidence=0.85 if stance in (EvidenceType.SUPPORTING, EvidenceType.CONTRADICTING) else 0.6,
            source_location="snippet",
            extraction_method="rule_based",
            extracted_at=datetime.now(timezone.utc),
            url=source_url,
            article_title=source_title,
            publisher=source_publisher,
            domain=source_domain,
            publish_date=publish_date,
            explanation=explanation
        )

    _SYNONYM_GROUPS = {
        "land_c": {"land", "landed", "lands", "landing", "touchdown", "touched"},
        "ban_c": {"ban", "banned", "bans", "prohibit", "prohibited", "outlaw", "outlawed", "block", "blocked", "withdraw", "withdrawing", "discontinue", "discontinuation", "stop", "stopped"},
        "win_c": {"win", "wins", "won", "winner", "winners", "champion", "champions", "victory", "title"},
        "approve_c": {"approve", "approved", "approves", "pass", "passed", "enact", "enacted", "clear", "cleared", "sanction", "sanctioned", "sign", "signed"},
        "launch_c": {"launch", "launched", "launches", "deploy", "deployed", "deploys", "unveil", "unveiled"},
        "confirm_c": {"confirm", "confirmed", "confirms", "declare", "declared", "announce", "announced", "announces", "verify", "verified"},
        "cut_c": {"cut", "cuts", "slash", "slashed", "reduce", "reduced", "lower", "lowered", "trim", "trimmed", "drop", "dropped"},
        "increase_c": {"increase", "increased", "hike", "hiked", "raise", "raised", "boost", "boosted", "surge", "surged"},
        "death_c": {"die", "died", "dies", "dead", "kill", "killed", "kills", "passed"},
        "alive_c": {"alive", "survived", "survives", "healthy", "recovering"},
        "arrest_c": {"arrest", "arrested", "detain", "detained", "apprehended"},
        "resign_c": {"resign", "resigned", "resigns", "quit", "quits", "stepped"},
    }
    _WORD_TO_CONCEPT = {
        word: concept for concept, words in _SYNONYM_GROUPS.items() for word in words
    }

    @classmethod
    def _stem_token(cls, tok: str) -> str:
        """Maps common synonyms to canonical action concepts and strips inflection suffixes."""
        w = tok.lower()
        if w in cls._WORD_TO_CONCEPT:
            return cls._WORD_TO_CONCEPT[w]
        for suffix in ("ations", "ation", "ments", "ment", "ingly", "edly", "ing", "ied", "ies", "ed", "es", "s", "ly"):
            if len(w) > len(suffix) + 3 and w.endswith(suffix):
                stem = w[:-len(suffix)]
                return cls._WORD_TO_CONCEPT.get(stem, stem)
        return w

    def _select_best_passage(
        self, claim: str, sentences: List[str], entities: List[str]
    ) -> Tuple[str, float]:
        """Finds the source sentence with the highest factual keyword and entity overlap."""
        if not sentences:
            return "", 0.0

        claim_tokens = set(re.findall(r"\b[a-zA-Z0-9_\$₹%]{3,}\b", claim.lower()))
        stop_words = {"the", "and", "for", "that", "this", "with", "from", "were", "been", "have", "said", "also", "into"}
        claim_meaningful = claim_tokens - stop_words
        claim_stems = {self._stem_token(t) for t in claim_meaningful}

        best_sentence = sentences[0]
        max_score = -1.0

        for sent in sentences:
            sent_lower = sent.lower()
            sent_tokens = set(re.findall(r"\b[a-zA-Z0-9_\$₹%]{3,}\b", sent_lower))
            sent_stems = {self._stem_token(t) for t in sent_tokens}
            overlap = claim_stems.intersection(sent_stems)
            score = len(overlap) / max(len(claim_stems), 1)

            # Capped bonus for named entity matches so entities alone cannot fake predicate alignment
            entity_bonus = 0.0
            for ent in entities:
                if ent.lower() in sent_lower:
                    entity_bonus += 0.15
            score += min(entity_bonus, 0.25)

            if score > max_score:
                max_score = score
                best_sentence = sent

        return best_sentence, max(max_score, 0.1)

    def _evaluate_entities(
        self, claim: str, source_text: str, entities: List[str]
    ) -> Tuple[bool, List[str]]:
        """Checks if key entities or core topic terms in the claim are referenced in the source text."""
        source_lower = source_text.lower()
        matched = []
        for ent in entities:
            ent_lower = ent.lower().strip()
            if ent_lower in source_lower:
                matched.append(ent)
            else:
                # For multi-word entities (e.g. "500 rupee notes"), match if >=2 significant sub-tokens appear
                ent_parts = [p for p in re.findall(r"[a-z0-9]{3,}", ent_lower) if p not in {"the", "and", "for", "of"}]
                if len(ent_parts) >= 2 and sum(1 for p in ent_parts if p in source_lower) >= 2:
                    matched.append(ent)

        # Also check capitalized tokens from claim
        claim_capitalized = set(re.findall(r"\b[A-Z][a-zA-Z0-9]+\b", claim))
        skip_caps = {"the", "in", "on", "at", "for", "and", "according", "breaking", "news"}
        meaningful_caps = [cap for cap in claim_capitalized if cap.lower() not in skip_caps]
        for cap in meaningful_caps:
            if cap.lower() in source_lower and cap not in matched:
                matched.append(cap)

        if entities:
            return len(matched) > 0, matched

        if len(matched) > 0:
            return True, matched

        # Fallback when claim has no extracted entity list or no capitalized match:
        # require at least 2 meaningful non-stopword content tokens/stems to overlap.
        content_tokens = set(re.findall(r"\b[a-z]{4,}\b", claim.lower())) - {
            "that", "with", "from", "were", "been", "have", "said", "also", "into",
            "this", "about", "their", "occurred", "yesterday", "today", "tomorrow"
        }
        source_tokens = set(re.findall(r"\b[a-z]{4,}\b", source_lower))
        c_stems = {self._stem_token(t) for t in content_tokens}
        s_stems = {self._stem_token(t) for t in source_tokens}
        return len(c_stems.intersection(s_stems)) >= 2, matched

    def _compute_predicate_overlap(
        self, claim_text: str, source_passage: str, matched_entities: List[str]
    ) -> Tuple[float, int]:
        """Measures overlap of meaningful non-entity action/predicate tokens between claim and passage."""
        claim_lower = claim_text.lower()
        source_lower = source_passage.lower()
        stop_tokens = {
            "the", "and", "for", "was", "are", "has", "had", "not", "its", "did", "who",
            "all", "new", "one", "two", "can", "may", "out", "now", "but", "she", "him",
            "his", "her", "our", "you", "via", "per", "that", "with", "from", "were", "been",
            "have", "said", "also", "into", "this", "about", "their", "will", "would",
            "could", "should", "after", "before", "during", "under", "over", "between",
            "through", "news", "report"
        }
        claim_tokens = set(re.findall(r"\b[a-zA-Z]{3,}\b", claim_lower)) - stop_tokens
        for ent in matched_entities:
            for ent_w in ent.lower().split():
                claim_tokens.discard(ent_w)

        if not claim_tokens:
            return 0.0, 0

        source_words = set(re.findall(r"\b[a-zA-Z]{3,}\b", source_lower))
        source_stems = {self._stem_token(w) for w in source_words}
        matched_tokens = [
            tok for tok in claim_tokens
            if tok in source_words or self._stem_token(tok) in source_stems
        ]
        return len(matched_tokens) / len(claim_tokens), len(matched_tokens)

    def _determine_stance(
        self,
        claim_text: str,
        source_passage: str,
        entity_match: bool,
        matched_entities: List[str],
        claim_nums: List[Dict[str, Any]],
        source_nums: List[Dict[str, Any]],
        claim_temporal: List[Dict[str, Any]],
        source_temporal: List[Dict[str, Any]],
        passage_score: float,
        full_source_text: Optional[str] = None,
        publish_date: Optional[str] = None,
    ) -> Tuple[EvidenceType, float, EvidenceRelevance, str]:
        claim_lower = claim_text.lower()
        source_lower = source_passage.lower()
        combined_lower = (full_source_text or source_passage).lower()

        kw_ratio, kw_matched_count = self._compute_predicate_overlap(
            claim_text, source_passage, matched_entities
        )
        if kw_matched_count == 0 and full_source_text and full_source_text != source_passage:
            kw_ratio, kw_matched_count = self._compute_predicate_overlap(
                claim_text, full_source_text, matched_entities
            )

        # Relevance gate: reject unrelated snippets BEFORE checking numbers/dates/negations
        if not entity_match and passage_score < 0.30:
            return (
                EvidenceType.INSUFFICIENT,
                0.85,
                EvidenceRelevance.LOW,
                "Source does not match primary claim entities or key assertions."
            )

        if kw_matched_count == 0 and passage_score < 0.35:
            return (
                EvidenceType.INSUFFICIENT,
                0.82,
                EvidenceRelevance.LOW,
                "Source shares insufficient relevant assertions with the claim to verify or refute it."
            )

        # ==========================================
        # 1. Numerical Analysis (Discrepancy / Match)
        # ==========================================
        if claim_nums and source_nums and (kw_matched_count >= 1 or passage_score >= 0.35):
            for c_num in claim_nums:
                c_val = c_num["value"]
                c_unit = c_num["unit"]
                exact_match_found = False
                conflict_found = False
                conflict_val = None

                for s_num in source_nums:
                    s_val = s_num["value"]
                    s_unit = s_num["unit"]

                    if c_val == s_val and (not c_unit or not s_unit or c_unit == s_unit):
                        exact_match_found = True
                        break
                    elif c_val != s_val and (
                        (c_unit and s_unit and c_unit == s_unit)
                        or (not c_unit and not s_unit and kw_matched_count >= 2)
                    ):
                        conflict_found = True
                        conflict_val = s_num["raw"]

                if conflict_found and not exact_match_found:
                    return (
                        EvidenceType.CONTRADICTING,
                        0.95,
                        EvidenceRelevance.HIGH,
                        f"Numerical conflict: Claim asserts {c_num['raw']}, but source specifies {conflict_val}."
                    )

        # ==========================================
        # 2. Date / Temporal Analysis
        # ==========================================
        if claim_temporal and source_temporal and (kw_matched_count >= 2 or kw_ratio >= 0.30):
            claim_years = [t["value"] for t in claim_temporal if t.get("type") == "year"]
            source_years = [t["value"] for t in source_temporal if t.get("type") == "year"]

            if claim_years and source_years:
                if not any(cy in source_years for cy in claim_years):
                    return (
                        EvidenceType.CONTRADICTING,
                        0.90,
                        EvidenceRelevance.HIGH,
                        f"Temporal conflict: Claim asserts date ({', '.join(claim_years)}), but source references ({', '.join(source_years)})."
                    )

            # Check day/month conflicts if discussing same event
            claim_my = [t for t in claim_temporal if t.get("type") == "month_year"]
            source_my = [t for t in source_temporal if t.get("type") == "month_year"]
            if claim_my and source_my:
                c_m = claim_my[0]
                s_m = source_my[0]
                if c_m["year"] == s_m["year"] and c_m["month"] != s_m["month"]:
                    return (
                        EvidenceType.CONTRADICTING,
                        0.92,
                        EvidenceRelevance.HIGH,
                        f"Temporal conflict: Claim mentions {c_m['raw']}, whereas source states {s_m['raw']}."
                    )

        # ==========================================
        # 3. Negation & Stability vs Change
        # ==========================================
        claim_has_negation = any(re.search(pat, claim_lower) for pat in NEGATION_PATTERNS)
        source_has_negation = any(re.search(pat, source_lower) for pat in NEGATION_PATTERNS)

        claim_has_increase = any(re.search(pat, claim_lower) for pat in CHANGE_INCREASE_PATTERNS)
        source_has_stability = any(re.search(pat, source_lower) for pat in STABILITY_PATTERNS)
        source_has_decrease = any(re.search(pat, source_lower) for pat in CHANGE_DECREASE_PATTERNS)

        if claim_has_increase and source_has_stability and kw_matched_count >= 1:
            return (
                EvidenceType.CONTRADICTING,
                0.95,
                EvidenceRelevance.HIGH,
                "Action contradiction: Claim asserts increase/change, but source reports status quo / unchanged."
            )

        if claim_has_increase and source_has_decrease and kw_matched_count >= 1:
            return (
                EvidenceType.CONTRADICTING,
                0.95,
                EvidenceRelevance.HIGH,
                "Directional contradiction: Claim asserts increase, whereas source reports cut/reduction."
            )

        # Opposing action concept detection (e.g. banned vs continues/in circulation; dead vs alive)
        claim_concepts = {self._stem_token(w) for w in re.findall(r"\b[a-zA-Z]{3,}\b", claim_lower)}
        source_concepts = {self._stem_token(w) for w in re.findall(r"\b[a-zA-Z]{3,}\b", combined_lower)}
        if "death_c" in claim_concepts and "alive_c" in source_concepts and entity_match:
            return (
                EvidenceType.CONTRADICTING,
                0.92,
                EvidenceRelevance.HIGH,
                "Action contradiction: Claim asserts death/fatality, whereas source reports survival/alive."
            )
        if "ban_c" in claim_concepts and any(
            re.search(p, combined_lower)
            for p in [r"\bin circulation\b", r"\blegal tender\b", r"\bremains valid\b", r"\bcontinues to be\b", r"\bno plan to stop\b"]
        ) and entity_match:
            return (
                EvidenceType.CONTRADICTING,
                0.92,
                EvidenceRelevance.HIGH,
                "Status contradiction: Claim asserts ban/withdrawal, whereas source confirms active status / legal tender."
            )

        explicit_refutation_patterns = [
            r"\bdenied\b", r"\bdenies\b", r"\brejected\b", r"\brejects\b",
            r"\brefuted\b", r"\bdebunked\b", r"\bdebunks\b", r"\bbusts\b", r"\bhoax\b",
            r"\bfake\b", r"\bfake news\b", r"\bfalse claim\b", r"\bno truth\b",
            r"\bno evidence\b", r"\bfalsely claimed\b", r"\bviral claim is false\b",
            r"\bunfounded\b", r"\bdoctored\b", r"\bmorphed\b", r"\bmanipulated\b",
            r"\bbogus\b", r"\bclarifies that no\b", r"\buntrue\b", r"\bfalse\b",
            r"\bdid not happen\b", r"\?\s*no[!.]?(?:\s|$)",
            r"\bfact[- ]check.*\b(?:false|fake|no|misleading|untrue)\b"
        ]
        source_has_explicit_refutation = any(
            re.search(pat, combined_lower) for pat in explicit_refutation_patterns
        )
        source_has_negation_anywhere = source_has_negation or source_has_explicit_refutation

        # Require either explicit refutation/debunking OR generic negation proximate to a claim predicate token
        if not claim_has_negation and source_has_negation_anywhere:
            if source_has_explicit_refutation and (entity_match or kw_matched_count >= 1):
                neg_match = [pat for pat in explicit_refutation_patterns if re.search(pat, combined_lower)]
                return (
                    EvidenceType.CONTRADICTING,
                    0.90,
                    EvidenceRelevance.HIGH,
                    f"Refutation detected: Source explicitly negates or refutes assertion ({neg_match[0]})."
                )
            elif kw_matched_count >= 2 or kw_ratio >= 0.35:
                # Verify that generic negation (e.g. 'not', 'no', 'never') applies to a claim keyword
                # within the same local window rather than an unrelated subordinate clause.
                source_words = re.findall(r"\b[a-zA-Z0-9]+\b", source_lower)
                claim_content_words = set(re.findall(r"\b[a-zA-Z]{4,}\b", claim_lower)) - {
                    "that", "with", "from", "were", "been", "have", "said", "also", "into",
                    "this", "about", "their", "will", "would", "could", "should", "after",
                    "before", "during", "under", "over", "between", "through", "news", "report"
                }
                neg_trigger_words = {"not", "no", "never", "halted", "dismissed", "disputed", "incorrect", "denial", "refused", "failed"}
                proximate_negation = False
                for idx_w, w in enumerate(source_words):
                    if w in neg_trigger_words:
                        window = source_words[max(0, idx_w - 3):min(len(source_words), idx_w + 5)]
                        if any(tok in claim_content_words or any(tok.startswith(cw[:4]) for cw in claim_content_words if len(cw) >= 4) for tok in window if tok not in neg_trigger_words):
                            proximate_negation = True
                            break

                if proximate_negation:
                    neg_match = [pat for pat in NEGATION_PATTERNS if re.search(pat, source_lower)]
                    return (
                        EvidenceType.CONTRADICTING,
                        0.88,
                        EvidenceRelevance.HIGH,
                        f"Negation contradiction: Source negates core claim predicate ({neg_match[0]})."
                    )

        # Weak predicates: e.g. "considered" vs "approved"
        source_has_weak_predicate = any(re.search(pat, source_lower) for pat in WEAK_CONTEXT_PREDICATES)
        if source_has_weak_predicate and not any(re.search(pat, claim_lower) for pat in WEAK_CONTEXT_PREDICATES):
            return (
                EvidenceType.CONTEXTUAL,
                0.80,
                EvidenceRelevance.MEDIUM,
                "Contextual overlap: Source indicates discussion, proposal, or review rather than a confirmed outcome."
            )

        # Check if the source passage is purely speculative, rumor-oriented, or a question
        is_speculative_or_question = (
            source_passage.strip().endswith("?")
            or any(re.search(pat, source_lower) for pat in [
                r"\bis it true\b",
                r"\bviral claim\b",
                r"\brumou?rs suggest\b",
                r"\bclaims circulating\b",
                r"\bunconfirmed reports\b",
                r"\bsocial media users claim\b"
            ])
        )
        if is_speculative_or_question and not source_has_negation:
            return (
                EvidenceType.CONTEXTUAL,
                0.75,
                EvidenceRelevance.MEDIUM,
                "Contextual overlap: Source references viral claims, questions, or rumors rather than confirmed facts."
            )

        # ==========================================
        # 4. Confirmation / Supporting
        # ==========================================
        # Numerical constraint: If claim has explicit numbers, source must corroborate at least one
        numerical_ok = True
        if claim_nums:
            if not source_nums:
                numerical_ok = False
            else:
                c_vals = {c["value"] for c in claim_nums}
                s_vals = {s["value"] for s in source_nums}
                numerical_ok = bool(c_vals.intersection(s_vals))

        # Temporal constraint: If claim has explicit year/date, source must corroborate if years are present
        full_temporal = extract_dates_and_years(full_source_text) if full_source_text else source_temporal
        pub_temporal = extract_dates_and_years(publish_date) if publish_date else []
        combined_source_years = [t["value"] for t in (full_temporal + pub_temporal) if t.get("type") == "year"]
        temporal_ok = True
        if claim_temporal and combined_source_years:
            claim_years = [t["value"] for t in claim_temporal if t.get("type") == "year"]
            if claim_years:
                temporal_ok = any(cy in combined_source_years for cy in claim_years)

        # Strict Supporting evidence standard: require BOTH entity match AND genuine predicate overlap
        predicate_aligned = kw_matched_count >= 1 and (kw_ratio >= 0.35 or kw_matched_count >= 2)
        if passage_score >= 0.35 and entity_match and numerical_ok and temporal_ok and predicate_aligned:
            if claim_nums and source_nums and numerical_ok:
                return (
                    EvidenceType.SUPPORTING,
                    0.92,
                    EvidenceRelevance.HIGH,
                    "Supporting evidence: Source corroborates the assertions, entities, and numerical parameters."
                )
            return (
                EvidenceType.SUPPORTING,
                0.88,
                EvidenceRelevance.HIGH,
                "Supporting evidence: Source contextually confirms the core entities and factual predicates."
            )

        # ==========================================
        # 5. Contextual or Insufficient
        # ==========================================
        if entity_match and (kw_matched_count >= 1 or passage_score >= 0.25):
            return (
                EvidenceType.CONTEXTUAL,
                0.75,
                EvidenceRelevance.MEDIUM,
                "Contextual information: Source addresses related background or entities without directly confirming or refuting the atomic claim."
            )

        return (
            EvidenceType.INSUFFICIENT,
            0.80,
            EvidenceRelevance.LOW,
            "Insufficient evidence: Source content does not provide conclusive relevant information regarding this claim."
        )
