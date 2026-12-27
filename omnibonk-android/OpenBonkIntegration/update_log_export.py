#!/usr/bin/env python3
"""Install or upgrade app-private game diagnostics and the launcher Help export."""
from pathlib import Path
import argparse, shutil, time

REL = "Assets/AndroidSplitLauncher/SplitDataLauncher.java"
CHECKPOINT_REL = "Assets/Scripts/Assembly-CSharp/OmniBonkGameLogCheckpoint.cs"
CHANGES = [
    (
        "    private static final int EXPORT_CURRENT_PROFILE = 466;",
        """    private static final int EXPORT_CURRENT_PROFILE = 466;
    private static final int EXPORT_GAME_LOG = 467;
    private boolean gameLogExportBusy;"""
    ),
    (
        '        String startupReport = launcherPrefs.getString(LAUNCH_REPORT, "");',
        '''        Button exportLog = new Button(this);
        exportLog.setText(es ? "Exportar registro" : "Export game log");
        styleButton(exportLog, false);
        exportLog.setOnClickListener(v -> chooseGameLogDestination());
        addActionRow(helpCard, es ? "Diagnóstico de juego" : "Game diagnostics",
            es ? "Guardá los registros recientes de esta app después de reproducir el problema." :
                "Save this app's recent game logs after reproducing the issue.", exportLog);
        String startupReport = launcherPrefs.getString(LAUNCH_REPORT, "");'''
    ),
    (
        "        super.onActivityResult(request, result, data);",
        """        super.onActivityResult(request, result, data);
        if (request == EXPORT_GAME_LOG) {
            if (result == RESULT_OK && data != null && data.getData() != null)
                exportGameLog(data.getData());
            return;
        }"""
    ),
    (
        "    private void showStartupReport(String report) {",
        '''    // This only runs when a person taps Help > Export game log. No Unity
    // callbacks, background collection, permissions, or log clearing.
    private void chooseGameLogDestination() {
        if (gameLogExportBusy) return;
        try {
            Intent pick = new Intent(Intent.ACTION_CREATE_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE).setType("text/plain");
            String stamp = new java.text.SimpleDateFormat("yyyyMMdd-HHmmss", Locale.ROOT).format(new java.util.Date());
            pick.putExtra(Intent.EXTRA_TITLE, "OpenBonk-game-log-" + stamp + ".txt");
            startActivityForResult(pick, EXPORT_GAME_LOG);
        } catch (Exception e) {
            android.widget.Toast.makeText(this, es ? "No se pudo abrir el selector." : "Could not open the file picker.",
                android.widget.Toast.LENGTH_LONG).show();
        }
    }

    private void exportGameLog(android.net.Uri destination) {
        if (gameLogExportBusy) return;
        gameLogExportBusy = true;
        final boolean spanish = es;
        final String header = "OpenBonk game diagnostics\\nVersion: " + installedVersion()
            + "\\nExported: " + java.time.Instant.now()
            + "\\nReview before sharing; logs may contain player names or network addresses.\\n\\n";
        android.widget.Toast.makeText(this, es ? "Exportando registro…" : "Exporting game log…",
            android.widget.Toast.LENGTH_SHORT).show();
        new Thread(() -> {
            String resultText;
            try {
                byte[] log = OmniBonkLogExport.capture(getCacheDir(), android.os.Process.myUid());
                try (OutputStream out = getContentResolver().openOutputStream(destination, "wt")) {
                    if (out == null) throw new IOException("Unable to open destination.");
                    out.write(header.getBytes(StandardCharsets.UTF_8));
                    out.write(log);
                    out.flush();
                }
                resultText = spanish ? "Registro guardado. Revisalo antes de compartir." :
                    "Game log saved. Review it before sharing.";
            } catch (Exception error) {
                resultText = spanish ? "No se pudo exportar. Reproducí el problema y probá de nuevo." :
                    "No game log exported. Reproduce the problem and try again, or use ADB.";
            }
            final String result = resultText;
            runOnUiThread(() -> {
                gameLogExportBusy = false;
                if (!isFinishing() && !isDestroyed())
                    android.widget.Toast.makeText(this, result, android.widget.Toast.LENGTH_LONG).show();
            });
        }, "openbonk-game-log-export").start();
    }

    private void showStartupReport(String report) {'''
    ),
]
HELPER = '''
// Pure Java: only the launcher invokes this after the user chooses a file.
final class OmniBonkLogExport {
    private static final int MAX_BYTES = 2 * 1024 * 1024;
    private static final int MAX_LINES = 12000;

    static byte[] capture(File cacheDir, int uid) throws IOException, InterruptedException {
        return capture(cacheDir, uid, "/system/bin/logcat");
    }

    // Test seam. No shell is invoked; Android owns the log ring buffer.
    static byte[] capture(File cacheDir, int uid, String executable) throws IOException, InterruptedException {
        if (uid < 0) throw new IOException("Invalid application UID");
        File staged = File.createTempFile("openbonk-game-log-", ".tmp", cacheDir);
        Process process = null;
        try {
            // The game process and launcher share the same application UID.
            // Filter by that UID and game-related tags, never all device apps.
            process = new ProcessBuilder(executable, "-d", "-v", "threadtime",
                "-t", Integer.toString(MAX_LINES), "--uid=" + uid,
                "Unity:V", "AndroidRuntime:E", "libc:F", "DEBUG:F", "*:S")
                .redirectErrorStream(true).redirectOutput(staged).start();
            if (!process.waitFor(10, java.util.concurrent.TimeUnit.SECONDS))
                throw new IOException("Log snapshot timed out");
            if (process.exitValue() != 0) throw new IOException("Log snapshot unavailable");
            byte[] recent;
            try (java.io.RandomAccessFile input = new java.io.RandomAccessFile(staged, "r")) {
                long start = Math.max(0, input.length() - MAX_BYTES);
                input.seek(start);
                if (start > 0) {
                    // Start at a full log line; do not split UTF-8 characters.
                    int value;
                    while ((value = input.read()) != -1 && value != '\\n') { }
                }
                recent = new byte[(int)(input.length() - input.getFilePointer())];
                input.readFully(recent);
            }
            String text = new String(recent, StandardCharsets.UTF_8);
            // Logcat may only emit buffer separator lines if game logs expired.
            if (!java.util.regex.Pattern.compile("(?m)^.{0,100} [VDIWEF] (Unity|AndroidRuntime|libc|DEBUG) *:").matcher(text).find())
                throw new IOException("No recent game log entries");
            return recent;
        } finally {
            if (process != null && process.isAlive()) process.destroyForcibly();
            staged.delete();
        }
    }
}
'''

# Preserve exact v1 blocks above so existing private workspaces upgrade atomically.
# v2 writes a useful report even if the vendor's logcat implementation is unavailable.
V2_METHOD = CHANGES[-1][1].replace(
    "// This only runs when a person taps Help > Export game log. No Unity\n    // callbacks, background collection, permissions, or log clearing.",
    "// Export itself is on-demand; a bounded Unity checkpoint is written only\n    // at session start, backgrounding and normal quit. No log permissions or clearing."
).replace(
    'resultText = spanish ? "Registro guardado. Revisalo antes de compartir." :\n                    "Game log saved. Review it before sharing.";',
    '''resultText = report.hasGameEntries
                    ? (spanish ? "Registro guardado. Revisalo antes de compartir." : "Game log saved. Review it before sharing.")
                    : (spanish ? "Informe guardado, sin registros del juego." : "Diagnostic report saved; no gameplay entries were available.");'''
).replace(
    '''byte[] log = OmniBonkLogExport.capture(getCacheDir(), android.os.Process.myUid());
                try (OutputStream out = getContentResolver().openOutputStream(destination, "wt")) {''',
    '''OmniBonkLogExport.Report report = OmniBonkLogExport.capture(getCacheDir(),
                    getFilesDir(), getExternalFilesDir(null), android.os.Process.myUid(),
                    android.os.Build.VERSION.SDK_INT, "/system/bin/logcat");
                // ACTION_CREATE_DOCUMENT creates a new file. Try the ordinary write
                // mode too, for document providers that reject the "wt" mode.
                OutputStream stream;
                try { stream = getContentResolver().openOutputStream(destination, "wt"); }
                catch (java.io.FileNotFoundException | IllegalArgumentException unsupported) {
                    stream = getContentResolver().openOutputStream(destination, "w");
                }
                try (OutputStream out = stream) {'''
).replace('out.write(log);', 'out.write(report.bytes);').replace(
    '''resultText = spanish ? "No se pudo exportar. Reproducí el problema y probá de nuevo." :
                    "No game log exported. Reproduce the problem and try again, or use ADB.";''',
    '''resultText = spanish ? "No se pudo guardar el archivo (" + error.getClass().getSimpleName() + "). Elegí Descargas e intentá de nuevo." :
                    "Could not save the report (" + error.getClass().getSimpleName() + "). Choose Downloads and try again.";'''
)

V2_HELPER = r'''
// App-scoped diagnostics. Never invoke an unscoped logcat, regardless of failure.
final class OmniBonkLogExport {
    private static final int MAX_BYTES = 2 * 1024 * 1024;
    private static final int MAX_LINES = 12000;
    private static final int LOGCAT_BYTES = 1024 * 1024;
    private static final int CHECKPOINT_BYTES = 768 * 1024;
    private static final int NATIVE_BYTES = 256 * 1024;
    private static final String CHECKPOINT = "OpenBonkGameDiagnostics.log";
    private static final java.util.regex.Pattern ENTRY = java.util.regex.Pattern.compile(
        "(?m)^[^\\r\\n]{0,100} [VDIWEF] (Unity|AndroidRuntime|libc|DEBUG) *:");
    private static final java.util.regex.Pattern RETAINED = java.util.regex.Pattern.compile(
        "(?m)^\\[[^\\r\\n]{0,60}\\] (Log|Warning|Error|Exception|Assert):");

    static final class Report {
        final byte[] bytes;
        final boolean hasGameEntries;
        Report(byte[] bytes, boolean hasGameEntries) {
            this.bytes = bytes;
            this.hasGameEntries = hasGameEntries;
        }
    }

    static Report capture(File cacheDir, File privateDir, File externalDir, int uid, int sdk, String executable)
            throws IOException {
        ByteArrayOutputStream body = new ByteArrayOutputStream();
        appendText(body, "Android API: " + sdk + "\n");
        boolean hasEntries = false;
        // The game and launcher share the same UID. A short global tail can be
        // exhausted by OEM/device log traffic before our UID filter sees it.
        byte[] snapshot = null;
        try {
            snapshot = logcat(cacheDir, uid, executable, true);
            appendText(body, "UID-scoped recent logcat: available\n");
        } catch (IOException first) {
            appendText(body, "UID-scoped recent logcat: " + first.getMessage() + "\n");
            try {
                snapshot = logcat(cacheDir, uid, executable, false);
                appendText(body, "UID-scoped full ring retry: available\n");
            } catch (IOException second) {
                appendText(body, "UID-scoped full ring retry: " + second.getMessage() + "\n");
            } catch (InterruptedException stopped) {
                Thread.currentThread().interrupt();
                appendText(body, "UID-scoped full ring retry: interrupted\n");
            }
        } catch (InterruptedException stopped) {
            Thread.currentThread().interrupt();
            appendText(body, "UID-scoped recent logcat: interrupted\n");
        }
        byte[] checkpoint = readOwnFile(privateDir, CHECKPOINT, CHECKPOINT_BYTES);
        if (checkpoint == null) checkpoint = readOwnFile(externalDir, CHECKPOINT, CHECKPOINT_BYTES);
        byte[] nativeLog = null;
        // Native Player.log is optional on Unity Android. It is not necessarily
        // written on every device, so it cannot be the sole fallback.
        if (snapshot == null) {
            nativeLog = readOwnFile(externalDir, "Player.log", NATIVE_BYTES);
            if (nativeLog == null) nativeLog = readOwnFile(privateDir, "Player.log", NATIVE_BYTES);
        }
        appendText(body, "Retained game checkpoint: " + (checkpoint != null ? "available" : "not found or unreadable") + "\n");
        appendText(body, "Native Player.log: " + (snapshot != null ? "not needed" :
            nativeLog != null ? "available" : "not found or unreadable") + "\n");
        if (checkpoint != null) {
            hasEntries |= RETAINED.matcher(new String(checkpoint, StandardCharsets.UTF_8)).find();
            appendText(body, "\n--- Game checkpoint (bounded own-app log) ---\n");
            body.write(checkpoint);
            appendText(body, "\n");
        }
        if (snapshot != null) {
            hasEntries = true;
            appendText(body, "\n--- Android game log (UID-scoped) ---\n");
            body.write(snapshot);
            appendText(body, "\n");
        }
        if (nativeLog != null) {
            hasEntries = true;
            appendText(body, "\n--- Native Unity Player.log (own-app file) ---\n");
            body.write(nativeLog);
            appendText(body, "\n");
        }
        if (!hasEntries) {
            appendText(body, "\nNo gameplay entries were available. This is a diagnostic report, not a successful gameplay capture.\n"
                + "Reproduce the issue, return to the launcher, and export again. Android may discard the old log ring on some devices.\n");
        }
        if (body.size() > MAX_BYTES) throw new IOException("diagnostic report too large");
        return new Report(body.toByteArray(), hasEntries);
    }

    private static void appendText(ByteArrayOutputStream out, String text) throws IOException {
        out.write(text.getBytes(StandardCharsets.UTF_8));
    }

    private static byte[] readOwnFile(File directory, String name, int maximum) {
        if (directory == null) return null;
        try {
            File candidate = new File(directory, name);
            if (!candidate.getCanonicalFile().getParentFile().equals(directory.getCanonicalFile()) ||
                    !candidate.isFile()) return null;
            byte[] recent = readTail(candidate, maximum);
            if (new String(recent, StandardCharsets.UTF_8).trim().isEmpty()) return null;
            return recent;
        } catch (IOException | SecurityException inaccessible) {
            return null;
        }
    }

    private static byte[] logcat(File cacheDir, int uid, String executable, boolean recentOnly)
            throws IOException, InterruptedException {
        if (uid < 0) throw new IOException("invalid application UID");
        File staged;
        try { staged = File.createTempFile("openbonk-game-log-", ".tmp", cacheDir); }
        catch (IOException e) { throw new IOException("could not create private temporary file"); }
        Process process = null;
        try {
            java.util.ArrayList<String> command = new java.util.ArrayList<>();
            java.util.Collections.addAll(command, executable, "-d", "-v", "threadtime", "--uid=" + uid);
            if (recentOnly) java.util.Collections.addAll(command, "-t", Integer.toString(MAX_LINES));
            java.util.Collections.addAll(command, "Unity:V", "AndroidRuntime:E", "libc:F", "DEBUG:F", "*:S");
            try { process = new ProcessBuilder(command).redirectErrorStream(true).redirectOutput(staged).start(); }
            catch (IOException | SecurityException unavailable) { throw new IOException("could not start logcat"); }
            if (!process.waitFor(7, java.util.concurrent.TimeUnit.SECONDS))
                throw new IOException("snapshot timed out");
            if (process.exitValue() != 0)
                throw new IOException("logcat exited with status " + process.exitValue());
            byte[] recent = readTail(staged, LOGCAT_BYTES);
            if (!ENTRY.matcher(new String(recent, StandardCharsets.UTF_8)).find())
                throw new IOException("no recent game entries");
            return recent;
        } finally {
            if (process != null && process.isAlive()) process.destroyForcibly();
            staged.delete();
        }
    }

    private static byte[] readTail(File file, int maximum) throws IOException {
        try (java.io.RandomAccessFile input = new java.io.RandomAccessFile(file, "r")) {
            long length = input.length();
            long start = Math.max(0, length - maximum);
            input.seek(start);
            if (start > 0) {
                int value;
                while (input.getFilePointer() < length && (value = input.read()) != -1 && value != '\n') { }
            }
            int count = (int)Math.max(0, Math.min(maximum, length - input.getFilePointer()));
            byte[] recent = new byte[count];
            input.readFully(recent);
            return recent;
        }
    }
}
'''

# No new log messages, shader changes, hooks in hot gameplay paths or per-frame
# sampling. Unity already produces these strings; retain references to relevant
# ones in a bounded ring. Checkpoint only when starting, backgrounding or quitting.
CHECKPOINT_SOURCE = r'''#if UNITY_ANDROID && !UNITY_EDITOR
using System;
using System.IO;
using System.Text;
using System.Threading;
using UnityEngine;

internal static class OmniBonkGameLogCheckpoint
{
    private const int Capacity = 256;
    private const int MaxMessage = 2048;
    private const int MaxStack = 1536;
    private const string Filename = "OpenBonkGameDiagnostics.log";
    private static readonly object RingLock = new object();
    private static readonly object WriteLock = new object();
    private static readonly Entry[] Ring = new Entry[Capacity];
    private static int first, count;
    private static int backgroundQueued;
    private static bool quitting;
    private static string path;
    private static DateTime sessionStarted;

    private struct Entry
    {
        internal DateTime Time;
        internal LogType Type;
        internal string Message;
        internal string Stack;
        internal int Repeats;
    }

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
    private static void Initialize()
    {
        try
        {
            string root = null;
            try
            {
                using (var player = new AndroidJavaClass("com.unity3d.player.UnityPlayer"))
                using (var activity = player.GetStatic<AndroidJavaObject>("currentActivity"))
                using (var files = activity.Call<AndroidJavaObject>("getFilesDir"))
                    root = files.Call<string>("getAbsolutePath");
            }
            catch (Exception) { }
            if (string.IsNullOrEmpty(root)) root = Application.persistentDataPath;
            if (string.IsNullOrEmpty(root)) return;
            Directory.CreateDirectory(root);
            path = Path.Combine(root, Filename);
            sessionStarted = DateTime.UtcNow;
            Application.logMessageReceivedThreaded -= OnLog;
            Application.focusChanged -= OnFocusChanged;
            Application.quitting -= OnQuit;
            lock (RingLock)
            {
                Array.Clear(Ring, 0, Ring.Length);
                first = count = 0;
            }
            quitting = false;
            Application.logMessageReceivedThreaded += OnLog;
            Application.focusChanged += OnFocusChanged;
            Application.quitting += OnQuit;
            Save("session started");
        }
        catch (Exception) { }
    }

    private static void OnLog(string condition, string stack, LogType type)
    {
        // Filter before taking the lock. Only existing OmniBonk messages and
        // warning/error records are retained, never arbitrary game info spam.
        if (condition == null || (type == LogType.Log &&
                !condition.StartsWith("[OmniBonk", StringComparison.Ordinal))) return;
        try
        {
            lock (RingLock)
            {
                if (count > 0)
                {
                    int last = (first + count - 1) % Capacity;
                    if (Ring[last].Type == type && Ring[last].Message == condition && Ring[last].Stack == (stack ?? ""))
                    {
                        if (Ring[last].Repeats < int.MaxValue) Ring[last].Repeats++;
                        return;
                    }
                }
                int index = (first + count) % Capacity;
                if (count == Capacity) first = (first + 1) % Capacity;
                else count++;
                Ring[index] = new Entry
                {
                    Time = DateTime.UtcNow, Type = type, Repeats = 1,
                    Message = Clip(condition, MaxMessage),
                    Stack = Clip(stack, MaxStack)
                };
            }
        }
        catch (Exception) { } // Diagnostic failure must never disturb gameplay.
    }

    private static string Clip(string value, int limit)
    {
        return value == null ? "" : value.Length <= limit ? value : value.Substring(0, limit);
    }

    private static void OnFocusChanged(bool focused)
    {
        if (focused || quitting || Interlocked.Exchange(ref backgroundQueued, 1) != 0) return;
        try
        {
            ThreadPool.QueueUserWorkItem(_ =>
            {
                try { Save("application backgrounded"); }
                finally { Interlocked.Exchange(ref backgroundQueued, 0); }
            });
        }
        catch (Exception) { Interlocked.Exchange(ref backgroundQueued, 0); }
    }

    private static void OnQuit()
    {
        quitting = true;
        Save("application quit");
        Application.logMessageReceivedThreaded -= OnLog;
        Application.focusChanged -= OnFocusChanged;
        Application.quitting -= OnQuit;
    }

    private static void Save(string reason)
    {
        if (string.IsNullOrEmpty(path)) return;
        // Serialize background/quit writes. No filesystem operation occurs
        // inside OnLog or during normal frame updates.
        lock (WriteLock)
        {
            string temporary = path + ".tmp";
            try
            {
                Entry[] entries;
                lock (RingLock)
                {
                    entries = new Entry[count];
                    for (int i = 0; i < count; i++) entries[i] = Ring[(first + i) % Capacity];
                }
                using (var file = new StreamWriter(temporary, false, new UTF8Encoding(false)))
                {
                    file.WriteLine("OpenBonk bounded gameplay checkpoint");
                    file.WriteLine("Session started (UTC): " + sessionStarted.ToString("o"));
                    file.WriteLine("Checkpoint (UTC): " + DateTime.UtcNow.ToString("o") + " / " + reason);
                    file.WriteLine("Retained entries: " + entries.Length + " of " + Capacity);
                    foreach (var entry in entries)
                    {
                        file.WriteLine("[" + entry.Time.ToString("o") + "] " + entry.Type + ": " + entry.Message);
                        if (entry.Repeats > 1) file.WriteLine("Repeated consecutively: " + entry.Repeats);
                        if (!string.IsNullOrEmpty(entry.Stack)) file.WriteLine(entry.Stack);
                    }
                }
                // Atomic replacement when supported; older runtime filesystems
                // can still keep a readable complete file via Copy.
                if (File.Exists(path))
                {
                    try { File.Replace(temporary, path, null); }
                    catch (Exception) { File.Copy(temporary, path, true); }
                }
                else File.Move(temporary, path);
            }
            catch (Exception) { }
            finally { try { File.Delete(temporary); } catch (Exception) { } }
        }
    }
}
#endif
'''

def replace_checked(text, old, new, description):
    if text.count(new) == 1:
        return text
    if text.count(old) != 1:
        raise ValueError("Launcher source differs at " + description)
    return text.replace(old, new, 1)

# v3 keeps SAF and adds an explicit Android 10+ Downloads path independent
# of the device picker. A pending row becomes visible only after a clean close.
V3_METHOD = V2_METHOD.replace(
    '    private void chooseGameLogDestination() {',
    """    private void chooseGameLogDestination() {
        if (gameLogExportBusy) return;
        if (android.os.Build.VERSION.SDK_INT < 29) { pickGameLogDestination(); return; }
        new android.app.AlertDialog.Builder(this)
            .setTitle(es ? "Exportar registro" : "Export game log")
            .setMessage(es ? "El registro puede incluir nombres y direcciones de red." :
                "Logs may include player names and network addresses.")
            .setPositiveButton(es ? "Descargas" : "Downloads", (dialog, which) -> exportGameLog(null))
            .setNeutralButton(es ? "Elegir destino" : "Choose location", (dialog, which) -> pickGameLogDestination())
            .setNegativeButton(android.R.string.cancel, null).show();
    }

    private void pickGameLogDestination() {"""
).replace('OpenBonk game diagnostics','OpenBonk game diagnostics / OB32').replace(
    '            String resultText;',
    """            String resultText;
            android.net.Uri pending = null;"""
).replace(
    '                OutputStream stream;',
    """                android.net.Uri target = destination;
                if (target == null && android.os.Build.VERSION.SDK_INT >= 29) {
                    android.content.ContentValues meta = new android.content.ContentValues();
                    meta.put("_display_name", "OpenBonk-game-log-" + System.currentTimeMillis() + ".txt");
                    meta.put("mime_type", "text/plain");
                    meta.put("is_pending", 1);
                    pending = getContentResolver().insert(android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI, meta);
                    target = pending;
                }
                if (target == null) throw new IOException("Downloads unavailable");
                OutputStream stream;"""
).replace('openOutputStream(destination,','openOutputStream(target,').replace(
    '                resultText = report.hasGameEntries',
    """                if (pending != null) {
                    android.content.ContentValues done = new android.content.ContentValues();
                    done.put("is_pending", 0);
                    if (getContentResolver().update(pending, done, null, null) != 1)
                        throw new IOException("Downloads could not publish the report");
                    pending = null;
                }
                resultText = report.hasGameEntries"""
).replace(
    '            } catch (Exception error) {',
    """            } catch (Exception error) {
                if (pending != null) {
                    try { getContentResolver().delete(pending, null, null); }
                    catch (Exception ignored) {}
                }"""
).replace("Choose Downloads and try again.","Try the other save option.").replace("Elegí Descargas e intentá de nuevo.","Probá la otra opción.")

V4_METHOD=V3_METHOD.replace("diagnostics / OB32","diagnostics / OB33")

V5_METHOD=V4_METHOD.replace("diagnostics / OB33","diagnostics / OB34")

V6_METHOD=V5_METHOD.replace("diagnostics / OB34","diagnostics / OB35")

V7_METHOD=V6_METHOD.replace("diagnostics / OB35","diagnostics / OB36")

def patch_text(text):
    markers=("private static final int EXPORT_GAME_LOG", "Button exportLog", "if (request == EXPORT_GAME_LOG)")
    for (old,new),marker in zip(CHANGES[:-1],markers):
        if text.count(new)!=1 and marker in text:
            raise ValueError("Launcher source differs at " + marker)
        text=replace_checked(text,old,new,old)
    old_method = CHANGES[-1][0]
    v1_method = CHANGES[-1][1]
    if text.count(V7_METHOD)==1:
        pass
    elif text.count(V6_METHOD)==1:
        text=text.replace(V6_METHOD,V7_METHOD,1)
    elif text.count(V5_METHOD)==1:
        text=text.replace(V5_METHOD,V7_METHOD,1)
    elif text.count(V4_METHOD)==1:
        text=text.replace(V4_METHOD,V7_METHOD,1)
    elif text.count(V3_METHOD)==1:
        text=text.replace(V3_METHOD,V7_METHOD,1)
    elif text.count(V2_METHOD)==1:
        text=text.replace(V2_METHOD,V7_METHOD,1)
    elif text.count(v1_method)==1:
        text=text.replace(v1_method,V7_METHOD,1)
    else:
        if "private void chooseGameLogDestination" in text or "private void exportGameLog(" in text:
            raise ValueError("Different log export methods already exist")
        text=replace_checked(text,old_method,V7_METHOD,"export game log methods")
    if V2_HELPER.strip() in text:
        if text.count(V2_HELPER.strip())!=1: raise ValueError("Duplicate v2 log export helper")
    elif HELPER.strip() in text:
        if text.count(HELPER.strip())!=1: raise ValueError("Duplicate v1 log export helper")
        text=text.replace(HELPER.strip(),V2_HELPER.strip(),1)
    else:
        if "class OmniBonkLogExport" in text: raise ValueError("Different log export helper already exists")
        text=text.rstrip()+"\n"+V2_HELPER
    return text

def update(project,check=False):
    project=project.resolve()
    if (project/"Temp/UnityLockfile").exists():
        raise ValueError("Close Unity before updating the workspace.")
    path=project/REL
    if not path.is_file() or path.is_symlink(): raise ValueError("Expected launcher Java source")
    checkpoint=project/CHECKPOINT_REL
    if not checkpoint.parent.is_dir() or checkpoint.parent.is_symlink() or checkpoint.is_symlink():
        raise ValueError("Expected native Unity script directory")
    before=path.read_text(encoding="utf-8-sig")
    after=patch_text(before)
    checkpoint_before=checkpoint.read_text(encoding="utf-8-sig") if checkpoint.is_file() else None
    if checkpoint.exists() and checkpoint_before!=CHECKPOINT_SOURCE:
        raise ValueError("Different gameplay checkpoint source already exists; refusing to overwrite")
    if check or before==after and checkpoint_before==CHECKPOINT_SOURCE:
        print("Preflight passed: launcher export and bounded checkpoint ready." if check else "Already updated.")
        return
    backup=project.parent/f"omni-log-export-backup-{time.time_ns()}"/REL
    backup.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(path,backup)
    try:
        if checkpoint_before is None: checkpoint.write_text(CHECKPOINT_SOURCE,encoding="utf-8")
        if before!=after: path.write_text(after,encoding="utf-8")
    except BaseException:
        shutil.copy2(backup,path)
        if checkpoint_before is None: checkpoint.unlink(missing_ok=True)
        raise
    print(f"Help > Export game log upgraded with a bounded own-app checkpoint. Original backed up at {backup}.")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("project",type=Path)
    p.add_argument("--check",action="store_true")
    a=p.parse_args()
    update(a.project,a.check)
