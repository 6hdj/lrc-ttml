using System;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using Lyric2TTML.Shell.Backend;
using Microsoft.UI.Xaml;

namespace Lyric2TTML.Shell;

public partial class App : Application
{
    private Window? _window;

    /// <summary>主窗口引用（文件对话框需要 owner 句柄）。</summary>
    public static Window? MainWindow { get; private set; }

    /// <summary>全应用唯一的后端进程管理器（退出时必须清理，见 MainWindow.Closed）。</summary>
    public static BackendHost Backend { get; } = new();

    public App() => InitializeComponent();

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int MessageBoxW(IntPtr hWnd, string text, string caption, uint type);

    [DllImport("kernel32.dll")]
    private static extern IntPtr GetCurrentProcess();

    [DllImport("advapi32.dll", SetLastError = true)]
    private static extern bool OpenProcessToken(IntPtr process, uint access, out IntPtr token);

    [DllImport("advapi32.dll", SetLastError = true)]
    private static extern bool GetTokenInformation(IntPtr token, int infoClass,
        IntPtr info, int infoLength, out int returnLength);

    [DllImport("kernel32.dll")]
    private static extern bool CloseHandle(IntPtr handle);

    /// <summary>必须看 TokenElevation；受限管理员令牌的 IsInRole 可能误判。</summary>
    private static bool IsElevated()
    {
        try
        {
            if (!OpenProcessToken(GetCurrentProcess(), 0x0008, out var token)) return false;
            try
            {
                var buf = Marshal.AllocHGlobal(4);
                try
                {
                    if (!GetTokenInformation(token, 20, buf, 4, out _)) return false;
                    return Marshal.ReadInt32(buf) == 1;
                }
                finally { Marshal.FreeHGlobal(buf); }
            }
            finally { CloseHandle(token); }
        }
        catch { return false; }
    }

    protected override void OnLaunched(LaunchActivatedEventArgs args)
    {
        var cmd = Environment.GetCommandLineArgs();
        var selfTest = cmd.Any(a => a == "--pages-smoke" || a == "--theme-smoke");
        // 本机热修/开发：允许在非管理员进程里打开界面并挂到已运行的后端；正常启动仍要求管理员。
        var allowNonAdmin = Environment.GetEnvironmentVariable("L2T_ALLOW_NON_ADMIN") == "1";
        if (!selfTest && !allowNonAdmin && !IsElevated())
        {
            MessageBoxW(IntPtr.Zero,
                "请关闭软件，用右键管理员权限打开。",
                "需要管理员权限", 0x00000010);
            Environment.Exit(1);
            return;
        }

        _window = new MainWindow();
        MainWindow = _window;
        _window.Activate();

        // `--pages-smoke`：**逐页构造**并把结果写文件再退出。
        // 为什么需要它：XAML 错误（未定义资源键 / 布局越界）只在**页面真正加载**时才抛，
        // 而这里没有 UI 自动化 ⇒ 用一个自检开关把"每个页面都能构造"变成可验收项。
        if (Environment.GetCommandLineArgs().Any(a => a == "--theme-smoke"))
        {
            var mw = _window as MainWindow;
            try
            {
                mw?.ApplyTheme(2);   // 深色
                // 等一个布局周期，让 ActualTheme 真正更新
                _window.DispatcherQueue.TryEnqueue(() =>
                {
                    try
                    {
                        File.WriteAllText(Path.Combine(AppContext.BaseDirectory, "theme-smoke.txt"),
                            mw?.ThemeReport() ?? "no window");
                    }
                    catch { }
                    Environment.Exit(0);
                });
            }
            catch
            {
                Environment.Exit(1);
            }
            return;
        }

        if (Environment.GetCommandLineArgs().Any(a => a == "--pages-smoke"))
        {
            var report = (_window as MainWindow)?.RunPagesSmoke() ?? "no main window";
            try
            {
                File.WriteAllText(Path.Combine(AppContext.BaseDirectory, "pages-smoke.txt"), report);
            }
            catch
            {
                // 写不了就只靠退出码，不假装成功
            }
            Environment.Exit(report.Contains("FAIL", StringComparison.Ordinal) ? 1 : 0);
        }
    }
}
