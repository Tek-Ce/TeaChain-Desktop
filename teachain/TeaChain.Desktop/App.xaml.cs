using System;
using System.IO;
using System.Windows;
using CefSharp;
using CefSharp.Wpf;

namespace TeaChain.Desktop
{
    /// <summary>
    /// WPF Application entry point.
    /// Initialises the CefSharp (Chromium) browser engine before any window opens.
    /// </summary>
    public partial class App : Application
    {
        protected override void OnStartup(StartupEventArgs e)
        {
            base.OnStartup(e);
            InitialiseCef();
        }

        /// <summary>
        /// Initialise the Chromium Embedded Framework.
        /// Must be called once, before any ChromiumWebBrowser control is created.
        /// </summary>
        private void InitialiseCef()
        {
            // Cache directory — per-user so no admin rights needed
            string cacheDir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "TeaChain", "CefCache");

            var settings = new CefSettings
            {
                CachePath = cacheDir,
                // Disable logging in production
                LogSeverity = LogSeverity.Disable,
                // Disable GPU on older machines (Win7 may have old drivers)
                // Users can remove this if they have capable hardware
                CefCommandLineArgs =
                {
                    // Smooth scrolling
                    { "enable-smooth-scrolling", "1" },
                }
            };

            // Disable the built-in PDF viewer (we generate our own PDFs)
            settings.CefCommandLineArgs.Add("disable-pdf-extension", "1");

            // Initialise — this loads the Chromium subprocess
            if (Cef.IsInitialized != true)
            {
                Cef.Initialize(settings, performDependencyCheck: true, browserProcessHandler: null);
            }
        }

        private void Application_Exit(object sender, ExitEventArgs e)
        {
            // Kill the Python backend process
            BackendProcessManager.Instance.Shutdown();

            // Shut down Chromium
            if (Cef.IsInitialized == true)
            {
                Cef.Shutdown();
            }
        }
    }
}
