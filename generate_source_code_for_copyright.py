# Monkey patch hashlib.md5 for old python/reportlab compat
import hashlib
# Try to patch the actual method used by reportlab if possible, or just ignore the error by catching it in reportlab source? No, we can't edit lib easily.
# The error is: TypeError: 'usedforsecurity' is an invalid keyword argument for openssl_md5()
# This means reportlab is calling md5(usedforsecurity=False) but the underlying hashlib implementation (openssl_md5) doesn't support it in this environment (likely older python or specific build).

try:
    hashlib.md5(usedforsecurity=False)
except TypeError:
    # Patch it
    _orig_md5 = hashlib.md5
    def _patched_md5(*args, **kwargs):
        kwargs.pop('usedforsecurity', None)
        return _orig_md5(*args, **kwargs)
    hashlib.md5 = _patched_md5

import os
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# Register a font that supports Chinese (SimHei is standard on Windows, or use a provided one)
# For portability, we'll try to use a system font or fallback to basic if not found.
# In this environment, we might not have Chinese fonts installed in the standard reportlab path.
# We will use a basic font and strip non-ASCII if necessary, but ideally we want Chinese.
# Let's try to find a font.
FONT_PATH = "C:\\Windows\\Fonts\\simhei.ttf"
if not os.path.exists(FONT_PATH):
    # Fallback to Arial or similar if on Linux/Mac, but user is on Windows.
    FONT_PATH = "C:\\Windows\\Fonts\\arial.ttf" 
    FONT_NAME = "Arial"
else:
    FONT_NAME = "SimHei"

try:
    pdfmetrics.registerFont(TTFont(FONT_NAME, FONT_PATH))
except:
    FONT_NAME = "Helvetica" # Fallback to builtin

def collect_source_files(root_dir):
    source_files = []
    # Prioritize Backend Core -> Backend API -> Frontend Core -> Frontend Components
    # This ensures "First 30 pages" has the most important logic.
    
    priorities = [
        os.path.join(root_dir, "backend", "app", "main.py"),
        os.path.join(root_dir, "backend", "app", "database.py"),
        os.path.join(root_dir, "backend", "app", "models"),
        os.path.join(root_dir, "backend", "app", "api"),
        os.path.join(root_dir, "backend", "app", "services"),
        os.path.join(root_dir, "frontend", "src", "App.tsx"),
        os.path.join(root_dir, "frontend", "src", "components"),
    ]
    
    collected_paths = set()

    def add_file(path):
        if path not in collected_paths and os.path.isfile(path):
            if path.endswith(('.py', '.ts', '.tsx')):
                source_files.append(path)
                collected_paths.add(path)

    def walk_dir(directory):
        for root, _, files in os.walk(directory):
            for file in sorted(files): # Sort for consistency
                add_file(os.path.join(root, file))

    for p in priorities:
        if os.path.isfile(p):
            add_file(p)
        elif os.path.isdir(p):
            walk_dir(p)
            
    return source_files

def generate_source_code_pdf(output_filename):
    c = canvas.Canvas(output_filename, pagesize=A4)
    width, height = A4
    
    # Settings
    margin = 0.8 * inch
    line_height = 12
    font_size = 10
    lines_per_page = int((height - 2 * margin) / line_height)
    
    files = collect_source_files(".")
    
    all_lines = []
    for file_path in files:
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.readlines()
                # Add File Header
                rel_path = os.path.relpath(file_path, ".")
                all_lines.append(f"--- File: {rel_path} ---")
                # Remove empty lines at start/end to save space? No, keep as is for authenticity.
                # Strip newlines for PDF
                all_lines.extend([line.rstrip() for line in content])
                all_lines.append("") # Spacer
        except Exception as e:
            print(f"Skipping {file_path}: {e}")

    # Calculate available width for text
    max_text_width = width - 2 * margin

    # Process lines with wrapping BEFORE pagination to ensure correct page count
    wrapped_lines = []
    
    # Helper for wrapping
    def get_wrapped_lines(text, font_name, font_size, max_width):
        if not text:
            return [""]
        # Fast estimation check (approx 200 chars max)
        if len(text) < 50: 
             # Safe optimization: if short enough, don't check width (SimHei 10pt is approx 5-10pt wide)
             # But let's be safe and check width
             if c.stringWidth(text, font_name, font_size) <= max_width:
                 return [text]
        
        # Check full width
        if c.stringWidth(text, font_name, font_size) <= max_width:
            return [text]
            
        # Needs wrapping
        lines = []
        current_line = ""
        for char in text:
            test_line = current_line + char
            if c.stringWidth(test_line, font_name, font_size) <= max_width:
                current_line = test_line
            else:
                lines.append(current_line)
                current_line = char
        if current_line:
            lines.append(current_line)
        return lines

    print("Processing and wrapping lines...")
    c.setFont(FONT_NAME, font_size) # Set font for width calculation
    
    for line in all_lines:
        safe_line = line.replace('\t', '    ').rstrip()
        wrapped = get_wrapped_lines(safe_line, FONT_NAME, font_size, max_text_width)
        wrapped_lines.extend(wrapped)

    total_wrapped_lines = len(wrapped_lines)
    print(f"Total Wrapped Lines: {total_wrapped_lines}")
    
    # Strategy:
    # We need first 30 pages and last 30 pages.
    # 1 page ≈ 50-60 lines.
    
    # Calculate limits
    lines_needed_per_block = 30 * lines_per_page
    
    first_block = wrapped_lines[:lines_needed_per_block]
    
    if total_wrapped_lines <= lines_needed_per_block * 2:
        # If total is small, just print everything
        final_content = wrapped_lines
    else:
        last_block = wrapped_lines[-lines_needed_per_block:]
        final_content = first_block + ["", "*** (中间省略 Middle Part Omitted) ***", ""] + last_block

    # Draw PDF
    y = height - margin
    page_num = 1
    
    c.setFont(FONT_NAME, font_size)
    
    for line in final_content:
        c.drawString(margin, y, line)
        y -= line_height
        
        if y < margin:
            c.drawRightString(width - margin, 0.5 * inch, f"Page {page_num}")
            c.showPage()
            c.setFont(FONT_NAME, font_size) # Reset font for new page
            y = height - margin
            page_num += 1
            
    c.save()
    print(f"PDF generated: {output_filename}")

if __name__ == "__main__":
    try:
        # Install reportlab if missing
        import reportlab
    except ImportError:
        print("Installing reportlab...")
        os.system("pip install reportlab")
        
    generate_source_code_pdf("SourceCode_For_Copyright.pdf")