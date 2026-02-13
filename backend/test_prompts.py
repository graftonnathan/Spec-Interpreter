#!/usr/bin/env python3
"""Test Moonshot API with different system prompts at temperature 1.0."""

import httpx
import asyncio

API_KEY = "sk-MVFabbUzk8STncJOfrqDDn7tDayf3cfriCvyLSW7KqwXSddC"
API_URL = "https://api.moonshot.ai/v1"
MODEL = "kimi-k2.5"

async def test_prompt(system_prompt: str, user_prompt: str, description: str):
    """Test API call with specific prompts."""
    print(f"\n{'='*60}")
    print(f"Testing: {description}")
    print(f"System prompt: '{system_prompt[:80]}...'")
    print(f"{'='*60}")
    
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {API_KEY}"
    }
    
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        "max_tokens": 100,
        "temperature": 1.0  # Must be 1.0 for kimi-k2.5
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
    print("Testing Moonshot API kimi-k2.5 with different prompts at temperature=1.0")
    
    user_prompt = "Please summarize: This is a test document about API temperature settings. The document explains that temperature controls randomness in model outputs."
    
    # Test 1: Current restrictive system prompt
    await test_prompt(
        "You are a technical document summarizer. Output ONLY the summary text. Do not include any thinking, planning, approach explanations, or meta-commentary. Start directly with the summary content.",
        user_prompt,
        "Current restrictive system prompt"
    )
    
    # Test 2: No system prompt
    await test_prompt(
        "",
        user_prompt,
        "Empty system prompt"
    )
    
    # Test 3: Simple system prompt
    await test_prompt(
        "You are a helpful assistant.",
        user_prompt,
        "Simple system prompt"
    )
    
    # Test 4: No system prompt, all in user
    await test_prompt(
        "You are a technical document summarizer.",
        user_prompt,
        "Basic system prompt"
    )
    
    # Test 5: Just user message, no system
    print(f"\n{'='*60}")
    print(f"Testing: No system message at all")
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
            else:
                print(f"Error: {response.text}")
    except Exception as e:
        print(f"Exception: {e}")

if __name__ == "__main__":
    asyncio.run(main())
