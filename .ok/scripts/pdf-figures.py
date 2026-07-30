#!/usr/bin/env python3
"""
Extract figures from academic PDF papers with precise bounding box detection.

Usage:
  python pdf-figures.py paper.pdf [--pages 3,4,7] [--out-dir ./figures] [--dpi 250]

Strategy:
  1. Render page at high DPI
  2. Find figure captions ("Figure N:", "Fig. N:", "Table N:") by detecting
     caption-style text blocks (short, bold/italic, starts at line beginning)
  3. Detect the graphic region above each caption using drawing/path analysis
  4. Crop precisely and save
"""

import fitz
import os, sys, re, json, argparse
from PIL import Image


def is_caption_block(b, fig_pattern):
    """Heuristic: a real caption is short, starts with 'Figure N.' at line start."""
    full_text = ""
    for line in b["lines"]:
        for span in line["spans"]:
            full_text += span["text"]

    full_text = full_text.strip()

    if not fig_pattern.match(full_text):
        return False

    # Real captions are short (< 250 chars after label)
    if len(full_text) > 250:
        return False

    # A real caption is followed by period/dash/colon, not a verb
    # e.g. "Figure 8. Title" is a caption
    #      "Figure 8 shows..." is a reference in text
    after_label = fig_pattern.match(full_text).group()
    rest = full_text[len(after_label):].strip()
    # If followed by a verb (shows, compares, illustrates) -> reference, not caption
    verb_pattern = re.compile(
        r'^(?:shows|compares|illustrates|presents|demonstrates|depicts|gives|reports|summarizes|lists)',
        re.IGNORECASE
    )
    if verb_pattern.match(rest):
        return False

    return True


def find_captions(page):
    """Find figure/table caption bounding boxes using text analysis."""
    blocks = page.get_text("dict")["blocks"]
    captions = []

    # Caption pattern: starts with Figure/Fig/Table/Tab followed by number
    fig_pattern = re.compile(
        r'^(?:Figure|Fig\.?|Table|Tab\.?)\s+\d+[\s\.:;]', re.IGNORECASE
    )

    for b in blocks:
        if b["type"] != 0:  # skip image blocks
            continue

        if not is_caption_block(b, fig_pattern):
            continue

        # Concatenate text for display
        text = ""
        for line in b["lines"]:
            for span in line["spans"]:
                text += span["text"]
            text += " "

        text = text.strip()

        # Deduplicate: same Y position = same caption
        is_dup = False
        for existing in captions:
            if abs(existing["bbox"][1] - b["bbox"][1]) < 15:
                is_dup = True
                break

        if not is_dup:
            captions.append({
                "text": text.strip(),
                "bbox": b["bbox"],
            })

    return captions


def find_graphics_above(page, caption_bbox, margin=5):
    """Find the graphic/drawing region above a caption by analyzing vector paths."""
    paths = page.get_drawings()
    caption_y0 = caption_bbox[1]  # top of caption in PDF coords

    # Collect all drawing rects above the caption
    drawing_rects = []
    for p in paths:
        r = p["rect"]
        if r.y1 <= caption_y0 and r.y0 < caption_y0:
            drawing_rects.append(r)

    if not drawing_rects:
        return None

    # Bounding box covering all drawings above
    x0 = min(r.x0 for r in drawing_rects)
    y0 = min(r.y0 for r in drawing_rects)
    x1 = max(r.x1 for r in drawing_rects)
    y1 = max(r.y1 for r in drawing_rects)

    # Add padding
    page_rect = page.rect
    x0 = max(0, x0 - margin)
    y0 = max(0, y0 - margin)
    x1 = min(page_rect.width, x1 + margin)
    y1 = min(caption_y0 - 2, y1 + margin)

    # Filter out noise (too small)
    if (x1 - x0) < 50 or (y1 - y0) < 20:
        return None

    return fitz.Rect(x0, y0, x1, y1)


def extract_figures(pdf_path, page_numbers=None, out_dir="./figures", dpi=250):
    """Main function: extract all figures from specified pages."""
    doc = fitz.open(pdf_path)
    os.makedirs(out_dir, exist_ok=True)

    pages = page_numbers if page_numbers else range(doc.page_count)
    results = []

    for pn in pages:
        if pn < 0 or pn >= doc.page_count:
            print(f"  [skip] Page {pn+1}: out of range")
            continue

        page = doc[pn]
        pw, ph = page.rect.width, page.rect.height
        captions = find_captions(page)

        if not captions:
            print(f"  [skip] Page {pn+1}: no figure captions found")
            continue

        # Render page to PNG
        pix = page.get_pixmap(dpi=dpi)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        scale_x = pix.width / pw
        scale_y = pix.height / ph

        for i, cap in enumerate(captions):
            fig_rect = find_graphics_above(page, cap["bbox"])
            if fig_rect is None:
                print(f"  [warn] Page {pn+1}, '{cap['text'][:60]}': no graphics detected above caption")
                # Fallback: crop from top of page to caption
                fig_rect = fitz.Rect(0, 0, page.rect.width, cap["bbox"][1] - 2)

            # Crop the image
            crop_box = (
                int(fig_rect.x0 * scale_x),
                int(fig_rect.y0 * scale_y),
                int(fig_rect.x1 * scale_x),
                int(fig_rect.y1 * scale_y),
            )
            fig_img = img.crop(crop_box)

            # Sanity: if image is too small, skip
            if fig_img.size[0] < 100 or fig_img.size[1] < 50:
                print(f"  [skip] Page {pn+1}, fig {i+1}: cropped image too small ({fig_img.size})")
                continue

            # Save
            safe_label = re.sub(r'[^\w\s-]', '', cap["text"][:50]).strip()
            safe_label = re.sub(r'\s+', '_', safe_label)
            fname = f"page{pn+1:02d}_{safe_label}.png"
            fpath = os.path.join(out_dir, fname)
            fig_img.save(fpath)

            results.append({
                "page": pn + 1,
                "figure": cap["text"],
                "image_size": fig_img.size,
                "path": fpath,
            })
            print(f"  [ok]   Page {pn+1}, '{cap['text'][:60]}': {fig_img.size[0]}x{fig_img.size[1]} -> {fname}")

    doc.close()

    # Save metadata
    meta_path = os.path.join(out_dir, "_figures.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\nMetadata saved to {meta_path} (total: {len(results)} figures)")

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Extract figures from PDF papers")
    parser.add_argument("pdf", help="Path to PDF file")
    parser.add_argument("--pages", "-p", help="Page numbers (comma-separated, 1-indexed)")
    parser.add_argument("--out-dir", "-o", default="./figures", help="Output directory")
    parser.add_argument("--dpi", type=int, default=250, help="Render DPI")
    args = parser.parse_args()

    pages = None
    if args.pages:
        pages = [int(p.strip()) - 1 for p in args.pages.split(",")]

    extract_figures(args.pdf, pages, args.out_dir, args.dpi)
