# Polished LQA - AI Assisted Proofreading

This application provides an AI-powered LQA (Language Quality Assurance) tool for translators and proofreaders. It uses OpenAI-compatible LLMs to analyze translation quality based on strict criteria.

## Features

- **Source & Target Comparison**: Load subtitle files (.srt) or plain text files.
- **AI Analysis**: Detailed critique of mistranslations, omissions, over-transcreation, and stiffness.
- **Structured Output**: Clear, sentence-by-sentence analysis with scores and suggestions.
- **Customizable Backend**: Works with OpenAI or any OpenAI-compatible API (e.g., local LLMs, Azure).

## Installation

1.  Ensure you have Python 3.10+ installed.
2.  Install dependencies:

    ```bash
    pip install pyside6 openai pydantic python-dotenv
    ```

    Or if you use `uv`:
    ```bash
    uv pip install pyside6 openai pydantic python-dotenv
    ```

## Usage

1.  Run the application:

    ```bash
    python main.py
    ```

2.  **Settings**: Click "Settings" to configure your API Key, Base URL, and Model.
3.  **Load Files**: Load your Source and Target files (SRT or Text).
4.  **Analyze**: Click "Start LQA Analysis".

## Project Structure

- `src/backend`: LLM interaction and prompts.
- `src/frontend`: PySide6 GUI.
- `src/utils`: File parsing utilities.
