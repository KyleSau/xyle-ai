from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class FileRecord:
    path: str
    language: str
    hash: str
    size_bytes: int
    imports: list[str] = field(default_factory=list)
    exports: list[str] = field(default_factory=list)
    symbols: list[str] = field(default_factory=list)
    last_indexed_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "language": self.language,
            "hash": self.hash,
            "size_bytes": self.size_bytes,
            "imports": self.imports,
            "exports": self.exports,
            "symbols": self.symbols,
            "last_indexed_at": self.last_indexed_at,
        }


@dataclass
class CodeSymbol:
    name: str
    kind: str
    file_path: str
    start_line: int
    end_line: int
    signature: str = ""
    docstring: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "file_path": self.file_path,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "signature": self.signature,
            "docstring": self.docstring,
        }


@dataclass
class CodeChunk:
    chunk_id: str
    file_path: str
    start_line: int
    end_line: int
    text: str
    hash: str
    symbol_name: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "file_path": self.file_path,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "symbol_name": self.symbol_name,
            "text": self.text,
            "hash": self.hash,
        }
