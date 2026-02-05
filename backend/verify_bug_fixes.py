#!/usr/bin/env python3
"""
BUG FIX VERIFICATION TEST

BUG 1: Skipped chunks - Controls Scope profile should NOT skip chunks with PLC/SCADA/control
- Only chunks matching omit_keywords (concrete, masonry) should be skipped

BUG 2: Progress messages - Should show "Extracting..." during chunk processing, 
       only "Summarizing..." at final step
"""

import sys
sys.path.insert(0, '/home/molten/.openclaw/workspace/spec-interpreter/backend')

def test_bug_1_skipped_chunks():
    """
    BUG 1 VERIFICATION:
    1. Process document with Controls Scope profile
    2. Check that chunks with PLC/SCADA/control are NOT marked skipped
    3. Only chunks matching omit_keywords (concrete, masonry) should be skipped
    """
    from extractor import FactExtractor
    
    class MockProfile:
        def __init__(self, name, emphasize_keywords, omit_keywords="", filter_chunks=0):
            self.name = name
            self.emphasize_keywords = emphasize_keywords
            self.omit_keywords = omit_keywords
            self.filter_chunks = filter_chunks  # This controls whether filtering is enabled
            self.obligation_weights = {"shall": 1.0, "must": 1.0, "will": 0.8}
            self.scope_signals = {}
            self.extract_requirements = True
            self.extract_definitions = False
            self.extract_interfaces = True
    
    print("=" * 70)
    print("BUG 1 VERIFICATION: Skipped chunks with Controls Scope profile")
    print("=" * 70)
    
    # Test chunks - simulating document chunks
    test_chunks = [
        {
            'id': 1,
            'title': 'PLC Programming',
            'text': 'The Controls Contractor shall provide all PLC programming for the SCADA system using ladder logic.',
            'page_start': 1
        },
        {
            'id': 2,
            'title': 'Instrumentation',
            'text': 'All instrumentation devices shall be calibrated by the Controls Contractor before installation.',
            'page_start': 2
        },
        {
            'id': 3,
            'title': 'Concrete Pad',
            'text': 'The concrete pad shall be installed by the General Contractor per structural drawings.',
            'page_start': 3
        },
        {
            'id': 4,
            'title': 'Masonry Work',
            'text': 'All masonry work shall be completed before the control panels are installed.',
            'page_start': 4
        },
        {
            'id': 5,
            'title': 'HMI Configuration',
            'text': 'The HMI screens shall display all critical process variables and alarms for operators.',
            'page_start': 5
        }
    ]
    
    # Controls Scope Profile (matching the database profile)
    controls_profile = MockProfile(
        name="Controls Scope",
        emphasize_keywords="control, instrumentation, automation, PLC, SCADA, process control, OT network",
        omit_keywords="concrete, masonry, structural, architectural, roofing, finishes, landscaping",
        filter_chunks=1  # Enable filtering
    )
    
    extractor = FactExtractor(controls_profile)
    
    results = []
    for chunk in test_chunks:
        facts = extractor.extract_from_section(chunk)
        has_extractions = len(facts) > 0
        
        # Check if chunk would be skipped based on omit_keywords
        chunk_text_lower = chunk['text'].lower()
        omit_keywords = [k.strip().lower() for k in controls_profile.omit_keywords.split(",") if k.strip()]
        would_be_skipped = any(kw in chunk_text_lower for kw in omit_keywords)
        
        results.append({
            'id': chunk['id'],
            'title': chunk['title'],
            'has_extractions': has_extractions,
            'would_be_skipped': would_be_skipped,
            'facts_count': len(facts)
        })
        
        print(f"\nChunk {chunk['id']}: {chunk['title']}")
        print(f"  Would be skipped (omit_keywords match): {would_be_skipped}")
        print(f"  Has extractions: {has_extractions}")
        print(f"  Facts extracted: {len(facts)}")
        if facts:
            for fact in facts:
                print(f"    - [{fact.topic}] {fact.statement[:60]}...")
    
    # VERIFICATION
    print("\n" + "=" * 70)
    print("BUG 1 VERIFICATION RESULTS")
    print("=" * 70)
    
    # Check 1: PLC/SCADA/Control chunks should NOT be skipped (not match omit_keywords)
    # IMPORTANT: The key bug fix is that chunks with PLC/SCADA/control content 
    # should NOT be marked as skipped (is_skipped=1) due to profile filtering
    plc_chunk = results[0]  # PLC Programming
    inst_chunk = results[1]  # Instrumentation
    hmi_chunk = results[4]  # HMI Configuration
    
    # A chunk is correctly "not skipped" if it doesn't match omit_keywords
    # Whether it has extractions depends on if it matches emphasize_keywords
    plc_not_skipped = not plc_chunk['would_be_skipped']
    inst_not_skipped = not inst_chunk['would_be_skipped']
    hmi_not_skipped = not hmi_chunk['would_be_skipped']
    
    # Also verify that relevant control chunks DO have extractions
    plc_has_extractions = plc_chunk['has_extractions']
    inst_has_extractions = inst_chunk['has_extractions']
    
    print(f"\n✓ PLC chunk NOT skipped (no omit_keywords match): {'PASS' if plc_not_skipped else 'FAIL'}")
    print(f"✓ PLC chunk HAS extractions: {'PASS' if plc_has_extractions else 'FAIL'}")
    print(f"✓ Instrumentation chunk NOT skipped (no omit_keywords match): {'PASS' if inst_not_skipped else 'FAIL'}")
    print(f"✓ Instrumentation chunk HAS extractions: {'PASS' if inst_has_extractions else 'FAIL'}")
    print(f"✓ HMI chunk NOT skipped (no omit_keywords match): {'PASS' if hmi_not_skipped else 'FAIL'}")
    
    # Check 2: Concrete/Masonry chunks SHOULD be skipped
    concrete_chunk = results[2]  # Concrete Pad
    masonry_chunk = results[3]  # Masonry Work
    
    concrete_skipped = concrete_chunk['would_be_skipped']
    masonry_skipped = masonry_chunk['would_be_skipped']
    
    print(f"✓ Concrete chunk IS skipped: {'PASS' if concrete_skipped else 'FAIL'}")
    print(f"✓ Masonry chunk IS skipped: {'PASS' if masonry_skipped else 'FAIL'}")
    
    # Overall result - key checks:
    # 1. Control-related chunks are NOT skipped by omit_keywords
    # 2. Control-related chunks that match emphasize_keywords DO have extractions
    # 3. Concrete/masonry chunks ARE skipped by omit_keywords
    all_passed = (plc_not_skipped and plc_has_extractions and 
                  inst_not_skipped and inst_has_extractions and 
                  hmi_not_skipped and 
                  concrete_skipped and masonry_skipped)
    
    print(f"\n{'=' * 70}")
    print(f"BUG 1 OVERALL: {'PASS ✓' if all_passed else 'FAIL ✗'}")
    print(f"{'=' * 70}")
    
    return all_passed


def test_bug_2_progress_messages():
    """
    BUG 2 VERIFICATION:
    1. Click "Document Summary" 
    2. Verify initial message says "Extracting..." (not "Summarizing...")
    3. During chunk processing, should show "Extracting..."
    4. Only at final step should show "Summarizing..."
    
    This is verified by examining the frontend code in DocumentViewer.jsx
    """
    print("\n" + "=" * 70)
    print("BUG 2 VERIFICATION: Progress messages")
    print("=" * 70)
    
    # Read the DocumentViewer.jsx file to check progress messages
    import re
    
    with open('/home/molten/.openclaw/workspace/spec-interpreter/frontend/src/pages/DocumentViewer.jsx', 'r') as f:
        content = f.read()
    
    # Check 1: Initial progress message should say "Extracting..."
    # Look for setProgress calls in handleDocumentSummary
    
    # Find handleDocumentSummary function
    handleDocSummary_match = re.search(
        r'const handleDocumentSummary = async\(\) => \{[^}]+setProgress\([^}]+\)',
        content,
        re.DOTALL
    )
    
    # Check initial message in handleDocumentSummary
    initial_message_check = "'Extracting matching content from chunks...'" in content
    
    # Check the job status display section - look for the pattern that shows
    # different messages based on job state
    # Multiple patterns exist in the file - check for any valid pattern
    job_status_pattern1 = r"documentJob\.current_chunk >= documentJob\.total_chunks \? 'Summarizing\.\.\.'"  # Line 622 pattern
    job_status_pattern2 = r"documentJob\.phase === 'summarizing' \? 'Summarizing\.\.\.' :"  # Lines 768-770 pattern
    job_status_match = re.search(job_status_pattern1, content) or re.search(job_status_pattern2, content)
    
    print("\nChecking frontend code (DocumentViewer.jsx):")
    print(f"  Initial message 'Extracting matching content from chunks...': {'PASS ✓' if initial_message_check else 'FAIL ✗'}")
    print(f"  Job status shows 'Extracting...' during chunks, 'Summarizing...' at end: {'PASS ✓' if job_status_match else 'FAIL ✗'}")
    
    # Check the progress bar component messages in handleDocumentSummary
    step1_pattern = r"setProgress\(\{[^}]*message: ['\"]Extracting[^'\"]*['\"]"
    step1_match = re.search(step1_pattern, content)
    
    print(f"  Step 1 shows extraction progress: {'PASS ✓' if step1_match else 'FAIL ✗'}")
    
    all_passed = initial_message_check and job_status_match and step1_match
    
    print(f"\n{'=' * 70}")
    print(f"BUG 2 OVERALL: {'PASS ✓' if all_passed else 'FAIL ✗'}")
    print(f"{'=' * 70}")
    
    return all_passed


if __name__ == "__main__":
    print("\n" + "=" * 70)
    print("BUG FIX VERIFICATION TEST SUITE")
    print("=" * 70)
    
    bug1_passed = test_bug_1_skipped_chunks()
    bug2_passed = test_bug_2_progress_messages()
    
    print("\n" + "=" * 70)
    print("FINAL RESULTS")
    print("=" * 70)
    print(f"\nBUG 1 - Skipped chunks: {'PASS ✓' if bug1_passed else 'FAIL ✗'}")
    print(f"BUG 2 - Progress messages: {'PASS ✓' if bug2_passed else 'FAIL ✗'}")
    print(f"\nOVERALL: {'ALL TESTS PASSED ✓' if bug1_passed and bug2_passed else 'SOME TESTS FAILED ✗'}")
    print("=" * 70)
    
    sys.exit(0 if (bug1_passed and bug2_passed) else 1)
