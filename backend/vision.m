// Read one local PNG/JPEG from stdin. No files, shell commands or URLs.
#import <Foundation/Foundation.h>
#import <Vision/Vision.h>
#import <ImageIO/ImageIO.h>

int main(void) {
    @autoreleasepool {
        NSData *bytes = [[NSFileHandle fileHandleWithStandardInput] readDataToEndOfFile];
        if (bytes.length > 5 * 1024 * 1024) return 1;
        CGImageSourceRef source = CGImageSourceCreateWithData((__bridge CFDataRef)bytes, NULL);
        if (!source || CGImageSourceGetCount(source) != 1) return 2;
        NSString *kind = (__bridge NSString *)CGImageSourceGetType(source);
        if (![kind isEqual:@"public.png"] && ![kind isEqual:@"public.jpeg"]) return 2;
        NSDictionary *info = CFBridgingRelease(CGImageSourceCopyPropertiesAtIndex(source, 0, NULL));
        NSUInteger w = [info[(__bridge NSString *)kCGImagePropertyPixelWidth] unsignedIntegerValue];
        NSUInteger h = [info[(__bridge NSString *)kCGImagePropertyPixelHeight] unsignedIntegerValue];
        if (!w || !h || w > 8192 || h > 8192 || w*h > 16000000) return 3;
        // Honor phone EXIF rotation and bound the recognition bitmap.
        NSDictionary *options = @{
            (__bridge NSString *)kCGImageSourceCreateThumbnailFromImageAlways: @YES,
            (__bridge NSString *)kCGImageSourceCreateThumbnailWithTransform: @YES,
            (__bridge NSString *)kCGImageSourceThumbnailMaxPixelSize: @4096
        };
        CGImageRef image = CGImageSourceCreateThumbnailAtIndex(source, 0,
                                                (__bridge CFDictionaryRef)options);
        CFRelease(source);
        if (!image) return 4;
        w = CGImageGetWidth(image);
        h = CGImageGetHeight(image);
        VNRecognizeTextRequest *request = [VNRecognizeTextRequest new];
        request.recognitionLevel = VNRequestTextRecognitionLevelAccurate;
        request.minimumTextHeight = 0.005; // Small headers on tall screenshots.
        request.usesLanguageCorrection = NO;

        VNImageRequestHandler *handler = [[VNImageRequestHandler alloc] initWithCGImage:image options:@{}];
        if (![handler performRequests:@[request] error:NULL] || request.results.count == 0) {
            // Supply a plain CPU-backed bitmap if the default image conversion fails.
            CVPixelBufferRef pixels = NULL;
            if (CVPixelBufferCreate(NULL, w, h, kCVPixelFormatType_32BGRA, NULL, &pixels)
                != kCVReturnSuccess) return 5;
            if (CVPixelBufferLockBaseAddress(pixels, 0) != kCVReturnSuccess) return 5;
            CGColorSpaceRef space = CGColorSpaceCreateDeviceRGB();
            CGContextRef ctx = CGBitmapContextCreate(CVPixelBufferGetBaseAddress(pixels),
                w, h, 8, CVPixelBufferGetBytesPerRow(pixels), space,
                kCGBitmapByteOrder32Little | kCGImageAlphaPremultipliedFirst);
            CGColorSpaceRelease(space);
            if (!ctx) return 5;
            CGContextSetRGBFillColor(ctx, 1, 1, 1, 1);
            CGContextFillRect(ctx, CGRectMake(0,0,w,h));
            CGContextDrawImage(ctx, CGRectMake(0,0,w,h), image);
            CGContextRelease(ctx);
            CVPixelBufferUnlockBaseAddress(pixels, 0);
            handler = [[VNImageRequestHandler alloc] initWithCVPixelBuffer:pixels options:@{}];
            request = [VNRecognizeTextRequest new];
            request.recognitionLevel = VNRequestTextRecognitionLevelFast;
            request.usesLanguageCorrection = NO;
            BOOL ok = [handler performRequests:@[request] error:NULL];
            CVPixelBufferRelease(pixels);
            if (!ok) return 5;
        }
        CGImageRelease(image);
        NSMutableArray *lines = [NSMutableArray array];
        for (VNRecognizedTextObservation *row in request.results) {
            NSString *line = [row topCandidates:1].firstObject.string;
            if (line.length) [lines addObject:line];
        }
        NSString *text = [lines componentsJoinedByString:@"\n"];
        if (!text.length || text.length > 8000) return 6;
        [[NSFileHandle fileHandleWithStandardOutput] writeData:[text dataUsingEncoding:NSUTF8StringEncoding]];
        return 0;
    }
}
