#!/usr/bin/env python3
"""
Test script for profile-driven extraction.
Verifies that different profiles extract DIFFERENT facts from the same text.
"""

import sys
sys.path.insert(0, '/home/molten/.openclaw/workspace/spec-interpreter/backend')

from extractor import FactExtractor, ExtractedFact

class MockProfile:
    """Mock profile for testing"""
    def __init__(self, name, emphasize_keywords, omit_keywords="", obligation_weights=None, scope_signals=None):
        self.name = name
        self.emphasize_keywords = emphasize_keywords
        self.omit_keywords = omit_keywords
        self.obligation_weights = obligation_weights or {"shall": 1.0, "must": 1.0, "will": 0.8}
        self.scope_signals = scope_signals or {}
        self.extract_requirements = True
        self.extract_definitions = False
        self.extract_interfaces = True

def test_profile_driven_extraction():
    # Sample text with multiple types of requirements
    test_text = """
    The Controls Contractor shall provide all PLC programming for the SCADA system.
    The Electrical Contractor shall furnish power to the control panels per Division 16.
    The Contractor shall coordinate with the Mechanical Contractor for HVAC interfaces.
    All work shall be completed prior to the FAT and SAT testing.
    The concrete pad shall be installed by the General Contractor.
    """
    
    section = {
        'text': test_text,
        'title': 'Test Section',
        'page_start': 1
    }
    
    print("=" * 70)
    print("PROFILE-DRIVEN EXTRACTION TEST")
    print("=" * 70)
    print(f"\nTest Text:\n{test_text}\n")
    
    # Test 1: Controls Scope Profile
    print("-" * 70)
    print("TEST 1: Controls Scope Profile")
    print("Emphasize keywords: control, PLC, SCADA, instrumentation")
    print("-" * 70)
    
    controls_profile = MockProfile(
        name="Controls Scope",
        emphasize_keywords="control, PLC, SCADA, instrumentation, automation",
        omit_keywords="concrete, masonry, structural"
    )
    
    extractor1 = FactExtractor(controls_profile)
    facts1 = extractor1.extract_from_section(section)
    
    print(f"Extracted {len(facts1)} facts:")
    for fact in facts1:
        print(f"  - [{fact.topic}] {fact.statement[:80]}...")
        print(f"    Confidence: {fact.confidence:.2f}, Method: {fact.extraction_method}")
    
    # Test 2: Interfaces Profile
    print("\n" + "-" * 70)
    print("TEST 2: Interfaces Profile")
    print("Emphasize keywords: coordinate, interface, provided by, Division 16")
    print("-" * 70)
    
    interfaces_profile = MockProfile(
        name="Interfaces",
        emphasize_keywords="coordinate, interface, provided by, furnished by, Division 16",
        scope_signals={"coordinate with": 1.0, "provided by": 0.8}
    )
    
    extractor2 = FactExtractor(interfaces_profile)
    facts2 = extractor2.extract_from_section(section)
    
    print(f"Extracted {len(facts2)} facts:")
    for fact in facts2:
        print(f"  - [{fact.topic}] {fact.statement[:80]}...")
        print(f"    Confidence: {fact.confidence:.2f}, Method: {fact.extraction_method}")
    
    # Test 3: Testing Profile
    print("\n" + "-" * 70)
    print("TEST 3: Testing Profile")
    print("Emphasize keywords: FAT, SAT, test, witness, acceptance")
    print("-" * 70)
    
    testing_profile = MockProfile(
        name="Testing",
        emphasize_keywords="FAT, SAT, test, witness, acceptance, commissioning",
        scope_signals={"FAT": 1.2, "SAT": 1.2, "test": 1.0}
    )
    
    extractor3 = FactExtractor(testing_profile)
    facts3 = extractor3.extract_from_section(section)
    
    print(f"Extracted {len(facts3)} facts:")
    for fact in facts3:
        print(f"  - [{fact.topic}] {fact.statement[:80]}...")
        print(f"    Confidence: {fact.confidence:.2f}, Method: {fact.extraction_method}")
    
    # Test 4: Verify different profiles extract different facts
    print("\n" + "=" * 70)
    print("VERIFICATION: Different profiles should extract DIFFERENT facts")
    print("=" * 70)
    
    # Check that Controls Scope extracts PLC/SCADA but not coordinate
    controls_statements = [f.statement for f in facts1]
    interfaces_statements = [f.statement for f in facts2]
    testing_statements = [f.statement for f in facts3]
    
    has_plc = any('PLC' in s for s in controls_statements)
    has_coordinate = any('coordinate' in s.lower() for s in interfaces_statements)
    has_fat = any('FAT' in s for s in testing_statements)
    
    print(f"\nControls Scope extracted PLC content: {'✓ PASS' if has_plc else '✗ FAIL'}")
    print(f"Interfaces extracted coordination content: {'✓ PASS' if has_coordinate else '✗ FAIL'}")
    print(f"Testing extracted FAT/SAT content: {'✓ PASS' if has_fat else '✗ FAIL'}")
    
    # Verify profiles extract DIFFERENT content (not identical)
    all_same = (controls_statements == interfaces_statements == testing_statements)
    print(f"Profiles extract DIFFERENT content: {'✓ PASS' if not all_same else '✗ FAIL'}")
    
    # Verify omit_keywords work (concrete should be excluded from Controls Scope)
    has_concrete = any('concrete' in s.lower() for s in controls_statements)
    print(f"Controls Scope correctly omits 'concrete': {'✓ PASS' if not has_concrete else '✗ FAIL'}")
    
    print("\n" + "=" * 70)
    print("TEST COMPLETE")
    print("=" * 70)

if __name__ == "__main__":
    test_profile_driven_extraction()
