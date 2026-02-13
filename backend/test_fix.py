#!/usr/bin/env python3
"""Verify the fix - test summarization with working model."""

import httpx
import asyncio

API_KEY = "sk-MVFabbUzk8STncJOfrqDDn7tDayf3cfriCvyLSW7KqwXSddC"
API_URL = "https://api.moonshot.ai/v1"

async def test_summarize(model: str, description: str):
    """Test summarization with specific model."""
    print(f"\n{'='*60}")
    print(f"Testing summarization with: {model} ({description})")
    print(f"{'='*60}")
    
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {API_KEY}"
    }
    
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are a technical document summarizer. Output ONLY the summary text. Do not include any thinking, planning, approach explanations, or meta-commentary. Start directly with the summary content."},
            {"role": "user", "content": """Please summarize the following technical document section.

Section: Temperature Settings

Content:
This is a test document about API temperature settings. The document explains that temperature controls randomness in model outputs. Higher temperatures produce more random outputs, while lower temperatures produce more deterministic outputs. Temperature must be set to exactly 1.0 for kimi-k2.5 model.

Provide a concise summary of the key points:"""}
        ],
        "max_tokens": 150,
        "temperature": 1.0
    }
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{API_URL}/chat/completions",
                headers=headers,
                json=payload,
                timeout=30.0
            )
            
            print(f"Status: {response.status_code}")
            
            if response.status_code == 200:
                data = response.json()
                content = data["choices"][0]["message"]["content"]
                print(f"Response length: {len(content)} chars")
                print(f"Response: '{content}'")
                
                if content and content.strip():
                    print("✅ SUCCESS: Got non-empty summary!")
                    return True
                else:
                    print("❌ FAILED: Empty response!")
                    return False
            else:
                print(f"Error: {response.text}")
                return False
                
    except Exception as e:
        print(f"Exception: {e}")
        return False

async def main():
    print("Testing summarization with different models")
    
    # Test broken model
    broken = await test_summarize("kimi-k2.5", "BROKEN MODEL")
    
    # Test working model
    working = await test_summarize("kimi-k2-0905-preview", "WORKING MODEL")
    
    print(f"\n{'='*60}")
    print("SUMMARY")
    print(f"{'='*60}")
    print(f"kimi-k2.5: {'BROKEN - returns blank' if not broken else 'WORKING'}")
    print(f"kimi-k2-0905-preview: {'WORKING' if working else 'BROKEN'}")
    
    if not broken and working:
        print("\n✅ CONFIRMED: The model name is the issue!")
        print("   Fix: Change model from 'kimi-k2.5' to 'kimi-k2-0905-preview'")

if __name__ == "__main__":
    asyncio.run(main())
