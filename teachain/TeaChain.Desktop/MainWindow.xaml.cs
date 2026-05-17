using System;
using System.Diagnostics;
using System.Threading.Tasks;
using System.Windows;
using CefSharp;
using CefSharp.Wpf;

namespace TeaChain.Desktop
{
    /// <summary>
    /// MainWindow — the single window of the TeaChain desktop app.
    /// 
    /// Lifecycle:
    ///   1. Window_Loaded  → start backend → poll health → create CefSharp browser → navigate
    ///   2. Browser shows the React frontend served by the local FastAPI server
    ///   3. Window_Closing → kill backend process
    /// 
    /// Compatible with .NET Framework 4.8 (Windows 7 SP1+).
    /// </summary>
    public partial class MainWindow : Window
    {
        // The URL where the FastAPI backend serves the React frontend.
        private const string FRONTEND_URL = "http://127.0.0.1:8001";
        private const string DEV_FRONTEND_URL = "http://127.0.0.1:3000";

        private ChromiumWebBrowser _browser;
        private bool _isDevMode;

        public MainWindow()
        {
            InitializeComponent();

            _isDevMode = Debugger.IsAttached
                || Environment.GetEnvironmentVariable("TEACHAIN_DEV") == "1";
        }

        // ─────────────────────────────────────────────
        //  Startup
        // ─────────────────────────────────────────────

        private async void Window_Loaded(object sender, RoutedEventArgs e)
        {
            await StartupSequenceAsync();
        }

        private async Task StartupSequenceAsync()
        {
            try
            {
                // Hide error overlay if retrying
                ErrorOverlay.Visibility = Visibility.Collapsed;
                SplashOverlay.Visibility = Visibility.Visible;
                BrowserContainer.Visibility = Visibility.Collapsed;

                // Step 1: Start the Python backend
                UpdateStatus("Starting TeaChain backend...");

                bool backendReady = await BackendProcessManager.Instance.StartAndWaitAsync(
                    status => Dispatcher.Invoke(new Action(() => UpdateStatus(status))));

                if (!backendReady)
                {
                    ShowError("Backend did not start",
                        "The TeaChain backend failed to start within 45 seconds.\n\n" +
                        "Make sure teachain-backend.exe is in the same folder as TeaChain.exe, " +
                        "or that Python is installed and the backend can be started manually.\n\n" +
                        "You can also try running teachain-backend.exe directly from a command " +
                        "prompt to see any error messages.");
                    return;
                }

                // Step 2: Start ngrok SMS tunnel (optional — skipped if not configured)
                await NgrokManager.Instance.StartAsync(
                    status => Dispatcher.Invoke(new Action(() => UpdateStatus(status))));

                // Step 3: Create the CefSharp browser and navigate.
                // BrowserContainer must be Visible before the browser is added so
                // CefSharp can create the underlying Chromium window and fire events.
                // The SplashOverlay sits above it in the Grid z-order and keeps the
                // loading screen visible until FrameLoadEnd fires.
                string url = _isDevMode ? DEV_FRONTEND_URL : FRONTEND_URL;
                UpdateStatus("Connecting to " + url + "...");
                BrowserContainer.Visibility = Visibility.Visible;
                InitialiseBrowser(url);
            }
            catch (Exception ex)
            {
                ShowError("Startup error", ex.Message);
            }
        }

        // ─────────────────────────────────────────────
        //  CefSharp Browser Setup
        // ─────────────────────────────────────────────

        private void InitialiseBrowser(string url)
        {
            if (_browser != null)
            {
                // Remove old browser if retrying
                BrowserContainer.Content = null;
                _browser.Dispose();
            }

            // Pass the URL to the constructor.  CefSharp queues this navigation
            // and fires it as soon as the Chromium subprocess finishes starting,
            // which guarantees FrameLoadEnd is raised once the page responds.
            _browser = new ChromiumWebBrowser(url);

            // Handle page load completion — switch from splash to browser
            _browser.FrameLoadEnd += OnFrameLoadEnd;

            // Handle load errors
            _browser.LoadError += OnLoadError;

            // Handle new window requests — open in default browser
            _browser.LifeSpanHandler = new ExternalLinkHandler();

            // Handle title changes
            _browser.TitleChanged += OnTitleChanged;

            // Add to the window
            BrowserContainer.Content = _browser;
        }

        private void OnFrameLoadEnd(object sender, FrameLoadEndEventArgs e)
        {
            // Only handle the main frame, not iframes
            if (!e.Frame.IsMain) return;

            Dispatcher.Invoke(new Action(() =>
            {
                SplashOverlay.Visibility = Visibility.Collapsed;
                BrowserContainer.Visibility = Visibility.Visible;
            }));
        }

        private void OnLoadError(object sender, LoadErrorEventArgs e)
        {
            // Ignore aborted requests (e.g. navigating away before load completes)
            if (e.ErrorCode == CefErrorCode.Aborted) return;
            if (!e.Frame.IsMain) return;

            Dispatcher.Invoke(new Action(() =>
            {
                ShowError("Page load failed",
                    string.Format("Could not load the application.\nError: {0}\n{1}",
                        e.ErrorCode, e.ErrorText));
            }));
        }

        private void OnTitleChanged(object sender, DependencyPropertyChangedEventArgs e)
        {
            Dispatcher.Invoke(new Action(() =>
            {
                string webTitle = e.NewValue as string;
                Title = string.IsNullOrEmpty(webTitle)
                    ? "TeaChain — Farm Intelligence"
                    : webTitle + " — TeaChain";
            }));
        }

        // ─────────────────────────────────────────────
        //  Shutdown
        // ─────────────────────────────────────────────

        private void Window_Closing(object sender, System.ComponentModel.CancelEventArgs e)
        {
            // Dispose CefSharp browser
            try
            {
                if (_browser != null)
                {
                    _browser.Dispose();
                    _browser = null;
                }
            }
            catch { /* ignore */ }

            // Kill the ngrok tunnel
            NgrokManager.Instance.Shutdown();

            // Kill the backend process
            BackendProcessManager.Instance.Shutdown();
        }

        // ─────────────────────────────────────────────
        //  UI Helpers
        // ─────────────────────────────────────────────

        private void UpdateStatus(string message)
        {
            StatusText.Text = message;
        }

        private void ShowError(string title, string message)
        {
            SplashOverlay.Visibility = Visibility.Collapsed;
            ErrorOverlay.Visibility = Visibility.Visible;
            ErrorTitle.Text = title;
            ErrorMessage.Text = message;
        }

        private async void RetryButton_Click(object sender, RoutedEventArgs e)
        {
            // Shut down any lingering backend, then try again
            BackendProcessManager.Instance.Shutdown();
            await Task.Delay(1000);

            // Create a fresh BackendProcessManager for the retry
            BackendProcessManager.Instance.Reset();
            await StartupSequenceAsync();
        }

        private void ExitButton_Click(object sender, RoutedEventArgs e)
        {
            Close();
        }
    }

    // ─────────────────────────────────────────────
    //  CefSharp: Open external links in default browser
    // ─────────────────────────────────────────────

    /// <summary>
    /// Intercepts new window/tab requests (target="_blank" links, window.open, etc.)
    /// and opens them in the user's default browser instead of a new CefSharp window.
    /// </summary>
    public class ExternalLinkHandler : ILifeSpanHandler
    {
        public bool OnBeforePopup(
            IWebBrowser chromiumWebBrowser,
            IBrowser browser,
            IFrame frame,
            string targetUrl,
            string targetFrameName,
            WindowOpenDisposition targetDisposition,
            bool userGesture,
            IPopupFeatures popupFeatures,
            IWindowInfo windowInfo,
            IBrowserSettings browserSettings,
            ref bool noJavascriptAccess,
            out IWebBrowser newBrowser)
        {
            newBrowser = null;

            // Open in default browser
            if (!string.IsNullOrEmpty(targetUrl))
            {
                try
                {
                    Process.Start(new ProcessStartInfo(targetUrl) { UseShellExecute = true });
                }
                catch { /* ignore */ }
            }

            // Return true to cancel the popup in CefSharp
            return true;
        }

        public void OnAfterCreated(IWebBrowser chromiumWebBrowser, IBrowser browser) { }
        public bool DoClose(IWebBrowser chromiumWebBrowser, IBrowser browser) { return false; }
        public void OnBeforeClose(IWebBrowser chromiumWebBrowser, IBrowser browser) { }
    }
}
