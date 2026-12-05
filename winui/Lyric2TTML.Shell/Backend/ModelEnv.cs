using System;
using System.Diagnostics;
using System.IO;

namespace Lyric2TTML.Shell.Backend;

/// <summary>
/// 把设置页的「模型保存到」翻译成后端环境变量。
/// 空目录 = 不覆盖，保持原有行为；有目录 = 新下载写到该根目录。
/// </summary>
public static class ModelEnv
{
    public static string ModelDir => (SettingsHost.Current.ModelDir ?? "").Trim();

    public static void Apply(ProcessStartInfo psi)
    {
        var dir = ModelDir;
        if (dir.Length == 0) return;
        try { Directory.CreateDirectory(dir); } catch { /* 后端会报更具体的错误 */ }
        psi.Environment["L2T_MODEL_DIR"] = dir;
        var hf = Path.Combine(dir, "hf_cache");
        psi.Environment["L2T_HF_CACHE"] = hf;
        psi.Environment["HUGGINGFACE_HUB_CACHE"] = hf;
    }
}
