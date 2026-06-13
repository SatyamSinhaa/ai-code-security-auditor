import os
import tree_sitter
import tree_sitter_python
import tree_sitter_javascript
import tree_sitter_go
import tree_sitter_java

# Mapping extensions to their respective languages
LANGUAGE_MAP = {
    ".py": (tree_sitter_python.language(), "python"),
    ".js": (tree_sitter_javascript.language(), "javascript"),
    ".ts": (tree_sitter_javascript.language(), "javascript"), # simplification
    ".go": (tree_sitter_go.language(), "go"),
    ".java": (tree_sitter_java.language(), "java"),
}

class Chunker:
    def __init__(self):
        self.parsers = {}
        for ext, (lang_ptr, lang_name) in LANGUAGE_MAP.items():
            parser = tree_sitter.Parser()
            parser.set_language(tree_sitter.Language(lang_ptr, lang_name))
            self.parsers[ext] = parser

    def chunk_file(self, file_path: str, max_tokens: int = 512) -> list[dict]:
        """
        Parses a file and returns AST-based chunks.
        Falls back to line-based chunking if language is not supported or parsing fails.
        """
        _, ext = os.path.splitext(file_path)
        
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
        except UnicodeDecodeError:
            return [] # skip binary files

        if not content.strip():
            return []

        parser = self.parsers.get(ext)
        if not parser:
            return self._fallback_chunk(content, file_path)

        try:
            tree = parser.parse(bytes(content, "utf8"))
            return self._extract_chunks(tree.root_node, content, file_path, max_tokens)
        except Exception:
            # Fallback on any parser error
            return self._fallback_chunk(content, file_path)

    def _extract_chunks(self, node, content: str, file_path: str, max_tokens: int) -> list[dict]:
        chunks = []
        # Target node types for chunking (functions, classes)
        target_types = {
            "function_definition", "class_definition", 
            "method_declaration", "function_declaration"
        }
        
        def traverse(n):
            if n.type in target_types:
                # Capture the text of this node
                start_byte = n.start_byte
                end_byte = n.end_byte
                chunk_text = content.encode('utf-8')[start_byte:end_byte].decode('utf-8', errors='replace')
                
                # Approximate tokens (simple char division for now, could use tiktoken)
                approx_tokens = len(chunk_text) // 4
                
                if approx_tokens <= max_tokens:
                    chunks.append({
                        "file_path": file_path,
                        "language": os.path.splitext(file_path)[1],
                        "start_line": n.start_point[0] + 1,
                        "end_line": n.end_point[0] + 1,
                        "node_type": n.type,
                        "chunk_text": chunk_text
                    })
                    return # Do not traverse children if we captured the parent
                else:
                    # If too large, we must chunk its children
                    pass
                    
            for child in n.children:
                traverse(child)

        traverse(node)
        
        # If no target types were found (e.g. just a script with no functions),
        # or the file had top-level code that wasn't captured, fallback might be needed.
        if not chunks:
            return self._fallback_chunk(content, file_path)
            
        return chunks

    def _fallback_chunk(self, content: str, file_path: str, chunk_lines: int = 100, overlap: int = 50) -> list[dict]:
        chunks = []
        lines = content.split('\n')
        
        for i in range(0, len(lines), chunk_lines - overlap):
            chunk_content = '\n'.join(lines[i:i + chunk_lines])
            if not chunk_content.strip():
                continue
                
            chunks.append({
                "file_path": file_path,
                "language": "unknown",
                "start_line": i + 1,
                "end_line": min(i + chunk_lines, len(lines)),
                "node_type": "text_block",
                "chunk_text": chunk_content
            })
            
        return chunks
