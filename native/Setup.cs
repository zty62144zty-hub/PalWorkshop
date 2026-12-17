using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("帕鲁工坊")]
[assembly: AssemblyProduct("PalWorkshop")]
[assembly: AssemblyVersion("0.9.0.2")]
[assembly: AssemblyFileVersion("0.9.0.2")]
[assembly: AssemblyInformationalVersion("0.9.0-rc.2")]

internal static class Setup
{
    const string Version = "0.9.0-rc.2";
    const string MainExe = "PalWorkshop.exe";
    const string RemoveExe = "Uninstall.exe";
    const string Manifest = ".palworkshop-files";
    const string Marker = "PalWorkshop/installed-files/v1";
    const string RegistryPath = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\PalWorkshop";
    static readonly StringComparer Compare = StringComparer.OrdinalIgnoreCase;
    static string Root { get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "PalWorkshop"); } }
    static string Launcher { get { return Path.Combine(Root, MainExe); } }

    // Reject junctions and links, including links in the middle of a managed path.
    static void NoLinks(string path)
    {
        try
        {
            if ((File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0)
                throw new IOException("路径包含链接，请先检查文件夹。\n" + path);
        }
        catch (FileNotFoundException) { }
        catch (DirectoryNotFoundException) { }
    }

    static string ManagedPath(string root, string relative)
    {
        string path = root;
        foreach (string part in relative.Replace('/', '\\').Split('\\'))
        {
            if (part.Length == 0 || part.TrimEnd(' ', '.') != part ||
                part.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0 ||
                System.Text.RegularExpressions.Regex.IsMatch(part, @"^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\.|$)",
                    System.Text.RegularExpressions.RegexOptions.IgnoreCase))
                throw new InvalidDataException("文件路径无效。");
            path = Path.Combine(path, part);
            NoLinks(path);
        }
        if (!Path.GetFullPath(path).StartsWith(root.TrimEnd('\\') + "\\", StringComparison.OrdinalIgnoreCase))
            throw new InvalidDataException("路径超出目标文件夹。");
        return path;
    }

    static List<string> Existing()
    {
        NoLinks(Path.GetDirectoryName(Root));
        NoLinks(Root);
        string path = ManagedPath(Root, Manifest);
        if (!File.Exists(path))
        {
            if (Directory.Exists(Root) && Directory.EnumerateFileSystemEntries(Root).Any())
                throw new IOException("安装目录已有其他文件。为保护原文件，操作已停止。");
            return new List<string>();
        }
        string[] lines = File.ReadAllLines(path, Encoding.UTF8);
        var files = lines.Skip(1).ToList();
        if (lines.FirstOrDefault() != Marker || !files.Contains(MainExe, Compare) ||
            !files.Contains(RemoveExe, Compare) || files.Contains(Manifest, Compare) ||
            files.Distinct(Compare).Count() != files.Count)
            throw new InvalidDataException("安装清单无效，未执行操作。");
        files.Add(Manifest);
        foreach (string file in files) ManagedPath(Root, file);
        if (File.Exists(Launcher))
        {
            try { using (File.Open(Launcher, FileMode.Open, FileAccess.Read, FileShare.None)) { } }
            catch (IOException) { throw new IOException("请完全退出帕鲁工坊后重试。"); }
        }
        return files;
    }

    static void Shortcuts(bool create, Dictionary<string, byte[]> removed = null)
    {
        dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell", true));
        foreach (var folder in new [] { Environment.SpecialFolder.Programs, Environment.SpecialFolder.DesktopDirectory })
        {
            string dir = Environment.GetFolderPath(folder);
            if (String.IsNullOrEmpty(dir)) throw new IOException("未找到开始菜单或桌面目录。");
            string file = Path.Combine(dir, "帕鲁工坊.lnk");
            NoLinks(file);
            if (!create && !File.Exists(file)) continue;
            dynamic shortcut = shell.CreateShortcut(file);
            if (File.Exists(file) && !Compare.Equals((string)shortcut.TargetPath, Launcher)) continue;
            if (!create)
            {
                byte[] previous = removed == null ? null : File.ReadAllBytes(file);
                File.Delete(file);
                if (removed != null) removed.Add(file, previous);
                continue;
            }
            shortcut.TargetPath = Launcher;
            shortcut.WorkingDirectory = Root;
            shortcut.Arguments = "";
            shortcut.IconLocation = Launcher + ",0";
            shortcut.Description = "帕鲁工坊";
            shortcut.Save();
        }
    }

    static void RemoveRegistration()
    {
        using (var key = Registry.CurrentUser.OpenSubKey(RegistryPath))
        {
            if (key == null || !Compare.Equals(key.GetValue("InstallLocation") as string, Root)) return;
        }
        Registry.CurrentUser.DeleteSubKey(RegistryPath, false);
    }

    static void TrimFolders(string root, IEnumerable<string> files)
    {
        var dirs = new HashSet<string>(Compare);
        foreach (string file in files)
        {
            string dir = Path.GetDirectoryName(ManagedPath(root, file));
            while (!Compare.Equals(dir, root) && dir.StartsWith(root + "\\", StringComparison.OrdinalIgnoreCase))
            {
                dirs.Add(dir);
                dir = Path.GetDirectoryName(dir);
            }
        }
        dirs.Add(root);
        foreach (string dir in dirs.OrderByDescending(d => d.Length))
        {
            NoLinks(dir);
            if (Directory.Exists(dir) && !Directory.EnumerateFileSystemEntries(dir).Any()) Directory.Delete(dir);
        }
    }

    static void Move(string from, string to, string relative)
    {
        string dst = ManagedPath(to, relative);
        Directory.CreateDirectory(Path.GetDirectoryName(dst));
        File.Move(ManagedPath(from, relative), dst);
    }

#if UNINSTALLER
    const string Action = "卸载";
    const string Details = "将移除程序和快捷方式。你的存档、备份和个人设置会保留。";
    static void Run()
    {
        string self = ManagedPath(Root, RemoveExe);
        if (!Compare.Equals(Assembly.GetExecutingAssembly().Location, self))
            throw new IOException("请从 Windows 已安装的应用中卸载帕鲁工坊。");
        var files = Existing();
        if (files.Count == 0) throw new IOException("未找到安装记录。");
        string temp = Path.GetTempPath();
        if (!Compare.Equals(Path.GetPathRoot(temp), Path.GetPathRoot(Root)))
            temp = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Temp");
        RetireFiles(Root, temp, files, delegate(Dictionary<string, byte[]> removed) {
            Shortcuts(false, removed);
            RemoveRegistration();
        });
    }

    // Keep every file recoverable until all moves, shortcuts and registration succeed.
    internal static void RetireFiles(string root, string temp, List<string> files,
                                    Action<Dictionary<string, byte[]>> unregister)
    {
        string self = ManagedPath(root, RemoveExe);
        var candidates = new List<string>();
        foreach (string file in files)
        {
            if (Compare.Equals(file, RemoveExe)) continue;
            string path = ManagedPath(root, file);
            if (!File.Exists(path)) continue;
            try
            {
                if ((File.GetAttributes(path) & FileAttributes.ReadOnly) != 0)
                    throw new IOException("文件只读，请检查后重试。\n" + file);
                using (File.Open(path, FileMode.Open, FileAccess.Read, FileShare.None)) { }
            }
            catch (IOException ex)
            {
                throw new IOException("文件正被占用或无法访问，请关闭相关程序后重试。\n" + file, ex);
            }
            candidates.Add(file);
        }
        string work = Path.Combine(temp, "PalWorkshop-removed-" + Guid.NewGuid().ToString("N"));
        NoLinks(work);
        Directory.CreateDirectory(work);
        var moved = new List<string>();
        var removed = new Dictionary<string, byte[]>(Compare);
        bool selfMoved = false;
        try
        {
            foreach (string file in candidates)
            {
                Move(root, work, file);
                moved.Add(file);
            }
            // Windows cannot delete a running executable. Leave only this small
            // uninstaller in the user temp folder after a successful removal.
            File.Move(self, work + ".exe");
            selfMoved = true;
            unregister(removed);
        }
        catch (Exception original)
        {
            var failures = new List<Exception>();
            if (selfMoved)
            {
                try { File.Move(work + ".exe", self); }
                catch (Exception e) { failures.Add(e); }
            }
            foreach (string file in moved.AsEnumerable().Reverse())
            {
                try { Move(work, root, file); }
                catch (Exception e) { failures.Add(e); }
            }
            foreach (var entry in removed)
            {
                try
                {
                    using (var stream = File.Open(entry.Key, FileMode.CreateNew, FileAccess.Write))
                        stream.Write(entry.Value, 0, entry.Value.Length);
                }
                catch (Exception e) { failures.Add(e); }
            }
            if (failures.Count != 0)
            {
                failures.Add(original);
                throw new IOException("卸载中断，部分文件无法还原。请保留临时目录。\n" + work,
                                      new AggregateException(failures));
            }
            TryTrim(work, candidates);
            throw;
        }
        // An unrelated program can lock a staged file after commit. It is now
        // only a temporary file, so this must not cause a second uninstall.
        foreach (string file in moved)
        {
            try { File.Delete(ManagedPath(work, file)); }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }
        TryTrim(work, candidates);
        TryTrim(root, files);
    }

    static void TryTrim(string folder, IEnumerable<string> files)
    {
        try { TrimFolders(folder, files); }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }
#else
    const string Action = "安装";
    const string Details = "仅为当前用户安装，并创建开始菜单和桌面快捷方式。请先关闭旧版工坊。";
    const string RuntimeUrl = "https://aka.ms/vc14/vc_redist.x64.exe";

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern IntPtr LoadLibraryEx(string name, IntPtr reserved, uint flags);
    [DllImport("kernel32.dll")]
    static extern bool FreeLibrary(IntPtr module);

    internal static bool HasCppRuntime()
    {
        // Restrict the lookup to System32. Never probe the download or working directory.
        IntPtr module = LoadLibraryEx("MSVCP140.dll", IntPtr.Zero, 0x00000800);
        if (module == IntPtr.Zero) return false;
        FreeLibrary(module);
        return true;
    }

    static List<string> Extract(string target)
    {
        if (String.IsNullOrWhiteSpace(target)) throw new ArgumentException("请指定空文件夹。");
        string root = Path.GetFullPath(target).TrimEnd('\\');
        if (root.Length <= 3) throw new IOException("请选择独立的空文件夹。");
        NoLinks(root);
        Directory.CreateDirectory(root);
        if (Directory.EnumerateFileSystemEntries(root).Any()) throw new IOException("目标文件夹必须为空。");
        var files = new List<string>();
        var names = new HashSet<string>(Compare);
        using (Stream stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("payload.zip"))
        using (var zip = new ZipArchive(stream, ZipArchiveMode.Read))
        {
            // Validate the full archive before creating any output files.
            foreach (var entry in zip.Entries)
            {
                string relative = entry.FullName.Replace('/', '\\').TrimEnd('\\');
                ManagedPath(root, relative);
                if (Compare.Equals(relative, Manifest) || !names.Add(relative))
                    throw new InvalidDataException("安装包包含重复路径。");
                if (entry.Name.Length != 0) files.Add(relative);
            }
            if (!files.Contains(MainExe, Compare) || !files.Contains(RemoveExe, Compare))
                throw new InvalidDataException("安装包缺少程序或卸载器。");
            foreach (var entry in zip.Entries)
            {
                string output = ManagedPath(root, entry.FullName.Replace('/', '\\').TrimEnd('\\'));
                if (entry.Name.Length == 0) { Directory.CreateDirectory(output); continue; }
                Directory.CreateDirectory(Path.GetDirectoryName(output));
                using (Stream src = entry.Open())
                using (var dst = new FileStream(output, FileMode.CreateNew, FileAccess.Write))
                {
                    src.CopyTo(dst);
                    if (dst.Length != entry.Length) throw new InvalidDataException("文件未完整解压。");
                }
            }
        }
        return files;
    }

    static void Register()
    {
        using (var key = Registry.CurrentUser.CreateSubKey(RegistryPath))
        {
            key.SetValue("InstallLocation", Root);
            key.SetValue("DisplayName", "帕鲁工坊");
            key.SetValue("DisplayVersion", Version);
            key.SetValue("Publisher", "PalWorkshop");
            key.SetValue("DisplayIcon", Launcher + ",0");
            key.SetValue("UninstallString", "\"" + Path.Combine(Root, RemoveExe) + "\"");
            key.SetValue("NoModify", 1);
            key.SetValue("NoRepair", 1);
        }
    }

    static void Run()
    {
        var previous = Existing();
        using (var key = Registry.CurrentUser.OpenSubKey(RegistryPath))
            if (key != null && !Compare.Equals(key.GetValue("InstallLocation") as string, Root))
                throw new IOException("已存在其他安装位置的卸载记录，未覆盖。");
        string work = Path.Combine(Path.GetDirectoryName(Root), ".PalWorkshop-" + Guid.NewGuid().ToString("N"));
        string stage = Path.Combine(work, "new"), backup = Path.Combine(work, "old");
        var saved = new List<string>();
        var placed = new List<string>();
        bool keep = false;
        try
        {
            var files = Extract(stage);
            File.WriteAllLines(ManagedPath(stage, Manifest), new [] { Marker }.Concat(files), Encoding.UTF8);
            files.Add(Manifest);
            var known = new HashSet<string>(previous, Compare);
            foreach (string file in files)
                if (File.Exists(ManagedPath(Root, file)) && !known.Contains(file))
                    throw new IOException("目标位置有同名个人文件，未覆盖。\n" + file);
            Directory.CreateDirectory(backup);
            Directory.CreateDirectory(Root);
            try
            {
                foreach (string file in previous)
                {
                    if (!File.Exists(ManagedPath(Root, file))) continue;
                    Move(Root, backup, file);
                    saved.Add(file);
                }
                foreach (string file in files)
                {
                    Move(stage, Root, file);
                    placed.Add(file);
                }
                Shortcuts(true);
                Register();
            }
            catch
            {
                keep = true;
                foreach (string file in placed) File.Delete(ManagedPath(Root, file));
                foreach (string file in saved) Move(backup, Root, file);
                keep = false;
                if (previous.Count == 0)
                {
                    RemoveRegistration();
                    Shortcuts(false);
                    TrimFolders(Root, placed);
                }
                throw;
            }
        }
        finally
        {
            if (!keep && Directory.Exists(work))
            {
                try
                {
                    NoLinks(work);
                    if (Compare.Equals(Path.GetDirectoryName(Path.GetFullPath(work)), Path.GetDirectoryName(Root))
                        && Path.GetFileName(work).StartsWith(".PalWorkshop-", StringComparison.Ordinal))
                        Directory.Delete(work, true);
                }
                catch (IOException) { }
                catch (UnauthorizedAccessException) { }
            }
        }
    }
#endif

    static int ShowDialog()
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        using (var form = new Form())
        using (var worker = new BackgroundWorker())
        {
            form.Text = "帕鲁工坊 · " + Action;
            form.Font = new Font("Microsoft YaHei UI", 10);
            form.StartPosition = FormStartPosition.CenterScreen;
            form.FormBorderStyle = FormBorderStyle.FixedDialog;
            form.MaximizeBox = false;
            form.MinimizeBox = false;
            form.ClientSize = new Size(510, 288);
            form.BackColor = Color.FromArgb(255, 246, 250);
            form.ForeColor = Color.FromArgb(79, 48, 67);
            var title = new Label { Text = Action + "帕鲁工坊", Location = new Point(24, 22), AutoSize = true,
                Font = new Font(form.Font.FontFamily, 18, FontStyle.Bold) };
            var version = new Label { Text = "v" + Version, Location = new Point(362, 35), Size = new Size(120, 25), TextAlign = ContentAlignment.TopRight };
            var info = new Label { Text = Details, Location = new Point(28, 78), Size = new Size(456, 50) };
            var path = new TextBox { Text = Root, ReadOnly = true, Location = new Point(30, 135), Width = 450, BackColor = Color.White };
            var progress = new ProgressBar { Location = new Point(30, 181), Size = new Size(450, 6), Style = ProgressBarStyle.Marquee, Visible = false };
            var cancel = new Button { Text = "取消", Location = new Point(240, 214), Size = new Size(105, 42), DialogResult = DialogResult.Cancel };
            var go = new Button { Text = Action, Location = new Point(357, 214), Size = new Size(123, 42), FlatStyle = FlatStyle.Flat,
                BackColor = Color.FromArgb(187, 61, 112), ForeColor = Color.White };
            go.FlatAppearance.BorderSize = 0;
            form.Controls.AddRange(new Control[] { title, version, info, path, progress, cancel, go });
#if !UNINSTALLER
            var runtimeLink = new LinkLabel { Text = "从微软官网下载 Visual C++ x64 运行库",
                Location = new Point(28, 174), Size = new Size(450, 32), Visible = false };
            runtimeLink.LinkClicked += delegate
            {
                try
                {
                    System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(RuntimeUrl)
                        { UseShellExecute = true });
                }
                catch (Win32Exception)
                {
                    MessageBox.Show(form, "请在浏览器中打开微软官方下载地址。\n" + RuntimeUrl);
                }
            };
            form.Controls.Add(runtimeLink);
#endif
            form.CancelButton = cancel;
            form.AcceptButton = go;
            int result = 2;
            bool busy = false;
            form.FormClosing += delegate(object s, FormClosingEventArgs e) { if (busy) e.Cancel = true; };
            worker.DoWork += delegate { Run(); };
            worker.RunWorkerCompleted += delegate(object s, RunWorkerCompletedEventArgs e)
            {
                busy = false;
                go.Enabled = true;
                progress.Visible = false;
                if (e.Error != null)
                {
                    result = 1;
                    cancel.Enabled = true;
                    MessageBox.Show(form, e.Error.Message, Action + "未完成", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                    return;
                }
                result = 0;
                title.Text = Action + "完成";
#if UNINSTALLER
                info.Text = "程序已移除。存档和备份已保留。";
#else
                info.Text = "从开始菜单或桌面打开帕鲁工坊即可使用。";
                if (!HasCppRuntime())
                {
                    info.Text = "未检测到 MSVCP140.dll。读取新版存档前，请安装微软 Visual C++ x64 运行库。";
                    runtimeLink.Visible = true;
                }
#endif
                cancel.Visible = false;
                go.Text = "完成";
            };
            go.Click += delegate
            {
                if (result == 0) { form.Close(); return; }
                busy = true;
                go.Enabled = cancel.Enabled = false;
                progress.Visible = true;
                worker.RunWorkerAsync();
            };
            form.ShowDialog();
            return result;
        }
    }

    [STAThread]
    static int Main(string[] args)
    {
        try
        {
#if !UNINSTALLER
            if (args.Length == 2 && args[0] == "--extract") { Extract(args[1]); return 0; }
#endif
            if (args.Length != 0) return 2;
            bool first;
            using (var mutex = new Mutex(true, @"Local\PalWorkshop.Setup", out first))
            {
                if (!first) return 2;
                return ShowDialog();
            }
        }
        catch (Exception ex)
        {
            if (args.Length == 0) MessageBox.Show(ex.Message, "帕鲁工坊", MessageBoxButtons.OK, MessageBoxIcon.Error);
            else Console.Error.WriteLine(ex.Message);
            return 1;
        }
    }
}
