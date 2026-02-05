"""
Output Generator - Creates multi-view outputs from extracted facts

Generates purpose-built summaries:
- Executive overview
- Requirements checklist
- Interfaces matrix
- Limits & performance table
- Compliance reference
- Risks & ambiguities
"""

import json
import re
from typing import Dict, List, Optional
from datetime import datetime
from risk_analyzer import CrossProfileRiskAnalyzer, RiskType, RiskSeverity


class OutputGenerator:
    """Generates multi-view outputs from fact store"""
    
    def __init__(self, profile, ai_client=None):
        self.profile = profile
        self.ai_client = ai_client
    
    def generate_all_outputs(self, facts: List[Dict]) -> Dict[str, str]:
        """Generate all configured output views from facts"""
        outputs = {}
        
        output_types = self.profile.output_views or ['checklist']
        
        for view_type in output_types:
            if view_type == 'executive':
                outputs['executive'] = self._generate_executive_summary(facts)
            elif view_type == 'checklist':
                outputs['checklist'] = self._generate_checklist(facts)
            elif view_type == 'obligations_list':
                outputs['obligations_list'] = self._generate_obligations_list(facts)
            elif view_type == 'interface_matrix':
                outputs['interface_matrix'] = self._generate_interface_matrix(facts)
            elif view_type == 'dependency_list':
                outputs['dependency_list'] = self._generate_dependency_list(facts)
            elif view_type == 'submittals_list':
                outputs['submittals_list'] = self._generate_submittals_list(facts)
            elif view_type == 'testing_checklist':
                outputs['testing_checklist'] = self._generate_testing_checklist(facts)
            elif view_type == 'schedule_constraints':
                outputs['schedule_constraints'] = self._generate_schedule_constraints(facts)
            elif view_type == 'milestone_list':
                outputs['milestone_list'] = self._generate_milestone_list(facts)
            elif view_type == 'commercial_summary':
                outputs['commercial_summary'] = self._generate_commercial_summary(facts)
            elif view_type == 'risk_flags':
                outputs['risk_flags'] = self._generate_risk_flags(facts)
            elif view_type == 'ambiguities':
                outputs['ambiguities'] = self._generate_ambiguities(facts)
            elif view_type == 'external_constraints':
                outputs['external_constraints'] = self._generate_external_constraints(facts)
            elif view_type == 'scope_summary':
                outputs['scope_summary'] = self._generate_scope_summary(facts)
            elif view_type == 'relevance_map':
                outputs['relevance_map'] = self._generate_relevance_map(facts)
            elif view_type == 'interface_matrix_structured':
                outputs['interface_matrix_structured'] = json.dumps(self._generate_interface_matrix_structured(facts), indent=2)
            elif view_type == 'submittals_log':
                outputs['submittals_log'] = json.dumps(self._generate_submittals_log(facts), indent=2)
        
        return outputs
    
    def _generate_executive_summary(self, facts: List[Dict]) -> str:
        """Generate high-level executive summary with actual extracted requirements"""
        requirements = [f for f in facts if f.get('fact_type') == 'requirement']
        interfaces = [f for f in facts if f.get('fact_type') == 'interface']
        
        # Count by obligation level
        shall_count = sum(1 for f in requirements if f.get('obligation_level') in ['shall', 'must'])
        should_count = sum(1 for f in requirements if f.get('obligation_level') == 'should')
        
        # Count by responsibility
        include_count = sum(1 for f in requirements if f.get('responsibility') == 'include')
        shared_count = sum(1 for f in requirements if f.get('responsibility') == 'shared')
        external_count = sum(1 for f in requirements if f.get('responsibility') == 'external')
        
        lines = [
            "# Executive Summary",
            "",
            f"## Overview",
            f"- Total requirements extracted: {len(requirements)}",
            f"- Mandatory obligations (shall/must): {shall_count}",
            f"- Recommendations (should): {should_count}",
            f"- Interface points: {len(interfaces)}",
            "",
            f"## Responsibility Distribution",
            f"- Controls contractor scope: {include_count}",
            f"- Shared responsibilities: {shared_count}",
            f"- External dependencies: {external_count}",
            "",
            "## Key Topics",
        ]
        
        # List unique topics
        topics = set()
        for fact in requirements:
            if fact.get('topic'):
                topics.add(fact['topic'])
        
        if topics:
            for topic in sorted(topics)[:10]:  # Top 10 topics
                count = sum(1 for f in requirements if f.get('topic') == topic)
                lines.append(f"- {topic.capitalize()}: {count} requirements")
        
        # Add actual extracted requirements (top mandatory obligations)
        lines.append("")
        lines.append("## Key Requirements")
        lines.append("")
        
        mandatory_reqs = [f for f in requirements if f.get('obligation_level') in ['shall', 'must']]
        # Sort by confidence and take top 15
        mandatory_reqs.sort(key=lambda x: x.get('confidence', 0), reverse=True)
        
        for i, req in enumerate(mandatory_reqs[:15], 1):
            statement = req.get('statement', '')[:200]
            page = req.get('source_page', '?')
            obligation = req.get('obligation_level', 'shall').upper()
            lines.append(f"{i}. **[{obligation}]** {statement}...")
            lines.append(f"   📄 Page {page}")
            lines.append("")
        
        # Add interface points if any
        if interfaces:
            lines.append("## Interface Points")
            lines.append("")
            for i, iface in enumerate(interfaces[:10], 1):
                statement = iface.get('statement', '')[:150]
                page = iface.get('source_page', '?')
                party = iface.get('responsible_party', 'Other')
                lines.append(f"{i}. **{party}**: {statement}...")
                lines.append(f"   📄 Page {page}")
                lines.append("")
        
        return '\n'.join(lines)
    
    def _generate_checklist(self, facts: List[Dict]) -> str:
        """Generate requirements checklist with citations"""
        requirements = [f for f in facts if f.get('fact_type') == 'requirement']
        
        # Sort by obligation level (shall first)
        obligation_order = {'shall': 0, 'must': 0, 'will': 1, 'should': 2, 'may': 3}
        requirements.sort(key=lambda x: obligation_order.get(x.get('obligation_level'), 99))
        
        lines = ["# Requirements Checklist", ""]
        
        for i, req in enumerate(requirements, 1):
            obligation = req.get('obligation_level', 'unknown')
            statement = req.get('statement', '')[:150]
            page = req.get('source_page', '?')
            section = req.get('section_path', 'Unknown')
            
            # Checkbox format
            lines.append(f"{i}. [{obligation.upper()}] {statement}...")
            lines.append(f"   📄 p.{page} | {section}")
            
            # Add numbers/units if present
            numbers = req.get('numbers_units')
            if numbers:
                num_str = ', '.join([f"{n['value']} {n['unit']}" for n in numbers[:3]])
                lines.append(f"   📊 {num_str}")
            
            lines.append("")
        
        return '\n'.join(lines)
    
    def _generate_obligations_list(self, facts: List[Dict]) -> str:
        """Generate focused obligations list (shall/must only)"""
        obligations = [f for f in facts 
                      if f.get('fact_type') == 'requirement' 
                      and f.get('obligation_level') in ['shall', 'must']]
        
        lines = ["# Controls Contractor Obligations", "", "## Mandatory Requirements", ""]
        
        for i, obl in enumerate(obligations, 1):
            statement = obl.get('statement', '')
            page = obl.get('source_page', '?')
            section = obl.get('section_path', 'Unknown')
            
            lines.append(f"{i}. {statement}")
            lines.append(f"   📄 Page {page} | {section}")
            
            if obl.get('conditions'):
                lines.append(f"   ⚠️  Condition: {obl['conditions']}")
            
            lines.append("")
        
        return '\n'.join(lines)
    
    def _generate_interface_matrix(self, facts: List[Dict]) -> str:
        """Generate interface dependency matrix"""
        interfaces = [f for f in facts if f.get('fact_type') == 'interface']
        
        lines = ["# Interface Matrix", ""]
        lines.append("| Interface | Provider | Receiver | Description | Page |")
        lines.append("|-----------|----------|----------|-------------|------|")
        
        for iface in interfaces:
            party = iface.get('responsible_party', 'Other Trade')
            statement = iface.get('statement', '')[:60]
            page = iface.get('source_page', '?')
            
            lines.append(f"| {party} | {party} | Controls | {statement}... | {page} |")
        
        return '\n'.join(lines)
    
    def _generate_interface_matrix_structured(self, facts: List[Dict]) -> Dict:
        """Generate structured interface matrix data for further processing"""
        interfaces = [f for f in facts if f.get('fact_type') == 'interface']
        
        matrix_data = {
            'generated_at': datetime.utcnow().isoformat(),
            'total_interfaces': len(interfaces),
            'interfaces': [],
            'by_provider': {},
            'by_type': {}
        }
        
        for iface in interfaces:
            # Parse interface details
            statement = iface.get('statement', '')
            party = iface.get('responsible_party', 'Other Trade')
            
            # Determine interface type
            iface_type = 'General'
            type_keywords = {
                'power': ['power', 'voltage', 'feed', 'supply'],
                'grounding': ['ground', 'earth'],
                'communication': ['network', 'ethernet', 'communication', 'cable'],
                'conduit': ['conduit', 'raceway'],
                'mechanical': ['mount', 'support', 'bracket']
            }
            
            stmt_lower = statement.lower()
            for itype, keywords in type_keywords.items():
                if any(kw in stmt_lower for kw in keywords):
                    iface_type = itype.capitalize()
                    break
            
            entry = {
                'id': iface.get('id'),
                'interface_name': self._extract_interface_name(statement),
                'provider': party,
                'receiver': 'Controls Contractor',
                'interface_type': iface_type,
                'description': statement,
                'requirements': self._extract_requirements_from_interface(statement),
                'source_page': iface.get('source_page'),
                'source_section': iface.get('section_path'),
                'confidence': iface.get('confidence', 0.8)
            }
            
            matrix_data['interfaces'].append(entry)
            
            # Group by provider
            if party not in matrix_data['by_provider']:
                matrix_data['by_provider'][party] = []
            matrix_data['by_provider'][party].append(entry)
            
            # Group by type
            if iface_type not in matrix_data['by_type']:
                matrix_data['by_type'][iface_type] = []
            matrix_data['by_type'][iface_type].append(entry)
        
        return matrix_data
    
    def _extract_interface_name(self, statement: str) -> str:
        """Extract a short name for an interface from its statement"""
        # Look for patterns like "Power to Panel A" or "Conduit for Control System"
        patterns = [
            r'(?:provide|furnish|install)\s+(\w+\s+(?:to|for)\s+[^,.]+)',
            r'(\w+\s+feed\s+(?:to|for)\s+[^,.]+)',
            r'(\w+\s+interface\s+(?:with|to)\s+[^,.]+)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, statement, re.IGNORECASE)
            if match:
                return match.group(1).strip()[:50]
        
        # Fallback: first 10 words
        words = statement.split()[:10]
        return ' '.join(words) + ('...' if len(statement.split()) > 10 else '')
    
    def _extract_requirements_from_interface(self, statement: str) -> List[str]:
        """Extract technical requirements from interface statement"""
        requirements = []
        
        # Look for specifications
        spec_patterns = [
            r'(\d+\s*(?:V|VAC|VDC|A|AMPS?))',
            r'(\d+\s*(?:conduit|raceway|pipe))',
            r'(?:size|gauge)\s+(\w+)',
        ]
        
        for pattern in spec_patterns:
            matches = re.findall(pattern, statement, re.IGNORECASE)
            requirements.extend(matches)
        
        return requirements
    
    def _generate_dependency_list(self, facts: List[Dict]) -> str:
        """Generate dependency list"""
        dependencies = [f for f in facts 
                       if f.get('responsibility') in ['shared', 'external']]
        
        lines = ["# Dependencies & Hand-offs", ""]
        
        # Group by type
        shared = [f for f in dependencies if f.get('responsibility') == 'shared']
        external = [f for f in dependencies if f.get('responsibility') == 'external']
        
        if shared:
            lines.append("## Shared Responsibilities")
            lines.append("")
            for dep in shared:
                party = dep.get('responsible_party', 'Other Trade')
                lines.append(f"- **{party}**: {dep.get('statement', '')[:100]}... (p.{dep.get('source_page', '?')})")
            lines.append("")
        
        if external:
            lines.append("## Provided by Others")
            lines.append("")
            for dep in external:
                party = dep.get('responsible_party', 'Other Trade')
                lines.append(f"- **{party}**: {dep.get('statement', '')[:100]}... (p.{dep.get('source_page', '?')})")
        
        return '\n'.join(lines)
    
    def _generate_submittals_list(self, facts: List[Dict]) -> str:
        """Generate submittals and deliverables list"""
        submittals = [f for f in facts 
                     if f.get('fact_type') == 'requirement'
                     and any(kw in f.get('statement', '').lower() 
                            for kw in ['submit', 'submittal', 'shop drawing', 'manual'])]
        
        lines = ["# Submittals & Deliverables", ""]
        
        for i, sub in enumerate(submittals, 1):
            statement = sub.get('statement', '')
            page = sub.get('source_page', '?')
            section = sub.get('section_path', 'Unknown')
            
            lines.append(f"{i}. {statement}")
            lines.append(f"   📄 Page {page} | {section}")
            lines.append("")
        
        return '\n'.join(lines)
    
    def _generate_submittals_log(self, facts: List[Dict]) -> Dict:
        """Generate structured submittals log with tracking fields"""
        submittals = [f for f in facts 
                     if f.get('fact_type') == 'requirement'
                     and any(kw in f.get('statement', '').lower() 
                            for kw in ['submit', 'submittal', 'shop drawing', 'manual', 'as-built', 'O&M'])]
        
        log_data = {
            'generated_at': datetime.utcnow().isoformat(),
            'project_info': {
                'log_title': 'Controls Submittals Log',
                'total_items': len(submittals)
            },
            'submittals': [],
            'by_category': {},
            'by_timing': {
                'prior_to': [],
                'within_days': [],
                'no_later_than': [],
                'unclear': []
            }
        }
        
        for sub in submittals:
            statement = sub.get('statement', '')
            stmt_lower = statement.lower()
            
            # Determine submittal type
            sub_type = 'General'
            type_keywords = {
                'Shop Drawing': ['shop drawing', 'detail drawing', 'fabrication'],
                'O&M Manual': ['O&M', 'operation and maintenance', 'maintenance manual'],
                'As-Built': ['as-built', 'as built', 'record drawing'],
                'Technical Data': ['technical data', 'cut sheet', 'specification'],
                'Training Plan': ['training', 'instruction'],
                'Test Plan': ['test plan', 'commissioning plan'],
                'Calculation': ['calculation', 'sizing', 'load calculation']
            }
            
            for stype, keywords in type_keywords.items():
                if any(kw in stmt_lower for kw in keywords):
                    sub_type = stype
                    break
            
            # Extract timing
            timing = self._extract_submittal_timing(statement)
            
            entry = {
                'id': sub.get('id'),
                'submittal_type': sub_type,
                'description': statement,
                'spec_reference': sub.get('section_path', 'Unknown'),
                'page': sub.get('source_page'),
                'timing_requirement': timing['requirement'],
                'timing_category': timing['category'],
                'tracking_fields': {
                    'submittal_number': '',
                    'date_sent': '',
                    'reviewer': '',
                    'date_returned': '',
                    'status': 'Pending',  # Pending, Review, Approved, Revise, Resubmit
                    'comments': ''
                }
            }
            
            log_data['submittals'].append(entry)
            
            # Group by category
            if sub_type not in log_data['by_category']:
                log_data['by_category'][sub_type] = []
            log_data['by_category'][sub_type].append(entry)
            
            # Group by timing
            log_data['by_timing'][timing['category']].append(entry)
        
        return log_data
    
    def _extract_submittal_timing(self, statement: str) -> Dict:
        """Extract timing requirements from submittal statement"""
        stmt_lower = statement.lower()
        
        # Check for timing patterns
        if 'prior to' in stmt_lower:
            match = re.search(r'prior to\s+([^.]+)', stmt_lower, re.IGNORECASE)
            if match:
                return {'requirement': f"Prior to {match.group(1).strip()}", 'category': 'prior_to'}
        
        if 'no later than' in stmt_lower:
            match = re.search(r'no later than\s+([^.]+)', stmt_lower, re.IGNORECASE)
            if match:
                return {'requirement': f"No later than {match.group(1).strip()}", 'category': 'no_later_than'}
        
        if 'within' in stmt_lower:
            match = re.search(r'within\s+(\d+)\s*(days?|weeks?)', stmt_lower, re.IGNORECASE)
            if match:
                return {'requirement': f"Within {match.group(1)} {match.group(2)}", 'category': 'within_days'}
        
        return {'requirement': 'Timing not specified', 'category': 'unclear'}
    
    def _generate_testing_checklist(self, facts: List[Dict]) -> str:
        """Generate testing and commissioning checklist"""
        tests = [f for f in facts 
                if f.get('fact_type') == 'requirement'
                and any(kw in f.get('statement', '').lower()
                       for kw in ['test', 'commissioning', 'FAT', 'SAT', 'startup', 'witness'])]
        
        lines = ["# Testing & Commissioning Requirements", ""]
        
        # Group by test type
        categories = {
            'FAT': [],
            'SAT': [],
            'Loop Checks': [],
            'Performance Tests': [],
            'Other': []
        }
        
        for test in tests:
            stmt = test.get('statement', '').lower()
            if 'fat' in stmt or 'factory acceptance' in stmt:
                categories['FAT'].append(test)
            elif 'sat' in stmt or 'site acceptance' in stmt:
                categories['SAT'].append(test)
            elif 'loop' in stmt:
                categories['Loop Checks'].append(test)
            elif 'performance' in stmt:
                categories['Performance Tests'].append(test)
            else:
                categories['Other'].append(test)
        
        for category, items in categories.items():
            if items:
                lines.append(f"## {category}")
                lines.append("")
                for test in items:
                    lines.append(f"- {test.get('statement', '')[:120]}... (p.{test.get('source_page', '?')})")
                lines.append("")
        
        return '\n'.join(lines)
    
    def _generate_schedule_constraints(self, facts: List[Dict]) -> str:
        """Generate schedule constraints list"""
        constraints = [f for f in facts
                      if f.get('fact_type') == 'requirement'
                      and any(kw in f.get('statement', '').lower()
                             for kw in ['within', 'no later than', 'prior to', 'after', 'upon'])]
        
        lines = ["# Schedule Constraints", ""]
        
        for constraint in constraints:
            statement = constraint.get('statement', '')
            page = constraint.get('source_page', '?')
            section = constraint.get('section_path', 'Unknown')
            
            lines.append(f"- {statement}")
            lines.append(f"  📄 Page {page} | {section}")
            lines.append("")
        
        return '\n'.join(lines)
    
    def _generate_milestone_list(self, facts: List[Dict]) -> str:
        """Generate milestone list"""
        return self._generate_schedule_constraints(facts)  # Similar for now
    
    def _generate_commercial_summary(self, facts: List[Dict]) -> str:
        """Generate commercial terms summary"""
        commercial = [f for f in facts
                     if f.get('fact_type') == 'requirement'
                     and any(kw in f.get('statement', '').lower()
                            for kw in ['warranty', 'training', 'spare', 'liquidated damages', 'bond'])]
        
        lines = ["# Commercial Terms Summary", ""]
        
        # Group by topic
        topics = {}
        for fact in commercial:
            stmt = fact.get('statement', '').lower()
            topic = 'Other'
            if 'warranty' in stmt:
                topic = 'Warranty'
            elif 'training' in stmt:
                topic = 'Training'
            elif 'spare' in stmt:
                topic = 'Spare Parts'
            elif 'liquidated' in stmt:
                topic = 'Liquidated Damages'
            elif 'bond' in stmt:
                topic = 'Bonds'
            
            if topic not in topics:
                topics[topic] = []
            topics[topic].append(fact)
        
        for topic, items in topics.items():
            lines.append(f"## {topic}")
            lines.append("")
            for item in items:
                lines.append(f"- {item.get('statement', '')[:150]}...")
            lines.append("")
        
        return '\n'.join(lines)
    
    def _generate_risk_flags(self, facts: List[Dict]) -> str:
        """Generate risk flags and warnings"""
        risks = [f for f in facts
                if f.get('fact_type') == 'requirement'
                and any(kw in f.get('statement', '').lower()
                       for kw in ['as directed', 'as approved', 'contractor shall determine', 'TBD', 'to be decided'])]
        
        lines = ["# ⚠️ Risk Flags & Warnings", ""]
        lines.append("The following items contain ambiguous or risky language:")
        lines.append("")
        
        for i, risk in enumerate(risks, 1):
            statement = risk.get('statement', '')
            page = risk.get('source_page', '?')
            section = risk.get('section_path', 'Unknown')
            
            lines.append(f"{i}. **{statement}**")
            lines.append(f"   📄 Page {page} | {section}")
            lines.append("")
        
        return '\n'.join(lines)
    
    def _generate_ambiguities(self, facts: List[Dict]) -> str:
        """Generate ambiguities list"""
        return self._generate_risk_flags(facts)  # Similar for now
    
    def _generate_external_constraints(self, facts: List[Dict]) -> str:
        """Generate external constraints affecting controls"""
        external = [f for f in facts if f.get('responsibility') == 'external']
        
        lines = ["# External Constraints (Other Trades)", ""]
        lines.append("These items are provided by others but may impact controls:")
        lines.append("")
        
        # Group by providing party
        by_party = {}
        for fact in external:
            party = fact.get('responsible_party', 'Unknown')
            if party not in by_party:
                by_party[party] = []
            by_party[party].append(fact)
        
        for party, items in by_party.items():
            lines.append(f"## {party}")
            lines.append("")
            for item in items:
                lines.append(f"- {item.get('statement', '')[:120]}... (p.{item.get('source_page', '?')})")
            lines.append("")
        
        return '\n'.join(lines)
    
    def _generate_scope_summary(self, facts: List[Dict]) -> str:
        """Generate controls contractor scope relevance summary with actual extracted content"""
        lines = ["# Controls Contractor Scope Analysis", ""]
        
        total = len(facts)
        include = sum(1 for f in facts if f.get('responsibility') == 'include')
        shared = sum(1 for f in facts if f.get('responsibility') == 'shared')
        external = sum(1 for f in facts if f.get('responsibility') == 'external')
        
        # Categorize facts by controls-specific topics
        plc_facts = [f for f in facts if f.get('topic') == 'plc']
        scada_facts = [f for f in facts if f.get('topic') == 'scada']
        instrumentation_facts = [f for f in facts if f.get('topic') == 'instrumentation']
        process_control_facts = [f for f in facts if f.get('topic') == 'process_control']
        ot_network_facts = [f for f in facts if f.get('topic') == 'ot_network']
        automation_facts = [f for f in facts if f.get('topic') == 'automation']
        division_16_facts = [f for f in facts if f.get('topic') == 'division_16']
        division_13_facts = [f for f in facts if f.get('topic') == 'division_13']
        
        lines.append("## Scope Boundaries Summary")
        lines.append(f"```")
        bar_width = max(total//20, 1)
        lines.append(f"Controls Scope (Included):     {'█' * (include // bar_width)} {include}")
        lines.append(f"Shared Responsibilities:       {'█' * (shared // bar_width)} {shared}")
        lines.append(f"External (Other Trades):       {'█' * (external // bar_width)} {external}")
        lines.append(f"```")
        lines.append("")
        
        # Add scope breakdown by discipline
        lines.append("## Scope by Discipline")
        lines.append("")
        if plc_facts:
            lines.append(f"- **PLC / Control Logic:** {len(plc_facts)} requirements")
        if scada_facts:
            lines.append(f"- **SCADA / HMI:** {len(scada_facts)} requirements")
        if instrumentation_facts:
            lines.append(f"- **Instrumentation:** {len(instrumentation_facts)} requirements")
        if process_control_facts:
            lines.append(f"- **Process Control:** {len(process_control_facts)} requirements")
        if ot_network_facts:
            lines.append(f"- **OT / Industrial Networks:** {len(ot_network_facts)} requirements")
        if automation_facts:
            lines.append(f"- **Automation / Sequencing:** {len(automation_facts)} requirements")
        lines.append("")
        
        # Division 16 vs Division 13 boundaries
        if division_16_facts or division_13_facts:
            lines.append("## Division Boundaries (Scope Separation)")
            lines.append("")
            if division_16_facts:
                lines.append(f"### Division 16 (Electrical) - {len(division_16_facts)} items")
                for f in division_16_facts[:5]:
                    lines.append(f"- {f.get('statement', '')[:120]}... (p.{f.get('source_page', '?')})")
                lines.append("")
            if division_13_facts:
                lines.append(f"### Division 13/40 (Controls) - {len(division_13_facts)} items")
                for f in division_13_facts[:5]:
                    lines.append(f"- {f.get('statement', '')[:120]}... (p.{f.get('source_page', '?')})")
                lines.append("")
        
        # PLC/SCADA/OT Network specifications
        lines.append("## Controls System Specifications")
        lines.append("")
        
        if plc_facts:
            lines.append("### PLC / Programmable Controllers")
            lines.append("")
            for i, fact in enumerate(plc_facts[:8], 1):
                lines.append(f"{i}. {fact.get('statement', '')[:150]}... (p.{fact.get('source_page', '?')})")
            lines.append("")
        
        if scada_facts:
            lines.append("### SCADA / HMI Systems")
            lines.append("")
            for i, fact in enumerate(scada_facts[:8], 1):
                lines.append(f"{i}. {fact.get('statement', '')[:150]}... (p.{fact.get('source_page', '?')})")
            lines.append("")
        
        if ot_network_facts:
            lines.append("### OT / Industrial Network Infrastructure")
            lines.append("")
            for i, fact in enumerate(ot_network_facts[:8], 1):
                lines.append(f"{i}. {fact.get('statement', '')[:150]}... (p.{fact.get('source_page', '?')})")
            lines.append("")
        
        if instrumentation_facts:
            lines.append("### Instrumentation & Field Devices")
            lines.append("")
            for i, fact in enumerate(instrumentation_facts[:8], 1):
                lines.append(f"{i}. {fact.get('statement', '')[:150]}... (p.{fact.get('source_page', '?')})")
            lines.append("")
        
        # In-scope requirements (controls contractor)
        if include > 0:
            lines.append("## In-Scope Requirements (Controls Contractor Responsibility)")
            lines.append("")
            in_scope = [f for f in facts if f.get('responsibility') == 'include']
            in_scope.sort(key=lambda x: x.get('confidence', 0), reverse=True)
            
            for i, fact in enumerate(in_scope[:12], 1):
                statement = fact.get('statement', '')[:180]
                page = fact.get('source_page', '?')
                topic = fact.get('topic', '').upper() if fact.get('topic') else ''
                obligation = fact.get('obligation_level', '').upper()
                prefix = f"[{topic}] " if topic else ""
                if obligation:
                    lines.append(f"{i}. **{prefix}[{obligation}]** {statement}...")
                else:
                    lines.append(f"{i}. **{prefix}** {statement}...")
                lines.append(f"   📄 Page {page}")
                lines.append("")
        
        # Interface points with controls
        interface_facts = [f for f in facts if f.get('fact_type') == 'interface']
        if interface_facts:
            lines.append("## Interface Points with Controls Contractor")
            lines.append("")
            for i, fact in enumerate(interface_facts[:10], 1):
                statement = fact.get('statement', '')[:150]
                page = fact.get('source_page', '?')
                party = fact.get('responsible_party', 'Other Trade')
                lines.append(f"{i}. **{party}**: {statement}...")
                lines.append(f"   📄 Page {page}")
                lines.append("")
        
        # Shared responsibilities
        if shared > 0:
            lines.append("## Shared Responsibilities (Coordinate With)")
            lines.append("")
            shared_facts = [f for f in facts if f.get('responsibility') == 'shared']
            for i, fact in enumerate(shared_facts[:8], 1):
                statement = fact.get('statement', '')[:150]
                page = fact.get('source_page', '?')
                party = fact.get('responsible_party', 'Other Trade')
                lines.append(f"{i}. **{party}**: {statement}...")
                lines.append(f"   📄 Page {page}")
                lines.append("")
        
        # External dependencies (excluded from controls scope)
        if external > 0:
            lines.append("## Excluded from Controls Scope (Provided by Others)")
            lines.append("")
            external_facts = [f for f in facts if f.get('responsibility') == 'external']
            for i, fact in enumerate(external_facts[:8], 1):
                statement = fact.get('statement', '')[:150]
                page = fact.get('source_page', '?')
                party = fact.get('responsible_party', 'Other Trade')
                lines.append(f"{i}. **{party}**: {statement}...")
                lines.append(f"   📄 Page {page}")
                lines.append("")
        
        return '\n'.join(lines)
    
    def _generate_relevance_map(self, facts: List[Dict]) -> str:
        """Generate section-by-section relevance map"""
        lines = ["# Section Relevance Map", ""]
        lines.append("| Section | Decision | Score | Reason |")
        lines.append("|---------|----------|-------|--------|")
        
        # Group facts by section
        by_section = {}
        for fact in facts:
            section = fact.get('section_path', 'Unknown')
            if section not in by_section:
                by_section[section] = []
            by_section[section].append(fact)
        
        for section, items in by_section.items():
            # Use first item's classification if available
            first = items[0]
            decision = first.get('classification', {}).get('decision', 'yes')
            score = first.get('classification', {}).get('score', 0.5)
            reason = first.get('classification', {}).get('reason', 'N/A')[:40]
            
            icon = {'yes': '✅', 'partial': '⚠️', 'no': '❌'}.get(decision, '?')
            lines.append(f"| {section[:30]} | {icon} {decision} | {score:.2f} | {reason} |")
        
        return '\n'.join(lines)


class AsyncOutputGenerator:
    """Async wrapper for output generation"""
    
    def __init__(self, profile, ai_client):
        self.generator = OutputGenerator(profile, ai_client)
        self.profile = profile
    
    async def generate_outputs(self, facts: List[Dict]) -> Dict[str, str]:
        """Generate all configured outputs"""
        return self.generator.generate_all_outputs(facts)
    
    async def generate_single_output(self, facts: List[Dict], output_type: str) -> str:
        """Generate a specific output type"""
        outputs = self.generator.generate_all_outputs(facts)
        return outputs.get(output_type, f"Output type '{output_type}' not configured")
