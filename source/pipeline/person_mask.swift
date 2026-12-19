import Vision
import CoreImage
import AppKit
let a = CommandLine.arguments
let url = URL(fileURLWithPath: a[1])
let req = VNGeneratePersonSegmentationRequest()
req.qualityLevel = .accurate
req.outputPixelFormat = kCVPixelFormatType_OneComponent8
let h = VNImageRequestHandler(url: url, options: [:])
try h.perform([req])
guard let pb = req.results?.first?.pixelBuffer else { print("none"); exit(1) }
let ci = CIImage(cvPixelBuffer: pb)
let rep = NSBitmapImageRep(ciImage: ci)
try rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: a[2]))
print(rep.pixelsWide, rep.pixelsHigh)
