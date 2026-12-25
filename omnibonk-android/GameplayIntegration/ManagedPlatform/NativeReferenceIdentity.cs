using System;
using System.Runtime.CompilerServices;
using System.Threading;

namespace OmniBonk.Android
{
    // All migrated pointer users are managed game objects (inventories, passive
    // abilities, PlayerHealth and DamageContainer), not Unity engine objects.
    // The desktop proxy address was only used as an identity token. Keep the
    // IntPtr-shaped private service interface, but never take an actual pointer.
    internal static class NativeReferenceIdentity
    {
        private sealed class Token
        {
            internal readonly IntPtr Value;
            internal Token(IntPtr value) { Value = value; }
        }

        private static readonly ConditionalWeakTable<object, Token> Tokens = new ConditionalWeakTable<object, Token>();
        private static long next;
        private static Token Allocate(object ignored)
        {
            long id = Interlocked.Increment(ref next);
            if (id <= 0 || (IntPtr.Size == 4 && id > int.MaxValue))
                throw new InvalidOperationException("Native reference identity exhausted");
            return new Token(new IntPtr(id));
        }

        internal static IntPtr Of(object instance)
        {
            return instance == null ? IntPtr.Zero : Tokens.GetValue(instance, Allocate).Value;
        }
    }
}
