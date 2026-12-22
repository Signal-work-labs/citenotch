// Offline pilot for two manually inspected, pinned SCR archive editions.
import AppKit
import CryptoKit
import Foundation
import PDFKit
import Vision

enum Refusal: Error { case usage, source, rendering, boundaries(Int) }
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


struct Recipe {
    let archiveID: String
    let neutral: String
    let date: String
    let officialPage: Int
    let officialRow: Int
    let digest: String
    let pageCount: Int
    let regions: [Region]
    let opening: String
    let closing: String
}

// All regions in physical PDF page coordinates, top-left fractions. These are
// intentionally edition-specific, not general automatic judgment boundaries.
let recipes = [
    Recipe(archiveID: "1952_1_513_518", neutral: "1952 INSC 13", date: "1952-03-07",
           officialPage: 10, officialRow: 120,
           digest: "63f75a1dbc75066a79e5cc8baf9b66ca56ff59067c939b9a0e507d4b91e2ded6",
           pageCount: 6,
           regions: [Region(2, 0.208, 0.202, 0.650, 0.683), Region(3, 0.118, 0.065, 0.657, 0.815),
                     Region(4, 0.235, 0.064, 0.645, 0.811), Region(5, 0.146, 0.062, 0.635, 0.781),
                     Region(6, 0.240, 0.062, 0.655, 0.734)],
           opening: "this appeal is on behalf", closing: "will bear his own costs in this appeal."),
    Recipe(archiveID: "1952_1_674_682", neutral: "1952 INSC 36", date: "1952-05-26",
           officialPage: 11, officialRow: 143,
           digest: "af0bef8d190318aec38fb09ff99576c3e0f34dd5f12a3dcbfce6d29fd7d62f90",
           pageCount: 9,
           regions: [Region(3, 0.228, 0.137, 0.681, 0.741), Region(4, 0.111, 0.084, 0.688, 0.819),
                     Region(5, 0.183, 0.084, 0.730, 0.835), Region(6, 0.112, 0.105, 0.664, 0.822),
                     Region(7, 0.224, 0.111, 0.655, 0.811), Region(8, 0.116, 0.108, 0.671, 0.788),
                     Region(9, 0.225, 0.112, 0.695, 0.610)],
           opening: "this is an appeal from an order", closing: "in respect of the matters to which this appeal relates.")
]

func recover(_ pdf: PDFDocument, recipe: Recipe) throws -> (String, [[String: Any]]) {
    var texts: [String] = []
    var provenance: [[String: Any]] = []
    for r in recipe.regions {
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
        guard !lines.isEmpty else { throw Refusal.boundaries(r.page) }
        let text = lines.map { $0.string }.joined(separator: "\n")
        texts.append(text)
        provenance.append(["pdf_page": r.page, "rectangle_top_left": [r.x,r.y,r.w,r.h],
                           "recognized_line_count": lines.count,
                           "ocr_sha256": hexDigest(Data(text.utf8))])
    }
    let text = texts.joined(separator: "\n")

    let lower = text.lowercased()
    let first = texts.first?.components(separatedBy: "\n").first?.lowercased() ?? ""
    guard first.contains(recipe.opening),
          lower.split(whereSeparator: { $0.isWhitespace }).joined(separator: " ").hasSuffix(recipe.closing),
          !lower.contains("supreme court reports"), !lower.contains("agent for the"),
          text.split(whereSeparator: { $0.isWhitespace }).count > 500
    else { throw Refusal.boundaries(0) }
    return (text, provenance)
}

func run() throws -> Bool {
    var args = Array(CommandLine.arguments.dropFirst())
    var localDirectory: URL?
    if args.first == "--local-directory", args.count >= 3 {
        let directory = URL(fileURLWithPath: args[1], isDirectory: true)
        guard (try directory.resourceValues(forKeys: [.isDirectoryKey])).isDirectory == true else {
            throw Refusal.usage
        }
        localDirectory = directory
        args.removeFirst(2)
    }
    guard (1...12).contains(args.count) else { throw Refusal.usage }
    var entries: [[String: Any]] = []
    var unique: Set<String> = []
    var held = 0
    for (index, path) in args.enumerated() {
        var entry: [String: Any] = ["input_number": index + 1]
        do {
            let file = URL(fileURLWithPath: path)
            guard (try file.resourceValues(forKeys: [.isRegularFileKey])).isRegularFile == true
                else { throw Refusal.source }
            let handle = try FileHandle(forReadingFrom: file)
            defer { try? handle.close() }
            let bytes = try handle.read(upToCount: 2_000_001) ?? Data()
            guard bytes.count <= 2_000_000 else { throw Refusal.source }
            let digest = hexDigest(bytes)
            guard let recipe = recipes.first(where: { $0.digest == digest }),
                  let pdf = PDFDocument(data: bytes), pdf.pageCount == recipe.pageCount
                else { throw Refusal.source }
            entry["archive_id"] = recipe.archiveID
            entry["pdf_sha256"] = digest
            guard unique.insert(digest).inserted else {
                entry["status"] = "duplicate_input_held"
                held += 1
                entries.append(entry)
                continue
            }
            let (text, regions) = try recover(pdf, recipe: recipe)
            let data = Data(text.utf8)
            if let directory = localDirectory {
                try data.write(to: directory.appendingPathComponent(recipe.archiveID + ".review-only.ocr.txt"),
                               options: [.withoutOverwriting])
            }
            entry["archive_partition"] = 1952
            entry["archive_member"] = recipe.archiveID + "_EN.pdf"
            entry["neutral"] = recipe.neutral
            entry["decision_date"] = recipe.date
            entry["official_identity"] = ["annexure": "SCI Phase II neutral citation register",
                                          "source_url": "https://cdnbbsr.s3waas.gov.in/s3ec0490f1f4972d133619a60c30f3559e/documents/notices-circulars/27092023_103142.pdf",
                                          "physical_page": recipe.officialPage,
                                          "row_ordinal": recipe.officialRow] as [String: Any]
            entry["ocr_sha256"] = hexDigest(data)
            entry["word_count"] = text.split(whereSeparator: { $0.isWhitespace }).count
            entry["regions"] = regions
            entry["status"] = "ocr_candidate_pending_word_review"
            entry["print_boundaries_visually_reviewed"] = true
            entry["independent_lawyer_review"] = false
        } catch {
            held += 1
            entry["status"] = "held"
            // Do not expose local filesystem paths or extracted text.
            switch error {
            case Refusal.source: entry["reason"] = "source_not_pinned_or_invalid"
            case Refusal.rendering: entry["reason"] = "rendering_failed"
            case Refusal.boundaries(let p): entry["reason"] = p > 0 ? "empty_ocr_page_\(p)" : "body_anchors_or_exclusions_failed"
            default: entry["reason"] = "local_io_or_ocr_failed"
            }
        }
        entries.append(entry)
    }
    let report: [String: Any] = ["version": 1, "status": "offline_review_only",
         "vision_revision": VNRecognizeTextRequestRevision3,
         "os": ProcessInfo.processInfo.operatingSystemVersionString,
         "candidates": entries.count - held, "held": held, "entries": entries]
    print(String(decoding: try JSONSerialization.data(withJSONObject: report, options: [.sortedKeys,.prettyPrinted]), as: UTF8.self))
    return held == 0
}
do { if try !run() { exit(2) } }
catch {
    FileHandle.standardError.write(Data("Usage: swift scripts/recover_reviewed_scr_pilot.swift [--local-directory existing-dir] pinned.pdf [pinned.pdf ...]\n".utf8))
    exit(2)
}
