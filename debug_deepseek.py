import sys
import os

print("Starting debug script...")
try:
    # Add backend directory to sys.path
    sys.path.append(os.path.join(os.getcwd(), 'backend'))
    
    from app.core.config import settings
    print(f"Loaded Settings. DeepSeek API Key: {settings.DEEPSEEK_API_KEY[:5]}...")
    
    from openai import OpenAI
    import httpx
    print("Imported OpenAI and httpx.")
    
    def debug_deepseek():
        print("Debugging DeepSeek Connection...")
        try:
            http_client = httpx.Client(trust_env=False, timeout=30.0)
            client = OpenAI(
                api_key=settings.DEEPSEEK_API_KEY,
                base_url=settings.DEEPSEEK_BASE_URL,
                http_client=http_client
            )
            
            print(f"Sending request to {settings.DEEPSEEK_BASE_URL}...")
            response = client.chat.completions.create(
                model="deepseek-chat",
                messages=[{"role": "user", "content": "Ping"}],
                timeout=30.0
            )
            print("Response received successfully!")
            try:
                print(f"Response: {response.choices[0].message.content}")
            except Exception as pe:
                print("Could not print full response due to encoding, but connection is OK!")
            
        except Exception as e:
            print(f"DeepSeek Failed: {e}")
            import traceback
            traceback.print_exc()

    if __name__ == "__main__":
        debug_deepseek()
        
except Exception as e:
    print(f"Top-level Error: {e}")
    import traceback
    traceback.print_exc()
