#!/usr/bin/env python3
"""Add an opt-in, app-scoped log export to the existing OpenBonk launcher Help page."""
from pathlib import Path
import argparse, shutil, time

REL = "Assets/AndroidSplitLauncher/SplitDataLauncher.java"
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

def patch_text(text):
    for old,new in CHANGES:
        if text.count(new)==1:
            continue
        if text.count(old)!=1:
            raise ValueError("Launcher source differs at: "+old)
        text=text.replace(old,new,1)
    if HELPER.strip() not in text:
        if "class OmniBonkLogExport" in text: raise ValueError("Different log export helper already exists")
        text=text.rstrip()+"\n"+HELPER
    return text

def update(project,check=False):
    project=project.resolve()
    if (project/"Temp/UnityLockfile").exists():
        raise ValueError("Close Unity before updating the workspace.")
    path=project/REL
    if not path.is_file() or path.is_symlink(): raise ValueError("Expected launcher Java source")
    before=path.read_text(encoding="utf-8-sig")
    after=patch_text(before)
    if check or before==after:
        print("Preflight passed: one launcher source would change." if check and before!=after else "Already updated.")
        return
    backup=project.parent/f"omni-log-export-backup-{time.time_ns()}"/REL
    backup.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(path,backup)
    try: path.write_text(after,encoding="utf-8")
    except BaseException:
        shutil.copy2(backup,path)
        raise
    print(f"Help > Export game log installed. Original backed up at {backup}.")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("project",type=Path)
    p.add_argument("--check",action="store_true")
    a=p.parse_args()
    update(a.project,a.check)
