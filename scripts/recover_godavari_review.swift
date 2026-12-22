// Offline, visually adjudicated crop recipe for one pinned SCR edition only.
import AppKit
import CryptoKit
import Foundation
import PDFKit
import Vision

enum Refusal: Error { case usage, source, rendering, boundaries }
let expected = "92ee66752f7fb972d3c1f22f74275ad9431b22e2e6ba9dd3161e4c35b74eb30c"
func hexDigest(_ bytes: Data) -> String {
    SHA256.hash(data: bytes).map { String(format: "%02x", $0) }.joined()
}

struct Region {
    let page: Int
    let x: Double; let y: Double; let w: Double; let h: Double
    init(_ p: Int, _ x: Double, _ y: Double, _ w: Double, _ h: Double) {
        self.page = p; self.x = x; self.y = y; self.w = w; self.h = h
    }
}

// Fractions from the top-left of each physical PDF page. Exclude headnotes
// on page 1, alternating marginalia, separate footnotes, the reporter's
// repeated outcome/agent credit and the following case after the disposition.
let regions = [
    Region(2, 0.154, 0.250, 0.651, 0.684),
    Region(3, 0.219, 0.126, 0.690, 0.819),
    Region(4, 0.112, 0.128, 0.651, 0.785),
    Region(5, 0.210, 0.133, 0.658, 0.793),
    Region(6, 0.150, 0.120, 0.658, 0.160)
]

func run() throws {
    let arguments = CommandLine.arguments
    guard arguments.count == 2 || (arguments.count == 4 && arguments[2] == "--local-ocr") else {
        throw Refusal.usage
    }
    let path = URL(fileURLWithPath: CommandLine.arguments[1])
    let handle = try FileHandle(forReadingFrom: path)
    defer { try? handle.close() }
    let bytes = try handle.read(upToCount: 2_000_001) ?? Data()
    guard bytes.count <= 2_000_000, hexDigest(bytes) == expected,
          let pdf = PDFDocument(data: bytes), pdf.pageCount == 6 else { throw Refusal.source }
    var texts: [String] = []
    var provenance: [[String: Any]] = []
    for r in regions {
        guard let page = pdf.page(at: r.page - 1),
              let tiff = page.thumbnail(of: CGSize(width: 1600, height: 2200), for: .mediaBox).tiffRepresentation,
              let bitmap = NSBitmapImageRep(data: tiff), let image = bitmap.cgImage,
              let crop = image.cropping(to: CGRect(
                x: r.x * Double(image.width), y: r.y * Double(image.height),
                width: r.w * Double(image.width), height: r.h * Double(image.height)
              ).integral) else { throw Refusal.rendering }
        let ocr = VNRecognizeTextRequest()
        ocr.recognitionLevel = .accurate
        ocr.revision = VNRecognizeTextRequestRevision3
        ocr.usesLanguageCorrection = false
        ocr.recognitionLanguages = ["en-US"]
        try VNImageRequestHandler(cgImage: crop).perform([ocr])
        let lines = (ocr.results ?? []).sorted { $0.boundingBox.midY > $1.boundingBox.midY }
            .compactMap { $0.topCandidates(1).first }
        guard !lines.isEmpty else { throw Refusal.boundaries }
        let text = lines.map { $0.string }.joined(separator: "\n")
        texts.append(text)
        provenance.append(["pdf_page": r.page, "rectangle_top_left": [r.x,r.y,r.w,r.h],
                           "recognized_line_count": lines.count,
                           "ocr_sha256": hexDigest(Data(text.utf8))])
    }
    let text = texts.joined(separator: "\n")
    let first = texts.first?.components(separatedBy: "\n").first?.uppercased() ?? ""
    let last = texts.last?.components(separatedBy: "\n").last?.lowercased() ?? ""
    let upper = text.uppercased()
    guard first.contains("HABEAS CORPUS"), first.contains("BOSE"),
          last == "the application is dismissed.",
          !upper.contains("SUPREME COURT REPORTS"),
          !upper.contains("RAJADHYAKSHA"), !upper.contains("TIMES OF INDIA"),
          text.split(whereSeparator: { $0.isWhitespace }).count > 500 else { throw Refusal.boundaries }
    if arguments.count == 4 {
        // Explicit local output only, separately from the receipt and never overwritten.
        try Data(text.utf8).write(to: URL(fileURLWithPath: arguments[3]), options: [.withoutOverwriting])
    }
    let receipt: [String: Any] = ["archive_partition": 1953, "archive_id": "1953_1_210_215",
        "source_edition": "[1953] 1 SCR 210–215",
        "neutral": "1952 INSC 63", "pdf_sha256": expected,
        "ocr_sha256": hexDigest(Data(text.utf8)), "regions": provenance,
        "vision_revision": ocrRevision(), "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "status": "ocr_candidate_pending_word_review", "print_boundaries_visually_reviewed": true,
        "independent_lawyer_review": false]
    print(String(decoding: try JSONSerialization.data(withJSONObject: receipt, options: [.sortedKeys,.prettyPrinted]), as: UTF8.self))
}

func ocrRevision() -> Int { VNRecognizeTextRequestRevision3 }
do { try run() }
catch { FileHandle.standardError.write(Data("Recovery held: \(error)\n".utf8)); exit(2) }
