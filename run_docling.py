# run_docling.py
import os
import sys
from pathlib import Path
from docling.document_converter import DocumentConverter
from docling.datamodel.base_models import InputFormat
from docling.document_converter import PdfFormatOption
from docling.pipeline.standard_pdf_pipeline import StandardPdfPipeline
from docling_core.types.doc import PictureItem

try:
    import pytesseract
    from pdf2image import convert_from_path
    from PIL import Image, ImageOps
    import shutil

    PYTESSERACT_AVAILABLE = True

    # Determine tesseract executable path (try PATH first, then known install locations)
    def _find_tesseract_cmd():
        # Prefer tesseract from PATH
        path = shutil.which("tesseract")
        if path:
            return path

        # Allow overriding by env var
        env_path = os.environ.get("TESSERACT_CMD")
        if env_path:
            return env_path

        # Common Windows installer paths
        for candidate in [
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        ]:
            if os.path.isfile(candidate):
                return candidate

        return None

    tesseract_path = _find_tesseract_cmd()
    if tesseract_path:
        pytesseract.pytesseract.tesseract_cmd = tesseract_path

    # Point to the local tessdata folder containing hin.traineddata
    os.environ["TESSDATA_PREFIX"] = str(Path(__file__).parent / "tessdata")

    try:
        pytesseract.get_tesseract_version()
        TESSERACT_AVAILABLE = True
    except pytesseract.TesseractNotFoundError:
        TESSERACT_AVAILABLE = False
        print("Warning: Tesseract OCR engine not installed or not found at the configured path.")
        print(f"Attempted to use: {tesseract_path}")
        print("Install Tesseract from: https://github.com/UB-Mannheim/tesseract/wiki")
except ImportError:
    PYTESSERACT_AVAILABLE = False
    TESSERACT_AVAILABLE = False
    print("Warning: pytesseract/pdf2image not available. OCR features will be limited.")

try:
    from deep_translator import GoogleTranslator
    TRANSLATOR_AVAILABLE = True
except ImportError:
    TRANSLATOR_AVAILABLE = False
    print("Warning: deep-translator not available. Translation features will be disabled.")

def _preprocess_for_ocr(image: Image.Image) -> Image.Image:
    """Basic preprocessing to improve OCR accuracy."""
    # Convert to grayscale and boost contrast to help Tesseract
    image = image.convert("L")
    image = ImageOps.autocontrast(image)
    return image


def translate_to_english(text: str) -> str:
    """Translate text to English using Google Translator in chunks."""
    if not TRANSLATOR_AVAILABLE:
        return text
    if not text.strip():
        return text

    try:
        translator = GoogleTranslator(source='hi', target='en')
        
        # Google Translate limit is 5000 chars. Use 1500 to be safe and avoid rate limits.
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
                        time.sleep(5)
                    except Exception as e:
                        print(f"Chunk translation error: {e}")
                        translated_chunks.append(f"\n[Translation Failed] {current_chunk}")
                current_chunk = p + "\n"
            else:
                current_chunk += p + "\n"
                
        if current_chunk.strip():
            try:
                translated_chunks.append(translator.translate(current_chunk))
                time.sleep(5)
            except Exception as e:
                print(f"Chunk translation error: {e}")
                translated_chunks.append(f"\n[Translation Failed] {current_chunk}")
            
        return "".join(translated_chunks) if translated_chunks else text
    except Exception as e:
        print(f"Translation error: {e}")
        return text


def _ocr_with_best_psm(image: Image.Image) -> str:
    """Try multiple Tesseract PSM modes and return the result with highest average confidence."""
    best_text = None
    best_conf = -1.0

    for psm in [3, 6, 4, 1]:
        try:
            config = f"-l hin+eng --oem 1 --psm {psm}"
            raw_text = pytesseract.image_to_string(image, config=config)
            data = pytesseract.image_to_data(image, config=config, output_type=pytesseract.Output.DICT)
            confs = [int(c) for c in data.get("conf", []) if c not in ("-1", "")]
            avg_conf = sum(confs) / len(confs) if confs else 0.0

            if avg_conf > best_conf:
                best_conf = avg_conf
                best_text = raw_text
        except Exception:
            continue

    if best_text is not None:
        return best_text

    # Fallback
    return pytesseract.image_to_string(image, config="-l hin+eng --oem 1 --psm 3")


def extract_text_from_image(image_path):
    """Extract text from an image using pytesseract."""
    if not PYTESSERACT_AVAILABLE:
        return "pytesseract not available. Install with: pip install pytesseract pdf2image pillow"
    if not TESSERACT_AVAILABLE:
        return "Tesseract OCR engine not installed or not found at the configured path. Install from: https://github.com/UB-Mannheim/tesseract/wiki"

    try:
        image = Image.open(image_path)
        image = _preprocess_for_ocr(image)
        text = _ocr_with_best_psm(image)
        # Translate to English
        translated_text = translate_to_english(text)
        return f"Original: {text}\n\nTranslated to English: {translated_text}"
    except Exception as e:
        return f"Error extracting text from image: {e}"


def extract_text_from_pdf(pdf_path):
    """Extract text from PDF pages as images using pytesseract and pymupdf."""
    if not PYTESSERACT_AVAILABLE:
        return "pytesseract not available. Install with: pip install pytesseract pillow pymupdf"
    if not TESSERACT_AVAILABLE:
        return "Tesseract OCR engine not installed or not found at the configured path. Install from: https://github.com/UB-Mannheim/tesseract/wiki"

    try:
        import fitz  # pymupdf
    except ImportError:
        return "pymupdf is required but not installed. Install with: pip install pymupdf"

    try:
        doc = fitz.open(pdf_path)
        all_text = []
        for i in range(len(doc)):
            page = doc.load_page(i)
            # Render at higher resolution for better OCR results
            zoom = 2.0  # 2x resolution
            mat = fitz.Matrix(zoom, zoom)
            pix = page.get_pixmap(matrix=mat)
            mode = "RGB" if pix.n < 4 else "RGBA"
            img = Image.frombytes(mode, [pix.width, pix.height], pix.samples)
            img = _preprocess_for_ocr(img)
            text = _ocr_with_best_psm(img)
            translated = translate_to_english(text)
            
            page_str = f"Page {i+1}:\nOriginal: {text}\nTranslated: {translated}\n"
            all_text.append(page_str)
            print(f"\n\n{'='*20} PAGE {i+1} TRANSLATION {'='*20}")
            print(translated)
            print(f"{'='*60}\n")

        return "\n".join(all_text)
    except Exception as e:
        return f"Error extracting text from PDF: {e}"
def main():
    if len(sys.argv) < 2:
        print("Usage: python run_docling.py <file_path>")
        sys.exit(1)

    file_path = sys.argv[1]
    path = Path(file_path)

    if not path.exists():
        print(f"File not found: {file_path}")
        sys.exit(1)

    # Check file extension
    if path.suffix.lower() in ['.png', '.jpg', '.jpeg', '.bmp', '.tiff']:
        # Process as image with Docling
        print("Processing as image file with Docling...")
        
        converter = DocumentConverter()
        result = converter.convert(file_path)
        
        # Print the markdown content
        print(result.document.export_to_markdown())
        
        # Also try direct OCR
        print("\n" + "="*50)
        print("DIRECT OCR TEXT FROM IMAGE:")
        print("="*50)
        ocr_text = extract_text_from_image(file_path)
        print(ocr_text)

    elif path.suffix.lower() == '.pdf':
        # Process as PDF with Docling
        print("Processing as PDF file...")

        # Enable picture description for PDFs
        pipeline_options = StandardPdfPipeline.get_default_options()
        pipeline_options.do_picture_description = True

        format_options = {
            InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)
        }

        converter = DocumentConverter(format_options=format_options)
        result = converter.convert(file_path)

        # Safely print the markdown content
        try:
            print(result.document.export_to_markdown())
        except UnicodeEncodeError:
            md_text = result.document.export_to_markdown()
            print(md_text.encode(sys.stdout.encoding, errors='replace').decode(sys.stdout.encoding))

        # Print picture descriptions
        print("\n" + "="*50)
        print("PICTURE DESCRIPTIONS:")
        print("="*50)
        for element, _level in result.document.iterate_items():
            if isinstance(element, PictureItem):
                caption = element.caption_text(doc=result.document)
                print(f"Picture {element.self_ref}: {caption}")

        # Also try OCR on PDF pages
        print("\n" + "="*50)
        print("OCR TEXT FROM PDF PAGES:")
        print("="*50)
        ocr_text = extract_text_from_pdf(file_path)
        print(ocr_text)

        with open("output.txt", "w", encoding="utf-8") as f:
            f.write(ocr_text)
        print("\nOCR output saved to output.txt")

    else:
        print(f"Unsupported file type: {path.suffix}")
        print("Supported: PDF, PNG, JPG, JPEG, BMP, TIFF")

if __name__ == "__main__":
    main()