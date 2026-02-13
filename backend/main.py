from fastapi import FastAPI, UploadFile, File, Depends, HTTPException, Form, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Union
from datetime import datetime
import shutil
from pathlib import Path
import httpx
import asyncio
import json
import time

from models import (
    init_db, get_db, SessionLocal, PDFDocument, DocumentChunk, ExtractedImage, 
    AppSettings, ProcessingProfile, DocumentSummary, SummarizationJob,
    DocumentSection, FactRecord, ProfileRun, ProfileOutput
)
from pdf_processor import PDFProcessor
from ai_client import AIClient
from classifier import AsyncSectionClassifier
from extractor import AsyncFactExtractor
from output_generator import AsyncOutputGenerator
from section_normalizer import AsyncSectionTreeNormalizer
from landmine_detector import AsyncLandmineDetector
from risk_analyzer import AsyncCrossProfileRiskAnalyzer
from pydantic import BaseModel

app = FastAPI(title="Spec Interpreter API")

# Global dict to track active summarization tasks for cancellation and progress
# Key: doc_id, Value: {'cancelled': bool, 'progress': int, 'current_profile': str, 'total_profiles': int, 'current_step': str}
active_summarizations: Dict[int, dict] = {}

# Job queue management
# Key: document_id, Value: {'running': bool, 'queue': List[SummarizationJob]}
job_queues: Dict[int, dict] = {}
# Track running background tasks
background_tasks: Dict[int, asyncio.Task] = {}

# Job heartbeat tracking for stuck job detection
# Key: job_id, Value: {'last_update': datetime, 'current_chunk': int}
job_heartbeats: Dict[int, dict] = {}
MAX_STUCK_MINUTES = 5  # Consider job stuck if no progress for 5 minutes
CHUNK_TIMEOUT_SECONDS = 120  # Maximum time per chunk (2 minutes)

class JobResponse(BaseModel):
    id: int
    document_id: int
    profile_id: Optional[int]
    status: str
    phase: Optional[str] = None  # extracting, summarizing, completed
    progress: int
    current_chunk: int
    total_chunks: int
    current_section: Optional[str]
    error_message: Optional[str]
    created_at: datetime
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    
    class Config:
        from_attributes = True

class CreateJobResponse(BaseModel):
    job_id: int
    status: str
    message: str

async def process_job_queue(document_id: int):
    """Background task to process the job queue for a document with proper error handling."""
    from datetime import datetime
    
    while True:
        # Check if there's a job to process
        if document_id not in job_queues or not job_queues[document_id]['queue']:
            # No more jobs, clean up
            if document_id in job_queues:
                del job_queues[document_id]
            break
        
        # Get the next job
        job = job_queues[document_id]['queue'].pop(0)
        job_id = job['id']
        
        print(f"[JobQueue] Starting job {job_id} for document {document_id}")
        
        # Update job status to running
        db = SessionLocal()
        try:
            job_db = db.query(SummarizationJob).filter(SummarizationJob.id == job_id).first()
            if not job_db or job_db.status == 'cancelled':
                print(f"[JobQueue] Job {job_id} not found or already cancelled, skipping")
                continue
            
            job_db.status = 'running'
            job_db.phase = 'extracting'
            job_db.started_at = datetime.utcnow()
            db.commit()
            
            # Initialize heartbeat tracking
            job_heartbeats[job_id] = {
                'last_update': datetime.utcnow(),
                'current_chunk': 0
            }
            
            # Process the job with timeout protection
            try:
                await run_summarization_job(job_db.id, document_id, job_db.profile_id)
            except Exception as e:
                print(f"[JobQueue] Job {job_id} failed with error: {e}")
                # Try to mark job as failed
                try:
                    db2 = SessionLocal()
                    job_failed = db2.query(SummarizationJob).filter(SummarizationJob.id == job_id).first()
                    if job_failed and job_failed.status == 'running':
                        job_failed.status = 'failed'
                        job_failed.error_message = str(e)[:500]
                        job_failed.completed_at = datetime.utcnow()
                        db2.commit()
                    db2.close()
                except Exception as inner_e:
                    print(f"[JobQueue] Failed to update job status: {inner_e}")
        except Exception as e:
            print(f"[JobQueue] Error processing job {job_id}: {e}")
        finally:
            db.close()
            # Clean up heartbeat tracking
            if job_id in job_heartbeats:
                del job_heartbeats[job_id]
            print(f"[JobQueue] Job {job_id} processing completed")

async def run_summarization_job(job_id: int, document_id: int, profile_id: Optional[int]):
    """Run a single summarization job with timeout protection and heartbeat updates.
    
    Uses short-lived database sessions to avoid SQLite lock contention.
    Uses parallel chunk processing with batching for improved performance.
    """
    from datetime import datetime
    
    start_time = datetime.utcnow()
    
    def update_heartbeat(chunk_num: int):
        """Update the heartbeat timestamp for stuck job detection."""
        if job_id in job_heartbeats:
            job_heartbeats[job_id]['last_update'] = datetime.utcnow()
            job_heartbeats[job_id]['current_chunk'] = chunk_num
    
    def get_db_session():
        """Create a new database session."""
        return SessionLocal()
    
    def check_job_cancelled():
        """Check if job has been cancelled or failed. Uses short session."""
        db = get_db_session()
        try:
            job = db.query(SummarizationJob).filter(SummarizationJob.id == job_id).first()
            if job and job.status in ('cancelled', 'failed'):
                return True, job.status
            return False, job.status if job else 'unknown'
        except Exception as e:
            print(f"[Job {job_id}] Error checking job status: {e}")
            return False, 'unknown'
        finally:
            db.close()
    
    # Initialize job - short session
    db = get_db_session()
    try:
        job = db.query(SummarizationJob).filter(SummarizationJob.id == job_id).first()
        if not job or job.status == 'cancelled':
            print(f"[Job {job_id}] Job not found or already cancelled, exiting")
            return
        
        # Get document chunks
        chunks = db.query(DocumentChunk).filter(DocumentChunk.document_id == document_id).all()
        if not chunks:
            job.status = 'failed'
            job.error_message = 'No chunks found for this document'
            job.completed_at = datetime.utcnow()
            db.commit()
            print(f"[Job {job_id}] No chunks found, marking as failed")
            return
        
        # Update job with total chunks
        job.total_chunks = len(chunks)
        db.commit()
        
        # Get settings and profile
        settings = db.query(AppSettings).first()
        if not settings:
            settings = AppSettings()
            db.add(settings)
            db.commit()
        
        profile = None
        if profile_id:
            profile = db.query(ProcessingProfile).filter(ProcessingProfile.id == profile_id).first()
            if profile:
                # Extract profile data into a simple object to avoid session binding issues
                profile = {
                    'id': profile.id,
                    'name': profile.name,
                    'filter_chunks': profile.filter_chunks,
                    'omit_keywords': profile.omit_keywords,
                    'emphasize_keywords': profile.emphasize_keywords,
                    'context_clues': profile.context_clues,
                    'prompt_template': profile.prompt_template,
                    'temperature': profile.temperature
                }
        
        # Store chunk data locally (detached from session)
        chunk_data = []
        for chunk in chunks:
            chunk_data.append({
                'id': chunk.id,
                'content': chunk.content,
                'section_title': chunk.section_title,
                'chunk_index': chunk.chunk_index
            })
        
        # Reset chunk statuses for extraction phase
        # Phase 2: All chunks will be processed (extracted from)
        existing_processed = db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document_id,
            DocumentChunk.status == "processed"
        ).count()
        
        if existing_processed > 0 and not profile:
            # No profile specified - safe to resume with existing extractions
            print(f"[Job {job_id}] Resuming: found {existing_processed} already processed chunks (no profile)")
        elif existing_processed > 0 and profile:
            # Profile specified - must re-process everything to apply profile processing
            print(f"[Job {job_id}] Profile '{profile['name']}' specified: clearing {existing_processed} existing processed chunks to re-process")
            db.query(DocumentChunk).filter(
                DocumentChunk.document_id == document_id
            ).update({
                DocumentChunk.status: "ready",
                DocumentChunk.extraction: None,
                DocumentChunk.extraction_completed_at: None
            })
        else:
            # Fresh start - ensure all chunks are ready
            print(f"[Job {job_id}] Fresh start: preparing all {len(chunks)} chunks for processing")
            db.query(DocumentChunk).filter(
                DocumentChunk.document_id == document_id
            ).update({
                DocumentChunk.status: "ready",
                DocumentChunk.extraction: None,
                DocumentChunk.extraction_completed_at: None
            })
        db.commit()
    finally:
        db.close()
    
    print(f"[Job {job_id}] Processing {len(chunk_data)} chunks")
    
    # Create AI client with fresh settings (avoid session binding issues)
    db = get_db_session()
    try:
        fresh_settings = db.query(AppSettings).first()
        if not fresh_settings:
            fresh_settings = AppSettings()
            db.add(fresh_settings)
            db.commit()
        # Resolve settings with preset fallback
        fresh_settings = resolve_settings_with_presets(fresh_settings)
    finally:
        db.close()
    
    client = AIClient(fresh_settings)
    
    # Process chunks in parallel batches - Phase 2: Extraction
    extractions = []
    errors = []
    
    # Adjust concurrency based on API provider
    # Moonshot API appears to process requests sequentially per API key
    # Testing shows optimal concurrency may be 2-3 instead of 5
    is_moonshot = 'moonshot' in fresh_settings.api_url.lower() or 'kimi' in fresh_settings.api_model.lower()
    if is_moonshot:
        BATCH_SIZE = 3  # Smaller batches for Moonshot
        MAX_WORKERS = 3  # Reduce concurrent workers for Moonshot API
        print(f"[Job {job_id}] Moonshot API detected - using reduced concurrency: MAX_WORKERS={MAX_WORKERS}, BATCH_SIZE={BATCH_SIZE}")
    else:
        BATCH_SIZE = 5  # Process 5 chunks at a time in parallel
        MAX_WORKERS = 5  # Maximum concurrent API calls
        print(f"[Job {job_id}] Standard API - using full concurrency: MAX_WORKERS={MAX_WORKERS}, BATCH_SIZE={BATCH_SIZE}")
    
    # Create a semaphore to limit concurrent API calls
    semaphore = asyncio.Semaphore(MAX_WORKERS)
    
    async def process_single_chunk(chunk_info: Dict, chunk_idx: int) -> Dict:
        """Process a single chunk - extract matching sentences (NO SKIPPING).
        
        Phase 2: Extraction - extracts matching sentences from ALL chunks.
        No chunks are skipped based on content.
        """
        acquire_start = time.time()
        print(f"[Job {job_id}] Chunk {chunk_idx + 1} (ID: {chunk_info['id']}) WAITING for semaphore at {time.strftime('%H:%M:%S')} (available: {semaphore._value})")
        async with semaphore:
            wait_duration = time.time() - acquire_start
            chunk_start_time = time.time()
            chunk_id = chunk_info['id']
            print(f"[Job {job_id}] Chunk {chunk_idx + 1} (ID: {chunk_id}) ACQUIRED semaphore (waited {wait_duration:.2f}s), STARTING at {time.strftime('%H:%M:%S')}")

            try:
                # Handle empty chunks - still mark as processed but with no extraction
                if not chunk_info['content'] or not chunk_info['content'].strip():
                    print(f"[Job {job_id}] Empty chunk {chunk_idx + 1} - marking as processed with no extraction")
                    return {
                        'chunk_id': chunk_id, 
                        'extraction': "", 
                        'title': chunk_info['section_title'] or f"Section {chunk_idx + 1}",
                        'processed': True,
                        'has_extraction': False
                    }
                
                section_title = chunk_info['section_title'] or ""
                
                # Phase 2: Extract matching sentences from ALL chunks
                # No skipping based on omit_keywords - process everything
                extraction_result = []
                chunk_text = chunk_info['content']
                
                # Extract sentences matching profile keywords if profile specified
                if profile:
                    emphasize_keywords = [k.strip().lower() for k in profile['emphasize_keywords'].split(",") if k.strip()]
                    if emphasize_keywords:
                        # Split into sentences and find matches
                        import re
                        sentences = re.split(r'(?<=[.!?])\s+', chunk_text)
                        for sentence in sentences:
                            sentence_lower = sentence.lower()
                            if any(kw in sentence_lower for kw in emphasize_keywords):
                                extraction_result.append(sentence.strip())
                
                # If no emphasized keywords or no matches, extract key facts from entire chunk
                if not extraction_result:
                    # Use AI to extract key facts/statements from the chunk
                    custom_prompt = profile['prompt_template'] if profile and profile['prompt_template'] else None
                    custom_temp = profile['temperature'] if profile and profile['temperature'] is not None else None
                    
                    try:
                        extraction = await asyncio.wait_for(
                            client.extract_from_chunk(chunk_text, section_title, custom_prompt, custom_temp),
                            timeout=CHUNK_TIMEOUT_SECONDS
                        )
                        extraction_result = [extraction] if extraction else []
                    except asyncio.TimeoutError:
                        error_msg = f"Chunk {chunk_id} extraction timed out after {CHUNK_TIMEOUT_SECONDS}s"
                        print(f"[Job {job_id}] {error_msg}")
                        extraction_result = [f"[Extraction timeout for chunk]"]
                
                extraction_text = "\n".join(extraction_result) if extraction_result else ""
                has_extraction = bool(extraction_text.strip())
                
                # Use section title or fallback
                title = section_title or f"Section {chunk_idx + 1}"

                chunk_duration = time.time() - chunk_start_time
                print(f"[Job {job_id}] Chunk {chunk_idx + 1} (ID: {chunk_id}) PROCESSED in {chunk_duration:.1f}s at {time.strftime('%H:%M:%S')}")
                print(f"[Job {job_id}] Chunk {chunk_idx + 1} (ID: {chunk_id}) RELEASING semaphore")

                return {
                    'chunk_id': chunk_id, 
                    'extraction': extraction_text, 
                    'title': title,
                    'processed': True,
                    'has_extraction': has_extraction
                }
                
            except Exception as e:
                error_msg = f"Failed to process chunk {chunk_id}: {str(e)}"
                print(f"[Job {job_id}] {error_msg}")
                return {
                    'chunk_id': chunk_id, 
                    'extraction': f"[Extraction failed: {str(e)}]", 
                    'title': chunk_info['section_title'] or f"Section {chunk_idx + 1}",
                    'processed': True,
                    'has_extraction': False,
                    'error': str(e)
                }
    
    # Filter out chunks that are already processed (for resume without profile)
    chunks_to_process = []
    for idx, chunk_info in enumerate(chunk_data):
        if not profile:
            db = get_db_session()
            try:
                existing_chunk = db.query(DocumentChunk).filter(
                    DocumentChunk.id == chunk_info['id']
                ).first()
                if existing_chunk and existing_chunk.status == "processed":
                    print(f"[Job {job_id}] Chunk {idx + 1} already processed (no profile), skipping")
                    extractions.append({
                        'chunk_id': chunk_info['id'],
                        'extraction': existing_chunk.extraction or "",
                        'title': existing_chunk.section_title
                    })
                    continue
            finally:
                db.close()
        chunks_to_process.append((idx, chunk_info))
    
    print(f"[Job {job_id}] Processing {len(chunks_to_process)} chunks in parallel batches of {BATCH_SIZE}")
    
    try:
        # Process chunks in batches
        for batch_start in range(0, len(chunks_to_process), BATCH_SIZE):
            batch_end = min(batch_start + BATCH_SIZE, len(chunks_to_process))
            batch = chunks_to_process[batch_start:batch_end]
            
            # Check if job was cancelled before starting batch
            is_cancelled, current_status = await asyncio.to_thread(check_job_cancelled)
            if is_cancelled:
                print(f"[Job {job_id}] Job {current_status}, stopping processing at batch {batch_start // BATCH_SIZE + 1}")
                break
            
            batch_num = batch_start // BATCH_SIZE + 1
            total_batches = (len(chunks_to_process) + BATCH_SIZE - 1) // BATCH_SIZE
            print(f"[Job {job_id}] Starting batch {batch_num}/{total_batches} (chunks {batch_start + 1}-{batch_end})")

            # Update heartbeat for first chunk in batch
            if batch:
                update_heartbeat(batch[0][0] + 1)

            # Process batch in parallel - extract from all chunks
            batch_tasks = [process_single_chunk(chunk_info, idx) for idx, chunk_info in batch]
            batch_start_time = time.time()
            chunk_indices = [idx + 1 for idx, _ in batch]
            print(f"[Job {job_id}] Batch {batch_num}: Starting asyncio.gather() for {len(batch_tasks)} tasks (chunks {chunk_indices}) at {time.strftime('%H:%M:%S')}")
            print(f"[Job {job_id}] Batch {batch_num}: Semaphore limit is {MAX_WORKERS}, active semaphores before: {semaphore._value if hasattr(semaphore, '_value') else 'N/A'}")
            batch_results = await asyncio.gather(*batch_tasks, return_exceptions=True)
            batch_duration = time.time() - batch_start_time
            print(f"[Job {job_id}] Batch {batch_num}: Completed asyncio.gather() in {batch_duration:.1f}s")
            
            # Process results and save to database
            for result in batch_results:
                if isinstance(result, Exception):
                    error_msg = f"Batch processing error: {str(result)}"
                    print(f"[Job {job_id}] {error_msg}")
                    errors.append(error_msg)
                    continue
                
                # Save to database - mark chunk as "processed"
                db = get_db_session()
                try:
                    chunk_update = db.query(DocumentChunk).filter(DocumentChunk.id == result['chunk_id']).first()
                    if chunk_update:
                        chunk_update.extraction = result['extraction']
                        chunk_update.extraction_completed_at = datetime.utcnow()
                        chunk_update.title = result['title']
                        chunk_update.status = "processed"  # Mark as processed after extraction
                        db.commit()
                except Exception as e:
                    print(f"[Job {job_id}] Error saving chunk {result['chunk_id']}: {e}")
                    db.rollback()
                finally:
                    db.close()
                
                extractions.append(result)
            
            # Update job progress after batch completion
            last_idx = batch[-1][0] if batch else batch_start
            db = get_db_session()
            try:
                job = db.query(SummarizationJob).filter(SummarizationJob.id == job_id).first()
                if job:
                    job.current_chunk = last_idx + 1
                    job.current_section = batch[-1][1]['section_title'] if batch else f"Section {last_idx + 1}"
                    job.progress = int(((last_idx + 1) / len(chunk_data)) * 100)
                    db.commit()
            except Exception as e:
                print(f"[Job {job_id}] Error updating progress: {e}")
                db.rollback()
            finally:
                db.close()
            
            # Update heartbeat after batch
            if batch:
                update_heartbeat(last_idx + 1)
            
            print(f"[Job {job_id}] Batch {batch_num}/{total_batches} completed ({len(batch_results)} chunks)")
            
            # Small delay between batches to avoid overwhelming the API
            if batch_end < len(chunks_to_process):
                await asyncio.sleep(0.1)
        
        # Phase 3: Summarization - Create ONE document summary from ALL extractions
        try:
            # ALL chunks are processed - no skipping
            processed_extractions = [e for e in extractions if e.get('processed')]
            if processed_extractions:
                print(f"[Job {job_id}] Phase 3: Creating document summary from {len(processed_extractions)} chunk extractions")
                
                # Update phase to summarizing for final document summary generation
                db = get_db_session()
                try:
                    job = db.query(SummarizationJob).filter(SummarizationJob.id == job_id).first()
                    if job:
                        job.phase = 'summarizing'
                        db.commit()
                except Exception as e:
                    print(f"[Job {job_id}] Error updating phase: {e}")
                    db.rollback()
                finally:
                    db.close()
                
                # Build context for emphasis keywords if specified
                profile_context = ""
                if profile and profile['emphasize_keywords']:
                    emphasize_list = [k.strip() for k in profile['emphasize_keywords'].split(",") if k.strip()]
                    profile_context = f"\n\nFocus on these topics: {', '.join(emphasize_list)}"

                if profile and profile.get('context_clues'):
                    profile_context += f"\n\nAdditional context: {profile['context_clues']}"
                
                # Phase 3: Combine ALL extractions into ONE summary
                # Include extractions from ALL chunks (no skipping)
                all_extractions_text = "\n\n".join([
                    f"--- Chunk {i+1}: {e.get('title', f'Section {i+1}')} ---\n{e['extraction']}" 
                    for i, e in enumerate(processed_extractions)
                ])
                
                # Generate ONE comprehensive document-level summary
                doc_summary_prompt = f"""Please provide a comprehensive summary of the following document based on extracted content from ALL chunks.

This summary should synthesize the key points, main themes, important details, and overall structure into a coherent document-level overview.{profile_context}

EXTRACTED CONTENT FROM ALL CHUNKS:
{all_extractions_text}

Please provide a comprehensive document summary with the following structure:
1. **Overview** - Brief description of what this document is about
2. **Key Topics/Themes** - Main subjects covered
3. **Important Details** - Critical information, specifications, or findings
4. **Structure** - How the document is organized
5. **Conclusions/Takeaways** - Final thoughts or action items

Make this summary thorough and representative of the complete document."""
                
                # Calculate dynamic timeout based on max_summary_tokens
                max_tokens = settings.max_summary_tokens or 2000
                dynamic_timeout = min(60.0 + (max_tokens * 0.02), 600.0)  # Max 10 minutes
                
                try:
                    doc_summary_text = await asyncio.wait_for(
                        client.summarize_chunk(doc_summary_prompt, "Complete Document Summary"),
                        timeout=dynamic_timeout
                    )
                    
                    # Check if summary generation returned an error
                    if doc_summary_text.startswith("[Summarization failed:"):
                        print(f"[Job {job_id}] Summary generation returned error: {doc_summary_text}")
                        errors.append(f"Summary generation failed: {doc_summary_text}")
                        doc_summary_text = "## Combined Extractions\n\n" + "\n\n".join([
                            f"### {e.get('title', f'Section {i+1}')}\n{e['extraction']}" 
                            for i, e in enumerate(processed_extractions)
                        ])
                        
                except asyncio.TimeoutError:
                    doc_summary_text = "## Combined Extractions\n\n" + "\n\n".join([
                        f"### {e.get('title', f'Section {i+1}')}\n{e['extraction']}" 
                        for i, e in enumerate(processed_extractions)
                    ])
                    errors.append(f"AI document summary timed out after {dynamic_timeout:.0f}s, using fallback. Consider reducing max_summary_tokens (currently {max_tokens}).")
                    print(f"[Job {job_id}] Document summary generation timed out after {dynamic_timeout:.0f}s, using fallback")
                except Exception as e:
                    doc_summary_text = "## Combined Extractions\n\n" + "\n\n".join([
                        f"### {e.get('title', f'Section {i+1}')}\n{e['extraction']}" 
                        for i, e in enumerate(processed_extractions)
                    ])
                    errors.append(f"AI document summary failed, using fallback: {str(e)}")
                    print(f"[Job {job_id}] Document summary generation failed: {e}")
                
                # Delete existing document summary for this profile if exists - short session
                db = get_db_session()
                try:
                    existing = db.query(DocumentSummary).filter(
                        DocumentSummary.document_id == document_id,
                        DocumentSummary.profile_id == profile_id
                    ).first()
                    if existing:
                        db.delete(existing)
                        db.commit()
                except Exception as e:
                    print(f"[Job {job_id}] Error deleting existing summary: {e}")
                    db.rollback()
                finally:
                    db.close()
                
                # Create new document summary - short session
                db = get_db_session()
                try:
                    doc_summary = DocumentSummary(
                        document_id=document_id,
                        profile_id=profile_id,
                        profile_name=profile.name if profile else "General",
                        summary_text=doc_summary_text,
                        chunks_summarized=len(processed_extractions),
                        total_chunks=len(chunk_data)
                    )
                    db.add(doc_summary)
                    db.commit()
                    print(f"[Job {job_id}] Document summary created successfully")
                except Exception as e:
                    print(f"[Job {job_id}] Error creating document summary: {e}")
                    db.rollback()
                finally:
                    db.close()
        
        except Exception as e:
            error_msg = f"Failed to create document summary: {str(e)}"
            errors.append(error_msg)
            print(f"[Job {job_id}] {error_msg}")
        
        # Update job status - short session
        db = get_db_session()
        try:
            job = db.query(SummarizationJob).filter(SummarizationJob.id == job_id).first()
            if job and job.status not in ('cancelled', 'failed'):
                if errors and len(extractions) == 0:
                    job.status = 'failed'
                    job.error_message = "; ".join(errors[:5])  # Limit error message length
                    print(f"[Job {job_id}] Marked as failed: {job.error_message[:100]}")
                else:
                    job.status = 'completed'
                    print(f"[Job {job_id}] Marked as completed")
                job.progress = 100
                job.completed_at = datetime.utcnow()
                db.commit()
        except Exception as e:
            print(f"[Job {job_id}] Error updating final job status: {e}")
            db.rollback()
        finally:
            db.close()
    
    except Exception as e:
        print(f"[Job {job_id}] Critical error in run_summarization_job: {e}")
        # Try to update job status to failed - short session
        db = get_db_session()
        try:
            job = db.query(SummarizationJob).filter(SummarizationJob.id == job_id).first()
            if job:
                job.status = 'failed'
                job.error_message = str(e)[:500]
                job.completed_at = datetime.utcnow()
                db.commit()
        except Exception as inner_e:
            print(f"[Job {job_id}] Failed to update job status after error: {inner_e}")
        finally:
            db.close()
    
    finally:
        # Clean up AI client
        try:
            await client.close()
        except Exception as e:
            print(f"[Job {job_id}] Error closing AI client: {e}")
    
    total_duration = (datetime.utcnow() - start_time).total_seconds()
    print(f"[Job {job_id}] Total processing time: {total_duration:.1f}s")

def is_local_or_lan_url(url: str) -> bool:
    """Check if URL is localhost, 127.0.0.1, or private LAN IP (192.168.x.x, 10.x.x.x, 172.16-31.x.x)"""
    url_lower = url.lower()
    
    # localhost variants
    if "localhost" in url_lower or "127.0.0.1" in url_lower:
        return True
    
    # Check for private IP ranges
    import re
    # Match 192.168.x.x
    if re.search(r'192\.168\.\d+\.\d+', url):
        return True
    # Match 10.x.x.x
    if re.search(r'10\.\d+\.\d+\.\d+', url):
        return True
    # Match 172.16-31.x.x
    if re.search(r'172\.(1[6-9]|2[0-9]|3[0-1])\.\d+\.\d+', url):
        return True
    
    return False

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files for extracted images - use absolute path
EXTRACTED_IMAGES_DIR = Path(__file__).parent / "extracted_images"
EXTRACTED_IMAGES_DIR.mkdir(exist_ok=True)
app.mount("/extracted_images", StaticFiles(directory=str(EXTRACTED_IMAGES_DIR)), name="extracted_images")

# Static files for frontend - check multiple locations
FRONTEND_DIST_DIR = None
possible_frontend_paths = [
    Path(__file__).parent.parent / "frontend" / "dist",  # Relative to backend/
    Path.cwd() / "frontend" / "dist",  # Relative to cwd
    Path.cwd() / "dist",  # If running from frontend/
]
for path in possible_frontend_paths:
    if path.exists() and (path / "index.html").exists():
        FRONTEND_DIST_DIR = path
        print(f"[StaticFiles] Serving frontend from: {path}")
        break

# Initialize
init_db()
pdf_processor = PDFProcessor()

# Ensure default settings exist
def get_or_create_settings(db: Session):
    settings = db.query(AppSettings).first()
    if not settings:
        settings = AppSettings()
        db.add(settings)
        db.commit()
        db.refresh(settings)
    return settings

def resolve_settings_with_presets(settings: AppSettings) -> AppSettings:
    """Resolve settings, falling back to PRESETS if database values are empty.
    
    Priority:
    1. Database settings (if not empty/None)
    2. PRESETS[settings.api_preset] (fallback)
    """
    from ai_client import AIClient
    
    preset_name = settings.api_preset or "lmstudio"
    preset = AIClient.PRESETS.get(preset_name, AIClient.PRESETS["lmstudio"])
    
    # Only use preset values if database settings are empty/None
    if not settings.api_url or settings.api_url.strip() == "":
        settings.api_url = preset["url"]
    if not settings.api_model or settings.api_model.strip() == "":
        settings.api_model = preset["model"]
    # api_key stays empty if not set (no preset default for security)
    if not settings.max_context_tokens:
        settings.max_context_tokens = preset.get("context_tokens", 4096)
    
    return settings

# Pydantic schemas
class DocumentResponse(BaseModel):
    id: int
    filename: str
    upload_date: datetime
    total_pages: int
    
    class Config:
        from_attributes = True

class ChunkResponse(BaseModel):
    id: int
    section_title: Optional[str]
    title: Optional[str]  # Section title or AI-generated title
    content: str
    page_start: int
    page_end: int
    # Phase 2: Extraction fields
    status: str  # "ready" or "processed"
    extraction: Optional[str]  # Extracted content from this chunk
    extraction_completed_at: Optional[datetime]
    # Legacy fields (kept for backward compatibility)
    summary: Optional[str]
    summary_generated_at: Optional[datetime]
    is_skipped: int  # DEPRECATED - always 0
    skip_reason: Optional[str]  # DEPRECATED - always empty
    
    class Config:
        from_attributes = True

class SettingsResponse(BaseModel):
    api_preset: str
    api_url: str
    api_key: str
    api_model: str
    extract_images: int
    ocr_enabled: int
    ocr_language: str
    chunking_strategy: str
    header_font_size_threshold: int
    min_chunk_size: int
    max_chunk_size: int
    min_chunk_tokens: int  # Minimum tokens per chunk
    summary_prompt_template: str
    max_summary_tokens: int
    max_context_tokens: int
    temperature: float
    
    class Config:
        from_attributes = True

class SettingsUpdate(BaseModel):
    api_preset: Optional[str] = None
    api_url: Optional[str] = None
    api_key: Optional[str] = None
    api_model: Optional[str] = None
    extract_images: Optional[int] = None
    ocr_enabled: Optional[int] = None
    ocr_language: Optional[str] = None
    chunking_strategy: Optional[str] = None
    header_font_size_threshold: Optional[int] = None
    min_chunk_size: Optional[int] = None
    max_chunk_size: Optional[int] = None
    min_chunk_tokens: Optional[int] = None  # Minimum tokens per chunk
    summary_prompt_template: Optional[str] = None
    max_summary_tokens: Optional[int] = None
    max_context_tokens: Optional[int] = None
    temperature: Optional[float] = None

class ProfileResponse(BaseModel):
    id: int
    name: str
    description: str
    # Legacy fields (for backward compatibility with old profiles)
    emphasize_keywords: Optional[str] = ""
    omit_keywords: Optional[str] = ""
    context_clues: Optional[str] = ""
    filter_images: Optional[int] = 0
    filter_chunks: Optional[int] = 0
    prompt_template: Optional[str] = ""
    # New fields
    profile_type: Optional[str] = "custom"
    is_built_in: Optional[bool] = False
    is_default: Optional[bool] = False
    temperature: Optional[float] = None
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

class ProfileCreate(BaseModel):
    name: str
    description: Optional[str] = ""
    emphasize_keywords: Optional[str] = ""
    omit_keywords: Optional[str] = ""
    context_clues: Optional[str] = ""
    filter_images: Optional[int] = 1
    filter_chunks: Optional[int] = 1
    prompt_template: Optional[str] = ""
    temperature: Optional[float] = None

class ProfileUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    emphasize_keywords: Optional[str] = None
    omit_keywords: Optional[str] = None
    context_clues: Optional[str] = None
    filter_images: Optional[int] = None
    filter_chunks: Optional[int] = None
    prompt_template: Optional[str] = None
    temperature: Optional[float] = None

class DocumentSummaryResponse(BaseModel):
    id: Union[int, str]  # Allow string IDs for v2 pipeline runs (e.g., "run_1")
    document_id: int
    profile_id: Optional[int]
    profile_name: Optional[str]
    summary_text: Optional[str]
    chunks_summarized: int
    total_chunks: int
    created_at: datetime
    
    class Config:
        from_attributes = True

class MultiProfileSummarizeRequest(BaseModel):
    profile_ids: List[int]  # Process each profile, creating one summary per profile


# ============== NEW SPEC-INTERPRETER V2 PYDANTIC MODELS ==============
# These models support the extract-first architecture with classification,
# fact extraction, and multi-view output generation

class ClassificationResult(BaseModel):
    decision: str
    score: float
    reason: str
    signals: Dict

class SectionResponse(BaseModel):
    id: int
    document_id: int
    level: int
    section_number: Optional[str]
    title: Optional[str]
    page_start: int
    page_end: int
    text_content: Optional[str]
    has_tables: bool
    has_figures: bool
    classification: Optional[Dict]
    
    class Config:
        from_attributes = True

class FactResponse(BaseModel):
    id: int
    document_id: int
    section_id: Optional[int]
    fact_type: str
    statement: str
    obligation_level: Optional[str]
    topic: Optional[str]
    discipline: Optional[str]
    responsibility: Optional[str]
    responsible_party: Optional[str]
    conditions: Optional[str]
    exceptions: Optional[str]
    numbers_units: Optional[List[Dict]]
    references: Optional[List[str]]
    source_page: Optional[int]
    section_path: Optional[str]
    quote_snippet: Optional[str]
    confidence: float
    extraction_method: str
    
    class Config:
        from_attributes = True

class OutputResponse(BaseModel):
    id: int
    profile_run_id: int
    output_type: str
    title: Optional[str]
    content: str
    content_json: Optional[Dict]
    generated_at: datetime
    
    class Config:
        from_attributes = True

class ProfileRunResponse(BaseModel):
    id: int
    document_id: int
    profile_id: int
    status: str
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    sections_classified: int
    sections_kept: int
    facts_extracted: int
    
    class Config:
        from_attributes = True

class ProfileLibraryResponse(BaseModel):
    id: int
    name: str
    description: str
    profile_type: str
    is_built_in: bool
    is_default: bool
    
    class Config:
        from_attributes = True

class ProcessRequest(BaseModel):
    profile_id: int
    include_partial: bool = True

class ClassifyRequest(BaseModel):
    profile_id: int

class ExtractRequest(BaseModel):
    profile_id: int
    section_ids: Optional[List[int]] = None


# Routes
@app.get("/")
def root():
    return {"message": "Spec Interpreter API", "version": "1.0.0"}

def get_unique_filename(filename: str, db: Session) -> str:
    """
    Generate a unique filename by appending sequential enumeration (2), (3), (4) etc.
    if a file with the same name already exists in the database.
    """
    # Check if exact filename exists
    existing = db.query(PDFDocument).filter(PDFDocument.filename == filename).first()
    if not existing:
        return filename
    
    # Extract base name and extension
    from pathlib import Path
    path_obj = Path(filename)
    stem = path_obj.stem
    suffix = path_obj.suffix
    
    # Remove any existing enumeration pattern from the base name
    # e.g., "document (2)" -> "document"
    import re
    base_stem = re.sub(r'\s*\(\d+\)$', '', stem)
    
    # Find the next available number
    counter = 2
    while True:
        new_filename = f"{base_stem} ({counter}){suffix}"
        existing = db.query(PDFDocument).filter(PDFDocument.filename == new_filename).first()
        if not existing:
            return new_filename
        counter += 1


@app.post("/api/documents/upload", response_model=DocumentResponse)
async def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    """Upload a new PDF document - supports large files (>300MB) via streaming"""
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(400, "Only PDF files are supported")
    
    # Generate unique filename if duplicate exists
    unique_filename = get_unique_filename(file.filename, db)
    
    # Stream large files to disk instead of loading into memory
    chunk_size = 1024 * 1024  # 1MB chunks
    temp_path = Path("./uploads") / f"temp_{datetime.utcnow().timestamp()}_{unique_filename}"
    
    try:
        with open(temp_path, "wb") as f:
            total_size = 0
            while chunk := await file.read(chunk_size):
                f.write(chunk)
                total_size += len(chunk)
        
        # Now process with sanitized filename
        with open(temp_path, "rb") as f:
            content = f.read()
        
        # Pass the unique filename to save_upload so it uses that for storage
        filepath = pdf_processor.save_upload(unique_filename, content)
        
        # Clean up temp file
        temp_path.unlink(missing_ok=True)
        
        # Get page count
        total_pages = pdf_processor.get_page_count(filepath)
        
        # Create database entry
        doc = PDFDocument(
            filename=unique_filename,  # Use the unique (enumerated) filename
            original_path=str(filepath),
            total_pages=total_pages,
            metadata_json={
                "size_bytes": total_size, 
                "safe_filename": filepath.name,
                "original_filename": file.filename  # Keep original in metadata
            }
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)
        
        return doc
    except Exception as e:
        # Clean up on error
        temp_path.unlink(missing_ok=True)
        raise HTTPException(500, f"Upload failed: {str(e)}")

@app.get("/api/documents", response_model=List[DocumentResponse])
def list_documents(db: Session = Depends(get_db)):
    """List all uploaded documents"""
    return db.query(PDFDocument).order_by(PDFDocument.upload_date.desc()).all()

@app.get("/api/documents/{doc_id}")
def get_document(doc_id: int, db: Session = Depends(get_db)):
    """Get document details with chunks and images"""
    doc = db.query(PDFDocument).filter(PDFDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    
    chunks = db.query(DocumentChunk).filter(DocumentChunk.document_id == doc_id).all()
    images = db.query(ExtractedImage).filter(ExtractedImage.document_id == doc_id).all()
    
    return {
        "document": doc,
        "chunks": chunks,
        "images": images
    }

@app.delete("/api/documents/{doc_id}")
def delete_document(doc_id: int, db: Session = Depends(get_db)):
    """Delete a document and all associated data"""
    doc = db.query(PDFDocument).filter(PDFDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    
    # Delete associated files
    try:
        if Path(doc.original_path).exists():
            Path(doc.original_path).unlink()
    except Exception as e:
        print(f"Warning: Could not delete file {doc.original_path}: {e}")
    
    # Delete associated images
    images = db.query(ExtractedImage).filter(ExtractedImage.document_id == doc_id).all()
    for img in images:
        try:
            if Path(img.image_path).exists():
                Path(img.image_path).unlink()
        except Exception as e:
            print(f"Warning: Could not delete image {img.image_path}: {e}")
    
    # Delete from database (cascades to chunks and images)
    db.delete(doc)
    db.commit()
    
    return {"status": "success", "message": "Document deleted"}

class RenameDocumentRequest(BaseModel):
    new_filename: str

@app.put("/api/documents/{doc_id}/rename")
def rename_document(doc_id: int, request: RenameDocumentRequest, db: Session = Depends(get_db)):
    """Rename a document while preserving file extension and ensuring uniqueness"""
    doc = db.query(PDFDocument).filter(PDFDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")

    # Clean and validate the new filename
    new_name = request.new_filename.strip()
    if not new_name:
        raise HTTPException(400, "Filename cannot be empty")

    # Ensure .pdf extension
    if not new_name.lower().endswith('.pdf'):
        new_name += '.pdf'

    # Remove any path traversal characters for security
    new_name = new_name.replace('/', '_').replace('\\', '_')

    # BUG FIX: Check SAME NAME before get_unique_filename() - return unchanged without DB update
    # Use case-insensitive comparison and strip whitespace to handle "cape coral" == "cape coral" scenarios
    if new_name.strip().lower() == doc.filename.strip().lower():
        print(f"[Rename] Same name detected: '{new_name}' == '{doc.filename}', returning unchanged")
        return {
            "status": "success",
            "message": "unchanged",
            "document": doc
        }

    # Generate unique filename if duplicate exists
    unique_filename = get_unique_filename(new_name, db)
    
    # Update the file on disk if it exists
    if Path(doc.original_path).exists():
        try:
            old_path = Path(doc.original_path)
            new_path = old_path.parent / unique_filename
            old_path.rename(new_path)
            doc.original_path = str(new_path)
        except Exception as e:
            print(f"Warning: Could not rename file: {e}")
            # Continue with database update even if file rename fails
    
    # Update metadata
    old_filename = doc.filename
    doc.filename = unique_filename
    
    # Update metadata_json if it exists
    if doc.metadata_json:
        try:
            metadata = json.loads(doc.metadata_json) if isinstance(doc.metadata_json, str) else doc.metadata_json
            metadata['renamed_from'] = old_filename
            doc.metadata_json = json.dumps(metadata)
        except:
            pass
    
    db.commit()
    db.refresh(doc)
    
    return {
        "status": "success",
        "message": "Document renamed successfully",
        "document": doc
    }

@app.post("/api/documents/{doc_id}/process")
async def process_document(
    doc_id: int, 
    profile_id: Optional[int] = None,
    db: Session = Depends(get_db)
):
    """Process a document: extract chunks and images, optionally using a profile"""
    doc = db.query(PDFDocument).filter(PDFDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    
    settings = get_or_create_settings(db)
    filepath = Path(doc.original_path)
    
    # Load profile if specified
    profile = None
    if profile_id:
        profile = db.query(ProcessingProfile).filter(ProcessingProfile.id == profile_id).first()
    
    # Clear existing chunks (and their skip status)
    db.query(DocumentChunk).filter(DocumentChunk.document_id == doc_id).delete()
    
    # Extract chunks based on strategy
    if settings.chunking_strategy == "headers":
        sections = pdf_processor.extract_text_with_structure(
            filepath, 
            header_threshold=settings.header_font_size_threshold
        )
    else:
        sections = pdf_processor.chunk_by_pages(filepath)
    
    # Apply max chunk size using token-based splitting
    # max_chunk_size is now in tokens, not characters
    max_chunk_tokens = settings.max_chunk_size if settings.max_chunk_size else 4000
    max_context_tokens = settings.max_context_tokens if settings.max_context_tokens else 4096
    # Use the smaller of max_chunk_size and max_context_tokens (minus buffer for prompt)
    effective_max_tokens = min(max_chunk_tokens, max_context_tokens - 500)
    if effective_max_tokens < 500:
        effective_max_tokens = max_chunk_tokens
    
    sections = pdf_processor.apply_max_chunk_size(sections, effective_max_tokens, buffer_tokens=500)
    
    # Apply min chunk size to merge small chunks (default 500 tokens)
    min_chunk_tokens = settings.min_chunk_tokens if settings.min_chunk_tokens else 500
    sections = pdf_processor.apply_min_chunk_size(sections, min_chunk_tokens)
    
    # Create chunks - NO SKIPPING during document processing
    # Phase 1: All chunks are created regardless of content
    chunks_created = 0
    for idx, section in enumerate(sections):
        chunk = DocumentChunk(
            document_id=doc_id,
            section_title=section["title"],
            content=section["content"],
            page_start=section["page_start"],
            page_end=section["page_end"],
            chunk_index=idx,
            status="ready"  # All chunks start as ready - no skipping
        )
        db.add(chunk)
        chunks_created += 1
    
    # Extract images if enabled
    images_created = 0
    if settings.extract_images:
        db.query(ExtractedImage).filter(ExtractedImage.document_id == doc_id).delete()
        images = pdf_processor.extract_images(filepath, doc_id, ocr_enabled=settings.ocr_enabled == 1)
        
        for img_data in images:
            # Check if image should be omitted based on profile
            if profile and profile.filter_images:
                omit_keywords = [k.strip().lower() for k in profile.omit_keywords.split(",") if k.strip()]
                ocr_text_lower = (img_data.get("ocr_text") or "").lower()
                if any(kw in ocr_text_lower for kw in omit_keywords):
                    continue
            
            img = ExtractedImage(
                document_id=doc_id,
                page_number=img_data["page_number"],
                image_path=img_data["image_path"],
                ocr_text=img_data["ocr_text"]
            )
            db.add(img)
            images_created += 1
    
    db.commit()
    
    return {
        "status": "success", 
        "chunks_created": chunks_created,
        "images_created": images_created,
        "total_sections": len(sections),
        "profile_used": profile.name if profile else None
    }

@app.post("/api/chunks/{chunk_id}/summarize")
async def summarize_chunk(
    chunk_id: int, 
    profile_id: Optional[int] = None,
    db: Session = Depends(get_db)
):
    """Generate or regenerate summary for a chunk, optionally using a profile's prompt template"""
    chunk = db.query(DocumentChunk).filter(DocumentChunk.id == chunk_id).first()
    if not chunk:
        raise HTTPException(404, "Chunk not found")
    
    settings = get_or_create_settings(db)
    settings = resolve_settings_with_presets(settings)
    client = AIClient(settings)
    
    # Load profile and use its custom prompt template and temperature if available
    custom_prompt = None
    custom_temp = None
    if profile_id:
        profile = db.query(ProcessingProfile).filter(ProcessingProfile.id == profile_id).first()
        if profile:
            if profile.prompt_template:
                custom_prompt = profile.prompt_template
            if profile.temperature is not None:
                custom_temp = profile.temperature
    
    summary = await client.summarize_chunk(chunk.content, chunk.section_title or "", custom_prompt, custom_temp)
    
    # Use section title or fallback instead of AI-generated title
    chunk.title = chunk.section_title or "Untitled"
    
    chunk.summary = summary
    chunk.summary_generated_at = datetime.utcnow()
    db.commit()
    
    return {"summary": summary, "title": chunk.title}

@app.post("/api/documents/{doc_id}/summarize-all", response_model=CreateJobResponse)
async def summarize_all_chunks(
    doc_id: int, 
    profile_id: Optional[int] = None,
    db: Session = Depends(get_db)
):
    """Summarize all chunks in a document, optionally using a processing profile - Creates a background job"""
    chunks = db.query(DocumentChunk).filter(DocumentChunk.document_id == doc_id).all()
    if not chunks:
        raise HTTPException(400, "No chunks found for this document")
    
    # Check if document exists
    doc = db.query(PDFDocument).filter(PDFDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    
    # Create a new job
    job = SummarizationJob(
        document_id=doc_id,
        profile_id=profile_id,
        status='queued',
        total_chunks=len(chunks)
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    
    # Add job to queue
    if doc_id not in job_queues:
        job_queues[doc_id] = {'running': False, 'queue': []}
    
    job_queues[doc_id]['queue'].append({
        'id': job.id,
        'document_id': doc_id,
        'profile_id': profile_id
    })
    
    # Start background processing if not already running for this document
    if not job_queues[doc_id]['running']:
        job_queues[doc_id]['running'] = True
        task = asyncio.create_task(process_job_queue(doc_id))
        background_tasks[doc_id] = task
    
    return {
        "job_id": job.id,
        "status": "queued",
        "message": "Summarization job created and queued"
    }

@app.post("/api/documents/{doc_id}/summarize-cancel")
async def cancel_summarization(doc_id: int):
    """Cancel an ongoing batch summarization for a document"""
    if doc_id in active_summarizations:
        active_summarizations[doc_id]['cancelled'] = True
        return {"status": "success", "message": "Summarization cancellation requested"}
    else:
        return {"status": "not_found", "message": "No active summarization found for this document"}

@app.get("/api/documents/{doc_id}/summarize-progress")
async def get_summarization_progress(doc_id: int):
    """Get progress of ongoing immediate summarization for a document"""
    print(f"[ProgressEndpoint] doc_id={doc_id}, active_summarizations keys={list(active_summarizations.keys())}")
    if doc_id in active_summarizations:
        state = active_summarizations[doc_id]
        response = {
            "status": "active",
            "progress": state.get('progress', 0),
            "current_profile": state.get('current_profile'),
            "total_profiles": state.get('total_profiles', 1),
            "current_profile_index": state.get('current_profile_index', 0),
            "current_step": state.get('current_step', 'processing'),
            "queued_profiles": state.get('queued_profiles', []),
            "preview": state.get('preview', '')  # Live streaming preview
        }
        print(f"[ProgressEndpoint] Returning active state: progress={response['progress']}, profile={response['current_profile']}")
        return response
    else:
        print(f"[ProgressEndpoint] No active summarization found for doc_id={doc_id}")
        return {"status": "not_found", "message": "No active summarization found for this document"}

# Job management endpoints
def detect_stuck_jobs(db: Session) -> List[SummarizationJob]:
    """Detect jobs that appear to be stuck (no progress for MAX_STUCK_MINUTES)."""
    from datetime import datetime, timedelta
    
    stuck_jobs = []
    running_jobs = db.query(SummarizationJob).filter(SummarizationJob.status == 'running').all()
    
    for job in running_jobs:
        # Check heartbeat first
        if job.id in job_heartbeats:
            last_update = job_heartbeats[job.id]['last_update']
            if datetime.utcnow() - last_update > timedelta(minutes=MAX_STUCK_MINUTES):
                stuck_jobs.append(job)
                continue
        
        # Also check based on job started_at time if no heartbeat
        if job.started_at:
            if datetime.utcnow() - job.started_at > timedelta(minutes=MAX_STUCK_MINUTES * 2):
                # Job running for > 10 minutes with no progress update
                stuck_jobs.append(job)
    
    return stuck_jobs

@app.get("/api/jobs/active", response_model=List[JobResponse])
def get_active_jobs(db: Session = Depends(get_db)):
    """Get all active (queued, running) summarization jobs"""
    # First detect and mark stuck jobs
    stuck = detect_stuck_jobs(db)
    for job in stuck:
        print(f"[JobMonitor] Detected stuck job {job.id}, marking as failed")
        job.status = 'failed'
        job.error_message = f"Job stuck - no progress for {MAX_STUCK_MINUTES} minutes"
        job.completed_at = datetime.utcnow()
    if stuck:
        db.commit()
    
    jobs = db.query(SummarizationJob).filter(
        SummarizationJob.status.in_(['queued', 'running'])
    ).order_by(SummarizationJob.created_at.desc()).all()
    return jobs

@app.get("/api/jobs/{job_id}", response_model=JobResponse)
def get_job_status(job_id: int, db: Session = Depends(get_db)):
    """Get status and progress of a specific job"""
    job = db.query(SummarizationJob).filter(SummarizationJob.id == job_id).first()
    if not job:
        raise HTTPException(404, "Job not found")
    return job

@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: int, db: Session = Depends(get_db)):
    """Cancel a queued or running job"""
    job = db.query(SummarizationJob).filter(SummarizationJob.id == job_id).first()
    if not job:
        raise HTTPException(404, "Job not found")
    
    if job.status not in ['queued', 'running']:
        raise HTTPException(400, f"Cannot cancel job with status: {job.status}")
    
    job.status = 'cancelled'
    job.completed_at = datetime.utcnow()
    db.commit()
    
    # Also update the active_summarizations if this is a running job
    if job.document_id in active_summarizations:
        active_summarizations[job.document_id]['cancelled'] = True
    
    return {"status": "success", "message": "Job cancelled"}

@app.get("/api/settings", response_model=SettingsResponse)
def get_settings(db: Session = Depends(get_db)):
    """Get current settings with effective temperature enforced for kimi-k2.5"""
    settings = get_or_create_settings(db)
    settings = resolve_settings_with_presets(settings)
    
    # Enforce temperature=1.0 for kimi-k2.5 model regardless of database setting
    # This ensures the API returns the actual temperature that will be used
    if settings.api_model == "kimi-k2.5":
        settings.temperature = 1.0
    
    return settings

@app.put("/api/settings")
def update_settings(settings_update: SettingsUpdate, db: Session = Depends(get_db)):
    """Update settings"""
    settings = get_or_create_settings(db)
    
    for field, value in settings_update.dict(exclude_unset=True).items():
        setattr(settings, field, value)
    
    db.commit()
    db.refresh(settings)
    return settings

@app.post("/api/settings/test-api")
async def test_api_connection(
    url: Optional[str] = None,
    key: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Test AI API connection - uses provided url/key or falls back to saved settings"""
    settings = get_or_create_settings(db)
    settings = resolve_settings_with_presets(settings)
    
    # Use provided values or fall back to saved settings (presets already applied)
    test_url = url or settings.api_url
    test_key = key if key is not None else settings.api_key
    
    # Create temporary client with resolved settings
    client = AIClient(settings)
    client.base_url = test_url.rstrip("/")
    client.api_key = test_key
    result = await client.test_connection()
    return result

# Known models for cloud providers (no API query needed)
KNOWN_MODELS = {
    "moonshot": ["kimi-k2.5", "moonshot-v1-128k", "moonshot-v1-32k", "moonshot-v1-8k"],
    "openai": ["gpt-4", "gpt-4-turbo", "gpt-3.5-turbo"],
    "anthropic": ["claude-3-opus-20240229", "claude-3-sonnet-20240229", "claude-3-haiku-20240307"],
}

@app.get("/api/models")
async def get_available_models(
    url: Optional[str] = None,
    key: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Fetch available models - only queries API for local providers like LMStudio"""
    settings = get_or_create_settings(db)
    
    # Use provided URL/key or fall back to saved settings
    base_url = (url or settings.api_url).rstrip("/")
    api_key = key or settings.api_key
    
    # Detect provider from URL
    provider = None
    is_local = False
    if "moonshot" in base_url.lower():
        provider = "moonshot"
    elif "openai" in base_url.lower():
        provider = "openai"
    elif "anthropic" in base_url.lower():
        provider = "anthropic"
    elif is_local_or_lan_url(base_url):
        provider = "local"
        is_local = True
    
    # For cloud providers, return known models (don't query API)
    if provider and not is_local:
        return {"success": True, "models": KNOWN_MODELS.get(provider, []), "source": "known"}
    
    # For local providers (LMStudio), try to fetch from /models endpoint
    try:
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{base_url}/models",
                headers=headers,
                timeout=5.0
            )
            response.raise_for_status()
            data = response.json()
            
            # Extract model IDs from various API formats
            models = []
            if "data" in data:
                models = [m["id"] for m in data["data"] if "id" in m]
            elif "models" in data:
                models = [m["id"] for m in data["models"] if "id" in m]
            
            return {"success": True, "models": sorted(models), "source": "api"}
    except httpx.ConnectError:
        # Connection failed - AI provider not running
        return {
            "success": True,  # Return success=true so frontend doesn't show error
            "models": ["local-model"],  # Default fallback model
            "source": "fallback",
            "warning": f"Could not connect to AI provider at {base_url}. Is LMStudio/Ollama running?"
        }
    except Exception as e:
        return {"success": True, "models": ["local-model"], "source": "fallback", "warning": str(e)}

@app.get("/api/presets")
def get_presets():
    """Get available API presets"""
    return AIClient.PRESETS

# Profile API Endpoints

@app.get("/api/profiles/library", response_model=List[ProfileLibraryResponse])
def get_profile_library(
    profile_type: Optional[str] = None,
    include_custom: bool = True,
    db: Session = Depends(get_db)
):
    """Get the default profile library (built-in profiles)."""
    query = db.query(ProcessingProfile).filter(ProcessingProfile.is_built_in == True)
    
    if profile_type:
        query = query.filter(ProcessingProfile.profile_type == profile_type)
    
    if include_custom:
        # Also include user-created profiles
        query = db.query(ProcessingProfile).filter(
            (ProcessingProfile.is_built_in == True) | 
            (ProcessingProfile.is_built_in == False)
        )
    
    profiles = query.order_by(ProcessingProfile.is_built_in.desc(), ProcessingProfile.name).all()
    
    result = []
    for p in profiles:
        result.append({
            "id": p.id,
            "name": p.name,
            "description": p.description or "",
            "profile_type": p.profile_type or "custom",
            "is_built_in": p.is_built_in or False,
            "is_default": p.is_default or False
        })
    
    return result


@app.get("/api/profiles", response_model=List[ProfileResponse])
def list_profiles(db: Session = Depends(get_db)):
    """List all processing profiles"""
    return db.query(ProcessingProfile).order_by(ProcessingProfile.name).all()

@app.post("/api/profiles", response_model=ProfileResponse)
def create_profile(profile: ProfileCreate, db: Session = Depends(get_db)):
    """Create a new processing profile"""
    db_profile = ProcessingProfile(**profile.dict())
    db.add(db_profile)
    db.commit()
    db.refresh(db_profile)
    return db_profile

@app.get("/api/profiles/{profile_id}", response_model=ProfileResponse)
def get_profile(profile_id: int, db: Session = Depends(get_db)):
    """Get a specific profile"""
    profile = db.query(ProcessingProfile).filter(ProcessingProfile.id == profile_id).first()
    if not profile:
        raise HTTPException(404, "Profile not found")
    return profile

@app.put("/api/profiles/{profile_id}", response_model=ProfileResponse)
def update_profile(profile_id: int, profile_update: ProfileUpdate, db: Session = Depends(get_db)):
    """Update a processing profile"""
    profile = db.query(ProcessingProfile).filter(ProcessingProfile.id == profile_id).first()
    if not profile:
        raise HTTPException(404, "Profile not found")
    
    for field, value in profile_update.dict(exclude_unset=True).items():
        setattr(profile, field, value)
    
    db.commit()
    db.refresh(profile)
    return profile

@app.delete("/api/profiles/{profile_id}")
def delete_profile(profile_id: int, db: Session = Depends(get_db)):
    """Delete a processing profile"""
    profile = db.query(ProcessingProfile).filter(ProcessingProfile.id == profile_id).first()
    if not profile:
        raise HTTPException(404, "Profile not found")
    
    db.delete(profile)
    db.commit()
    return {"status": "success", "message": "Profile deleted"}

# Document Summary Endpoints
@app.get("/api/documents/{doc_id}/summaries", response_model=List[DocumentSummaryResponse])
def get_document_summaries(doc_id: int, db: Session = Depends(get_db)):
    """Get all document-level summaries (includes both v1 summaries and v2 pipeline outputs)"""
    doc = db.query(PDFDocument).filter(PDFDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    
    summaries = db.query(DocumentSummary).filter(DocumentSummary.document_id == doc_id).all()
    
    # If no traditional summaries, check for v2 pipeline outputs and convert them
    if not summaries:
        # Get completed profile runs for this document
        runs = db.query(ProfileRun).filter(
            ProfileRun.document_id == doc_id,
            ProfileRun.status == "completed"
        ).all()
        
        for run in runs:
            # Get outputs for this run
            outputs = db.query(ProfileOutput).filter(
                ProfileOutput.profile_run_id == run.id
            ).all()
            
            if outputs:
                # Combine outputs into summary text
                summary_text_parts = []
                for output in outputs:
                    summary_text_parts.append(f"## {output.title}\n\n{output.content}")
                summary_text = "\n\n".join(summary_text_parts)
                
                # Get profile name
                profile_name = "General"
                if run.profile_id:
                    profile = db.query(ProcessingProfile).filter(
                        ProcessingProfile.id == run.profile_id
                    ).first()
                    if profile:
                        profile_name = profile.name
                
                # Create a DocumentSummary-like response
                # Get actual chunk counts from document
                total_chunks = db.query(DocumentChunk).filter(DocumentChunk.document_id == doc_id).count()
                # For chunks_summarized, use the lesser of sections_kept and total_chunks
                # This prevents impossible counts like "6641 of 154 chunks"
                # sections_kept should never exceed total_chunks since sections are created from chunks
                chunks_summarized = min(run.sections_kept or 0, total_chunks)
                summaries.append({
                    "id": f"run_{run.id}",  # Use run_id as identifier
                    "document_id": doc_id,
                    "profile_id": run.profile_id,
                    "profile_name": profile_name,
                    "summary_text": summary_text,
                    "chunks_summarized": chunks_summarized,
                    "total_chunks": total_chunks,
                    "created_at": run.completed_at
                })
    
    return summaries

async def _generate_profile_summary(
    doc_id: int,
    profile_id: Optional[int],
    chunks: List[DocumentChunk],
    settings: AppSettings,
    db_session_factory,
    is_cancelled_fn=None,
    progress_fn=None,
    preview_fn=None
):
    """Generate a single document summary for a specific profile with granular progress tracking.
    
    Progress stages:
    - 0%: Starting
    - 10%: Loading profile and settings
    - 20%: Filtering chunks (if profile specified)
    - 30-70%: Building document content (progress per chunk)
    - 80%: Preparing AI prompt
    - 90-99%: Generating summary (streaming AI call with preview)
    - 100%: Saving to database
    
    Args:
        preview_fn: Callback function(text: str) to update streaming preview
    """
    # Create a new db session for this async task
    db = db_session_factory()
    try:
        client = AIClient(settings)

        profile = None
        if profile_id:
            profile = db.query(ProcessingProfile).filter(ProcessingProfile.id == profile_id).first()
            if not profile:
                return {"profile_id": profile_id, "error": "Profile not found"}

        # Check cancellation before DB operations
        if is_cancelled_fn and is_cancelled_fn():
            return {"profile_id": profile_id, "error": "Cancelled"}

        # Delete existing summary for this profile if exists
        existing = db.query(DocumentSummary).filter(
            DocumentSummary.document_id == doc_id,
            DocumentSummary.profile_id == profile_id
        ).first()
        if existing:
            db.delete(existing)
            db.commit()

        # Check cancellation after DB operations
        if is_cancelled_fn and is_cancelled_fn():
            return {"profile_id": profile_id, "error": "Cancelled"}

        # Apply profile filters if specified
        relevant_chunks = chunks
        if profile and profile.filter_chunks:
            # Check emphasize keywords first - they take precedence over omit keywords
            emphasize_keywords = [k.strip().lower() for k in profile.emphasize_keywords.split(",") if k.strip()]
            omit_keywords = [k.strip().lower() for k in profile.omit_keywords.split(",") if k.strip()]
            
            relevant_chunks = []
            for c in chunks:
                content_lower = c.content.lower()
                # If matches emphasize keywords, keep it (don't check omit)
                if emphasize_keywords and any(kw in content_lower for kw in emphasize_keywords):
                    relevant_chunks.append(c)
                # Otherwise, only keep if it doesn't match omit keywords
                elif not any(kw in content_lower for kw in omit_keywords):
                    relevant_chunks.append(c)
        
        # Build context with emphasis keywords if specified
        profile_context = ""
        if profile and profile.emphasize_keywords:
            emphasize_list = [k.strip() for k in profile.emphasize_keywords.split(",") if k.strip()]
            profile_context = f"\n\nFocus on these topics: {', '.join(emphasize_list)}"
        
        if profile and profile.context_clues:
            profile_context += f"\n\nAdditional context: {profile.context_clues}"
        
        # Stage 30-70%: Building document content with per-chunk progress
        def format_chunk_content(c):
            section = c.section_title or f"Section {c.chunk_index + 1}"
            return f"## {section}\n\n{c.content}"
        
        # Build document content incrementally with progress updates
        total_relevant = len(relevant_chunks)
        chunk_contents = []
        for idx, chunk in enumerate(relevant_chunks):
            chunk_contents.append(format_chunk_content(chunk))
            
            # Update progress every chunk or every few chunks for large documents
            # Progress range: 0% to 30% for building content
            if progress_fn and (idx % max(1, total_relevant // 20) == 0 or idx == total_relevant - 1):
                build_progress = int((idx + 1) / total_relevant * 30) if total_relevant > 0 else 30
                progress_fn(build_progress, "building_content", {
                    "chunk_index": idx + 1,
                    "total_chunks": total_relevant
                })
            
            # Check cancellation periodically
            if is_cancelled_fn and is_cancelled_fn() and idx % 10 == 0:
                return {"profile_id": profile_id, "error": "Cancelled"}
        
        full_document_text = "\n\n".join(chunk_contents)

        # Generate document-level summary from FULL CONTENT
        try:
            # Check document size and truncate if needed for context window
            max_chars = settings.max_context_tokens * 4 if settings.max_context_tokens else 120000  # ~30k tokens
            if len(full_document_text) > max_chars:
                full_document_text = full_document_text[:max_chars] + "\n\n[Document truncated due to length...]"
            
            doc_summary_prompt = f"""Please provide a comprehensive summary of the following document. This summary should cover the ENTIRE document content, synthesizing the key points, main themes, important details, and overall structure.
{profile_context}

FULL DOCUMENT CONTENT:
{full_document_text}

Please provide a comprehensive document summary with the following structure:
1. **Overview** - Brief description of what this document is about
2. **Key Topics/Themes** - Main subjects covered
3. **Important Details** - Critical information, specifications, or findings
4. **Structure** - How the document is organized
5. **Conclusions/Takeaways** - Final thoughts or action items

Make this summary thorough and representative of the complete document.
"""

            # Check cancellation before AI call
            if is_cancelled_fn and is_cancelled_fn():
                return {"profile_id": profile_id, "error": "Cancelled"}

            # Stage: Generating summary (AI call) - progress based on tokens received
            summary = ""
            token_count = 0
            max_tokens = settings.max_summary_tokens or 2000
            
            async for token, is_complete, full_text in client.summarize_chunk_streaming(
                doc_summary_prompt, 
                "Complete Document Summary"
            ):
                # Check for cancellation
                if is_cancelled_fn and is_cancelled_fn():
                    return {"profile_id": profile_id, "error": "Cancelled"}
                
                if is_complete:
                    summary = full_text
                    break
                else:
                    token_count += 1
                    
                    # Progress: 30% at start, scales to 95% based on max_tokens
                    progress_ratio = min(token_count / max_tokens, 0.95)
                    progress_percent = int(30 + (progress_ratio * 65))
                    progress_fn(progress_percent, "generating_summary")
            
            # Final preview update with complete text
            if preview_fn:
                preview_fn(summary[:200] + "..." if len(summary) > 200 else summary)

            # Check cancellation after AI call completes
            if is_cancelled_fn and is_cancelled_fn():
                return {"profile_id": profile_id, "error": "Cancelled"}

            # Stage 100%: Saving to database
            if progress_fn:
                progress_fn(100, "saving")

            # Save document summary
            doc_summary = DocumentSummary(
                document_id=doc_id,
                profile_id=profile_id,
                profile_name=profile.name if profile else "General",
                summary_text=summary,
                chunks_summarized=len(relevant_chunks),
                total_chunks=len(chunks)
            )
            db.add(doc_summary)
            db.commit()

            return {
                "profile_id": profile_id,
                "profile_name": profile.name if profile else "General",
                "chunks_used": len(relevant_chunks),
                "total_chunks": len(chunks),
                "summary_created": True
            }
            
        except Exception as e:
            return {
                "profile_id": profile_id,
                "profile_name": profile.name if profile else "General",
                "error": str(e)
            }
    finally:
        db.close()


@app.post("/api/documents/{doc_id}/summarize-document")
async def summarize_document(
    doc_id: int,
    profile_ids: List[str] = Query(default=[]),  # Accept as strings to handle empty values
    db: Session = Depends(get_db)
):
    """
    Create document-level summaries using FULL DOCUMENT CONTENT (not just chunk summaries).
    Supports multiple profiles - creates one summary per profile IN PARALLEL.
    """
    print(f"[SummarizeDocument] START doc_id={doc_id}, raw profile_ids={profile_ids}")
    doc = db.query(PDFDocument).filter(PDFDocument.id == doc_id).first()
    if not doc:
        print(f"[SummarizeDocument] Document {doc_id} not found")
        raise HTTPException(404, "Document not found")

    # Get all chunks - we'll use the FULL CONTENT, not summaries
    chunks = db.query(DocumentChunk).filter(DocumentChunk.document_id == doc_id).order_by(DocumentChunk.chunk_index).all()
    if not chunks:
        raise HTTPException(400, "Document has no chunks. Process it first.")

    settings = get_or_create_settings(db)
    settings = resolve_settings_with_presets(settings)

    # Parse and validate profile_ids, handling empty strings and "null" values
    valid_profile_ids = []
    for pid_str in profile_ids:
        pid_str = pid_str.strip() if pid_str else ""
        if pid_str == "" or pid_str.lower() == "null" or pid_str.lower() == "none":
            valid_profile_ids.append(None)  # General summary
        elif pid_str.isdigit():
            valid_profile_ids.append(int(pid_str))
        # Skip invalid values

    # If no valid profiles specified, create one general summary
    if not valid_profile_ids:
        valid_profile_ids = [None]  # Process once with no profile

    profile_ids = valid_profile_ids

    # Get profile names for progress tracking
    profile_names = []
    for pid in profile_ids:
        if pid is None:
            profile_names.append("General")
        else:
            profile = db.query(ProcessingProfile).filter(ProcessingProfile.id == pid).first()
            profile_names.append(profile.name if profile else f"Profile {pid}")

    # Register this summarization for cancellation and progress tracking
    cancel_state = {
        'cancelled': False,
        'progress': 0,
        'current_profile': profile_names[0] if profile_names else None,
        'total_profiles': len(profile_ids),
        'current_profile_index': 0,
        'current_step': 'preparing',
        'queued_profiles': profile_names[1:] if len(profile_names) > 1 else [],
        'preview': ''  # Live streaming preview of AI output
    }
    active_summarizations[doc_id] = cancel_state
    print(f"[SummarizeDocument] Registered in active_summarizations: doc_id={doc_id}, profiles={profile_names}, total_profiles={len(profile_ids)}")

    def is_cancelled():
        return cancel_state['cancelled']

    def update_progress(profile_index, step, progress_percent):
        """Update progress state"""
        cancel_state['current_profile_index'] = profile_index
        cancel_state['current_profile'] = profile_names[profile_index] if profile_index < len(profile_names) else None
        cancel_state['current_step'] = step
        cancel_state['progress'] = progress_percent
        # Update queued profiles - all profiles after current
        cancel_state['queued_profiles'] = profile_names[profile_index + 1:] if profile_index + 1 < len(profile_names) else []
        print(f"[SummarizeDocument] Progress updated: doc_id={doc_id}, profile={cancel_state['current_profile']}, step={step}, progress={progress_percent}%")
    
    def update_preview(text: str):
        """Update the streaming preview text"""
        cancel_state['preview'] = text
        # Keep preview at reasonable length for API responses
        if len(cancel_state['preview']) > 500:
            cancel_state['preview'] = '...' + cancel_state['preview'][-497:]

    try:
        # FIX: Process profiles SEQUENTIALLY instead of in parallel
        # This ensures progress bar updates correctly and shows actual progression
        processed_results = []
        
        for i, pid in enumerate(profile_ids):
            # Check for cancellation before starting this profile
            if is_cancelled():
                print(f"[Summarize] Cancelled before processing profile {profile_names[i]}")
                processed_results.append({"profile_id": pid, "error": "Cancelled"})
                break
            
            # Update progress - starting this profile (progress based on profiles completed)
            progress_percent = int((i / len(profile_ids)) * 100)
            update_progress(i, 'summarizing', progress_percent)
            print(f"[Summarize] Starting profile {i+1}/{len(profile_ids)}: {profile_names[i]} ({progress_percent}%)")
            
            # Small delay to ensure frontend polls pick up the state change
            await asyncio.sleep(0.1)
            
            # Create progress and preview callbacks for this profile
            def report_profile_progress(percent: int, stage: str, metadata: dict = None):
                # Pass through progress directly from _generate_profile_summary
                update_progress(i, stage, percent)
                print(f"[Summarize] Profile {profile_names[i]} stage '{stage}': {percent}%")
            
            # Process this profile with preview callback
            result = await _generate_profile_summary(
                doc_id, pid, chunks, settings, SessionLocal, 
                is_cancelled, report_profile_progress, update_preview
            )
            
            if isinstance(result, Exception):
                processed_results.append({"profile_id": pid, "error": str(result)})
            else:
                processed_results.append(result)
            
            # Update progress - this profile completed
            progress_percent = int(((i + 1) / len(profile_ids)) * 100)
            update_progress(i, 'completed', progress_percent)
            print(f"[Summarize] Completed profile {i+1}/{len(profile_ids)}: {profile_names[i]} ({progress_percent}%)")
            
            # Small delay between profiles for progress polling
            if i < len(profile_ids) - 1:
                await asyncio.sleep(0.2)
        
        # Final progress update
        update_progress(len(profile_ids) - 1, 'completed', 100)

        return {
            "document_id": doc_id,
            "summaries_created": len([r for r in processed_results if r.get("summary_created")]),
            "results": processed_results
        }
    finally:
        # Clean up cancellation tracking
        print(f"[SummarizeDocument] FINALLY block running for doc_id={doc_id}")
        if doc_id in active_summarizations:
            print(f"[SummarizeDocument] Cleaning up active_summarizations for doc_id={doc_id}")
            del active_summarizations[doc_id]
        print(f"[SummarizeDocument] END doc_id={doc_id}")

@app.delete("/api/summaries")
def delete_document_summary(
    id: str = Query(..., description="Summary ID (integer or run_X format)"),
    db: Session = Depends(get_db)
):
    """Delete a document-level summary"""
    if id.startswith('run_'):
        # Handle v2 pipeline run ID (e.g., "run_1")
        try:
            run_id = int(id.split('_')[1])
        except (IndexError, ValueError):
            raise HTTPException(400, "Invalid run ID format")
        
        run = db.query(ProfileRun).filter(ProfileRun.id == run_id).first()
        if not run:
            raise HTTPException(404, "Summary not found")
        
        db.delete(run)
        db.commit()
    else:
        # Handle integer ID (legacy DocumentSummary)
        try:
            int_id = int(id)
        except ValueError:
            raise HTTPException(400, "Invalid summary ID")
        
        summary = db.query(DocumentSummary).filter(DocumentSummary.id == int_id).first()
        if not summary:
            raise HTTPException(404, "Summary not found")
        
        db.delete(summary)
        db.commit()
    
    return {"status": "success", "message": "Summary deleted"}


@app.get("/api/documents/{doc_id}/summaries/check")
def check_existing_summaries(
    doc_id: int,
    profile_ids: str = Query(default=""),  # Comma-separated list
    db: Session = Depends(get_db)
):
    """Check which profiles already have summaries for this document"""
    doc = db.query(PDFDocument).filter(PDFDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    
    result = {
        "document_id": doc_id,
        "existing_summaries": [],
        "missing_profiles": []
    }
    
    if not profile_ids:
        # Check if any general summary exists (no profile)
        existing = db.query(DocumentSummary).filter(
            DocumentSummary.document_id == doc_id,
            DocumentSummary.profile_id.is_(None)
        ).first()
        if existing:
            result["existing_summaries"].append({
                "profile_id": None,
                "profile_name": "General",
                "summary_id": existing.id,
                "created_at": existing.created_at.isoformat()
            })
        else:
            result["missing_profiles"].append(None)
    else:
        # Parse profile IDs
        pids = [int(pid) for pid in profile_ids.split(",") if pid.strip()]
        
        for pid in pids:
            existing = db.query(DocumentSummary).filter(
                DocumentSummary.document_id == doc_id,
                DocumentSummary.profile_id == pid
            ).first()
            
            if existing:
                result["existing_summaries"].append({
                    "profile_id": pid,
                    "profile_name": existing.profile_name,
                    "summary_id": existing.id,
                    "created_at": existing.created_at.isoformat()
                })
            else:
                result["missing_profiles"].append(pid)
    
    return result


@app.get("/api/summaries/{summary_id}/export")
def export_summary(
    summary_id: str,
    format: str = Query(default="txt", regex="^(txt|md)$"),
    db: Session = Depends(get_db)
):
    """Export a summary as a downloadable text or markdown file.
    
    Args:
        summary_id: The summary ID (integer or run_X format)
        format: Export format - 'txt' or 'md' (default: txt)
    """
    from fastapi.responses import PlainTextResponse
    import re
    
    summary_text = None
    profile_name = "Summary"
    created_at = None
    
    # Handle run_X format (v2 pipeline outputs)
    if summary_id.startswith('run_'):
        try:
            run_id = int(summary_id.split('_')[1])
        except (IndexError, ValueError):
            raise HTTPException(400, "Invalid run ID format")
        
        run = db.query(ProfileRun).filter(ProfileRun.id == run_id).first()
        if not run:
            raise HTTPException(404, "Summary not found")
        
        # Get outputs for this run
        outputs = db.query(ProfileOutput).filter(
            ProfileOutput.profile_run_id == run.id
        ).all()
        
        if outputs:
            # Combine outputs into summary text
            summary_text_parts = []
            for output in outputs:
                summary_text_parts.append(f"## {output.title}\n\n{output.content}")
            summary_text = "\n\n".join(summary_text_parts)
        
        # Get profile name
        if run.profile_id:
            profile = db.query(ProcessingProfile).filter(
                ProcessingProfile.id == run.profile_id
            ).first()
            if profile:
                profile_name = profile.name
        
        created_at = run.completed_at
    else:
        # Handle integer ID (legacy DocumentSummary)
        try:
            int_id = int(summary_id)
        except ValueError:
            raise HTTPException(400, "Invalid summary ID")
        
        summary = db.query(DocumentSummary).filter(DocumentSummary.id == int_id).first()
        if not summary:
            raise HTTPException(404, "Summary not found")
        
        summary_text = summary.summary_text
        profile_name = summary.profile_name or "Summary"
        created_at = summary.created_at
    
    if not summary_text:
        raise HTTPException(404, "Summary content not found")
    
    # Format the export content
    # Create header with metadata
    header_lines = [
        f"{'=' * 60}",
        f"  Document Summary: {profile_name}",
        f"  Generated: {created_at.strftime('%Y-%m-%d %H:%M:%S') if created_at else 'Unknown'}",
        f"{'=' * 60}",
        "",
    ]
    
    # Convert markdown-style headers to a more readable format for .txt
    if format == "txt":
        # Replace markdown headers with styled text
        formatted_text = summary_text
        # Convert ## headers to UPPERCASE with underline
        formatted_text = re.sub(r'^##\s+(.+)$', lambda m: f"\n{m.group(1).upper()}\n{'=' * len(m.group(1))}", formatted_text, flags=re.MULTILINE)
        # Convert **bold** to UPPERCASE (since we can't do real bold in txt)
        formatted_text = re.sub(r'\*\*(.+?)\*\*', lambda m: m.group(1).upper(), formatted_text)
        # Convert # headers (h1) to bigger emphasis
        formatted_text = re.sub(r'^#\s+(.+)$', lambda m: f"\n{'=' * 60}\n{m.group(1).upper()}\n{'=' * 60}", formatted_text, flags=re.MULTILINE)
        
        content = "\n".join(header_lines) + "\n" + formatted_text
        content_type = "text/plain; charset=utf-8"
        file_extension = "txt"
    else:
        # Markdown format - keep original markdown formatting
        header_md = [
            "---",
            f"title: Document Summary - {profile_name}",
            f"date: {created_at.isoformat() if created_at else ''}",
            "---",
            "",
        ]
        content = "\n".join(header_md) + "\n" + summary_text
        content_type = "text/markdown; charset=utf-8"
        file_extension = "md"
    
    # Create safe filename
    safe_name = re.sub(r'[^\w\s-]', '', profile_name).strip().replace(' ', '_')
    filename = f"{safe_name}_Summary.{file_extension}"
    
    from fastapi.responses import Response
    return Response(
        content=content,
        media_type=content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        }
    )


# ============== NEW SPEC-INTERPRETER V2 ENDPOINTS ==============
# These endpoints implement the extract-first architecture with classification,
# fact extraction, and multi-view output generation


# ----- Section Classification Endpoints -----

@app.post("/api/documents/{doc_id}/classify")
async def classify_document_sections(
    doc_id: int,
    request: ClassifyRequest,
    db: Session = Depends(get_db)
):
    """Classify document sections using a processing profile.
    
    Returns YES/PARTIAL/NO decisions for each section based on profile setpoints.
    """
    # Verify document exists
    doc = db.query(PDFDocument).filter(PDFDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    
    # Get profile
    profile = db.query(ProcessingProfile).filter(ProcessingProfile.id == request.profile_id).first()
    if not profile:
        raise HTTPException(404, "Profile not found")
    
    # Get document sections (or create from chunks if not exist)
    sections = db.query(DocumentSection).filter(DocumentSection.document_id == doc_id).all()
    
    # If no sections exist, create from chunks
    if not sections:
        chunks = db.query(DocumentChunk).filter(DocumentChunk.document_id == doc_id).all()
        for idx, chunk in enumerate(chunks):
            section = DocumentSection(
                document_id=doc_id,
                level=1,
                title=chunk.section_title or f"Section {idx + 1}",
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                text_content=chunk.content,
                has_tables=False,
                has_figures=False
            )
            db.add(section)
        db.commit()
        sections = db.query(DocumentSection).filter(DocumentSection.document_id == doc_id).all()
    
    # Prepare sections for classification
    section_dicts = []
    for s in sections:
        section_dicts.append({
            'id': s.id,
            'title': s.title or '',
            'text': s.text_content or '',
            'page_start': s.page_start,
            'page_end': s.page_end
        })
    
    # Run classification
    settings = get_or_create_settings(db)
    settings = resolve_settings_with_presets(settings)
    client = AIClient(settings)
    classifier = AsyncSectionClassifier(profile, client)
    
    try:
        classified_sections = await classifier.classify_document(section_dicts)
        
        # Save classification results
        kept_count = 0
        for cs in classified_sections:
            section = db.query(DocumentSection).filter(DocumentSection.id == cs['id']).first()
            if section:
                section.classification_results = {
                    str(request.profile_id): {
                        'decision': cs['classification']['decision'],
                        'score': cs['classification']['score'],
                        'reason': cs['classification']['reason'],
                        'signals': cs['classification']['signals']
                    }
                }
                if cs['classification']['decision'] in ['yes', 'partial']:
                    kept_count += 1
        
        db.commit()
        
        return {
            "document_id": doc_id,
            "profile_id": request.profile_id,
            "profile_name": profile.name,
            "sections_classified": len(classified_sections),
            "sections_kept": kept_count,
            "sections": [
                {
                    "id": s['id'],
                    "title": s['title'],
                    "decision": s['classification']['decision'],
                    "score": s['classification']['score'],
                    "reason": s['classification']['reason']
                }
                for s in classified_sections
            ]
        }
    finally:
        await client.close()


@app.get("/api/documents/{doc_id}/sections", response_model=List[SectionResponse])
def get_document_sections(
    doc_id: int,
    profile_id: Optional[int] = None,
    decision: Optional[str] = None,  # Filter by 'yes', 'partial', 'no'
    db: Session = Depends(get_db)
):
    """Get document sections with optional filtering by classification results."""
    doc = db.query(PDFDocument).filter(PDFDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    
    query = db.query(DocumentSection).filter(DocumentSection.document_id == doc_id)
    
    sections = query.order_by(DocumentSection.id).all()
    
    # Add classification field from JSON
    result = []
    for s in sections:
        section_dict = {
            "id": s.id,
            "document_id": s.document_id,
            "level": s.level,
            "section_number": s.section_number,
            "title": s.title,
            "page_start": s.page_start,
            "page_end": s.page_end,
            "text_content": s.text_content[:500] + "..." if s.text_content and len(s.text_content) > 500 else s.text_content,
            "has_tables": s.has_tables,
            "has_figures": s.has_figures,
            "classification": None
        }
        
        if s.classification_results and profile_id:
            profile_key = str(profile_id)
            if profile_key in s.classification_results:
                section_dict["classification"] = s.classification_results[profile_key]
        
        # Filter by decision if specified
        if decision and section_dict["classification"]:
            if section_dict["classification"].get("decision") != decision:
                continue
        elif decision:
            continue
            
        result.append(section_dict)
    
    return result


# ----- Fact Extraction Endpoints -----

@app.post("/api/documents/{doc_id}/extract")
async def extract_facts_from_document(
    doc_id: int,
    request: ExtractRequest,
    db: Session = Depends(get_db)
):
    """Extract structured facts from classified sections.
    
    Extracts requirements, definitions, interfaces, and constraints.
    """
    doc = db.query(PDFDocument).filter(PDFDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    
    profile = db.query(ProcessingProfile).filter(ProcessingProfile.id == request.profile_id).first()
    if not profile:
        raise HTTPException(404, "Profile not found")
    
    # Get sections to extract from
    if request.section_ids:
        sections = db.query(DocumentSection).filter(
            DocumentSection.document_id == doc_id,
            DocumentSection.id.in_(request.section_ids)
        ).all()
    else:
        # Get sections that were classified as relevant
        all_sections = db.query(DocumentSection).filter(DocumentSection.document_id == doc_id).all()
        sections = []
        for s in all_sections:
            results = s.classification_results or {}
            profile_key = str(request.profile_id)
            if profile_key in results:
                if results[profile_key].get('decision') in ['yes', 'partial']:
                    sections.append(s)
    
    if not sections:
        return {
            "document_id": doc_id,
            "profile_id": request.profile_id,
            "facts_extracted": 0,
            "message": "No relevant sections found. Run classification first."
        }
    
    # Prepare sections for extraction
    section_dicts = []
    for s in sections:
        section_dicts.append({
            'id': s.id,
            'title': s.title or '',
            'text': s.text_content or '',
            'page_start': s.page_start,
            'page_end': s.page_end
        })
    
    # Run extraction
    settings = get_or_create_settings(db)
    settings = resolve_settings_with_presets(settings)
    client = AIClient(settings)
    extractor = AsyncFactExtractor(profile, client)
    
    try:
        extracted_facts = await extractor.extract_from_sections(section_dicts)
        
        # Save facts to database
        facts_created = 0
        for fact_dict in extracted_facts:
            fact = FactRecord(
                document_id=doc_id,
                section_id=fact_dict.get('section_id'),
                fact_type=fact_dict.get('fact_type', 'requirement'),
                statement=fact_dict.get('statement', ''),
                obligation_level=fact_dict.get('obligation_level'),
                topic=fact_dict.get('topic'),
                discipline=fact_dict.get('discipline'),
                responsibility=fact_dict.get('responsibility'),
                responsible_party=fact_dict.get('responsible_party'),
                conditions=fact_dict.get('conditions'),
                exceptions=fact_dict.get('exceptions'),
                numbers_units=fact_dict.get('numbers_units'),
                references=fact_dict.get('references'),
                source_page=fact_dict.get('source_page'),
                section_path=fact_dict.get('section_path'),
                quote_snippet=fact_dict.get('quote_snippet'),
                confidence=fact_dict.get('confidence', 0.8),
                extraction_method=fact_dict.get('extraction_method', 'rule_based')
            )
            db.add(fact)
            facts_created += 1
        
        db.commit()
        
        return {
            "document_id": doc_id,
            "profile_id": request.profile_id,
            "sections_processed": len(sections),
            "facts_extracted": facts_created,
            "fact_types": list(set(f.get('fact_type') for f in extracted_facts))
        }
    finally:
        await client.close()


@app.get("/api/documents/{doc_id}/facts", response_model=List[FactResponse])
def get_document_facts(
    doc_id: int,
    fact_type: Optional[str] = None,
    obligation_level: Optional[str] = None,
    responsibility: Optional[str] = None,
    topic: Optional[str] = None,
    min_confidence: float = 0.0,
    limit: int = 100,
    offset: int = 0,
    db: Session = Depends(get_db)
):
    """Query extracted facts with optional filtering."""
    doc = db.query(PDFDocument).filter(PDFDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    
    query = db.query(FactRecord).filter(FactRecord.document_id == doc_id)
    
    if fact_type:
        query = query.filter(FactRecord.fact_type == fact_type)
    if obligation_level:
        query = query.filter(FactRecord.obligation_level == obligation_level)
    if responsibility:
        query = query.filter(FactRecord.responsibility == responsibility)
    if topic:
        query = query.filter(FactRecord.topic.ilike(f"%{topic}%"))
    if min_confidence > 0:
        query = query.filter(FactRecord.confidence >= min_confidence)
    
    facts = query.order_by(FactRecord.id).offset(offset).limit(limit).all()
    
    # Convert to response format
    result = []
    for f in facts:
        fact_dict = {
            "id": f.id,
            "document_id": f.document_id,
            "section_id": f.section_id,
            "fact_type": f.fact_type,
            "statement": f.statement,
            "obligation_level": f.obligation_level,
            "topic": f.topic,
            "discipline": f.discipline,
            "responsibility": f.responsibility,
            "responsible_party": f.responsible_party,
            "conditions": f.conditions,
            "exceptions": f.exceptions,
            "numbers_units": f.numbers_units,
            "references": f.references,
            "source_page": f.source_page,
            "section_path": f.section_path,
            "quote_snippet": f.quote_snippet,
            "confidence": f.confidence,
            "extraction_method": f.extraction_method
        }
        result.append(fact_dict)
    
    return result


# ----- Document-Level Extraction-First Summarization -----

class ExtractAndSummarizeRequest(BaseModel):
    profile_id: int
    include_partial: bool = True

class ExtractAndSummarizeResponse(BaseModel):
    document_id: int
    profile_id: int
    profile_name: str
    status: str
    chunks_processed: int
    total_chunks: int
    extractions_count: int
    summary: str
    generated_at: datetime

@app.post("/api/documents/{doc_id}/extract-and-summarize", response_model=ExtractAndSummarizeResponse)
async def extract_and_summarize_document(
    doc_id: int,
    request: ExtractAndSummarizeRequest,
    db: Session = Depends(get_db)
):
    """
    EXTRACTION-FIRST DOCUMENT SUMMARIZATION
    
    CRITICAL ARCHITECTURE CHANGE:
    - OLD: Chunk 1 → Summarize → Summary 1, Chunk 2 → Summarize → Summary 2, etc.
    - NEW: Extract matching sentences from ALL chunks → Combine → ONE summary
    
    Process:
    1. Get all document chunks
    2. Extract profile-matching sentences from each chunk
    3. Combine ALL extractions into one text
    4. Generate ONE comprehensive summary covering all extractions
    
    This produces a coherent, document-level summary rather than stitched chunk summaries.
    """
    from extractor import FactExtractor
    
    start_time = datetime.utcnow()
    
    # Verify document exists
    doc = db.query(PDFDocument).filter(PDFDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    
    # Get profile
    profile = db.query(ProcessingProfile).filter(ProcessingProfile.id == request.profile_id).first()
    if not profile:
        raise HTTPException(404, "Profile not found")
    
    # Get all chunks for this document
    chunks = db.query(DocumentChunk).filter(
        DocumentChunk.document_id == doc_id
    ).order_by(DocumentChunk.chunk_index).all()
    
    if not chunks:
        raise HTTPException(400, "Document has no chunks. Process it first.")
    
    # Initialize AI client and fact extractor
    settings = get_or_create_settings(db)
    settings = resolve_settings_with_presets(settings)
    client = AIClient(settings)
    extractor = FactExtractor(profile, client)
    
    try:
        # STEP 1: Extract matching sentences from each chunk
        all_extractions = []
        chunks_with_extractions = 0
        
        print(f"[ExtractAndSummarize] Processing {len(chunks)} chunks with profile '{profile.name}'")
        
        for chunk_idx, chunk in enumerate(chunks):
            if not chunk.content or not chunk.content.strip():
                continue
            
            # Create section dict for extractor
            section = {
                'id': chunk.id,
                'title': chunk.section_title or f"Section {chunk_idx + 1}",
                'text': chunk.content,
                'page_start': chunk.page_start,
                'page_end': chunk.page_end
            }
            
            # Extract facts from this chunk
            facts = extractor.extract_from_section(section)
            
            if facts:
                chunks_with_extractions += 1
                for fact in facts:
                    all_extractions.append({
                        'statement': fact.statement,
                        'chunk_index': chunk_idx,
                        'section_title': chunk.section_title or f"Section {chunk_idx + 1}",
                        'fact_type': fact.fact_type,
                        'confidence': fact.confidence,
                        'source_page': fact.source_page
                    })
            
            # Log progress every 10 chunks
            if (chunk_idx + 1) % 10 == 0:
                print(f"[ExtractAndSummarize] Processed {chunk_idx + 1}/{len(chunks)} chunks, found {len(all_extractions)} extractions so far")
        
        print(f"[ExtractAndSummarize] Extraction complete: {len(all_extractions)} facts from {chunks_with_extractions} chunks")
        
        # STEP 2: Combine all extractions into one text
        if not all_extractions:
            # No extractions found - return informative message
            summary = f"""# Document Summary: {doc.filename}

**Profile Used:** {profile.name}

**Result:** No content matching the profile keywords was found in this document.

**Profile Keywords:** {profile.emphasize_keywords or 'None specified'}

This could mean:
- The document doesn't contain content relevant to the profile scope
- The document uses different terminology than the profile keywords
- Consider adjusting the profile keywords to match the document's language
"""
        else:
            # Build combined extraction text with context
            extraction_parts = []
            for i, ext in enumerate(all_extractions, 1):
                context = f"[{i}] {ext['section_title']} (p.{ext['source_page'] or 'N/A'}): {ext['statement']}"
                extraction_parts.append(context)
            
            combined_extractions = "\n\n".join(extraction_parts)
            
            # STEP 3: Generate ONE comprehensive summary from combined extractions
            # Build profile context for the summary prompt
            profile_context = ""
            if profile.emphasize_keywords:
                profile_context += f"\nFocus areas: {profile.emphasize_keywords}"
            if profile.context_clues:
                profile_context += f"\nContext: {profile.context_clues}"
            
            # Create the summarization prompt
            summary_prompt = f"""You are analyzing extracted statements from a technical specification document. 

Create a comprehensive, well-structured summary that synthesizes ALL the extracted statements into a coherent document-level overview.

Document: {doc.filename}
Profile: {profile.name}{profile_context}

EXTRACTED STATEMENTS ({len(all_extractions)} total):
{combined_extractions[:150000]}  # Truncate if extremely long

Please provide a comprehensive summary with the following structure:

# Executive Overview
Brief overview of what this document covers regarding the profile scope.

# Key Themes and Requirements
Main topics and requirements organized logically (group related items).

# Specific Obligations and Actions
Concrete requirements, actions, or deliverables identified.

# Technical Details and Specifications
Important numbers, units, standards, or technical requirements.

# Cross-References and Dependencies
Interface points, coordination requirements, or dependencies on other trades.

# Summary of Scope Boundaries
What is included vs. excluded based on the extracted statements.

Make this summary thorough and representative of ALL the extracted statements. Do not just list them - synthesize them into a coherent understanding of the document's content."""
            
            # Generate summary with appropriate timeout
            print(f"[ExtractAndSummarize] Generating comprehensive summary from {len(all_extractions)} extractions...")
            
            # Calculate timeout based on max_summary_tokens (20ms per token + 60s base, max 10 min)
            max_tokens = settings.max_summary_tokens or 2000
            calculated_timeout = min(60.0 + (max_tokens * 0.02), 600.0)
            
            try:
                summary = await asyncio.wait_for(
                    client.summarize_chunk(summary_prompt, f"Document Summary: {doc.filename}"),
                    timeout=calculated_timeout
                )
                
                # Check if summary generation actually failed (returned error message)
                if summary.startswith("[Summarization failed:"):
                    print(f"[ExtractAndSummarize] Summary generation returned error: {summary}")
                    # Use fallback with extractions but note the error
                    summary = f"""# Document Summary: {doc.filename}

**Profile Used:** {profile.name}

**Extraction Results:** {len(all_extractions)} matching statements found

**Note:** {summary}

**Available Extractions:**

{combined_extractions[:50000]}"""
                    
            except asyncio.TimeoutError:
                summary = f"""# Document Summary: {doc.filename}

**Profile Used:** {profile.name}

**Extraction Results:** {len(all_extractions)} matching statements found

**Note:** Summary generation timed out after {calculated_timeout:.0f} seconds. Consider reducing max_summary_tokens in settings (currently {max_tokens}).

**Available Extractions:**

{combined_extractions[:50000]}"""
                print(f"[ExtractAndSummarize] Summary generation timed out after {calculated_timeout:.0f}s")
        
        # STEP 4: Save as DocumentSummary for persistence
        # Delete existing summary for this profile if exists
        existing = db.query(DocumentSummary).filter(
            DocumentSummary.document_id == doc_id,
            DocumentSummary.profile_id == request.profile_id
        ).first()
        if existing:
            db.delete(existing)
            db.commit()
        
        # Create new document summary
        doc_summary = DocumentSummary(
            document_id=doc_id,
            profile_id=request.profile_id,
            profile_name=profile.name,
            summary_text=summary,
            chunks_summarized=chunks_with_extractions,
            total_chunks=len(chunks)
        )
        db.add(doc_summary)
        db.commit()
        
        duration = (datetime.utcnow() - start_time).total_seconds()
        print(f"[ExtractAndSummarize] Completed in {duration:.1f}s - {len(all_extractions)} extractions, {len(summary)} chars summary")
        
        return ExtractAndSummarizeResponse(
            document_id=doc_id,
            profile_id=request.profile_id,
            profile_name=profile.name,
            status="completed",
            chunks_processed=chunks_with_extractions,
            total_chunks=len(chunks),
            extractions_count=len(all_extractions),
            summary=summary,
            generated_at=datetime.utcnow()
        )
        
    except Exception as e:
        print(f"[ExtractAndSummarize] Error: {e}")
        raise HTTPException(500, f"Extraction-first summarization failed: {str(e)}")
    finally:
        await client.close()


# ----- Full Pipeline Endpoints -----

@app.post("/api/documents/{doc_id}/process-v2")
async def process_document_full_pipeline(
    doc_id: int,
    request: ProcessRequest,
    background_tasks = None,
    db: Session = Depends(get_db)
):
    """Run full pipeline: classify → extract → generate outputs.
    
    This is the main entry point for document processing with a profile.
    """
    doc = db.query(PDFDocument).filter(PDFDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    
    profile = db.query(ProcessingProfile).filter(ProcessingProfile.id == request.profile_id).first()
    if not profile:
        raise HTTPException(404, "Profile not found")
    
    # Create a profile run record
    profile_run = ProfileRun(
        document_id=doc_id,
        profile_id=request.profile_id,
        status="running",
        started_at=datetime.utcnow()
    )
    db.add(profile_run)
    db.commit()
    db.refresh(profile_run)
    
    try:
        settings = get_or_create_settings(db)
        settings = resolve_settings_with_presets(settings)
        client = AIClient(settings)
        
        # Step 1: Get or create sections
        sections = db.query(DocumentSection).filter(DocumentSection.document_id == doc_id).all()
        if not sections:
            chunks = db.query(DocumentChunk).filter(DocumentChunk.document_id == doc_id).all()
            for idx, chunk in enumerate(chunks):
                section = DocumentSection(
                    document_id=doc_id,
                    level=1,
                    title=chunk.section_title or f"Section {idx + 1}",
                    page_start=chunk.page_start,
                    page_end=chunk.page_end,
                    text_content=chunk.content,
                    has_tables=False,
                    has_figures=False
                )
                db.add(section)
            db.commit()
            sections = db.query(DocumentSection).filter(DocumentSection.document_id == doc_id).all()
        
        # Step 2: Classify sections
        section_dicts = []
        for s in sections:
            section_dicts.append({
                'id': s.id,
                'title': s.title or '',
                'text': s.text_content or '',
                'page_start': s.page_start,
                'page_end': s.page_end
            })
        
        classifier = AsyncSectionClassifier(profile, client)
        classified_sections = await classifier.classify_document(section_dicts)
        
        # Save classification results
        kept_sections = []
        for cs in classified_sections:
            section = db.query(DocumentSection).filter(DocumentSection.id == cs['id']).first()
            if section:
                section.classification_results = {
                    str(request.profile_id): cs['classification']
                }
                if cs['classification']['decision'] in ['yes', 'partial']:
                    kept_sections.append(cs)
        
        profile_run.sections_classified = len(classified_sections)
        profile_run.sections_kept = len(kept_sections)
        db.commit()
        
        # Step 3: Extract facts from relevant sections
        extractor = AsyncFactExtractor(profile, client)
        extracted_facts = await extractor.extract_from_sections(kept_sections)
        
        # Clear old facts for this document/profile combination
        db.query(FactRecord).filter(FactRecord.document_id == doc_id).delete()
        
        # Save new facts
        for fact_dict in extracted_facts:
            fact = FactRecord(
                document_id=doc_id,
                section_id=fact_dict.get('section_id'),
                fact_type=fact_dict.get('fact_type', 'requirement'),
                statement=fact_dict.get('statement', ''),
                obligation_level=fact_dict.get('obligation_level'),
                topic=fact_dict.get('topic'),
                discipline=fact_dict.get('discipline'),
                responsibility=fact_dict.get('responsibility'),
                responsible_party=fact_dict.get('responsible_party'),
                conditions=fact_dict.get('conditions'),
                exceptions=fact_dict.get('exceptions'),
                numbers_units=fact_dict.get('numbers_units'),
                references=fact_dict.get('references'),
                source_page=fact_dict.get('source_page'),
                section_path=fact_dict.get('section_path'),
                quote_snippet=fact_dict.get('quote_snippet'),
                confidence=fact_dict.get('confidence', 0.8),
                extraction_method=fact_dict.get('extraction_method', 'rule_based')
            )
            db.add(fact)
        
        profile_run.facts_extracted = len(extracted_facts)
        db.commit()
        
        # Step 4: Generate outputs
        generator = AsyncOutputGenerator(profile, client)
        outputs = await generator.generate_outputs(extracted_facts)
        
        # Save outputs
        for output_type, content in outputs.items():
            output = ProfileOutput(
                profile_run_id=profile_run.id,
                output_type=output_type,
                title=output_type.replace('_', ' ').title(),
                content=content
            )
            db.add(output)
        
        # Also create a DocumentSummary for backward compatibility with frontend
        # Combine outputs into a summary text
        summary_text_parts = []
        for output_type, content in outputs.items():
            summary_text_parts.append(f"## {output_type.replace('_', ' ').title()}\n\n{content}")
        
        summary_text = "\n\n".join(summary_text_parts) if summary_text_parts else "Document processed successfully."
        
        # Delete existing document summary for this profile if exists
        existing_summary = db.query(DocumentSummary).filter(
            DocumentSummary.document_id == doc_id,
            DocumentSummary.profile_id == request.profile_id
        ).first()
        if existing_summary:
            db.delete(existing_summary)
            db.commit()
        
        # Create new document summary
        # Get actual total chunks count for accurate reporting
        total_chunks = db.query(DocumentChunk).filter(DocumentChunk.document_id == doc_id).count()
        
        # Count actual chunks processed (unique chunk IDs from kept sections)
        # Each section was created from a chunk, so we need to count the unique chunks
        # that contain the kept sections
        chunks_summarized = 0
        if kept_sections:
            # Get section IDs that were kept
            kept_section_ids = [cs['id'] for cs in kept_sections]
            # Get sections to find their chunk associations
            kept_section_objs = db.query(DocumentSection).filter(
                DocumentSection.id.in_(kept_section_ids)
            ).all()
            # Count unique document chunks that correspond to these sections
            # Since sections are created 1:1 from chunks in the v2 pipeline,
            # the count of kept sections equals the count of chunks processed
            chunks_summarized = len(kept_section_objs)
        
        doc_summary = DocumentSummary(
            document_id=doc_id,
            profile_id=request.profile_id,
            profile_name=profile.name if profile else "General",
            summary_text=summary_text,
            chunks_summarized=chunks_summarized,
            total_chunks=total_chunks
        )
        db.add(doc_summary)
        
        profile_run.status = "completed"
        profile_run.completed_at = datetime.utcnow()
        db.commit()
        
        return {
            "document_id": doc_id,
            "profile_id": request.profile_id,
            "profile_run_id": profile_run.id,
            "status": "completed",
            "sections_classified": len(classified_sections),
            "sections_kept": len(kept_sections),
            "facts_extracted": len(extracted_facts),
            "outputs_generated": list(outputs.keys())
        }
        
    except Exception as e:
        profile_run.status = "failed"
        profile_run.completed_at = datetime.utcnow()
        db.commit()
        raise HTTPException(500, f"Processing failed: {str(e)}")
    finally:
        await client.close()


@app.get("/api/documents/{doc_id}/outputs", response_model=List[OutputResponse])
def get_document_outputs(
    doc_id: int,
    profile_id: Optional[int] = None,
    output_type: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Get generated outputs for a document."""
    doc = db.query(PDFDocument).filter(PDFDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    
    # Get profile runs for this document
    query = db.query(ProfileRun).filter(ProfileRun.document_id == doc_id)
    if profile_id:
        query = query.filter(ProfileRun.profile_id == profile_id)
    
    runs = query.all()
    run_ids = [r.id for r in runs]
    
    # Get outputs
    output_query = db.query(ProfileOutput).filter(ProfileOutput.profile_run_id.in_(run_ids))
    if output_type:
        output_query = output_query.filter(ProfileOutput.output_type == output_type)
    
    outputs = output_query.order_by(ProfileOutput.id.desc()).all()
    
    result = []
    for o in outputs:
        result.append({
            "id": o.id,
            "profile_run_id": o.profile_run_id,
            "output_type": o.output_type,
            "title": o.title,
            "content": o.content,
            "content_json": o.content_json,
            "generated_at": o.generated_at
        })
    
    return result


@app.get("/api/documents/{doc_id}/outputs/{output_id}")
def get_single_output(doc_id: int, output_id: int, db: Session = Depends(get_db)):
    """Get a specific output by ID."""
    output = db.query(ProfileOutput).filter(ProfileOutput.id == output_id).first()
    if not output:
        raise HTTPException(404, "Output not found")
    
    # Verify it belongs to the document
    run = db.query(ProfileRun).filter(ProfileRun.id == output.profile_run_id).first()
    if not run or run.document_id != doc_id:
        raise HTTPException(404, "Output not found for this document")
    
    return {
        "id": output.id,
        "profile_run_id": output.profile_run_id,
        "output_type": output.output_type,
        "title": output.title,
        "content": output.content,
        "content_json": output.content_json,
        "generated_at": output.generated_at
    }


# ----- Profile Run Management -----

@app.post("/api/profiles/{profile_id}/run")
async def run_profile_against_document(
    profile_id: int,
    document_id: int = Query(..., description="Document ID to process"),
    include_partial: bool = Query(True, description="Include PARTIAL sections in extraction"),
    db: Session = Depends(get_db)
):
    """Run a profile against a document (shortcut for /api/documents/{id}/process)."""
    request = ProcessRequest(profile_id=profile_id, include_partial=include_partial)
    return await process_document_full_pipeline(document_id, request, db=db)



def _safe_json_loads(value, default=None):
    """Safely load JSON, handling both strings and already-parsed objects."""
    import json
    if default is None:
        default = []
    if value is None:
        return default
    if isinstance(value, (list, dict)):
        return value
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return default


@app.get("/api/profiles/{profile_id}/preview")
def preview_profile_config(profile_id: int, db: Session = Depends(get_db)):
    """Preview a profile's configuration and setpoints."""
    profile = db.query(ProcessingProfile).filter(ProcessingProfile.id == profile_id).first()
    if not profile:
        raise HTTPException(404, "Profile not found")
    
    return {
        "id": profile.id,
        "name": profile.name,
        "description": profile.description,
        "profile_type": profile.profile_type,
        "is_built_in": profile.is_built_in,
        "classification_setpoints": {
            "include_disciplines": _safe_json_loads(profile.include_disciplines, []),
            "exclude_disciplines": _safe_json_loads(profile.exclude_disciplines, []),
            "responsibility_weights": _safe_json_loads(profile.responsibility_weights, {}),
            "thresholds": {
                "keep": profile.threshold_keep,
                "partial": profile.threshold_partial,
                "discard": profile.threshold_discard
            }
        },
        "signal_detection": {
            "obligation_weights": _safe_json_loads(profile.obligation_weights, {}),
            "scope_signals": _safe_json_loads(profile.scope_signals, {}),
            "numbers_units_enabled": profile.numbers_units_enabled,
            "numbers_units_weight": profile.numbers_units_weight
        },
        "structural_priors": {
            "positive_section_patterns": _safe_json_loads(profile.positive_section_patterns, []),
            "negative_section_patterns": _safe_json_loads(profile.negative_section_patterns, [])
        },
        "extraction_settings": {
            "extract_requirements": profile.extract_requirements,
            "extract_definitions": profile.extract_definitions,
            "extract_interfaces": profile.extract_interfaces,
            "extract_tables": profile.extract_tables,
            "extract_figures": profile.extract_figures
        },
        "output_configuration": {
            "output_views": _safe_json_loads(profile.output_views, ["checklist"]),
            "citation_required": profile.citation_required
        }
    }


# ----- Profile Run History -----

@app.get("/api/documents/{doc_id}/runs", response_model=List[ProfileRunResponse])
def get_document_runs(
    doc_id: int,
    status: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Get profile run history for a document."""
    doc = db.query(PDFDocument).filter(PDFDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    
    query = db.query(ProfileRun).filter(ProfileRun.document_id == doc_id)
    
    if status:
        query = query.filter(ProfileRun.status == status)
    
    runs = query.order_by(ProfileRun.started_at.desc()).all()
    
    result = []
    for r in runs:
        result.append({
            "id": r.id,
            "document_id": r.document_id,
            "profile_id": r.profile_id,
            "status": r.status,
            "started_at": r.started_at,
            "completed_at": r.completed_at,
            "sections_classified": r.sections_classified or 0,
            "sections_kept": r.sections_kept or 0,
            "facts_extracted": r.facts_extracted or 0
        })
    
    return result


@app.on_event("startup")
async def flush_stale_jobs():
    """Flush stale jobs from database on startup.
    
    When the server restarts, any jobs marked as 'queued' or 'running'
    are stale (the in-memory queues were lost). Mark them as 'cancelled'
    so the system starts clean. Users can re-submit if needed.
    """
    from datetime import datetime
    
    print("[Startup] Checking for stale jobs to flush...")
    
    db = SessionLocal()
    try:
        # Find all queued or running jobs (these are stale after restart)
        stale_jobs = db.query(SummarizationJob).filter(
            SummarizationJob.status.in_(['queued', 'running'])
        ).all()
        
        if not stale_jobs:
            print("[Startup] No stale jobs to flush")
            return
        
        print(f"[Startup] Found {len(stale_jobs)} stale jobs - marking as cancelled")
        
        # Mark all stale jobs as cancelled
        for job in stale_jobs:
            job.status = 'cancelled'
            job.error_message = 'Cancelled due to server restart'
            job.completed_at = datetime.utcnow()
            print(f"[Startup] Cancelled stale job {job.id} (was {job.status})")
        
        db.commit()
        print(f"[Startup] Flush complete - {len(stale_jobs)} stale jobs cancelled")
    except Exception as e:
        print(f"[Startup] Error flushing stale jobs: {e}")
        db.rollback()
    finally:
        db.close()


# Mount frontend static files LAST (after all API routes are defined)
# This ensures API routes are checked first, and StaticFiles only handles unmatched routes
if FRONTEND_DIST_DIR:
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST_DIR), html=True), name="frontend")
    print(f"[StaticFiles] Frontend mounted at / from {FRONTEND_DIST_DIR}")
else:
    print("[StaticFiles] Frontend dist not found. Run 'npm run build' in frontend/")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)