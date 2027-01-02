// Optional Windows x64 host. All project reads and queue queries belong to Python.
using System;
using System.Drawing;
using System.IO;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

sealed class Desktop : Form
{
    readonly WebView2 view = new WebView2();
    readonly string target, root;
    readonly bool check;
    int status = 1;

    [STAThread]
    static int Main(string[] args)
    {
        string url = Console.ReadLine();
        if (url == null || !Regex.IsMatch(url, @"^http://127\.0\.0\.1:\d{1,5}/[A-Za-z0-9_-]{32}/#(home|jobs)$"))
            return 2;
        Application.EnableVisualStyles();
        using (var form = new Desktop(url, args.Length == 1 && args[0] == "--check"))
        {
            Application.Run(form);
            return form.status;
        }
    }

    Desktop(string url, bool test)
    {
        target = url;
        root = url.Split('#')[0];
        check = test;
        Text = "Thermoelectric Workbench · Desktop V3";
        StartPosition = FormStartPosition.CenterScreen;
        MinimumSize = new Size(760, 550);
        ClientSize = new Size(1280, 820);
        if (check) { ShowInTaskbar = false; Opacity = 0; }
        view.Dock = DockStyle.Fill;
        view.AllowExternalDrop = false;
        Controls.Add(view);
        Shown += Start;
    }

    async void Start(object sender, EventArgs e)
    {
        try
        {
            string folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                         "TEWorkbench", "V3", "WebView");
            var env = await CoreWebView2Environment.CreateAsync(null, folder);
            var ctl = env.CreateCoreWebView2ControllerOptions();
            ctl.IsInPrivateModeEnabled = true;
            await view.EnsureCoreWebView2Async(env, ctl);
            var web = view.CoreWebView2;
            web.Settings.AreHostObjectsAllowed = false;
            web.Settings.IsWebMessageEnabled = false;
            web.Settings.IsPasswordAutosaveEnabled = false;
            web.Settings.IsGeneralAutofillEnabled = false;
            web.Settings.AreDefaultContextMenusEnabled = false;
            web.NewWindowRequested += (s, a) => a.Handled = true;
            web.PermissionRequested += (s, a) => a.State = CoreWebView2PermissionState.Deny;
            web.NavigationStarting += (s, a) => a.Cancel = a.Uri.Split('#')[0] != root;
            web.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All);
            web.WebResourceRequested += (s, a) => {
                string uri = a.Request.Uri.Split('#')[0];
                if (uri == root && a.Request.Method == "GET") return;
                if ((uri == root + "jobs" || uri == root + "cache") && a.Request.Method == "POST") return;
                if (uri.StartsWith("blob:" + new Uri(root).GetLeftPart(UriPartial.Authority) + "/")) return;
                a.Response = env.CreateWebResourceResponse(Stream.Null, 403, "Forbidden", "");
            };
            web.DownloadStarting += Save;
            web.NavigationCompleted += async (s, a) => {
                status = a.IsSuccess ? 0 : 3;
                if (!check) return;
                try
                {
                    status = 4;
                    await web.ExecuteScriptAsync("document.querySelector('[data-act=queueRefresh]').click()");
                    for (int i = 0; i < 40; i++)
                    {
                        await System.Threading.Tasks.Task.Delay(100);
                        if (await web.ExecuteScriptAsync("!!DB.desktop && document.querySelector('#queue-table').textContent.includes('fixture')") == "true")
                        {
                            status = 0;
                            break;
                        }
                    }
                }
                catch { status = 5; }
                Close();
            };
            web.Navigate(target);
        }
        catch
        {
            if (!check) MessageBox.Show(this, "Check WebView2 or restart with --browser.", Text);
            Close();
        }
    }

    void Save(object sender, CoreWebView2DownloadStartingEventArgs e)
    {
        e.Cancel = true;
        e.Handled = true;
        if (check || !e.DownloadOperation.Uri.StartsWith("blob:" + new Uri(root).GetLeftPart(UriPartial.Authority) + "/"))
            return;
        var deferral = e.GetDeferral();
        BeginInvoke(new Action(delegate
        {
            try
            {
                using (var dialog = new SaveFileDialog { FileName = Path.GetFileName(e.ResultFilePath) })
                {
                    if (dialog.ShowDialog(this) != DialogResult.OK) return;
                    if (File.Exists(dialog.FileName) || Path.GetExtension(dialog.FileName) != Path.GetExtension(e.ResultFilePath))
                    {
                        MessageBox.Show(this, "Choose a new file with the original extension.", Text);
                        return;
                    }
                    e.ResultFilePath = dialog.FileName;
                    e.Cancel = false;
                }
            }
            finally { deferral.Complete(); }
        }));
    }
}
