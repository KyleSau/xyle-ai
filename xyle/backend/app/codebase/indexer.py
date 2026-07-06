from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
import re
from pathlib import Path

from app.codebase.ignore import detect_language, should_ignore_path
from app.codebase.schema import CodeChunk, CodeSymbol, FileRecord
from app.codebase.symbols import HeuristicSymbolExtractor, extract_imports
from app.config import settings


class CodebaseIndexer:
    """Index a repo: inventory, symbols, chunks, keyword search data."""

    MAX_FILE_BYTES = 500_000
    FALLBACK_CHUNK_LINES = 50

    def __init__(self, root: Path | None = None, extractor=None) -> None:
        self.root = (root or settings.workspace_root_path).resolve()
        self.extractor = extractor or HeuristicSymbolExtractor()
        self.index_dir = settings.data_dir / "codebase_index"
        self.index_dir.mkdir(parents=True, exist_ok=True)
        self._files: dict[str, FileRecord] = {}
        self._symbols: list[CodeSymbol] = []
        self._chunks: list[CodeChunk] = []
        self._load()

    def _index_path(self) -> Path:
        key = hashlib.sha1(str(self.root).encode()).hexdigest()[:12]
        return self.index_dir / f"{key}.json"

    def _load(self) -> None:
        path = self._index_path()
        if not path.exists():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return
        self._files = {f["path"]: FileRecord(**f) for f in data.get("files", [])}
        self._symbols = [CodeSymbol(**s) for s in data.get("symbols", [])]
        self._chunks = [CodeChunk(**c) for c in data.get("chunks", [])]

    def _save(self) -> None:
        payload = {
            "root": str(self.root),
            "indexed_at": datetime.now(timezone.utc).isoformat(),
            "files": [f.to_dict() for f in self._files.values()],
            "symbols": [s.to_dict() for s in self._symbols],
            "chunks": [c.to_dict() for c in self._chunks],
        }
        self._index_path().write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def index(self, *, force: bool = False) -> dict:
        now = datetime.now(timezone.utc).isoformat()
        new_files: dict[str, FileRecord] = {}
        new_symbols: list[CodeSymbol] = []
        new_chunks: list[CodeChunk] = []
        scanned = 0
        skipped = 0

        for path in self.root.rglob("*"):
            if not path.is_file():
                continue
            if should_ignore_path(path, self.root):
                skipped += 1
                continue
            if path.stat().st_size > self.MAX_FILE_BYTES:
                skipped += 1
                continue

            rel = str(path.relative_to(self.root)).replace("\\", "/")
            content = path.read_text(encoding="utf-8", errors="replace")
            file_hash = hashlib.sha256(content.encode()).hexdigest()
            existing = self._files.get(rel)
            if not force and existing and existing.hash == file_hash:
                new_files[rel] = existing
                new_symbols.extend(s for s in self._symbols if s.file_path == rel)
                new_chunks.extend(c for c in self._chunks if c.file_path == rel)
                scanned += 1
                continue

            language = detect_language(path)
            symbols = self.extractor.extract(content, rel, language)
            imports = extract_imports(content, language)
            record = FileRecord(
                path=rel,
                language=language,
                hash=file_hash,
                size_bytes=path.stat().st_size,
                imports=imports,
                exports=[s.name for s in symbols if s.kind in {"function", "class"}][:30],
                symbols=[s.name for s in symbols],
                last_indexed_at=now,
            )
            new_files[rel] = record
            new_symbols.extend(symbols)
            new_chunks.extend(self._chunk_file(content, rel, symbols))
            scanned += 1

        self._files = new_files
        self._symbols = new_symbols
        self._chunks = new_chunks
        self._save()
        return {
            "root": str(self.root),
            "files_indexed": len(self._files),
            "symbols": len(self._symbols),
            "chunks": len(self._chunks),
            "scanned": scanned,
            "skipped": skipped,
        }

    def _chunk_file(self, content: str, rel: str, symbols: list[CodeSymbol]) -> list[CodeChunk]:
        lines = content.splitlines()
        chunks: list[CodeChunk] = []
        if symbols:
            for sym in symbols:
                chunk_lines = lines[sym.start_line - 1 : sym.end_line]
                text = "\n".join(chunk_lines)
                if not text.strip():
                    continue
                chunks.append(
                    CodeChunk(
                        chunk_id=str(uuid.uuid4()),
                        file_path=rel,
                        start_line=sym.start_line,
                        end_line=sym.end_line,
                        symbol_name=sym.name,
                        text=text,
                        hash=hashlib.sha256(text.encode()).hexdigest(),
                    )
                )
            return chunks

        for start in range(0, len(lines), self.FALLBACK_CHUNK_LINES):
            end = min(start + self.FALLBACK_CHUNK_LINES, len(lines))
            text = "\n".join(lines[start:end])
            if not text.strip():
                continue
            chunks.append(
                CodeChunk(
                    chunk_id=str(uuid.uuid4()),
                    file_path=rel,
                    start_line=start + 1,
                    end_line=end,
                    text=text,
                    hash=hashlib.sha256(text.encode()).hexdigest(),
                )
            )
        return chunks

    @property
    def files(self) -> dict[str, FileRecord]:
        return self._files

    @property
    def symbols(self) -> list[CodeSymbol]:
        return self._symbols

    @property
    def chunks(self) -> list[CodeChunk]:
        return self._chunks

    def repo_map(self, limit: int = 100) -> list[dict]:
        return [f.to_dict() for f in list(self._files.values())[:limit]]

    def read_file(self, path: str) -> dict:
        target = (self.root / path).resolve()
        if self.root not in target.parents and target != self.root:
            return {"error": "Path escapes workspace"}
        if not target.exists():
            return {"error": "File not found", "path": path}
        content = target.read_text(encoding="utf-8", errors="replace")
        return {"path": path, "content": content[:50000]}

    def read_file_range(self, path: str, start_line: int, end_line: int) -> dict:
        payload = self.read_file(path)
        if "error" in payload:
            return payload
        lines = payload["content"].splitlines()
        start = max(1, start_line)
        end = min(len(lines), end_line)
        return {
            "path": path,
            "start_line": start,
            "end_line": end,
            "content": "\n".join(lines[start - 1 : end]),
        }

    def keyword_search(self, query: str, limit: int = 20) -> list[dict]:
        q = query.lower()
        hits: list[tuple[int, dict]] = []
        for chunk in self._chunks:
            score = 0
            if chunk.symbol_name and q in chunk.symbol_name.lower():
                score += 10
            if q in chunk.file_path.lower():
                score += 5
            if q in chunk.text.lower():
                score += 2
            if score:
                hits.append(
                    (
                        score,
                        {
                            "file_path": chunk.file_path,
                            "start_line": chunk.start_line,
                            "end_line": chunk.end_line,
                            "symbol_name": chunk.symbol_name,
                            "snippet": chunk.text[:300],
                            "score": score,
                            "match_type": "keyword",
                        },
                    )
                )
        hits.sort(key=lambda x: x[0], reverse=True)
        return [h[1] for h in hits[:limit]]

    def symbol_lookup(self, name: str, limit: int = 10) -> list[dict]:
        q = name.lower()
        results = []
        for sym in self._symbols:
            if q == sym.name.lower() or q in sym.name.lower():
                results.append({**sym.to_dict(), "score": 10 if q == sym.name.lower() else 5})
        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:limit]

    def semantic_search(self, query: str, limit: int = 10) -> list[dict]:
        """Stub: keyword overlap scoring. Replace with embeddings later."""
        return self.keyword_search(query, limit=limit)

    def find_related_tests(self, path_or_symbol: str, limit: int = 5) -> list[dict]:
        needle = Path(path_or_symbol).stem.lower() if "/" in path_or_symbol or "\\" in path_or_symbol else path_or_symbol.lower()
        parts = [p for p in re.findall(r"[a-z0-9]+", needle) if len(p) > 3]
        hits = []
        for chunk in self._chunks:
            fp = chunk.file_path.lower()
            if "test" not in fp and not fp.startswith("tests/"):
                continue
            text = chunk.text.lower()
            if needle in fp or needle in text or any(p in fp or p in text for p in parts):
                hits.append(
                    {
                        "file_path": chunk.file_path,
                        "start_line": chunk.start_line,
                        "end_line": chunk.end_line,
                        "symbol_name": chunk.symbol_name,
                        "match_type": "related_test",
                    }
                )
        return hits[:limit]
