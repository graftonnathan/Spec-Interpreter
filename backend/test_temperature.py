#!/usr/bin/env python3
"""Test Moonshot API with different temperatures to diagnose blank summary issue."""

import httpx
import asyncio

API_KEY = "sk-MVFabbUzk8STncJOfrqDDn7tDayf3cfriCvyLSW7KqwXSddC"
API_URL = "https://api.moonshot.ai/v1"
MODEL = "kimi-k2.5"

async def test_api(temperature: float, description: str):
    """Test API call with specific temperature."""
    print(f"\n{'='*60}")
    print(f"Testing with temperature={temperature} ({description})")
    print(f"{'='*60}")
    
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {API_KEY}"
    }
    
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": "You are a technical document summarizer. Output ONLY the summary text. Do not include any thinking, planning, approach explanations, or meta-commentary. Start directly with the summary content."},
            {"role": "user", "content": "Please summarize: This is a test document about API temperature settings. The document explains that temperature controls randomness in model outputs."}
        ],
        "max_tokens": 100,
        "temperature": temperature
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
                print(f"Response content: '{content}'")
                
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
    print("Testing Moonshot API with kimi-k2.5 and different temperatures")
    
    # Test different temperatures
    results = {}
    
    # Test temperature 1.0 (current setting)
    results[1.0] = await test_api(1.0, "Current forced setting for Moonshot")
    
    # Test temperature 0.7 (common default)
    results[0.7] = await test_api(0.7, "Common default")
    
    # Test temperature 0.1 (low/randomness)
    results[0.1] = await test_api(0.1, "Low randomness")
    
    # Test temperature 0.0 (deterministic)
    results[0.0] = await test_api(0.0, "Fully deterministic")
    
    # Summary
    print(f"\n{'='*60}")
    print("SUMMARY")
    print(f"{'='*60}")
    for temp, result in results.items():
        status = "✅ OK" if result and result.strip() else "❌ EMPTY/BLANK"
        print(f"Temperature {temp}: {status}")

if __name__ == "__main__":
    asyncio.run(main())
