using System;
using System.Collections;

namespace OmniBonk.Android
{
    // One scoped native MoveNext per resume; never hold global attribution
    // across a yield. Keep Current, Reset and Dispose on the original iterator.
    internal sealed class ScopedEnumerator<T> : IEnumerator, IDisposable
    {
        private readonly IEnumerator inner;
        private readonly Func<T> begin;
        private readonly Action<T> end;
        internal ScopedEnumerator(IEnumerator inner, Func<T> begin, Action<T> end)
        { this.inner=inner;this.begin=begin;this.end=end; }
        public object Current => inner.Current;
        public bool MoveNext()
        {
            T state=begin();
            try { return inner.MoveNext(); }
            finally { end(state); }
        }
        public void Reset()=>inner.Reset();
        public void Dispose()=>(inner as IDisposable)?.Dispose();
    }
}
