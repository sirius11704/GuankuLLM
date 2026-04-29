import sys
import os

# Add backend directory to sys.path
sys.path.append(os.path.join(os.getcwd(), 'backend'))

from app.core.config import settings
from app.services.project_service import call_llm_text

def test_ai():
    print("Testing AI Configuration...")
    print("-" * 50)
    
    # 1. Check Config Values
    print(f"DeepSeek API Key (Config): {settings.DEEPSEEK_API_KEY[:10]}******")
    print(f"DeepSeek Base URL: {settings.DEEPSEEK_BASE_URL}")
    print(f"Qwen API Key (Config): {settings.DASHSCOPE_API_KEY[:10]}******")
    
    # 2. Test DeepSeek
    print("\nTesting DeepSeek Connection...")
    try:
        # Manually force active model for test
        response = call_llm_text(
            prompt="Hello, this is a connection test. Reply with 'DeepSeek OK'.",
            system_prompt="You are a helpful assistant.",
            timeout=30.0
        )
        if response:
            print(f"DeepSeek Response: {response}")
        else:
            print("DeepSeek Failed: No response")
    except Exception as e:
        print(f"DeepSeek Error: {e}")

    # 3. Test Qwen (Need to mock active_model or temporarily switch it, 
    # but project_service.call_llm_text reads from DB/Config. 
    # Let's import the low-level client creator to test specific keys directly if possible,
    # or just trust the config check if DeepSeek works.
    # Actually, let's try to invoke the client creation logic directly to test the Qwen key.)
    
    from openai import OpenAI
    import httpx
    
    print("\nTesting Qwen Connection (Direct Client)...")
    try:
        client = OpenAI(
            api_key=settings.DASHSCOPE_API_KEY,
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
            http_client=httpx.Client(trust_env=False)
        )
        resp = client.chat.completions.create(
            model="qwen3.5-plus",
            messages=[{"role": "user", "content": "Hello, reply with 'Qwen OK'."}],
            timeout=10.0
        )
        print(f"Qwen Response: {resp.choices[0].message.content}")
    except Exception as e:
        print(f"Qwen Error: {e}")

if __name__ == "__main__":
    test_ai()
