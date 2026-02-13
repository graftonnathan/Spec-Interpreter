"""
Section Tree Normalizer - Step 0: Ingest & Normalize

Builds hierarchical section tree from PDF content:
- Extracts section numbers (1.1, 1.2.3, etc.)
- Builds parent-child relationships
- Distinguishes tables from prose
- Preserves page boundaries
"""

import re
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum

class ContentType(Enum):
    PROSE = "prose"
    TABLE = "table"
    FIGURE = "figure"
    LIST = "list"

@dataclass
class SectionNode:
    """A node in the hierarchical section tree"""
    id: int
    document_id: int
    level: int  # 1=H1, 2=H2, 3=H3, 4=H4
    section_number: Optional[str]  # "1.1", "1.2.3", etc.
    title: str
    content_type: ContentType = ContentType.PROSE
    
    # Location
    page_start: int = 0
    page_end: int = 0
    
    # Content
    text_content: str = ""
    tables: List[Dict] = field(default_factory=list)
    figures: List[Dict] = field(default_factory=list)
    
    # Hierarchy
    parent_id: Optional[int] = None
    children: List['SectionNode'] = field(default_factory=list)
    
    # Metadata
    has_landmines: bool = False
    landmine_flags: List[str] = field(default_factory=list)
    
    def get_full_path(self) -> str:
        """Get full section path like '1.2.3 Section Title'"""
        if self.section_number:
            return f"{self.section_number} {self.title}"
        return self.title
    
    def get_breadcrumbs(self) -> List[str]:
        """Get list of parent section titles for navigation"""
        breadcrumbs = []
        current = self
        while current.parent_id is not None:
            breadcrumbs.insert(0, current.title)
            # Note: parent lookup would need document context
        return breadcrumbs


class SectionTreeNormalizer:
    """Normalizes flat PDF extraction into hierarchical section tree"""
    
    # Patterns for section number extraction
    SECTION_PATTERNS = [
        # Standard decimal: 1.1, 1.2.3, 1.2.3.4
        r'^(\d+(?:\.\d+)+)\s+(.+)$',
        # Division/Section format: Division 16, Section 16050
        r'^(Division\s+\d+|Section\s+\d+)[:\s]+(.+)$',
        # Article/Paragraph format: Article 1, Paragraph 1.1
        r'^(Article\s+\d+|Paragraph\s+\d+(?:\.\d+)?)[:\s]+(.+)$',
        # Part format: Part 1, Part A
        r'^(Part\s+(?:\d+|[A-Z]))[:\s]+(.+)$',
    ]
    
    # Patterns for content type detection
    TABLE_INDICATORS = [
        r'\|\s*[-]+\s*\|',  # Markdown-style table separator
        r'^\s*\|\s*[^|]+\s*\|',  # Table row with pipes
        r'Table\s+\d+[.:]',  # "Table 1:" or "Table 1."
    ]
    
    FIGURE_INDICATORS = [
        r'Figure\s+\d+[.:]',
        r'Fig\.\s*\d+[.:]',
        r'\[Figure\s*\d+\]',
    ]
    
    LIST_INDICATORS = [
        r'^\s*[•\-\*]\s+',  # Bullet points
        r'^\s*\d+[.)]\s+',  # Numbered lists
        r'^\s*\([a-z\d]+\)\s+',  # (a), (1), etc.
    ]
    
    def __init__(self, document_id: int):
        self.document_id = document_id
        self.section_counter = 0
        self.nodes: Dict[int, SectionNode] = {}
        self.root_nodes: List[SectionNode] = []
    
    def normalize(self, chunks: List[Dict]) -> List[SectionNode]:
        """
        Convert flat chunks into hierarchical section tree.
        
        Args:
            chunks: List of chunk dicts with title, content, page_start, page_end
            
        Returns:
            List of root-level SectionNodes with children populated
        """
        # First pass: extract section numbers and create nodes
        for chunk in chunks:
            self._create_node_from_chunk(chunk)
        
        # Second pass: build parent-child relationships
        self._build_hierarchy()
        
        # Third pass: detect content types
        self._classify_content_types()
        
        return self.root_nodes
    
    def _create_node_from_chunk(self, chunk: Dict) -> SectionNode:
        """Create a SectionNode from a chunk, extracting section number"""
        self.section_counter += 1
        
        title = chunk.get('title', '') or chunk.get('section_title', '')
        content = chunk.get('content', chunk.get('text_content', ''))
        
        # Try to extract section number from title
        section_number, clean_title = self._extract_section_number(title)
        
        # Determine level from section number
        level = self._calculate_level(section_number) if section_number else 1
        
        node = SectionNode(
            id=self.section_counter,
            document_id=self.document_id,
            level=level,
            section_number=section_number,
            title=clean_title,
            page_start=chunk.get('page_start', 0),
            page_end=chunk.get('page_end', 0),
            text_content=content
        )
        
        self.nodes[node.id] = node
        return node
    
    def _extract_section_number(self, title: str) -> Tuple[Optional[str], str]:
        """
        Extract section number from title.
        Returns (section_number, clean_title) tuple.
        """
        if not title:
            return None, ""
        
        title = title.strip()
        
        for pattern in self.SECTION_PATTERNS:
            match = re.match(pattern, title, re.IGNORECASE)
            if match:
                section_number = match.group(1).strip()
                clean_title = match.group(2).strip()
                return section_number, clean_title
        
        # Try to extract leading numbers: "1 Introduction" -> "1", "Introduction"
        leading_num = re.match(r'^(\d+)\s+(.+)$', title)
        if leading_num:
            return leading_num.group(1), leading_num.group(2)
        
        return None, title
    
    def _calculate_level(self, section_number: str) -> int:
        """Calculate hierarchy level from section number"""
        if not section_number:
            return 1
        
        # Count dots in decimal format (1.1.2 = 3 levels)
        if re.match(r'^\d+(\.\d+)*$', section_number):
            return section_number.count('.') + 1
        
        # Division/Section format
        if section_number.lower().startswith('division'):
            return 1
        if section_number.lower().startswith('section'):
            return 2
        
        # Article/Paragraph
        if section_number.lower().startswith('article'):
            return 1
        if section_number.lower().startswith('paragraph'):
            return section_number.count('.') + 2
        
        # Part format
        if section_number.lower().startswith('part'):
            return 1
        
        return 1
    
    def _build_hierarchy(self):
        """Build parent-child relationships between nodes"""
        # Sort nodes by ID (preserves document order)
        sorted_nodes = sorted(self.nodes.values(), key=lambda n: n.id)
        
        # Track last node at each level
        last_at_level: Dict[int, SectionNode] = {}
        
        for node in sorted_nodes:
            # Find parent based on level
            if node.level == 1:
                # Root level
                self.root_nodes.append(node)
            else:
                # Find parent at level - 1
                parent_level = node.level - 1
                if parent_level in last_at_level:
                    parent = last_at_level[parent_level]
                    node.parent_id = parent.id
                    parent.children.append(node)
                else:
                    # No parent found, make it a root
                    self.root_nodes.append(node)
            
            # Update last at this level
            last_at_level[node.level] = node
            
            # Clear any higher levels (siblings can't be parents)
            for level in list(last_at_level.keys()):
                if level > node.level:
                    del last_at_level[level]
    
    def _classify_content_types(self):
        """Classify content type for each node"""
        for node in self.nodes.values():
            text = node.text_content
            
            # Check for tables
            for pattern in self.TABLE_INDICATORS:
                if re.search(pattern, text, re.MULTILINE | re.IGNORECASE):
                    node.content_type = ContentType.TABLE
                    break
            
            # Check for figures
            if node.content_type == ContentType.PROSE:
                for pattern in self.FIGURE_INDICATORS:
                    if re.search(pattern, text, re.IGNORECASE):
                        node.content_type = ContentType.FIGURE
                        break
            
            # Check for lists
            if node.content_type == ContentType.PROSE:
                list_lines = 0
                lines = text.split('\n')
                for pattern in self.LIST_INDICATORS:
                    list_lines += sum(1 for line in lines if re.match(pattern, line))
                
                # If more than 30% of lines are list items
                if lines and list_lines / len(lines) > 0.3:
                    node.content_type = ContentType.LIST
    
    def to_dict(self) -> List[Dict]:
        """Convert tree to list of dictionaries for serialization"""
        result = []
        
        def node_to_dict(node: SectionNode) -> Dict:
            return {
                'id': node.id,
                'document_id': node.document_id,
                'level': node.level,
                'section_number': node.section_number,
                'title': node.title,
                'content_type': node.content_type.value,
                'page_start': node.page_start,
                'page_end': node.page_end,
                'parent_id': node.parent_id,
                'has_landmines': node.has_landmines,
                'landmine_flags': node.landmine_flags,
                'text_content': node.text_content[:500] + "..." if len(node.text_content) > 500 else node.text_content,
                'children': [node_to_dict(child) for child in node.children]
            }
        
        for root in self.root_nodes:
            result.append(node_to_dict(root))
        
        return result
    
    def get_flat_list(self) -> List[SectionNode]:
        """Get flat list of all nodes in document order"""
        return sorted(self.nodes.values(), key=lambda n: n.id)
    
    def find_by_section_number(self, section_number: str) -> Optional[SectionNode]:
        """Find a node by its section number"""
        for node in self.nodes.values():
            if node.section_number == section_number:
                return node
        return None
    
    def get_siblings(self, node_id: int) -> List[SectionNode]:
        """Get all siblings of a node (including itself)"""
        node = self.nodes.get(node_id)
        if not node:
            return []
        
        if node.parent_id is None:
            return [n for n in self.root_nodes if n.level == node.level]
        
        parent = self.nodes.get(node.parent_id)
        if parent:
            return [child for child in parent.children if child.level == node.level]
        
        return []


class AsyncSectionTreeNormalizer:
    """Async wrapper for section tree normalization"""
    
    def __init__(self, document_id: int):
        self.normalizer = SectionTreeNormalizer(document_id)
    
    async def normalize(self, chunks: List[Dict]) -> List[SectionNode]:
        """Async wrapper for normalize"""
        return self.normalizer.normalize(chunks)
    
    async def to_document_sections(self, chunks: List[Dict]) -> List[Dict]:
        """
        Normalize and convert to DocumentSection-compatible format.
        Returns list of dicts ready for database insertion.
        """
        nodes = self.normalizer.normalize(chunks)
        
        sections = []
        def process_node(node: SectionNode, parent_db_id: Optional[int] = None):
            section_dict = {
                'document_id': node.document_id,
                'parent_id': parent_db_id,
                'level': node.level,
                'section_number': node.section_number,
                'title': node.title,
                'page_start': node.page_start,
                'page_end': node.page_end,
                'text_content': node.text_content,
                'has_tables': node.content_type == ContentType.TABLE,
                'has_figures': node.content_type == ContentType.FIGURE,
                'content_type': node.content_type.value,
                'landmine_flags': node.landmine_flags
            }
            sections.append(section_dict)
            
            # Process children
            for child in node.children:
                process_node(child, len(sections))  # Use index as parent ID
        
        for root in nodes:
            process_node(root)
        
        return sections
