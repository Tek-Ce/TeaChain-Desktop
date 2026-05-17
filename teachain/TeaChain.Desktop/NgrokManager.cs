using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Threading.Tasks;
using Newtonsoft.Json.Linq;

namespace TeaChain.Desktop
{
    /// <summary>
    /// Manages the ngrok tunnel that exposes the local backend to the internet
    /// so Africa's Talking can deliver SMS webhooks to it.
    ///
    /// Configuration is read from ngrok_config.json next to TeaChain.exe:
    ///   { "authtoken": "...", "domain": "your-app.ngrok-free.app" }
    ///
    /// If the file does not exist or authtoken is blank, ngrok is skipped silently.
    /// The SMS features still work — the farmer just won't receive auto-SMS.
    ///
    /// ngrok.exe must also be in the same folder as TeaChain.exe.
    /// Download from https://ngrok.com/download
    /// </summary>
    public sealed class NgrokManager
    {
        private static readonly Lazy<NgrokManager> _lazy =
            new Lazy<NgrokManager>(() => new NgrokManager());

        public static NgrokManager Instance { get { return _lazy.Value; } }

        private Process _ngrokProcess;

        /// <summary>The public https URL ngrok assigned, e.g. https://abc123.ngrok-free.app</summary>
        public string PublicUrl { get; private set; }

        /// <summary>The full Africa's Talking webhook URL to paste in the AT dashboard.</summary>
        public string WebhookUrl
        {
            get
            {
                return string.IsNullOrEmpty(PublicUrl)
                    ? null
                    : PublicUrl.TrimEnd('/') + "/api/v1/sms/webhook";
            }
        }

        private NgrokManager() { }

        // ─────────────────────────────────────────────
        //  Public API
        // ─────────────────────────────────────────────

        /// <summary>
        /// Reads ngrok_config.json, starts ngrok, and waits up to 10 s for the tunnel URL.
        /// Returns the public URL, or null if ngrok is not configured / not found.
        /// Safe to call even when ngrok is not set up — it silently returns null.
        /// </summary>
        public async Task<string> StartAsync(Action<string> onStatus = null)
        {
            NgrokConfig config = ReadConfig();
            if (config == null)
            {
                ReportStatus(onStatus, "ngrok not configured — SMS webhook skipped.");
                return null;
            }

            string ngrokExe = Path.Combine(
                AppDomain.CurrentDomain.BaseDirectory, "ngrok.exe");

            if (!File.Exists(ngrokExe))
            {
                ReportStatus(onStatus, "ngrok.exe not found — SMS webhook skipped.");
                return null;
            }

            ReportStatus(onStatus, "Starting SMS tunnel (ngrok)...");

            // Build the ngrok command
            // ngrok v3: ngrok http 8001 --authtoken=xxx [--domain=xxx]
            string args = string.Format(
                "http 8001 --authtoken={0} --log=stdout --log-level=info",
                config.AuthToken);

            if (!string.IsNullOrWhiteSpace(config.Domain))
            {
                args += " --domain=" + config.Domain;
            }

            var startInfo = new ProcessStartInfo
            {
                FileName = ngrokExe,
                Arguments = args,
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
            };

            try
            {
                _ngrokProcess = Process.Start(startInfo);
            }
            catch (Exception ex)
            {
                Debug.WriteLine("[ngrok] Failed to start: " + ex.Message);
                return null;
            }

            if (_ngrokProcess == null || _ngrokProcess.HasExited)
            {
                Debug.WriteLine("[ngrok] Process exited immediately.");
                return null;
            }

            // Capture output for debugging
            _ngrokProcess.OutputDataReceived += (s, e) =>
                Debug.WriteLine("[ngrok] " + (e.Data ?? ""));
            _ngrokProcess.ErrorDataReceived += (s, e) =>
                Debug.WriteLine("[ngrok:err] " + (e.Data ?? ""));
            _ngrokProcess.BeginOutputReadLine();
            _ngrokProcess.BeginErrorReadLine();

            // Poll ngrok's local management API for the tunnel URL (up to 10 s)
            for (int i = 0; i < 20; i++)
            {
                await Task.Delay(500);

                if (_ngrokProcess.HasExited)
                {
                    Debug.WriteLine("[ngrok] Process exited while waiting for tunnel.");
                    return null;
                }

                string url = QueryTunnelUrl();
                if (url != null)
                {
                    PublicUrl = url;
                    ReportStatus(onStatus, "SMS tunnel active: " + url);
                    Debug.WriteLine("[ngrok] Tunnel URL: " + url);
                    return url;
                }
            }

            Debug.WriteLine("[ngrok] Timed out waiting for tunnel URL.");
            return null;
        }

        /// <summary>Kills the ngrok process. Safe to call multiple times.</summary>
        public void Shutdown()
        {
            if (_ngrokProcess == null) return;
            try
            {
                if (!_ngrokProcess.HasExited)
                    _ngrokProcess.Kill();
            }
            catch (Exception ex)
            {
                Debug.WriteLine("[ngrok] Shutdown error: " + ex.Message);
            }
            finally
            {
                _ngrokProcess.Dispose();
                _ngrokProcess = null;
            }
        }

        // ─────────────────────────────────────────────
        //  Private helpers
        // ─────────────────────────────────────────────

        /// <summary>Reads ngrok's local management API to get the tunnel's public URL.</summary>
        private static string QueryTunnelUrl()
        {
            try
            {
                using (var client = new WebClient())
                {
                    string json = client.DownloadString("http://127.0.0.1:4040/api/tunnels");
                    var obj = JObject.Parse(json);
                    var tunnels = obj["tunnels"] as JArray;
                    if (tunnels == null || tunnels.Count == 0) return null;

                    // Prefer the https tunnel
                    foreach (var tunnel in tunnels)
                    {
                        if (tunnel.Value<string>("proto") == "https")
                            return tunnel.Value<string>("public_url");
                    }

                    return tunnels[0].Value<string>("public_url");
                }
            }
            catch
            {
                return null; // ngrok not ready yet
            }
        }

        /// <summary>
        /// Reads ngrok_config.json from the same directory as TeaChain.exe.
        /// Returns null if the file does not exist or has no authtoken.
        /// </summary>
        private static NgrokConfig ReadConfig()
        {
            string path = Path.Combine(
                AppDomain.CurrentDomain.BaseDirectory, "ngrok_config.json");

            if (!File.Exists(path)) return null;

            try
            {
                string json = File.ReadAllText(path);
                var obj = JObject.Parse(json);
                string token = obj.Value<string>("authtoken");
                if (string.IsNullOrWhiteSpace(token)) return null;

                return new NgrokConfig
                {
                    AuthToken = token.Trim(),
                    Domain = (obj.Value<string>("domain") ?? "").Trim(),
                };
            }
            catch (Exception ex)
            {
                Debug.WriteLine("[ngrok] Config parse error: " + ex.Message);
                return null;
            }
        }

        private static void ReportStatus(Action<string> onStatus, string message)
        {
            if (onStatus != null) onStatus(message);
        }

        private class NgrokConfig
        {
            public string AuthToken { get; set; }
            public string Domain    { get; set; }
        }
    }
}
