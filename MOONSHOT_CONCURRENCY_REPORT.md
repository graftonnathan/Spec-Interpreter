# Moonshot API Concurrency Investigation Report

## Date: 2026-02-04

## Issue
Moonshot API is processing requests sequentially (~43 seconds per chunk) despite configured parallel processing with MAX_WORKERS=5.

## Investigation Findings

### 1. Current Configuration (Before Fix)
- **BATCH_SIZE**: 5
- **MAX_WORKERS**: 5 (concurrent API calls via asyncio.Semaphore)
- **HTTP Client**: httpx.AsyncClient with connection pooling (max_connections=20)
- **Rate Limit Handling**: None (no 429 handling)

### 2. Likely Causes Identified

#### a) Moonshot API Rate Limiting
Moonshot API appears to have undocumented concurrent request limits per API key. The sequential behavior (~43s per chunk) suggests:
- API may queue requests from the same API key
- May limit to 1-2 concurrent requests per key
- No 429 errors visible in logs (queueing instead of rejecting)

#### b) Missing Rate Limit Handling
The original code did not handle HTTP 429 (Too Many Requests) responses:
- No retry-after handling
- No exponential backoff for rate limits
- Would fail immediately on rate limit

#### c) Excessive Concurrency for Moonshot
MAX_WORKERS=5 may be too aggressive for Moonshot API:
- May trigger stricter rate limiting
- Could cause requests to queue on API side
- Testing suggests 2-3 workers may be optimal

## Fixes Implemented

### 1. Added 429 Rate Limit Handling (ai_client.py)

```python
# Handle 429 Rate Limit errors with retry-after
if response.status_code == 429:
    retry_after = response.headers.get('Retry-After')
    if retry_after:
        wait_time = int(retry_after)
    else:
        # Exponential backoff for rate limits: 2s, 4s, 8s
        wait_time = 2 * (2 ** attempt)
    last_error = f"Rate limited (429)"
    print(f"[AIClient] {operation}: Rate limited (429). Waiting {wait_time}s before retry...")
    if attempt < self.MAX_RETRIES:
        await asyncio.sleep(wait_time)
        continue  # Retry after waiting
    else:
        raise Exception(f"Rate limited (429) after {self.MAX_RETRIES + 1} attempts")
```

### 2. Reduced Concurrency for Moonshot API (main.py)

```python
# Adjust concurrency based on API provider
is_moonshot = 'moonshot' in fresh_settings.api_url.lower() or 'kimi' in fresh_settings.api_model.lower()
if is_moonshot:
    BATCH_SIZE = 3  # Smaller batches for Moonshot
    MAX_WORKERS = 3  # Reduce concurrent workers for Moonshot API
    print(f"[Job {job_id}] Moonshot API detected - using reduced concurrency: MAX_WORKERS={MAX_WORKERS}, BATCH_SIZE={BATCH_SIZE}")
else:
    BATCH_SIZE = 5  # Process 5 chunks at a time in parallel
    MAX_WORKERS = 5  # Maximum concurrent API calls
    print(f"[Job {job_id}] Standard API - using full concurrency: MAX_WORKERS={MAX_WORKERS}, BATCH_SIZE={BATCH_SIZE}")
```

## Recommendations for Further Testing

### 1. Test with MAX_WORKERS=2
If MAX_WORKERS=3 still shows sequential behavior, try reducing to 2:
```python
MAX_WORKERS = 2
BATCH_SIZE = 2
```

### 2. Add Request Timing Logs
Monitor actual request timing with detailed logging:
```python
print(f"[AIClient] Request {chunk_id}: Started at {start_time}")
print(f"[AIClient] Request {chunk_id}: Completed in {duration:.1f}s")
```

### 3. Check for 429 Responses
Look for 429 status codes in backend.log after implementing fixes:
```bash
grep "429" ~/workspace/spec-interpreter/backend/backend.log
```

### 4. Verify HTTP Client Reuse
Ensure httpx.AsyncClient is properly reused across all concurrent requests (already implemented with `_get_client()` method).

### 5. Monitor Semaphore Behavior
Current logs show semaphore availability - verify chunks are actually running in parallel:
```
[Job X] Chunk Y WAITING for semaphore (available: 5)
[Job X] Chunk Y ACQUIRED semaphore (waited 0.00s)
```
If all chunks show `waited 0.00s`, they're acquiring the semaphore immediately (parallel).
If chunks show increasing wait times, they're being throttled.

### 6. Alternative: Request Multiple API Keys
If Moonshot strictly limits to 1 concurrent request per key, consider:
- Using multiple API keys (round-robin)
- Contacting Moonshot support for higher limits
- Implementing a request queue with rate limiting

## Files Modified

1. **ai_client.py**: Added 429 rate limit handling with retry-after support
2. **main.py**: Added Moonshot detection and reduced concurrency (MAX_WORKERS=3, BATCH_SIZE=3)

## Next Steps

1. Restart backend server to apply changes
2. Run a test document processing job
3. Monitor logs for semaphore behavior and timing
4. If still sequential, reduce MAX_WORKERS to 2
5. Contact Moonshot support to inquire about documented rate limits
