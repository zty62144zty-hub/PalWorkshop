using System;
using System.IO;
using System.Diagnostics;
using System.Drawing;
using System.Reflection;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Runtime.InteropServices;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: AssemblyTitle("帕鲁工坊")]
[assembly: AssemblyVersion("0.9.0.2")]
[assembly: AssemblyInformationalVersion("0.9.0-rc.2")]

sealed class Workshop : Form {
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
    readonly WebView2 view = new WebView2();
    readonly SemaphoreSlim gate = new SemaphoreSlim(1,1);
    readonly string home = AppDomain.CurrentDomain.BaseDirectory;
    readonly string data = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"PalWorkshop");
    Process worker;
    bool busy, testing;

    [STAThread] static int Main(string[] args) {
        SetProcessDPIAware();
        using (var single = new Mutex(false, "Local\\PalWorkshop.Desktop.Steam")) {
            try { if (!single.WaitOne(0)) { MessageBox.Show("帕鲁工坊已经打开。"); return 2; } }
            catch(AbandonedMutexException) {}
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            var app = new Workshop();
            app.testing = args.Length == 1 && args[0]=="--self-test";
            Application.Run(app);
            return Environment.ExitCode;
        }
    }
    Workshop() {
        Text = "帕鲁工坊  ·  Windows Steam  /  0.9.0 RC2";
        BackColor = Color.FromArgb(255,230,241);
        StartPosition = FormStartPosition.CenterScreen;
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        var screen = Screen.PrimaryScreen.WorkingArea;
        MinimumSize = new Size(990,640);
        Size = new Size(Math.Min(screen.Width,1480),Math.Min(screen.Height,980));
        if(screen.Width<=1480 || screen.Height<=900) WindowState=FormWindowState.Maximized;
        view.Dock = DockStyle.Fill;
        Controls.Add(view);
        Shown += Start;
        FormClosing += delegate(object sender,FormClosingEventArgs e) {
            if (busy && !testing) {e.Cancel=true; return;}
        };
        FormClosed += delegate { StopWorker(); };
    }
    void StopWorker() {
        if(worker!=null) {
            try { worker.StandardInput.Close(); } catch {}
            worker.Dispose();
            worker=null;
        }
    }
    string Exchange(string msg) {
        if(worker==null || worker.HasExited) {
            StopWorker();
            var info = new ProcessStartInfo(Path.Combine(home,"runtime","python.exe"), "-I -B -m palworkshop");
            info.WorkingDirectory=home;
            info.CreateNoWindow=true;
            info.UseShellExecute=false;
            info.RedirectStandardInput=true;
            info.RedirectStandardOutput=true;
            worker=Process.Start(info);
        }
        byte[] request=System.Text.Encoding.UTF8.GetBytes(msg+"\n");
        worker.StandardInput.BaseStream.Write(request,0,request.Length);
        worker.StandardInput.BaseStream.Flush();
        string output=worker.StandardOutput.ReadLine();
        if (output==null) throw new IOException();
        return output;
    }
    async void Received(object sender,CoreWebView2WebMessageReceivedEventArgs e) {
        if (e.Source!=view.Source.AbsoluteUri) return;
        string message=e.WebMessageAsJson;
        if(message.Length>4000000) return;
        await gate.WaitAsync();
        try {
            if(IsDisposed) return;
            busy=true;
            if(message=="\"openRuntime\"") {
                Process.Start(new ProcessStartInfo("https://aka.ms/vc14/vc_redist.x64.exe") { UseShellExecute=true });
                return;
            }
            if(message=="\"openBackups\"" || message=="\"openRescue\"") {
                var path=Path.Combine(data,message=="\"openRescue\"" ? "Rescue" : "Backups");
                Directory.CreateDirectory(path);
                Process.Start(new ProcessStartInfo("explorer.exe","\""+path+"\"") { UseShellExecute=false });
                return;
            }
            var output=await Task.Run(()=>Exchange(message));
            if(!IsDisposed) view.CoreWebView2.PostWebMessageAsJson(output);
        } catch {
            StopWorker();
            if(!IsDisposed) view.CoreWebView2.PostWebMessageAsJson("{\"fatal\":true}");
        } finally {busy=false; gate.Release();}
    }
    async void Start(object sender,EventArgs args) {
        try {
            if(testing) {
                Environment.ExitCode=3;
                var timeout=new System.Windows.Forms.Timer{Interval=30000};
                timeout.Tick += delegate { timeout.Stop(); Close(); };
                timeout.Start();
            }
            var env=await CoreWebView2Environment.CreateAsync(null,Path.Combine(data,"WebView"));
            await view.EnsureCoreWebView2Async(env);
            var core=view.CoreWebView2;
            core.Settings.AreDevToolsEnabled=false;
            core.Settings.AreDefaultContextMenusEnabled=false;
            core.Settings.IsStatusBarEnabled=false;
            core.Settings.AreBrowserAcceleratorKeysEnabled=false;
            core.Settings.IsZoomControlEnabled=false;
            core.Settings.IsSwipeNavigationEnabled=false;
            core.Settings.AreHostObjectsAllowed=false;
            core.NewWindowRequested += (s,e)=>{e.Handled=true;};
            core.DownloadStarting += (s,e)=>{e.Cancel=true;};
            core.PermissionRequested += (s,e)=>{e.State=CoreWebView2PermissionState.Deny;};
            var page=new Uri(Path.Combine(home,"web","index.html"));
            core.NavigationStarting += (s,e)=>{e.Cancel=e.Uri!=page.AbsoluteUri;};
            core.WebMessageReceived += Received;
            if(testing) core.NavigationCompleted += async (s,e)=>{
                for(int i=0;i<100 && !IsDisposed;i++) {
                    await Task.Delay(150);
                    if (!IsDisposed && await core.ExecuteScriptAsync("document.documentElement.dataset.ready==='yes'")=="true") {
                        Environment.ExitCode=0; Close(); return;
                    }
                }
                Close();
            };
            Action scale=()=>{if(ClientSize.Width>0) view.ZoomFactor=Math.Max(0.6,Math.Min(DeviceDpi/96.0,Math.Min(ClientSize.Width/1120.0,ClientSize.Height/690.0)));};
            Resize += delegate { if(WindowState!=FormWindowState.Minimized) scale(); };
            scale();
            view.Source=page;
        } catch(Exception ex) {
            Environment.ExitCode=1;
            if(!testing) MessageBox.Show("无法启动界面。请检查 Microsoft Edge WebView2 运行时和安装文件是否完整。\n"+ex.Message,Text);
            Close();
        }
    }
}
