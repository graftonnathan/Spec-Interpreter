"""
Section Classifier - Determines YES/PARTIAL/NO relevance for each section

Uses profile setpoints to score sections based on:
- Discipline match
- Section title bias
- Responsibility language
- Obligation signals

Includes landmine detector backstop for critical risk detection.
"""

import re
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass
from datetime import datetime
import json

from landmine_detector import LandmineDetector, LandmineSeverity

@dataclass
class ClassificationResult:
    decision: str  # "yes", "partial", "no"
    score: float
    reason: str
    signals: Dict[str, float]
    landmines: List[Dict]  # Detected landmines in this section

class SectionClassifier:
    def __init__(self, profile, ai_client=None, enable_landmine_detection: bool = True):
        self.profile = profile
        self.ai_client = ai_client
        self.landmine_detector = LandmineDetector() if enable_landmine_detection else None
        
    def classify_section(self, section: Dict, document_context: str = "") -> ClassificationResult:
        """
        Classify a single section based on profile setpoints.
        Returns YES, PARTIAL, or NO with score and reasoning.
        Includes landmine detection regardless of classification score.
        """
        signals = {}
        
        # 1. Check discipline match
        discipline_score = self._score_discipline_match(section)
        signals['discipline_match'] = discipline_score
        
        # 2. Score section title
        title_score = self._score_section_title(section.get('title', ''))
        signals['section_title'] = title_score
        
        # 3. Score responsibility language
        resp_score = self._score_responsibility(section.get('text', ''))
        signals['responsibility'] = resp_score
        
        # 4. Score obligation signals
        obligation_score = self._score_obligations(section.get('text', ''))
        signals['obligations'] = obligation_score
        
        # 5. Score scope language
        scope_score = self._score_scope_language(section.get('text', ''))
        signals['scope_language'] = scope_score
        
        # 6. Score numbers/units presence
        numbers_score = self._score_numbers_units(section.get('text', ''))
        signals['numbers_units'] = numbers_score
        
        # Calculate weighted total score
        total_score = self._calculate_weighted_score(signals)
        
        # Apply thresholds to make decision
        decision, reason = self._apply_thresholds(total_score, signals)
        
        # 7. LANDMINE DETECTION (Backstop - runs regardless of score)
        landmines = []
        if self.landmine_detector:
            detected = self.landmine_detector.scan_section(section)
            landmines = [lm.to_dict() for lm in detected]
            
            # If critical landmines found, escalate decision
            critical_count = sum(1 for lm in detected if lm.severity == LandmineSeverity.CRITICAL)
            if critical_count > 0 and decision == 'no':
                # Even low-relevance sections with critical landmines become PARTIAL
                decision = 'partial'
                reason = f"Landmine escalation: {critical_count} critical risk(s) detected - {reason}"
        
        return ClassificationResult(
            decision=decision,
            score=total_score,
            reason=reason,
            signals=signals,
            landmines=landmines
        )
    
    def _score_discipline_match(self, section: Dict) -> float:
        """Score based on discipline keywords in text and title"""
        include_disciplines = self.profile.include_disciplines or []
        exclude_disciplines = self.profile.exclude_disciplines or []
        
        if not include_disciplines and not exclude_disciplines:
            return 0.5  # Neutral if no discipline filters
        
        text_to_check = (section.get('title', '') + ' ' + section.get('text', '')).lower()
        
        score = 0.5  # Start neutral
        
        # Boost for include disciplines
        for discipline in include_disciplines:
            if discipline.lower() in text_to_check:
                score += 0.2
        
        # Penalty for exclude disciplines
        for discipline in exclude_disciplines:
            if discipline.lower() in text_to_check:
                score -= 0.3
        
        return max(0.0, min(1.0, score))
    
    def _score_section_title(self, title: str) -> float:
        """Score based on section title patterns"""
        positive_patterns = self.profile.positive_section_patterns or []
        negative_patterns = self.profile.negative_section_patterns or []
        
        if not positive_patterns and not negative_patterns:
            return 0.5
        
        title_lower = title.lower()
        score = 0.5
        
        # Boost for positive patterns
        for pattern in positive_patterns:
            if pattern.lower() in title_lower:
                score += 0.25
        
        # Penalty for negative patterns
        for pattern in negative_patterns:
            if pattern.lower() in title_lower:
                score -= 0.35
        
        return max(0.0, min(1.0, score))
    
    def _score_responsibility(self, text: str) -> float:
        """Score based on responsibility language"""
        weights = self.profile.responsibility_weights or {}
        if not weights:
            return 0.5
        
        text_lower = text.lower()
        score = 0.0
        
        # Controls contractor / include
        include_patterns = ['controls contractor', 'instrumentation contractor', 'contractor shall', 'shall provide']
        for pattern in include_patterns:
            if pattern in text_lower:
                score += weights.get('include', 1.0) * 0.3
        
        # Shared
        shared_patterns = ['coordinate with', 'interface with', 'in conjunction with']
        for pattern in shared_patterns:
            if pattern in text_lower:
                score += weights.get('shared', 0.7) * 0.2
        
        # External (other trades)
        external_patterns = ['by others', 'provided by', 'furnished by', 'electrical contractor', 'mechanical contractor']
        for pattern in external_patterns:
            if pattern in text_lower:
                score += weights.get('external', 0.4) * 0.15
        
        return min(1.0, score) if score > 0 else 0.3
    
    def _score_obligations(self, text: str) -> float:
        """Score based on obligation language presence"""
        obligation_weights = self.profile.obligation_weights or {}
        if not obligation_weights:
            return 0.5
        
        text_lower = text.lower()
        score = 0.0
        
        for token, weight in obligation_weights.items():
            # Look for the token as a whole word
            pattern = r'\b' + re.escape(token.lower()) + r'\b'
            matches = len(re.findall(pattern, text_lower))
            if matches > 0:
                score += weight * min(matches * 0.1, 0.3)  # Cap at 0.3 per token type
        
        return min(1.0, score + 0.2)  # Minimum 0.2 if any obligation language
    
    def _score_scope_language(self, text: str) -> float:
        """Score based on scope-specific language"""
        scope_signals = self.profile.scope_signals or {}
        if not scope_signals:
            return 0.5
        
        text_lower = text.lower()
        score = 0.5
        
        for signal, weight in scope_signals.items():
            if signal.lower() in text_lower:
                score += weight * 0.15
        
        return max(0.0, min(1.0, score))
    
    def _score_numbers_units(self, text: str) -> float:
        """Score based on presence of numbers and units"""
        if not self.profile.numbers_units_enabled:
            return 0.5
        
        # Pattern for numbers followed by units
        unit_pattern = r'\b\d+\.?\d*\s*(V|VAC|VDC|A|AMPS|W|WATTS|Hz|OHMS|DB|FEET|FT|INCHES|IN|MM|CM|M|DEGREES?|°F|°C|PSI|GPM|GPH)\b'
        
        matches = len(re.findall(unit_pattern, text, re.IGNORECASE))
        
        weight = self.profile.numbers_units_weight or 0.5
        score = min(matches * 0.05, 0.4) * weight + 0.3
        
        return min(1.0, score)
    
    def _calculate_weighted_score(self, signals: Dict[str, float]) -> float:
        """Calculate weighted total score from all signals"""
        # Weights for different signal types
        weights = {
            'discipline_match': 0.20,
            'section_title': 0.25,
            'responsibility': 0.20,
            'obligations': 0.15,
            'scope_language': 0.15,
            'numbers_units': 0.05
        }
        
        total = 0.0
        for signal, value in signals.items():
            total += value * weights.get(signal, 0.1)
        
        return total
    
    def _apply_thresholds(self, score: float, signals: Dict) -> Tuple[str, str]:
        """Apply profile thresholds to determine decision"""
        keep_threshold = self.profile.threshold_keep or 0.65
        partial_threshold = self.profile.threshold_partial or 0.40
        discard_threshold = self.profile.threshold_discard or 0.25
        
        if score >= keep_threshold:
            reason = self._generate_keep_reason(signals)
            return "yes", reason
        elif score >= partial_threshold:
            reason = self._generate_partial_reason(signals)
            return "partial", reason
        else:
            reason = self._generate_discard_reason(signals)
            return "no", reason
    
    def _generate_keep_reason(self, signals: Dict) -> str:
        """Generate explanation for KEEP decision"""
        reasons = []
        if signals.get('discipline_match', 0) > 0.7:
            reasons.append("discipline match")
        if signals.get('section_title', 0) > 0.7:
            reasons.append("relevant section title")
        if signals.get('responsibility', 0) > 0.7:
            reasons.append("controls responsibility")
        if signals.get('obligations', 0) > 0.6:
            reasons.append("obligation language")
        if signals.get('scope_language', 0) > 0.7:
            reasons.append("scope signals")
        
        return "High relevance: " + ", ".join(reasons) if reasons else "High composite score"
    
    def _generate_partial_reason(self, signals: Dict) -> str:
        """Generate explanation for PARTIAL decision"""
        reasons = []
        if 0.4 < signals.get('discipline_match', 0) < 0.7:
            reasons.append("possible discipline relevance")
        if signals.get('responsibility', 0.4) < 0.7:
            reasons.append("shared/external responsibility")
        if signals.get('scope_language', 0.4) > 0.5:
            reasons.append("some scope signals")
        
        return "Partial relevance: " + ", ".join(reasons) if reasons else "Mixed signals"
    
    def _generate_discard_reason(self, signals: Dict) -> str:
        """Generate explanation for DISCARD decision"""
        reasons = []
        if signals.get('discipline_match', 0) < 0.3:
            reasons.append("no discipline match")
        if signals.get('section_title', 0) < 0.3:
            reasons.append("excluded section type")
        if signals.get('responsibility', 0) < 0.3:
            reasons.append("no controls responsibility")
        
        return "Low relevance: " + ", ".join(reasons) if reasons else "Low composite score"


class AsyncSectionClassifier:
    """Async wrapper for section classification with batching support"""
    
    def __init__(self, profile, ai_client):
        self.classifier = SectionClassifier(profile, ai_client)
        self.profile = profile
    
    async def classify_document(self, sections: List[Dict]) -> List[Dict]:
        """
        Classify all sections in a document.
        Returns sections with classification results added.
        Includes landmine detection for all sections.
        """
        results = []
        all_landmines = []
        
        for section in sections:
            result = self.classifier.classify_section(section)
            
            section['classification'] = {
                'decision': result.decision,
                'score': result.score,
                'reason': result.reason,
                'signals': result.signals,
                'landmines': result.landmines
            }
            
            # Track all landmines for document-level report
            if result.landmines:
                all_landmines.extend(result.landmines)
            
            results.append(section)
        
        # Add document-level landmine summary
        self._document_landmines = all_landmines
        
        return results
    
    def get_document_landmine_report(self) -> Dict:
        """Get landmine report for the entire document"""
        if not hasattr(self, '_document_landmines'):
            return {'total': 0, 'by_severity': {}, 'landmines': []}
        
        landmines = self._document_landmines
        
        # Group by severity
        by_severity = {'critical': 0, 'high': 0, 'medium': 0, 'low': 0}
        for lm in landmines:
            severity = lm.get('severity', 'low')
            by_severity[severity] = by_severity.get(severity, 0) + 1
        
        return {
            'total': len(landmines),
            'by_severity': by_severity,
            'landmines': landmines,
            'escalation_required': by_severity['critical'] > 0
        }
    
    async def get_relevant_sections(self, sections: List[Dict], include_partial: bool = True) -> List[Dict]:
        """Filter to only relevant sections (YES or PARTIAL)"""
        relevant = []
        
        for section in sections:
            decision = section.get('classification', {}).get('decision', 'no')
            if decision == 'yes' or (include_partial and decision == 'partial'):
                relevant.append(section)
        
        return relevant
