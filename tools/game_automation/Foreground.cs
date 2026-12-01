using System;
using System.Globalization;
using System.Runtime.InteropServices;
using System.Text;

internal static class Foreground
{
    [DllImport("user32.dll")]
    private static extern IntPtr GetForegroundWindow();

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int GetWindowText(IntPtr window, StringBuilder text, int size);

    public static bool IsRetailGame(string windowId)
    {
        long id;
        var hwnd = GetForegroundWindow();
        if (!long.TryParse(windowId, NumberStyles.None, CultureInfo.InvariantCulture, out id)
            || hwnd == IntPtr.Zero || hwnd.ToInt64() != id) return false;

        var title = new StringBuilder(256);
        if (GetWindowText(hwnd, title, title.Capacity) == 0
            || !title.ToString().StartsWith("SnowRunner ::", StringComparison.Ordinal)) return false;
        // The managed window inventory independently checks the executable path.
        return GetForegroundWindow() == hwnd;
    }
}
