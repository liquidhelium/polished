import json
import os
from openai import OpenAI
from .prompts import SYSTEM_PROMPT

class LQAClient:
    def __init__(self, api_key: str, base_url: str = None, model: str = "gpt-3.5-turbo"):
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = model

    def analyze_translation(self, source_text: str, target_text: str, context: str = "") -> dict:
        """
        Sends the source and target text to the LLM for LQA analysis.
        Returns a dictionary containing the analysis results.
        """
        user_message = f"Source:\n{source_text}\n\nTarget:\n{target_text}"
        
        system_prompt = SYSTEM_PROMPT
        if context:
            system_prompt += f"\n\nAdditional Context/Background Information:\n{context}"

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message}
                ],
                temperature=0.2, # Low temperature for consistent analysis
                response_format={"type": "json_object"}
            )

            content = response.choices[0].message.content
            if not content:
                raise ValueError("Empty response from LLM")

            result = json.loads(content)
            
            usage = {
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0
            }
            
            if response.usage:
                usage = {
                    "prompt_tokens": response.usage.prompt_tokens,
                    "completion_tokens": response.usage.completion_tokens,
                    "total_tokens": response.usage.total_tokens
                }
                
            return {
                "content": result,
                "usage": usage
            }

        except Exception as e:
            return {
                "content": {
                    "overall_evaluation": f"Error during analysis: {str(e)}",
                    "sentence_analysis": []
                },
                "usage": {"total_tokens": 0}
            }
