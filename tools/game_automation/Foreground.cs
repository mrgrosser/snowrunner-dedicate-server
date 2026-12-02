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

    [DllImport("user32.dll")]
    private static extern uint GetWindowThreadProcessId(IntPtr window, out uint processId);

    public static uint GameProcess(string windowId)
    {
        if (!Matches(windowId, false)) return 0;
        var hwnd = new IntPtr(long.Parse(windowId, CultureInfo.InvariantCulture));
        uint pid;
        return GetWindowThreadProcessId(hwnd, out pid) != 0 && GetForegroundWindow() == hwnd ? pid : 0;
    }

    public static bool Matches(string windowId, bool steam)
    {
        long id;
        var hwnd = GetForegroundWindow();
        if (!long.TryParse(windowId, NumberStyles.None, CultureInfo.InvariantCulture, out id)
            || hwnd == IntPtr.Zero || hwnd.ToInt64() != id) return false;

        var title = new StringBuilder(256);
        if (GetWindowText(hwnd, title, title.Capacity) == 0) return false;
        string name = title.ToString();
        if (steam ? name != "Steam" : !name.StartsWith("SnowRunner ::", StringComparison.Ordinal)) return false;
        // The managed window inventory independently checks the executable path.
        return GetForegroundWindow() == hwnd;
    }
}
