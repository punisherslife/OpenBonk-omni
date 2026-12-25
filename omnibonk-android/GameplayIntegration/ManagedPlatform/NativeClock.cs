using System.Diagnostics;
namespace OmniBonk.Android
{
    internal static class NativeClock
    {
        internal static long Milliseconds => (long)(Stopwatch.GetTimestamp() * (1000.0 / Stopwatch.Frequency));
    }
}
