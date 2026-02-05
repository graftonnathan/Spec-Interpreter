"""
Fact Extractor - Extracts structured facts from sections

Extracts:
- Requirements (shall/must/will statements)
- Definitions (term → definition)
- Interfaces (cross-trade dependencies)
- Constraints (numbers, units, limits)
- Test/acceptance criteria
"""

import re
import json
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
from datetime import datetime

@dataclass
class ExtractedFact:
    fact_type: str
    statement: str
    obligation_level: Optional[str] = None
    topic: Optional[str] = None
    discipline: Optional[str] = None
    responsibility: Optional[str] = None
    responsible_party: Optional[str] = None
    conditions: Optional[str] = None
    exceptions: Optional[str] = None
    numbers_units: Optional[List[Dict]] = None
    references: Optional[List[str]] = None
    source_page: Optional[int] = None
    section_path: Optional[str] = None
    quote_snippet: Optional[str] = None
    confidence: float = 0.8
    extraction_method: str = "rule_based"
    
    def to_dict(self) -> Dict:
        return asdict(self)


class FactExtractor:
    """Extracts structured facts from specification text - PROFILE-DRIVEN extraction"""
    
    # Condition/exception patterns (profile-agnostic)
    CONDITION_PATTERNS = [
        r'(?:if|when|where)\s+([^.]+)',
        r'(?:unless)\s+([^.]+)',
        r'(?:provided\s+that)\s+([^.]+)'
    ]
    
    EXCEPTION_PATTERNS = [
        r'(?:except|excluding)\s+([^.]+)',
        r'(?:not\s+applicable\s+to)\s+([^.]+)'
    ]
    
    # Unit patterns (profile-agnostic)
    UNIT_PATTERN = r'(\d+\.?\d*)\s*(V|VAC|VDC|A|AMPS?|W|WATTS?|Hz|kHz|MHz|OHMS?|Ω|DB|FEET|FT|INCHES?|IN|MM|CM|M|DEGREES?|°F|°C|PSI|GPM|GPH|GAL|L|KG|LB|HOURS?|HRS?|MINUTES?|MIN|SECONDS?|SEC)'
    
    # Reference patterns (profile-agnostic)
    REFERENCE_PATTERN = r'(?:per|according\s+to|see|refer\s+to)\s+([A-Z][^.]+)'
    SECTION_REF_PATTERN = r'(?:section|div)\s+([0-9.]+)'
    STANDARD_PATTERN = r'\b(IEC|IEEE|NEMA|UL|ANSI|ISO|ASTM|NEC|NFPA)\s*-?\s*[0-9]+[A-Z-]*'
    
    def __init__(self, profile, ai_client=None):
        self.profile = profile
        self.ai_client = ai_client
        
        # PROFILE-DRIVEN: Extract keywords from profile to drive extraction
        if profile:
            # Parse emphasize_keywords (comma-separated string or list)
            if isinstance(profile.emphasize_keywords, str):
                self.emphasize_keywords = [k.strip().lower() for k in profile.emphasize_keywords.split(',') if k.strip()]
            else:
                self.emphasize_keywords = [k.lower() for k in (profile.emphasize_keywords or [])]
            
            # Parse omit_keywords (comma-separated string or list)
            if isinstance(profile.omit_keywords, str):
                self.omit_keywords = [k.strip().lower() for k in profile.omit_keywords.split(',') if k.strip()]
            else:
                self.omit_keywords = [k.lower() for k in (profile.omit_keywords or [])]
            
            # Use profile's obligation weights for scoring
            self.obligation_weights = profile.obligation_weights or {}
            self.scope_signals = profile.scope_signals or {}
        else:
            self.emphasize_keywords = []
            self.omit_keywords = []
            self.obligation_weights = {}
            self.scope_signals = {}
    
    def extract_from_section(self, section: Dict) -> List[ExtractedFact]:
        """
        PROFILE-DRIVEN extraction from a section.
        Different profiles extract DIFFERENT facts from the same text.
        Returns list of ExtractedFact objects.
        """
        facts = []
        text = section.get('text', '')
        if not text:
            return facts
        
        # Split into sentences for processing
        sentences = self._split_into_sentences(text)
        
        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence or len(sentence) < 20:
                continue
            
            # PROFILE-DRIVEN: Extract requirements based on profile keywords
            if self.profile and self.profile.extract_requirements:
                req_facts = self._extract_requirements(sentence, section)
                # Already profile-driven, no additional boost needed
                facts.extend(req_facts)
            
            # PROFILE-DRIVEN: Extract definitions based on profile
            if self.profile and self.profile.extract_definitions:
                def_fact = self._extract_definition(sentence, section)
                if def_fact and self._matches_profile_keywords(def_fact.statement):
                    facts.append(def_fact)
            
            # PROFILE-DRIVEN: Extract interfaces based on profile
            if self.profile and self.profile.extract_interfaces:
                iface_facts = self._extract_interfaces(sentence, section)
                # Filter to only those matching profile keywords
                iface_facts = [f for f in iface_facts if self._matches_profile_keywords(f.statement)]
                facts.extend(iface_facts)
        
        # Remove duplicates
        facts = self._deduplicate_facts(facts)
        
        return facts
    
    def _matches_profile_keywords(self, text: str) -> bool:
        """Check if text matches profile emphasize keywords (and not omit keywords)"""
        if not self.profile:
            return True
        
        text_lower = text.lower()
        
        # Check omit keywords first
        for omit_kw in self.omit_keywords:
            if omit_kw in text_lower:
                return False
        
        # Check emphasize keywords
        for emph_kw in self.emphasize_keywords:
            if emph_kw in text_lower:
                return True
        
        # If no emphasize keywords defined, accept all (that pass omit check)
        return len(self.emphasize_keywords) == 0
    
    def _split_into_sentences(self, text: str) -> List[str]:
        """Split text into sentences, preserving some context"""
        # Simple sentence splitting
        sentences = re.split(r'(?<=[.!?])\s+(?=[A-Z])', text)
        return [s.strip() for s in sentences if s.strip()]
    
    def _extract_requirements(self, sentence: str, section: Dict) -> List[ExtractedFact]:
        """
        PROFILE-DRIVEN requirement extraction.
        
        Logic:
        1. Check if sentence contains ANY emphasize_keywords → if yes, extract
        2. Check if sentence contains omit_keywords → if yes, skip entirely
        3. Use profile's obligation_weights for scoring confidence
        4. Different profiles extract DIFFERENT things from the same text
        """
        facts = []
        sentence_lower = sentence.lower()
        
        # STEP 1: Check omit_keywords - skip if any match
        for omit_kw in self.omit_keywords:
            if omit_kw in sentence_lower:
                return facts  # Skip this sentence entirely
        
        # STEP 2: Check emphasize_keywords - must match at least one to extract
        matched_keywords = []
        for emph_kw in self.emphasize_keywords:
            if emph_kw in sentence_lower:
                matched_keywords.append(emph_kw)
        
        # If no emphasize keywords match, skip extraction for this profile
        if not matched_keywords:
            return facts
        
        # STEP 3: Detect obligation using profile's obligation_weights
        obligation, obligation_score = self._detect_obligation_profiled(sentence)
        
        # STEP 4: Determine responsibility
        responsibility, party = self._detect_responsibility(sentence)
        
        # STEP 5: Extract additional metadata
        numbers_units = self._extract_numbers_units(sentence)
        conditions = self._extract_conditions(sentence)
        exceptions = self._extract_exceptions(sentence)
        references = self._extract_references(sentence)
        
        # STEP 6: Determine topic from matched keywords
        topic = self._determine_topic_from_keywords(matched_keywords, sentence)
        
        # STEP 7: Calculate confidence based on profile signals ONLY
        # Use obligation_score from profile's obligation_weights (no hardcoded values)
        base_confidence = 0.7
        if obligation_score > 0:
            # Scale confidence based on obligation weight from profile
            base_confidence = min(0.95, 0.7 + (obligation_score * 0.25))
        
        # Boost confidence for each matched keyword
        confidence = min(0.95, base_confidence + (len(matched_keywords) * 0.05))
        
        fact = ExtractedFact(
            fact_type='requirement',
            statement=sentence,
            obligation_level=obligation,
            topic=topic,
            responsibility=responsibility,
            responsible_party=party,
            conditions=conditions,
            exceptions=exceptions,
            numbers_units=numbers_units if numbers_units else None,
            references=references if references else None,
            source_page=section.get('page_start'),
            section_path=section.get('title', ''),
            quote_snippet=sentence[:200] if len(sentence) > 200 else sentence,
            confidence=confidence,
            extraction_method='profile_driven'
        )
        
        facts.append(fact)
        return facts
    
    def _detect_obligation_profiled(self, text: str) -> tuple:
        """
        PROFILE-DRIVEN obligation detection using profile's obligation_weights ONLY.
        Returns (obligation_level, score) tuple.
        NO hardcoded defaults - everything comes from profile.
        """
        text_lower = text.lower()
        
        # Use profile's obligation_weights ONLY - no hardcoded fallbacks
        if self.obligation_weights:
            best_obligation = None
            best_score = 0.0
            
            for obligation, weight in self.obligation_weights.items():
                pattern = r'\b' + re.escape(obligation.lower()) + r'\b'
                if re.search(pattern, text_lower):
                    if weight > best_score:
                        best_score = weight
                        best_obligation = obligation.lower()
            
            return best_obligation, best_score
        
        # No profile weights = no obligation detection
        return None, 0.0
    
    def _determine_topic_from_keywords(self, matched_keywords: List[str], sentence: str) -> Optional[str]:
        """Determine topic based on matched profile keywords"""
        if not matched_keywords:
            return None
        
        # Use the first (most specific) matched keyword as topic
        # Map common keyword patterns to topic names
        # NO hardcoded obligation keywords - topics come from emphasize_keywords only
        keyword_to_topic = {
            'control': 'controls',
            'plc': 'plc',
            'scada': 'scada',
            'hmi': 'hmi',
            'instrumentation': 'instrumentation',
            'instrument': 'instrumentation',
            'automation': 'automation',
            'interface': 'interface',
            'coordinate': 'coordination',
            'fat': 'testing',
            'sat': 'testing',
            'test': 'testing',
            'commissioning': 'commissioning',
            'witness': 'testing',
            'acceptance': 'testing',
            'submit': 'submittals',
            'submittal': 'submittals',
            'warranty': 'commercial',
            'training': 'commercial',
            'schedule': 'scheduling',
            'milestone': 'scheduling',
        }
        
        sentence_lower = sentence.lower()
        
        # Check for specific topic signals in sentence
        for keyword in matched_keywords:
            kw_lower = keyword.lower()
            # Direct mapping
            if kw_lower in keyword_to_topic:
                return keyword_to_topic[kw_lower]
            # Check if keyword contains topic hint
            for key, topic in keyword_to_topic.items():
                if key in kw_lower:
                    return topic
        
        # Fallback: return first keyword as topic
        return matched_keywords[0].replace(' ', '_')
    
    def _detect_responsibility(self, text: str) -> tuple:
        """Detect who is responsible for this requirement"""
        text_lower = text.lower()
        
        # Include patterns
        include_patterns = [
            'controls contractor', 'instrumentation contractor', 'contractor shall',
            'contractor shall provide', 'contractor shall install'
        ]
        for pattern in include_patterns:
            if pattern in text_lower:
                return 'include', self._extract_party(text)
        
        # Shared patterns
        shared_patterns = ['coordinate with', 'interface with', 'in conjunction with']
        for pattern in shared_patterns:
            if pattern in text_lower:
                return 'shared', self._extract_party(text)
        
        # External patterns
        external_patterns = ['by others', 'provided by', 'furnished by', 'by electrical contractor']
        for pattern in external_patterns:
            if pattern in text_lower:
                return 'external', self._extract_party(text)
        
        return 'unknown', None
    
    def _extract_party(self, text: str) -> Optional[str]:
        """Extract the responsible party from text"""
        # Look for patterns like "The Controls Contractor shall..."
        patterns = [
            r'The\s+([A-Z][a-zA-Z\s]+?Contractor)',
            r'([A-Z][a-zA-Z\s]+?Contractor)\s+shall',
            r'(Owner|Engineer|Architect)\s+shall'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return match.group(1).strip()
        
        return None
    
    def _extract_numbers_units(self, text: str) -> List[Dict]:
        """Extract numbers with units from text"""
        results = []
        
        matches = re.findall(self.UNIT_PATTERN, text, re.IGNORECASE)
        for match in matches:
            value, unit = match
            # Get context (text around the match)
            pattern = re.escape(value) + r'\s*' + re.escape(unit)
            match_obj = re.search(pattern, text, re.IGNORECASE)
            if match_obj:
                start = max(0, match_obj.start() - 30)
                end = min(len(text), match_obj.end() + 30)
                context = text[start:end]
            else:
                context = ""
            
            results.append({
                'value': float(value) if '.' in value else int(value),
                'unit': unit,
                'context': context.strip()
            })
        
        return results
    
    def _extract_conditions(self, text: str) -> Optional[str]:
        """Extract conditional clauses"""
        for pattern in self.CONDITION_PATTERNS:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1).strip()
        return None
    
    def _extract_exceptions(self, text: str) -> Optional[str]:
        """Extract exception clauses"""
        for pattern in self.EXCEPTION_PATTERNS:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1).strip()
        return None
    
    def _extract_references(self, text: str) -> List[str]:
        """Extract references to standards, sections, etc."""
        references = []
        
        # Standards
        standards = re.findall(self.STANDARD_PATTERN, text)
        references.extend(standards)
        
        # Section references
        section_refs = re.findall(self.SECTION_REF_PATTERN, text, re.IGNORECASE)
        for ref in section_refs:
            references.append(f"Section {ref}")
        
        # General references
        refs = re.findall(self.REFERENCE_PATTERN, text, re.IGNORECASE)
        references.extend(refs)
        
        return list(set(references))  # Deduplicate
    
    def _extract_definition(self, sentence: str, section: Dict) -> Optional[ExtractedFact]:
        """Extract definition (term → definition)"""
        # Pattern: "Term" means ... or Term: ...
        patterns = [
            r'"([^"]+)"\s+means?\s+([^.]+)',
            r'\b([A-Z][A-Z\s]+[A-Z])\b\s*:\s*([^.]+)',
            r'\b([A-Z][a-zA-Z]+)\s+shall\s+mean\s+([^.]+)'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, sentence)
            if match:
                term = match.group(1).strip()
                definition = match.group(2).strip()
                
                return ExtractedFact(
                    fact_type='definition',
                    statement=f"{term}: {definition}",
                    topic=term,
                    source_page=section.get('page_start'),
                    section_path=section.get('title', ''),
                    quote_snippet=sentence[:200],
                    confidence=0.8,
                    extraction_method='definition_pass'
                )
        
        return None
    
    def _extract_interfaces(self, sentence: str, section: Dict) -> List[ExtractedFact]:
        """
        PROFILE-DRIVEN interface extraction.
        Only extracts interfaces matching profile keywords.
        """
        facts = []
        sentence_lower = sentence.lower()
        
        # Check omit keywords first
        for omit_kw in self.omit_keywords:
            if omit_kw in sentence_lower:
                return facts
        
        # Interface patterns
        interface_patterns = [
            (r'coordinate\s+with\s+([^,.]+)', 'coordination'),
            (r'interface\s+with\s+([^,.]+)', 'interface'),
            (r'provided\s+by\s+([^,.]+)', 'external'),
            (r'furnished\s+by\s+([^,.]+)', 'external'),
            (r'by\s+others', 'external'),
        ]
        
        for pattern, iface_type in interface_patterns:
            match = re.search(pattern, sentence, re.IGNORECASE)
            if match:
                # PROFILE-DRIVEN: Only extract if matches profile keywords
                if not self._matches_profile_keywords(sentence):
                    continue
                
                other_party = match.group(1).strip() if match.groups() else "Others"
                
                # Calculate confidence based on profile signals
                confidence = 0.75
                for signal, weight in self.scope_signals.items():
                    if signal.lower() in sentence_lower:
                        confidence = min(0.95, confidence + (weight * 0.05))
                
                fact = ExtractedFact(
                    fact_type='interface',
                    statement=sentence,
                    topic='interface',
                    responsibility='shared' if iface_type == 'coordination' else 'external',
                    responsible_party=other_party,
                    source_page=section.get('page_start'),
                    section_path=section.get('title', ''),
                    quote_snippet=sentence[:200],
                    confidence=confidence,
                    extraction_method='profile_driven_interface'
                )
                facts.append(fact)
                break  # Only extract once per sentence
        
        return facts
    
    def _determine_topic(self, text: str) -> Optional[str]:
        """Determine the topic of a requirement"""
        # Simple keyword-based topic detection
        # Order matters: more specific topics first to avoid generic matches
        topics = {
            # Controls-specific topics (checked first for specificity)
            'plc': ['PLC', 'programmable logic controller', 'ladder logic', 'control logic', 'RTU', 'PAC'],
            'scada': ['SCADA', 'HMI', 'human machine interface', 'supervisory control', 'control system'],
            'instrumentation': ['instrumentation', 'instrument', 'transmitter', 'sensor', 'detector', 'analyzer', 'meter', 'gauge'],
            'process_control': ['process control', 'control loop', 'PID', 'setpoint', 'control valve', 'DCS', 'distributed control'],
            'ot_network': ['OT network', 'industrial network', 'control network', 'fieldbus', 'Modbus', 'Profibus', 'Ethernet/IP', 'DeviceNet', 'Foundation Fieldbus'],
            'automation': ['automation', 'automated', 'batch control', 'sequence control', 'interlock', 'logic'],
            'division_13': ['Division 13', 'Division 40', 'process control', 'instrumentation contractor'],
            'division_16': ['Division 16', 'Division 26', 'electrical contractor', 'power supply'],
            # General topics (checked after specific controls topics)
            'power': ['power', 'voltage', 'current', 'supply', 'VAC', 'VDC'],
            'grounding': ['ground', 'grounding', 'earth'],
            'network': ['ethernet', 'communication', 'protocol'],  # 'network' removed to avoid conflict with ot_network
            'panel': ['panel', 'enclosure', 'cabinet'],
            'testing': ['test', 'testing', 'commissioning', 'FAT', 'SAT'],
            'wiring': ['wire', 'cable', 'conductor', 'terminal'],
            'safety': ['safety', 'protection', 'hazard', 'PPE'],
        }
        
        text_lower = text.lower()
        scores = {}
        
        for topic, keywords in topics.items():
            score = sum(1 for kw in keywords if kw.lower() in text_lower)
            if score > 0:
                scores[topic] = score
        
        if scores:
            return max(scores, key=scores.get)
        
        return None
    
    def _deduplicate_facts(self, facts: List[ExtractedFact]) -> List[ExtractedFact]:
        """Remove duplicate or near-duplicate facts"""
        seen = set()
        unique = []
        
        for fact in facts:
            # Simple dedup based on statement similarity
            key = fact.statement.lower()[:100]
            if key not in seen:
                seen.add(key)
                unique.append(fact)
        
        return unique
    
    def _apply_profile_keyword_boost(self, fact: ExtractedFact) -> ExtractedFact:
        """
        Apply additional confidence boost based on profile scope signals.
        Note: Primary extraction is now profile-driven in _extract_requirements.
        This method provides additional fine-tuning.
        """
        if not self.profile:
            return fact
        
        text_lower = fact.statement.lower()
        
        # Check scope_signals from profile for additional confidence boost
        for signal, weight in self.scope_signals.items():
            if signal.lower() in text_lower:
                # Boost confidence for scope-relevant content
                fact.confidence = min(1.0, fact.confidence + (weight * 0.05))
        
        # Check emphasize_keywords for additional boost
        for keyword in self.emphasize_keywords:
            if keyword in text_lower:
                fact.confidence = min(1.0, fact.confidence + 0.02)
                # Enhance topic if not already set
                if not fact.topic:
                    fact.topic = keyword.replace(' ', '_')
        
        return fact


class AsyncFactExtractor:
    """Async wrapper for fact extraction"""
    
    def __init__(self, profile, ai_client):
        self.extractor = FactExtractor(profile, ai_client)
        self.profile = profile
    
    async def extract_from_sections(self, sections: List[Dict]) -> List[Dict]:
        """
        Extract facts from multiple sections.
        Returns facts ready for database storage.
        """
        all_facts = []
        
        for section in sections:
            facts = self.extractor.extract_from_section(section)
            all_facts.extend([f.to_dict() for f in facts])
        
        return all_facts
    
    async def extract_from_tables(self, tables: List[Dict]) -> List[Dict]:
        """
        Extract facts from structured tables.
        Tables often contain critical compliance data.
        """
        facts = []
        
        for table in tables:
            # Convert table rows to fact statements
            table_facts = self._table_to_facts(table)
            facts.extend(table_facts)
        
        return facts
    
    def _table_to_facts(self, table: Dict) -> List[Dict]:
        """Convert a table to fact records"""
        facts = []
        headers = table.get('headers', [])
        rows = table.get('rows', [])
        
        for row in rows:
            # Create a statement from the row
            statements = []
            for i, (header, value) in enumerate(zip(headers, row.values() if isinstance(row, dict) else row)):
                if value:
                    statements.append(f"{header}: {value}")
            
            if statements:
                fact = {
                    'fact_type': 'table_entry',
                    'statement': "; ".join(statements),
                    'source_page': table.get('page_number'),
                    'section_path': table.get('caption', 'Table'),
                    'quote_snippet': "; ".join(statements)[:200],
                    'confidence': 0.9,  # High confidence for structured tables
                    'extraction_method': 'table_extraction',
                    'numbers_units': self._extract_numbers_from_row(row)
                }
                facts.append(fact)
        
        return facts
    
    def _extract_numbers_from_row(self, row) -> List[Dict]:
        """Extract numbers with context from table row"""
        results = []
        
        items = row.values() if isinstance(row, dict) else row
        
        for item in items:
            if isinstance(item, str):
                matches = re.findall(FactExtractor.UNIT_PATTERN, item, re.IGNORECASE)
                for match in matches:
                    value, unit = match
                    results.append({
                        'value': float(value) if '.' in value else int(value),
                        'unit': unit,
                        'context': item.strip()
                    })
        
        return results if results else None
