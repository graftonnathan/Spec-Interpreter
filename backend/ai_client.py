import httpx
import asyncio
from typing import Optional, Dict, Any
from models import AppSettings

class AIClient:
    PRESETS = {
        "openai": {
            "url": "https://api.openai.com/v1",
            "model": "gpt-4",
            "context_tokens": 8192
        },
        "anthropic": {
            "url": "https://api.anthropic.com/v1",
            "model": "claude-3-sonnet-20240229",
            "context_tokens": 200000
        },
        "lmstudio": {
            "url": "http://localhost:1234/v1",
            "model": "loaded-model",
            "context_tokens": 4096
        },
        "moonshot": {
            "url": "https://api.moonshot.ai/v1",
            "model": "kimi-k2-0905-preview",
            "context_tokens": 128000
        }
    }
    
    # Timeout configuration
    CONNECT_TIMEOUT = 10.0  # Time to establish connection
    READ_TIMEOUT = 60.0     # Time to read response
    WRITE_TIMEOUT = 10.0    # Time to send request
    POOL_TIMEOUT = 10.0     # Time to get connection from pool
    MAX_RETRIES = 2         # Number of retries for transient failures
    RETRY_DELAY = 1.0       # Delay between retries in seconds
    
    def __init__(self, settings: AppSettings):
        self.settings = settings
        # Use database settings FIRST, fall back to PRESETS only if not set
        preset_config = self.PRESETS.get(settings.api_preset, self.PRESETS["moonshot"])
        self.base_url = (settings.api_url or preset_config["url"]).rstrip("/")
        self.api_key = settings.api_key  # Never hardcoded - from database only
        self.model = settings.api_model or preset_config["model"]
        # Create reusable client with proper timeout configuration
        self.timeout = httpx.Timeout(
            connect=self.CONNECT_TIMEOUT,
            read=self.READ_TIMEOUT,
            write=self.WRITE_TIMEOUT,
            pool=self.POOL_TIMEOUT
        )
        # Create a persistent AsyncClient for connection pooling
        self._client = None
    
    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create the shared AsyncClient with proper connection limits."""
        if self._client is None:
            # Increased limits for true parallel processing
            limits = httpx.Limits(
                max_connections=20,
                max_keepalive_connections=10,
                keepalive_expiry=120.0
            )
            self._client = httpx.AsyncClient(
                timeout=self.timeout,
                limits=limits
            )
            print(f"[AIClient] Created new AsyncClient with limits: max_connections={limits.max_connections}, max_keepalive={limits.max_keepalive_connections}")
        return self._client
    
    async def close(self):
        """Close the shared AsyncClient."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None
    
    async def __aenter__(self):
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()
    
    async def _make_api_request(self, client: httpx.AsyncClient, headers: dict, payload: dict, operation: str = "API call") -> dict:
        """Make API request with retry logic for transient failures and rate limiting."""
        last_error = None
        import time

        for attempt in range(self.MAX_RETRIES + 1):
            try:
                req_start = time.time()
                print(f"[AIClient] {operation}: Starting HTTP POST to {self.base_url}/chat/completions at {time.strftime('%H:%M:%S')}")
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                    timeout=self.timeout
                )
                req_duration = time.time() - req_start
                print(f"[AIClient] {operation}: HTTP POST completed in {req_duration:.1f}s (status: {response.status_code})")
                
                if response.status_code == 200:
                    return response.json()
                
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
                
                # Non-200 status - don't retry 4xx errors (client errors)
                if 400 <= response.status_code < 500:
                    raise Exception(f"API error {response.status_code}: {response.text[:200]}")
                
                # 5xx errors - may be transient, retry
                last_error = f"API error {response.status_code}: {response.text[:200]}"
                
            except httpx.TimeoutException as e:
                last_error = f"Request timeout after {self.READ_TIMEOUT}s"
                # Timeouts are often transient, retry
            except httpx.ConnectError as e:
                last_error = f"Connection error: {str(e)}"
                # Connection errors may be transient, retry
            except httpx.NetworkError as e:
                last_error = f"Network error: {str(e)}"
                # Network errors may be transient, retry
            except Exception as e:
                # Other errors - log and don't retry
                raise
            
            # If this wasn't the last attempt, wait before retrying
            if attempt < self.MAX_RETRIES:
                wait_time = self.RETRY_DELAY * (2 ** attempt)  # Exponential backoff
                print(f"[AIClient] {operation} failed (attempt {attempt + 1}/{self.MAX_RETRIES + 1}): {last_error}. Retrying in {wait_time}s...")
                await asyncio.sleep(wait_time)
        
        # All retries exhausted
        raise Exception(f"{last_error} (after {self.MAX_RETRIES + 1} attempts)")

    async def summarize_chunk(self, content: str, section_title: str = "", custom_prompt_template: str = None, custom_temperature: float = None) -> str:
        """Summarize a document chunk using configured AI API with proper timeout and retry handling."""
        # Skip empty or whitespace-only content
        if not content or not content.strip():
            return "[No text content to summarize]"
        
        # Estimate tokens (rough approximation: 1 token ≈ 4 characters)
        estimated_tokens = len(content) // 4
        max_context = self.settings.max_context_tokens or 4096
        
        # Truncate content if it exceeds context window (leaving room for prompt and response)
        # Conservative buffer: system prompt (~50) + user prompt (~200) + summary tokens + safety margin
        buffer_tokens = 300 + self.settings.max_summary_tokens
        max_content_tokens = max_context - buffer_tokens
        
        if estimated_tokens > max_content_tokens:
            max_chars = max_content_tokens * 4
            content = content[:max_chars] + "\n\n[Content truncated due to length]"
        
        # Use custom prompt template from profile if provided, otherwise use global default
        # Fallback default template if none is configured
        default_template = """Please summarize the following technical document section.

Section: {section_title}

Content:
{content}

Provide a concise summary of the key points:"""
        prompt_template = custom_prompt_template if custom_prompt_template else (self.settings.summary_prompt_template or default_template)
        
        # Ensure template is not empty - use default if it is
        if not prompt_template or not prompt_template.strip():
            prompt_template = default_template
        
        prompt = prompt_template.format(
            content=content,
            section_title=section_title
        )
        
        # Final safety check - ensure prompt is not empty
        if not prompt or not prompt.strip():
            print(f"[AIClient] ERROR: Prompt is empty after template formatting. Using fallback.")
            prompt = f"Please summarize this technical content:\n\n{content[:2000]}"
        
        
        # Use custom temperature from profile if provided, otherwise use global default
        temperature = custom_temperature if custom_temperature is not None else self.settings.temperature
        
        headers = {
            "Content-Type": "application/json"
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "You are a technical document summarizer. Output ONLY the summary text. Do not include any thinking, planning, approach explanations, or meta-commentary. Start directly with the summary content."},
                {"role": "user", "content": prompt}
            ],
            "max_tokens": self.settings.max_summary_tokens,
            "temperature": temperature
        }
        
        client = await self._get_client()
        import time
        chunk_start = time.time()
        print(f"[AIClient] summarize_chunk: Starting API request at {time.strftime('%H:%M:%S')}")
        try:
            data = await self._make_api_request(client, headers, payload, "summarize_chunk")
            chunk_duration = time.time() - chunk_start
            print(f"[AIClient] summarize_chunk: API request completed in {chunk_duration:.1f}s")
            return data["choices"][0]["message"]["content"]
        except httpx.TimeoutException:
            chunk_duration = time.time() - chunk_start
            print(f"[AIClient] summarize_chunk: Timeout after {chunk_duration:.1f}s")
            return f"[Summarization failed: Request timeout after {self.READ_TIMEOUT}s]"
        except Exception as e:
            chunk_duration = time.time() - chunk_start
            print(f"[AIClient] summarize_chunk: Error after {chunk_duration:.1f}s: {e}")
            error_msg = str(e)
            print(f"[AIClient] summarize_chunk error: {error_msg}")
            return f"[Summarization failed: {error_msg}]"

    async def generate_title(self, summary: str, section_title: str = "", timeout: float = 15.0) -> str:
        """Generate a title from a summary with a shorter timeout (titles are less critical)."""
        if not summary or not summary.strip():
            return section_title or "Untitled"
        
        title_prompt = f"""Based on the following summary, generate a short, descriptive title (3-5 words) that captures the main topic:

Summary: {summary}

Title:"""
        
        headers = {
            "Content-Type": "application/json"
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "You are a helpful assistant. Output ONLY the title text."},
                {"role": "user", "content": title_prompt}
            ],
            "max_tokens": 50,
            "temperature": 0.1
        }
        
        # Use shorter timeout for title generation
        title_timeout = httpx.Timeout(
            connect=5.0,
            read=timeout,
            write=5.0,
            pool=5.0
        )
        
        client = await self._get_client()
        try:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=title_timeout
            )
            response.raise_for_status()
            data = response.json()
            title = data["choices"][0]["message"]["content"]
            title = title.strip().strip('"').strip("'")  # Clean up quotes
            if len(title) > 100:
                title = title[:100] + "..."
            return title if title else section_title or "Untitled"
        except Exception as e:
            print(f"[AIClient] Title generation failed: {e}")
            return section_title or "Untitled"
    
    async def describe_image(self, image_path: str, ocr_text: str) -> str:
        """Generate description for extracted image/diagram"""
        prompt = f"""Analyze this technical drawing/diagram from an engineering specification.

OCR detected text:
{ocr_text}

Provide a concise description of what this diagram shows, including:
- Type of drawing (electrical schematic, mechanical part, etc.)
- Key components or labels visible
- Purpose or function depicted
"""
        
        headers = {
            "Content-Type": "application/json"
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "You are a technical document analyzer. Output ONLY the description. Do not include thinking, planning, or meta-commentary."},
                {"role": "user", "content": prompt}
            ],
            "max_tokens": 300,
            "temperature": 0.3
        }
        
        client = await self._get_client()
        try:
            # Use shorter timeout for image descriptions
            img_timeout = httpx.Timeout(
                connect=self.CONNECT_TIMEOUT,
                read=30.0,
                write=self.WRITE_TIMEOUT,
                pool=self.POOL_TIMEOUT
            )
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=img_timeout
            )
            if response.status_code != 200:
                return f"[Image description failed: API error {response.status_code}]"
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"]
        except httpx.TimeoutException:
            return f"[Image description failed: Request timeout after 30s]"
        except Exception as e:
            return f"[Image description failed: {str(e)}]"
    
    async def extract_from_chunk(self, content: str, section_title: str = "", custom_prompt_template: str = None, custom_temperature: float = None) -> str:
        """Extract key facts/statements from a document chunk using configured AI API.
        
        Phase 2: Extraction - extracts matching sentences and key facts from the chunk.
        """
        # Skip empty or whitespace-only content
        if not content or not content.strip():
            return ""
        
        # Estimate tokens (rough approximation: 1 token ≈ 4 characters)
        estimated_tokens = len(content) // 4
        max_context = self.settings.max_context_tokens or 4096
        
        # Truncate content if it exceeds context window
        buffer_tokens = 300 + self.settings.max_summary_tokens
        max_content_tokens = max_context - buffer_tokens
        
        if estimated_tokens > max_content_tokens:
            max_chars = max_content_tokens * 4
            content = content[:max_chars] + "\n\n[Content truncated due to length]"
        
        # Use custom prompt template from profile if provided, otherwise use default extraction prompt
        default_template = """Extract the key facts, requirements, and important statements from the following technical document section.

Section: {section_title}

Content:
{content}

Extract the key facts and requirements as bullet points. Focus on:
- Requirements (shall, must, will)
- Specifications and numbers
- Important procedures or conditions
- Action items or deliverables

Extracted facts:"""
        
        prompt_template = custom_prompt_template if custom_prompt_template else default_template
        
        # Ensure template is not empty
        if not prompt_template or not prompt_template.strip():
            prompt_template = default_template
        
        prompt = prompt_template.format(
            content=content,
            section_title=section_title
        )
        
        # Final safety check
        if not prompt or not prompt.strip():
            print(f"[AIClient] ERROR: Prompt is empty after template formatting. Using fallback.")
            prompt = f"Extract key facts from this technical content:\n\n{content[:2000]}"
        
        # Use custom temperature from profile if provided
        temperature = custom_temperature if custom_temperature is not None else self.settings.temperature
        
        headers = {
            "Content-Type": "application/json"
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "You are a technical document analyzer. Extract key facts and requirements from the provided content. Output ONLY the extracted facts as bullet points. Do not include any thinking, planning, or meta-commentary."},
                {"role": "user", "content": prompt}
            ],
            "max_tokens": self.settings.max_summary_tokens,
            "temperature": temperature
        }
        
        client = await self._get_client()
        import time
        chunk_start = time.time()
        print(f"[AIClient] extract_from_chunk: Starting API request at {time.strftime('%H:%M:%S')}")
        try:
            data = await self._make_api_request(client, headers, payload, "extract_from_chunk")
            chunk_duration = time.time() - chunk_start
            print(f"[AIClient] extract_from_chunk: API request completed in {chunk_duration:.1f}s")
            return data["choices"][0]["message"]["content"]
        except httpx.TimeoutException:
            chunk_duration = time.time() - chunk_start
            print(f"[AIClient] extract_from_chunk: Timeout after {chunk_duration:.1f}s")
            return f"[Extraction timeout]"
        except Exception as e:
            chunk_duration = time.time() - chunk_start
            print(f"[AIClient] extract_from_chunk: Error after {chunk_duration:.1f}s: {e}")
            return f"[Extraction failed: {str(e)}]"

    async def test_connection(self) -> Dict[str, Any]:
        """Test API connection by sending a simple prompt"""
        try:
            # Send a simple test prompt
            test_prompt = "Say 'OK' and nothing else."
            
            headers = {
                "Content-Type": "application/json"
            }
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
            
            payload = {
                "model": self.model,
                "messages": [
                    {"role": "user", "content": test_prompt}
                ],
                "max_tokens": 10,
                "temperature": 0
            }
            
            # Use shorter timeout for connection test
            test_timeout = httpx.Timeout(
                connect=10.0,
                read=15.0,
                write=5.0,
                pool=5.0
            )
            
            # Use shared client but with custom timeout for this request
            client = await self._get_client()
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=test_timeout
            )
            response.raise_for_status()
            data = response.json()
            
            # Check if we got a valid response
            if "choices" in data and len(data["choices"]) > 0:
                content = data["choices"][0].get("message", {}).get("content", "")
                return {"success": True, "response": content.strip()}
            else:
                return {"success": False, "error": "Invalid response format"}
                    
        except httpx.TimeoutException:
            return {"success": False, "error": f"Connection timeout (connect: 10s, read: 15s)"}
        except Exception as e:
            return {"success": False, "error": str(e)}