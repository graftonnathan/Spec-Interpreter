import fitz  # PyMuPDF
import os
import re
import hashlib
from pathlib import Path
from typing import List, Dict, Tuple, Optional
import pytesseract
from PIL import Image
import io

# Token counting for chunk size management
try:
    import tiktoken
    TIKTOKEN_AVAILABLE = True
except ImportError:
    TIKTOKEN_AVAILABLE = False


def count_tokens(text: str, encoding_name: str = "cl100k_base") -> int:
    """Count tokens in text using tiktoken or fallback to estimation."""
    if not text:
        return 0
    if TIKTOKEN_AVAILABLE:
        try:
            encoding = tiktoken.get_encoding(encoding_name)
            return len(encoding.encode(text))
        except Exception:
            pass
    # Fallback: rough estimate (~4 chars per token for English text)
    return len(text) // 4


def split_text_by_tokens(text: str, max_tokens: int, encoding_name: str = "cl100k_base") -> List[str]:
    """Split text into chunks that each fit within max_tokens."""
    if not text:
        return []
    
    # If text is already small enough, return as-is
    if count_tokens(text, encoding_name) <= max_tokens:
        return [text]
    
    if TIKTOKEN_AVAILABLE:
        try:
            encoding = tiktoken.get_encoding(encoding_name)
            tokens = encoding.encode(text)
            
            chunks = []
            for i in range(0, len(tokens), max_tokens):
                chunk_tokens = tokens[i:i + max_tokens]
                chunk_text = encoding.decode(chunk_tokens)
                chunks.append(chunk_text)
            return chunks
        except Exception:
            pass
    
    # Fallback: split by characters (rough approximation)
    # Estimate chars per token as 4
    max_chars = max_tokens * 4
    chunks = []
    for i in range(0, len(text), max_chars):
        chunks.append(text[i:i + max_chars])
    return chunks

class PDFProcessor:
    def __init__(self, upload_dir: str = None, images_dir: str = None):
        # Use absolute paths based on the directory containing this file
        base_dir = Path(__file__).parent.absolute()
        self.upload_dir = Path(upload_dir) if upload_dir else base_dir / "uploads"
        self.images_dir = Path(images_dir) if images_dir else base_dir / "extracted_images"
        self.upload_dir.mkdir(exist_ok=True)
        self.images_dir.mkdir(exist_ok=True)
    
    def sanitize_filename(self, filename: str) -> str:
        """Sanitize filename to handle spaces, special chars, and long names"""
        # Get extension
        stem = Path(filename).stem
        suffix = Path(filename).suffix
        
        # Replace spaces and special chars with underscores
        # Keep alphanumeric, dashes, and underscores
        sanitized = re.sub(r'[^\w\-]', '_', stem)
        
        # Limit length to 100 chars for the stem
        if len(sanitized) > 100:
            # Add a hash to keep uniqueness for long names
            name_hash = hashlib.md5(stem.encode()).hexdigest()[:8]
            sanitized = sanitized[:80] + "_" + name_hash
        
        return sanitized + suffix
    
    def save_upload(self, filename: str, content: bytes) -> Path:
        """Save uploaded PDF to disk with sanitized filename"""
        safe_filename = self.sanitize_filename(filename)
        filepath = self.upload_dir / safe_filename
        
        # Handle duplicates by appending a counter
        counter = 1
        original_filepath = filepath
        while filepath.exists():
            stem = original_filepath.stem
            suffix = original_filepath.suffix
            filepath = self.upload_dir / f"{stem}_{counter}{suffix}"
            counter += 1
        
        with open(filepath, "wb") as f:
            f.write(content)
        return filepath
    
    def process_large_pdf(self, pdf_path: Path, chunk_size: int = 50, 
                          progress_callback=None) -> Dict:
        """Process large PDFs in chunks to manage memory"""
        doc = fitz.open(pdf_path)
        total_pages = len(doc)
        
        sections = []
        current_section = {"title": "Introduction", "content": "", "page_start": 1, "page_end": 1}
        
        for start in range(0, total_pages, chunk_size):
            end = min(start + chunk_size, total_pages)
            
            if progress_callback:
                progress_callback(start, total_pages, f"Processing pages {start+1}-{end}...")
            
            for page_num in range(start, end):
                page = doc[page_num]
                blocks = page.get_text("dict")["blocks"]
                
                for block in blocks:
                    if "lines" not in block:
                        continue
                        
                    for line in block["lines"]:
                        for span in line["spans"]:
                            text = span["text"].strip()
                            if not text:
                                continue
                            current_section["content"] += text + " "
                            current_section["page_end"] = page_num + 1
            
            # Periodically save memory
            if start % (chunk_size * 2) == 0:
                import gc
                gc.collect()
        
        if current_section["content"].strip():
            sections.append(current_section)
        
        doc.close()
        return {"sections": sections, "total_pages": total_pages}
    
    def extract_text_with_structure(self, pdf_path: Path, header_threshold: int = 12) -> List[Dict]:
        """Extract text with section detection based on font sizes"""
        doc = fitz.open(pdf_path)
        sections = []
        current_section = {"title": "Introduction", "content": "", "page_start": 1, "page_end": 1}
        
        for page_num in range(len(doc)):
            page = doc[page_num]
            blocks = page.get_text("dict")["blocks"]
            
            for block in blocks:
                if "lines" not in block:
                    continue
                    
                for line in block["lines"]:
                    for span in line["spans"]:
                        text = span["text"].strip()
                        if not text:
                            continue
                            
                        font_size = span["size"]
                        
                        # Detect headers by font size
                        if font_size >= header_threshold and len(text) < 200:
                            # Save previous section
                            if current_section["content"].strip():
                                sections.append(current_section)
                            
                            # Start new section
                            current_section = {
                                "title": text,
                                "content": "",
                                "page_start": page_num + 1,
                                "page_end": page_num + 1
                            }
                        else:
                            current_section["content"] += text + " "
                            current_section["page_end"] = page_num + 1
        
        # Add final section
        if current_section["content"].strip():
            sections.append(current_section)
        
        doc.close()
        return sections
    
    def extract_images(self, pdf_path: Path, doc_id: int, ocr_enabled: bool = True, 
                       min_width: int = 100, min_height: int = 100) -> List[Dict]:
        """Extract images from PDF and run OCR
        
        Args:
            pdf_path: Path to the PDF file
            doc_id: Document ID for filename generation
            ocr_enabled: Whether to run OCR on images
            min_width: Minimum width in pixels to consider an image (filters out fragments)
            min_height: Minimum height in pixels to consider an image (filters out fragments)
        """
        doc = fitz.open(pdf_path)
        images = []
        seen_hashes = set()  # Track unique images by content hash to deduplicate
        
        for page_num in range(len(doc)):
            page = doc[page_num]
            image_list = page.get_images(full=True)
            
            for img_index, img in enumerate(image_list, start=1):
                xref = img[0]
                
                try:
                    base_image = doc.extract_image(xref)
                    image_bytes = base_image["image"]
                    image_ext = base_image["ext"]
                    
                    # Skip very small images (likely fragments or icons)
                    # Get image info from the image list
                    # img format: (xref, smask, width, height, bpc, colorspace, name, altname)
                    img_width = img[2] if len(img) > 2 else 0
                    img_height = img[3] if len(img) > 3 else 0
                    
                    if img_width < min_width or img_height < min_height:
                        # Skip tiny images - they're likely fragments or icons
                        continue
                    
                    # Deduplicate by content hash
                    content_hash = hashlib.md5(image_bytes).hexdigest()
                    if content_hash in seen_hashes:
                        # Skip duplicate images (same image repeated on multiple pages)
                        continue
                    seen_hashes.add(content_hash)
                    
                    # Convert to PNG for browser compatibility
                    img_filename = f"doc_{doc_id}_page_{page_num+1}_img_{img_index}.png"
                    img_path = self.images_dir / img_filename
                    
                    try:
                        # Open with PIL and convert to RGB if needed
                        pil_image = Image.open(io.BytesIO(image_bytes))
                        
                        # Convert to RGB if necessary (for CMYK, palette, etc.)
                        if pil_image.mode in ('RGBA', 'P', 'CMYK', 'L'):
                            pil_image = pil_image.convert('RGB')
                        
                        # Double-check size after loading (PIL may report different dimensions)
                        if pil_image.width < min_width or pil_image.height < min_height:
                            continue
                        
                        # Save as PNG
                        pil_image.save(img_path, 'PNG')
                        
                        # Run OCR if enabled
                        ocr_text = ""
                        if ocr_enabled:
                            try:
                                ocr_text = pytesseract.image_to_string(pil_image)
                            except Exception as e:
                                ocr_text = f"OCR failed: {str(e)}"
                    except Exception as e:
                        # Fallback: save original if conversion fails
                        img_filename = f"doc_{doc_id}_page_{page_num+1}_img_{img_index}.{image_ext}"
                        img_path = self.images_dir / img_filename
                        with open(img_path, "wb") as f:
                            f.write(image_bytes)
                        ocr_text = f"Image conversion failed: {str(e)}"
                    
                    images.append({
                        "page_number": page_num + 1,
                        "image_path": img_filename,
                        "ocr_text": ocr_text,
                        "width": img_width,
                        "height": img_height
                    })
                    
                except Exception as e:
                    # Skip images that can't be extracted
                    print(f"Warning: Could not extract image {img_index} on page {page_num + 1}: {e}")
                    continue
        
        doc.close()
        return images
    
    def get_page_count(self, pdf_path: Path) -> int:
        """Get total page count of PDF"""
        doc = fitz.open(pdf_path)
        count = len(doc)
        doc.close()
        return count

    def apply_max_chunk_size(self, sections: List[Dict], max_chunk_tokens: int, buffer_tokens: int = 500) -> List[Dict]:
        """
        Apply maximum chunk size limit using token counting.
        Splits sections that exceed the token limit into smaller chunks.
        
        Args:
            sections: List of section dicts with 'title', 'content', 'page_start', 'page_end'
            max_chunk_tokens: Maximum tokens allowed per chunk
            buffer_tokens: Buffer to reserve for prompt overhead
        
        Returns:
            List of sections with large content split into smaller chunks
        """
        if not max_chunk_tokens or max_chunk_tokens <= 0:
            return sections
        
        effective_max = max_chunk_tokens - buffer_tokens
        if effective_max < 100:
            effective_max = max_chunk_tokens  # Don't go too small
        
        result = []
        for section in sections:
            content = section.get("content", "")
            if not content:
                continue
            
            # Check if this section fits within the token limit
            total_text = f"{section.get('title', '')}\n\n{content}"
            token_count = count_tokens(total_text)
            
            if token_count <= effective_max:
                # Section fits, keep as-is
                result.append(section)
            else:
                # Section is too large, split it
                content_tokens = count_tokens(content)
                
                # Calculate how much content we can fit
                title_tokens = count_tokens(section.get("title", "") + "\n\n")
                available_content_tokens = effective_max - title_tokens
                
                if available_content_tokens < 50:
                    available_content_tokens = effective_max // 2  # Ensure we can fit something
                
                # Split content into token-sized chunks
                content_chunks = split_text_by_tokens(content, available_content_tokens)
                
                # Create a section for each chunk
                for idx, chunk_content in enumerate(content_chunks):
                    if not chunk_content.strip():
                        continue
                    
                    chunk_title = section.get("title", "Section")
                    if len(content_chunks) > 1:
                        chunk_title = f"{chunk_title} (Part {idx + 1}/{len(content_chunks)})"
                    
                    result.append({
                        "title": chunk_title,
                        "content": chunk_content,
                        "page_start": section.get("page_start", 1),
                        "page_end": section.get("page_end", 1)
                    })
        
        return result

    def apply_min_chunk_size(self, sections: List[Dict], min_chunk_tokens: int = 500) -> List[Dict]:
        """
        Apply minimum chunk size by merging small chunks together.
        
        Args:
            sections: List of section dicts with 'title', 'content', 'page_start', 'page_end'
            min_chunk_tokens: Minimum tokens per chunk (default 500)
        
        Returns:
            List of sections with small chunks merged together
        """
        if not min_chunk_tokens or min_chunk_tokens <= 0:
            return sections
        
        if not sections:
            return []
        
        result = []
        current_chunk = None
        
        for section in sections:
            content = section.get("content", "")
            title = section.get("title", "Section")
            
            if not content.strip():
                continue
            
            # Calculate token count for this section
            total_text = f"{title}\n\n{content}"
            token_count = count_tokens(total_text)
            
            if current_chunk is None:
                # Start a new chunk
                current_chunk = {
                    "title": title,
                    "content": content,
                    "page_start": section.get("page_start", 1),
                    "page_end": section.get("page_end", 1),
                    "_token_count": token_count
                }
            else:
                # Check if current chunk is already large enough
                if current_chunk["_token_count"] >= min_chunk_tokens:
                    # Save current chunk and start new one
                    del current_chunk["_token_count"]  # Remove internal tracking
                    result.append(current_chunk)
                    current_chunk = {
                        "title": title,
                        "content": content,
                        "page_start": section.get("page_start", 1),
                        "page_end": section.get("page_end", 1),
                        "_token_count": token_count
                    }
                else:
                    # Merge with current chunk
                    current_chunk["content"] += "\n\n" + content
                    # Update title if different (concatenate with / separator)
                    if title != current_chunk["title"] and title not in current_chunk["title"]:
                        current_chunk["title"] = f"{current_chunk['title']} / {title}"
                    # Update page range
                    current_chunk["page_end"] = section.get("page_end", current_chunk["page_end"])
                    # Update token count
                    current_chunk["_token_count"] = count_tokens(
                        f"{current_chunk['title']}\n\n{current_chunk['content']}"
                    )
            
            # If current chunk is now large enough, save it
            if current_chunk["_token_count"] >= min_chunk_tokens:
                del current_chunk["_token_count"]
                result.append(current_chunk)
                current_chunk = None
        
        # Don't forget the last chunk
        if current_chunk is not None:
            del current_chunk["_token_count"]
            result.append(current_chunk)
        
        return result
    
    def chunk_by_pages(self, pdf_path: Path, pages_per_chunk: int = 5) -> List[Dict]:
        """Alternative chunking strategy: by page groups"""
        doc = fitz.open(pdf_path)
        chunks = []
        
        for start_page in range(0, len(doc), pages_per_chunk):
            end_page = min(start_page + pages_per_chunk, len(doc))
            content = ""
            
            for page_num in range(start_page, end_page):
                content += doc[page_num].get_text()
            
            chunks.append({
                "title": f"Pages {start_page + 1}-{end_page}",
                "content": content,
                "page_start": start_page + 1,
                "page_end": end_page
            })
        
        doc.close()
        return chunks