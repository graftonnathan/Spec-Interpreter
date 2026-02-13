"""
Landmine Detector - Step 1 Enhancement: Controls Scope Filter Backstop

Detects "landmines" in specification text - vague, risky, or ambiguous language
that could cause problems regardless of classification score.

This acts as a global backstop that catches dangerous language even in sections
that would otherwise be DISCARDed by the classifier.
"""

import re
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
from enum import Enum

class LandmineSeverity(Enum):
    CRITICAL = "critical"    # Could cause major disputes or cost overruns
    HIGH = "high"            # Significant risk, needs clarification
    MEDIUM = "medium"        # Moderate concern, document and watch
    LOW = "low"              # Minor ambiguity, worth noting

class LandmineCategory(Enum):
    SCOPE_UNCERTAINTY = "scope_uncertainty"
    OPEN_ENDED = "open_ended"
    CONFLICTING = "conflicting"
    SUBJECTIVE = "subjective"
    MISSING_INFO = "missing_info"
    BURIED_CHANGE = "buried_change"
    UNBALANCED_RISK = "unbalanced_risk"

@dataclass
class Landmine:
    """A detected landmine in the specification"""
    category: LandmineCategory
    severity: LandmineSeverity
    pattern: str           # The pattern that matched
    text: str             # The full text containing the landmine
    explanation: str       # Why this is a landmine
    recommendation: str    # What to do about it
    section_number: Optional[str] = None
    section_title: Optional[str] = None
    page: Optional[int] = None
    
    def to_dict(self) -> Dict:
        return {
            'category': self.category.value,
            'severity': self.severity.value,
            'pattern': self.pattern,
            'text': self.text[:200] + "..." if len(self.text) > 200 else self.text,
            'explanation': self.explanation,
            'recommendation': self.recommendation,
            'section_number': self.section_number,
            'section_title': self.section_title,
            'page': self.page
        }


class LandmineDetector:
    """
    Detects specification landmines - dangerous language patterns.
    
    This detector is designed to catch language that:
    1. Creates open-ended obligations
    2. Shifts risk unfairly
    3. Is ambiguous or subjective
    4. Conflicts with standard practices
    5. Buried changes from standard specs
    """
    
    # Landmine pattern definitions
    LANDMINE_PATTERNS = [
        # === CRITICAL SEVERITY ===
        {
            'category': LandmineCategory.OPEN_ENDED,
            'severity': LandmineSeverity.CRITICAL,
            'patterns': [
                r'\bas\s+directed\b',
                r'\bto\s+the\s+satisfaction\s+of\s+(?:the\s+)?(?:engineer|architect|owner)',
                r'\bcontractor\s+shall\s+determine',
                r'\bto\s+be\s+decided',
                r'\bTBD\b',
                r'\bT\.B\.D\.\b',
                r'\bto\s+be\s+provided\s+(?:later|at\s+a\s+later\s+date)',
                r'\bsubject\s+to\s+(?:owner|engineer)',
            ],
            'explanation': 'Open-ended requirement that gives unlimited discretion to others',
            'recommendation': 'Request specific criteria or acceptance standards in writing'
        },
        {
            'category': LandmineCategory.UNBALANCED_RISK,
            'severity': LandmineSeverity.CRITICAL,
            'patterns': [
                r'\bwithout\s+additional\s+compensation',
                r'\bat\s+no\s+additional\s+cost',
                r'\bcontractor\s+shall\s+(?:bear|assume)\s+(?:all\s+)?risk',
                r'\bnotwithstanding\s+any\s+other\s+provision',
                r'\bcontractor\s+waives\s+(?:all\s+)?(?:claims|rights)',
            ],
            'explanation': 'Unilateral risk shift to contractor without compensation',
            'recommendation': 'Quantify risk and negotiate compensation or exclusion'
        },
        
        # === HIGH SEVERITY ===
        {
            'category': LandmineCategory.SCOPE_UNCERTAINTY,
            'severity': LandmineSeverity.HIGH,
            'patterns': [
                r'\bincluding\s+but\s+not\s+limited\s+to',
                r'\band\s+all\s+related\s+work',
                r'\band\s+other\s+items\s+as\s+required',
                r'\betc\.',
                r'\band\s+so\s+on',
                r'\bsimilar\s+items',
                r'\bancillary\s+(?:work|items|equipment)',
            ],
            'explanation': 'Vague scope language that could expand unexpectedly',
            'recommendation': 'Request exhaustive list or define clear boundaries'
        },
        {
            'category': LandmineCategory.SUBJECTIVE,
            'severity': LandmineSeverity.HIGH,
            'patterns': [
                r'\bas\s+approved\b',
                r'\bacceptable\s+(?:to|quality)',
                r'\bgood\s+(?:industry\s+)?practice',
                r'\bstandard\s+of\s+care',
                r'\bworkmanlike\s+manner',
                r'\bfirst\s+class',
                r'\bhigh\s+quality',
                r'\bproper\s+(?:installation|operation|manner)',
            ],
            'explanation': 'Subjective quality standard without objective criteria',
            'recommendation': 'Define specific standards, codes, or acceptance criteria'
        },
        {
            'category': LandmineCategory.MISSING_INFO,
            'severity': LandmineSeverity.HIGH,
            'patterns': [
                r'\bsee\s+(?:division|section)\s+(?:\?|XX|___|TBD)',
                r'\bcoordinate\s+with\s+(?:others|trades)\s+not\s+listed',
                r'\bdimensions\s+to\s+be\s+determined\s+(?:in\s+field|onsite)',
                r'\bfinal\s+details\s+to\s+be\s+provided',
            ],
            'explanation': 'Critical information missing or deferred',
            'recommendation': 'Request complete information before bid or price the risk'
        },
        
        # === MEDIUM SEVERITY ===
        {
            'category': LandmineCategory.CONFLICTING,
            'severity': LandmineSeverity.MEDIUM,
            'patterns': [
                r'\bin\s+the\s+event\s+of\s+conflict',
                r'\boverriding\s+priority',
                r'\bmore\s+stringent\s+(?:shall\s+)?apply',
                r'\btake\s+precedence',
            ],
            'explanation': 'Explicit conflict clause - indicates potential contradictions in spec',
            'recommendation': 'Review referenced documents for actual conflicts'
        },
        {
            'category': LandmineCategory.BURIED_CHANGE,
            'severity': LandmineSeverity.MEDIUM,
            'patterns': [
                r'\bnotwithstanding\s+(?:the\s+)?foregoing',
                r'\bdespite\s+(?:the\s+)?above',
                r'\bhowever\s*,\s*(?:contractor|seller)',
                r'\bexcept\s+that\s+(?:contractor|seller)',
            ],
            'explanation': 'Language that may override or contradict preceding requirements',
            'recommendation': 'Review full context to understand the exception scope'
        },
        {
            'category': LandmineCategory.SCOPE_UNCERTAINTY,
            'severity': LandmineSeverity.MEDIUM,
            'patterns': [
                r'\bfurnished\s+by\s+(?:others?|O\.F\.?|owner)',
                r'\bprovided\s+under\s+(?:division|section)\s+(?!16|26|13|25|1330|2600)',
                r'\bby\s+others\b',
                r'\bN\.I\.?C\.?\b',  # Not in Contract
                r'\bNIC\b',
            ],
            'explanation': 'Work provided by others - verify interface boundaries',
            'recommendation': 'Confirm scope boundaries with other trades in writing'
        },
        
        # === LOW SEVERITY ===
        {
            'category': LandmineCategory.OPEN_ENDED,
            'severity': LandmineSeverity.LOW,
            'patterns': [
                r'\bif\s+required',
                r'\bwhere\s+applicable',
                r'\bas\s+necessary',
                r'\bas\s+needed',
            ],
            'explanation': 'Conditional requirement without clear trigger criteria',
            'recommendation': 'Document assumptions and seek clarification'
        },
    ]
    
    # Controls-specific landmines (higher priority for controls contractor)
    CONTROLS_LANDMINES = [
        {
            'category': LandmineCategory.SCOPE_UNCERTAINTY,
            'severity': LandmineSeverity.CRITICAL,
            'patterns': [
                r'\bowner\s+(?:will\s+)?provide\s+(?:all\s+)?software',
                r'\bsoftware\s+licenses\s+(?:by\s+)?owner',
                r'\bexisting\s+(?:system|controller)\s+to\s+be\s+integrated',
                r'\binterface\s+with\s+existing\s+(?:without\s+documentation|undocumented)',
            ],
            'explanation': 'Critical controls dependency on undefined or external systems',
            'recommendation': 'Request full documentation of existing systems or exclude integration risk'
        },
        {
            'category': LandmineCategory.UNBALANCED_RISK,
            'severity': LandmineSeverity.HIGH,
            'patterns': [
                r'\bcomplete\s+operational\s+system',
                r'\btotal\s+responsibility\s+for\s+(?:performance|operation)',
                r'\bsingle\s+point\s+of\s+accountability',
                r'\bturnkey\s+(?:solution|system)',
            ],
            'explanation': 'Broad performance responsibility without scope control',
            'recommendation': 'Define exact performance criteria and exclude external factors'
        },
    ]
    
    def __init__(self, include_controls_specific: bool = True):
        self.include_controls_specific = include_controls_specific
        self.patterns = self.LANDMINE_PATTERNS.copy()
        
        if include_controls_specific:
            self.patterns.extend(self.CONTROLS_LANDMINES)
    
    def scan_text(self, text: str, section_number: Optional[str] = None,
                  section_title: Optional[str] = None, 
                  page: Optional[int] = None) -> List[Landmine]:
        """
        Scan text for landmine patterns.
        
        Args:
            text: The text to scan
            section_number: Optional section number for context
            section_title: Optional section title for context
            page: Optional page number for context
            
        Returns:
            List of detected Landmine objects
        """
        landmines = []
        text_lower = text.lower()
        
        for pattern_def in self.patterns:
            for pattern in pattern_def['patterns']:
                matches = list(re.finditer(pattern, text_lower, re.IGNORECASE))
                
                for match in matches:
                    # Get surrounding context
                    start = max(0, match.start() - 50)
                    end = min(len(text), match.end() + 50)
                    context = text[start:end]
                    
                    landmine = Landmine(
                        category=pattern_def['category'],
                        severity=pattern_def['severity'],
                        pattern=pattern,
                        text=context,
                        explanation=pattern_def['explanation'],
                        recommendation=pattern_def['recommendation'],
                        section_number=section_number,
                        section_title=section_title,
                        page=page
                    )
                    landmines.append(landmine)
        
        return landmines
    
    def scan_section(self, section: Dict) -> List[Landmine]:
        """Scan a section dict for landmines"""
        text = section.get('text', '') or section.get('text_content', '')
        return self.scan_text(
            text=text,
            section_number=section.get('section_number'),
            section_title=section.get('title'),
            page=section.get('page_start')
        )
    
    def scan_sections(self, sections: List[Dict]) -> Dict[int, List[Landmine]]:
        """
        Scan multiple sections for landmines.
        
        Returns:
            Dict mapping section_id to list of landmines
        """
        results = {}
        
        for section in sections:
            section_id = section.get('id')
            landmines = self.scan_section(section)
            if landmines:
                results[section_id] = landmines
        
        return results
    
    def get_landmine_summary(self, landmines: List[Landmine]) -> Dict:
        """Generate summary statistics for detected landmines"""
        summary = {
            'total': len(landmines),
            'by_severity': {
                'critical': 0,
                'high': 0,
                'medium': 0,
                'low': 0
            },
            'by_category': {},
            'hot_potatoes': []  # Critical items needing immediate escalation
        }
        
        for landmine in landmines:
            # Count by severity
            summary['by_severity'][landmine.severity.value] += 1
            
            # Count by category
            cat = landmine.category.value
            summary['by_category'][cat] = summary['by_category'].get(cat, 0) + 1
            
            # Identify hot potatoes
            if landmine.severity == LandmineSeverity.CRITICAL:
                summary['hot_potatoes'].append({
                    'category': landmine.category.value,
                    'text': landmine.text[:100] + "...",
                    'section': landmine.section_number or landmine.section_title
                })
        
        return summary
    
    def should_escalate(self, landmines: List[Landmine]) -> Tuple[bool, str]:
        """
        Determine if landmines warrant escalation.
        
        Returns:
            (should_escalate, reason)
        """
        critical_count = sum(1 for l in landmines if l.severity == LandmineSeverity.CRITICAL)
        high_count = sum(1 for l in landmines if l.severity == LandmineSeverity.HIGH)
        
        if critical_count >= 3:
            return True, f"{critical_count} critical landmines detected - major contract risk"
        
        if critical_count >= 1 and high_count >= 3:
            return True, f"{critical_count} critical + {high_count} high landmines - significant risk"
        
        if critical_count >= 1:
            return True, "Critical landmine detected - requires immediate attention"
        
        return False, ""


class AsyncLandmineDetector:
    """Async wrapper for landmine detection"""
    
    def __init__(self, include_controls_specific: bool = True):
        self.detector = LandmineDetector(include_controls_specific)
    
    async def scan_text(self, text: str, **kwargs) -> List[Landmine]:
        """Async wrapper for scan_text"""
        return self.detector.scan_text(text, **kwargs)
    
    async def scan_sections(self, sections: List[Dict]) -> Dict[int, List[Landmine]]:
        """Async wrapper for scan_sections"""
        return self.detector.scan_sections(sections)
    
    async def get_landmine_report(self, sections: List[Dict]) -> Dict:
        """Generate comprehensive landmine report for document"""
        all_landmines = []
        section_landmines = {}
        
        for section in sections:
            section_id = section.get('id')
            landmines = self.detector.scan_section(section)
            
            if landmines:
                section_landmines[section_id] = [l.to_dict() for l in landmines]
                all_landmines.extend(landmines)
        
        summary = self.detector.get_landmine_summary(all_landmines)
        should_escalate, escalation_reason = self.detector.should_escalate(all_landmines)
        
        return {
            'summary': summary,
            'section_landmines': section_landmines,
            'should_escalate': should_escalate,
            'escalation_reason': escalation_reason,
            'all_landmines': [l.to_dict() for l in all_landmines]
        }
