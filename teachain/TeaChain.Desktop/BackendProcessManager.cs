using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Net;
using System.Threading;
using System.Threading.Tasks;
using Newtonsoft.Json.Linq;

namespace TeaChain.Desktop
{
    /// <summary>
    /// Manages the lifecycle of the Python FastAPI backend process.
    /// 
    /// Responsibilities:
    ///   1. Locate the backend executable (PyInstaller bundle or dev python)
    ///   2. Start it as a child process on 127.0.0.1:8001
    ///   3. Poll the /api/v1/health endpoint until the server is ready
    ///   4. Kill the process cleanly on application shutdown
    /// 
    /// Compatible with .NET Framework 4.8 (Windows 7 SP1+).
    /// </summary>
    public sealed class BackendProcessManager
    {
        // ---------- Singleton ----------
        private static readonly Lazy<BackendProcessManager> _lazy =
            new Lazy<BackendProcessManager>(() => new BackendProcessManager());

        public static BackendProcessManager Instance { get { return _lazy.Value; } }

        // ---------- Constants ----------
        private const string BACKEND_EXE_NAME = "teachain-backend.exe";
        private const string HEALTH_URL = "http://127.0.0.1:8001/api/v1/health";
        private const int HEALTH_POLL_INTERVAL_MS = 500;
        private const int HEALTH_TIMEOUT_MS = 45000; // 45 seconds max wait

        // ---------- State ----------
        private Process _backendProcess;
        private volatile bool _isShutdown;

        private BackendProcessManager() { }

        // ---------- Public API ----------

        /// <summary>
        /// Returns true if the backend is running (has a live process).
        /// </summary>
        public bool IsRunning
        {
            get
            {
                return _backendProcess != null && !_backendProcess.HasExited;
            }
        }

        /// <summary>
        /// Starts the backend process and waits for it to become healthy.
        /// Returns true if the backend is ready, false if it timed out.
        /// </summary>
        /// <param name="onStatus">Optional callback for status updates (runs on background thread).</param>
        public async Task<bool> StartAndWaitAsync(Action<string> onStatus = null)
        {
            if (_isShutdown) return false;

            // 1. Check if backend is already running (e.g. dev server)
            ReportStatus(onStatus, "Checking for existing backend...");
            if (IsHealthy())
            {
                ReportStatus(onStatus, "Backend already running.");
                return true;
            }

            // 2. Locate the backend executable
            string exePath = FindBackendExe();
            ReportStatus(onStatus, "Starting backend: " + Path.GetFileName(exePath));

            // 3. Start the process
            var startInfo = new ProcessStartInfo
            {
                FileName = exePath,
                WorkingDirectory = Path.GetDirectoryName(exePath) ?? AppDomain.CurrentDomain.BaseDirectory,
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
            };

            // Set desktop mode environment variable
            startInfo.EnvironmentVariables["TEACHAIN_DESKTOP"] = "1";

            _backendProcess = Process.Start(startInfo);
            if (_backendProcess == null || _backendProcess.HasExited)
            {
                throw new InvalidOperationException(
                    "Failed to start backend process: " + exePath);
            }

            // Capture output for debugging (async, fire-and-forget)
            _backendProcess.OutputDataReceived += (s, e) =>
                Debug.WriteLine("[backend] " + (e.Data ?? ""));
            _backendProcess.ErrorDataReceived += (s, e) =>
                Debug.WriteLine("[backend:err] " + (e.Data ?? ""));
            _backendProcess.BeginOutputReadLine();
            _backendProcess.BeginErrorReadLine();

            // 4. Poll health endpoint
            ReportStatus(onStatus, "Waiting for backend to initialise...");
            var sw = Stopwatch.StartNew();

            while (sw.ElapsedMilliseconds < HEALTH_TIMEOUT_MS)
            {
                if (_isShutdown) return false;

                if (_backendProcess.HasExited)
                {
                    throw new InvalidOperationException(
                        string.Format("Backend process exited unexpectedly with code {0}.",
                            _backendProcess.ExitCode));
                }

                if (IsHealthy())
                {
                    ReportStatus(onStatus, "Backend is ready.");
                    return true;
                }

                await Task.Delay(HEALTH_POLL_INTERVAL_MS);
            }

            // Timeout — kill the process
            ReportStatus(onStatus, "Backend did not start in time. Shutting down.");
            Shutdown();
            return false;
        }

        /// <summary>
        /// Kills the backend process if it's still running.
        /// Safe to call multiple times.
        /// </summary>
        public void Shutdown()
        {
            _isShutdown = true;
            KillBackendProcess();
        }

        /// <summary>
        /// Resets the shutdown flag so the manager can be used again (e.g. retry).
        /// Call Shutdown() first to kill any existing process.
        /// </summary>
        public void Reset()
        {
            _isShutdown = false;
        }

        private void KillBackendProcess()
        {
            if (_backendProcess == null) return;

            try
            {
                if (!_backendProcess.HasExited)
                {
                    KillProcessTree(_backendProcess.Id);
                    _backendProcess.WaitForExit(5000);
                }
            }
            catch (Exception ex)
            {
                Debug.WriteLine("Error shutting down backend: " + ex.Message);
            }
            finally
            {
                _backendProcess.Dispose();
                _backendProcess = null;
            }
        }

        // ---------- Private helpers ----------

        /// <summary>
        /// Checks if the backend health endpoint returns {"status":"ok"}.
        /// Uses WebClient (available on .NET Framework 4.8, no HttpClient needed).
        /// </summary>
        private bool IsHealthy()
        {
            try
            {
                using (var client = new WebClient())
                {
                    string json = client.DownloadString(HEALTH_URL);
                    var obj = JObject.Parse(json);
                    var status = obj.Value<string>("status");
                    return status == "ok";
                }
            }
            catch
            {
                return false;
            }
        }

        /// <summary>
        /// Kills a process and all its children using taskkill /T /F /PID.
        /// This is the .NET Framework way to kill a process tree.
        /// </summary>
        private static void KillProcessTree(int pid)
        {
            try
            {
                var killProcess = new Process
                {
                    StartInfo = new ProcessStartInfo
                    {
                        FileName = "taskkill",
                        Arguments = string.Format("/T /F /PID {0}", pid),
                        UseShellExecute = false,
                        CreateNoWindow = true
                    }
                };
                killProcess.Start();
                killProcess.WaitForExit(3000);
            }
            catch (Exception ex)
            {
                Debug.WriteLine("taskkill failed: " + ex.Message);
            }
        }

        /// <summary>
        /// Reports a status message via the callback, if provided.
        /// </summary>
        private static void ReportStatus(Action<string> onStatus, string message)
        {
            if (onStatus != null)
            {
                onStatus(message);
            }
        }

        /// <summary>
        /// Searches for the backend executable in several locations:
        ///   1. Same directory as the WPF .exe (deployed)
        ///   2. resources\ subdirectory
        ///   3. ..\dist\ (development — PyInstaller output)
        ///   4. PATH (fallback)
        /// </summary>
        private static string FindBackendExe()
        {
            string baseDir = AppDomain.CurrentDomain.BaseDirectory;
            string[] searchPaths = new string[]
            {
                Path.Combine(baseDir, BACKEND_EXE_NAME),
                Path.Combine(baseDir, "resources", BACKEND_EXE_NAME),
                Path.Combine(baseDir, "..", "dist", BACKEND_EXE_NAME),
                Path.Combine(baseDir, "..", "..", "..", "..", "dist", BACKEND_EXE_NAME),
            };

            foreach (var path in searchPaths)
            {
                var resolved = Path.GetFullPath(path);
                if (File.Exists(resolved))
                    return resolved;
            }

            // Fallback: check if it's on PATH
            string pathEnv = Environment.GetEnvironmentVariable("PATH") ?? "";
            string[] pathDirs = pathEnv.Split(';');
            foreach (var dir in pathDirs)
            {
                string candidate = Path.Combine(dir.Trim(), BACKEND_EXE_NAME);
                if (File.Exists(candidate))
                    return candidate;
            }

            string searched = string.Join("\n",
                searchPaths.Select(p => Path.GetFullPath(p)).ToArray());
            throw new FileNotFoundException(
                "Cannot find " + BACKEND_EXE_NAME + ". Searched:\n" + searched);
        }
    }
}
