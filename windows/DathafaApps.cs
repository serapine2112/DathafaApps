using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Text;
using System.Windows.Forms;

[assembly: AssemblyTitle("DathafaApps")]
[assembly: AssemblyDescription("Skrining ayam dan rekap kandang")]
[assembly: AssemblyProduct("DathafaApps")]
[assembly: AssemblyVersion("1.1.0.0")]

internal sealed class DathafaApps : Form
{
    private readonly Process server = new Process();
    private readonly StringBuilder errors = new StringBuilder();
    private readonly Label status = new Label();
    private readonly Button open = new Button();
    private readonly Timer startup = new Timer { Interval = 30000 };
    private readonly bool test;
    private string url;
    private volatile bool closing;
    private int result;
    private static readonly Color Teal = Color.FromArgb(16, 100, 81);

    [STAThread]
    public static int Main(string[] args)
    {
        bool test = Array.IndexOf(args, "--uji") >= 0;
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        using (DathafaApps window = new DathafaApps(test))
        {
            Application.Run(window);
            return window.result;
        }
    }

    private DathafaApps(bool testMode)
    {
        test = testMode;
        Text = "DathafaApps";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        Font = new Font("Segoe UI", 10);
        AutoScaleMode = AutoScaleMode.Dpi;
        AutoScaleDimensions = new SizeF(96, 96);
        ClientSize = new Size(452, 241);
        StartPosition = FormStartPosition.CenterScreen;
        FormBorderStyle = FormBorderStyle.FixedSingle;
        MaximizeBox = false;
        BackColor = Color.FromArgb(245, 248, 246);
        ForeColor = Color.FromArgb(23, 47, 42);
        if (test) { ShowInTaskbar = false; Opacity = 0; }

        Controls.Add(new PictureBox {
            Image = new Icon(Icon, 48, 48).ToBitmap(), SizeMode = PictureBoxSizeMode.Zoom,
            Location = new Point(22, 22), Size = new Size(48, 48)
        });
        Controls.Add(new Label {
            Text = "DathafaApps", AutoSize = true, Font = new Font("Segoe UI", 16, FontStyle.Bold),
            Location = new Point(79, 15), ForeColor = Teal
        });
        Controls.Add(new Label {
            Text = "Skrining ayam dan rekap kandang", AutoSize = true, Location = new Point(82, 47)
        });
        status.SetBounds(22, 85, 410, 24);
        status.Text = "Menyiapkan aplikasi lokal…";
        Controls.Add(status);
        Controls.Add(new Label {
            Text = "Biarkan jendela ini terbuka selama menggunakan aplikasi. Simpan catatan sebelum menutupnya.",
            Location = new Point(22, 116), Size = new Size(405, 46), ForeColor = Color.FromArgb(79, 101, 94)
        });
        open.SetBounds(23, 178, 218, 40);
        open.Text = "Buka di browser";
        open.FlatStyle = FlatStyle.Flat;
        open.FlatAppearance.BorderSize = 0;
        open.BackColor = Teal;
        open.ForeColor = Color.White;
        open.Enabled = false;
        open.Click += delegate { OpenBrowser(); };
        Controls.Add(open);
        var quit = new Button { Text = "Tutup DathafaApps", BackColor = Color.White, FlatStyle = FlatStyle.Flat };
        quit.SetBounds(255, 178, 173, 40);
        quit.FlatAppearance.BorderColor = Color.FromArgb(200, 215, 209);
        quit.Click += delegate { Close(); };
        Controls.Add(quit);

        startup.Tick += delegate { Fail("Aplikasi belum merespons. Periksa isi folder runtime dan app."); };
        Shown += delegate { StartServer(); };
        FormClosing += delegate { StopServer(); };
    }

    private void StartServer()
    {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string runtime = Path.Combine(root, "runtime", "python.exe");
        string app = Path.Combine(root, "app");
        if (!File.Exists(runtime) || !File.Exists(Path.Combine(app, "desktop.py")) ||
            !File.Exists(Path.Combine(app, "model.pt")) ||
            !File.Exists(Path.Combine(app, "models", "qwen", "model.safetensors")))
        {
            Fail("Berkas aplikasi tidak lengkap. Simpan DathafaApps.exe bersama folder app dan runtime, atau pasang ulang.");
            return;
        }
        server.StartInfo = new ProcessStartInfo {
            FileName = runtime, Arguments = "-I -B -X utf8 -u desktop.py",
            WorkingDirectory = app, CreateNoWindow = true, UseShellExecute = false,
            RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8
        };
        server.StartInfo.EnvironmentVariables["PATH"] =
            Path.GetDirectoryName(runtime) + ";" + Environment.SystemDirectory + ";" + Environment.GetFolderPath(Environment.SpecialFolder.Windows);
        server.EnableRaisingEvents = true;
        server.OutputDataReceived += delegate(object sender, DataReceivedEventArgs e) {
            const string prefix = "DATHAFA_PORT=";
            if (e.Data == null || closing || !e.Data.StartsWith(prefix, StringComparison.Ordinal)) return;
            int port;
            if (!Int32.TryParse(e.Data.Substring(prefix.Length), out port) || port < 1 || port > 65535) return;
            Post(delegate {
                startup.Stop();
                url = "http://127.0.0.1:" + port + "/";
                status.Text = "Aktif di " + url;
                open.Enabled = true;
                if (test)
                {
                    Console.WriteLine(url);
                    Console.Out.Flush();
                    System.Threading.ThreadPool.QueueUserWorkItem(delegate {
                        Console.ReadLine();
                        Post(Close);
                    });
                }
                else OpenBrowser();
            });
        };
        server.ErrorDataReceived += delegate(object sender, DataReceivedEventArgs e) {
            if (e.Data == null) return;
            if (test) Console.Error.WriteLine(e.Data);
            lock (errors) if (errors.Length < 8000) errors.AppendLine(e.Data);
        };
        server.Exited += delegate {
            Post(delegate {
                string details;
                lock (errors) details = errors.ToString();
                Fail("Server berhenti. Pastikan Microsoft Visual C++ Redistributable x64 tersedia dan berkas aplikasi lengkap.\n" + details);
            });
        };
        try
        {
            server.Start();
            server.BeginOutputReadLine();
            server.BeginErrorReadLine();
            startup.Start();
        }
        catch (Exception ex) { Fail("Gagal membuka DathafaApps. " + ex.Message); }
    }

    private void Post(Action action)
    {
        if (closing || !IsHandleCreated) return;
        try { BeginInvoke(new Action(delegate { if (!closing) action(); })); }
        catch (InvalidOperationException) { if (!closing) throw; }
    }

    private void OpenBrowser()
    {
        try { Process.Start(new ProcessStartInfo(url) { UseShellExecute = true }); }
        catch { MessageBox.Show(this, "Buka alamat berikut di browser.\n" + url, Text); }
    }

    private void Fail(string reason)
    {
        if (closing) return;
        startup.Stop();
        result = 1;
        if (test) Console.Error.WriteLine(reason);
        else MessageBox.Show(this, reason, Text, MessageBoxButtons.OK, MessageBoxIcon.Error);
        Close();
    }

    private void StopServer()
    {
        closing = true;
        startup.Dispose();
        try
        {
            if (!server.HasExited)
            {
                server.Kill();
                server.WaitForExit(4000);
            }
        }
        catch (InvalidOperationException) { }
        server.Dispose();
    }
}
