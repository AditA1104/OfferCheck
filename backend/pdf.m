// Parse selectable text only. No viewer, actions, URL loading or disk output.
#import <PDFKit/PDFKit.h>
int main(void) {
    @autoreleasepool {
        NSData *data = [[NSFileHandle fileHandleWithStandardInput] readDataToEndOfFile];
        if (data.length > 5 * 1024 * 1024) return 1;
        PDFDocument *doc = [[PDFDocument alloc] initWithData:data];
        if (!doc || doc.isEncrypted || !doc.allowsCopying ||
            !doc.pageCount || doc.pageCount > 12) return 2;
        NSMutableArray *pages = [NSMutableArray array];
        NSUInteger length = 0;
        for (NSUInteger i = 0; i < doc.pageCount; i++) {
            NSString *text = [[doc pageAtIndex:i].string
                stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
            length += text.length + (i > 0);
            if (!text.length || length > 8000) return 3;
            [pages addObject:text];
        }
        [[NSFileHandle fileHandleWithStandardOutput] writeData:
            [[pages componentsJoinedByString:@"\n"] dataUsingEncoding:NSUTF8StringEncoding]];
        return 0;
    }
}
