# run_docling.py

import sys
from docling.document_converter import DocumentConverter
from deep_translator import GoogleTranslator

def translate_to_english(text: str) -> str:
    """Translate text to English using Google Translator in chunks to avoid limits."""
    if not text or not text.strip():
        return text

    try:
        translator = GoogleTranslator(source='hi', target='en')
        max_length = 1500
        paragraphs = text.split('\n')
        translated_chunks = []
        current_chunk = ""
        import time
        
        for p in paragraphs:
            if len(current_chunk) + len(p) + 1 > max_length:
                if current_chunk.strip():
                    try:
                        translated_chunks.append(translator.translate(current_chunk))
                        time.sleep(2)  # pause to avoid rate limits
                    except Exception as e:
                        print(f"Chunk translation error: {e}")
                        translated_chunks.append(f"\n[Translation Failed] {current_chunk}")
                current_chunk = p + "\n"
            else:
                current_chunk += p + "\n"
                
        if current_chunk.strip():
            try:
                translated_chunks.append(translator.translate(current_chunk))
            except Exception as e:
                print(f"Chunk translation error: {e}")
                translated_chunks.append(f"\n[Translation Failed] {current_chunk}")
            
        return "".join(translated_chunks) if translated_chunks else text
    except Exception as e:
        print(f"Translation error: {e}")
        return text

def main():
    # Get document path from command line arguments or use default
    if len(sys.argv) > 1:
        file_path = sys.argv[1]
    else:
        file_path = "example.pdf"

    print(f"Extracting text from {file_path} using Docling...")
    try:
        converter = DocumentConverter()
        result = converter.convert(file_path)
        text = result.document.export_to_markdown()
    except Exception as e:
        print(f"Extraction error: {e}")
        sys.exit(1)

    print("\n===== EXTRACTED TEXT (Preview) =====\n")
    # Carefully print some preview to avoid console encoding issues
    preview = text[:500] + ("..." if len(text) > 500 else "")
    try:
        print(preview)
    except UnicodeEncodeError:
        print(preview.encode(sys.stdout.encoding, errors='replace').decode(sys.stdout.encoding))

    print("\nTranslating to English (this may take a while to avoid limits)...")
    translated_text = translate_to_english(text)

    # Save output to file without issues
    try:
        with open("output.txt", "w", encoding="utf-8") as f:
            f.write(translated_text)
        print("\nEnglish output successfully saved to output.txt")
    except Exception as e:
        print(f"\nError saving to file: {e}")

if __name__ == "__main__":
    main()