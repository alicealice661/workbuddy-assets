#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""读取PDF需求文档，提取文本内容

后端优先级：PyMuPDF(fitz) → pdfplumber（二者装一个即可）
"""

import json
import sys
import argparse
from pathlib import Path

_BACKEND = None
try:
    import pymupdf as fitz  # PyMuPDF >= 1.24（新包名，避免 fitz 弃用告警）
    _BACKEND = "pymupdf"
except ImportError:
    try:
        import fitz  # 旧版 PyMuPDF
        _BACKEND = "pymupdf"
    except ImportError:
        try:
            import pdfplumber
            _BACKEND = "pdfplumber"
        except ImportError:
            print("Error: 需要 PyMuPDF 或 pdfplumber 之一。安装：pip install pymupdf   或   pip install pdfplumber")
            sys.exit(1)


def _read_with_pymupdf(file_path: str) -> dict:
    doc = fitz.open(file_path)
    pages, full_text = [], []
    for page_num, page in enumerate(doc):
        text = page.get_text()
        pages.append({"page": page_num + 1, "text": text.strip()})
        if text.strip():
            full_text.append(f"[Page {page_num + 1}]\n{text.strip()}")
    toc = []
    try:
        toc = doc.get_toc()
    except Exception:
        pass
    return {
        "page_count": len(doc),
        "pages": pages,
        "toc": toc,
        "full_text": "\n\n".join(full_text),
    }


def _read_with_pdfplumber(file_path: str) -> dict:
    pages, full_text = [], []
    with pdfplumber.open(file_path) as pdf:
        for page_num, page in enumerate(pdf.pages):
            text = page.extract_text() or ""
            pages.append({"page": page_num + 1, "text": text.strip()})
            if text.strip():
                full_text.append(f"[Page {page_num + 1}]\n{text.strip()}")
        page_count = len(pdf.pages)
    return {
        "page_count": page_count,
        "pages": pages,
        "toc": [],
        "full_text": "\n\n".join(full_text),
    }


def read_pdf(file_path: str) -> dict:
    if _BACKEND == "pymupdf":
        return _read_with_pymupdf(file_path)
    result = _read_with_pdfplumber(file_path)
    result["_backend"] = "pdfplumber"
    return result


def main():
    parser = argparse.ArgumentParser(description='读取PDF需求文档')
    parser.add_argument('file_path', help='PDF文件路径')
    parser.add_argument('-o', '--output', help='输出JSON文件路径')
    parser.add_argument('--text-only', action='store_true', help='只输出纯文本')

    args = parser.parse_args()

    if not Path(args.file_path).exists():
        print(f"Error: File not found: {args.file_path}")
        sys.exit(1)

    result = read_pdf(args.file_path)

    if args.text_only:
        print(result['full_text'])
    elif args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"Output written to: {args.output}  (backend={_BACKEND})")
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
