// OCR for a screenshot supplied on stdin. No desktop capture or input APIs.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices.WindowsRuntime;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using Windows.Graphics.Imaging;
using Windows.Media.Ocr;

internal static class MenuOcr
{
    private static void AddLines(List<object> rows, OcrResult result, bool mask, int x, int y, int scale = 1)
    {
        foreach (var line in result.Lines) {
            rows.Add(new {text = line.Text, mask, words = line.Words.Select(word => new {
                text = word.Text, x = x + word.BoundingRect.X/scale, y = y + word.BoundingRect.Y/scale,
                w = word.BoundingRect.Width/scale, h = word.BoundingRect.Height/scale
            }).ToArray()});
        }
    }

    private static async Task RecognizeRegion(OcrEngine engine, List<object> rows, byte[] pixels,
        int width, int height, double left, double top, double span, double bottom, int threshold)
    {
        int x = (int)(width * left), y = (int)(height * top);
        int cw = (int)(width * span), ch = (int)(height * (bottom - top));
        var crop = new byte[cw * ch * 4];
        for (int i=0; i<ch; i++)
            Array.Copy(pixels, ((y+i)*width+x)*4, crop, i*cw*4, cw*4);
        using (var card = new SoftwareBitmap(BitmapPixelFormat.Bgra8, cw, ch, BitmapAlphaMode.Ignore)) {
            card.CopyFromBuffer(crop.AsBuffer());
            AddLines(rows, await engine.RecognizeAsync(card), false, x, y);
        }
        if (threshold > 0) {
            var ink = new byte[cw * ch];
            for (int i=0; i<ink.Length; i++) {
                int p = i * 4;
                ink[i] = (byte)(Math.Min(crop[p], Math.Min(crop[p+1], crop[p+2])) > threshold ? 0 : 255);
            }
            var enlarged = new byte[ink.Length*4];
            for (int i=0;i<ch*2;i++) for (int j=0;j<cw*2;j++) enlarged[i*cw*2+j] = ink[(i/2)*cw+j/2];
            using (var label = new SoftwareBitmap(BitmapPixelFormat.Gray8, cw*2, ch*2, BitmapAlphaMode.Ignore)) {
                label.CopyFromBuffer(enlarged.AsBuffer());
                AddLines(rows, await engine.RecognizeAsync(label), true, x, y, 2);
            }
        }
    }
    private static async Task<string> Recognize()
    {
        using (var png = new MemoryStream())
        {
            Console.OpenStandardInput().CopyTo(png);
            if (png.Length < 8 || png.Length > 32 * 1024 * 1024)
                throw new InvalidDataException("Invalid screenshot size.");
            png.Position = 0;
            using (var input = png.AsRandomAccessStream())
            {
                var decoder = await BitmapDecoder.CreateAsync(input);
                var engine = OcrEngine.TryCreateFromUserProfileLanguages();
                if (engine == null) throw new InvalidOperationException("No Windows OCR language installed.");
                using (var bitmap = await decoder.GetSoftwareBitmapAsync(BitmapPixelFormat.Bgra8, BitmapAlphaMode.Ignore))
                using (var mask = new SoftwareBitmap(BitmapPixelFormat.Gray8, bitmap.PixelWidth, bitmap.PixelHeight))
                {
                    var result = await engine.RecognizeAsync(bitmap);
                    int size = checked(bitmap.PixelWidth * bitmap.PixelHeight);
                    var colors = new byte[checked(size * 4)];
                    bitmap.CopyToBuffer(colors.AsBuffer());
                    var gray = new byte[size];
                    for (int i = 0; i < size; i++) {
                        int p = i * 4;
                        gray[i] = (byte)((colors[p] >= 225 && colors[p+1] >= 225 && colors[p+2] >= 225) ? 0 : 255);
                    }
                    mask.CopyFromBuffer(gray.AsBuffer());
                    var highContrast = await engine.RecognizeAsync(mask);
                    var rows = new List<object>();
                    AddLines(rows, highContrast, true, 0, 0);
                    AddLines(rows, result, false, 0, 0);
                    if (result.Text.IndexOf("SNOWRUNNER", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        highContrast.Text.IndexOf("SNOWRUNNER", StringComparison.OrdinalIgnoreCase) >= 0)
                        await RecognizeRegion(engine, rows, colors, bitmap.PixelWidth, bitmap.PixelHeight, .468, .750, .039, .797, 165);
                    await RecognizeRegion(engine, rows, colors, bitmap.PixelWidth, bitmap.PixelHeight, .55, .903, .443, .953, 90);
                    if (result.Text.IndexOf("WARNING", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        highContrast.Text.IndexOf("WARNING", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        await RecognizeRegion(engine, rows, colors, bitmap.PixelWidth, bitmap.PixelHeight, .464, .621, .035, .658, 85);
                        await RecognizeRegion(engine, rows, colors, bitmap.PixelWidth, bitmap.PixelHeight, .524, .621, .035, .658, 85);
                    }
                    if (highContrast.Text.IndexOf("SAVED GAMES", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        result.Text.IndexOf("SAVED GAMES", StringComparison.OrdinalIgnoreCase) >= 0) {
                        // Isolate card headings and names from the surrounding
                        // scenery and neighbouring identical campaign names.
                        for (int column=0; column<4; column++) {
                            double left = .09 + column * .2083;
                            await RecognizeRegion(engine, rows, colors, bitmap.PixelWidth, bitmap.PixelHeight, left, .211, .065, .258, 172);
                            await RecognizeRegion(engine, rows, colors, bitmap.PixelWidth, bitmap.PixelHeight, left, .40, .192, .53, 0);
                        }
                    }
                    return new JavaScriptSerializer().Serialize(new {
                        width = bitmap.PixelWidth, height = bitmap.PixelHeight, lines = rows
                    });
                }
            }
        }
    }

    private static int Main(string[] args)
    {
        try {
            Console.OutputEncoding = new System.Text.UTF8Encoding(false);
            if (args.Length == 2 && (args[0] == "--foreground" || args[0] == "--steam-foreground")) {
                Console.Write(Foreground.Matches(args[1], args[0] == "--steam-foreground") ? "true" : "false");
                return 0;
            }
            if (args.Length == 2 && args[0] == "--game-pid") {
                Console.Write(Foreground.GameProcess(args[1]));
                return 0;
            }
            if (args.Length != 0) return 2;
            Console.Write(Recognize().GetAwaiter().GetResult());
            return 0;
        }
        catch (Exception error) { Console.Error.WriteLine(error.Message); return 1; }
    }
}
