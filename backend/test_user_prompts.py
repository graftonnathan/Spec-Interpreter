#!/usr/bin/env python3
"""Test Moonshot API with different user prompts at temperature 1.0."""

import httpx
import asyncio

API_KEY = "sk-MVFabbUzk8STncJOfrqDDn7tDayf3cfriCvyLSW7KqwXSddC"
API_URL = "https://api.moonshot.ai/v1"
MODEL = "kimi-k2.5"

async def test_user_prompt(user_prompt: str, description: str):
    """Test API call with specific user prompt."""
    print(f"\n{'='*60}")
    print(f"Testing: {description}")
    print(f"User prompt: '{user_prompt[:80]}...'")
    print(f"{'='*60}")
    
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {API_KEY}"
    }
    
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "user", "content": user_prompt}
        ],
        "max_tokens": 100,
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
                print(f"Response content: '{content[:200]}...'" if len(content) > 200 else f"Response content: '{content}'")
                
                if not content or not content.strip():
                    print("⚠️  WARNING: Empty/blank response received!")
                return content
            else:
                print(f"Error: {response.text}")
                return None
                
    except Exception as e:
        print(f"Exception: {e}")
        return None

async def main():
    print("Testing Moonshot API kimi-k2.5 with different user prompts at temperature=1.0")
    
    # Test 1: Simple hello
    await test_user_prompt(
        "Hello, how are you?",
        "Simple greeting"
    )
    
    # Test 2: Direct instruction
    await test_user_prompt(
        "Say 'OK' and nothing else.",
        "Direct instruction"
    )
    
    # Test 3: Summarize request
    await test_user_prompt(
        "Summarize this: The quick brown fox jumps over the lazy dog.",
        "Simple summarize"
    )
    
    # Test 4: Current app prompt format
    await test_user_prompt(
        """Please summarize the following technical document section.

Section: Test Section

Content:
This is a test document about API temperature settings. The document explains that temperature controls randomness in model outputs.

Provide a concise summary of the key points:""",
        "Current app prompt format"
    )

if __name__ == "__main__":
    asyncio.run(main())
