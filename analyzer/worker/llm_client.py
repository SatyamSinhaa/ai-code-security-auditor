import os
import json
import structlog
import google.generativeai as genai
from google.api_core.exceptions import ResourceExhausted, ServiceUnavailable, RetryError
from tenacity import retry, wait_exponential, stop_after_attempt, retry_if_exception_type

logger = structlog.get_logger()

class LLMClient:
    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise EnvironmentError("GEMINI_API_KEY environment variable is missing")
            
        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel('gemini-2.5-flash')
        
        prompt_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "prompts", "security_audit.txt")
        with open(prompt_path, "r", encoding="utf-8") as f:
            self.prompt_template = f.read()

    @retry(
        wait=wait_exponential(multiplier=1, min=4, max=60),
        stop=stop_after_attempt(5),
        retry=retry_if_exception_type((ResourceExhausted, ServiceUnavailable, RetryError)),
        before_sleep=lambda retry_state: logger.warning("retrying llm api call", attempt=retry_state.attempt_number)
    )
    def analyze_chunks(self, repo_url: str, file_path: str, chunks: list[dict]) -> dict:
        if not chunks:
            return {"vulnerabilities": [], "bugs": [], "optimizations": []}
            
        # Format the code chunks for the prompt
        formatted_chunks = []
        for c in chunks:
            formatted_chunks.append(f"Lines {c['start_line']}-{c['end_line']}:\n```\n{c['chunk_text']}\n```")
            
        prompt = self.prompt_template.format(
            repo_url=repo_url,
            file_path=file_path,
            code_chunks="\n\n".join(formatted_chunks)
        )
        
        logger.info("calling gemini api", file_path=file_path)
        
        response = self.model.generate_content(
            prompt,
            generation_config=genai.types.GenerationConfig(
                temperature=0.1, # Low temperature for deterministic analysis
                response_mime_type="application/json",
            )
        )
        
        try:
            text = response.text.strip()
            # Strip markdown code fences if Gemini wraps the JSON despite the MIME type
            if text.startswith("```"):
                lines = text.splitlines()
                # Remove opening fence (```json or ```) and closing fence (```)
                text = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
            result = json.loads(text)
            return result
        except json.JSONDecodeError:
            logger.error("failed to parse llm response as json", text=response.text)
            return {"vulnerabilities": [], "bugs": [], "optimizations": []}
        except ValueError as e:
            # Gemini raises ValueError if the response was blocked by safety filters
            logger.warning("llm response blocked by safety filters", error=str(e), file_path=file_path)
            return {"vulnerabilities": [], "bugs": [], "optimizations": []}
        except Exception as e:
            logger.error("unexpected error processing llm response", error=str(e), file_path=file_path)
            return {"vulnerabilities": [], "bugs": [], "optimizations": []}
