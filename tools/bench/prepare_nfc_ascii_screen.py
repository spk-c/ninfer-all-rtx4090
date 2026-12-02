"""Generate an isolated ASCII fast-path candidate from the live NFC implementation."""
import argparse
from pathlib import Path
import hashlib

OLD = """        if (static_cast<unsigned char>(text[offset]) < 0x80u) {
            boundary = offset++;
            continue;
        }"""
NEW = """        if (static_cast<unsigned char>(text[offset]) < 0x80u) {
            // ASCII bytes are NFC boundaries. Skip only complete in-bounds words
            // without any high bit set, retaining the last ASCII starter.
            while (text.size() - offset >= sizeof(std::uint64_t)) {
                std::uint64_t word;
                std::memcpy(&word, text.data() + offset, sizeof(word));
                if (word & 0x8080808080808080ULL) { break; }
                offset += sizeof(word);
                boundary = offset - 1;
            }
            if (offset < text.size() && static_cast<unsigned char>(text[offset]) < 0x80u) {
                boundary = offset++;
            }
            continue;
        }"""
def generate(source):
    if source.count(NEW) == 1:
        source = source.replace(NEW, OLD, 1)
    if source.count(OLD) != 1:
        raise ValueError("unexpected NFC implementation")
    ns = "ninfer::text::unicode_internal"
    control = source.replace(ns, "ninfer::text::nfc_screen_control")
    candidate = source.replace(OLD, NEW, 1).replace(ns, "ninfer::text::nfc_screen_candidate")
    # Keep the original declarations available in the isolated namespaces.
    def adapt(body, name):
        body = body.replace('#include "text/unicode.h"', '#include "' + name + '.h"')
        if "#include <cstring>" not in body:
            body = body.replace("#include <cstdint>", "#include <cstdint>\n#include <cstring>")
        return body
    return adapt(control, "nfc_screen_control"), adapt(candidate, "nfc_screen_candidate")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    source = (root / "src/text/unicode.cpp").read_text(encoding="utf-8")
    header = (root / "src/text/unicode.h").read_text(encoding="utf-8")
    args.out.mkdir(parents=True, exist_ok=False)
    for name, body in zip(("nfc_screen_control", "nfc_screen_candidate"), generate(source)):
        p = args.out / (name + ".cpp")
        p.write_text(body, encoding="utf-8")
        (args.out / (name + ".h")).write_text(header.replace(
            "ninfer::text::unicode_internal", "ninfer::text::" + name), encoding="utf-8")
        print(name, hashlib.sha256(p.read_bytes()).hexdigest())

if __name__ == "__main__":
    main()
