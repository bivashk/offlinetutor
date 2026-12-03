import Foundation
import Vision

do {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    let url = URL(fileURLWithPath: CommandLine.arguments[1])
    try VNImageRequestHandler(url: url).perform([request])
    for line in request.results ?? [] {
        if let text = line.topCandidates(1).first?.string { print(text) }
    }
} catch {
    FileHandle.standardError.write(Data(error.localizedDescription.utf8))
    exit(1)
}
