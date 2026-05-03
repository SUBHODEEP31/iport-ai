from __future__ import annotations

import re


SWIFT_RESERVED_WORDS = {
    "Any",
    "Protocol",
    "Self",
    "Type",
    "actor",
    "as",
    "associatedtype",
    "break",
    "case",
    "catch",
    "class",
    "continue",
    "default",
    "defer",
    "deinit",
    "do",
    "else",
    "enum",
    "extension",
    "fallthrough",
    "false",
    "fileprivate",
    "for",
    "func",
    "guard",
    "if",
    "import",
    "in",
    "init",
    "inout",
    "internal",
    "is",
    "let",
    "nil",
    "open",
    "operator",
    "private",
    "protocol",
    "public",
    "repeat",
    "return",
    "self",
    "static",
    "struct",
    "subscript",
    "super",
    "switch",
    "throw",
    "throws",
    "true",
    "try",
    "typealias",
    "var",
    "where",
    "while",
}


def sanitizeSwiftTypeName(value: str | None, fallback: str = "GeneratedType") -> str:
    """Return a valid Swift type identifier from source-derived class/model names."""
    raw = (value or "").strip()
    if not raw:
        return fallback

    raw = raw.split("<", 1)[0].split(":", 1)[0].strip()
    raw = raw.replace("$", ".").replace("/", ".").replace("\\", ".")
    if "." in raw:
        segments = [segment for segment in raw.split(".") if segment]
        class_like = [segment for segment in segments if re.search(r"[A-Z]", segment[:1])]
        raw = class_like[-1] if class_like else segments[-1]

    parts = re.findall(r"[A-Za-z_][A-Za-z0-9_]*|[0-9]+", raw)
    if not parts:
        return fallback
    name = "".join(_upper_first(part.strip("_")) for part in parts if part.strip("_"))
    if not name:
        return fallback
    if name[0].isdigit():
        name = f"{fallback}{name}"
    if name in SWIFT_RESERVED_WORDS:
        name = f"{name}Type"
    return name


def sanitize_swift_type_name(value: str | None, fallback: str = "GeneratedType") -> str:
    return sanitizeSwiftTypeName(value, fallback=fallback)


def sanitize_swift_file_stem(value: str | None, fallback: str = "GeneratedFile") -> str:
    return sanitizeSwiftTypeName(value, fallback=fallback)


def sanitize_swift_type_reference(value: str | None) -> str:
    raw = (value or "String").strip()
    optional = raw.endswith("?")
    base = raw[:-1] if optional else raw
    if base.startswith("[") and base.endswith("]"):
        inner = base[1:-1].strip()
        if ":" in inner:
            key, val = inner.split(":", 1)
            sanitized = f"[{sanitize_swift_type_reference(key.strip())}: {sanitize_swift_type_reference(val.strip())}]"
        else:
            sanitized = f"[{sanitize_swift_type_reference(inner)}]"
        return sanitized + ("?" if optional else "")
    primitives = {"String", "Int", "Int64", "Double", "Bool", "Date", "Data", "URL", "UUID", "CGFloat", "Void", "Any"}
    sanitized = base if base in primitives else sanitizeSwiftTypeName(base, fallback="String")
    return sanitized + ("?" if optional else "")


def _upper_first(value: str) -> str:
    if not value:
        return ""
    return value[:1].upper() + value[1:]
