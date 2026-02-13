"""
Cross-Profile Risk Analyzer - Step 9: Risk Detector

Performs cross-profile analysis to detect:
1. Conflicts between different profile extractions
2. Missing interface definitions
3. Scope gaps
4. Scheduling vs obligation mismatches
5. Generates master risk register
"""

import re
from typing import List, Dict, Optional, Set, Tuple
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime

class RiskType(Enum):
    CONFLICT = "conflict"                    # Direct contradiction
    GAP = "gap"                             # Missing information
    MISMATCH = "mismatch"                   # Inconsistent requirements
    MISSING_INTERFACE = "missing_interface" # Interface point undefined
    SCHEDULE_RISK = "schedule_risk"         # Timeline vs obligation conflict
    SCOPE_OVERLAP = "scope_overlap"         # Duplicate/conflicting scope claims
    COMMERCIAL_RISK = "commercial_risk"     # Cost/liability exposure

class RiskSeverity(Enum):
    CRITICAL = "critical"    # Bid stopper
    HIGH = "high"            # Major concern
    MEDIUM = "medium"        # Moderate risk
    LOW = "low"              # Minor concern

@dataclass
class RiskItem:
    """A detected cross-profile risk"""
    risk_type: RiskType
    severity: RiskSeverity
    title: str
    description: str
    affected_profiles: List[str]  # Which profiles this affects
    source_facts: List[int]       # IDs of source facts
    mitigation: str               # Recommended mitigation
    section_references: List[str] = field(default_factory=list)
    page_references: List[int] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.utcnow)
    
    def to_dict(self) -> Dict:
        return {
            'risk_type': self.risk_type.value,
            'severity': self.severity.value,
            'title': self.title,
            'description': self.description,
            'affected_profiles': self.affected_profiles,
            'source_facts': self.source_facts,
            'mitigation': self.mitigation,
            'section_references': self.section_references,
            'page_references': self.page_references,
            'created_at': self.created_at.isoformat()
        }


class CrossProfileRiskAnalyzer:
    """
    Analyzes extracted facts across all profiles to detect conflicts and risks.
    
    This is Step 9 of the architecture - it takes the outputs from Steps 2-8
    and performs cross-cutting analysis to find issues that individual profiles
    would miss.
    """
    
    def __init__(self):
        self.risks: List[RiskItem] = []
    
    def analyze(self, facts_by_profile: Dict[str, List[Dict]]) -> List[RiskItem]:
        """
        Perform cross-profile risk analysis.
        
        Args:
            facts_by_profile: Dict mapping profile name to list of extracted facts
            
        Returns:
            List of RiskItem objects
        """
        self.risks = []
        
        # Run all analysis passes
        self._detect_obligation_schedule_conflicts(facts_by_profile)
        self._detect_missing_interfaces(facts_by_profile)
        self._detect_scope_conflicts(facts_by_profile)
        self._detect_testing_completeness(facts_by_profile)
        self._detect_submittals_schedule_mismatch(facts_by_profile)
        self._detect_warranty_training_conflicts(facts_by_profile)
        self._detect_commercial_obligation_gaps(facts_by_profile)
        
        return self.risks
    
    def _detect_obligation_schedule_conflicts(self, facts_by_profile: Dict[str, List[Dict]]):
        """Detect conflicts between obligations and scheduling constraints"""
        obligations = facts_by_profile.get('obligations', [])
        scheduling = facts_by_profile.get('scheduling', [])
        
        # Find obligations with time constraints that may be unrealistic
        for obl in obligations:
            statement = obl.get('statement', '').lower()
            
            # Check for obligations requiring action "immediately" or "prior to"
            if any(kw in statement for kw in ['immediately', 'prior to', 'before commencement']):
                # Look for matching schedule constraints
                has_schedule_detail = False
                for sched in scheduling:
                    sched_text = sched.get('statement', '').lower()
                    # Check if this schedule relates to the same topic
                    if self._topics_match(obl, sched):
                        has_schedule_detail = True
                        break
                
                if not has_schedule_detail:
                    self.risks.append(RiskItem(
                        risk_type=RiskType.SCHEDULE_RISK,
                        severity=RiskSeverity.HIGH,
                        title="Time-Critical Obligation Without Schedule Detail",
                        description=f"Obligation requires timing-critical action but no detailed schedule: {obl.get('statement', '')[:100]}...",
                        affected_profiles=['obligations', 'scheduling'],
                        source_facts=[obl.get('id')],
                        mitigation="Request specific schedule constraints and sequencing requirements",
                        section_references=[obl.get('section_path', 'Unknown')],
                        page_references=[obl.get('source_page')] if obl.get('source_page') else []
                    ))
    
    def _detect_missing_interfaces(self, facts_by_profile: Dict[str, List[Dict]]):
        """Detect interface points that lack definition"""
        interfaces = facts_by_profile.get('interfaces', [])
        obligations = facts_by_profile.get('obligations', [])
        
        # Find obligations that reference other trades without interface definition
        for obl in obligations:
            statement = obl.get('statement', '').lower()
            
            # Check for references to other divisions/trades
            division_refs = re.findall(r'division\s+(\d+)', statement, re.IGNORECASE)
            trade_refs = self._extract_trade_references(statement)
            
            if division_refs or trade_refs:
                # Check if there's a corresponding interface definition
                has_interface_def = False
                for iface in interfaces:
                    iface_text = iface.get('statement', '').lower()
                    # Check if interface relates to the same parties
                    if any(d in iface_text for d in division_refs):
                        has_interface_def = True
                        break
                    if any(t.lower() in iface_text for t in trade_refs):
                        has_interface_def = True
                        break
                
                if not has_interface_def:
                    parties = trade_refs or [f"Division {d}" for d in division_refs]
                    self.risks.append(RiskItem(
                        risk_type=RiskType.MISSING_INTERFACE,
                        severity=RiskSeverity.HIGH,
                        title=f"Missing Interface Definition for {', '.join(parties)}",
                        description=f"Obligation references {', '.join(parties)} but no interface point is defined: {obl.get('statement', '')[:100]}...",
                        affected_profiles=['obligations', 'interfaces'],
                        source_facts=[obl.get('id')],
                        mitigation="Request interface coordination meeting and documented hand-off points",
                        section_references=[obl.get('section_path', 'Unknown')],
                        page_references=[obl.get('source_page')] if obl.get('source_page') else []
                    ))
    
    def _detect_scope_conflicts(self, facts_by_profile: Dict[str, List[Dict]]):
        """Detect conflicting scope claims between profiles"""
        scope = facts_by_profile.get('scope', [])
        external = facts_by_profile.get('external', [])
        
        # Find items claimed as both in-scope and external
        scope_items = {}
        for s in scope:
            topic = s.get('topic', '')
            if topic:
                if topic not in scope_items:
                    scope_items[topic] = []
                scope_items[topic].append(s)
        
        for ext in external:
            topic = ext.get('topic', '')
            if topic and topic in scope_items:
                self.risks.append(RiskItem(
                    risk_type=RiskType.SCOPE_OVERLAP,
                    severity=RiskSeverity.CRITICAL,
                    title=f"Conflicting Scope Claim: {topic}",
                    description=f"Topic '{topic}' appears as both in-scope and external: External: {ext.get('statement', '')[:80]}...",
                    affected_profiles=['scope', 'external'],
                    source_facts=[ext.get('id')],
                    mitigation="Clarify scope boundaries in writing before proceeding",
                    section_references=[ext.get('section_path', 'Unknown')],
                    page_references=[ext.get('source_page')] if ext.get('source_page') else []
                ))
    
    def _detect_testing_completeness(self, facts_by_profile: Dict[str, List[Dict]]):
        """Detect gaps between testing requirements and obligations"""
        testing = facts_by_profile.get('testing', [])
        obligations = facts_by_profile.get('obligations', [])
        
        # Find testing requirements without corresponding obligations
        test_types = ['FAT', 'SAT', 'loop check', 'commissioning', 'performance test']
        
        for test_type in test_types:
            test_facts = [t for t in testing if test_type.lower() in t.get('statement', '').lower()]
            
            if test_facts:
                # Check if there's a corresponding obligation to perform this test
                obl_facts = [o for o in obligations if test_type.lower() in o.get('statement', '').lower()]
                
                if not obl_facts:
                    self.risks.append(RiskItem(
                        risk_type=RiskType.GAP,
                        severity=RiskSeverity.MEDIUM,
                        title=f"Testing Requirement Without Clear Obligation: {test_type.upper()}",
                        description=f"{test_type.upper()} is referenced in testing profile but no clear obligation to perform it",
                        affected_profiles=['testing', 'obligations'],
                        source_facts=[t.get('id') for t in test_facts[:3]],
                        mitigation="Clarify who is responsible for performing and witnessing the test",
                        section_references=[t.get('section_path', 'Unknown') for t in test_facts[:1]],
                        page_references=[]
                    ))
    
    def _detect_submittals_schedule_mismatch(self, facts_by_profile: Dict[str, List[Dict]]):
        """Detect submittals without schedule constraints"""
        submittals = facts_by_profile.get('submittals', [])
        scheduling = facts_by_profile.get('scheduling', [])
        
        for sub in submittals:
            statement = sub.get('statement', '').lower()
            
            # Check for submittal without timing
            if not any(kw in statement for kw in ['within', 'days', 'prior to', 'no later than']):
                # Look for schedule constraint
                has_schedule = False
                sub_topic = sub.get('topic', '')
                
                for sched in scheduling:
                    if 'submit' in sched.get('statement', '').lower():
                        has_schedule = True
                        break
                
                if not has_schedule:
                    self.risks.append(RiskItem(
                        risk_type=RiskType.MISMATCH,
                        severity=RiskSeverity.MEDIUM,
                        title="Submittal Without Schedule Constraint",
                        description=f"Submittal required but no timing specified: {sub.get('statement', '')[:100]}...",
                        affected_profiles=['submittals', 'scheduling'],
                        source_facts=[sub.get('id')],
                        mitigation="Request submittal schedule with review periods",
                        section_references=[sub.get('section_path', 'Unknown')],
                        page_references=[sub.get('source_page')] if sub.get('source_page') else []
                    ))
    
    def _detect_warranty_training_conflicts(self, facts_by_profile: Dict[str, List[Dict]]):
        """Detect conflicts in warranty and training requirements"""
        commercial = facts_by_profile.get('commercial', [])
        obligations = facts_by_profile.get('obligations', [])
        
        # Check for warranty periods that may conflict with training completion
        warranty_facts = [c for c in commercial if 'warranty' in c.get('statement', '').lower()]
        training_facts = [o for o in obligations if 'training' in o.get('statement', '').lower()]
        
        if warranty_facts and training_facts:
            # Check if warranty starts before training is complete
            for w in warranty_facts:
                w_text = w.get('statement', '').lower()
                if 'commence' in w_text or 'start' in w_text:
                    # Look for warranty start trigger
                    if 'substantial completion' in w_text or 'final acceptance' in w_text:
                        # This is OK - warranty starts after acceptance
                        pass
                    else:
                        self.risks.append(RiskItem(
                            risk_type=RiskType.MISMATCH,
                            severity=RiskSeverity.MEDIUM,
                            title="Warranty Period vs Training Completion Unclear",
                            description=f"Warranty timing may conflict with training requirements. Warranty: {w.get('statement', '')[:80]}...",
                            affected_profiles=['commercial', 'obligations'],
                            source_facts=[w.get('id')],
                            mitigation="Clarify warranty start date relative to training completion",
                            section_references=[w.get('section_path', 'Unknown')],
                            page_references=[w.get('source_page')] if w.get('source_page') else []
                        ))
    
    def _detect_commercial_obligation_gaps(self, facts_by_profile: Dict[str, List[Dict]]):
        """Detect commercial terms that create obligations without clarity"""
        commercial = facts_by_profile.get('commercial', [])
        obligations = facts_by_profile.get('obligations', [])
        
        # Check for liquidated damages with unclear triggers
        ld_facts = [c for c in commercial if 'liquidated damages' in c.get('statement', '').lower()]
        
        for ld in ld_facts:
            ld_text = ld.get('statement', '').lower()
            
            # Check if trigger is defined
            if 'per day' in ld_text or 'daily' in ld_text:
                # Look for corresponding obligation to meet schedule
                has_schedule_obligation = any(
                    'schedule' in o.get('statement', '').lower() or
                    'milestone' in o.get('statement', '').lower()
                    for o in obligations
                )
                
                if not has_schedule_obligation:
                    self.risks.append(RiskItem(
                        risk_type=RiskType.COMMERCIAL_RISK,
                        severity=RiskSeverity.HIGH,
                        title="Liquidated Damages Without Clear Schedule Obligation",
                        description=f"Liquidated damages clause exists but schedule obligations are unclear: {ld.get('statement', '')[:100]}...",
                        affected_profiles=['commercial', 'obligations', 'scheduling'],
                        source_facts=[ld.get('id')],
                        mitigation="Request definitive schedule with milestone dates and float allocation",
                        section_references=[ld.get('section_path', 'Unknown')],
                        page_references=[ld.get('source_page')] if ld.get('source_page') else []
                    ))
    
    def _topics_match(self, fact1: Dict, fact2: Dict) -> bool:
        """Check if two facts relate to the same topic"""
        topic1 = fact1.get('topic', '').lower()
        topic2 = fact2.get('topic', '').lower()
        
        if topic1 and topic2:
            return topic1 == topic2
        
        # Fallback: check statement similarity
        text1 = fact1.get('statement', '').lower()
        text2 = fact2.get('statement', '').lower()
        
        # Check for shared keywords
        keywords = ['submit', 'test', 'install', 'deliver', 'complete']
        for kw in keywords:
            if kw in text1 and kw in text2:
                return True
        
        return False
    
    def _extract_trade_references(self, text: str) -> List[str]:
        """Extract references to other trades from text"""
        trades = []
        trade_patterns = [
            r'electrical\s+contractor',
            r'mechanical\s+contractor',
            r'plumbing\s+contractor',
            r'general\s+contractor',
            r'civil\s+contractor',
        ]
        
        for pattern in trade_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            trades.extend(matches)
        
        return trades
    
    def generate_risk_register(self, facts_by_profile: Dict[str, List[Dict]]) -> Dict:
        """Generate comprehensive risk register"""
        risks = self.analyze(facts_by_profile)
        
        # Group by severity
        by_severity = {
            'critical': [],
            'high': [],
            'medium': [],
            'low': []
        }
        
        for risk in risks:
            by_severity[risk.severity.value].append(risk.to_dict())
        
        # Group by type
        by_type = {}
        for risk in risks:
            risk_type = risk.risk_type.value
            if risk_type not in by_type:
                by_type[risk_type] = []
            by_type[risk_type].append(risk.to_dict())
        
        # Calculate metrics
        total_risks = len(risks)
        critical_count = len(by_severity['critical'])
        high_count = len(by_severity['high'])
        
        risk_score = (critical_count * 10) + (high_count * 5) + len(by_severity['medium'])
        
        risk_level = 'LOW'
        if critical_count >= 3 or risk_score >= 50:
            risk_level = 'CRITICAL'
        elif critical_count >= 1 or risk_score >= 25:
            risk_level = 'HIGH'
        elif risk_score >= 10:
            risk_level = 'MEDIUM'
        
        return {
            'risk_level': risk_level,
            'risk_score': risk_score,
            'total_risks': total_risks,
            'by_severity': by_severity,
            'by_type': by_type,
            'all_risks': [r.to_dict() for r in risks],
            'critical_action_required': critical_count > 0,
            'generated_at': datetime.utcnow().isoformat()
        }


class AsyncCrossProfileRiskAnalyzer:
    """Async wrapper for cross-profile risk analysis"""
    
    def __init__(self):
        self.analyzer = CrossProfileRiskAnalyzer()
    
    async def analyze(self, facts_by_profile: Dict[str, List[Dict]]) -> List[RiskItem]:
        """Async wrapper for analyze"""
        return self.analyzer.analyze(facts_by_profile)
    
    async def generate_risk_register(self, facts_by_profile: Dict[str, List[Dict]]) -> Dict:
        """Async wrapper for generate_risk_register"""
        return self.analyzer.generate_risk_register(facts_by_profile)
