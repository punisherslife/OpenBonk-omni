namespace OmniBonk.Configuration { internal static class Tunables { internal const int MAX_PACKET_SIZE_BYTES=1000; } }
namespace OmniBonk { internal static class Plugin { internal static Logger Log=new();internal sealed class Logger {internal void LogWarning(object message){} } } }
namespace OmniBonk.Services { internal static class BandwidthDiagnostics {internal static void RecordEnemyDamageBatch(int hits,int entries){} } }
