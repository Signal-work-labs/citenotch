// Rasterize requested physical regions of a local, byte-pinned PDF. No OCR.
import AppKit
import CryptoKit
import Foundation
import PDFKit

enum Invalid: Error { case request, source, rendering }
struct Clip: Decodable {
    let page: Int
    let rectangle: [Double]
}

func run() throws {
    let args = CommandLine.arguments
    guard args.count == 3 else { throw Invalid.request }
    let input = try FileHandle(forReadingFrom: URL(fileURLWithPath: args[1]))
    defer { try? input.close() }
    let bytes = try input.read(upToCount: 2_000_001) ?? Data()
    let sha = SHA256.hash(data: bytes).map { String(format: "%02x", $0) }.joined()
    guard bytes.count <= 2_000_000, sha == args[2],
          let pdf = PDFDocument(data: bytes), pdf.pageCount <= 24 else { throw Invalid.source }
    let request = try FileHandle.standardInput.read(upToCount: 30_001) ?? Data()
    let clips = try JSONDecoder().decode([Clip].self, from: request)
    guard request.count <= 30_000, (1...64).contains(clips.count) else { throw Invalid.request }
    var pages: [Int: CGImage] = [:]
    var images: [String] = []
    var totalBytes = 0
    for clip in clips {
        let r = clip.rectangle
        guard r.count == 4, r.allSatisfy({ $0.isFinite }), r[0] >= 0, r[1] >= 0,
              r[2] > 0, r[3] > 0, r[0]+r[2] <= 1, r[1]+r[3] <= 1,
              (1...pdf.pageCount).contains(clip.page) else { throw Invalid.request }
        let image: CGImage
        if let existing = pages[clip.page] {
            image = existing
        } else {
            guard let page = pdf.page(at: clip.page-1),
                  let tiff = page.thumbnail(of: CGSize(width: 1600, height: 2200), for: .mediaBox).tiffRepresentation,
                  let bitmap = NSBitmapImageRep(data: tiff), let full = bitmap.cgImage else { throw Invalid.rendering }
            image = full
            pages[clip.page] = image
        }
        let width = Double(image.width), height = Double(image.height)
        let cropBox = CGRect(x: r[0]*width, y: r[1]*height, width: r[2]*width, height: r[3]*height).integral
        guard let crop = image.cropping(to: cropBox),
              let png = NSBitmapImageRep(cgImage: crop).representation(using: .png, properties: [:])
        else { throw Invalid.rendering }
        totalBytes += png.count
        guard totalBytes <= 5_000_000 else { throw Invalid.rendering }
        images.append(png.base64EncodedString())
    }
    FileHandle.standardOutput.write(try JSONEncoder().encode(images))
}

do { try run() }
catch { FileHandle.standardError.write(Data("Scan clip held.\n".utf8)); exit(2) }
