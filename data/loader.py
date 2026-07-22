"""文件读取工具 — 支持 .txt / .md / .pdf 格式。"""

from pathlib import Path


def load_file_content(filepath: str) -> str | None:
    """读取文件内容，返回 None 表示无法解析。"""
    ext = Path(filepath).suffix.lower()

    try:
        if ext == ".txt":
            with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()

        if ext == ".md":
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read()
            # 去掉 frontmatter
            if content.startswith("---"):
                parts = content.split("---", 2)
                if len(parts) >= 3:
                    content = parts[2]
            return content

        if ext == ".pdf":
            try:
                import fitz
                doc = fitz.open(filepath)
                text = "".join(page.get_text() for page in doc)
                doc.close()
                return text
            except ImportError:
                return None
            except Exception as e:
                print(f"PDF 解析失败 {filepath}: {e}")
                return None

        return None

    except FileNotFoundError:
        return None
    except Exception as e:
        print(f"文件读取失败 {filepath}: {e}")
        return None
