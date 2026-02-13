#!/usr/bin/env python3
"""Test Moonshot API with different models and verify API key."""

import httpx
import asyncio

API_KEY = "sk-MVFabbUzk8STncJOfrqDDn7tDayf3cfriCvyLSW7KqwXSddC"
API_URL = "https://api.moonshot.ai/v1"

async def test_model(model: str, description: str):
    """Test API call with specific model."""
    print(f"\n{'='*60}")
    print(f"Testing model: {model} ({description})")
    print(f"{'='*60}")
    
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {API_KEY}"
    }
    
    payload = {
        "model": model,
        "messages": [
            {"role": "user", "content": "Say 'OK'"}
        ],
        "max_tokens": 10,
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
                print(f"Response: '{content}'")
                return True
            else:
                print(f"Error: {response.text}")
                return False
                
    except Exception as e:
        print(f"Exception: {e}")
        return False

async def list_models():
    """List available models."""
    print(f"\n{'='*60}")
    print("Listing available models")
    print(f"{'='*60}")
    
    headers = {
        "Authorization": f"Bearer {API_KEY}"
    }
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{API_URL}/models",
                headers=headers,
                timeout=30.0
            )
            
            print(f"Status: {response.status_code}")
            
            if response.status_code == 200:
                data = response.json()
                print(f"Models: {data}")
            else:
                print(f"Error: {response.text}")
                
    except Exception as e:
        print(f"Exception: {e}")

async def main():
    print("Testing different Moonshot models")
    
    # List available models first
    await list_models()
    
    # Test different model names
    models = [
        ("kimi-k2.5", "Current app model"),
        ("kimi-k2-0905-preview", "From preset"),
        ("kimi-k2", "Short name"),
        ("kimi-latest", "Latest alias"),
    ]
    
    for model, desc in models:
        await test_model(model, desc)

if __name__ == "__main__":
    asyncio.run(main())
