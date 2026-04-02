"""Unified AI client wrapper for Claude, GPT, and Gemini"""

import os
import json
import anthropic
from dotenv import load_dotenv

# Load environment variables
load_dotenv()


def call_claude(system_prompt, user_prompt, response_format="text", model="claude-sonnet-4-20250514"):
    """
    Call Claude API with the given prompts.

    Args:
        system_prompt: System instructions for Claude
        user_prompt: User message/query
        response_format: "text" or "json" - if "json", parses response as JSON
        model: Claude model to use

    Returns:
        If response_format="json": parsed JSON object
        If response_format="text": string response
    """
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key or api_key == "your_anthropic_api_key_here":
        raise ValueError(
            "ANTHROPIC_API_KEY not set. Please add your API key to the .env file.\n"
            "Get your key from: https://console.anthropic.com"
        )

    client = anthropic.Anthropic(api_key=api_key)

    # Prepare messages
    messages = [{"role": "user", "content": user_prompt}]

    # Add JSON instruction if needed
    if response_format == "json":
        system_prompt += "\n\nYou must respond with valid JSON only. Do not include any text before or after the JSON object."

    try:
        # Make API call
        # Use 16K tokens for JSON responses to handle large scripts (especially with Arabic/non-Latin text)
        max_tokens = 16384 if response_format == "json" else 8192
        response = client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system_prompt,
            messages=messages
        )

        # Extract text from response
        response_text = response.content[0].text

        # Parse JSON if requested
        if response_format == "json":
            # Try to find JSON in the response (in case there's extra text)
            response_text = response_text.strip()

            # Remove markdown code blocks if present
            if response_text.startswith("```json"):
                response_text = response_text[7:]
            if response_text.startswith("```"):
                response_text = response_text[3:]
            if response_text.endswith("```"):
                response_text = response_text[:-3]

            response_text = response_text.strip()

            try:
                return json.loads(response_text)
            except json.JSONDecodeError as e:
                print(f"Warning: Failed to parse JSON response: {e}")
                print(f"Response length: {len(response_text)} characters")

                # Save the failed response to a debug file
                debug_file = "debug_json_response.txt"
                with open(debug_file, "w") as f:
                    f.write(response_text)
                print(f"Full response saved to: {debug_file}")

                print(f"Response preview (first 500 chars): {response_text[:500]}...")
                print(f"Response preview (last 500 chars): ...{response_text[-500:]}")
                raise

        return response_text

    except Exception as e:
        print(f"Error calling Claude API: {e}")
        raise


def call_ai(model, system_prompt, user_prompt, response_format="text"):
    """
    Unified AI call function that routes to appropriate provider.

    Currently supports:
    - Claude models (via Anthropic API)
    - GPT models (future)
    - Gemini models (future)

    Args:
        model: Model name (e.g., "claude-sonnet-4-20250514")
        system_prompt: System instructions
        user_prompt: User query
        response_format: "text" or "json"

    Returns:
        Response from the AI model
    """
    # Detect provider from model name
    if "claude" in model.lower():
        return call_claude(system_prompt, user_prompt, response_format, model)
    elif "gpt" in model.lower():
        # Future: implement OpenAI call
        raise NotImplementedError("GPT models not yet implemented")
    elif "gemini" in model.lower():
        # Future: implement Gemini call
        raise NotImplementedError("Gemini models not yet implemented")
    else:
        raise ValueError(f"Unknown model: {model}")
