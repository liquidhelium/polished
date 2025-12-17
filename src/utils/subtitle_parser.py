import re
from typing import List, Dict, Union

def time_str_to_seconds(time_str: str) -> float:
    """Converts SRT timestamp (00:00:00,000) to seconds."""
    hours, minutes, seconds = time_str.replace(',', '.').split(':')
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)

def parse_srt(file_path: str) -> List[Dict]:
    """
    Parses an SRT file and returns a list of subtitle objects.
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
    except UnicodeDecodeError:
        with open(file_path, 'r', encoding='gbk') as f: # Try GBK if utf-8 fails
            content = f.read()
            
    # Regex to match SRT blocks
    # Group 1: Index
    # Group 2: Start Time
    # Group 3: End Time
    # Group 4: Text
    pattern = re.compile(r'(\d+)\s+(\d{2}:\d{2}:\d{2},\d{3})\s-->\s(\d{2}:\d{2}:\d{2},\d{3})\s+(.*?)(?=\n\s*\n|\Z)', re.DOTALL)
    
    matches = pattern.findall(content)
    
    subtitles = []
    for index, start_time, end_time, text in matches:
        clean_text = text.replace('\r\n', ' ').replace('\n', ' ').strip()
        subtitles.append({
            "index": int(index),
            "start": start_time,
            "end": end_time,
            "start_seconds": time_str_to_seconds(start_time),
            "end_seconds": time_str_to_seconds(end_time),
            "text": clean_text
        })
        
    return subtitles

def load_text_file(file_path: str) -> List[Dict]:
    """Loads a plain text file and treats each line as a subtitle without timestamp."""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
    except UnicodeDecodeError:
        with open(file_path, 'r', encoding='gbk') as f:
            content = f.read()
            
    lines = content.splitlines()
    subtitles = []
    for i, line in enumerate(lines):
        if line.strip():
            subtitles.append({
                "index": i + 1,
                "start": "00:00:00,000",
                "end": "00:00:00,000",
                "start_seconds": 0.0,
                "end_seconds": 0.0,
                "text": line.strip()
            })
    return subtitles

def load_file_content(file_path: str) -> List[Dict]:
    """Determines file type and loads content as list of subtitle dicts."""
    if file_path.lower().endswith('.srt'):
        return parse_srt(file_path)
    else:
        return load_text_file(file_path)
