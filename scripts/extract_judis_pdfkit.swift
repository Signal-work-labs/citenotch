// Independent PDFKit extraction for a local, byte-pinned JUDIS document.
// Output contains private local review material; never commit it.
import CryptoKit
import Foundation
import PDFKit

enum ReviewError: Error { case invalid }
func hex(_ value: SHA256.Digest) -> String {
    value.map { String(format: "%02x", $0) }.joined()
}

struct Extraction: Encodable {
    let payload_sha256: String
    let pages: [String]
}

func run() throws {
    let args = CommandLine.arguments
    guard args.count == 3 else { throw ReviewError.invalid }
    let input = try FileHandle(forReadingFrom: URL(fileURLWithPath: args[1]))
    defer { try? input.close() }
    let raw = try input.read(upToCount: 4*1024*1024+1) ?? Data()
    guard raw.count > 8 && raw.count <= 4*1024*1024,
          hex(SHA256.hash(data: raw)) == args[2] else { throw ReviewError.invalid }
    let pdfMagic = Data("%PDF-".utf8)
    var payload = raw
    if !raw.starts(with: pdfMagic) {
        let size = raw.prefix(4).enumerated().reduce(0) { $0 + (Int($1.element) << (8*$1.offset)) }
        guard size == raw.count - 4, raw.dropFirst(4).starts(with: pdfMagic) else {
            throw ReviewError.invalid
        }
        payload = raw.dropFirst(4)
    }
    guard let doc = PDFDocument(data: payload), !doc.isEncrypted,
          (1...40).contains(doc.pageCount) else { throw ReviewError.invalid }
    var total = 0
    var pages: [String] = []
    for index in 0..<doc.pageCount {
        guard let page = doc.page(at: index), let text = page.string, !text.isEmpty else {
            throw ReviewError.invalid
        }
        total += text.utf8.count
        guard total <= 1_000_000 else { throw ReviewError.invalid }
        pages.append(text)
    }
    let result = Extraction(payload_sha256: hex(SHA256.hash(data: payload)), pages: pages)
    FileHandle.standardOutput.write(try JSONEncoder().encode(result))
}

do { try run() }
catch {
    FileHandle.standardError.write(Data("Independent PDF extraction held.\n".utf8))
    exit(2)
}
