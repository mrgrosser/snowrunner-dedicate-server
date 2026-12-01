using System;
using System.Collections.Generic;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Windows.Forms;

internal sealed class InputCalibration : Form
{
    [DllImport("user32.dll")]
    private static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")]
    private static extern IntPtr GetFocus();
    [DllImport("user32.dll")]
    private static extern int GetMessageTime();

    private const int WmKeyDown = 0x100, WmKeyUp = 0x101;
    private readonly Dictionary<Keys, int> starts = new Dictionary<Keys, int>();
    private readonly List<string> lines = new List<string>();
    private readonly Timer timeout = new Timer();

    private InputCalibration()
    {
        Text = "SnowRunner Input Calibration";
        ClientSize = new Size(680, 300);
        lines.Add("This window measures Escape, M and Enter while it has keyboard focus.");
        lines.Add("The window closes automatically after 60 seconds.");
        timeout.Interval = 60000;
        timeout.Tick += delegate { Close(); };
        Shown += delegate { timeout.Start(); };
        Deactivate += delegate { starts.Clear(); };
        FormClosed += delegate { timeout.Dispose(); };
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        base.OnPaint(e);
        e.Graphics.DrawString(string.Join(Environment.NewLine, lines), Font,
            SystemBrushes.ControlText, new PointF(12, 12));
    }

    protected override bool IsInputKey(Keys keyData)
    {
        var key = keyData & Keys.KeyCode;
        return key == Keys.Escape || key == Keys.M || key == Keys.Return || base.IsInputKey(keyData);
    }

    private static string Decode(Dictionary<Keys, int> starts, int message, Keys key,
        long flags, int time)
    {
        if ((message != WmKeyDown && message != WmKeyUp) ||
            (key != Keys.Escape && key != Keys.M && key != Keys.Return)) return null;
        int scan = (int)((flags >> 16) & 0xff);
        bool extended = ((flags >> 24) & 1) != 0;
        string info = string.Format("{0} scan=0x{1:X2} extended={2}", key, scan, extended);
        if (message == WmKeyDown)
        {
            if ((flags & (1L << 30)) != 0) return info + " repeated";
            starts[key] = time;
            return info + " down";
        }
        int down;
        if (!starts.TryGetValue(key, out down)) return info + " up without observed down";
        starts.Remove(key);
        return info + " up dwell_ms=" + unchecked((uint)(time - down));
    }

    protected override void WndProc(ref Message m)
    {
        if ((m.Msg == WmKeyDown || m.Msg == WmKeyUp) && GetForegroundWindow() == m.HWnd &&
            GetFocus() == m.HWnd)
        {
            string line = Decode(starts, m.Msg, (Keys)m.WParam.ToInt32(),
                m.LParam.ToInt64(), GetMessageTime());
            if (line != null)
            {
                Console.WriteLine(line);
                Console.Out.Flush();
                if (lines.Count == 15) lines.RemoveAt(2);
                lines.Add(line);
                Invalidate();
            }
        }
        base.WndProc(ref m);
    }

    [STAThread]
    private static int Main(string[] args)
    {
        if (args.Length == 1 && args[0] == "--self-test")
        {
            var keys = new Dictionary<Keys, int>();
            long scan = 0x32L << 16;
            bool ok = Decode(keys, WmKeyDown, Keys.A, scan, 0) == null
                && Decode(keys, WmKeyDown, Keys.M, scan, 100) == "M scan=0x32 extended=False down"
                && Decode(keys, WmKeyDown, Keys.M, scan | (1L << 30), 120).EndsWith(" repeated")
                && Decode(keys, WmKeyUp, Keys.M, scan, 166).EndsWith("dwell_ms=66")
                && Decode(keys, WmKeyUp, Keys.M, scan, 167).EndsWith("without observed down")
                && keys.Count == 0;
            Console.WriteLine(ok ? "PASS calibration decoder" : "FAIL calibration decoder");
            return ok ? 0 : 1;
        }
        if (args.Length != 0) return 2;
        Application.EnableVisualStyles();
        using (var form = new InputCalibration()) Application.Run(form);
        return 0;
    }
}
